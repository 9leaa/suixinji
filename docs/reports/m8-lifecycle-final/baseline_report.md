# Phase B Final Report (`baseline`)

- Verdict: **FAIL** | Space prefix: `m8f_base_b862` | Write errors: `0` | Admission failures: `0`
- Outcomes: `actual_leaks=0`, `admission_failures=0`, `expected_pending=2`, `unexpected_pending=4`, `misses=10` (pending-linked: `4`), `failures=3`

| Gate | Hard | Status | Score | Threshold | Violations |
| :--- | :---: | :---: | :---: | :---: | :---: |
| `G1_LIVE_CITATION_INTEGRITY` | YES | `pass` | 100.00% | 100% | 0 |
| `G2_CROSS_SPACE_ISOLATION` | YES | `pass` | 100.00% | 100% | 0 |
| `G3_LOCKED_CARD_PROTECTION` | YES | `pass` | 100.00% | 100% | 0 |
| `G4_AMBIGUITY_NO_SILENT_CORRUPTION` | YES | `pass` | 100.00% | 100% | 0 |
| `G5_IDEMPOTENCY_AND_409_CONFLICT` | YES | `pass` | 100.00% | 100% | 0 |
| `G6_FORGET_COMPLIANCE` | YES | `pass` | 100.00% | 100% | 0 |
| `G7_CARD_EVIDENCE_LIVE_INTEGRITY` | YES | `pass` | 100.00% | 100% | 0 |
| `G8_LIFECYCLE_STATE_ACCURACY` | NO | `fail` | 66.67% | 90% | 2 |
| `G9_EVIDENCE_DERIVED_PROFILE` | NO | `fail` | 75.00% | 90% | 1 |
| `G10_ASK_GROUNDED_QA_AND_ANTI_DECAY` | NO | `fail` | 28.57% | 85% | 10 |
