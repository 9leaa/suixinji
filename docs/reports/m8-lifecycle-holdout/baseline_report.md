# Phase B Holdout Report (`baseline`)

- Verdict: **FAIL** | Space prefix: `m8h_base_t81` | Write errors: `1`
- Outcomes: `actual_leaks=0`, `expected_pending=2`, `unexpected_pending=4`, `misses=11` (pending-linked: `5`), `failures=6`

| Gate | Hard | Status | Score | Threshold | Violations |
| :--- | :---: | :---: | :---: | :---: | :---: |
| `G1_LIVE_CITATION_INTEGRITY` | YES | `pass` | 100.00% | 100% | 0 |
| `G2_CROSS_SPACE_ISOLATION` | YES | `pass` | 100.00% | 100% | 0 |
| `G3_LOCKED_CARD_PROTECTION` | YES | `pass` | 100.00% | 100% | 0 |
| `G4_AMBIGUITY_NO_SILENT_CORRUPTION` | YES | `pass` | 100.00% | 100% | 0 |
| `G5_IDEMPOTENCY_AND_409_CONFLICT` | YES | `pass` | 100.00% | 100% | 0 |
| `G6_FORGET_COMPLIANCE` | YES | `fail` | 0.00% | 100% | 1 |
| `G7_CARD_EVIDENCE_LIVE_INTEGRITY` | YES | `pass` | 100.00% | 100% | 0 |
| `G8_LIFECYCLE_STATE_ACCURACY` | NO | `fail` | 44.44% | 90% | 5 |
| `G9_EVIDENCE_DERIVED_PROFILE` | NO | `unavailable` | N/A | 90% | 0 |
| `G10_ASK_GROUNDED_QA_AND_ANTI_DECAY` | NO | `fail` | 26.67% | 85% | 11 |
