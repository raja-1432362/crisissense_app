"""Security header, CORS policy, and health endpoint verification tests."""
from __future__ import annotations


def test_security_headers_present_on_health(client):
    r = client.get("/api/v1/health")
    assert r.status_code == 200
    assert r.headers.get("X-Content-Type-Options") == "nosniff"
    assert r.headers.get("X-Frame-Options") == "DENY"
    assert r.headers.get("Referrer-Policy") == "no-referrer"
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
