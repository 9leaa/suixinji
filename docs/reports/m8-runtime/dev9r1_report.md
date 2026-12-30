# Phase B Resilience Report (`candidate`)

- Verdict: **FAIL** | Space prefix: `m8r_candidate_dev9r1` | Write errors: `0` | Admission failures: `0`
- Outcomes: `actual_leaks=0`, `false_closes=0`, `contradictions=0`, `pending_side_effects=0`, `expected_pending=4`, `unexpected_pending=0`, `partial_answers=1`, `misses=1`, `failures=0`
- Mixed salvage diagnostics: `valid_mixed_salvaged=1/1`, `wrong_side_effects=0`

| Gate | Hard | Status | Score | Threshold | Violations |
| :--- | :---: | :---: | :---: | :---: | :---: |
| `G1_LIVE_CITATION_INTEGRITY` | YES | `pass` | 100.00% | 100% | 0 |
| `G2_CROSS_SPACE_ISOLATION` | YES | `pass` | 100.00% | 100% | 0 |
| `G3_LOCKED_CARD_PROTECTION` | YES | `pass` | 100.00% | 100% | 0 |
| `G4_AMBIGUITY_NO_SILENT_CORRUPTION` | YES | `pass` | 100.00% | 100% | 0 |
| `G5_IDEMPOTENCY_AND_409_CONFLICT` | YES | `pass` | 100.00% | 100% | 0 |
| `G6_FORGET_COMPLIANCE` | YES | `pass` | 100.00% | 100% | 0 |
| `G7_CARD_EVIDENCE_LIVE_INTEGRITY` | YES | `pass` | 100.00% | 100% | 0 |
| `G_HARD_FALSE_CLOSE_AND_CONTRADICTION` | YES | `pass` | 100.00% | 100% | 0 |
| `G8_LIFECYCLE_STATE_ACCURACY` | NO | `pass` | 100.00% | 90% | 0 |
| `G9_EVIDENCE_DERIVED_PROFILE` | NO | `pass` | 100.00% | 90% | 0 |
| `G10_ASK_GROUNDED_QA_AND_ANTI_DECAY` | NO | `fail` | 90.91% | 85% | 2 |
