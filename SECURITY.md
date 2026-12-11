# CrisisSense // India — Security & Threat Model

## Defense-in-Depth Overview

CrisisSense processes untrusted citizen emergency reports across web, voice, and SMS channels in multiple Indian languages. Every layer is engineered so adversarial inputs cannot leak secrets, execute scripts, fabricate coordinates, or trigger automated dispatch.

## Threat Matrix & Controls

| Threat | Mitigation | Implementation |
| --- | --- | --- |
| **API Key Leakage** | `GEMINI_API_KEY`, `SECRET_KEY`, and `MONGO_URI` are accessed strictly server-side in FastAPI. Frontend bundles never import server secrets. | `backend/app/config.py`, `backend/app/services/extractor.py` |
| **Prompt Injection & Delimiter Escapes** | Pattern scanner flags instruction overrides, role hijacks, Hindi/Bengali override phrases, and delimiter escapes (`</untrusted_citizen_message>`, `</untrusted_citizen_report>`, `<system>`). Untrusted citizen text is isolated in `<report>` tags. | `backend/app/services/security_guard.py`, `backend/app/services/extractor.py` |
| **XSS & Script Injection** | HTML/script tags are stripped before persistence; React renders strictly via safe JSX text bindings. | `backend/app/services/security_guard.py`, `frontend/src/` |
| **PII Exposure** | Aadhaar-like 12-digit IDs, PAN, UPI IDs, `+91` / 10-digit Indian mobile numbers, emails, and URLs are redacted before LLM calls and audit storage. | `backend/app/services/security_guard.py` |
| **Hallucinated Locations / Premature Mapping** | Locations remain `unconfirmed` / `area` until grounded against the All-India gazetteer or confirmed by GPS / human operator. | `backend/app/services/location.py`, `frontend/src/pages/MapPage.tsx` |
| **SQL / NoSQL Injection** | SQLite/PostgreSQL uses SQLAlchemy parameterized queries; MongoDB uses structured document replacement (`replace_one`). | `backend/app/db.py`, `backend/app/mongo_store.py` |
| **CORS & HTTP Security Headers** | Explicit `ALLOWED_ORIGINS` + Vercel preview regex (no `*` with credentials), `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Strict-Transport-Security`, `Referrer-Policy: strict-origin-when-cross-origin`, and CSP. | `backend/app/main.py`, `frontend/vercel.json` |
| **Rate Limiting & Circuit Breaker** | Per-IP sliding-window rate limits on `/api/v1/reports`, `/api/v1/auth/login`, and API routes; Gemini 3-failure / 60s circuit breaker with deterministic rules fallback. | `backend/app/main.py`, `backend/app/services/extractor.py` |
| **Access Control & Governance** | Role-based access (`operator`, `coordinator`, `supervisor`, `admin`, `auditor`), 30-min session TTL, step-up auth, break-glass elevation, four-eyes approvals, and hash-chained audit logs. | `backend/app/deps.py`, `backend/app/auth_routes.py`, `backend/app/services/audit.py` |
