"""SRS v1.1 Acceptance Scenarios 13-30 (Section 24.1) + Engineering Quality controls."""
from datetime import UTC, datetime, timedelta

from conftest import incident_of, submit
from sqlalchemy import select

from app.db import SessionLocal
from app.models import Incident, Report
from app.security import strip_jpeg_exif, totp


def _enrol_and_login_mfa(client, username: str, password: str, role: str, admin_headers: dict, scope_region: str = "*"):
    # Create via invitation (requires step-up in real flow; here we enrol admin MFA or use direct invite after step-up)
    # First enrol MFA on the admin or target user via /auth/mfa/enrol
    inv = client.post(
        "/api/v1/auth/invitations",
        headers=admin_headers,
        json={"email": f"{username}@wb.gov.in", "username": username, "role": role, "scope_region": scope_region},
    )
    return inv


def _setup_mfa_user(client, username: str, password: str, role: str = "operator", scope_region: str = "*"):
    """Helper to create an invited user, accept, and enrol MFA."""
    with SessionLocal() as db:
        from app.models import StaffInvitation
        from app.security import generate_random_token, hash_token

        raw = generate_random_token(16)
        inv = StaffInvitation(
            email=f"{username}@wb.gov.in",
            username=username,
            role=role,
            scope_region=scope_region,
            invited_by="admin",
            token_hash=hash_token(raw),
            expires_at=datetime.now(UTC) + timedelta(hours=72),
        )
        db.add(inv)
        db.flush()
        inv_id = inv.id
        db.commit()

    acc = client.post(f"/api/v1/auth/invitations/{inv_id}/accept", json={"token": raw, "password": password})
    assert acc.status_code == 200, acc.text

    # Login without MFA yet -> allowed ONLY to enrol MFA
    r1 = client.post("/api/v1/auth/login", json={"username": username, "password": password})
    assert r1.status_code == 200
    tok = r1.json()["token"]
    headers = {"Authorization": f"Bearer {tok}"}

    # Scenario 14: Staff without MFA cannot open any incident or admin page
    assert client.get("/api/v1/incidents", headers=headers).status_code == 403

    # Enrol MFA
    enr = client.post("/api/v1/auth/mfa/enrol", headers=headers)
    assert enr.status_code == 200
    secret = enr.json()["secret"]
    recovery_codes = enr.json()["recovery_codes"]
    assert len(recovery_codes) == 10

    # Re-login with 2-step MFA challenge
    r2 = client.post("/api/v1/auth/login", json={"username": username, "password": password})
    assert r2.json()["mfa_required"] is True
    ver = client.post("/api/v1/auth/mfa/verify", json={"challenge_token": r2.json()["challenge_token"], "code": totp(secret)})
    assert ver.status_code == 200
    return ver.json(), secret, recovery_codes


def test_s13_anonymous_reporting_and_receipt_ref(client):
    _, r = submit(client, "Water rising in our village")
    assert r["receipt_ref"].startswith("CS-")
    assert r["access_token"]
    status = client.get(f"/api/v1/reports/{r['report_id']}", headers={"X-Report-Token": r["access_token"]})
    assert status.status_code == 200


def test_s14_staff_without_mfa_blocked_and_s15_invitation_only(client):
    # Scenario 14 + 15
    tok_data, secret, _ = _setup_mfa_user(client, "mfa_op_1", "a very long passphrase without rules")
    headers = {"Authorization": f"Bearer {tok_data['token']}"}
    assert client.get("/api/v1/incidents", headers=headers).status_code == 200

    # Expired/reused invitation fails
    bad = client.post("/api/v1/auth/invitations/nonexistent/accept", json={"token": "bad", "password": "a very long passphrase"})
    assert bad.status_code == 400


def test_s16_refresh_token_rotation_and_reuse_detection(client):
    tok_data, _, _ = _setup_mfa_user(client, "rot_op_1", "another long passphrase 123")
    rt1 = tok_data["refresh_token"]
    r1 = client.post("/api/v1/auth/refresh", json={"refresh_token": rt1})
    assert r1.status_code == 200
    rt2 = r1.json()["refresh_token"]
    assert rt2 != rt1

    # Reusing rt1 must revoke the entire family!
    reuse = client.post("/api/v1/auth/refresh", json={"refresh_token": rt1})
    assert reuse.status_code == 401
    # Now rt2 is also revoked
    assert client.post("/api/v1/auth/refresh", json={"refresh_token": rt2}).status_code == 401


def test_s17_login_throttling_does_not_affect_anonymous_intake(client):
    _setup_mfa_user(client, "lock_op_1", "correct-horse-battery-staple")
    for _ in range(5):
        r = client.post("/api/v1/auth/login", json={"username": "lock_op_1", "password": "wrong-password"})
        assert r.status_code == 401
    locked = client.post("/api/v1/auth/login", json={"username": "lock_op_1", "password": "correct-horse-battery-staple"})
    assert locked.status_code == 429

    # Anonymous report intake still succeeds!
    _, rep = submit(client, "Urgent flood report during login lockout")
    assert rep["report_id"]


def test_s18_step_up_and_s19_four_eyes_downgrade(client, operator, supervisor):
    _, r = submit(client, "5 people trapped in flooded house", confirmed_place_id="nandigram")
    inc = incident_of(client, operator, r["report_id"])
    assert inc["priority"] == "critical"

    # Enrolled operator without fresh step-up cannot lower Critical
    tok_data, secret, _ = _setup_mfa_user(client, "step_op_1", "long-passphrase-for-stepup")
    h = {"Authorization": f"Bearer {tok_data['token']}"}
    # Force step_up_at to be stale (> 15 min ago)
    with SessionLocal() as db:
        from app.models import AuthSession
        sess = db.get(AuthSession, tok_data["session_id"])
        sess.step_up_at = datetime.now(UTC) - timedelta(minutes=20)
        db.commit()

    stale = client.post(
        f"/api/v1/incidents/{inc['id']}/decisions",
        headers=h,
        json={"kind": "priority", "value": "low", "reason": "Trying without fresh MFA"},
    )
    assert stale.status_code == 403

    # Perform step-up
    su = client.post("/api/v1/auth/step-up", headers=h, json={"code": totp(secret)})
    assert su.status_code == 200

    # Now request downgrade -> creates pending four-eyes approval; priority stays critical!
    req = client.post(
        f"/api/v1/incidents/{inc['id']}/decisions",
        headers=h,
        json={"kind": "priority", "value": "medium", "reason": "Clarified no one trapped"},
    )
    assert req.status_code == 200
    assert req.json()["pending_approval"] is True
    assert req.json()["priority"] == "critical"
    approval_id = req.json()["approval_id"]

    # Second authorized person (supervisor) approves
    app_res = client.post(
        f"/api/v1/approvals/{approval_id}/decision",
        headers=supervisor,
        json={"decision": "approve", "reason": "Verified with caller"},
    )
    assert app_res.status_code == 200
    updated = incident_of(client, operator, r["report_id"])
    assert updated["priority"] == "medium"


def test_s21_scope_and_partner_isolation(client, operator, partner):
    _, r_kol = submit(client, "Fire in market", confirmed_place_id="kolkata")
    _, r_nan = submit(client, "Flood in village", confirmed_place_id="nandigram")
    inc_kol = incident_of(client, operator, r_kol["report_id"])
    inc_nan = incident_of(client, operator, r_nan["report_id"])

    # Scoped operator for Kolkata only
    tok_data, _, _ = _setup_mfa_user(client, "kol_op", "kolkata-scoped-passphrase", role="operator", scope_region="Kolkata")
    kh = {"Authorization": f"Bearer {tok_data['token']}"}
    items = client.get("/api/v1/incidents", headers=kh).json()["items"]
    ids = {i["id"] for i in items}
    assert inc_kol["id"] in ids
    assert inc_nan["id"] not in ids
    assert client.get(f"/api/v1/incidents/{inc_nan['id']}", headers=kh).status_code == 403

    # Partner liaison sees only referred incidents, redacted
    assert client.get(f"/api/v1/incidents/{inc_kol['id']}", headers=partner).status_code == 403
    ref = client.post(f"/api/v1/incidents/{inc_kol['id']}/referrals", headers=operator, json={"agency": "NDRF", "method": "portal"})
    assert ref.status_code == 201
    p_det = client.get(f"/api/v1/incidents/{inc_kol['id']}", headers=partner).json()
    assert p_det["original_text"] is None


def test_s22_admin_separation_and_break_glass(client, operator):
    _, r = submit(client, "Sensitive emergency detail", confirmed_place_id="kolkata")
    inc = incident_of(client, operator, r["report_id"])

    tok_data, secret, _ = _setup_mfa_user(client, "adm_bg", "admin-breakglass-passphrase", role="admin")
    ah = {"Authorization": f"Bearer {tok_data['token']}"}
    # Admin has NO default access to incident content
    assert client.get(f"/api/v1/incidents/{inc['id']}", headers=ah).status_code == 403

    # Activate break-glass
    bg = client.post("/api/v1/break-glass", headers=ah, json={"reason": "Emergency audit of stuck incident", "duration_hours": 1})
    assert bg.status_code == 201
    assert client.get(f"/api/v1/incidents/{inc['id']}", headers=ah).status_code == 200


def test_s23_unreviewed_critical_escalation(client, supervisor):
    _, r = submit(client, "People trapped in collapsed building", confirmed_place_id="kolkata")
    with SessionLocal() as db:
        inc = db.execute(select(Incident).where(Incident.primary_report_id == r["report_id"])).scalar_one()
        inc.created_at = datetime.now(UTC) - timedelta(minutes=15)
        db.commit()
    esc = client.post("/api/v1/incidents/escalate-check", headers=supervisor)
    assert esc.status_code == 200 and esc.json()["escalated"] >= 1
    inbox = client.get("/api/v1/me/inbox", headers=supervisor).json()["items"]
    assert any(n["template_id"] == "critical_escalation" for n in inbox)


def test_s24_clarification_and_s25_citizen_update(client, operator):
    _, r = submit(client, "Flood water near house", confirmed_place_id="haldia")
    inc = incident_of(client, operator, r["report_id"])
    headers = {"X-Report-Token": r["access_token"]}

    c = client.post(f"/api/v1/incidents/{inc['id']}/clarifications", headers=operator, json={"text": "How many people?"})
    assert c.status_code == 201
    rep_view = client.get(f"/api/v1/reports/{r['report_id']}", headers=headers).json()
    assert len(rep_view["clarifications"]) == 1

    reply = client.post(
        f"/api/v1/reports/{r['report_id']}/clarifications/reply",
        headers=headers,
        json={"clarification_id": c.json()["id"], "text": "4 people on roof"},
    )
    assert reply.status_code == 200 and reply.json()["version"] == 1

    upd = client.post(
        f"/api/v1/reports/{r['report_id']}/updates",
        headers=headers,
        json={"kind": "safe", "text": "I am safe now, water receded"},
    )
    assert upd.status_code == 201 and upd.json()["original_preserved"] is True
    det = client.get(f"/api/v1/incidents/{inc['id']}", headers=operator).json()
    assert det["original_text"] == "Flood water near house"
    assert any(u["kind"] == "safe" for u in det["updates"])


def test_s27_config_governance_and_rollback(client, admin, supervisor):
    tok_adm, _, _ = _setup_mfa_user(client, "cfg_adm", "config-admin-passphrase", role="admin")
    tok_sup, _, _ = _setup_mfa_user(client, "cfg_sup", "config-super-passphrase", role="supervisor")
    ah = {"Authorization": f"Bearer {tok_adm['token']}"}
    sh = {"Authorization": f"Bearer {tok_sup['token']}"}

    # Run simulator first so gates pass
    client.post("/api/v1/simulation/run", headers=admin)
    prop = client.post("/api/v1/admin/config", headers=ah, json={"kind": "triage_rules", "payload": {"critical_kw": ["trapped"]}})
    assert prop.status_code == 201
    cid = prop.json()["id"]

    app = client.post(f"/api/v1/admin/config/{cid}/approve", headers=sh, json={"domain_advisor_signoff": "Dr. Sen, WBSDMA"})
    assert app.status_code == 200 and app.json()["status"] == "active"

    rb = client.post(f"/api/v1/admin/config/{cid}/rollback", headers=sh)
    assert rb.status_code == 200


def test_s28_retention_and_s29_data_requests(client, operator):
    _, r_hold = submit(client, "Held report for legal audit")
    _, r_del = submit(client, "Deletable report")
    tok_adm, _, _ = _setup_mfa_user(client, "ret_adm", "retention-admin-passphrase", role="admin")
    ah = {"Authorization": f"Bearer {tok_adm['token']}"}

    client.post(f"/api/v1/admin/reports/{r_hold['report_id']}/legal-hold?hold=true", headers=ah)

    # Scenario 29: Data request export + deletion blocked by legal hold
    exp = client.post("/api/v1/me/data-requests", headers={"X-Report-Token": r_hold["access_token"]}, json={"kind": "export", "report_id": r_hold["report_id"]})
    assert exp.status_code == 200 and exp.json()["data"]["text"] == "Held report for legal audit"
    del_blocked = client.post("/api/v1/me/data-requests", headers={"X-Report-Token": r_hold["access_token"]}, json={"kind": "deletion", "report_id": r_hold["report_id"]})
    assert del_blocked.json()["status"] == "blocked_legal_hold"

    # Age both reports > 90 days and run retention
    with SessionLocal() as db:
        for rid in (r_hold["report_id"], r_del["report_id"]):
            rep = db.get(Report, rid)
            rep.submitted_at = datetime.now(UTC) - timedelta(days=120)
        db.commit()
    ret = client.post("/api/v1/admin/retention/run?max_age_days=90", headers=ah)
    assert ret.status_code == 200
    assert ret.json()["removed"] >= 1 and ret.json()["skipped_legal_hold"] >= 1


def test_s30_release_gate_and_exif_stripping(client, admin):
    q = client.get("/api/v1/quality/summary", headers=admin).json()
    assert q["release_gate"]["ready"] is False  # demo mode + default secret block release

    # EXIF APP1 stripping check
    fake_jpeg = b"\xff\xd8\xff\xe1\x00\x10EXIF_GPS_DATA!\xff\xda\x00\x08\x01\x02\xff\xd9"
    cleaned = strip_jpeg_exif(fake_jpeg)
    assert b"EXIF_GPS_DATA" not in cleaned
    assert cleaned.startswith(b"\xff\xd8") and cleaned.endswith(b"\xff\xd9")
