"""Rank-2 Crisis-Sense features: SSE live stream, Command Copilot, SitRep, Weather & SMS Gateway."""
from __future__ import annotations

import asyncio
import json
import logging
import urllib.request
from datetime import UTC, datetime, timedelta
from typing import Any

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .config import settings
from .db import SessionLocal, get_db
from .deps import require
from .models import Advisory, ApprovalRequest, EvacuationRequest, Incident, Report, Resource, User
from .mongo_store import mirror_document
from .schemas import ReportIn
from .services.audit import add_audit
from .services.ingest import ingest, run_pipeline

command_router = APIRouter(prefix="/api/v1")


class CommandChatIn(BaseModel):
    question: str = Field(min_length=2, max_length=1000)


class SmsGatewayIn(BaseModel):
    sender: str = Field(min_length=4, max_length=32)
    body: str = Field(min_length=2, max_length=1600)
    place_id: str | None = None


@command_router.get("/stream")
async def realtime_stream(user: User = Depends(require("operator", "supervisor", "admin", "auditor"))):
    """Server-Sent Events stream for live control-room updates."""

    async def event_gen():
        last_sig = ""
        for _ in range(120):
            with SessionLocal() as db:
                total = int(db.execute(select(func.count()).select_from(Incident).where(Incident.is_simulated.is_(False))).scalar_one())
                crit = int(
                    db.execute(
                        select(func.count()).select_from(Incident).where(
                            Incident.is_simulated.is_(False),
                            Incident.current_priority == "critical",
                            Incident.status.notin_(["closed", "rejected"]),
                        )
                    ).scalar_one()
                )
                sig = f"{total}:{crit}"
            if sig != last_sig:
                last_sig = sig
                payload = json.dumps({"type": "queue_sync", "total": total, "critical": crit, "at": datetime.now(UTC).isoformat()})
                yield f"data: {payload}\n\n"
            else:
                yield f": heartbeat {datetime.now(UTC).isoformat()}\n\n"
            await asyncio.sleep(3)

    return StreamingResponse(event_gen(), media_type="text/event-stream")


@command_router.post("/command/chat")
def command_copilot(
    body: CommandChatIn,
    user: User = Depends(require("operator", "supervisor", "admin")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Grounded AI Command Copilot answering questions from live database state only."""
    incidents = db.execute(
        select(Incident).where(Incident.is_simulated.is_(False), Incident.status.notin_(["closed", "rejected"]))
    ).scalars().all()
    by_prio = {p: sum(1 for i in incidents if i.current_priority == p) for p in ("critical", "high", "medium", "low")}
    unclaimed_crit = [i for i in incidents if i.current_priority == "critical" and not i.claimed_by]
    pending_approvals = int(
        db.execute(select(func.count()).select_from(ApprovalRequest).where(ApprovalRequest.status == "pending")).scalar_one()
    )
    resources = db.execute(select(Resource)).scalars().all()

    unclaimed_ids = [i.id[:8] for i in unclaimed_crit[:5]]
    facts: dict[str, Any] = {
        "active_incidents": len(incidents),
        "by_priority": by_prio,
        "unclaimed_critical_count": len(unclaimed_crit),
        "unclaimed_critical_ids": unclaimed_ids,
        "pending_four_eyes_approvals": pending_approvals,
        "resources_total": len(resources),
    }

    q_low = body.question.lower()
    if any(k in q_low for k in ("who are you", "what are you", "help", "what can you")):
        answer = (
            "I am CrisisSense Command Copilot (grounded strictly in live database records). "
            f"Currently tracking {len(incidents)} active live incidents "
            f"(Critical: {by_prio['critical']}, High: {by_prio['high']}, Medium: {by_prio['medium']}, Low: {by_prio['low']}), "
            f"{pending_approvals} pending approvals, and {len(resources)} tracked resources."
        )
    elif any(k in q_low for k in ("flood", "fire", "cyclone", "collapse", "medical", "trapped", "earthquake")):
        matched = [
            i for i in incidents
            if i.category.lower() in q_low or any(w in q_low for w in (i.category.lower(),))
        ]
        if matched:
            top = ", ".join(f"[{m.id[:8]}] {m.current_priority.upper()} {m.category} ({m.region or 'IN'})" for m in matched[:5])
            answer = f"Found {len(matched)} matching active incident(s): {top}."
        else:
            answer = (
                f"No active live incidents match '{body.question.strip()}' right now "
                f"(total active live incidents: {len(incidents)})."
            )
    elif any(k in q_low for k in ("resource", "shelter", "hospital", "boat", "ambulance")):
        if resources:
            top_r = ", ".join(f"{r.name} ({r.type}: {r.availability}, cap {r.capacity})" for r in resources[:5])
            answer = f"Tracked resources ({len(resources)}): {top_r}."
        else:
            answer = "No resources are currently registered in the live database."
    else:
        answer = (
            f"Active live incidents: {len(incidents)} "
            f"(Critical: {by_prio['critical']}, High: {by_prio['high']}, Medium: {by_prio['medium']}, Low: {by_prio['low']}). "
            f"Unclaimed Critical: {len(unclaimed_crit)}"
            + (f" [{', '.join(unclaimed_ids)}]" if unclaimed_crit else "")
            + f". Pending four-eyes approvals: {pending_approvals}. Resources tracked: {len(resources)}."
        )
    provider = "deterministic:db_grounded"

    if settings.gemini_api_key:
        try:
            from google import genai

            client = genai.Client(api_key=settings.gemini_api_key)
            prompt = (
                "You are CrisisSense Command Copilot, an emergency operations AI assistant. "
                "Answer the operator's question concisely and helpfully, grounded ONLY in the JSON facts below. "
                "Never invent counts, locations, or dispatch confirmations.\n"
                f"FACTS: {json.dumps(facts)}\nQUESTION: {body.question}"
            )
            models_to_try = [settings.gemini_model]
            if "gemini-3.5-flash-lite" not in models_to_try:
                models_to_try.append("gemini-3.5-flash-lite")
            for mdl in models_to_try:
                try:
                    resp = client.models.generate_content(model=mdl, contents=prompt)
                    if resp.text:
                        answer = resp.text.strip()
                        provider = f"gemini:{mdl}"
                        break
                except Exception as exc:
                    logging.getLogger("crisissense.copilot").warning("Gemini model %s failed: %s", mdl, type(exc).__name__)
        except Exception as exc:
            logging.getLogger("crisissense.copilot").warning("Gemini copilot fallback: %s", type(exc).__name__)

    add_audit(db, user.username, "copilot.queried", "command", "copilot", detail={"provider": provider})
    db.commit()
    return {"answer": answer, "facts": facts, "provider": provider}


@command_router.post("/sitrep")
def generate_sitrep(
    user: User = Depends(require("operator", "supervisor", "admin", "auditor")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Generate a structured Situation Report (SitRep) from live database state."""
    incidents = db.execute(
        select(Incident).where(Incident.is_simulated.is_(False), Incident.status.notin_(["closed", "rejected"]))
    ).scalars().all()
    crit = [i for i in incidents if i.current_priority == "critical"]
    high = [i for i in incidents if i.current_priority == "high"]
    now = datetime.now(UTC).isoformat()

    lines = [
        f"CRISISSENSE // SITUATION REPORT (GENERATED {now})",
        f"Prepared by: {user.username} ({user.role}) | Notice: Decision-support summary; not a dispatch order.",
        f"Active Incidents: {len(incidents)} | Critical: {len(crit)} | High: {len(high)}",
        "",
        "CRITICAL PRIORITY ITEMS:",
    ]
    if not crit:
        lines.append("- None active.")
    for i in crit[:10]:
        rep = db.get(Report, i.primary_report_id)
        snippet = (rep.original_text[:90] if rep else "") if user.role != "auditor" else "[REDACTED]"
        lines.append(f"- [{i.id[:8]}] {i.category.upper()} ({i.region or 'IN'}) | status={i.status} | claimed={i.claimed_by or 'unassigned'} | {snippet}")

    add_audit(db, user.username, "sitrep.generated", "sitrep", "live")
    db.commit()
    return {"generated_at": now, "title": "CrisisSense Situation Report", "text": "\n".join(lines), "active_count": len(incidents)}


@command_router.get("/weather")
def india_weather(lat: float = 22.07, lon: float = 88.07, label: str = "Coastal & Inland IN") -> dict[str, Any]:
    """Fetch live Open-Meteo weather for an Indian coordinate (no API key required)."""
    url = (
        f"https://api.open-meteo.com/v1/forecast?latitude={lat}&longitude={lon}"
        "&current=temperature_2m,wind_speed_10m,precipitation,surface_pressure,weather_code"
    )
    try:
        with urllib.request.urlopen(url, timeout=4) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        cur = data.get("current", {})
        rain = float(cur.get("precipitation") or 0.0)
        wind = float(cur.get("wind_speed_10m") or 0.0)
        risk = "High Risk" if rain >= 15 or wind >= 45 else ("Moderate Risk" if rain >= 4 or wind >= 25 else "Low Risk")
        return {
            "label": label,
            "temperature_c": cur.get("temperature_2m"),
            "wind_kmh": cur.get("wind_speed_10m"),
            "precipitation_mm": cur.get("precipitation"),
            "pressure_hpa": cur.get("surface_pressure"),
            "flood_risk": risk,
            "source": "Open-Meteo live",
        }
    except Exception:
        return {
            "label": label,
            "temperature_c": None,
            "wind_kmh": None,
            "precipitation_mm": None,
            "pressure_hpa": None,
            "flood_risk": "Unknown",
            "source": "unavailable (offline)",
        }


class AdvisoryIn(BaseModel):
    zone: str = Field(min_length=2, max_length=120)
    severity: str = Field(default="orange")
    headline_en: str = Field(min_length=4, max_length=240)
    instructions_en: str = Field(min_length=4, max_length=2000)
    headline_hi: str = Field(default="", max_length=240)
    headline_bn: str = Field(default="", max_length=240)


@command_router.get("/advisories")
def list_advisories(db: Session = Depends(get_db)) -> dict[str, Any]:
    rows = db.execute(select(Advisory).order_by(Advisory.created_at.desc()).limit(50)).scalars().all()
    return {
        "items": [
            {
                "id": a.id,
                "zone": a.zone,
                "severity": a.severity,
                "headline_en": a.headline_en,
                "instructions_en": a.instructions_en,
                "headline_hi": a.headline_hi,
                "headline_bn": a.headline_bn,
                "active": a.active,
                "published_by": a.published_by,
                "created_at": a.created_at.isoformat(),
            }
            for a in rows
        ]
    }


@command_router.post("/advisories", status_code=201)
def create_advisory(
    body: AdvisoryIn,
    user: User = Depends(require("operator", "supervisor", "admin")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    adv = Advisory(
        zone=body.zone.strip(),
        severity=body.severity if body.severity in ("red", "orange", "yellow") else "orange",
        headline_en=body.headline_en.strip(),
        instructions_en=body.instructions_en.strip(),
        headline_hi=body.headline_hi.strip(),
        headline_bn=body.headline_bn.strip(),
        active=True,
        published_by=f"{user.username} ({user.role})",
    )
    db.add(adv)
    db.flush()
    add_audit(db, user.username, "advisory.published", "advisory", adv.id, detail={"zone": adv.zone, "severity": adv.severity})
    db.commit()
    mirror_document(
        "advisories",
        adv.id,
        {
            "zone": adv.zone,
            "severity": adv.severity,
            "headline_en": adv.headline_en,
            "instructions_en": adv.instructions_en,
            "headline_hi": adv.headline_hi,
            "headline_bn": adv.headline_bn,
            "active": adv.active,
            "published_by": adv.published_by,
            "created_at": adv.created_at.isoformat(),
        },
    )
    return {"id": adv.id, "active": adv.active}


@command_router.patch("/advisories/{advisory_id}/toggle")
def toggle_advisory(
    advisory_id: str,
    user: User = Depends(require("operator", "supervisor", "admin")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    adv = db.get(Advisory, advisory_id)
    if not adv:
        raise HTTPException(404, "Advisory not found")
    adv.active = not adv.active
    add_audit(db, user.username, "advisory.toggled", "advisory", adv.id, detail={"active": adv.active})
    db.commit()
    return {"id": adv.id, "active": adv.active}


@command_router.get("/analytics/overview")
def analytics_overview(
    user: User = Depends(require("operator", "supervisor", "admin", "auditor")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """24-hour urgency breakdown and hourly intake rate from live incidents."""
    now = datetime.now(UTC)
    since = now - timedelta(hours=23)
    rows = db.execute(select(Incident).where(Incident.is_simulated.is_(False))).scalars().all()
    by_priority = {"critical": 0, "high": 0, "medium": 0, "low": 0}
    buckets: dict[str, dict[str, int]] = {}
    for offset in range(24):
        hr = (since + timedelta(hours=offset)).strftime("%H:00")
        buckets[hr] = {"critical": 0, "high": 0, "medium": 0, "low": 0, "total": 0}

    for inc in rows:
        p = inc.current_priority if inc.current_priority in by_priority else "low"
        by_priority[p] += 1
        created = inc.created_at.replace(tzinfo=UTC) if inc.created_at.tzinfo is None else inc.created_at
        if created >= since:
            hr = created.strftime("%H:00")
            if hr in buckets:
                buckets[hr][p] += 1
                buckets[hr]["total"] += 1

    series = [{"hour": k, **v} for k, v in buckets.items()]
    return {"total_live": len(rows), "by_priority": by_priority, "hourly": series}


class EvacuationIn(BaseModel):
    incident_id: str | None = None
    zone: str = Field(min_length=2, max_length=120)
    pickup_point: str = Field(min_length=2, max_length=200)
    destination_shelter: str = Field(min_length=2, max_length=200)
    people_count: int | None = Field(default=None, ge=1, le=5000)
    vulnerable_notes: str = Field(default="", max_length=300)
    transport_needed: str = Field(default="boat_or_bus", max_length=60)


@command_router.get("/evacuations")
def list_evacuations(
    user: User = Depends(require("operator", "coordinator", "supervisor", "admin", "auditor")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    rows = db.execute(select(EvacuationRequest).order_by(EvacuationRequest.created_at.desc()).limit(100)).scalars().all()
    return {
        "items": [
            {
                "id": e.id,
                "incident_id": e.incident_id,
                "zone": e.zone,
                "pickup_point": e.pickup_point,
                "destination_shelter": e.destination_shelter,
                "people_count": e.people_count,
                "vulnerable_notes": e.vulnerable_notes,
                "transport_needed": e.transport_needed,
                "status": e.status,
                "requested_by": e.requested_by,
                "approved_by": e.approved_by,
                "created_at": e.created_at.isoformat(),
            }
            for e in rows
        ]
    }


@command_router.post("/evacuations", status_code=201)
def create_evacuation(
    body: EvacuationIn,
    user: User = Depends(require("operator", "coordinator", "supervisor", "admin")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    ev = EvacuationRequest(
        incident_id=body.incident_id,
        zone=body.zone.strip(),
        pickup_point=body.pickup_point.strip(),
        destination_shelter=body.destination_shelter.strip(),
        people_count=body.people_count,
        vulnerable_notes=body.vulnerable_notes.strip(),
        transport_needed=body.transport_needed.strip(),
        status="requested",
        requested_by=user.username,
    )
    db.add(ev)
    db.flush()
    add_audit(db, user.username, "evacuation.requested", "evacuation", ev.id, detail={"zone": ev.zone})
    db.commit()
    return {"id": ev.id, "status": ev.status}


@command_router.patch("/evacuations/{evac_id}/status")
def update_evacuation_status(
    evac_id: str,
    body: dict[str, Any],
    user: User = Depends(require("operator", "coordinator", "supervisor", "admin")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    ev = db.get(EvacuationRequest, evac_id)
    if not ev:
        raise HTTPException(404, "Evacuation request not found")
    new_status = str(body.get("status") or "")
    if new_status not in ("approved", "in_transit", "completed", "cancelled"):
        raise HTTPException(422, "Invalid evacuation status")
    if new_status == "approved" and not ev.approved_by:
        ev.approved_by = user.username
    ev.status = new_status
    add_audit(db, user.username, "evacuation.status_changed", "evacuation", ev.id, detail={"status": new_status})
    db.commit()
    return {"id": ev.id, "status": ev.status, "approved_by": ev.approved_by}


@command_router.post("/sms-gateway", status_code=201)
def sms_gateway_ingest(
    body: SmsGatewayIn,
    bg: BackgroundTasks,
    user: User = Depends(require("operator", "supervisor", "admin")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Ingest a raw SMS gateway message through the full security + AI/rules pipeline."""
    key = f"sms-{abs(hash(body.sender + body.body)) % 10**10}-{int(datetime.now(UTC).timestamp())}"
    rep_in = ReportIn(
        idempotency_key=key,
        text=f"[SMS from {body.sender}] {body.body}",
        confirmed_place_id=body.place_id,
        source_device="sms-gateway",
    )
    report, created = ingest(db, rep_in)
    if created:
        bg.add_task(run_pipeline, report.id)
    add_audit(db, user.username, "sms.ingested", "report", report.id)
    db.commit()
    return {"report_id": report.id, "receipt_ref": report.receipt_ref, "created": created}
