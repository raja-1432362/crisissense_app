"""REST API v1 (SRS 6.3)."""
from __future__ import annotations

import hashlib
import hmac
import json
from datetime import UTC, datetime, timedelta
from typing import Any

from fastapi import APIRouter, BackgroundTasks, Depends, Header, HTTPException, Request
from sqlalchemy import case, exists, func, or_, select
from sqlalchemy.orm import Session

from .config import settings
from .db import get_db
from .deps import active_break_glass, current_auth, current_user, require
from .models import (
    ApprovalRequest,
    AuditEvent,
    AuthSession,
    ClarificationRequest,
    DuplicateLink,
    Extraction,
    Incident,
    Location,
    MediaAsset,
    PartnerReferral,
    PriorityDecision,
    Report,
    ReportUpdate,
    Resource,
    ResourceAllocation,
    SimulationRun,
    User,
    VerificationRun,
)
from .schemas import (
    DecisionIn,
    DuplicateDecisionIn,
    LocationConfirm,
    ReportIn,
    ResourceIn,
)
from .security import report_token, strip_jpeg_exif
from .services import location as loc
from .services.audit import add_audit, verify_chain
from .services.ingest import ingest, run_pipeline
from .services.lifecycle import STATUSES, allowed_next, check_transition, is_reopen
from .services.priority import ORDER
from .services.simulation import run_simulation
from .services.verification import STATES
from .team_routes import assignments_for_incident

router = APIRouter(prefix="/api/v1")
OPERATOR_ROLES = ("operator", "supervisor")
MEDIA_SIGNATURES: list[tuple[bytes, str, int]] = [
    (b"\xff\xd8\xff", "image/jpeg", 0), (b"\x89PNG\r\n\x1a\n", "image/png", 0), (b"\x1a\x45\xdf\xa3", "audio/webm", 0),
    (b"OggS", "audio/ogg", 0), (b"RIFF", "audio/wav", 0), (b"ID3", "audio/mpeg", 0), (b"ftyp", "audio/mp4", 4),
]


def _iso(d: datetime | None) -> str | None:
    return d.isoformat() if d else None


def _loc_view(l: Location, coarse: bool = False) -> dict[str, Any]:
    return {
        "id": l.id, "role": l.role, "label": l.label, "raw_clue": None if coarse else l.raw_clue, "status": l.status,
        "method": l.method, "source": l.source, "confidence": l.confidence, "geometry_type": l.geometry_type,
        "lat": round(l.lat, 2) if coarse and l.lat is not None else l.lat,
        "lon": round(l.lon, 2) if coarse and l.lon is not None else l.lon,
        "radius_m": l.radius_m, "candidates": l.candidates, "confirmed_by": l.confirmed_by, "created_at": _iso(l.created_at),
        "precise": l.geometry_type == "point" and l.status in loc.GROUNDED,
    }


def incident_summary(db: Session, inc: Incident) -> dict[str, Any]:
    rep = db.get(Report, inc.primary_report_id)
    assert rep is not None
    il = db.execute(select(Location).where(Location.report_id == rep.id, Location.role == "incident", Location.superseded.is_(False))).scalars().first()
    ver = db.execute(select(VerificationRun).where(VerificationRun.report_id == rep.id).order_by(VerificationRun.started_at.desc())).scalars().first()
    return {
        "id": inc.id, "report_id": rep.id, "category": inc.category, "priority": inc.current_priority, "status": inc.status,
        "sla_window": {"critical": "15m", "high": "1h", "medium": "4h", "low": "12h"}.get(inc.current_priority, "4h"),
        "region": inc.region, "owner": inc.owner, "claimed_by": inc.claimed_by, "claimed_at": _iso(inc.claimed_at),
        "legal_hold": inc.legal_hold, "received_at": _iso(rep.submitted_at), "version": inc.version, "is_simulated": inc.is_simulated,
        "needs_human_verification": inc.needs_human_verification, "language": rep.language,
        "processing_state": rep.processing_state, "snippet": rep.original_text[:140],
        "location": {"label": il.label, "status": il.status, "lat": il.lat, "lon": il.lon, "radius_m": il.radius_m,
                     "geometry_type": il.geometry_type} if il else None,
        "verification": (ver.operator_status or ver.status) if ver else "Pending",
    }


def incident_detail(db: Session, inc: Incident, redact: bool) -> dict[str, Any]:
    out = incident_summary(db, inc)
    rep = db.get(Report, inc.primary_report_id)
    assert rep is not None
    ext = db.execute(select(Extraction).where(Extraction.report_id == rep.id).order_by(Extraction.created_at.desc())).scalars().first()
    locs = db.execute(select(Location).where(Location.report_id == rep.id).order_by(Location.created_at)).scalars().all()
    decisions = db.execute(select(PriorityDecision).where(PriorityDecision.incident_id == inc.id).order_by(PriorityDecision.created_at)).scalars().all()
    dups = db.execute(select(DuplicateLink).where((DuplicateLink.incident_id == inc.id) | (DuplicateLink.other_incident_id == inc.id))).scalars().all()
    vers = db.execute(select(VerificationRun).where(VerificationRun.report_id == rep.id)).scalars().all()
    media = db.execute(select(MediaAsset).where(MediaAsset.report_id == rep.id)).scalars().all()
    clars = db.execute(select(ClarificationRequest).where(ClarificationRequest.incident_id == inc.id).order_by(ClarificationRequest.sent_at)).scalars().all()
    upds = db.execute(select(ReportUpdate).where(ReportUpdate.report_id == rep.id).order_by(ReportUpdate.created_at)).scalars().all()
    refs = db.execute(select(PartnerReferral).where(PartnerReferral.incident_id == inc.id).order_by(PartnerReferral.referred_at)).scalars().all()
    approvals = db.execute(select(ApprovalRequest).where(ApprovalRequest.entity_id == inc.id, ApprovalRequest.status == "pending")).scalars().all()

    timeline: list[dict[str, Any]] = [{"at": _iso(rep.submitted_at), "kind": "report_received", "actor": "citizen", "text": "Report persisted"}]
    for d in decisions:
        timeline.append({"at": _iso(d.created_at), "kind": "priority", "actor": d.actor, "text": f"{d.proposed_level} -> {d.final_level}: {d.reason or d.rationale}"})
    for u in upds:
        timeline.append({"at": _iso(u.created_at), "kind": f"citizen_{u.kind}", "actor": "citizen", "text": "[REDACTED]" if redact else u.payload})
    for c in clars:
        timeline.append({"at": _iso(c.sent_at), "kind": "clarification", "actor": c.sent_by, "text": c.text})
    for r in refs:
        timeline.append({"at": _iso(r.referred_at), "kind": "referral", "actor": r.referred_by, "text": f"Referred to {r.agency} via {r.method}"})
    assigns = assignments_for_incident(db, inc.id)
    if redact:  # free-text written by operators may contain sensitive operational detail
        for a in assigns:
            for f in ("objective", "last_update_note", "decision_reason"):
                if a[f]:
                    a[f] = "[REDACTED]"
    for a in assigns:
        timeline.append({"at": a["created_at"], "kind": "assignment_proposed", "actor": a["proposed_by"], "text": f"Proposed {a['team_name']}: {a['objective']}"})
        for key, label in (("approved_at", "approved"), ("acknowledged_at", "acknowledged"), ("en_route_at", "en route"), ("on_site_at", "on site")):
            if a[key]:
                timeline.append({"at": a[key], "kind": f"assignment_{label.replace(' ', '_')}", "actor": a["decided_by"] if key == "approved_at" else a["last_update_by"], "text": f"{a['team_name']} {label}"})
        if a["closed_at"]:
            timeline.append({"at": a["closed_at"], "kind": f"assignment_{a['status']}", "actor": a["decided_by"] if a["status"] == "declined" else a["last_update_by"], "text": f"{a['team_name']} {a['status']}" + (f": {a['last_update_note'] or a['decision_reason']}" if (a["last_update_note"] or a["decision_reason"]) else "")})
    timeline.sort(key=lambda x: x["at"] or "")

    out.update({
        "original_text": None if redact else rep.original_text, "snippet": "" if redact else out["snippet"],
        "extraction": None if not ext else {"provider": ext.provider, **({} if redact else ext.payload)},
        "locations": [_loc_view(l, redact) for l in locs], "stages": rep.stages, "persist_ms": rep.persist_ms,
        "for_other": rep.for_other, "relationship_to_affected": None if redact else rep.relationship_to_affected,
        "priority_history": [{"proposed": d.proposed_level, "final": d.final_level, "rules": d.rules, "rationale": d.rationale,
                              "actor": d.actor, "reason": d.reason, "at": _iso(d.created_at)} for d in decisions],
        "duplicates": [{"id": d.id, "incident_id": d.other_incident_id if d.incident_id == inc.id else d.incident_id,
                        "score": d.score, "rationale": d.rationale, "status": d.status, "reason": d.reason} for d in dups],
        "verification_runs": [{"status": v.status, "operator_status": v.operator_status, "operator_reason": v.operator_reason,
                               "claims": v.claims, "findings": v.findings, "error": v.error, "provider": v.provider} for v in vers],
        "media": [{"id": m.id, "mime": m.mime, "size": m.size, "scan_status": m.scan_status} for m in media],
        "clarifications": [{"id": c.id, "text": c.text, "sent_by": c.sent_by, "sent_at": _iso(c.sent_at), "replies": [] if redact else c.replies} for c in clars],
        "updates": [{"id": u.id, "kind": u.kind, "text": "[REDACTED]" if redact else u.payload, "at": _iso(u.created_at)} for u in upds],
        "referrals": [{"id": r.id, "agency": r.agency, "method": r.method, "referred_by": r.referred_by, "at": _iso(r.referred_at), "outcome": r.outcome} for r in refs],
        "pending_approvals": [{"id": a.id, "action": a.action, "proposed_value": a.proposed_value, "requested_by": a.requested_by, "reason": a.reason} for a in approvals],
        "timeline": timeline,
        "assignments": assigns,
        "allowed_next_statuses": allowed_next(inc.status),
    })
    return out


# ---- public ---------------------------------------------------------------------------------
@router.get("/health")
def health(db: Session = Depends(get_db)) -> dict[str, Any]:
    db.execute(select(1))
    return {"status": "ok", "time": datetime.now(UTC).isoformat()}


@router.get("/guidance")
def guidance() -> Any:
    return json.loads((settings.data_dir / "guidance.json").read_text(encoding="utf-8"))


@router.get("/location-candidates")
def location_candidates(q: str) -> dict[str, Any]:
    return {"query": q, "candidates": loc.search(q), "note": "Candidates come from the gazetteer only. Confirm before use."}


@router.post("/reports", status_code=201)
def create_report(
    body: ReportIn, bg: BackgroundTasks, user: User | None = Depends(current_user), db: Session = Depends(get_db)
) -> Any:
    report, created = ingest(db, body)
    if created and user and user.role == "citizen":
        report.owner_account_id = user.id
        db.commit()
    if created:
        bg.add_task(run_pipeline, report.id)
    il = db.execute(select(Location).where(Location.report_id == report.id, Location.role == "incident")).scalars().first()
    return {
        "report_id": report.id, "created": created, "server_received_at": _iso(report.submitted_at),
        "state": "received", "access_token": report_token(report.idempotency_key),
        "receipt_ref": report.receipt_ref,
        "incident_location_status": il.status if il else "unresolved",
        "location_candidates": il.candidates if il else [],
        "message": "Your report was received by the server. This does not mean rescue has been notified.",
    }


def _own_report(db: Session, report_id: str, token: str | None, user: User | None) -> Report:
    report = db.get(Report, report_id)
    if not report or report.deleted_at is not None:
        raise HTTPException(404, "Report not found")
    is_ops = user is not None and user.role in OPERATOR_ROLES
    is_owner = user is not None and user.role == "citizen" and report.owner_account_id == user.id
    if not is_ops and not is_owner and not (token and hmac.compare_digest(token, report_token(report.idempotency_key))):
        raise HTTPException(404, "Report not found")  # no existence oracle for other citizens' reports
    return report


@router.get("/reports/{report_id}")
def get_report(report_id: str, x_report_token: str | None = Header(default=None), user: User | None = Depends(current_user),
               db: Session = Depends(get_db)) -> dict[str, Any]:
    report = _own_report(db, report_id, x_report_token, user)
    inc = db.execute(select(Incident).where(Incident.primary_report_id == report.id)).scalar_one()
    ext = db.execute(select(Extraction).where(Extraction.report_id == report.id).order_by(Extraction.created_at.desc())).scalars().first()
    il = db.execute(select(Location).where(Location.report_id == report.id, Location.role == "incident", Location.superseded.is_(False))).scalars().first()
    clars = db.execute(select(ClarificationRequest).where(ClarificationRequest.report_id == report.id).order_by(ClarificationRequest.sent_at)).scalars().all()
    upds = db.execute(select(ReportUpdate).where(ReportUpdate.report_id == report.id).order_by(ReportUpdate.created_at)).scalars().all()
    state = {"new": "processing"}.get(inc.status, "under_review")
    if inc.status in ("confirmed", "monitoring", "referred", "closed", "rejected"):
        state = "action_recorded"
    return {
        "report_id": report.id, "receipt_ref": report.receipt_ref,
        "state": state if report.processing_state in ("processed", "partial") or state != "processing" else "processing",
        "processing_state": report.processing_state, "server_received_at": _iso(report.submitted_at),
        "incident_location_status": il.status if il else "unresolved",
        "follow_up_questions": ext.payload.get("follow_up_questions", []) if ext and ext.payload else [],
        "clarifications": [{"id": c.id, "text": c.text, "sent_at": _iso(c.sent_at), "replies": c.replies} for c in clars],
        "updates": [{"id": u.id, "kind": u.kind, "text": u.payload, "at": _iso(u.created_at)} for u in upds],
        "note": "Action recorded means an operator saved a decision. It does not mean rescue has been dispatched.",
    }


@router.post("/reports/{report_id}/location-confirmation")
def confirm_location(report_id: str, body: LocationConfirm, x_report_token: str | None = Header(default=None),
                     user: User | None = Depends(current_user), db: Session = Depends(get_db)) -> dict[str, Any]:
    report = _own_report(db, report_id, x_report_token, user)
    actor = user.username if user else "citizen"
    if body.place_id:
        place = loc.get_place(body.place_id)
        if not place:
            raise HTTPException(422, "Unknown place")
        data = loc.from_place(place, actor)
    elif body.gps:
        data = loc.from_gps(body.gps.lat, body.gps.lon, body.gps.accuracy_m)
    else:
        data = loc.resolve_clue(body.clue)
    prior = db.execute(select(Location).where(Location.report_id == report.id, Location.role == body.role, Location.superseded.is_(False))).scalars().all()
    for p in prior:
        p.superseded = True  # history is preserved
    data.setdefault("raw_clue", body.clue)
    row = Location(report_id=report.id, role=body.role, **data)
    db.add(row)
    add_audit(db, actor, "location.confirmed", "report", report.id, detail={"role": body.role, "status": data["status"], "prior": [p.id for p in prior]})
    db.commit()
    return _loc_view(row)


@router.post("/reports/{report_id}/media", status_code=201)
async def upload_media(report_id: str, request: Request, x_report_token: str | None = Header(default=None),
                       x_consent: str | None = Header(default=None), user: User | None = Depends(current_user),
                       db: Session = Depends(get_db)) -> dict[str, Any]:
    report = _own_report(db, report_id, x_report_token, user)
    if x_consent != "true":
        raise HTTPException(422, "Explicit consent is required for media (X-Consent: true)")
    declared = (request.headers.get("content-type") or "").split(";")[0].strip()
    body = await request.body()
    if not body or len(body) > settings.max_media_bytes:
        raise HTTPException(413, "File is empty or larger than the limit")
    detected = next((m for sig, m, off in MEDIA_SIGNATURES if body[off:off + len(sig)] == sig), None)
    if detected is None or declared.split("/")[0] != detected.split("/")[0]:
        raise HTTPException(415, "File type is not allowed or does not match its content")
    if detected == "image/jpeg":
        body = strip_jpeg_exif(body)
    checksum = hashlib.sha256(body).hexdigest()
    dup = db.execute(select(MediaAsset).where(MediaAsset.report_id == report.id, MediaAsset.checksum == checksum)).scalar_one_or_none()
    if dup:
        return {"media_id": dup.id, "duplicate": True}
    asset = MediaAsset(report_id=report.id, object_key="", mime=detected, size=len(body), checksum=checksum, consent=True)
    db.add(asset)
    db.flush()
    path = settings.media_dir / report.id
    path.mkdir(parents=True, exist_ok=True)
    (path / asset.id).write_bytes(body)  # private directory; never served statically
    asset.object_key = f"{report.id}/{asset.id}"
    add_audit(db, "citizen", "media.uploaded", "report", report.id, detail={"mime": detected, "size": len(body)})
    db.commit()
    return {"media_id": asset.id, "mime": detected, "scan_status": asset.scan_status}


# ---- control room ---------------------------------------------------------------------------
@router.get("/incidents")
def list_incidents(priority: str | None = None, status: str | None = None, category: str | None = None,
                   verification: str | None = None, q: str | None = None, simulated: bool = False,
                   limit: int = 100, offset: int = 0,
                   user: User = Depends(require("operator", "supervisor", "admin", "auditor", "partner")),
                   db: Session = Depends(get_db)) -> dict[str, Any]:
    limit, offset = max(1, min(limit, 200)), max(0, offset)
    redact = user.role in ("auditor", "partner") or (user.role == "admin" and active_break_glass(db, user.id) is None)
    rank = case(*[(Incident.current_priority == k, v) for k, v in ORDER.items()], else_=0)
    stmt = select(Incident).join(Report, Report.id == Incident.primary_report_id).where(Incident.is_simulated.is_(simulated))
    if user.scope_region and user.scope_region != "*":
        stmt = stmt.where(Incident.region == user.scope_region)
    if user.role == "partner":
        referred_ids = select(PartnerReferral.incident_id).where(PartnerReferral.agency == (user.scope_agency or ""))
        stmt = stmt.where(Incident.id.in_(referred_ids))
    if priority:
        stmt = stmt.where(Incident.current_priority == priority)
    if status:
        stmt = stmt.where(Incident.status == status)
    if category:
        stmt = stmt.where(Incident.category == category)
    if q:
        needle = f"%{q.lower()}%"
        loc_match = exists().where(
            Location.report_id == Report.id, Location.role == "incident", Location.superseded.is_(False),
            func.lower(Location.label).like(needle),
        )
        # Redacted roles must not be able to probe hidden report text through search.
        stmt = stmt.where(loc_match if redact else or_(func.lower(Report.original_text).like(needle), loc_match))
    stmt = stmt.order_by(rank.desc(), Report.submitted_at.asc())

    if verification:
        # Verification state is derived from the latest run, so this one filter is applied after
        # loading the (already SQL-filtered) candidates. All other filters and paging stay in SQL.
        items = [i for i in (incident_summary(db, inc) for inc in db.execute(stmt).scalars().all()) if i["verification"] == verification]
        total, page = len(items), items[offset:offset + limit]
    else:
        total = db.execute(select(func.count()).select_from(stmt.order_by(None).subquery())).scalar_one()
        page = [incident_summary(db, inc) for inc in db.execute(stmt.limit(limit).offset(offset)).scalars().all()]
    if redact:
        for i in page:
            i["snippet"] = ""
    return {"total": total, "items": page, "simulated": simulated, "limit": limit, "offset": offset}


@router.get("/incidents/{incident_id}")
def get_incident(
    incident_id: str,
    purpose: str | None = None,
    user: User = Depends(require("operator", "supervisor", "admin", "auditor", "partner")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    inc = db.get(Incident, incident_id)
    if not inc:
        raise HTTPException(404, "Incident not found")
    if user.scope_region and user.scope_region != "*" and inc.region != user.scope_region:
        raise HTTPException(403, "Incident is outside your assigned region scope")
    bg_grant = active_break_glass(db, user.id) if user.role == "admin" else None
    if user.role == "admin" and bg_grant is None:
        raise HTTPException(403, "Administrators have no default access to incident content; activate break-glass elevation")
    if user.role == "partner":
        has_ref = db.execute(
            select(PartnerReferral).where(PartnerReferral.incident_id == inc.id, PartnerReferral.agency == (user.scope_agency or ""))
        ).scalars().first()
        if not has_ref:
            raise HTTPException(403, "Incident has not been referred to your agency")
    add_audit(
        db, user.username, "incident.viewed", "incident", inc.id, reason=purpose,
        detail={"break_glass_grant_id": bg_grant.id} if bg_grant else {},
    )
    db.commit()
    return incident_detail(db, inc, redact=user.role in ("auditor", "partner"))


@router.post("/incidents/{incident_id}/decisions")
def decide(
    incident_id: str,
    body: DecisionIn,
    auth: tuple[User | None, AuthSession | None] = Depends(current_auth),
    user: User = Depends(require(*OPERATOR_ROLES)),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    _, sess = auth
    inc = db.get(Incident, incident_id)
    if not inc:
        raise HTTPException(404, "Incident not found")
    if user.scope_region and user.scope_region != "*" and inc.region != user.scope_region:
        raise HTTPException(403, "Incident is outside your assigned region scope")
    if body.expected_version is not None and body.expected_version != inc.version:
        raise HTTPException(409, "Another operator changed this incident. Reload and try again.")
    before = {"priority": inc.current_priority, "status": inc.status}
    if body.kind == "priority":
        if body.value not in ORDER:
            raise HTTPException(422, "Priority must be critical, high, medium or low")
        if inc.current_priority in ("critical", "high") and ORDER[body.value] < ORDER[inc.current_priority]:
            if user.mfa_enrolled and (sess is None or sess.step_up_at is None or (datetime.now(UTC) - sess.step_up_at.replace(tzinfo=UTC)).total_seconds() > settings.step_up_fresh_sec):
                raise HTTPException(403, "Step-up MFA re-authentication required to lower a Critical or High incident")
            req = ApprovalRequest(
                action="priority_downgrade", entity_type="incident", entity_id=inc.id,
                requested_by=user.username, proposed_value=body.value, reason=body.reason,
            )
            db.add(req)
            db.flush()
            add_audit(db, user.username, "approval.requested", "incident", inc.id, reason=body.reason, detail={"approval_id": req.id, "proposed": body.value})
            db.commit()
            return {"pending_approval": True, "approval_id": req.id, **incident_summary(db, inc)}
        db.add(PriorityDecision(incident_id=inc.id, proposed_level=inc.current_priority, final_level=body.value,
                                rules=["OPERATOR-OVERRIDE"], rationale="Operator override", actor=user.username, reason=body.reason))
        inc.current_priority = body.value
    elif body.kind == "status":
        if body.value not in STATUSES:
            raise HTTPException(422, f"Status must be one of {sorted(STATUSES)}")
        if inc.is_simulated and body.value == "referred":
            raise HTTPException(409, "Simulated incidents cannot enter live referral or assignment workflows")
        problem = check_transition(inc.status, body.value)
        if problem:
            raise HTTPException(409, problem)
        if is_reopen(inc.status, body.value):
            add_audit(db, user.username, "incident.reopened", "incident", inc.id, reason=body.reason, detail={"from": inc.status})
        if body.value == "rejected" and inc.current_priority == "critical":
            req = ApprovalRequest(
                action="reject_critical", entity_type="incident", entity_id=inc.id,
                requested_by=user.username, proposed_value="rejected", reason=body.reason,
            )
            db.add(req)
            db.flush()
            add_audit(db, user.username, "approval.requested", "incident", inc.id, reason=body.reason, detail={"approval_id": req.id, "proposed": "rejected"})
            db.commit()
            return {"pending_approval": True, "approval_id": req.id, **incident_summary(db, inc)}
        inc.status = body.value
    elif body.kind == "verification":
        if body.value not in STATES:
            raise HTTPException(422, f"Verification must be one of {STATES}")
        run = db.execute(select(VerificationRun).where(VerificationRun.report_id == inc.primary_report_id).order_by(VerificationRun.started_at.desc())).scalars().first()
        if run is None:
            run = VerificationRun(report_id=inc.primary_report_id, status="Unverified", provider="none")
            db.add(run)
        run.operator_status, run.operator_reason, run.operator_actor = body.value, body.reason, user.username  # original finding retained
        inc.needs_human_verification = False
    add_audit(db, user.username, f"incident.{body.kind}", "incident", inc.id, reason=body.reason,
              detail={"before": before, "value": body.value})
    inc.version += 1
    db.commit()
    return incident_summary(db, inc)


@router.post("/incidents/{incident_id}/duplicate-links")
def decide_duplicate(incident_id: str, body: DuplicateDecisionIn, user: User = Depends(require(*OPERATOR_ROLES)),
                     db: Session = Depends(get_db)) -> dict[str, Any]:
    link = db.get(DuplicateLink, body.link_id)
    if not link or incident_id not in (link.incident_id, link.other_incident_id):
        raise HTTPException(404, "Duplicate suggestion not found")
    link.status = "approved" if body.decision == "approve" else "rejected"
    link.decided_by, link.reason, link.decided_at = user.username, body.reason, datetime.now(UTC)
    add_audit(db, user.username, f"duplicate.{link.status}", "incident", incident_id, reason=body.reason, detail={"link": link.id})
    db.commit()  # source reports are never altered or merged destructively
    return {"id": link.id, "status": link.status}


@router.get("/incidents/{incident_id}/resource-suggestions")
def resource_suggestions(incident_id: str, user: User = Depends(require(*OPERATOR_ROLES)), db: Session = Depends(get_db)) -> dict[str, Any]:
    inc = db.get(Incident, incident_id)
    if not inc:
        raise HTTPException(404, "Incident not found")
    il = db.execute(select(Location).where(Location.report_id == inc.primary_report_id, Location.role == "incident", Location.superseded.is_(False))).scalars().first()
    grounded = loc.is_grounded(il)
    cutoff = datetime.now(UTC) - timedelta(hours=settings.stale_resource_hours)
    items = []
    for r in db.execute(select(Resource).where(Resource.availability != "unavailable")).scalars():
        stale = r.last_verified_at is None or r.last_verified_at.replace(tzinfo=UTC) < cutoff
        dist = round(loc.haversine_m(il.lat, il.lon, r.lat, r.lon) / 1000, 1) if grounded and il and il.lat is not None and il.lon is not None and r.lat is not None and r.lon is not None else None
        items.append({"id": r.id, "type": r.type, "name": r.name, "capacity": r.capacity, "availability": r.availability, "source": r.source,
                      "last_verified_at": _iso(r.last_verified_at), "stale": stale, "distance_km": dist,
                      "caveat": "Availability is stale or unverified. Confirm before relying on it." if stale else None})
    items.sort(key=lambda x: (x["distance_km"] is None, x["distance_km"] or 0, x["stale"]))
    return {"items": items[:6], "dispatch": "No automatic dispatch exists. Operator approval and an authorised external process are required.",
            "location_grounded": grounded}


@router.get("/resources")
def list_resources(user: User = Depends(require("operator", "coordinator", "admin")), db: Session = Depends(get_db)) -> dict[str, Any]:
    cutoff = datetime.now(UTC) - timedelta(hours=settings.stale_resource_hours)
    out = []
    for r in db.execute(select(Resource)).scalars():
        out.append({"id": r.id, "type": r.type, "name": r.name, "lat": r.lat, "lon": r.lon, "capacity": r.capacity, "availability": r.availability,
                    "source": r.source, "maintainer": r.maintainer, "last_verified_at": _iso(r.last_verified_at),
                    "stale": r.last_verified_at is None or r.last_verified_at.replace(tzinfo=UTC) < cutoff})
    return {"items": out}


@router.post("/resources")
def upsert_resource(body: ResourceIn, user: User = Depends(require("coordinator", "admin")), db: Session = Depends(get_db)) -> dict[str, Any]:
    r = db.get(Resource, body.id) if body.id else None
    r = r or Resource(type=body.type, name=body.name)
    for k, v in body.model_dump(exclude={"id"}).items():
        setattr(r, k, v)
    r.last_verified_at = datetime.now(UTC)
    db.add(r)
    db.flush()
    add_audit(db, user.username, "resource.upserted", "resource", r.id, detail={"availability": r.availability, "capacity": r.capacity})
    db.commit()
    return {"id": r.id}


@router.patch("/resources/{resource_id}/adjust")
def adjust_resource(
    resource_id: str,
    body: dict[str, Any],
    user: User = Depends(require("operator", "coordinator", "admin")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    r = db.get(Resource, resource_id)
    if not r:
        raise HTTPException(404, "Resource not found")
    if "delta" in body and body["delta"] is not None:
        base_cap = r.capacity if r.capacity is not None else 100
        r.capacity = max(0, base_cap + int(body["delta"]))
    if "availability" in body and body["availability"] in ("available", "near_capacity", "limited", "full", "offline"):
        r.availability = str(body["availability"])
    r.last_verified_at = datetime.now(UTC)
    add_audit(db, user.username, "resource.adjusted", "resource", r.id, detail={"capacity": r.capacity, "availability": r.availability})
    db.commit()
    return {"id": r.id, "capacity": r.capacity, "availability": r.availability}


@router.get("/resources/allocations")
def list_allocations(user: User = Depends(require("operator", "coordinator", "supervisor", "admin", "auditor")), db: Session = Depends(get_db)) -> dict[str, Any]:
    rows = db.execute(select(ResourceAllocation).order_by(ResourceAllocation.created_at.desc()).limit(100)).scalars().all()
    return {
        "items": [
            {
                "id": a.id,
                "resource_id": a.resource_id,
                "incident_id": a.incident_id,
                "requested_qty": a.requested_qty,
                "confirmed_qty": a.confirmed_qty,
                "status": a.status,
                "requested_by": a.requested_by,
                "approved_by": a.approved_by,
                "reason": a.reason,
                "created_at": _iso(a.created_at),
            }
            for a in rows
        ]
    }


@router.post("/resources/allocate", status_code=201)
def reserve_resource(body: dict[str, Any], user: User = Depends(require("operator", "coordinator", "supervisor", "admin")), db: Session = Depends(get_db)) -> dict[str, Any]:
    resource_id = str(body.get("resource_id") or "")
    incident_id = str(body.get("incident_id") or "")
    qty = int(body.get("requested_qty") or 0)
    reason = str(body.get("reason") or "").strip()
    if qty <= 0 or len(reason) < 5:
        raise HTTPException(422, "requested_qty > 0 and reason (min 5 chars) required")
    r = db.get(Resource, resource_id)
    if not r:
        raise HTTPException(404, "Resource not found")
    inc = db.get(Incident, incident_id)
    if not inc or inc.is_simulated:
        raise HTTPException(404, "Live incident not found")
    if r.capacity is not None and r.capacity < qty:
        raise HTTPException(409, f"Insufficient capacity ({r.capacity} available, {qty} requested)")
    alloc = ResourceAllocation(
        resource_id=r.id,
        incident_id=inc.id,
        requested_qty=qty,
        status="reserved",
        requested_by=user.username,
        reason=reason,
    )
    db.add(alloc)
    db.flush()
    add_audit(db, user.username, "resource.reserved", "allocation", alloc.id, reason=reason, detail={"resource_id": r.id, "incident_id": inc.id, "qty": qty})
    db.commit()
    return {"id": alloc.id, "status": alloc.status, "requested_qty": alloc.requested_qty}


@router.post("/resources/allocations/{alloc_id}/approve")
def approve_allocation(alloc_id: str, body: dict[str, Any], user: User = Depends(require("coordinator", "supervisor", "admin")), db: Session = Depends(get_db)) -> dict[str, Any]:
    alloc = db.get(ResourceAllocation, alloc_id)
    if not alloc:
        raise HTTPException(404, "Allocation not found")
    if alloc.status != "reserved":
        raise HTTPException(409, f"Allocation is already {alloc.status}")
    if alloc.requested_by == user.username:
        raise HTTPException(403, "Four-eyes rule: approver must differ from requester")
    confirmed = int(body.get("confirmed_qty") or alloc.requested_qty)
    r = db.get(Resource, alloc.resource_id)
    if not r:
        raise HTTPException(404, "Resource not found")
    if r.capacity is not None:
        if r.capacity < confirmed:
            raise HTTPException(409, f"Insufficient capacity ({r.capacity} remaining)")
        r.capacity -= confirmed
        if r.capacity == 0:
            r.availability = "full"
    alloc.confirmed_qty = confirmed
    alloc.status = "approved"
    alloc.approved_by = user.username
    alloc.approved_at = datetime.now(UTC)
    add_audit(db, user.username, "resource.allocation_approved", "allocation", alloc.id, detail={"confirmed_qty": confirmed})
    db.commit()
    return {"id": alloc.id, "status": alloc.status, "confirmed_qty": alloc.confirmed_qty}


# ---- audit, simulation, quality ---------------------------------------------------------------
@router.get("/audit-events")
def audit_events(limit: int = 100, user: User = Depends(require("auditor", "admin")), db: Session = Depends(get_db)) -> dict[str, Any]:
    rows = db.execute(select(AuditEvent).order_by(AuditEvent.id.desc()).limit(min(limit, 500))).scalars().all()
    return {"items": [{"id": e.id, "actor": e.actor, "action": e.action, "entity_type": e.entity_type, "entity_id": e.entity_id,
                       "reason": e.reason, "hash": e.hash[:16], "at": _iso(e.created_at)} for e in rows], "chain": verify_chain(db)}


@router.post("/simulation/run")
def simulation(user: User = Depends(require("admin")), db: Session = Depends(get_db)) -> dict[str, Any]:
    metrics = run_simulation(db)
    add_audit(db, user.username, "simulation.run", "simulation", "synthetic-v1", detail=metrics)
    db.commit()
    return metrics


@router.get("/quality/summary")
def quality_summary(user: User = Depends(require("admin", "auditor")), db: Session = Depends(get_db)) -> dict[str, Any]:
    def count(stmt: Any) -> int:
        return int(db.execute(stmt).scalar_one())

    last = db.execute(select(SimulationRun).order_by(SimulationRun.created_at.desc())).scalars().first()
    pending = count(select(func.count()).select_from(Report).where(Report.processing_state.in_(["received", "processing"])))
    partial = count(select(func.count()).select_from(Report).where(Report.processing_state == "partial"))
    avg = db.execute(select(func.avg(Report.persist_ms)).where(Report.is_simulated.is_(False))).scalar_one()
    return {
        "efficiency": {"queue_backlog": pending, "partial_or_failed_jobs": partial, "avg_persist_ms": round(avg, 2) if avg else None,
                       "reports_total": count(select(func.count()).select_from(Report))},
        "security": {"audit_chain": verify_chain(db), "media_pending_scan": count(select(func.count()).select_from(MediaAsset).where(MediaAsset.scan_status == "pending_scan")),
                     "demo_mode": settings.demo, "default_secret_in_use": settings.secret_key == "dev-only-change-me"},
        "google_services": {"gemini_configured": bool(settings.gemini_api_key), "model": settings.gemini_model if settings.gemini_api_key else None},
        "testing": {"last_simulation": last.metrics if last else None, "last_simulation_at": _iso(last.created_at) if last else None},
        "release_gate": _gate(last.metrics if last else None),
        "note": "CI results (lint, types, tests, vulnerability scans) are published by GitHub Actions, not computed here.",
    }


def _gate(metrics: dict[str, Any] | None) -> dict[str, Any]:
    m = metrics or {}
    checks = {
        "simulation_has_run": metrics is not None,
        "no_critical_false_negatives": metrics is not None and m.get("critical_false_negatives") == 0,
        "no_fabricated_locations": metrics is not None and m.get("fabricated_locations") == 0,
        "no_false_duplicate_suggestions": metrics is not None and m.get("false_duplicate_suggestions") == 0,
        "default_secret_replaced": settings.secret_key != "dev-only-change-me",
        "demo_mode_off": not settings.demo,
    }
    return {"checks": checks, "ready": all(checks.values())}
