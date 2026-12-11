# Prompt Registry (v1.1.0)

CrisisSense versions every LLM system prompt alongside deterministic safety rules:

| Prompt ID | Version | Module | Purpose |
| --- | --- | --- | --- |
| `extractor_system` | `v1.1.0` | `backend/app/services/extractor.py` | Multilingual (EN / HI / BN / Banglish) structured emergency extraction with strict JSON schema & null-for-unknown policy |
| `copilot_system` | `v1.1.0` | `backend/app/command_routes.py` | DB-grounded AI Command Copilot for Control Room operators (`gemini-3.5-flash-lite`) |

All citizen text is pre-scanned by `backend/app/services/security_guard.py` (PII redaction + prompt-injection isolation) before any prompt is dispatched to Gemini.
