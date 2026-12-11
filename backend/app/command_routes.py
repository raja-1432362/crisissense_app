"""Rank-2 Crisis-Sense features: SSE live stream, Command Copilot, SitRep, Weather & SMS Gateway."""
from __future__ import annotations

import asyncio
import json
import logging
import urllib.request
from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, BackgroundTasks, Depends
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .config import settings
from .db import SessionLocal, get_db
from .deps import require
from .models import ApprovalRequest, Incident, Report, Resource, User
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
                "You are CrisisSense Command Copilot. Answer ONLY using the JSON facts below. "
                "Never invent counts, locations, or dispatch confirmations.\n"
                f"FACTS: {json.dumps(facts)}\nQUESTION: {body.question}"
            )
            resp = client.models.generate_content(model=settings.gemini_model, contents=prompt)
            if resp.text:
                answer = resp.text.strip()
                provider = f"gemini:{settings.gemini_model}"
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
def india_weather(lat: float = 22.07, lon: float = 88.07, label: str = "Haldia / Coastal IN") -> dict[str, Any]:
    """Fetch live Open-Meteo weather for an Indian coordinate (no API key required)."""
    url = (
        f"https://api.open-meteo.com/v1/forecast?latitude={lat}&longitude={lon}"
        "&current=temperature_2m,wind_speed_10m,precipitation,weather_code"
    )
    try:
        with urllib.request.urlopen(url, timeout=4) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        cur = data.get("current", {})
        return {
            "label": label,
            "temperature_c": cur.get("temperature_2m"),
            "wind_kmh": cur.get("wind_speed_10m"),
            "precipitation_mm": cur.get("precipitation"),
            "source": "Open-Meteo live",
        }
    except Exception:
        return {"label": label, "temperature_c": None, "wind_kmh": None, "precipitation_mm": None, "source": "unavailable (offline)"}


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
