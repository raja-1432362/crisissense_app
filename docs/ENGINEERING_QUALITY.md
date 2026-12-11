# Engineering quality map (six criteria)

| Criterion | Present in this repo | Not done yet |
|---|---|---|
| Code quality | Modular domains (`app/services/*`), strict Pydantic contracts, ruff + mypy config, CI gates | SonarQube, ESLint/Prettier, TypeScript frontend |
| Security | RBAC, admin MFA (TOTP), scrypt, signed tokens, per-report capability tokens (no IDOR), hash-chained audit log, upload signature/size/consent checks, rate limits, CSP + security headers, prompt-injection boundaries, gitleaks/Trivy/CodeQL in CI | Real malware scanning (uploads stay `pending_scan`), EXIF stripping, refresh tokens, DAST, formal threat model |
| Efficiency | Persist-first ingestion, background enrichment, per-stage failure isolation, idempotent retries, client backoff with jitter | Redis/Celery workers, PostGIS indexes (plain lat/lon now), k6 load tests, resumable chunked uploads |
| Testing | 24 pytest tests mapped to SRS acceptance scenarios; Disaster Scenario Simulator (16 synthetic cases) | Playwright E2E, Vitest, axe-core in CI, Hypothesis, labelled real-world evaluation set |
| Accessibility | Semantic HTML, labels, skip link, live regions, large targets, text scaling, high contrast, non-colour priority cues, text alternative for voice, list alternative to map | Formal WCAG 2.2 AA audit, screen-reader testing in Bengali/Hindi, native-speaker translation review |
| Google services | Gemini (server-side, schema-validated, rules fallback), Cloud Run-ready Dockerfile (`$PORT`) | Secret Manager, Cloud SQL, Cloud Storage, Monitoring, FCM, Maps Platform are not wired |

## Google Cloud roadmap
1. Cloud Run + Cloud SQL (PostGIS) + Secret Manager for `SECRET_KEY` and `GEMINI_API_KEY`.
2. Cloud Monitoring alerts on 5xx and queue backlog (data is in `/api/v1/quality/summary`).
3. Cloud Storage private bucket replacing `MEDIA_DIR`.
4. FCM for status updates (never the only channel).
5. Maps Platform only if cost and terms fit; keep MapLibre/OSM for offline.

## Release gate
`GET /api/v1/quality/summary` returns `release_gate`. It stays BLOCKED while demo mode is on, the default secret is in use, or the simulator shows unsafe behaviour.
