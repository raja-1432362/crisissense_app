"""Tests for Rescue Team & Field Operations module (Section 12 & 14)."""
from __future__ import annotations


def test_team_lifecycle_assignment_conflict_and_checkin(client, admin):
    # Submit two reports to create incidents
    r1 = client.post(
        "/api/v1/reports",
        json={"idempotency_key": "team-inc-1", "text": "Flood water rising, 4 people trapped in house"},
    )
    assert r1.status_code == 201

    r2 = client.post(
        "/api/v1/reports",
        json={"idempotency_key": "team-inc-2", "text": "Fire in warehouse, 2 workers injured"},
    )
    assert r2.status_code == 201

    listed = client.get("/api/v1/incidents?simulated=false", headers=admin).json()["items"]
    inc1 = listed[0]["id"]
    inc2 = listed[1]["id"]

    # Create a response team
    ct = client.post(
        "/api/v1/teams",
        headers=admin,
        json={"name": "NDRF Boat Alpha", "unit_type": "boat", "district": "All-India", "lead_name": "Capt. Roy"},
    )
    assert ct.status_code == 201
    team_id = ct.json()["id"]

    # Assign team to incident 1
    a1 = client.post(
        f"/api/v1/teams/{team_id}/assign",
        headers=admin,
        json={"incident_id": inc1, "reason": "Confirmed flood rescue required"},
    )
    assert a1.status_code == 200
    assert a1.json()["status"] == "assigned"

    # Double-assignment to incident 2 must be blocked (409 Conflict)
    a2 = client.post(
        f"/api/v1/teams/{team_id}/assign",
        headers=admin,
        json={"incident_id": inc2, "reason": "Attempt conflicting double assignment"},
    )
    assert a2.status_code == 409

    # Field check-in with hazard flag
    chk = client.post(
        f"/api/v1/teams/{team_id}/checkin",
        headers=admin,
        json={"status": "on_site", "note": "Downed power line near approach road", "hazard_flag": True},
    )
    assert chk.status_code == 200
    assert chk.json()["team_status"] == "on_site"

    upds = client.get(f"/api/v1/teams/{team_id}/updates", headers=admin)
    assert upds.status_code == 200
    assert upds.json()["items"][0]["hazard_flag"] is True

    # Release team back to available
    rel = client.post(
        f"/api/v1/teams/{team_id}/assign",
        headers=admin,
        json={"incident_id": None, "reason": "Rescue operation completed"},
    )
    assert rel.status_code == 200
    assert rel.json()["status"] == "available"
