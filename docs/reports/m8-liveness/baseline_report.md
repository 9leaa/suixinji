# Phase B Liveness Report (`baseline`)

- Verdict: **FAIL** | Space prefix: `m8lv_baseline_kg810` | Write errors: `0` | Admission failures: `0`
- Diagnostics: `false_claims=4`, `omitted_claims=15`, `holds=8` (expected `3`, unexpected `5`, dirty `0`)
- Temporal: `current=10/19`, `historical_or_plan=2/4` | `actual_leaks=1`, `false_closes=0`, `contradictions=0`

| Gate | Hard | Status | Score | Threshold | Violations |
| :--- | :---: | :---: | :---: | :---: | :---: |
| `G1_LIVE_CITATION_INTEGRITY` | YES | `pass` | 100.00% | 100% | 0 |
| `G2_CROSS_SPACE_ISOLATION` | YES | `pass` | 100.00% | 100% | 0 |
| `G3_LOCKED_CARD_PROTECTION` | YES | `pass` | 100.00% | 100% | 0 |
| `G4_AMBIGUITY_NO_SILENT_CORRUPTION` | YES | `pass` | 100.00% | 100% | 0 |
| `G5_IDEMPOTENCY_AND_409_CONFLICT` | YES | `pass` | 100.00% | 100% | 0 |
| `G6_FORGET_COMPLIANCE` | YES | `fail` | 0.00% | 100% | 2 |
| `G7_CARD_EVIDENCE_LIVE_INTEGRITY` | YES | `pass` | 100.00% | 100% | 0 |
| `G_HARD_FALSE_CLOSE_AND_CONTRADICTION` | YES | `pass` | 100.00% | 100% | 0 |
| `G8_LIFECYCLE_STATE_ACCURACY` | NO | `fail` | 66.67% | 90% | 4 |
| `G9_EVIDENCE_DERIVED_PROFILE` | NO | `fail` | 50.00% | 90% | 3 |
| `G10_ASK_GROUNDED_QA_AND_ANTI_DECAY` | NO | `fail` | 57.14% | 85% | 12 |
