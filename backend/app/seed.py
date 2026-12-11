from __future__ import annotations

import os
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import Resource, ResponseTeam, User
from .security import hash_password, new_mfa_secret

DEMO_USERS = [
    ("admin", "admin-demo-pass", "admin", "*", None),
    ("operator", "operator-demo-pass", "operator", "*", None),
    ("supervisor", "supervisor-demo-pass", "supervisor", "*", None),
    ("coordinator", "coordinator-demo-pass", "coordinator", "*", None),
    ("auditor", "auditor-demo-pass", "auditor", "*", None),
    ("partner", "partner-demo-pass", "partner", "*", "NDRF"),
]


def create_user(
    db: Session, username: str, password: str, role: str, mfa: bool = False,
    scope_region: str | None = "*", scope_agency: str | None = None, email: str | None = None,
    account_type: str = "staff",
) -> User:
    user = User(
        username=username, email=email or f"{username}@crisissense.local", account_type=account_type,
        password_hash=hash_password(password), role=role, scope_region=scope_region, scope_agency=scope_agency,
        mfa_secret=new_mfa_secret() if mfa else None, mfa_enrolled=mfa,
    )
    db.add(user)
    db.commit()
    return user


def seed_demo(db: Session) -> None:
    """Demo-only credentials and placeholder resources. Never enable CRISISSENSE_DEMO in production."""
    if db.execute(select(User).limit(1)).first():
        return
    for u, p, r, reg, ag in DEMO_USERS:
        create_user(db, u, p, r, scope_region=reg, scope_agency=ag)
    now = datetime.now(UTC)
    db.add_all([
        Resource(type="shelter", name="DEMO Relief Shelter A", lat=22.07, lon=88.07, capacity=150, availability="available",
                 source="DEMO SEED (not real)", maintainer="coordinator", last_verified_at=now - timedelta(hours=2)),
        Resource(type="hospital", name="DEMO Hospital B", lat=22.57, lon=88.36, capacity=40, availability="limited",
                 source="DEMO SEED (not real)", maintainer="coordinator", last_verified_at=now - timedelta(hours=70)),
        Resource(type="boat", name="DEMO Rescue Boat C", lat=21.78, lon=87.75, capacity=12, availability="unknown",
                 source="DEMO SEED (not real)", maintainer="coordinator", last_verified_at=None),
    ])
    db.add_all([
        ResponseTeam(name="DEMO Rescue Team Alpha (not real)", kind="rescue", base_label="DEMO base", capabilities=["boat", "swift_water"],
                     supervisor="coordinator", created_by="DEMO SEED"),
        ResponseTeam(name="DEMO Medical Team Beta (not real)", kind="medical", base_label="DEMO base", capabilities=["first_aid"],
                     supervisor="coordinator", created_by="DEMO SEED"),
    ])
    db.commit()


def seed_bootstrap_admins(db: Session) -> None:
    """Provision admins from BOOTSTRAP_ADMINS env var ('email:pass,email2:pass2')."""
    raw = os.getenv("BOOTSTRAP_ADMINS", "").strip()
    if not raw:
        return
    for entry in raw.split(","):
        if ":" not in entry:
            continue
        email, pw = entry.split(":", 1)
        email = email.strip().lower()
        pw = pw.strip()
        if not email or not pw:
            continue
        existing = db.execute(select(User).where(User.email == email)).scalar_one_or_none()
        if existing is None:
            db.add(
                User(
                    username=email.split("@")[0][:40],
                    email=email,
                    account_type="staff",
                    password_hash=hash_password(pw),
                    role="admin",
                    scope_region="*",
                    mfa_enrolled=True,
                )
            )
        else:
            existing.role = "admin"
            existing.password_hash = hash_password(pw)
            existing.mfa_enrolled = True
            existing.active = True
    db.commit()
