# CrisisSense // India — API Reference

Base URL: `/api/v1` (Swagger UI available at `/docs`).

## 1. Health & Readiness

| Method | Path | Auth | Description |
| --- | --- | --- | --- |
| `GET` | `/api/v1/health` | Public | Liveness check (`{"status": "ok", "time": "..."}`) |
| `GET` | `/api/v1/system/health` | Operator+ | Subsystem status: `gemini`, `database`, `geocoder`, `storage`, `search_verification` |

## 2. Authentication & Session Security

| Method | Path | Auth | Description |
| --- | --- | --- | --- |
| `POST` | `/api/v1/auth/login` | Public | Staff login (returns `token`, `refresh_token`, `expires_in: 1800`, `role`, `mfa_enrolled`) |
| `POST` | `/api/v1/auth/firebase` | Public | Exchange Firebase ID token for CrisisSense session |
| `POST` | `/api/v1/auth/refresh` | Public | Rotate refresh token |
| `POST` | `/api/v1/auth/logout` | Bearer | Revoke active session |
| `POST` | `/api/v1/break-glass` | Admin | Time-boxed, audited emergency elevation (1h) |

## 3. Citizen Intake & Capability Receipts

| Method | Path | Auth | Description |
| --- | --- | --- | --- |
| `POST` | `/api/v1/reports` | Public (Idempotent) | Persist-first citizen report intake; supports `Idempotency-Key` and returns `report_id` + `report_token` |
| `GET` | `/api/v1/reports/{report_id}/status` | `X-Report-Token` | Citizen report status tracking |
| `DELETE` | `/api/v1/reports/{report_id}` | `X-Report-Token` | Citizen report withdrawal |
| `GET` | `/api/v1/tts` | Public | Server-side multilingual TTS (`en`, `bn`, `hi`) via `gTTS` |

## 4. Incident Queue, Lifecycle & Four-Eyes Operations

| Method | Path | Auth | Description |
| --- | --- | --- | --- |
| `GET` | `/api/v1/incidents` | Operator+ | SQL-filtered & paged incident queue (`priority`, `status`, `simulated`, `limit`, `offset`) |
| `GET` | `/api/v1/incidents/{id}` | Operator+ | Full incident detail, extracted fields, audit diff history, allowed next statuses |
| `POST` | `/api/v1/incidents/{id}/decisions` | Operator / Supervisor | Record priority/status/location override with mandatory reason (routes sensitive actions to four-eyes approval) |
| `GET` | `/api/v1/approvals` | Supervisor / Admin | List pending four-eyes approvals |
| `GET/POST` | `/api/v1/teams` & `/api/v1/teams/assignments` | Operator+ | Rescue team directory and four-eyes assignment proposals/approvals/status transitions |
| `GET/POST` | `/api/v1/resources` & `/api/v1/resources/allocations` | Operator+ | Inventory tracking and transaction-safe reserve → approve allocations |
| `GET/POST` | `/api/v1/evacuations` | Operator+ | Evacuation & vulnerable-person tasks |

## 5. Intelligence, Simulation, Analytics & Trust

| Method | Path | Auth | Description |
| --- | --- | --- | --- |
| `POST` | `/api/v1/copilot/query` | Operator+ | AI Command Copilot (`gemini-3.5-flash-lite` + live DB-grounded fallback) |
| `GET` | `/api/v1/analytics/overview` | Operator+ | 24h volume, severity distribution, and operational metrics |
| `GET/POST` | `/api/v1/advisories` | Operator+ / Public read | Multilingual public disaster advisories |
| `GET` | `/api/v1/weather` | Operator+ | Coastal/regional weather risk summary |
| `GET/POST` | `/api/v1/simulate-night` | Operator+ | Control 11-event training replay (`step`, `run-all`, `reset`) |
| `POST` | `/api/v1/admin/seed-demo` | Admin | On-demand loader for All-India demo dataset |
| `GET` | `/api/v1/trust/evaluate` | Operator+ | Run evaluation benchmark across `core`, `heldout`, `dev`, or `all` splits |
