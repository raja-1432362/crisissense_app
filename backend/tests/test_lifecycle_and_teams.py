"""Incident lifecycle state machine, DB-level pagination, and response teams/assignments."""
import uuid

import pytest
from conftest import incident_of, submit
from sqlalchemy.exc import IntegrityError
from test_v1_1_acceptance import _setup_mfa_user

from app.db import SessionLocal
from app.models import AuditEvent, TeamAssignment

API = "/api/v1"


def _new_incident(client, operator, text="Water is rising, family trapped on roof", **kw):
    _, r = submit(client, text, **kw)
    return incident_of(client, operator, r["report_id"])


def _status(client, headers, inc_id, value, reason="operator review"):
    return client.post(f"{API}/incidents/{inc_id}/decisions", headers=headers,
                       json={"kind": "status", "value": value, "reason": reason})


def _team(client, coordinator, **kw):
    body = {"name": f"Team {uuid.uuid4().hex[:8]}", "kind": "rescue", **kw}
    r = client.post(f"{API}/teams", headers=coordinator, json=body)
    assert r.status_code == 201, r.text
    return r.json()


def _propose(client, headers, inc_id, team_id, objective="Evacuate trapped family"):
    return client.post(f"{API}/incidents/{inc_id}/assignments", headers=headers,
                       json={"team_id": team_id, "objective": objective})


def _approve(client, headers, aid, reason="Approved for dispatch"):
    return client.post(f"{API}/assignments/{aid}/decision", headers=headers, json={"decision": "approve", "reason": reason})


def _progress(client, headers, aid, event, note=None, source="control_room"):
    return client.post(f"{API}/assignments/{aid}/progress", headers=headers, json={"event": event, "note": note, "source": source})


# ---- lifecycle state machine ------------------------------------------------------------------

def test_status_transitions_and_reopen_are_enforced(client, operator):
    inc = _new_incident(client, operator)
    assert inc["status"] == "new"
    assert _status(client, operator, inc["id"], "closed").status_code == 409  # must be reviewed first
    assert _status(client, operator, inc["id"], "new").status_code == 409  # no-op
    assert _status(client, operator, inc["id"], "not_a_status").status_code == 422
    assert _status(client, operator, inc["id"], "triage").status_code == 200
    assert _status(client, operator, inc["id"], "closed", "Resolved by phone").status_code == 200
    bad = _status(client, operator, inc["id"], "confirmed")
    assert bad.status_code == 409 and "triage" in bad.json()["detail"]  # tells the operator what IS allowed
    assert _status(client, operator, inc["id"], "triage", "New information received").status_code == 200

    detail = client.get(f"{API}/incidents/{inc['id']}", headers=operator).json()
    assert detail["status"] == "triage" and "closed" in detail["allowed_next_statuses"]
    with SessionLocal() as db:
        events = db.query(AuditEvent).filter(AuditEvent.entity_id == inc["id"], AuditEvent.action == "incident.reopened").all()
    assert len(events) == 1 and events[0].reason == "New information received"


def test_rejected_incident_is_preserved_and_can_be_reopened(client, operator):
    inc = _new_incident(client, operator, "Small road blockage reported")
    assert _status(client, operator, inc["id"], "rejected", "Cannot be corroborated").status_code == 200
    detail = client.get(f"{API}/incidents/{inc['id']}", headers=operator).json()
    assert detail["original_text"] and detail["status"] == "rejected"  # evidence is not destroyed
    assert _status(client, operator, inc["id"], "closed").status_code == 409
    assert _status(client, operator, inc["id"], "triage", "Second source confirms").status_code == 200


# ---- pagination / search ----------------------------------------------------------------------

def test_incident_pagination_is_stable_and_priority_ordered(client, operator):
    tag = uuid.uuid4().hex[:8]
    for i in range(5):
        submit(client, f"pagetest {tag} flooding on road {i}")
    full = client.get(f"{API}/incidents?q={tag}&limit=200", headers=operator).json()
    assert full["total"] == 5 and len(full["items"]) == 5
    ranks = {"critical": 3, "high": 2, "medium": 1, "low": 0}
    seq = [ranks[i["priority"]] for i in full["items"]]
    assert seq == sorted(seq, reverse=True)

    p1 = client.get(f"{API}/incidents?q={tag}&limit=2&offset=0", headers=operator).json()
    p2 = client.get(f"{API}/incidents?q={tag}&limit=2&offset=2", headers=operator).json()
    p3 = client.get(f"{API}/incidents?q={tag}&limit=2&offset=4", headers=operator).json()
    ids = [i["id"] for p in (p1, p2, p3) for i in p["items"]]
    assert p1["total"] == p2["total"] == p3["total"] == 5
    assert ids == [i["id"] for i in full["items"]]  # pages concatenate to the full ordered list, no overlap

    odd = client.get(f"{API}/incidents?q={tag}&limit=0&offset=-9", headers=operator).json()
    assert odd["limit"] == 1 and odd["offset"] == 0 and len(odd["items"]) == 1


def test_verification_filter_still_works_with_paging(client, operator):
    tag = uuid.uuid4().hex[:8]
    submit(client, f"verif {tag} fire near market")
    res = client.get(f"{API}/incidents?q={tag}&verification=Pending&limit=1", headers=operator).json()
    assert all(i["verification"] == "Pending" for i in res["items"])
    none = client.get(f"{API}/incidents?q={tag}&verification=Verified", headers=operator).json()
    assert none["total"] == 0 and none["items"] == []


def test_redacted_roles_cannot_probe_report_text_via_search(client, operator, auditor):
    token = f"zebra{uuid.uuid4().hex[:10]}"
    submit(client, f"Secret detail {token} building collapse")
    assert client.get(f"{API}/incidents?q={token}", headers=operator).json()["total"] == 1
    leak = client.get(f"{API}/incidents?q={token}", headers=auditor).json()
    assert leak["total"] == 0 and leak["items"] == []


# ---- teams ------------------------------------------------------------------------------------

def test_team_creation_permissions_and_unknowns(client, operator, coordinator, auditor):
    body = {"name": f"Unknown size {uuid.uuid4().hex[:6]}", "kind": "medical", "capabilities": ["first_aid"]}
    assert client.post(f"{API}/teams", headers=operator, json=body).status_code == 403
    assert client.post(f"{API}/teams", headers=auditor, json=body).status_code == 403
    r = client.post(f"{API}/teams", headers=coordinator, json=body)
    assert r.status_code == 201
    team = r.json()
    assert team["member_count"] is None and team["status"] == "available"  # unknown stays unknown, never 0
    assert client.post(f"{API}/teams", headers=coordinator, json=body).status_code == 409
    assert client.post(f"{API}/teams", headers=coordinator, json={**body, "name": "x", "kind": "wizard"}).status_code == 422
    listed = client.get(f"{API}/teams?kind=medical", headers=auditor).json()
    assert any(t["id"] == team["id"] for t in listed["items"])
    patched = client.patch(f"{API}/teams/{team['id']}", headers=coordinator, json={"member_count": 6})
    assert patched.status_code == 200 and patched.json()["member_count"] == 6


def test_full_assignment_lifecycle_with_human_approval(client, operator, supervisor, coordinator):
    inc = _new_incident(client, operator)
    team = _team(client, coordinator, region=None)
    r = _propose(client, operator, inc["id"], team["id"])
    assert r.status_code == 201
    a = r.json()
    assert a["status"] == "proposed"
    # a proposal alone dispatches nothing
    assert client.get(f"{API}/teams", headers=operator).json()["items"]
    t_now = next(t for t in client.get(f"{API}/teams", headers=operator).json()["items"] if t["id"] == team["id"])
    assert t_now["status"] == "available" and t_now["current_assignment"] is None
    # field events cannot be recorded before approval
    assert _progress(client, operator, a["id"], "en_route").status_code == 409

    appr = _approve(client, supervisor, a["id"])
    assert appr.status_code == 200 and appr.json()["status"] == "approved" and appr.json()["decided_by"] == "supervisor"
    assert _approve(client, supervisor, a["id"]).status_code == 409  # not approvable twice

    assert _progress(client, operator, a["id"], "on_site").status_code == 409  # cannot skip steps
    for event, team_status in (("acknowledged", "mobilizing"), ("en_route", "en_route"), ("on_site", "on_site")):
        res = _progress(client, operator, a["id"], event, note="radio check-in", source="manual_checkin")
        assert res.status_code == 200, res.text
        cur = next(t for t in client.get(f"{API}/teams", headers=operator).json()["items"] if t["id"] == team["id"])
        assert cur["status"] == team_status and cur["current_assignment"]["id"] == a["id"]
    done = _progress(client, operator, a["id"], "completed", note="Family evacuated")
    assert done.status_code == 200 and done.json()["closed_at"] and done.json()["last_update_source"] == "control_room"
    assert _progress(client, operator, a["id"], "cancelled", note="too late to cancel").status_code == 409

    ret = next(t for t in client.get(f"{API}/teams", headers=operator).json()["items"] if t["id"] == team["id"])
    assert ret["status"] == "returning" and ret["current_assignment"] is None
    assert client.post(f"{API}/teams/{team['id']}/returned", headers=operator).json()["status"] == "available"

    detail = client.get(f"{API}/incidents/{inc['id']}", headers=operator).json()
    kinds = [t["kind"] for t in detail["timeline"]]
    for k in ("assignment_proposed", "assignment_approved", "assignment_acknowledged", "assignment_on_site", "assignment_completed"):
        assert k in kinds
    assert detail["assignments"][0]["status"] == "completed"
    assert detail["version"] > inc["version"]


def test_four_eyes_proposer_cannot_approve_own_assignment(client, operator, supervisor, coordinator):
    inc = _new_incident(client, operator)
    team = _team(client, coordinator)
    a = _propose(client, supervisor, inc["id"], team["id"]).json()
    r = _approve(client, supervisor, a["id"])
    assert r.status_code == 403 and "Four-eyes" in r.json()["detail"]
    assert _approve(client, coordinator, a["id"]).status_code == 200  # a different approver is fine


def test_operator_cannot_approve_and_decline_requires_reason(client, operator, supervisor, coordinator):
    inc = _new_incident(client, operator)
    team = _team(client, coordinator)
    a = _propose(client, operator, inc["id"], team["id"]).json()
    assert _approve(client, operator, a["id"]).status_code == 403
    assert client.post(f"{API}/assignments/{a['id']}/decision", headers=supervisor, json={"decision": "decline", "reason": "no"}).status_code == 422
    d = client.post(f"{API}/assignments/{a['id']}/decision", headers=supervisor,
                    json={"decision": "decline", "reason": "Road is impassable for this team"})
    assert d.status_code == 200 and d.json()["status"] == "declined"
    # the proposal record is kept, and the team is untouched
    team_now = next(t for t in client.get(f"{API}/teams", headers=operator).json()["items"] if t["id"] == team["id"])
    assert team_now["status"] == "available"
    assert client.get(f"{API}/incidents/{inc['id']}/assignments", headers=operator).json()["items"][0]["status"] == "declined"


def test_team_cannot_be_double_booked(client, operator, supervisor, coordinator):
    inc_a = _new_incident(client, operator, "Flood at east bank, people stranded")
    inc_b = _new_incident(client, operator, "Landslide blocking the road, one injured")
    team = _team(client, coordinator)
    a = _propose(client, operator, inc_a["id"], team["id"]).json()
    b = _propose(client, operator, inc_b["id"], team["id"]).json()  # proposing is allowed...
    assert _approve(client, supervisor, a["id"]).status_code == 200
    blocked = _approve(client, supervisor, b["id"])  # ...approving a second active job is not
    assert blocked.status_code == 409 and "not available" in blocked.json()["detail"]
    assert _propose(client, operator, inc_a["id"], team["id"]).status_code == 409  # duplicate on same incident

    # free the team, then the second assignment can proceed
    for ev in ("acknowledged", "en_route", "on_site", "completed"):
        assert _progress(client, operator, a["id"], ev).status_code == 200
    assert _approve(client, supervisor, b["id"]).status_code == 409  # still 'returning'
    client.post(f"{API}/teams/{team['id']}/returned", headers=operator)
    assert _approve(client, supervisor, b["id"]).status_code == 200


def test_database_itself_rejects_two_active_assignments_for_one_team(client, operator, coordinator):
    inc_a = _new_incident(client, operator, "Fire in godown, people inside")
    inc_b = _new_incident(client, operator, "Boat capsized near the ghat")
    team = _team(client, coordinator)
    with SessionLocal() as db:
        db.add(TeamAssignment(incident_id=inc_a["id"], team_id=team["id"], status="approved", objective="one", proposed_by="t"))
        db.commit()
        db.add(TeamAssignment(incident_id=inc_b["id"], team_id=team["id"], status="en_route", objective="two", proposed_by="t"))
        with pytest.raises(IntegrityError):
            db.commit()
        db.rollback()
        # a non-active row for the same team is still allowed
        db.add(TeamAssignment(incident_id=inc_b["id"], team_id=team["id"], status="proposed", objective="three", proposed_by="t"))
        db.commit()


def test_cancel_requires_reason_and_releases_team(client, operator, supervisor, coordinator):
    inc = _new_incident(client, operator)
    team = _team(client, coordinator)
    a = _propose(client, operator, inc["id"], team["id"]).json()
    _approve(client, supervisor, a["id"])
    assert _progress(client, operator, a["id"], "cancelled").status_code == 422
    assert _progress(client, operator, a["id"], "cancelled", note="abc").status_code == 422
    r = _progress(client, operator, a["id"], "cancelled", note="Incident handled by another unit")
    assert r.status_code == 200 and r.json()["status"] == "cancelled"
    team_now = next(t for t in client.get(f"{API}/teams", headers=operator).json()["items"] if t["id"] == team["id"])
    assert team_now["status"] == "available"  # never left the base


def test_unavailable_teams_and_active_teams_cannot_be_toggled(client, operator, supervisor, coordinator):
    inc = _new_incident(client, operator)
    team = _team(client, coordinator)
    off = client.post(f"{API}/teams/{team['id']}/status", headers=supervisor, json={"status": "unavailable", "reason": "Vehicle under repair"})
    assert off.status_code == 200 and off.json()["status"] == "unavailable"
    assert _propose(client, operator, inc["id"], team["id"]).status_code == 409
    assert client.post(f"{API}/teams/{team['id']}/status", headers=operator, json={"status": "available", "reason": "repaired ok"}).status_code == 403
    client.post(f"{API}/teams/{team['id']}/status", headers=supervisor, json={"status": "available", "reason": "Repair finished"})
    a = _propose(client, operator, inc["id"], team["id"]).json()
    _approve(client, supervisor, a["id"])
    busy = client.post(f"{API}/teams/{team['id']}/status", headers=supervisor, json={"status": "unavailable", "reason": "Trying to bail out"})
    assert busy.status_code == 409


def test_closed_and_simulated_incidents_cannot_be_assigned(client, operator, admin, coordinator):
    team = _team(client, coordinator)
    inc = _new_incident(client, operator)
    _status(client, operator, inc["id"], "triage")
    _status(client, operator, inc["id"], "closed", "Resolved")
    blocked = _propose(client, operator, inc["id"], team["id"])
    assert blocked.status_code == 409 and "reopen" in blocked.json()["detail"]

    client.post(f"{API}/simulation/run", headers=admin)
    sim = client.get(f"{API}/incidents?simulated=true", headers=operator).json()["items"]
    assert sim
    s = _propose(client, operator, sim[0]["id"], team["id"])
    assert s.status_code == 409 and "Simulated" in s.json()["detail"]


def test_assignment_permissions_and_region_scope(client, operator, auditor, coordinator):
    kol = _new_incident(client, operator, "Fire in market", confirmed_place_id="kolkata")
    nan = _new_incident(client, operator, "Flood in village", confirmed_place_id="nandigram")
    team = _team(client, coordinator)
    assert _propose(client, auditor, kol["id"], team["id"]).status_code == 403
    assert client.get(f"{API}/incidents/{kol['id']}/assignments", headers=auditor).status_code == 200

    tok, _, _ = _setup_mfa_user(client, f"kol_team_{uuid.uuid4().hex[:5]}", "kolkata-scoped-passphrase", role="operator", scope_region="Kolkata")
    kh = {"Authorization": f"Bearer {tok['token']}"}
    assert _propose(client, kh, nan["id"], team["id"]).status_code == 403  # outside region
    assert client.get(f"{API}/incidents/{nan['id']}/assignments", headers=kh).status_code == 403
    ok = _propose(client, kh, kol["id"], team["id"])
    assert ok.status_code == 201
    # teams listing is scoped too: a Kolkata-scoped user does not see unscoped/other-region teams
    other = _team(client, coordinator, region="Nandigram")
    visible = {t["id"] for t in client.get(f"{API}/teams", headers=kh).json()["items"]}
    assert other["id"] not in visible


def test_assignment_actions_are_audited(client, operator, supervisor, coordinator):
    inc = _new_incident(client, operator)
    team = _team(client, coordinator)
    a = _propose(client, operator, inc["id"], team["id"]).json()
    _approve(client, supervisor, a["id"])
    _progress(client, operator, a["id"], "acknowledged")
    with SessionLocal() as db:
        actions = [e.action for e in db.query(AuditEvent).filter(AuditEvent.entity_id == inc["id"]).order_by(AuditEvent.id)]
    for expected in ("assignment.proposed", "assignment.approved", "assignment.acknowledged"):
        assert expected in actions


def test_unknown_ids_return_404(client, operator, supervisor):
    assert client.post(f"{API}/assignments/nope/decision", headers=supervisor, json={"decision": "approve", "reason": "approve it"}).status_code == 404
    assert _progress(client, operator, "nope", "acknowledged").status_code == 404
    inc = _new_incident(client, operator)
    assert _propose(client, operator, inc["id"], "no-such-team").status_code == 404


def test_assignment_listing_filters_by_status_and_scope(client, operator, supervisor, coordinator, auditor):
    inc = _new_incident(client, operator, "Flood in Kolkata ward, elderly stranded", confirmed_place_id="kolkata")
    team = _team(client, coordinator)
    a = _propose(client, operator, inc["id"], team["id"]).json()
    pending = client.get(f"{API}/assignments?status=proposed", headers=supervisor).json()["items"]
    assert any(i["id"] == a["id"] and i["team_name"] == team["name"] for i in pending)
    _approve(client, supervisor, a["id"])
    assert all(i["id"] != a["id"] for i in client.get(f"{API}/assignments?status=proposed", headers=supervisor).json()["items"])
    assert any(i["id"] == a["id"] for i in client.get(f"{API}/assignments?status=approved", headers=auditor).json()["items"])

    tok, _, _ = _setup_mfa_user(client, f"nan_list_{uuid.uuid4().hex[:5]}", "nandigram-scoped-passphrase", role="operator", scope_region="Nandigram")
    nh = {"Authorization": f"Bearer {tok['token']}"}
    assert all(i["id"] != a["id"] for i in client.get(f"{API}/assignments?status=approved", headers=nh).json()["items"])


def test_redacted_roles_do_not_see_assignment_free_text(client, operator, supervisor, coordinator, auditor):
    secret = f"gate-code-{uuid.uuid4().hex[:8]}"
    inc = _new_incident(client, operator)
    team = _team(client, coordinator)
    a = _propose(client, operator, inc["id"], team["id"], objective=f"Use {secret} at the east entrance").json()
    _approve(client, supervisor, a["id"], reason=f"Approved, note {secret}")
    ops = client.get(f"{API}/incidents/{inc['id']}", headers=operator).json()
    assert secret in ops["assignments"][0]["objective"] and any(secret in t["text"] for t in ops["timeline"])
    aud = client.get(f"{API}/incidents/{inc['id']}", headers=auditor).json()
    assert aud["assignments"][0]["objective"] == "[REDACTED]" and aud["assignments"][0]["decision_reason"] == "[REDACTED]"
    assert aud["assignments"][0]["status"] == "approved"  # structure stays visible for audit
    assert not any(secret in t["text"] for t in aud["timeline"])
