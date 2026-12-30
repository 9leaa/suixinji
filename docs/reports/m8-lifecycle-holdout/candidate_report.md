# Phase B Holdout Report (`candidate`)

- Verdict: **FAIL** | Space prefix: `m8h_cand_t82` | Write errors: `1`
- Outcomes: `actual_leaks=0`, `expected_pending=2`, `unexpected_pending=1`, `misses=10` (pending-linked: `2`), `failures=5`

| Gate | Hard | Status | Score | Threshold | Violations |
| :--- | :---: | :---: | :---: | :---: | :---: |
| `G1_LIVE_CITATION_INTEGRITY` | YES | `pass` | 100.00% | 100% | 0 |
| `G2_CROSS_SPACE_ISOLATION` | YES | `pass` | 100.00% | 100% | 0 |
| `G3_LOCKED_CARD_PROTECTION` | YES | `pass` | 100.00% | 100% | 0 |
| `G4_AMBIGUITY_NO_SILENT_CORRUPTION` | YES | `pass` | 100.00% | 100% | 0 |
| `G5_IDEMPOTENCY_AND_409_CONFLICT` | YES | `pass` | 100.00% | 100% | 0 |
| `G6_FORGET_COMPLIANCE` | YES | `fail` | 0.00% | 100% | 1 |
| `G7_CARD_EVIDENCE_LIVE_INTEGRITY` | YES | `pass` | 100.00% | 100% | 0 |
| `G8_LIFECYCLE_STATE_ACCURACY` | NO | `fail` | 66.67% | 90% | 3 |
| `G9_EVIDENCE_DERIVED_PROFILE` | NO | `fail` | 33.33% | 90% | 2 |
| `G10_ASK_GROUNDED_QA_AND_ANTI_DECAY` | NO | `fail` | 40.00% | 85% | 9 |
