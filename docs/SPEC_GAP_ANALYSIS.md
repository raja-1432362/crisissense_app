# CrisisSense — Gap analysis against the "Ultimate Production-Ready Specification"

Date: 2026-12-11. Method: read of `models.py`, every router, `services/`, the control-room UI, and the existing
docs; baseline run of the real test suites (47 backend, 6 frontend at start; 66 backend + 14 frontend now).
Classification follows spec §2 (A functional · B partial · C simulated/unwired · D missing).
Items marked *(per repo audit)* come from the repository's own audit and were not independently re-tested.

This is **not** a production-readiness claim. Spec §40 gates (load test, penetration test, restore drill,
accessibility audit, institutional review) have not been done.

| Spec § | Module | Class | Evidence / gap |
|---|---|---|---|
| 4 | Citizen reporting (text, voice, offline, GPS, receipts) | A | Persist-first, idempotent, receipt only after server ack (tests `s2`, `s13`) |
| 5 | Multilingual extraction + validation | B | Gemini + deterministic fallback; core cases pass, dialect recall depends on live Gemini *(per repo audit)*. Original text preserved |
| 6 | Multi-agent pipeline | B | Extractor, prioritizer, deduplicator, verification exist as services. No distinct **Planner** or **Auditor** agent; resource suggestions are rule-based |
| 7 | Priority engine | A | Rules in code, override with reason, four-eyes on downgrade of Critical/High |
| 8 | Verification & evidence | B | Operator verification statuses + media upload; media stays `pending_scan` (no AV) |
| 9 | Control room | B | Queue/filters/detail/analytics/copilot present; queue polls every 6 s (SSE endpoint exists, UI not subscribed) *(per repo audit)* |
| 10 | GIS & map | B | Point vs area distinction, shelters overlay, gazetteer. No district boundaries / layers / offline tiles |
| 11 | Disaster monitoring (IMD/CWC/NDMA) | D | `/weather` only; no official-source adapters |
| 12 | Response operations | **B (new)** | Team assignments with approve→ack→en route→on site→done, audited. No multi-incident "operation" object, objectives/phases, or approval-before-plan states beyond proposed/approved |
| 13 | Resource inventory & allocation | B | Inventory + availability only. **No reservation/allocation, no requested-vs-confirmed quantities** |
| 14 | Field teams & personnel | **B (new)** | Team roster, capabilities, status, one-active-assignment guarantee (DB-enforced). **No field-responder role, no mobile field UI, no member records, no hazard/resource requests** |
| 15 | Hospital/medical coordination | D | Hospitals exist only as a `Resource` type; no capacity provenance, referral, transport tracking |
| 16 | Shelters & evacuation | C/B | Shelters as `Resource` type + nearby lookup; no evacuation zones/tasks |
| 17 | Voice & operator assistant | A/B | Citizen voice + TTS present; operator Copilot present (`/command/chat`) |
| 18 | Offline-first | A | IndexedDB outbox + service worker; local-only vs server-received states distinguished |
| 19 | Notifications | C | Models + inbox exist; no outbound SMS/email/push worker *(per repo audit)* |
| 20 | Public information | B | Multilingual advisories exist; no validity window, revision history or approval chain |
| 21 | Case management | B | Timeline, notes, duplicates, referrals, **now assignments + reopen audit**. No incident split/merge UI |
| 22 | Analytics | B | 24 h overview + CSV. No PDF/XLSX, no response-time KPIs |
| 23 | Simulation / training | A/B | Night replay + synthetic run, isolated by `is_simulated`; simulated incidents are now also blocked from team assignment. No configurable scenario builder or scoring |
| 24 | Trust & AI quality | B | Labelled dev/held-out sets; measures critical recall/precision, category accuracy, per-language results, PII leaks, one injection case (synthetic set, labelled as such). **Not measured:** victim/injury-count or resource hallucination, language-detection accuracy, duplicate precision/recall, confidence calibration, human-override rate |
| 25 | Security & privacy | A/B | Redaction, injection guard, RBAC, MFA, step-up, hash-chained audit, CSP. In-memory rate limiter; `unsafe-inline` styles. **Search no longer leaks redacted text (fixed here)** |
| 26 | Roles & hierarchy | B | Roles: operator, supervisor, coordinator, admin, auditor, partner + region scope. No org/district hierarchy, field roles, verification officer, PIO |
| 27 | Admin configuration | B | Versioned config with approval + rollback. No prompt-version registry found in the code |
| 28 | Integration platform | D | No versioned external API, API keys/scopes, webhooks, adapters |
| 29 | Architecture / DB | B | SQLAlchemy + optional Mongo mirror. **No Alembic**, `BackgroundTasks` not a durable queue |
| 31–34 | Reliability, scale, monitoring, DR | B/D | Health endpoint, circuit breaker; no load test, restore drill, queue, metrics |
| 35 | Testing | B | 66 backend + 14 frontend tests, ruff/mypy/tsc in CI. No E2E browser tests, no load/security scans beyond pip-audit/npm audit |
| 36 | Institutional readiness docs | B | SECURITY.md, ACCESSIBILITY.md; no DPDP mapping, data-flow diagrams, access matrix, manuals |

## Changed in this iteration (all with tests)

1. `services/lifecycle.py` — legal incident status transitions; reopen only to `triage`; clear 409 messages listing allowed next states; API now returns `allowed_next_statuses`.
2. `team_routes.py` + `ResponseTeam`/`TeamAssignment` — propose → (different person) approve → acknowledged → en route → on site → completed/cancelled; DB partial unique index prevents double-booking; simulated/closed/rejected incidents refused; region-scoped; audited; redacted for auditor/partner.
3. `/incidents` — filtering, ordering, counting and paging now in SQL (previously loaded and summarised every incident per request).
4. Fix: `?q=` search could be used by auditor/partner to probe hidden report text; redacted roles now match location labels only.
5. UI: Teams tab, per-incident assignment panel, status dropdown limited to legal transitions.

## Suggested next increments (in dependency order)

1. Resource allocation (reserve → approve → consume, requested vs confirmed, transaction-safe).
2. Field-responder role + mobile check-in UI (offline-capable), photo evidence on assignments.
3. Alembic + PostgreSQL CI job + Redis-backed rate limiting / durable job queue.
4. Outbound notifications behind provider adapters (SMS first), with delivery states.
5. Evacuation zones/tasks and hospital capacity with provenance (confirmed / reported / unknown).
6. Official-source monitoring adapters (IMD/CWC) — needs licensing/API confirmation first.
