from __future__ import annotations

import os
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import Advisory, EvacuationRequest, Incident, Location, Report, Resource, ResponseTeam, User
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
    if not db.execute(select(User).limit(1)).first():
        for u, p, r, reg, ag in DEMO_USERS:
            create_user(db, u, p, r, scope_region=reg, scope_agency=ag)
    seed_demo_operational(db)


def seed_demo_operational(db: Session) -> None:
    """Idempotently seed All-India sample incidents, resources, teams, advisories, and evacuations."""
    now = datetime.now(UTC)
    if not db.execute(select(Resource).limit(1)).first():
        db.add_all([
            Resource(type="shelter", name="DEMO Relief Shelter A (Haldia)", lat=22.07, lon=88.07, capacity=150, availability="available",
                     source="DEMO SEED (not real)", maintainer="coordinator", last_verified_at=now - timedelta(hours=2)),
            Resource(type="hospital", name="DEMO Hospital B (Kolkata)", lat=22.57, lon=88.36, capacity=40, availability="limited",
                     source="DEMO SEED (not real)", maintainer="coordinator", last_verified_at=now - timedelta(hours=70)),
            Resource(type="boat", name="DEMO Rescue Boat C (Digha)", lat=21.78, lon=87.75, capacity=12, availability="unknown",
                     source="DEMO SEED (not real)", maintainer="coordinator", last_verified_at=None),
            Resource(type="shelter", name="DEMO Cyclone Shelter D (Chennai)", lat=13.0827, lon=80.2707, capacity=320, availability="available",
                     source="DEMO SEED (not real)", maintainer="coordinator", last_verified_at=now - timedelta(hours=1)),
            Resource(type="hospital", name="DEMO Trauma Center E (Mumbai)", lat=19.076, lon=72.8777, capacity=180, availability="available",
                     source="DEMO SEED (not real)", maintainer="coordinator", last_verified_at=now - timedelta(hours=1)),
            Resource(type="relief", name="DEMO Relief Hub F (Guwahati)", lat=26.1445, lon=91.7362, capacity=500, availability="available",
                     source="DEMO SEED (not real)", maintainer="coordinator", last_verified_at=now - timedelta(hours=3)),
        ])
    if not db.execute(select(ResponseTeam).limit(1)).first():
        db.add_all([
            ResponseTeam(name="DEMO Rescue Team Alpha (not real)", kind="rescue", base_label="DEMO base", capabilities=["boat", "swift_water"],
                         supervisor="coordinator", created_by="DEMO SEED"),
            ResponseTeam(name="DEMO Medical Team Beta (not real)", kind="medical", base_label="DEMO base", capabilities=["first_aid"],
                         supervisor="coordinator", created_by="DEMO SEED"),
        ])

    demo_incidents = [
        ("demo-inc-mumbai", "flood", "critical", "Maharashtra / Mumbai", 19.0760, 72.8777, "Mumbai Kurla Ward",
         "DEMO: Severe waterlogging in Kurla, 6 residents trapped on ground floor, urgent boat rescue needed.", 2),
        ("demo-inc-haldia", "cyclone", "critical", "West Bengal / Haldia", 22.0667, 88.0698, "Haldia Sector B",
         "DEMO: Roof collapse and flooding near Haldia Sector B, 4 people stranded with 1 injured.", 4),
        ("demo-inc-chennai", "flood", "high", "Tamil Nadu / Chennai", 13.0827, 80.2707, "Chennai Velachery",
         "DEMO: Water entering low-lying homes in Velachery, elderly family needs evacuation.", 6),
        ("demo-inc-guwahati", "landslide", "high", "Assam / Guwahati", 26.1445, 91.7362, "Guwahati Dispur Hill",
         "DEMO: Road blocked by mudslide near Dispur, ambulance access obstructed.", 8),
        ("demo-inc-delhi", "fire", "medium", "Delhi NCR", 28.6139, 77.2090, "New Delhi Industrial Area",
         "DEMO: Transformer fire contained, backup generator and water tanker requested.", 10),
        ("demo-inc-puri", "other", "low", "Odisha / Puri", 19.8135, 85.8312, "Puri Coast Road",
         "DEMO: Requesting location of nearest open cyclone relief shelter and drinking water.", 12),
    ]
    for idx, (key, cat, prio, reg, lat, lon, lbl, text, hrs_ago) in enumerate(demo_incidents):
        if db.execute(select(Report).where(Report.idempotency_key == key)).first():
            continue
        rep = Report(
                idempotency_key=key,
                original_text=text,
                language="en",
                processing_state="complete",
            receipt_ref=f"CS-DEMO-{100 + idx}",
            submitted_at=now - timedelta(hours=hrs_ago),
        )
        db.add(rep)
        db.flush()
        db.add(
            Location(
                report_id=rep.id,
                role="incident",
                label=lbl,
                lat=lat,
                lon=lon,
                geometry_type="point",
                status="confirmed",
                method="demo_seed",
                confidence=0.95,
            )
        )
        db.add(
            Incident(
                primary_report_id=rep.id,
                category=cat,
                current_priority=prio,
                status="triage",
                region=reg,
                is_simulated=False,
                needs_human_verification=(prio == "critical"),
                created_at=now - timedelta(hours=hrs_ago),
            )
        )

    if not db.execute(select(Advisory).limit(1)).first():
        db.add_all([
            Advisory(
                zone="All-India Coastal & Riverine Zones",
                severity="orange",
                headline_en="DEMO: Urban Waterlogging & Feeder Isolation Alert",
                instructions_en="Keep drinking water stored, stay clear of submerged transformers, and report emergencies via Citizen SOS.",
                headline_hi="DEMO: शहरी जलभराव और बिजली फीडर कटौती अलर्ट",
                headline_bn="DEMO: শহরাঞ্চলে জলজমা ও বিদ্যুৎ সংযোগ বিচ্ছিন্ন সতর্কতা",
                active=True,
                published_by="DEMO Control Room",
            ),
            Advisory(
                zone="East Coast Embankment Belt",
                severity="red",
                headline_en="DEMO: Coastal Surge Evacuation Advisory",
                instructions_en="Residents in low-lying coastal zones should move to elevated RCC Cyclone Shelters immediately.",
                headline_hi="DEMO: तटीय तूफान निकासी चेतावनी",
                headline_bn="DEMO: উপকূলীয় জলোচ্ছ্বাস সতর্কতা",
                active=True,
                published_by="DEMO Control Room",
            ),
        ])
    if not db.execute(select(EvacuationRequest).limit(1)).first():
        db.add_all([
            EvacuationRequest(
                zone="Maharashtra / Mumbai",
                pickup_point="Kurla Low-Lying Ward 4",
                destination_shelter="DEMO Trauma Center E (Mumbai)",
                people_count=18,
                vulnerable_notes="3 elderly, 2 infants",
                transport_needed="boat",
                status="approved",
                requested_by="operator",
                approved_by="coordinator",
            ),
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
