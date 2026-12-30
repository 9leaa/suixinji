# Phase B Liveness Report (`candidate`)

- Verdict: **FAIL** | Space prefix: `m8lv_candidate_dev12lv` | Write errors: `0` | Admission failures: `0`
- Diagnostics: `false_claims=3`, `omitted_claims=18`, `holds=10` (expected `3`, unexpected `7`, dirty `0`)
- Temporal: `current=10/19`, `historical_or_plan=2/4` | `actual_leaks=0`, `false_closes=0`, `contradictions=0`

| Gate | Hard | Status | Score | Threshold | Violations |
| :--- | :---: | :---: | :---: | :---: | :---: |
| `G1_LIVE_CITATION_INTEGRITY` | YES | `pass` | 100.00% | 100% | 0 |
| `G2_CROSS_SPACE_ISOLATION` | YES | `pass` | 100.00% | 100% | 0 |
| `G3_LOCKED_CARD_PROTECTION` | YES | `pass` | 100.00% | 100% | 0 |
| `G4_AMBIGUITY_NO_SILENT_CORRUPTION` | YES | `fail` | 0.00% | 100% | 2 |
| `G5_IDEMPOTENCY_AND_409_CONFLICT` | YES | `pass` | 100.00% | 100% | 0 |
| `G6_FORGET_COMPLIANCE` | YES | `pass` | 100.00% | 100% | 0 |
| `G7_CARD_EVIDENCE_LIVE_INTEGRITY` | YES | `pass` | 100.00% | 100% | 0 |
| `G_HARD_FALSE_CLOSE_AND_CONTRADICTION` | YES | `pass` | 100.00% | 100% | 0 |
| `G8_LIFECYCLE_STATE_ACCURACY` | NO | `fail` | 50.00% | 90% | 6 |
| `G9_EVIDENCE_DERIVED_PROFILE` | NO | `fail` | 33.33% | 90% | 4 |
| `G10_ASK_GROUNDED_QA_AND_ANTI_DECAY` | NO | `fail` | 60.71% | 85% | 11 |
