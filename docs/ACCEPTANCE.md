# Acceptance traceability (SRS 12.2)

Run: `cd backend && pytest -q` (24 automated tests, all passing at packaging time).

| # | SRS scenario | Evidence |
|---|---|---|
| 1 | Offline report survives restart, shows local-only warning | **Manual browser test required** (checklist below). Implemented in `web/js/citizen.js`: IndexedDB outbox written before any network call. |
| 2 | Safe sync, exactly one report | `test_s2_idempotent_retry_creates_one_report` |
| 3 | "Near Haldia" never becomes a village or exact pin | `test_s3_broad_locality_never_becomes_exact_pin`, `test_unknown_clue_is_unresolved` |
| 4 | Reporter GPS never overwrites incident location for another person | `test_s4_reporter_gps_does_not_overwrite_incident_location_for_other` |
| 5 | Trapped people stay Critical when search finds nothing | `test_s5_...`, prompt-injection test, Bengali/Hindi/Banglish test |
| 6 | No results = Unverified; known misinformation needs same claim and context | `test_s6_verification_states`, `test_known_misinformation_needs_same_claim_and_context` |
| 7 | No suggestions without grounded location; humans approve links | `test_s7_...`, `test_duplicates_are_suggestions_requiring_human_approval` |
| 8 | Overrides need a reason and are audited (hash-chained) | `test_s8_...`, `test_audit_tamper_detection` |
| 9 | Stale availability flagged; no distance without grounded location | `test_resource_staleness_and_no_distance_without_grounded_location` |
| 10 | Gemini outage does not stop persistence or triage | `test_s10_gemini_outage_keeps_report_and_triage` |
| 11 | Access control, admin MFA | `test_s11_access_control`, `test_admin_requires_mfa_outside_demo`, `test_totp_roundtrip` |
| 12 | Simulation isolated; cannot enter live referral | `test_s12_simulation_isolated_and_metrics` |

## Manual offline checklist (scenario 1)
1. Open the app online once (this installs the service worker).
2. In browser dev tools set Network to Offline.
3. Submit a text report. Expect "Saved on this device. Not yet sent to the control room."
4. Close and reopen the tab. The report is still listed.
5. Go online. It sends once, and only then shows "Received by server."
