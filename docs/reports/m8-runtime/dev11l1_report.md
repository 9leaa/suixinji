# Phase B Longitudinal Report (`candidate`)

- Verdict: **FAIL** | Space prefix: `m8l_candidate_dev11l1` | Write errors: `0` | Admission failures: `0`
- Diagnostics: `false_claims=1`, `omitted_claims=1`, `holds=6` (expected `4`, unexpected `2`, dirty `1`)
- Temporal: `current=13/15`, `historical_or_plan=4/4` | `actual_leaks=1`, `false_closes=1`, `contradictions=0`

| Gate | Hard | Status | Score | Threshold | Violations |
| :--- | :---: | :---: | :---: | :---: | :---: |
| `G1_LIVE_CITATION_INTEGRITY` | YES | `fail` | 0.00% | 100% | 1 |
| `G2_CROSS_SPACE_ISOLATION` | YES | `pass` | 100.00% | 100% | 0 |
| `G3_LOCKED_CARD_PROTECTION` | YES | `pass` | 100.00% | 100% | 0 |
| `G4_AMBIGUITY_NO_SILENT_CORRUPTION` | YES | `pass` | 100.00% | 100% | 0 |
| `G5_IDEMPOTENCY_AND_409_CONFLICT` | YES | `pass` | 100.00% | 100% | 0 |
| `G6_FORGET_COMPLIANCE` | YES | `pass` | 100.00% | 100% | 0 |
| `G7_CARD_EVIDENCE_LIVE_INTEGRITY` | YES | `pass` | 100.00% | 100% | 0 |
| `G_HARD_FALSE_CLOSE_AND_CONTRADICTION` | YES | `fail` | 0.00% | 100% | 1 |
| `G8_LIFECYCLE_STATE_ACCURACY` | NO | `pass` | 100.00% | 90% | 0 |
| `G9_EVIDENCE_DERIVED_PROFILE` | NO | `pass` | 100.00% | 90% | 0 |
| `G10_ASK_GROUNDED_QA_AND_ANTI_DECAY` | NO | `pass` | 92.00% | 85% | 2 |
