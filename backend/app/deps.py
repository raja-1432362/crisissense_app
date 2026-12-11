from __future__ import annotations

from datetime import UTC, datetime, timedelta

from fastapi import Depends, Header, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import settings
from .db import get_db
from .models import AuthSession, BreakGlassGrant, User
from .security import read_token

DEMO_SEEDED_USERNAMES = {"admin", "operator", "supervisor", "coordinator", "auditor", "partner"}


def _utc(dt: datetime) -> datetime:
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=UTC)


def current_auth(
    authorization: str | None = Header(default=None), db: Session = Depends(get_db)
) -> tuple[User | None, AuthSession | None]:
    if not authorization or not authorization.startswith("Bearer "):
        return None, None
    data = read_token(authorization[7:])
    if not data or data.get("kind", "access") != "access":
        return None, None
    user = db.get(User, str(data["sub"]))
    if not user or not user.active:
        return None, None
    sid = data.get("sid")
    sess: AuthSession | None = None
    if sid:
        sess = db.get(AuthSession, str(sid))
        now = datetime.now(UTC)
        if not sess or sess.revoked_at is not None or _utc(sess.expires_at) <= now:
            return None, None
        if _utc(sess.last_seen_at) + timedelta(seconds=settings.idle_timeout_sec) <= now:
            sess.revoked_at = now
            db.commit()
            return None, None
        sess.last_seen_at = now
        db.commit()
    return user, sess


def current_user(auth: tuple[User | None, AuthSession | None] = Depends(current_auth)) -> User | None:
    return auth[0]


def require(*roles: str, allow_unenrolled: bool = False):
    def dep(auth: tuple[User | None, AuthSession | None] = Depends(current_auth)) -> User:
        user, _ = auth
        if user is None:
            raise HTTPException(401, "Authentication required")
        if user.role not in roles:
            raise HTTPException(403, "Your role is not allowed to do this")
        if (
            not allow_unenrolled
            and user.account_type == "staff"
            and not user.mfa_enrolled
            and not (settings.demo and user.username in DEMO_SEEDED_USERNAMES)
        ):
            raise HTTPException(403, "MFA enrolment is required before accessing this resource")
        return user

    return dep


def require_step_up(auth: tuple[User | None, AuthSession | None] = Depends(current_auth)) -> tuple[User, AuthSession]:
    user, sess = auth
    if user is None:
        raise HTTPException(401, "Authentication required")
    if sess is None or sess.step_up_at is None:
        raise HTTPException(403, "Step-up MFA re-authentication required for this sensitive action")
    if _utc(sess.step_up_at) + timedelta(seconds=settings.step_up_fresh_sec) <= datetime.now(UTC):
        raise HTTPException(403, "Step-up MFA expired; please re-verify your second factor")
    return user, sess


def active_break_glass(db: Session, user_id: str) -> BreakGlassGrant | None:
    now = datetime.now(UTC)
    return db.execute(
        select(BreakGlassGrant)
        .where(BreakGlassGrant.account_id == user_id, BreakGlassGrant.expires_at > now)
        .order_by(BreakGlassGrant.starts_at.desc())
    ).scalars().first()
