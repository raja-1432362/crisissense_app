"""Sections 16-20: Supervision, Four-Eyes, Clarifications, Notifications, Admin Governance & Privacy."""
from __future__ import annotations

import hmac
import io
from datetime import UTC, datetime, timedelta
from typing import Any

from fastapi import APIRouter, Depends, Header, HTTPException, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import settings
from .db import get_db
from .deps import current_auth, current_user, require, require_step_up
from .models import (
    ApprovalRequest,
    AuthSession,
    ClarificationRequest,
    ConfigVersion,
    ConsentRecord,
    DataRequest,
    Handover,
    Incident,
    Location,
    Notification,
    PartnerReferral,
    PriorityDecision,
    PushSubscription,
    Report,
    ReportUpdate,
    Resource,
    SimulationRun,
    SystemBanner,
    User,
)
from .mongo_store import mongo_status
from .schemas import (
    AdminRoleUpdateIn,
    ApprovalDecisionIn,
    BannerIn,
    BulkActionIn,
    ClarificationIn,
    ClarificationReplyIn,
    ConfigApproveIn,
    ConfigCreateIn,
    ConsentIn,
    DataRequestIn,
    HandoverIn,
    PushSubscribeIn,
    ReassignIn,
    ReferralIn,
    ReportUpdateIn,
)
from .security import report_token
from .seed import seed_demo
from .services.audit import add_audit
from .services.lifecycle import check_transition
from .services.night_sim import control_night
from .services.night_sim import get_state as night_state
from .services.trust_eval import run_trust_evaluation

ops_router = APIRouter(prefix="/api/v1")

CLARIFICATION_TEMPLATES: dict[str, dict[str, str]] = {
    "location": {
        "en": "Please share the nearest village, school, bridge, river or market to the affected people.",
        "bn": "অনুগ্রহ করে আক্রান্ত স্থানের কাছের গ্রাম, স্কুল, সেতু, নদী বা বাজারের নাম জানান।",
        "hi": "कृपया प्रभावित स्थान के पास के गाँव, स्कूल, पुल, नदी या बाज़ार का नाम बताएँ।",
    },
    "people_count": {
        "en": "How many people are affected, and is anyone trapped or injured?",
        "bn": "কতজন মানুষ আটকে বা আহত হয়েছেন অনুগ্রহ করে জানান।",
        "hi": "कितने लोग प्रभावित हैं और क्या कोई फंसा या घायल है?",
    },
    "safe_access": {
        "en": "Is the road or boat route open? Are there live wires or collapsing structures nearby?",
        "bn": "রাস্তা বা নৌকার পথ কি খোলা আছে? আশেপাশে কি বিদ্যুৎ বা ভাঙা বাড়ির ঝুঁকি আছে?",
        "hi": "क्या सड़क या नाव का रास्ता खुला है? क्या पास में बिजली के तार या गिरती इमारत का खतरा है?",
    },
}


def _utc(dt: datetime) -> datetime:
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=UTC)


def _authorize_citizen_report(
    db: Session, report_id: str, x_report_token: str | None, user: User | None
) -> Report:
    rep = db.get(Report, report_id)
    if not rep or rep.deleted_at is not None:
        raise HTTPException(404, "Report not found")
    token_ok = bool(x_report_token and hmac.compare_digest(x_report_token, report_token(rep.idempotency_key)))
    owner_ok = bool(user and user.role == "citizen" and rep.owner_account_id == user.id)
    if not token_ok and not owner_ok:
        raise HTTPException(404, "Report not found")
    return rep


# ---- Section 16: Citizen enhancements -------------------------------------------------------
@ops_router.post("/consent", status_code=201)
def record_consent(
    body: ConsentIn,
    user: User | None = Depends(current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    ref = user.id if user else (body.subject_ref or "anonymous")
    rec = ConsentRecord(
        subject_ref=ref, purpose=body.purpose, text_version=body.text_version, language=body.language
    )
    db.add(rec)
    db.commit()
    return {"id": rec.id, "purpose": rec.purpose, "granted_at": rec.granted_at.isoformat()}


@ops_router.post("/reports/{report_id}/updates", status_code=201)
def add_report_update(
    report_id: str,
    body: ReportUpdateIn,
    x_report_token: str | None = Header(default=None),
    user: User | None = Depends(current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    rep = _authorize_citizen_report(db, report_id, x_report_token, user)
    upd = ReportUpdate(report_id=rep.id, kind=body.kind, payload=body.text)
    db.add(upd)
    inc = db.execute(select(Incident).where(Incident.primary_report_id == rep.id)).scalar_one()
    inc.needs_human_verification = True
    inc.version += 1
    add_audit(db, user.username if user else "citizen", f"report.{body.kind}", "report", rep.id, detail={"update_id": upd.id})
    db.commit()
    return {"id": upd.id, "kind": upd.kind, "created_at": upd.created_at.isoformat(), "original_preserved": True}


@ops_router.post("/reports/{report_id}/clarifications/reply")
def reply_clarification(
    report_id: str,
    body: ClarificationReplyIn,
    x_report_token: str | None = Header(default=None),
    user: User | None = Depends(current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    rep = _authorize_citizen_report(db, report_id, x_report_token, user)
    clar = db.get(ClarificationRequest, body.clarification_id)
    if not clar or clar.report_id != rep.id:
        raise HTTPException(404, "Clarification request not found")
    now = datetime.now(UTC)
    replies = list(clar.replies or [])
    replies.append({"version": len(replies) + 1, "text": body.text, "created_at": now.isoformat()})
    clar.replies = replies
    clar.answered_at = now
    add_audit(db, user.username if user else "citizen", "clarification.replied", "clarification", clar.id)
    db.commit()
    return {"id": clar.id, "version": len(replies), "answered_at": now.isoformat()}


@ops_router.get("/shelters/nearby")
def nearby_shelters(db: Session = Depends(get_db)) -> dict[str, Any]:
    rows = db.execute(select(Resource).where(Resource.type.in_(["shelter", "hospital"]))).scalars().all()
    return {
        "disclaimer": "Information may be outdated. Capacity and route access are not guaranteed.",
        "items": [
            {
                "id": r.id, "type": r.type, "name": r.name, "availability": r.availability,
                "source": r.source, "last_verified_at": r.last_verified_at.isoformat() if r.last_verified_at else None,
            }
            for r in rows
        ],
    }


# ---- Section 17: Control-room & Supervision -------------------------------------------------
@ops_router.get("/clarification-templates")
def get_clarification_templates(user: User = Depends(require("operator", "supervisor"))) -> dict[str, Any]:
    return {"templates": CLARIFICATION_TEMPLATES}


@ops_router.post("/incidents/{incident_id}/claim")
def claim_incident(
    incident_id: str,
    user: User = Depends(require("operator", "supervisor")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    inc = db.get(Incident, incident_id)
    if not inc:
        raise HTTPException(404, "Incident not found")
    if inc.claimed_by and inc.claimed_by != user.username:
        raise HTTPException(409, f"Already claimed by {inc.claimed_by}")
    inc.claimed_by = user.username
    inc.claimed_at = datetime.now(UTC)
    inc.owner = user.username
    if inc.status == "new":
        inc.status = "triage"
    inc.version += 1
    add_audit(db, user.username, "incident.claimed", "incident", inc.id)
    db.commit()
    return {"id": inc.id, "claimed_by": inc.claimed_by, "version": inc.version}


@ops_router.post("/incidents/{incident_id}/release")
def release_incident(
    incident_id: str,
    user: User = Depends(require("operator", "supervisor")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    inc = db.get(Incident, incident_id)
    if not inc:
        raise HTTPException(404, "Incident not found")
    if inc.claimed_by and inc.claimed_by != user.username and user.role != "supervisor":
        raise HTTPException(403, "Only the claiming operator or a supervisor can release this incident")
    inc.claimed_by = None
    inc.claimed_at = None
    inc.version += 1
    add_audit(db, user.username, "incident.released", "incident", inc.id)
    db.commit()
    return {"id": inc.id, "claimed_by": None, "version": inc.version}


@ops_router.post("/incidents/{incident_id}/reassign")
def reassign_incident(
    incident_id: str,
    body: ReassignIn,
    user: User = Depends(require("supervisor")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    inc = db.get(Incident, incident_id)
    if not inc:
        raise HTTPException(404, "Incident not found")
    target = db.execute(select(User).where(User.username == body.owner, User.active.is_(True))).scalar_one_or_none()
    if not target or target.role not in ("operator", "supervisor"):
        raise HTTPException(422, "Target owner must be an active operator or supervisor")
    prev = inc.owner
    inc.owner = target.username
    inc.claimed_by = target.username
    inc.claimed_at = datetime.now(UTC)
    inc.version += 1
    add_audit(db, user.username, "incident.reassigned", "incident", inc.id, reason=body.reason, detail={"from": prev, "to": target.username})
    db.commit()
    return {"id": inc.id, "owner": inc.owner, "version": inc.version}


@ops_router.get("/incidents/workload")
def team_workload(
    user: User = Depends(require("operator", "supervisor")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    now = datetime.now(UTC)
    cutoff = now - timedelta(minutes=settings.unreviewed_critical_min)
    rows = db.execute(select(Incident).where(Incident.is_simulated.is_(False))).scalars().all()
    by_owner: dict[str, int] = {}
    unreviewed_critical: list[dict[str, Any]] = []
    for inc in rows:
        if inc.status in ("closed", "rejected"):
            continue
        k = inc.owner or "unassigned"
        by_owner[k] = by_owner.get(k, 0) + 1
        if inc.current_priority == "critical" and inc.claimed_by is None and _utc(inc.created_at) <= cutoff:
            unreviewed_critical.append({"id": inc.id, "age_min": round((now - _utc(inc.created_at)).total_seconds() / 60, 1)})
    return {"by_owner": by_owner, "unreviewed_critical_escalations": unreviewed_critical, "threshold_min": settings.unreviewed_critical_min}


@ops_router.post("/incidents/escalate-check")
def run_escalation_check(
    user: User = Depends(require("operator", "supervisor")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    now = datetime.now(UTC)
    cutoff = now - timedelta(minutes=settings.unreviewed_critical_min)
    overdue = db.execute(
        select(Incident).where(
            Incident.is_simulated.is_(False),
            Incident.current_priority == "critical",
            Incident.claimed_by.is_(None),
            Incident.status == "new",
            Incident.created_at <= cutoff,
        )
    ).scalars().all()
    if not overdue:
        return {"escalated": 0}
    sups = db.execute(select(User).where(User.role == "supervisor", User.active.is_(True))).scalars().all()
    for inc in overdue:
        for sup in sups:
            db.add(Notification(
                recipient_ref=sup.id, channel="inbox", template_id="critical_escalation",
                title="Unreviewed Critical Incident",
                body=f"Critical incident {inc.id[:8]} has remained unclaimed past {settings.unreviewed_critical_min} minutes.",
            ))
        add_audit(db, "system", "incident.escalated", "incident", inc.id)
    db.commit()
    return {"escalated": len(overdue)}


@ops_router.post("/incidents/{incident_id}/clarifications", status_code=201)
def send_clarification(
    incident_id: str,
    body: ClarificationIn,
    user: User = Depends(require("operator", "supervisor")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    inc = db.get(Incident, incident_id)
    if not inc:
        raise HTTPException(404, "Incident not found")
    rep = db.get(Report, inc.primary_report_id)
    assert rep is not None
    clar = ClarificationRequest(
        incident_id=inc.id, report_id=rep.id, template_id=body.template_id,
        text=body.text, sent_by=user.username, sent_via="inbox",
    )
    db.add(clar)
    db.add(Notification(
        recipient_ref=rep.owner_account_id or f"report:{rep.id}",
        channel="inbox", template_id="clarification_requested",
        title="Control room requested clarification",
        body=body.text,
    ))
    add_audit(db, user.username, "clarification.sent", "incident", inc.id, detail={"template": body.template_id})
    db.commit()
    return {"id": clar.id, "sent_at": clar.sent_at.isoformat()}


@ops_router.get("/approvals")
def list_approvals(
    status: str | None = "pending",
    user: User = Depends(require("operator", "supervisor", "admin")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    stmt = select(ApprovalRequest).order_by(ApprovalRequest.created_at.desc())
    if status:
        stmt = stmt.where(ApprovalRequest.status == status)
    rows = db.execute(stmt).scalars().all()
    return {
        "items": [
            {
                "id": a.id, "action": a.action, "entity_type": a.entity_type, "entity_id": a.entity_id,
                "requested_by": a.requested_by, "approved_by": a.approved_by, "proposed_value": a.proposed_value,
                "reason": a.reason, "status": a.status, "created_at": a.created_at.isoformat(),
            }
            for a in rows
        ]
    }


@ops_router.post("/approvals/{approval_id}/decision")
def decide_approval(
    approval_id: str,
    body: ApprovalDecisionIn,
    user: User = Depends(require("supervisor")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    req = db.get(ApprovalRequest, approval_id)
    if not req or req.status != "pending":
        raise HTTPException(404, "Pending approval request not found")
    if req.requested_by == user.username:
        raise HTTPException(403, "Four-eyes rule: approver must differ from requester")
    now = datetime.now(UTC)
    req.approved_by = user.username
    req.decision_reason = body.reason
    req.decided_at = now
    req.status = "approved" if body.decision == "approve" else "rejected"

    if req.status == "approved":
        inc = db.get(Incident, req.entity_id)
        if inc and req.action == "priority_downgrade" and req.proposed_value:
            db.add(PriorityDecision(
                incident_id=inc.id, proposed_level=inc.current_priority, final_level=req.proposed_value,
                rules=["FOUR-EYES-APPROVED"], rationale=req.reason, actor=user.username, reason=body.reason,
            ))
            inc.current_priority = req.proposed_value
            inc.version += 1
        elif inc and req.action == "reject_critical":
            problem = check_transition(inc.status, "rejected")
            if problem:
                raise HTTPException(409, f"Approval cannot be applied: {problem}")
            inc.status = "rejected"
            inc.version += 1

    add_audit(db, user.username, f"approval.{req.status}", req.entity_type, req.entity_id, reason=body.reason, detail={"approval_id": req.id})
    db.commit()
    return {"id": req.id, "status": req.status}


@ops_router.post("/incidents/{incident_id}/referrals", status_code=201)
def create_referral(
    incident_id: str,
    body: ReferralIn,
    user: User = Depends(require("operator", "supervisor")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    inc = db.get(Incident, incident_id)
    if not inc:
        raise HTTPException(404, "Incident not found")
    if inc.is_simulated:
        raise HTTPException(409, "Simulated incidents cannot enter live partner referral workflows")
    ref = PartnerReferral(
        incident_id=inc.id, agency=body.agency, method=body.method,
        referred_by=user.username, outcome=body.outcome, outcome_at=datetime.now(UTC),
    )
    db.add(ref)
    inc.status = "referred"
    inc.version += 1
    add_audit(db, user.username, "incident.referred", "incident", inc.id, detail={"agency": body.agency, "method": body.method})
    db.commit()
    return {"id": ref.id, "agency": ref.agency, "note": "Recording a referral is not automatic dispatch."}


@ops_router.post("/incidents/{incident_id}/export")
def export_briefing(
    incident_id: str,
    redact: bool = True,
    step: tuple[User, AuthSession] = Depends(require_step_up),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    user, _ = step
    if user.role not in ("supervisor", "auditor"):
        raise HTTPException(403, "Only supervisors or auditors may export incident briefings")
    inc = db.get(Incident, incident_id)
    if not inc:
        raise HTTPException(404, "Incident not found")
    rep = db.get(Report, inc.primary_report_id)
    assert rep is not None
    il = db.execute(select(Location).where(Location.report_id == rep.id, Location.role == "incident", Location.superseded.is_(False))).scalars().first()
    add_audit(db, user.username, "incident.exported", "incident", inc.id, detail={"redacted": redact})
    db.commit()
    return {
        "watermark": f"CONFIDENTIAL BRIEFING — EXPORTED BY {user.username} AT {datetime.now(UTC).isoformat()}",
        "incident_id": inc.id,
        "category": inc.category,
        "priority": inc.current_priority,
        "status": inc.status,
        "region": inc.region,
        "location_label": il.label if il else None,
        "text": "[REDACTED]" if redact else rep.original_text,
    }


@ops_router.post("/incidents/bulk")
def surge_bulk_action(
    body: BulkActionIn,
    user: User = Depends(require("operator", "supervisor")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    updated = 0
    for iid in body.incident_ids:
        inc = db.get(Incident, iid)
        if not inc:
            continue
        if body.kind == "clarification":
            db.add(ClarificationRequest(
                incident_id=inc.id, report_id=inc.primary_report_id,
                text=body.text, sent_by=user.username, sent_via="inbox",
            ))
        add_audit(db, user.username, f"incident.bulk_{body.kind}", "incident", inc.id, reason=body.text)
        updated += 1
    db.commit()
    return {"updated": updated}


@ops_router.get("/handovers")
def list_handovers(user: User = Depends(require("operator", "supervisor")), db: Session = Depends(get_db)) -> dict[str, Any]:
    rows = db.execute(select(Handover).order_by(Handover.created_at.desc()).limit(20)).scalars().all()
    return {
        "items": [
            {
                "id": h.id, "shift": h.shift, "from_account": h.from_account, "to_account": h.to_account,
                "summary": h.summary, "open_critical_ids": h.open_critical_ids,
                "acknowledged_by": h.acknowledged_by, "acknowledged_at": h.acknowledged_at.isoformat() if h.acknowledged_at else None,
                "created_at": h.created_at.isoformat(),
            }
            for h in rows
        ]
    }


@ops_router.post("/handovers", status_code=201)
def create_handover(
    body: HandoverIn,
    user: User = Depends(require("operator", "supervisor")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    crit_ids = [
        i.id for i in db.execute(
            select(Incident).where(Incident.is_simulated.is_(False), Incident.current_priority.in_(["critical", "high"]), Incident.status.notin_(["closed", "rejected"]))
        ).scalars()
    ]
    h = Handover(shift=body.shift, from_account=user.username, to_account=body.to_account, summary=body.summary, open_critical_ids=crit_ids)
    db.add(h)
    db.flush()
    add_audit(db, user.username, "handover.created", "handover", h.id)
    db.commit()
    return {"id": h.id, "open_critical_count": len(crit_ids)}


@ops_router.post("/handovers/{handover_id}/acknowledge")
def acknowledge_handover(
    handover_id: str,
    user: User = Depends(require("operator", "supervisor")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    h = db.get(Handover, handover_id)
    if not h:
        raise HTTPException(404, "Handover not found")
    h.acknowledged_by = user.username
    h.acknowledged_at = datetime.now(UTC)
    add_audit(db, user.username, "handover.acknowledged", "handover", h.id)
    db.commit()
    return {"id": h.id, "acknowledged_by": h.acknowledged_by}


# ---- Section 18: Notifications --------------------------------------------------------------
@ops_router.get("/me/inbox")
def get_inbox(
    report_id: str | None = None,
    x_report_token: str | None = Header(default=None),
    user: User | None = Depends(current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    if report_id and x_report_token:
        rep = _authorize_citizen_report(db, report_id, x_report_token, user)
        ref = f"report:{rep.id}"
    elif user is not None:
        ref = user.id
    else:
        raise HTTPException(401, "Authentication or report receipt token required")
    rows = db.execute(select(Notification).where(Notification.recipient_ref == ref).order_by(Notification.created_at.desc()).limit(50)).scalars().all()
    return {
        "items": [
            {
                "id": n.id, "template_id": n.template_id, "title": n.title, "body": n.body,
                "channel": n.channel, "status": n.status, "created_at": n.created_at.isoformat(),
            }
            for n in rows
        ]
    }


@ops_router.post("/me/push-subscription", status_code=201)
def subscribe_push(
    body: PushSubscribeIn,
    user: User | None = Depends(current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    ref = user.id if user else (body.subject_ref or "anonymous")
    sub = PushSubscription(subject_ref=ref, endpoint=body.endpoint, p256dh=body.p256dh, auth=body.auth)
    db.add(sub)
    db.commit()
    return {"id": sub.id, "policy": "Push lock-screen payloads are generic and contain no incident details."}


# ---- Section 19 & 20: Admin Governance, Retention & Data Requests ---------------------------
@ops_router.get("/admin/users")
def admin_list_users(user: User = Depends(require("admin", "auditor")), db: Session = Depends(get_db)) -> dict[str, Any]:
    rows = db.execute(select(User).order_by(User.created_at.desc())).scalars().all()
    return {
        "access_review_generated_at": datetime.now(UTC).isoformat(),
        "items": [
            {
                "id": u.id, "username": u.username, "email": u.email, "role": u.role,
                "scope_region": u.scope_region, "scope_agency": u.scope_agency,
                "mfa_enrolled": u.mfa_enrolled, "active": u.active,
                "last_sign_in_at": u.last_sign_in_at.isoformat() if u.last_sign_in_at else None,
            }
            for u in rows
        ],
    }


@ops_router.post("/admin/users/{user_id}/role")
def admin_update_role(
    user_id: str,
    body: AdminRoleUpdateIn,
    step: tuple[User, AuthSession] = Depends(require_step_up),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    admin, _ = step
    if admin.role != "admin":
        raise HTTPException(403, "Admin role required")
    target = db.get(User, user_id)
    if not target:
        raise HTTPException(404, "User not found")
    target.role = body.role
    target.scope_region = body.scope_region
    target.scope_agency = body.scope_agency
    if body.active is not None:
        target.active = body.active
    add_audit(db, admin.username, "user.role_updated", "user", target.id, detail={"role": body.role, "scope": body.scope_region})
    db.commit()
    return {"id": target.id, "role": target.role, "scope_region": target.scope_region, "active": target.active}


@ops_router.post("/admin/users/{user_id}/revoke-sessions")
def admin_revoke_sessions(
    user_id: str,
    step: tuple[User, AuthSession] = Depends(require_step_up),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    admin, _ = step
    if admin.role != "admin":
        raise HTTPException(403, "Admin role required")
    now = datetime.now(UTC)
    count = 0
    for s in db.execute(select(AuthSession).where(AuthSession.user_id == user_id, AuthSession.revoked_at.is_(None))).scalars():
        s.revoked_at = now
        count += 1
    add_audit(db, admin.username, "user.sessions_revoked", "user", user_id, detail={"count": count})
    db.commit()
    return {"revoked": count}


@ops_router.get("/admin/config")
def list_configs(user: User = Depends(require("admin", "supervisor", "auditor")), db: Session = Depends(get_db)) -> dict[str, Any]:
    rows = db.execute(select(ConfigVersion).order_by(ConfigVersion.created_at.desc())).scalars().all()
    return {
        "items": [
            {
                "id": c.id, "kind": c.kind, "version": c.version, "payload": c.payload, "author": c.author,
                "approver": c.approver, "domain_advisor_signoff": c.domain_advisor_signoff,
                "status": c.status, "effective_at": c.effective_at.isoformat() if c.effective_at else None,
            }
            for c in rows
        ]
    }


@ops_router.post("/admin/config", status_code=201)
def propose_config(
    body: ConfigCreateIn,
    step: tuple[User, AuthSession] = Depends(require_step_up),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    admin, _ = step
    if admin.role != "admin":
        raise HTTPException(403, "Only administrators can propose configuration changes")
    prev = db.execute(select(ConfigVersion).where(ConfigVersion.kind == body.kind).order_by(ConfigVersion.version.desc())).scalars().first()
    ver = (prev.version + 1) if prev else 1
    cfg = ConfigVersion(kind=body.kind, version=ver, payload=body.payload, author=admin.username, status="draft")
    db.add(cfg)
    db.flush()
    add_audit(db, admin.username, "config.proposed", "config", cfg.id, detail={"kind": body.kind, "version": ver})
    db.commit()
    return {"id": cfg.id, "version": ver, "status": cfg.status}


@ops_router.post("/admin/config/{config_id}/approve")
def approve_config(
    config_id: str,
    body: ConfigApproveIn,
    step: tuple[User, AuthSession] = Depends(require_step_up),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    sup, _ = step
    if sup.role != "supervisor":
        raise HTTPException(403, "Only supervisors can approve configuration changes")
    cfg = db.get(ConfigVersion, config_id)
    if not cfg or cfg.status != "draft":
        raise HTTPException(404, "Draft configuration not found")
    if cfg.author == sup.username:
        raise HTTPException(403, "Approver must differ from proposer")
    if cfg.kind == "triage_rules":
        last_sim = db.execute(select(SimulationRun).order_by(SimulationRun.created_at.desc())).scalars().first()
        if not last_sim or last_sim.metrics.get("critical_false_negatives", 1) != 0 or last_sim.metrics.get("fabricated_locations", 1) != 0:
            raise HTTPException(409, "Triage rule changes cannot activate until Disaster Scenario Simulator gates pass")
    for active_cfg in db.execute(select(ConfigVersion).where(ConfigVersion.kind == cfg.kind, ConfigVersion.status == "active")).scalars():
        active_cfg.status = "superseded"
    cfg.approver = sup.username
    cfg.domain_advisor_signoff = body.domain_advisor_signoff
    cfg.status = "active"
    now = datetime.now(UTC)
    cfg.effective_at = now
    add_audit(db, sup.username, "config.approved", "config", cfg.id, detail={"kind": cfg.kind, "version": cfg.version})
    db.commit()
    return {"id": cfg.id, "status": cfg.status, "effective_at": now.isoformat()}


@ops_router.post("/admin/config/{config_id}/rollback")
def rollback_config(
    config_id: str,
    step: tuple[User, AuthSession] = Depends(require_step_up),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    user, _ = step
    if user.role not in ("admin", "supervisor"):
        raise HTTPException(403, "Admin or supervisor required")
    cfg = db.get(ConfigVersion, config_id)
    if not cfg or cfg.status != "active":
        raise HTTPException(404, "Active configuration not found")
    cfg.status = "rolled_back"
    cfg.rolled_back_at = datetime.now(UTC)
    prior = db.execute(
        select(ConfigVersion)
        .where(ConfigVersion.kind == cfg.kind, ConfigVersion.version < cfg.version)
        .order_by(ConfigVersion.version.desc())
    ).scalars().first()
    if prior:
        prior.status = "active"
    add_audit(db, user.username, "config.rolled_back", "config", cfg.id, detail={"restored": prior.id if prior else None})
    db.commit()
    return {"rolled_back": cfg.id, "restored": prior.id if prior else None}


@ops_router.post("/admin/reports/{report_id}/legal-hold")
def set_legal_hold(
    report_id: str,
    hold: bool = True,
    user: User = Depends(require("admin", "supervisor")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    rep = db.get(Report, report_id)
    if not rep:
        raise HTTPException(404, "Report not found")
    rep.legal_hold = hold
    inc = db.execute(select(Incident).where(Incident.primary_report_id == rep.id)).scalar_one_or_none()
    if inc:
        inc.legal_hold = hold
    add_audit(db, user.username, "report.legal_hold", "report", rep.id, detail={"hold": hold})
    db.commit()
    return {"report_id": rep.id, "legal_hold": rep.legal_hold}


@ops_router.post("/admin/retention/run")
def run_retention(
    max_age_days: int = 90,
    step: tuple[User, AuthSession] = Depends(require_step_up),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    admin, _ = step
    if admin.role != "admin":
        raise HTTPException(403, "Admin role required")
    cutoff = datetime.now(UTC) - timedelta(days=max_age_days)
    expired = db.execute(select(Report).where(Report.submitted_at <= cutoff, Report.deleted_at.is_(None))).scalars().all()
    removed, skipped_hold = 0, 0
    for rep in expired:
        if rep.legal_hold:
            skipped_hold += 1
            continue
        rep.deleted_at = datetime.now(UTC)
        rep.original_text = "[DELETED BY RETENTION POLICY]"
        removed += 1
    add_audit(db, admin.username, "retention.executed", "retention", "reports", detail={"removed": removed, "skipped_legal_hold": skipped_hold})
    db.commit()
    return {"removed": removed, "skipped_legal_hold": skipped_hold}


@ops_router.get("/admin/integrations")
def integration_health(user: User = Depends(require("admin", "supervisor", "auditor")), db: Session = Depends(get_db)) -> dict[str, Any]:
    db.execute(select(1))
    return {
        "database": {"status": "ok"},
        "mongodb": mongo_status(),
        "gemini": {"status": "configured" if settings.gemini_api_key else "fallback_rules_only", "model": settings.gemini_model},
        "search_verification": {"status": "no_provider_configured", "policy": "defaults_to_unverified"},
        "geocoder": {"status": "local_gazetteer_seed"},
        "storage": {"status": "local_private_dir" if settings.media_dir.exists() else "uninitialized"},
    }


@ops_router.get("/simulate-night")
def get_night_simulation(user: User = Depends(require("operator", "supervisor", "admin"))) -> dict[str, Any]:
    return night_state()


@ops_router.post("/simulate-night")
def post_night_simulation(
    body: dict[str, Any],
    user: User = Depends(require("operator", "supervisor", "admin")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    action = str(body.get("action", "step"))
    steps = int(body.get("steps", 1))
    speed = body.get("speed")
    return control_night(db, action=action, steps=steps, speed=int(speed) if speed is not None else None)


@ops_router.post("/admin/seed-demo")
def admin_seed_demo(user: User = Depends(require("admin")), db: Session = Depends(get_db)) -> dict[str, Any]:
    """On-demand demo data loader for staging/evaluation without enabling CRISISSENSE_DEMO=1."""
    seed_demo(db)
    add_audit(db, user.username, "demo.seeded", "system", "seed_demo")
    db.commit()
    return {"ok": True}


@ops_router.get("/trust/evaluate")
def trust_evaluate(split: str = "core", user: User = Depends(require("admin", "auditor", "supervisor", "operator"))) -> dict[str, Any]:
    return run_trust_evaluation(split if split in ("core", "heldout", "dev", "all") else "core")


_TTS_CACHE: dict[tuple[str, str], bytes] = {}


@ops_router.get("/tts")
def text_to_speech(text: str, lang: str = "en") -> Response:
    """Server-side multilingual TTS fallback (EN, BN, HI) for browsers without local OS voices."""
    from gtts import gTTS

    tts_lang = {"en": "en", "bn": "bn", "bn-Latn": "bn", "hi": "hi"}.get(lang, "en")
    snippet = text.strip()[:500]
    if not snippet:
        raise HTTPException(422, "text is required")
    key = (tts_lang, snippet)
    if key in _TTS_CACHE:
        return Response(content=_TTS_CACHE[key], media_type="audio/mpeg", headers={"Cache-Control": "public, max-age=3600"})
    buf = io.BytesIO()
    try:
        gTTS(text=snippet, lang=tts_lang, tld="co.in" if tts_lang == "en" else "com").write_to_fp(buf)
    except Exception as exc:
        raise HTTPException(503, f"TTS unavailable: {type(exc).__name__}") from exc
    data = buf.getvalue()
    if len(_TTS_CACHE) < 64:
        _TTS_CACHE[key] = data
    return Response(content=data, media_type="audio/mpeg", headers={"Cache-Control": "public, max-age=3600"})


@ops_router.get("/banners")
def get_banners(db: Session = Depends(get_db)) -> dict[str, Any]:
    rows = db.execute(select(SystemBanner).where(SystemBanner.active.is_(True)).order_by(SystemBanner.created_at.desc())).scalars().all()
    return {"items": [{"id": b.id, "message": b.message, "severity": b.severity} for b in rows]}


@ops_router.post("/admin/banners", status_code=201)
def create_banner(body: BannerIn, user: User = Depends(require("admin")), db: Session = Depends(get_db)) -> dict[str, Any]:
    b = SystemBanner(message=body.message, severity=body.severity, active=body.active, created_by=user.username)
    db.add(b)
    add_audit(db, user.username, "banner.published", "banner", b.message[:40])
    db.commit()
    return {"id": b.id, "active": b.active}


@ops_router.post("/me/data-requests")
def submit_data_request(
    body: DataRequestIn,
    x_report_token: str | None = Header(default=None),
    auth: tuple[User | None, AuthSession | None] = Depends(current_auth),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    user, _ = auth
    if not body.report_id:
        raise HTTPException(422, "report_id is required")
    rep = _authorize_citizen_report(db, body.report_id, x_report_token, user)
    ref = user.id if user else f"report:{rep.id}"
    now = datetime.now(UTC)
    if body.kind == "export":
        dr = DataRequest(subject_ref=ref, report_id=rep.id, kind="export", status="completed", completed_at=now)
        db.add(dr)
        add_audit(db, ref, "privacy.export", "report", rep.id)
        db.commit()
        return {"request_id": dr.id, "status": "completed", "data": {"report_id": rep.id, "text": rep.original_text, "submitted_at": rep.submitted_at.isoformat()}}
    if body.kind == "deletion":
        if rep.legal_hold:
            dr = DataRequest(subject_ref=ref, report_id=rep.id, kind="deletion", status="blocked_legal_hold", details="Legal hold applies")
            db.add(dr)
            add_audit(db, ref, "privacy.deletion_blocked", "report", rep.id, reason="legal_hold")
            db.commit()
            return {"request_id": dr.id, "status": "blocked_legal_hold"}
        rep.deleted_at = now
        rep.original_text = "[DELETED BY DATA-SUBJECT REQUEST]"
        dr = DataRequest(subject_ref=ref, report_id=rep.id, kind="deletion", status="completed", completed_at=now)
        db.add(dr)
        add_audit(db, ref, "privacy.deleted", "report", rep.id)
        db.commit()
        return {"request_id": dr.id, "status": "completed"}
    dr = DataRequest(subject_ref=ref, report_id=rep.id, kind="correction", details=body.details, status="pending")
    db.add(dr)
    add_audit(db, ref, "privacy.correction_requested", "report", rep.id)
    db.commit()
    return {"request_id": dr.id, "status": "pending"}
