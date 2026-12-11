"""Section 15 Identity, Authentication, MFA, Sessions, Invitations, Recovery & Break-glass."""
from __future__ import annotations

import hmac
from datetime import UTC, datetime, timedelta
from typing import Any

from fastapi import APIRouter, Cookie, Depends, HTTPException, Request, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import settings
from .db import get_db
from .deps import current_auth, require, require_step_up
from .models import (
    ApprovalRequest,
    AuthSession,
    BreakGlassGrant,
    CitizenOtpChallenge,
    Notification,
    Report,
    StaffInvitation,
    User,
)
from .schemas import (
    AttachReportIn,
    BreakGlassIn,
    BreakGlassReviewIn,
    CitizenAuthStartIn,
    CitizenAuthVerifyIn,
    FirebaseAuthIn,
    InviteAcceptIn,
    InviteCreateIn,
    LoginIn,
    MfaRecoveryRequestIn,
    MfaVerifyIn,
    RefreshIn,
    StepUpIn,
)
from .security import (
    generate_random_token,
    generate_recovery_codes,
    hash_password,
    hash_token,
    make_token,
    new_mfa_secret,
    read_token,
    report_token,
    verify_password,
    verify_totp,
)
from .services.audit import add_audit

auth_router = APIRouter(prefix="/api/v1")


def _utc(dt: datetime) -> datetime:
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=UTC)


def _verify_second_factor(user: User, code: str) -> bool:
    if user.mfa_secret and verify_totp(user.mfa_secret, code):
        return True
    h = hash_token(code.strip().upper())
    if h in (user.recovery_codes or []):
        user.recovery_codes = [c for c in user.recovery_codes if c != h]
        return True
    return False


def _issue_session(
    db: Session, user: User, device_label: str, step_up: bool, response: Response | None = None
) -> dict[str, Any]:
    now = datetime.now(UTC)
    family = generate_random_token(12)
    secret_part = generate_random_token(24)
    sess = AuthSession(
        user_id=user.id,
        refresh_family=family,
        refresh_token_hash="",
        device_label=device_label[:120],
        expires_at=now + timedelta(seconds=settings.refresh_token_ttl_sec),
        step_up_at=now if step_up else None,
    )
    db.add(sess)
    db.flush()
    raw_refresh = f"{sess.id}.{family}.{secret_part}"
    sess.refresh_token_hash = hash_token(raw_refresh)
    user.last_sign_in_at = now
    user.failed_logins = 0
    user.locked_until = None
    access = make_token(user.id, user.role, ttl=settings.access_token_ttl_sec, sid=sess.id, kind="access")
    if response is not None:
        response.set_cookie(
            "cs_refresh", raw_refresh, httponly=True, samesite="strict",
            secure=not settings.demo, max_age=settings.refresh_token_ttl_sec,
        )
    return {
        "token": access,
        "refresh_token": raw_refresh,
        "session_id": sess.id,
        "role": user.role,
        "username": user.username,
        "mfa_enrolled": user.mfa_enrolled,
        "scope_region": user.scope_region,
        "scope_agency": user.scope_agency,
        "expires_in": settings.access_token_ttl_sec,
    }


@auth_router.post("/auth/login")
def login(body: LoginIn, response: Response, db: Session = Depends(get_db)) -> dict[str, Any]:
    now = datetime.now(UTC)
    user = db.execute(
        select(User).where((User.username == body.username) | (User.email == body.username.strip().lower()))
    ).scalar_one_or_none()
    if user and user.locked_until and _utc(user.locked_until) > now:
        add_audit(db, body.username[:60], "login.locked", "user", user.id)
        db.commit()
        raise HTTPException(429, "Account temporarily locked due to repeated failed attempts. Try again later.")

    ok = bool(user and user.active and verify_password(body.password, user.password_hash))
    if not ok or user is None:
        if user is not None:
            user.failed_logins += 1
            if user.failed_logins >= 5:
                user.locked_until = now + timedelta(minutes=15)
        add_audit(db, body.username[:60], "login.failed", "user", user.id if user else body.username[:60])
        db.commit()
        raise HTTPException(401, "Invalid credentials")

    if user.mfa_secret:
        if not body.otp:
            challenge = make_token(user.id, user.role, ttl=300, kind="mfa_challenge")
            return {"mfa_required": True, "challenge_token": challenge}
        if not _verify_second_factor(user, body.otp):
            user.failed_logins += 1
            add_audit(db, user.username, "login.mfa_failed", "user", user.id)
            db.commit()
            raise HTTPException(401, "Invalid credentials")
        step_up = True
    else:
        if user.role == "admin" and not settings.demo and not user.mfa_enrolled:
            raise HTTPException(403, "Administrators must enrol in MFA before signing in")
        step_up = user.mfa_enrolled

    out = _issue_session(db, user, body.device_label, step_up=step_up, response=response)
    add_audit(db, user.username, "login.ok", "user", user.id, detail={"session": out["session_id"]})
    db.commit()
    return out


@auth_router.post("/auth/mfa/verify")
def mfa_verify(body: MfaVerifyIn, response: Response, db: Session = Depends(get_db)) -> dict[str, Any]:
    data = read_token(body.challenge_token)
    if not data or data.get("kind") != "mfa_challenge":
        raise HTTPException(401, "Invalid or expired MFA challenge")
    user = db.get(User, str(data["sub"]))
    if not user or not user.active or not _verify_second_factor(user, body.code):
        if user:
            add_audit(db, user.username, "login.mfa_failed", "user", user.id)
            db.commit()
        raise HTTPException(401, "Invalid verification code")
    out = _issue_session(db, user, body.device_label, step_up=True, response=response)
    add_audit(db, user.username, "login.mfa_ok", "user", user.id, detail={"session": out["session_id"]})
    db.commit()
    return out


@auth_router.post("/auth/mfa/enrol")
def mfa_enrol(
    auth: tuple[User | None, AuthSession | None] = Depends(current_auth),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    user, sess = auth
    if user is None:
        raise HTTPException(401, "Authentication required")
    if user.mfa_enrolled and (sess is None or sess.step_up_at is None):
        raise HTTPException(403, "Step-up MFA required to rotate existing MFA factor")
    secret = new_mfa_secret()
    plain_codes, hashed_codes = generate_recovery_codes(10)
    user.mfa_secret = secret
    user.mfa_enrolled = True
    user.recovery_codes = hashed_codes
    if sess is not None:
        sess.step_up_at = datetime.now(UTC)
    add_audit(db, user.username, "mfa.enrolled", "user", user.id)
    db.commit()
    return {
        "secret": secret,
        "otpauth_uri": f"otpauth://totp/CrisisSense:{user.username}?secret={secret}&issuer=CrisisSense",
        "recovery_codes": plain_codes,
    }


@auth_router.post("/auth/refresh")
def refresh_token(
    request: Request,
    response: Response,
    body: RefreshIn | None = None,
    cs_refresh: str | None = Cookie(default=None),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    raw = (body.refresh_token if body and body.refresh_token else None) or cs_refresh
    if not raw or raw.count(".") != 2:
        raise HTTPException(401, "Invalid refresh token")
    sid, family, _ = raw.split(".", 2)
    sess = db.get(AuthSession, sid)
    now = datetime.now(UTC)
    if not sess or sess.revoked_at is not None or not hmac.compare_digest(hash_token(raw), sess.refresh_token_hash):
        # Reuse detection: revoke the entire token family (FR-AUTH-014)
        fam_sessions = db.execute(select(AuthSession).where(AuthSession.refresh_family == family)).scalars().all()
        for s in fam_sessions:
            if s.revoked_at is None:
                s.revoked_at = now
        add_audit(db, sess.user_id if sess else "unknown", "session.reuse_detected", "session", family)
        db.commit()
        raise HTTPException(401, "Refresh token reuse detected; session family revoked")
    if _utc(sess.expires_at) <= now:
        sess.revoked_at = now
        db.commit()
        raise HTTPException(401, "Session expired")
    user = db.get(User, sess.user_id)
    if not user or not user.active:
        raise HTTPException(401, "Account inactive")
    new_raw = f"{sess.id}.{family}.{generate_random_token(24)}"
    sess.refresh_token_hash = hash_token(new_raw)
    sess.last_seen_at = now
    access = make_token(user.id, user.role, ttl=settings.access_token_ttl_sec, sid=sess.id, kind="access")
    response.set_cookie(
        "cs_refresh", new_raw, httponly=True, samesite="strict",
        secure=not settings.demo, max_age=settings.refresh_token_ttl_sec,
    )
    db.commit()
    return {"token": access, "refresh_token": new_raw, "expires_in": settings.access_token_ttl_sec}


@auth_router.post("/auth/logout")
def logout(
    response: Response,
    auth: tuple[User | None, AuthSession | None] = Depends(current_auth),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    user, sess = auth
    if sess is not None:
        sess.revoked_at = datetime.now(UTC)
        if user:
            add_audit(db, user.username, "logout", "session", sess.id)
        db.commit()
    response.delete_cookie("cs_refresh")
    return {"ok": True}


@auth_router.post("/auth/step-up")
def step_up(
    body: StepUpIn,
    auth: tuple[User | None, AuthSession | None] = Depends(current_auth),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    user, sess = auth
    if user is None or sess is None:
        raise HTTPException(401, "Active session required")
    if not _verify_second_factor(user, body.code):
        add_audit(db, user.username, "auth.step_up_failed", "session", sess.id)
        db.commit()
        raise HTTPException(401, "Invalid verification code")
    now = datetime.now(UTC)
    sess.step_up_at = now
    add_audit(db, user.username, "auth.step_up", "session", sess.id)
    db.commit()
    return {"step_up_at": now.isoformat(), "valid_for_sec": settings.step_up_fresh_sec}


@auth_router.get("/me/sessions")
def list_my_sessions(
    auth: tuple[User | None, AuthSession | None] = Depends(current_auth),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    user, current = auth
    if user is None:
        raise HTTPException(401, "Authentication required")
    rows = db.execute(
        select(AuthSession).where(AuthSession.user_id == user.id, AuthSession.revoked_at.is_(None))
        .order_by(AuthSession.created_at.desc())
    ).scalars().all()
    return {
        "items": [
            {
                "id": s.id,
                "device_label": s.device_label,
                "created_at": s.created_at.isoformat(),
                "last_seen_at": s.last_seen_at.isoformat(),
                "current": current is not None and s.id == current.id,
            }
            for s in rows
        ]
    }


@auth_router.delete("/me/sessions/{session_id}")
def revoke_my_session(
    session_id: str,
    auth: tuple[User | None, AuthSession | None] = Depends(current_auth),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    user, _ = auth
    if user is None:
        raise HTTPException(401, "Authentication required")
    sess = db.get(AuthSession, session_id)
    if not sess or sess.user_id != user.id:
        raise HTTPException(404, "Session not found")
    sess.revoked_at = datetime.now(UTC)
    add_audit(db, user.username, "session.revoked", "session", sess.id)
    db.commit()
    return {"ok": True}


@auth_router.post("/auth/invitations", status_code=201)
def create_invitation(
    body: InviteCreateIn,
    step: tuple[User, AuthSession] = Depends(require_step_up),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    admin, _ = step
    if admin.role != "admin":
        raise HTTPException(403, "Only administrators can invite staff")
    if db.execute(select(User).where((User.username == body.username) | (User.email == body.email))).scalar_one_or_none():
        raise HTTPException(409, "A user with that username or email already exists")
    raw_token = generate_random_token(24)
    inv = StaffInvitation(
        email=body.email,
        username=body.username,
        role=body.role,
        scope_region=body.scope_region,
        scope_agency=body.scope_agency,
        invited_by=admin.username,
        token_hash=hash_token(raw_token),
        expires_at=datetime.now(UTC) + timedelta(hours=72),
    )
    db.add(inv)
    db.flush()
    add_audit(db, admin.username, "invitation.created", "invitation", inv.id, detail={"role": body.role, "scope": body.scope_region})
    db.commit()
    return {"invitation_id": inv.id, "token": raw_token, "expires_at": inv.expires_at.isoformat()}


@auth_router.post("/auth/invitations/{invite_id}/accept")
def accept_invitation(invite_id: str, body: InviteAcceptIn, db: Session = Depends(get_db)) -> dict[str, Any]:
    inv = db.get(StaffInvitation, invite_id)
    now = datetime.now(UTC)
    if (
        not inv
        or inv.consumed_at is not None
        or _utc(inv.expires_at) <= now
        or not hmac.compare_digest(hash_token(body.token), inv.token_hash)
    ):
        raise HTTPException(400, "Invitation is invalid, expired or already used")
    user = User(
        username=inv.username,
        email=inv.email,
        account_type="staff",
        password_hash=hash_password(body.password),
        role=inv.role,
        scope_region=inv.scope_region,
        scope_agency=inv.scope_agency,
        mfa_enrolled=False,
    )
    db.add(user)
    inv.consumed_at = now
    db.flush()
    add_audit(db, user.username, "invitation.accepted", "user", user.id, detail={"role": user.role})
    db.commit()
    return {"user_id": user.id, "username": user.username, "mfa_enrolment_required": True}


@auth_router.post("/auth/citizen/start")
def citizen_auth_start(body: CitizenAuthStartIn, db: Session = Depends(get_db)) -> dict[str, Any]:
    code = f"{int.from_bytes(generate_random_token(3).encode()[:3], 'big') % 900000 + 100000}"
    chal = CitizenOtpChallenge(
        contact=body.contact,
        channel=body.channel,
        code_hash=hash_token(code),
        expires_at=datetime.now(UTC) + timedelta(minutes=10),
    )
    db.add(chal)
    db.commit()
    out: dict[str, Any] = {"challenge_id": chal.id, "expires_in": 600, "note": "Verification code sent."}
    if settings.demo:
        out["demo_code"] = code
    return out


@auth_router.post("/auth/citizen/verify")
def citizen_auth_verify(body: CitizenAuthVerifyIn, response: Response, db: Session = Depends(get_db)) -> dict[str, Any]:
    now = datetime.now(UTC)
    chal = db.execute(
        select(CitizenOtpChallenge)
        .where(CitizenOtpChallenge.contact == body.contact, CitizenOtpChallenge.consumed_at.is_(None))
        .order_by(CitizenOtpChallenge.created_at.desc())
    ).scalars().first()
    if not chal or _utc(chal.expires_at) <= now or not hmac.compare_digest(hash_token(body.code), chal.code_hash):
        raise HTTPException(401, "Invalid or expired verification code")
    chal.consumed_at = now
    user = db.execute(select(User).where(User.username == f"cit:{body.contact}")).scalar_one_or_none()
    if user is None:
        user = User(
            username=f"cit:{body.contact}",
            email=body.contact if "@" in body.contact else None,
            account_type="citizen",
            password_hash=hash_password(generate_random_token(24)),
            role="citizen",
            mfa_enrolled=False,
        )
        db.add(user)
        db.flush()
    out = _issue_session(db, user, "citizen-pwa", step_up=False, response=response)
    add_audit(db, user.username, "citizen.login", "user", user.id)
    db.commit()
    return out


@auth_router.post("/auth/citizen/attach-report")
def attach_report(
    body: AttachReportIn,
    user: User = Depends(require("citizen")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    rep = db.get(Report, body.report_id)
    if not rep or not hmac.compare_digest(body.receipt_token, report_token(rep.idempotency_key)):
        raise HTTPException(404, "Report not found")
    rep.owner_account_id = user.id
    add_audit(db, user.username, "report.attached", "report", rep.id)
    db.commit()
    return {"report_id": rep.id, "attached": True}


@auth_router.post("/auth/firebase")
def firebase_login(body: FirebaseAuthIn, response: Response, db: Session = Depends(get_db)) -> dict[str, Any]:
    """Verify a Firebase ID token server-side and issue a CrisisSense session."""
    if not settings.firebase_project_id:
        raise HTTPException(503, "Firebase Authentication is not configured on the server (set FIREBASE_PROJECT_ID)")
    from google.auth.transport import requests as google_requests
    from google.oauth2 import id_token as google_id_token

    try:
        claims = google_id_token.verify_firebase_token(
            body.id_token, google_requests.Request(), audience=settings.firebase_project_id
        )
    except Exception as exc:
        add_audit(db, "firebase", "login.firebase_failed", "auth", "firebase", detail={"err": type(exc).__name__})
        db.commit()
        raise HTTPException(401, "Invalid or expired Firebase ID token") from exc

    email = str(claims.get("email") or "").strip().lower()
    uid_fb = str(claims.get("sub") or claims.get("user_id") or "")
    if not uid_fb:
        raise HTTPException(401, "Firebase token missing subject")

    if body.mode == "staff":
        if not email or not claims.get("email_verified"):
            raise HTTPException(403, "Verified email is required for staff Firebase sign-in")
        user = db.execute(select(User).where(User.email == email, User.account_type == "staff")).scalar_one_or_none()
        if user is None:
            has_any_staff = db.execute(select(User).where(User.account_type == "staff").limit(1)).first()
            if has_any_staff is None:
                user = User(
                    username=email.split("@")[0][:40],
                    email=email,
                    account_type="staff",
                    password_hash=hash_password(generate_random_token(24)),
                    role="supervisor",
                    scope_region="*",
                    mfa_enrolled=True,
                )
                db.add(user)
                db.flush()
            else:
                raise HTTPException(403, "No active invited staff account matches this email")
        if not user.active:
            raise HTTPException(403, "Staff account is inactive")
    else:
        uname = f"fb:{uid_fb[:40]}"
        user = db.execute(select(User).where(User.username == uname)).scalar_one_or_none()
        if user is None:
            user = User(
                username=uname,
                email=email or None,
                account_type="citizen",
                password_hash=hash_password(generate_random_token(24)),
                role="citizen",
                mfa_enrolled=False,
            )
            db.add(user)
            db.flush()

    out = _issue_session(db, user, body.device_label, step_up=bool(claims.get("email_verified")), response=response)
    add_audit(db, user.username, "login.firebase_ok", "user", user.id, detail={"mode": body.mode})
    db.commit()
    return out


@auth_router.post("/auth/recovery/request", status_code=201)
def request_mfa_recovery(
    body: MfaRecoveryRequestIn,
    step: tuple[User, AuthSession] = Depends(require_step_up),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    admin, _ = step
    if admin.role != "admin":
        raise HTTPException(403, "Only administrators can request staff MFA recovery")
    target = db.get(User, body.user_id)
    if not target:
        raise HTTPException(404, "User not found")
    req = ApprovalRequest(
        action="mfa_reset",
        entity_type="user",
        entity_id=target.id,
        requested_by=admin.username,
        reason=body.reason,
    )
    db.add(req)
    db.flush()
    add_audit(db, admin.username, "mfa.recovery_requested", "user", target.id, reason=body.reason)
    db.commit()
    return {"approval_id": req.id, "status": req.status}


@auth_router.post("/auth/recovery/{approval_id}/approve")
def approve_mfa_recovery(
    approval_id: str,
    step: tuple[User, AuthSession] = Depends(require_step_up),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    admin, _ = step
    if admin.role != "admin":
        raise HTTPException(403, "Only administrators can approve MFA recovery")
    req = db.get(ApprovalRequest, approval_id)
    if not req or req.action != "mfa_reset" or req.status != "pending":
        raise HTTPException(404, "Pending MFA recovery request not found")
    if req.requested_by == admin.username:
        raise HTTPException(403, "A second administrator must approve MFA reset")
    target = db.get(User, req.entity_id)
    if not target:
        raise HTTPException(404, "User not found")
    now = datetime.now(UTC)
    target.mfa_secret = None
    target.mfa_enrolled = False
    target.recovery_codes = []
    for s in db.execute(select(AuthSession).where(AuthSession.user_id == target.id, AuthSession.revoked_at.is_(None))).scalars():
        s.revoked_at = now
    req.status = "approved"
    req.approved_by = admin.username
    req.decided_at = now
    db.add(Notification(
        recipient_ref=target.id, channel="inbox", template_id="mfa_reset",
        title="MFA factor reset", body="Your MFA factor was reset by administrators. Please re-enrol on next sign-in.",
    ))
    add_audit(db, admin.username, "mfa.recovery_approved", "user", target.id, reason=req.reason)
    db.commit()
    return {"status": "approved", "user_id": target.id}


@auth_router.post("/break-glass", status_code=201)
def request_break_glass(
    body: BreakGlassIn,
    step: tuple[User, AuthSession] = Depends(require_step_up),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    admin, _ = step
    if admin.role != "admin":
        raise HTTPException(403, "Break-glass elevation is for administrators only")
    now = datetime.now(UTC)
    grant = BreakGlassGrant(
        account_id=admin.id,
        reason=body.reason,
        starts_at=now,
        expires_at=now + timedelta(hours=body.duration_hours),
    )
    db.add(grant)
    db.flush()
    for sup in db.execute(select(User).where(User.role.in_(["supervisor", "auditor"]))).scalars():
        db.add(Notification(
            recipient_ref=sup.id, channel="inbox", template_id="break_glass",
            title="Break-glass elevation activated",
            body=f"Administrator {admin.username} activated emergency access until {grant.expires_at.isoformat()}.",
        ))
    add_audit(db, admin.username, "break_glass.activated", "break_glass", grant.id, reason=body.reason)
    db.commit()
    return {"grant_id": grant.id, "expires_at": grant.expires_at.isoformat()}


@auth_router.post("/break-glass/{grant_id}/review")
def review_break_glass(
    grant_id: str,
    body: BreakGlassReviewIn,
    user: User = Depends(require("supervisor", "auditor")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    grant = db.get(BreakGlassGrant, grant_id)
    if not grant:
        raise HTTPException(404, "Break-glass grant not found")
    grant.reviewed_by = user.username
    grant.reviewed_at = datetime.now(UTC)
    grant.review_notes = body.notes
    add_audit(db, user.username, "break_glass.reviewed", "break_glass", grant.id, reason=body.notes)
    db.commit()
    return {"grant_id": grant.id, "reviewed_by": user.username}
