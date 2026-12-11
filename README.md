# CrisisSense // India — AI Emergency Triage & Disaster Coordination Platform

[![CI Quality](https://github.com/raja-1432362/crisissense_app/actions/workflows/ci.yml/badge.svg)](https://github.com/raja-1432362/crisissense_app/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

**Multilingual (`English`, `Hindi`, `Bengali`, `Banglish`) offline-first emergency intake, human-verified All-India situational mapping, AI Command Copilot (`gemini-3.5-flash-lite` + deterministic rules fallback), four-eyes team/resource coordination, and tamper-evident audit trails.**

> **Decision-Support Prototype Notice:** CrisisSense is a decision-support prototype, not a real emergency service. All AI rankings, severity scores, and resource plans require human operator verification and never auto-dispatch. For real emergencies in India, call **112**, **1070**, or **108**.

---

## Live Deployments

- **Web App (Vercel):** https://crisissense-app.vercel.app
- **API & Swagger Docs (Render):** https://crisissense-api.onrender.com/docs
- **GitHub Repository:** https://github.com/raja-1432362/crisissense_app

---

## Chosen Vertical, Approach & Assumptions

- **Chosen Vertical:** **Disaster Management & Emergency Response Triage (India)** — multilingual citizen distress intake, verified situational mapping, and human-in-the-loop control-room coordination.
- **Approach & Logic:**
  1. **Persist-First, Offline-Resilient Intake:** Citizen reports (`English`, `Hindi`, `Bengali`, `Banglish`, voice/dictation, photo, GPS/pin) are saved in an IndexedDB outbox (`outbox.ts`) when offline and synced idempotently (`Idempotency-Key`) with capability receipts (`X-Report-Token`).
  2. **Security-First AI Triage:** Every incoming message is sanitized pre-LLM (`security_guard.py`: Aadhaar/PAN/UPI/phone/email/URL redaction + XSS & prompt-injection isolation) before structured extraction via `gemini-3.5-flash-lite` with a circuit breaker and deterministic multilingual rules fallback.
  3. **Human-in-the-Loop & Four-Eyes Safety:** AI never auto-dispatches or fabricates coordinates (`null` for unknown). Operators verify/override with mandatory reasons recorded in a SHA-256 hash-chained audit log, while sensitive team/resource actions require four-eyes supervisor approval and DB-level double-booking locks.
- **How the Solution Works:** Citizens submit reports at `/report` -> FastAPI (`/api/v1/reports`) masks PII, runs extraction + location-gated deduplication, and queues incidents by SLA (`P0 15m` -> `P3 12h`) -> Control Room (`/control`) & Live Map (`/map`) enable verified triage, AI Command Copilot queries, 24h analytics, evacuations, and team/resource dispatch -> Trust Center (`/trust`) evaluates accuracy and safety across `core`, `heldout` (54), and `dev` (50) splits.
- **Assumptions Made:**
  - CrisisSense is a **decision-support platform**, not a replacement for official emergency hotlines (`112` / `1070` / `108`).
  - Unverified text locations remain withheld or marked approximate until an operator or GPS/gazetteer check confirms coordinates.
  - Free-tier cloud deployments (`CRISISSENSE_DEMO=0` on Render) auto-seed operational sample data on container restart while keeping demo login credentials disabled.

---

## Quickstart

```bash
# 1. Backend (FastAPI + SQLAlchemy + optional MongoDB Atlas)
cd backend
python -m venv .venv
.\.venv\Scripts\activate            # Windows (or source .venv/bin/activate on Linux/macOS)
pip install -r requirements-dev.txt
ruff check --config pyproject.toml app
pytest -q                          # 68 automated backend tests

# 2. Frontend (React 18 + TypeScript + Vite + Tailwind CSS)
cd ../frontend
npm ci
npm run typecheck                  # strict tsc --noEmit
npm test                           # 14 automated Vitest + RTL tests
npm run build                      # code-split Vite production bundle
```

Run both together locally:
```bash
cd backend && python -m uvicorn app.main:app --host 127.0.0.1 --port 8080
```
- **Landing / Hero:** `http://127.0.0.1:8080/`
- **Citizen Emergency Portal:** `http://127.0.0.1:8080/report`
- **Control Room:** `http://127.0.0.1:8080/control`
- **All-India Situational Map:** `http://127.0.0.1:8080/map`
- **Trust & Evaluation Center:** `http://127.0.0.1:8080/trust`

---

## 90-Second Judge Walkthrough

1. **0:00–0:25 · Offline-First Citizen Intake (`/report`):**
   - Switch between **English, বাংলা, Banglish, and हिन्दी**, test **Read Aloud** (Web Speech + server-side `gTTS` fallback), record voice/dictation, or click the interactive **Pin Map** (`LocationPickerMap.tsx`) / **GPS** button.
   - Submit with or without internet: reports save to the local **IndexedDB outbox** (`outbox.ts`) and display `Saved on this device` until server receipt (`X-Report-Token` capability receipt + delete/status tracking).
2. **0:25–0:50 · Control Room, Lifecycle & Four-Eyes Ops (`/control`):**
   - Inspect the ranked queue (`Critical P0 → Low P3`) with search, filter pills (`All`, `Needs Verify`, `Critical`, `High`, `Medium`, `Low`), legal lifecycle transitions (`services/lifecycle.py`), and **`AI Chat`** (`gemini-3.5-flash-lite` + question-aware DB-grounded fallback).
   - Test **24h Analytics + CSV Export**, **Multilingual Advisories**, **Four-Eyes Team Assignments** (`propose → approve → en_route → on_site → completed`), **Transaction-Safe Resource Allocations**, and **Evacuation & Vulnerable-Person Tasks**.
3. **0:50–1:10 · All-India Situational Map & Simulate Night (`/map` & `/control`):**
   - View pulsing **Red Alert (`!`)** pins for Critical incidents, **Plotted vs. Withheld (no coordinates)** counts, **Esri `ROAD` / `SAT` / `TOPO`** layers (plus optional `VITE_MAPTILER_KEY`), and **Shelters & Units** overlay.
   - Run **Simulate Night** (`Step +1` / `1x–2x` / `Run Night` / `Reset`) isolated via `is_simulated=True`.
4. **1:10–1:30 · Trust & Evaluation Center (`/trust`):**
   - Switch between **`Held-Out (54)`**, **`Dev (50)`**, and **`All (104)`** evaluation splits, inspect the 4×4 confusion matrix, Per-Language Accuracy, Release Gate, and SHA-256 hash-chained Audit Log.

---

## Architecture

```mermaid
flowchart LR
  C["Citizen Portal (/report)<br/>IndexedDB Outbox + sw.js + Pin Map"] -->|REST + Idempotency Key| API["FastAPI Backend<br/>Rate Limit + Security Headers + RBAC"]
  O["Control Room & Map (/control, /map, /trust)<br/>React 18 + Vite + Leaflet"] -->|Bearer JWT / Firebase Auth| API
  API --> SG["Security Guard<br/>PII Masking + XSS + Injection Scan"]
  SG --> AI["Extraction & Triage<br/>Gemini 3.5 Flash Lite + Rules Fallback"]
  AI --> DB["SQLAlchemy (SQLite / PostgreSQL)"]
  AI --> MG["MongoDB Atlas Mirror (Optional)"]
  API --> AU["SHA-256 Hash-Chained Audit Log"]
```

---

## Measured Verification & Safety Summary

| Metric / Gate | Observed Result | Scope & Evidence |
| --- | --- | --- |
| **Automated Backend Tests** | **68 / 68 passing** | `pytest -q` (`backend/tests/`) |
| **Automated Frontend Tests** | **14 / 14 passing** | `vitest run` (`frontend/src/__tests__/`) |
| **Static Analysis & Typecheck** | **0 errors** | `ruff check`, `mypy app`, `pyright`, `tsc --noEmit` |
| **Dependency & Security Scans** | **Passing in CI** | `pip-audit`, `npm audit --omit=dev --audit-level=critical` |
| **Core Multilingual Recall** | **100% (1.0) · 0.125 ms p50** | Calibrated 11-case EN/HI/BN/Banglish core set (`backend/app/services/trust_eval.py`) |
| **Expanded Benchmark Splits** | **100% Cat. Acc · 55% Offline Crit. Recall (54 Held-Out)** | `data/eval-heldout.json` (54), `data/eval-dev.json` (50), `104` total (`docs/EVALUATION.md`) |
| **PII & Injection Guard** | **0 PII leaks · 0 injection bypasses (104/104)** | Aadhaar, PAN, UPI, +91, Email, URL, `<script>` redacted pre-LLM (`test_trust_and_security_guard.py`) |
| **Location-Gated Dedupe** | **0 unsafe merges (104/104)** | Coordinates + Haversine proximity required before merge (`services/dedupe.py`) |
| **Double-Booking & Four-Eyes** | **DB-enforced** | Partial unique index on active `TeamAssignment` + 403 self-approval block |
| **Bundle Efficiency** | **26.25 kB (`8.21 kB` gzip) entry** | Route-level `React.lazy` + `react`/`leaflet`/`firebase` vendor chunks |

---

## Requirement Coverage Matrix

| # | Capability | Implementation | Test / Verification |
| --- | --- | --- | --- |
| 1 | Persist-first idempotent citizen intake & capability receipts | `backend/app/services/ingest.py`, `backend/app/api.py` | `backend/tests/test_acceptance.py` |
| 2 | Offline IndexedDB outbox & network-first service worker | `frontend/src/lib/outbox.ts`, `frontend/public/sw.js` | `docs/ACCEPTANCE.md` |
| 3 | Multilingual intake, voice/dictation & `gTTS` read aloud | `frontend/src/pages/ReportPage.tsx`, `backend/app/ops_routes.py` | `frontend/src/__tests__/i18n.test.ts` |
| 4 | Pre-LLM PII masking, XSS & prompt-injection guard | `backend/app/services/security_guard.py` | `backend/tests/test_trust_and_security_guard.py` |
| 5 | Gemini 3.5 Flash Lite extraction + circuit breaker + rules fallback | `backend/app/services/extractor.py`, `backend/app/services/priority.py` | `backend/tests/test_v1_1_acceptance.py` |
| 6 | Location-gated deduplication & grounded gazetteer | `backend/app/services/dedupe.py`, `backend/app/services/location.py` | `backend/tests/test_acceptance.py` |
| 7 | Legal incident lifecycle state machine & SQL `/incidents` paging | `backend/app/services/lifecycle.py`, `backend/app/api.py` | `backend/tests/test_lifecycle_and_teams.py` |
| 8 | Four-eyes team assignments & double-booking DB lock | `backend/app/team_routes.py`, `frontend/src/components/TeamsPanel.tsx` | `backend/tests/test_lifecycle_and_teams.py`, `frontend/src/__tests__/teams.test.tsx` |
| 9 | Transaction-safe resource allocations (`reserve → approve`) | `backend/app/models.py`, `backend/app/api.py` | `backend/tests/test_resource_allocation.py` |
| 10 | Evacuation & vulnerable-person coordination | `backend/app/command_routes.py`, `frontend/src/pages/ControlPage.tsx` | `backend/tests/test_evacuations.py` |
| 11 | All-India map (`ROAD`/`SAT`/`TOPO`, Red Alerts, click-to-pin) | `frontend/src/pages/MapPage.tsx`, `frontend/src/components/LocationPickerMap.tsx` | `frontend/src/__tests__/components.test.tsx` |
| 12 | AI Command Copilot (`gemini-3.5-flash-lite` + live DB fallback) | `backend/app/command_routes.py`, `frontend/src/components/TopNav.tsx` | `backend/tests/test_promptwars_features.py` |
| 13 | 24h analytics + CSV export & multilingual advisories | `backend/app/command_routes.py`, `frontend/src/pages/ControlPage.tsx` | `backend/tests/test_security_and_health.py` |
| 14 | RBAC, Firebase Auth, TOTP MFA, break-glass & SHA-256 audit | `backend/app/auth_routes.py`, `backend/app/deps.py`, `backend/app/services/audit.py` | `backend/tests/test_v1_1_acceptance.py` |

---

## Documentation

- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) — Mermaid system topology, modular FastAPI route layer, offline IndexedDB outbox, and SHA-256 audit chain.
- [docs/API.md](docs/API.md) — Complete REST API reference (`/api/v1/*`), capability receipts, four-eyes ops, and Swagger docs.
- [docs/EVALUATION.md](docs/EVALUATION.md) — `core` (11), `heldout` (54), `dev` (50), and `all` (104) evaluation methodology, confusion matrices, and safety metrics.
- [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) — Render, Vercel, and Docker deployment guide with environment variable reference.
- [SECURITY.md](SECURITY.md) — Threat matrix, PII redaction, CORS/CSP headers, and prompt-injection isolation.
- [docs/TECHNICAL_AUDIT_AND_PRODUCTION_REPORT.md](docs/TECHNICAL_AUDIT_AND_PRODUCTION_REPORT.md) — Complete system audit & production-readiness assessment.
- [docs/SPEC_GAP_ANALYSIS.md](docs/SPEC_GAP_ANALYSIS.md) — Honest A/B/C/D classification against the specification.
- [docs/ACCEPTANCE.md](docs/ACCEPTANCE.md) — SRS acceptance traceability and offline verification checklist.
- [LICENSE](LICENSE) — MIT License.
