"""Field response teams and assignments (spec §12, §14).

Design rules enforced here:
* A suggestion never dispatches anything. An assignment starts as ``proposed`` and becomes
  ``approved`` only when a *different* authorised human approves it (four-eyes).
* A team holds at most one active assignment - enforced by a partial unique index in the
  database as well as by checks here, so concurrent approvals cannot double-book a team.
* Progress events are recorded by control-room staff on behalf of the field (manual check-in
  is explicitly supported when connectivity is poor). Timestamps are system-generated.
* Unknown values stay unknown: ``member_count`` is NULL unless someone supplies it.
"""
from __future__ import annotations

from datetime import UTC, datetime
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .db import get_db
from .deps import require
from .models import ACTIVE_ASSIGNMENT_STATES, Incident, ResponseTeam, TeamAssignment, User
from .services.audit import add_audit

team_router = APIRouter(prefix="/api/v1")

READ_ROLES = ("operator", "supervisor", "coordinator", "admin", "auditor")
MANAGE_ROLES = ("coordinator", "supervisor", "admin")
PROPOSE_ROLES = ("operator", "supervisor", "coordinator")
APPROVE_ROLES = ("supervisor", "coordinator")
PROGRESS_ROLES = ("operator", "supervisor", "coordinator")

TEAM_KINDS = ("rescue", "medical", "fire", "relief", "engineering", "other")
BLOCKED_INCIDENT_STATES = ("closed", "rejected")

# assignment lifecycle: current -> allowed next
ASSIGNMENT_FLOW: dict[str, tuple[str, ...]] = {
    "proposed": ("approved", "declined", "cancelled"),
    "approved": ("acknowledged", "cancelled"),
    "acknowledged": ("en_route", "cancelled"),
    "en_route": ("on_site", "cancelled"),
    "on_site": ("completed", "cancelled"),
    "completed": (),
    "declined": (),
    "cancelled": (),
}
# team status implied by an assignment event
TEAM_STATUS_FOR_EVENT = {
    "approved": "assigned", "acknowledged": "mobilizing", "en_route": "en_route",
    "on_site": "on_site", "completed": "returning",
}


class TeamIn(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    kind: Literal["rescue", "medical", "fire", "relief", "engineering", "other"] = "rescue"
    region: str | None = Field(default=None, max_length=80)
    base_label: str | None = Field(default=None, max_length=200)
    base_lat: float | None = Field(default=None, ge=-90, le=90)
    base_lon: float | None = Field(default=None, ge=-180, le=180)
    capabilities: list[str] = Field(default_factory=list, max_length=30)
    member_count: int | None = Field(default=None, ge=0, le=10000)
    supervisor: str | None = Field(default=None, max_length=80)


class TeamPatch(BaseModel):
    kind: Literal["rescue", "medical", "fire", "relief", "engineering", "other"] | None = None
    region: str | None = Field(default=None, max_length=80)
    base_label: str | None = Field(default=None, max_length=200)
    capabilities: list[str] | None = Field(default=None, max_length=30)
    member_count: int | None = Field(default=None, ge=0, le=10000)
    supervisor: str | None = Field(default=None, max_length=80)


class TeamStatusIn(BaseModel):
    status: Literal["available", "unavailable"]
    reason: str = Field(min_length=5, max_length=500)


class ProposeIn(BaseModel):
    team_id: str
    objective: str = Field(min_length=5, max_length=1000)
    proposal_source: Literal["operator", "ai_suggestion"] = "operator"


class DecisionIn(BaseModel):
    decision: Literal["approve", "decline"]
    reason: str = Field(min_length=5, max_length=1000)


class ProgressIn(BaseModel):
    event: Literal["acknowledged", "en_route", "on_site", "completed", "cancelled"]
    note: str | None = Field(default=None, max_length=1000)
    source: Literal["control_room", "manual_checkin"] = "control_room"


def _iso(d: datetime | None) -> str | None:
    return d.isoformat() if d else None


def _active_assignment(db: Session, team_id: str) -> TeamAssignment | None:
    return db.execute(
        select(TeamAssignment).where(TeamAssignment.team_id == team_id, TeamAssignment.status.in_(ACTIVE_ASSIGNMENT_STATES))
    ).scalars().first()


def assignment_view(a: TeamAssignment, team_name: str | None = None) -> dict[str, Any]:
    return {
        "id": a.id, "incident_id": a.incident_id, "team_id": a.team_id, "team_name": team_name, "status": a.status,
        "objective": a.objective, "proposed_by": a.proposed_by, "proposal_source": a.proposal_source,
        "decided_by": a.decided_by, "decision_reason": a.decision_reason,
        "allowed_next": list(ASSIGNMENT_FLOW.get(a.status, ())),
        "created_at": _iso(a.created_at), "approved_at": _iso(a.approved_at), "acknowledged_at": _iso(a.acknowledged_at),
        "en_route_at": _iso(a.en_route_at), "on_site_at": _iso(a.on_site_at), "closed_at": _iso(a.closed_at),
        "last_update_by": a.last_update_by, "last_update_note": a.last_update_note, "last_update_source": a.last_update_source,
    }


def team_view(db: Session, t: ResponseTeam) -> dict[str, Any]:
    cur = _active_assignment(db, t.id)
    return {
        "id": t.id, "name": t.name, "kind": t.kind, "region": t.region, "base_label": t.base_label,
        "base_lat": t.base_lat, "base_lon": t.base_lon, "capabilities": t.capabilities, "member_count": t.member_count,
        "supervisor": t.supervisor, "status": t.status, "status_changed_at": _iso(t.status_changed_at),
        "status_changed_by": t.status_changed_by, "created_at": _iso(t.created_at),
        "current_assignment": assignment_view(cur, t.name) if cur else None,
    }


def assignments_for_incident(db: Session, incident_id: str) -> list[dict[str, Any]]:
    rows = db.execute(
        select(TeamAssignment, ResponseTeam.name)
        .join(ResponseTeam, ResponseTeam.id == TeamAssignment.team_id)
        .where(TeamAssignment.incident_id == incident_id)
        .order_by(TeamAssignment.created_at)
    ).all()
    return [assignment_view(a, name) for a, name in rows]


def _scoped_incident(db: Session, user: User, incident_id: str) -> Incident:
    inc = db.get(Incident, incident_id)
    if not inc:
        raise HTTPException(404, "Incident not found")
    if user.scope_region and user.scope_region != "*" and inc.region != user.scope_region:
        raise HTTPException(403, "Incident is outside your assigned region scope")
    return inc


def _set_team_status(t: ResponseTeam, status: str, actor: str) -> None:
    t.status = status
    t.status_changed_at = datetime.now(UTC)
    t.status_changed_by = actor


# ---- teams ------------------------------------------------------------------------------------

@team_router.get("/teams")
def list_teams(
    status: str | None = None, region: str | None = None, kind: str | None = None,
    user: User = Depends(require(*READ_ROLES)), db: Session = Depends(get_db),
) -> dict[str, Any]:
    stmt = select(ResponseTeam).order_by(ResponseTeam.name)
    if status:
        stmt = stmt.where(ResponseTeam.status == status)
    if kind:
        stmt = stmt.where(ResponseTeam.kind == kind)
    if region:
        stmt = stmt.where(ResponseTeam.region == region)
    elif user.scope_region and user.scope_region != "*":
        stmt = stmt.where(ResponseTeam.region == user.scope_region)
    items = [team_view(db, t) for t in db.execute(stmt).scalars().all()]
    return {"total": len(items), "items": items}


@team_router.post("/teams", status_code=201)
def create_team(body: TeamIn, user: User = Depends(require(*MANAGE_ROLES)), db: Session = Depends(get_db)) -> dict[str, Any]:
    if user.scope_region and user.scope_region != "*" and body.region != user.scope_region:
        raise HTTPException(403, "You can only create teams inside your assigned region")
    if db.execute(select(ResponseTeam).where(ResponseTeam.name == body.name)).scalars().first():
        raise HTTPException(409, "A team with this name already exists")
    team = ResponseTeam(**body.model_dump(), created_by=user.username, status_changed_by=user.username)
    db.add(team)
    db.flush()
    add_audit(db, user.username, "team.created", "team", team.id, detail={"name": team.name, "kind": team.kind})
    db.commit()
    return team_view(db, team)


@team_router.patch("/teams/{team_id}")
def update_team(team_id: str, body: TeamPatch, user: User = Depends(require(*MANAGE_ROLES)), db: Session = Depends(get_db)) -> dict[str, Any]:
    team = db.get(ResponseTeam, team_id)
    if not team:
        raise HTTPException(404, "Team not found")
    if user.scope_region and user.scope_region != "*" and team.region != user.scope_region:
        raise HTTPException(403, "Team is outside your assigned region scope")
    changes = body.model_dump(exclude_unset=True)
    for k, v in changes.items():
        setattr(team, k, v)
    add_audit(db, user.username, "team.updated", "team", team.id, detail={"fields": sorted(changes)})
    db.commit()
    return team_view(db, team)


@team_router.post("/teams/{team_id}/status")
def set_team_availability(team_id: str, body: TeamStatusIn, user: User = Depends(require(*APPROVE_ROLES)), db: Session = Depends(get_db)) -> dict[str, Any]:
    """Manual availability only. Operational states (assigned..returning) follow the assignment."""
    team = db.get(ResponseTeam, team_id)
    if not team:
        raise HTTPException(404, "Team not found")
    if user.scope_region and user.scope_region != "*" and team.region != user.scope_region:
        raise HTTPException(403, "Team is outside your assigned region scope")
    if _active_assignment(db, team.id) is not None:
        raise HTTPException(409, "Team has an active assignment; complete or cancel it first")
    if team.status == body.status:
        raise HTTPException(409, f"Team is already '{team.status}'")
    before = team.status
    _set_team_status(team, body.status, user.username)
    add_audit(db, user.username, "team.availability", "team", team.id, reason=body.reason, detail={"before": before, "after": body.status})
    db.commit()
    return team_view(db, team)


# ---- assignments ------------------------------------------------------------------------------

@team_router.get("/assignments")
def list_assignments(
    status: str | None = None, limit: int = 100,
    user: User = Depends(require(*READ_ROLES)), db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Assignments across incidents (e.g. everything awaiting approval), limited to the caller's region scope."""
    limit = max(1, min(limit, 200))
    stmt = (
        select(TeamAssignment, ResponseTeam.name)
        .join(ResponseTeam, ResponseTeam.id == TeamAssignment.team_id)
        .join(Incident, Incident.id == TeamAssignment.incident_id)
        .where(Incident.is_simulated.is_(False))
    )
    if user.scope_region and user.scope_region != "*":
        stmt = stmt.where(Incident.region == user.scope_region)
    if status:
        stmt = stmt.where(TeamAssignment.status == status)
    rows = db.execute(stmt.order_by(TeamAssignment.created_at.desc()).limit(limit)).all()
    return {"items": [assignment_view(a, name) for a, name in rows]}


@team_router.get("/incidents/{incident_id}/assignments")
def incident_assignments(incident_id: str, user: User = Depends(require(*READ_ROLES)), db: Session = Depends(get_db)) -> dict[str, Any]:
    _scoped_incident(db, user, incident_id)
    return {"items": assignments_for_incident(db, incident_id)}


@team_router.post("/incidents/{incident_id}/assignments", status_code=201)
def propose_assignment(incident_id: str, body: ProposeIn, user: User = Depends(require(*PROPOSE_ROLES)), db: Session = Depends(get_db)) -> dict[str, Any]:
    inc = _scoped_incident(db, user, incident_id)
    if inc.is_simulated:
        raise HTTPException(409, "Simulated incidents cannot enter live assignment workflows")
    if inc.status in BLOCKED_INCIDENT_STATES:
        raise HTTPException(409, f"Cannot assign a team to a {inc.status} incident; reopen it first")
    team = db.get(ResponseTeam, body.team_id)
    if not team:
        raise HTTPException(404, "Team not found")
    if team.status == "unavailable":
        raise HTTPException(409, "Team is marked unavailable")
    dup = db.execute(
        select(TeamAssignment).where(
            TeamAssignment.incident_id == inc.id, TeamAssignment.team_id == team.id,
            TeamAssignment.status.in_(("proposed", *ACTIVE_ASSIGNMENT_STATES)),
        )
    ).scalars().first()
    if dup:
        raise HTTPException(409, f"This team already has a {dup.status} assignment on this incident")
    a = TeamAssignment(incident_id=inc.id, team_id=team.id, objective=body.objective,
                       proposed_by=user.username, proposal_source=body.proposal_source)
    db.add(a)
    db.flush()
    add_audit(db, user.username, "assignment.proposed", "incident", inc.id,
              detail={"assignment_id": a.id, "team": team.name, "source": body.proposal_source})
    db.commit()
    return assignment_view(a, team.name)


@team_router.post("/assignments/{assignment_id}/decision")
def decide_assignment(assignment_id: str, body: DecisionIn, user: User = Depends(require(*APPROVE_ROLES)), db: Session = Depends(get_db)) -> dict[str, Any]:
    a = db.get(TeamAssignment, assignment_id)
    if not a:
        raise HTTPException(404, "Assignment not found")
    inc = _scoped_incident(db, user, a.incident_id)
    team = db.get(ResponseTeam, a.team_id)
    assert team is not None
    if a.status != "proposed":
        raise HTTPException(409, f"Assignment is already {a.status}")
    if a.proposed_by == user.username:
        raise HTTPException(403, "Four-eyes rule: the approver must differ from the proposer")
    now = datetime.now(UTC)
    if body.decision == "decline":
        a.status, a.decided_by, a.decision_reason, a.closed_at = "declined", user.username, body.reason, now
        add_audit(db, user.username, "assignment.declined", "incident", inc.id, reason=body.reason, detail={"assignment_id": a.id})
        db.commit()
        return assignment_view(a, team.name)

    if inc.status in BLOCKED_INCIDENT_STATES:
        raise HTTPException(409, f"Incident is {inc.status}; cannot approve a new assignment")
    if team.status != "available":
        raise HTTPException(409, f"Team is '{team.status}', not available")
    if _active_assignment(db, team.id) is not None:
        raise HTTPException(409, "Team already holds an active assignment")
    a.status, a.decided_by, a.decision_reason, a.approved_at = "approved", user.username, body.reason, now
    _set_team_status(team, "assigned", user.username)
    inc.version += 1
    add_audit(db, user.username, "assignment.approved", "incident", inc.id, reason=body.reason,
              detail={"assignment_id": a.id, "team": team.name})
    try:
        db.commit()
    except IntegrityError:  # lost a race with a concurrent approval of the same team
        db.rollback()
        raise HTTPException(409, "Team was assigned by another approval at the same moment") from None
    return assignment_view(a, team.name)


@team_router.post("/assignments/{assignment_id}/progress")
def record_progress(assignment_id: str, body: ProgressIn, user: User = Depends(require(*PROGRESS_ROLES)), db: Session = Depends(get_db)) -> dict[str, Any]:
    a = db.get(TeamAssignment, assignment_id)
    if not a:
        raise HTTPException(404, "Assignment not found")
    inc = _scoped_incident(db, user, a.incident_id)
    team = db.get(ResponseTeam, a.team_id)
    assert team is not None
    if body.event not in ASSIGNMENT_FLOW.get(a.status, ()):
        nxt = ", ".join(ASSIGNMENT_FLOW.get(a.status, ())) or "none"
        raise HTTPException(409, f"Cannot record '{body.event}' while assignment is '{a.status}'. Allowed: {nxt}")
    if body.event == "cancelled" and (body.note is None or len(body.note.strip()) < 5):
        raise HTTPException(422, "A reason (note) is required to cancel an assignment")
    was_status = a.status
    now = datetime.now(UTC)
    a.status = body.event
    a.last_update_by, a.last_update_note, a.last_update_source = user.username, body.note, body.source
    stamp = {"acknowledged": "acknowledged_at", "en_route": "en_route_at", "on_site": "on_site_at"}.get(body.event)
    if stamp:
        setattr(a, stamp, now)
    if body.event in ("completed", "cancelled"):
        a.closed_at = now
        inc.version += 1
        # leaving the field => returning; cancelled before travel => straight back to available
        went_out = was_status in ("en_route", "on_site")
        _set_team_status(team, "returning" if body.event == "completed" or went_out else "available", user.username)
    else:
        _set_team_status(team, TEAM_STATUS_FOR_EVENT[body.event], user.username)
    add_audit(db, user.username, f"assignment.{body.event}", "incident", inc.id, reason=body.note,
              detail={"assignment_id": a.id, "team": team.name, "source": body.source})
    db.commit()
    return assignment_view(a, team.name)


@team_router.post("/teams/{team_id}/returned")
def confirm_returned(team_id: str, user: User = Depends(require(*PROGRESS_ROLES)), db: Session = Depends(get_db)) -> dict[str, Any]:
    team = db.get(ResponseTeam, team_id)
    if not team:
        raise HTTPException(404, "Team not found")
    if user.scope_region and user.scope_region != "*" and team.region != user.scope_region:
        raise HTTPException(403, "Team is outside your assigned region scope")
    if team.status != "returning":
        raise HTTPException(409, f"Team is '{team.status}', not returning")
    _set_team_status(team, "available", user.username)
    add_audit(db, user.username, "team.returned", "team", team.id)
    db.commit()
    return team_view(db, team)
