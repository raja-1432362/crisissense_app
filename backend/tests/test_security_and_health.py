"""Security header, CORS policy, and health endpoint verification tests."""
from __future__ import annotations


def test_security_headers_present_on_health(client):
    r = client.get("/api/v1/health")
    assert r.status_code == 200
    assert r.headers.get("X-Content-Type-Options") == "nosniff"
    assert r.headers.get("X-Frame-Options") == "DENY"
    assert r.headers.get("Referrer-Policy") == "strict-origin-when-cross-origin"
    assert r.headers.get("Strict-Transport-Security") == "max-age=31536000; includeSubDomains"
    assert "default-src 'self'" in (r.headers.get("Content-Security-Policy") or "")
    assert "microphone=(self)" in (r.headers.get("Permissions-Policy") or "")


def test_cors_allows_trusted_origin_and_blocks_wildcard(client):
    trusted = client.options(
        "/api/v1/health",
        headers={
            "Origin": "https://crisissense-app.vercel.app",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert trusted.headers.get("access-control-allow-origin") == "https://crisissense-app.vercel.app"

    untrusted = client.options(
        "/api/v1/health",
        headers={
            "Origin": "https://evil-attacker.example.com",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert untrusted.headers.get("access-control-allow-origin") is None


def test_advisories_and_analytics_endpoints(client, admin):
    pub = client.post(
        "/api/v1/advisories",
        headers=admin,
        json={
            "zone": "All-India Coastal Zone",
            "severity": "orange",
            "headline_en": "Urban Waterlogging Advisory",
            "instructions_en": "Keep drinking water stored and avoid submerged feeders.",
            "headline_hi": "शहरी जलभराव चेतावनी",
            "headline_bn": "শহরাঞ্চলে জলজমা সতর্কতা",
        },
    )
    assert pub.status_code == 201
    adv_id = pub.json()["id"]

    listed = client.get("/api/v1/advisories")
    assert listed.status_code == 200
    assert any(a["id"] == adv_id and a["active"] is True for a in listed.json()["items"])

    toggled = client.patch(f"/api/v1/advisories/{adv_id}/toggle", headers=admin)
    assert toggled.status_code == 200
    assert toggled.json()["active"] is False

    analytics = client.get("/api/v1/analytics/overview", headers=admin)
    assert analytics.status_code == 200
    assert len(analytics.json()["hourly"]) == 24
    assert set(analytics.json()["by_priority"].keys()) == {"critical", "high", "medium", "low"}
