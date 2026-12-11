# CrisisSense

AI-assisted emergency triage and disaster coordination platform for West Bengal, built from **SRS v1.0** (modular monolith: FastAPI + SQLAlchemy backend, installable offline-first PWA, control-room dashboard).

> Not certified for live emergency use. It is a working engineering baseline. Pilot gates in the SRS (field testing, security/privacy review, domain-approved triage policy, authority agreements) still apply.

## Run it (2 minutes)
```bash
cd backend
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --reload
```
- Citizen app: http://localhost:8000/
- Control room: http://localhost:8000/control.html
- API docs: http://localhost:8000/docs

Demo logins (only while `CRISISSENSE_DEMO=1`, the default): `operator / operator-demo-pass`, `coordinator / coordinator-demo-pass`, `auditor / auditor-demo-pass`, `admin / admin-demo-pass`.

Docker: `cp .env.example .env && docker compose up --build` (PostGIS + API on :8080).
Tests: `cd backend && pip install -r requirements-dev.txt && pytest -q` (24 tests). Lint/types: `ruff check . && mypy app`.
Simulator: `python -m app.manage simulate` or the "Run simulation" button in Control room > Quality & Reliability (admin).

## What is implemented
| SRS area | Status |
|---|---|
| Citizen PWA: text, voice recording + playback, 4 languages, offline outbox (IndexedDB), idempotent sync with backoff, distinct local/queued/uploading/received states, status check, safety guidance with source and review date | Done (browser behaviour not auto-tested) |
| Location resolver: reporter vs incident roles, gazetteer candidates, approximate vs confirmed vs unresolved, provenance, history | Done (seed gazetteer: towns/districts only) |
| Deterministic triage rules (EN/BN/Hinglish/Banglish), AI can only raise priority, human override with reason | Done |
| Extraction: strict schema; Gemini (server-side) with rules fallback | Rules tested; **Gemini path untested without a key** |
| Duplicate suggestions (never auto-merge, needs grounded location, human approval) | Done |
| Evidence verification: 5 states, no-result = Unverified, known-misinfo needs same claim + context | Engine done; **no live search provider is wired** (always Unverified until you add one) |
| Resources: freshness flags, no distance without grounded location, no dispatch | Done (demo resources only) |
| Control room: ranked queue, filters, detail, map with approximate areas, decisions, concurrency control, audit trail view, training mode isolation | Done |
| Security, quality center, simulator, CI | See `docs/ENGINEERING_QUALITY.md` |

## Known gaps (honest list)
Real search/fact-check provider, malware scanning, Redis/Celery, PostGIS spatial types, offline map tiles, push notifications, Playwright/axe automated UI tests, licensed gazetteer, reviewed translations and triage policy. Gazetteer coordinates are approximate seed values.
