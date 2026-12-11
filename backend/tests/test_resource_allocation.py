"""Tests for transaction-safe Resource Allocation (reserve -> four-eyes approve -> capacity deduction)."""
from __future__ import annotations


def test_resource_allocation_four_eyes_and_capacity_guard(client, operator, coordinator, admin):
    # Create a live incident
    rep = client.post(
        "/api/v1/reports",
        json={"idempotency_key": "alloc-inc-1", "text": "Flooding in ward 2, 5 people need boats"},
    )
    assert rep.status_code == 201
    inc_id = client.get("/api/v1/incidents?simulated=false", headers=admin).json()["items"][0]["id"]

    # Create a resource with capacity 10
    res_create = client.post(
        "/api/v1/resources",
        headers=coordinator,
        json={"type": "boat", "name": "Rescue Boat Unit 7", "capacity": 10, "availability": "available", "source": "District Control"},
    )
    assert res_create.status_code == 200
    res_id = res_create.json()["id"]

    # Over-capacity reservation must fail with 409
    over = client.post(
        "/api/v1/resources/allocate",
        headers=operator,
        json={"resource_id": res_id, "incident_id": inc_id, "requested_qty": 15, "reason": "Need 15 seats"},
    )
    assert over.status_code == 409

    # Valid reservation by operator
    rsv = client.post(
        "/api/v1/resources/allocate",
        headers=operator,
        json={"resource_id": res_id, "incident_id": inc_id, "requested_qty": 4, "reason": "Evacuate 4 residents"},
    )
    assert rsv.status_code == 201
    alloc_id = rsv.json()["id"]

    # Self-approval must fail with 403 (or role guard)
    self_app = client.post(
        f"/api/v1/resources/allocations/{alloc_id}/approve",
        headers=operator,
        json={"confirmed_qty": 4},
    )
    assert self_app.status_code == 403

    # Different coordinator approves -> capacity deducted from 10 to 6
    app_ok = client.post(
        f"/api/v1/resources/allocations/{alloc_id}/approve",
        headers=coordinator,
        json={"confirmed_qty": 4},
    )
    assert app_ok.status_code == 200
    assert app_ok.json()["status"] == "approved"
    assert app_ok.json()["confirmed_qty"] == 4

    items = client.get("/api/v1/resources", headers=admin).json()["items"]
    boat = next(x for x in items if x["id"] == res_id)
    assert boat["capacity"] == 6
