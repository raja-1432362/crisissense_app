# CrisisSense // India — System Architecture

## 1. High-Level Topology

```mermaid
flowchart LR
  subgraph Client["Frontend (React 18 + TypeScript + Vite + Tailwind + Leaflet)"]
    R["Citizen Portal (/report)<br/>IndexedDB Outbox + sw.js + Pin Map + Voice/gTTS"]
    C["Control Room (/control)<br/>Queue + Analytics + Copilot + Teams + Resources + Evacuation"]
    M["Situational Map (/map)<br/>Esri/MapTiler ROAD/SAT/TOPO + Red Alert Pins"]
    T["Trust & Eval (/trust)<br/>Held-Out/Dev Splits + Release Gate + Audit Chain"]
  end

  subgraph Backend["FastAPI Backend (Python 3.12 · /api/v1)"]
    MW["Security Headers + CORS + Socket-IP Rate Limit + RBAC / Break-Glass"]
    SG["Security Guard<br/>PII Redaction + XSS Strip + Injection Isolation"]
    EX["Extraction & Triage<br/>Gemini 3.5 Flash Lite + Circuit Breaker + Rules Fallback"]
    DD["Location-Gated Dedupe<br/>Gazetteer + Haversine Proximity"]
    LC["Lifecycle & Four-Eyes Ops<br/>Legal Transitions + DB Team Lock + Reserve/Approve"]
  end

  subgraph Data["Persistence & Audit"]
    SQL["SQLAlchemy (SQLite / PostgreSQL)"]
    MG["MongoDB Atlas Mirror (Optional)"]
    AU["SHA-256 Hash-Chained Audit Log"]
  end

  R -->|"POST /reports + Idempotency-Key"| MW
  C -->|"Bearer JWT / Firebase Auth"| MW
  M -->|"Bearer JWT"| MW
  T -->|"Bearer JWT"| MW
  MW --> SG --> EX --> DD --> LC
  LC --> SQL
  LC -.->|"Optional Best-Effort Sync"| MG
  LC --> AU
```

## 2. Modular Backend Route Layer (`backend/app/`)

| Module | Responsibility |
| --- | --- |
| `main.py` | FastAPI app initialization, lifespan startup (`seed_demo` / `seed_demo_operational` + `seed_bootstrap_admins`), security headers, CORS, SPA static serving |
| `api.py` | Citizen report intake (`/reports`), capability receipt lookup/withdraw, incident queue/detail (`/incidents`), decision overrides, resource inventory & allocations |
| `auth_routes.py` | Login, refresh, logout, Firebase ID token verification, TOTP MFA enrollment/verification, break-glass elevation |
| `team_routes.py` | Rescue team directory, four-eyes assignment proposals (`propose → approve`), status progression (`en_route → on_site → completed`), double-booking prevention |
| `command_routes.py` | AI Command Copilot (`/copilot/query`), 24h analytics + CSV export, multilingual advisories, evacuation & vulnerable-person coordination, weather |
| `ops_routes.py` | Notifications, shift handovers, system health (`/system/health`), `/simulate-night`, `/admin/seed-demo`, `/trust/evaluate`, `/tts` (`gTTS` fallback) |
| `services/security_guard.py` | Pre-LLM & pre-storage PII masking (Aadhaar, PAN, UPI, `+91` phones, email, URLs), XSS sanitization, prompt-injection detection |
| `services/extractor.py` & `priority.py` | Structured Gemini 3.5 Flash Lite extraction with circuit breaker and deterministic multilingual rules fallback |
| `services/location.py` & `dedupe.py` | All-India local gazetteer resolution and coordinate-gated duplicate detection |
| `services/lifecycle.py` & `audit.py` | Legal incident state machine (`triage → verified → dispatched → resolved`) and SHA-256 hash-chained audit trail |

## 3. Offline-First Citizen Flow (`frontend/src/lib/outbox.ts` & `public/sw.js`)

1. Citizen submits a report via `/report` (text, voice dictation, photo, or interactive Leaflet pin).
2. If offline or if the server is unreachable, the report is persisted locally in **IndexedDB** (`outbox.ts`) with a unique `idempotency_key` and marked **`Saved on this device`**.
3. When connectivity returns, **Send Queued Reports** (or background sync) replays the outbox against `POST /api/v1/reports` with `Idempotency-Key` deduplication.
4. On server acknowledgement, the citizen receives a unique **Report ID** and **`X-Report-Token`** capability receipt to track status or withdraw the report.
