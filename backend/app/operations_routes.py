"""Rescue Team & Field Operations module (Section 12 & 14): human-approved team assignment & check-ins."""
from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from .db import get_db
from .deps import require
from .models import FieldUpdate, Incident, ResponseTeam, User
from .mongo_store import mirror_document
from .services.audit import add_audit

operations_router = APIRouter(prefix="/api/v1")

TEAM_STATUSES = (
    "available",
    "assigned",
    "mobilizing",
    "en_route",
    "on_site",
    "active",
    "returning",
    "unavailable",
)


class TeamCreateIn(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    unit_type: str = Field(default="rescue", max_length=40)
    district: str = Field(default="National", max_length=80)
    home_base: str = Field(default="Staging Hub", max_length=120)
    lead_name: str = Field(default="Team Lead", max_length=80)
    member_count: int = Field(default=4, ge=1, le=200)
    capabilities: str = Field(default="Swift-water & first aid", max_length=240)


class TeamAssignIn(BaseModel):
    incident_id: str | None = None
    reason: str = Field(min_length=5, max_length=500)


class TeamCheckinIn(BaseModel):
    status: str = Field(min_length=2, max_length=24)
    note: str = Field(min_length=3, max_length=1000)
    hazard_flag: bool = False


@operations_router.get("/teams")
def list_teams(
    user: User = Depends(require("operator", "coordinator", "supervisor", "admin", "auditor")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    rows = db.execute(select(ResponseTeam).order_by(ResponseTeam.created_at.desc())).scalars().all()
    return {
        "items": [
            {
                "id": t.id,
                "name": t.name,
                "unit_type": t.unit_type,
                "district": t.district,
                "home_base": t.home_base,
                "lead_name": t.lead_name,
                "member_count": t.member_count,
                "capabilities": t.capabilities,
                "status": t.status,
                "assigned_incident_id": t.assigned_incident_id,
                "last_checkin_at": t.last_checkin_at.isoformat() if t.last_checkin_at else None,
            }
            for t in rows
        ]
    }


@operations_router.post("/teams", status_code=201)
def create_team(
    body: TeamCreateIn,
    user: User = Depends(require("coordinator", "supervisor", "admin")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    team = ResponseTeam(
        name=body.name.strip(),
        unit_type=body.unit_type.strip(),
        district=body.district.strip(),
        home_base=body.home_base.strip(),
        lead_name=body.lead_name.strip(),
        member_count=body.member_count,
        capabilities=body.capabilities.strip(),
        status="available",
    )
    db.add(team)
    db.flush()
    add_audit(db, user.username, "team.created", "team", team.id, detail={"name": team.name, "unit_type": team.unit_type})
    db.commit()
    mirror_document(
        "response_teams",
        team.id,
        {"name": team.name, "unit_type": team.unit_type, "district": team.district, "status": team.status},
    )
    return {"id": team.id, "status": team.status}


@operations_router.post("/teams/{team_id}/assign")
def assign_team(
    team_id: str,
    body: TeamAssignIn,
    user: User = Depends(require("operator", "coordinator", "supervisor", "admin")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    team = db.get(ResponseTeam, team_id)
    if not team:
        raise HTTPException(404, "Response team not found")

    if body.incident_id is None:
        prev = team.assigned_incident_id
        team.assigned_incident_id = None
        team.status = "available"
        add_audit(db, user.username, "team.released", "team", team.id, reason=body.reason, detail={"previous_incident_id": prev})
        db.commit()
        return {"id": team.id, "status": team.status, "assigned_incident_id": None}

    if team.assigned_incident_id and team.assigned_incident_id != body.incident_id:
        raise HTTPException(409, f"Team already assigned to incident {team.assigned_incident_id[:8]}. Release first.")

    inc = db.get(Incident, body.incident_id)
    if not inc:
        raise HTTPException(404, "Incident not found")

    team.assigned_incident_id = inc.id
    team.status = "assigned"
    add_audit(
        db,
        user.username,
        "team.assigned",
        "team",
        team.id,
        reason=body.reason,
        detail={"incident_id": inc.id},
    )
    db.commit()
    return {"id": team.id, "status": team.status, "assigned_incident_id": inc.id}


@operations_router.post("/teams/{team_id}/checkin")
def team_checkin(
    team_id: str,
    body: TeamCheckinIn,
    user: User = Depends(require("operator", "coordinator", "supervisor", "admin")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    team = db.get(ResponseTeam, team_id)
    if not team:
        raise HTTPException(404, "Response team not found")
    if body.status not in TEAM_STATUSES:
        raise HTTPException(422, f"Invalid team status. Must be one of: {', '.join(TEAM_STATUSES)}")

    now = datetime.now(UTC)
    team.status = body.status
    team.last_checkin_at = now
    if body.status in ("available", "unavailable"):
        team.assigned_incident_id = None

    upd = FieldUpdate(
        team_id=team.id,
        incident_id=team.assigned_incident_id,
        actor=user.username,
        status=body.status,
        note=body.note.strip(),
        hazard_flag=body.hazard_flag,
    )
    db.add(upd)
    add_audit(
        db,
        user.username,
        "team.checkin",
        "team",
        team.id,
        detail={"status": body.status, "hazard_flag": body.hazard_flag, "incident_id": team.assigned_incident_id},
    )
    db.commit()
    return {"id": upd.id, "team_status": team.status, "checked_in_at": now.isoformat()}


@operations_router.get("/teams/{team_id}/updates")
def list_team_updates(
    team_id: str,
    user: User = Depends(require("operator", "coordinator", "supervisor", "admin", "auditor")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    rows = db.execute(select(FieldUpdate).where(FieldUpdate.team_id == team_id).order_by(FieldUpdate.created_at.desc()).limit(30)).scalars().all()
    return {
        "items": [
            {
                "id": u.id,
                "status": u.status,
                "note": u.note,
                "hazard_flag": u.hazard_flag,
                "actor": u.actor,
                "incident_id": u.incident_id,
                "at": u.created_at.isoformat(),
            }
            for u in rows
        ]
    }
