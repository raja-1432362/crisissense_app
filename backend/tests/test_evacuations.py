"""Tests for Evacuation Requests & Vulnerable-Person Transport Coordination (Spec §16)."""
from __future__ import annotations


def test_evacuation_lifecycle_and_validation(client, operator, coordinator):
    create = client.post(
        "/api/v1/evacuations",
        headers=operator,
        json={
            "zone": "Coastal District",
            "pickup_point": "School Ground Ward 3",
            "destination_shelter": "Cyclone Shelter B",
            "people_count": 24,
            "vulnerable_notes": "4 elderly, 2 infants",
            "transport_needed": "boat",
        },
    )
    assert create.status_code == 201
    ev_id = create.json()["id"]
    assert create.json()["status"] == "requested"

    listed = client.get("/api/v1/evacuations", headers=operator)
    assert listed.status_code == 200
    assert any(e["id"] == ev_id and e["vulnerable_notes"] == "4 elderly, 2 infants" for e in listed.json()["items"])

    bad = client.patch(f"/api/v1/evacuations/{ev_id}/status", headers=coordinator, json={"status": "teleported"})
    assert bad.status_code == 422

    app = client.patch(f"/api/v1/evacuations/{ev_id}/status", headers=coordinator, json={"status": "approved"})
    assert app.status_code == 200
    assert app.json()["status"] == "approved"
    assert app.json()["approved_by"] is not None

    done = client.patch(f"/api/v1/evacuations/{ev_id}/status", headers=operator, json={"status": "completed"})
    assert done.status_code == 200
    assert done.json()["status"] == "completed"
