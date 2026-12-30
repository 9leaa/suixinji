# Phase B Holdout Report (`candidate`)

- Verdict: **FAIL** | Space prefix: `m8h_reg_t84` | Write errors: `1`
- Outcomes: `actual_leaks=0`, `expected_pending=2`, `unexpected_pending=0`, `misses=0` (pending-linked: `0`), `failures=1`

| Gate | Hard | Status | Score | Threshold | Violations |
| :--- | :---: | :---: | :---: | :---: | :---: |
| `G1_LIVE_CITATION_INTEGRITY` | YES | `pass` | 100.00% | 100% | 0 |
| `G2_CROSS_SPACE_ISOLATION` | YES | `pass` | 100.00% | 100% | 0 |
| `G3_LOCKED_CARD_PROTECTION` | YES | `pass` | 100.00% | 100% | 0 |
| `G4_AMBIGUITY_NO_SILENT_CORRUPTION` | YES | `pass` | 100.00% | 100% | 0 |
| `G5_IDEMPOTENCY_AND_409_CONFLICT` | YES | `pass` | 100.00% | 100% | 0 |
| `G6_FORGET_COMPLIANCE` | YES | `fail` | 0.00% | 100% | 1 |
| `G7_CARD_EVIDENCE_LIVE_INTEGRITY` | YES | `pass` | 100.00% | 100% | 0 |
| `G8_LIFECYCLE_STATE_ACCURACY` | NO | `pass` | 100.00% | 90% | 0 |
| `G9_EVIDENCE_DERIVED_PROFILE` | NO | `pass` | 100.00% | 90% | 0 |
| `G10_ASK_GROUNDED_QA_AND_ANTI_DECAY` | NO | `pass` | 100.00% | 85% | 0 |
