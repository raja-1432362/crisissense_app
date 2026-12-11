"""Report ingestion (persist first) and the background enrichment pipeline (SRS 5, 7.4)."""
from __future__ import annotations

import logging
import time
from collections.abc import Callable
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..db import SessionLocal
from ..models import (
    Extraction,
    Incident,
    Location,
    PriorityDecision,
    Report,
    VerificationRun,
)
from ..mongo_store import mirror_document
from ..schemas import ReportIn
from . import location as loc
from .audit import add_audit
from .dedupe import find_candidates
from .extractor import extract, rules_extract
from .priority import assess, max_level
from .security_guard import inspect_and_guard
from .verification import SearchProvider, verify

log = logging.getLogger("crisissense.pipeline")


def _add_location(db: Session, report_id: str, role: str, data: dict) -> Location:
    row = Location(report_id=report_id, role=role, **data)
    db.add(row)
    return row


def ingest(db: Session, body: ReportIn, simulated: bool = False) -> tuple[Report, bool]:
    """Durably persist the report, its locations and a deterministic triage. No AI involved."""
    existing = db.execute(select(Report).where(Report.idempotency_key == body.idempotency_key)).scalar_one_or_none()
    if existing:
        return existing, False
    t0 = time.perf_counter()
    guard = inspect_and_guard(body.text)
    base = rules_extract(guard.masked_text, body.language_hint)
    report = Report(
        idempotency_key=body.idempotency_key, original_text=guard.masked_text, language=base.language,
        for_other=body.for_other, relationship_to_affected=body.relationship_to_affected,
        consent_notes=body.consent_notes, source_device=body.source_device,
        client_created_at=body.client_created_at, is_simulated=simulated,
    )
    db.add(report)
    db.flush()
    report.receipt_ref = f"CS-{report.id[:6].upper()}"

    if body.reporter_gps:  # reporter location is its own role
        g = body.reporter_gps
        _add_location(db, report.id, "reporter", loc.from_gps(g.lat, g.lon, g.accuracy_m))

    place = loc.get_place(body.confirmed_place_id) if body.confirmed_place_id else None
    if place:
        data = loc.from_place(place, "citizen")
    elif body.incident_location_clue:
        data = loc.resolve_clue(body.incident_location_clue)
    elif body.reporter_gps and not body.for_other:
        data = loc.from_gps(body.reporter_gps.lat, body.reporter_gps.lon, body.reporter_gps.accuracy_m)
        data["label"] = "Reporter location (reporting for self)"
    else:  # reporting for someone else: reporter GPS must NOT become the incident location
        data = {"status": "unresolved", "method": "none", "geometry_type": "none", "candidates": []}
    data.setdefault("raw_clue", body.incident_location_clue)
    _add_location(db, report.id, "incident", data)

    region = "IN"
    if place:
        region = place.get("district", "IN")
    elif data.get("candidates"):
        region = data["candidates"][0].get("district", "IN")

    a = assess(body.text, base.affected_people_count, base.trapped_people_count)
    incident = Incident(
        primary_report_id=report.id, category=base.category, current_priority=a.level,
        region=region, needs_human_verification=True, is_simulated=simulated,
    )
    db.add(incident)
    db.flush()
    db.add(PriorityDecision(
        incident_id=incident.id, proposed_level=a.level, final_level=a.level, rules=a.rules,
        rationale=a.rationale, actor="system:rules",
    ))
    add_audit(
        db, "system", "report.received", "report", report.id,
        detail={"incident": incident.id, "priority": a.level, "pii_redactions": guard.pii_redactions, "injection": guard.injection_detected},
    )
    report.persist_ms = round((time.perf_counter() - t0) * 1000, 2)
    try:
        db.commit()
    except IntegrityError:  # concurrent retry with same idempotency key
        db.rollback()
        again = db.execute(select(Report).where(Report.idempotency_key == body.idempotency_key)).scalar_one()
        return again, False
    mirror_document("reports", report.id, {
        "idempotency_key": report.idempotency_key, "text": report.original_text,
        "language": report.language, "priority": incident.current_priority, "region": incident.region,
        "submitted_at": report.submitted_at.isoformat(), "is_simulated": simulated,
    })
    return report, True


def _stage(report: Report, name: str, fn: Callable[[], str]) -> None:
    try:
        report.stages = {**report.stages, name: fn()}
    except Exception as exc:  # a failed enrichment never erases the report (SRS 7.4)
        log.warning("stage %s failed: %s", name, type(exc).__name__)
        report.stages = {**report.stages, name: f"failed:{type(exc).__name__}"}


def run_pipeline(report_id: str, provider: SearchProvider | None = None,
                 session_factory: Callable[[], Session] = SessionLocal) -> None:
    with session_factory() as db:
        report = db.get(Report, report_id)
        incident = db.execute(select(Incident).where(Incident.primary_report_id == report_id)).scalar_one_or_none()
        if report is None or incident is None:
            return
        report.processing_state = "processing"
        db.commit()
        claims: list[str] = []

        def do_extract() -> str:
            payload, provider_name, degraded = extract(report.original_text, report.language)
            db.add(Extraction(report_id=report.id, provider=provider_name, payload=payload.model_dump()))
            claims.extend(payload.claims)
            if payload.category not in ("unknown", "other") and incident.category in ("unknown", "other"):
                incident.category = payload.category
            raised = max_level(incident.current_priority, payload.priority_level)
            if raised != incident.current_priority:  # AI may only RAISE urgency, never lower it
                db.add(PriorityDecision(incident_id=incident.id, proposed_level=raised, final_level=raised,
                                        rules=["AI-RAISE"], rationale="AI proposal raised priority.", actor=f"system:{provider_name}"))
                incident.current_priority = raised
            return f"degraded:{degraded}" if degraded else "ok"

        def do_dedupe() -> str:
            return f"ok:{len(find_candidates(db, incident))}"

        def do_verify() -> str:
            res = verify(report.original_text, claims, provider)
            db.add(VerificationRun(
                report_id=report.id, status=res["status"], provider=res["provider"], claims=res["claims"],
                findings=res["findings"], error=res["error"], completed_at=datetime.now(UTC),
            ))
            return "ok" if not res["error"] else f"degraded:{res['error']}"

        for name, fn in (("extract", do_extract), ("dedupe", do_dedupe), ("verify", do_verify)):
            _stage(report, name, fn)
            db.commit()
        failed = any(str(v).startswith("failed") for v in report.stages.values())
        report.processing_state = "partial" if failed else "processed"
        add_audit(db, "system", "pipeline.finished", "report", report.id, detail=report.stages)
        db.commit()
