# CrisisSense // India — Technical Audit & Production-Readiness Report

**Audit Date:** 2026-12-11  
**Repository:** `raja-1432362/crisissense_app` (`main`)

---

## 1. Existing Features That Work Correctly (Verified)
- **Persist-First Citizen Intake (`POST /api/v1/reports`):** Idempotent ingestion (`idempotency_key`), capability token (`X-Report-Token`) for citizen status/follow-up/delete without IDOR, SQLite/PostgreSQL primary store with optional MongoDB Atlas mirroring (`mongo_store.py`).
- **Offline-First Outbox (`frontend/src/lib/outbox.ts` & `public/sw.js`):** IndexedDB outbox persists reports offline, distinguishes local-only state from server receipt (`received`, `processing`, `under_review`, `action_recorded`), supports manual sync, retry, and deletion, and uses network-first navigation caching (`cs-shell-v2`).
- **Multilingual Voice, Dictation & Read Aloud (`ReportPage.tsx`, `/api/v1/tts`):** Supports `en`, `bn`, `bn-Latn`, `hi` UI + speech synthesis with server-side `gTTS` fallback for browsers lacking Indian language OS voices.
- **Security Guard (`security_guard.py`):** Pre-LLM/pre-persistence redaction of Aadhaar-like 12-digit IDs, PAN, UPI IDs, `+91`/10-digit Indian mobile numbers, emails, and URLs; HTML/script stripping; prompt-injection & delimiter-escape detection.
- **Grounded Location & Mapping (`location.py`, `MapPage.tsx`, `LocationPickerMap.tsx`):** Distinguishes `area` (dashed circle) vs confirmed point coordinates (solid dot), prevents reporter GPS from overwriting third-party reports, provides Esri `ROAD` / `SAT` / `TOPO` (with optional `VITE_MAPTILER_KEY`), Shelters overlay, and click-to-pin map on `/report`.
- **RBAC, MFA, Step-Up, Four-Eyes & Hash-Chained Audit (`auth_routes.py`, `deps.py`, `audit.py`):** Server-enforced roles (`operator`, `coordinator`, `supervisor`, `admin`, `auditor`), Firebase Google Sign-In verification + email/password, 30-min idle/token TTL, admin TOTP MFA, break-glass elevation, four-eyes approvals, and tamper-evident SHA-256 hash-chained audit logs.
- **Control Room Operations (`ControlPage.tsx`, `command_routes.py`):** Ranked queue with search/filter pills, AI Command Copilot (`POST /api/v1/command/chat` + floating drawer), SitRep generator (`POST /api/v1/sitrep`), 24h analytics + CSV export, multilingual advisories (`/api/v1/advisories`), resource `-10/+10` capacity controls, shift handovers, and SMS gateway ingestion.
- **Automated CI & Tests:** `47` backend pytest tests, `ruff`, `mypy`, `pip-audit`, `tsc --noEmit`, `6` Vitest frontend tests, `vite build`, and `npm audit` all passing.

## 2. Features That Work Partially
- **AI Extraction & Copilot (`extractor.py`, `command_routes.py`):** Uses Gemini (`gemini-2.5-flash`) with a 3-failure / 60s circuit breaker and deterministic rules fallback. Deterministic rules handle core English/Bengali/Hindi/Banglish critical patterns (`100%` on core 11-case set), while complex dialectal cases in the 104-case `eval-heldout`/`eval-dev` set require live Gemini API availability for higher recall.
- **Real-Time Updates (`GET /api/v1/stream`):** SSE endpoint exists on backend, while `ControlPage.tsx` currently polls `/incidents` every 6 seconds rather than maintaining a persistent `EventSource` subscription with automatic backoff.
- **All-India Geocoding:** Local gazetteer covers major Indian cities/districts plus Nominatim search on `/map`, but rural village/hamlet resolution outside seeded entries still depends on external Nominatim connectivity or manual operator verification.

## 3. Features Currently Broken or Unwired
- **Inbound / Outbound Telecom & Push Integrations:** `/api/v1/sms-gateway` ingests structured webhook payloads, but no live Twilio/MSG91 SMS carrier signature verification or outbound SMS/FCM push notification worker is wired.
- **Malware Scanning for Uploaded Media:** Media uploads enforce MIME magic-byte checks, size limits, and consent flags, but remain in `pending_scan` because no ClamAV/cloud scanner is connected.

## 4. Simulated / Training Features (Explicitly Isolated)
- **Night Replay (`simulate-night`) & Synthetic Disaster Simulator (`/simulation/run`):** Explicitly tagged `is_simulated=True` / `simulated=True` and isolated from live referrals and release gates.

## 5. Missing Backend Functionality for Full Government Production
- ~~Dedicated **Field Response Team** entity~~ — **Added** (`team_routes.py`, `ResponseTeam`, `TeamAssignment`): roster, capabilities, `assigned → mobilizing → en_route → on_site → returning` lifecycle, four-eyes approval, DB-enforced single active assignment per team. *Still missing:* a dedicated field-responder role/mobile UI (progress is recorded by control-room staff as manual check-ins) and field photo upload against an assignment.
- ~~Strict **Incident State-Machine Transition Validator**~~ — **Added** (`services/lifecycle.py`) for the 8 statuses the system actually uses; reopen from `closed`/`rejected` is only to `triage` and is audited as `incident.reopened`.
- **PDF/Excel** server-side report generation (currently JSON SitRep + CSV analytics export).
- **Alembic** schema migrations (currently `Base.metadata.create_all(engine)`; the new tables are additive so existing databases pick them up on start, but any future column change needs real migrations).
- Resource **allocation/reservation** (requested vs confirmed quantity, transaction-safe booking). `Resource` currently only has capacity/availability.

## 6. Security Vulnerabilities & Mitigations Applied
- **Fixed in this repo:** Replaced `allow_origins=["*"]` with explicit `ALLOWED_ORIGINS` + Vercel regex; updated `Referrer-Policy` to `strict-origin-when-cross-origin`; added HSTS, `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`, and CSP.
- **Remaining for production deployment:** Single-process in-memory rate-limit `_hits` dict (must move to Redis for multi-worker/multi-instance deployments); `Content-Security-Policy` still allows `'unsafe-inline'` in `style-src` for Tailwind/Leaflet inline styles.

## 7. Database & Data Integrity
- SQLite is the default local store (`DATABASE_URL`), with optional MongoDB Atlas document mirroring (`mongo_store.py`). For multi-instance government deployment, configure PostgreSQL/PostGIS via `DATABASE_URL`, add Alembic migrations, and run periodic encrypted backup/restore drills.

## 8. Performance & Scalability
- Frontend uses `React.lazy` route splitting + vendor chunks (`react-vendor`, `leaflet-vendor`, `firebase-vendor`).
- Backend ingestion persists first and offloads AI/location/dedupe enrichment to `BackgroundTasks`. Multi-worker scale requires moving `BackgroundTasks` to a durable queue (Redis/Celery or Cloud Tasks). (`/incidents` now paginates in SQL; only the `verification` filter still post-filters in Python.)

## 9. Production-Readiness Matrix

| Requirement | Status | Evidence / Notes |
| --- | --- | --- |
| Offline-first citizen intake & idempotency | **Completed & Verified** | `outbox.ts`, `sw.js`, `test_s2_idempotent_retry_creates_one_report` |
| PII masking & prompt-injection guard | **Completed & Verified** | `security_guard.py`, `test_security_guard_redacts_indian_pii_and_blocks_injection` |
| RBAC, MFA, step-up, audit hash-chain | **Completed & Verified** | `auth_routes.py`, `deps.py`, `test_audit_tamper_detection` |
| Control Room UI, AI Copilot, SitRep, Advisories | **Completed & Verified** | `ControlPage.tsx`, `command_routes.py`, `test_advisories_and_analytics_endpoints` |
| Automated CI (`quality`, `security`, `frontend`) | **Completed & Verified** | `.github/workflows/ci.yml` (47 pytest + 6 Vitest + mypy + ruff + tsc) |
| Live SSE push in Control Room UI | **Partially Implemented** | Backend `/stream` exists; UI polls every 6s |
| PostgreSQL/PostGIS + Alembic + Redis rate limit | **Not Implemented** | Currently SQLAlchemy (`sqlite` default) + in-memory rate limiter |
| Outbound SMS / FCM / Malware AV scanning | **Blocked by External Dependencies** | Requires carrier credentials, FCM project keys, and ClamAV service |
| Field response teams & assignments (approval-gated) | **Completed & Verified** (control-room recorded) | `team_routes.py`, `tests/test_lifecycle_and_teams.py` (19 tests), `frontend/src/__tests__/teams.test.tsx` |
| Incident lifecycle state machine | **Completed & Verified** | `services/lifecycle.py`, `test_status_transitions_and_reopen_are_enforced` |
| DB-level pagination/filtering on `/incidents` | **Completed & Verified** | `api.py:list_incidents`, `test_incident_pagination_is_stable_and_priority_ordered` |
| Field responder role / mobile field UI, PDF export, resource allocation | **Not Implemented** | See `docs/SPEC_GAP_ANALYSIS.md` |
