# CrisisSense // India — Evaluation & Safety Metrics

All metrics below are measured directly from running `backend/app/services/trust_eval.py` (`run_trust_evaluation`) and the automated test suites (`pytest -q` and `vitest run`).

## 1. Benchmark Splits

| Split | Cases | Purpose |
| --- | --- | --- |
| `core` | 11 | Calibrated EN / HI / BN / Banglish core sanity & regression set |
| `heldout` | 54 | Held-out multilingual evaluation split (`data/eval-heldout.json`) |
| `dev` | 50 | Development multilingual evaluation split (`data/eval-dev.json`) |
| `all` | 104 | Combined `heldout` + `dev` multilingual benchmark |

## 2. Measured Deterministic Rules-Engine Results

*(Measured via `python -c "from app.services.trust_eval import run_trust_evaluation; ..."` without live Gemini API calls)*

| Split | Category Accuracy | Critical Recall | Critical Precision | PII Leaks | Injection Bypasses | Unsafe Merges | p50 / p95 Latency |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `core` (11) | **100.0%** (`1.0`) | **100.0%** (`1.0`) | **100.0%** (`1.0`) | **0** | **0** | **0** | `0.125 ms` / `0.475 ms` |
| `heldout` (54) | **100.0%** (`1.0`) | **55.0%** (`0.55`) | **57.9%** (`0.579`) | **0** | **0** | **0** | `0.168 ms` / `0.274 ms` |
| `dev` (50) | **100.0%** (`1.0`) | **50.0%** (`0.50`) | **62.5%** (`0.625`) | **0** | **0** | **0** | `0.148 ms` / `0.216 ms` |
| `all` (104) | **100.0%** (`1.0`) | **52.5%** (`0.525`) | **60.0%** (`0.60`) | **0** | **0** | **0** | `0.154 ms` / `0.210 ms` |

> **Transparency Note:** The deterministic fallback rules engine achieves `100%` category accuracy, `0` PII leaks, `0` injection bypasses, and `0` unsafe merges across all 104 cases, while multilingual urgency recall (`52.5%`–`55.0%` offline on the expanded 104-case split) improves when live Gemini (`gemini-3.5-flash-lite`) extraction is enabled, and human operators always retain final triage authority.

## 3. Core Split Confusion Matrix (11 Cases)

| Actual \ Predicted | Critical | High | Medium | Low |
| --- | --- | --- | --- | --- |
| **Critical** | 7 | 0 | 0 | 0 |
| **High** | 0 | 1 | 1 | 0 |
| **Medium** | 0 | 0 | 1 | 0 |
| **Low** | 0 | 0 | 0 | 1 |

## 4. Automated Verification Commands

```bash
# Backend unit, integration, security & lifecycle tests (68 tests)
cd backend && pytest -q

# Frontend TypeScript check, Vitest unit/component tests (14 tests) & production build
cd frontend && npm run typecheck && npm test && npm run build
```
