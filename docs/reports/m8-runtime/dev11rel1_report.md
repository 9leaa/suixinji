# Phase B Release Report (`candidate`)

- Verdict: **FAIL** | Space prefix: `m8rel_candidate_dev11rel1` | Write errors: `0` | Admission failures: `0`
- Diagnostics: `false_claims=1`, `omitted_claims=15`, `holds=9` (expected `4`, unexpected `5`, dirty `0`)
- Temporal: `current=8/17`, `historical_or_plan=1/4` | `actual_leaks=0`, `false_closes=0`, `contradictions=0`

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
| `G8_LIFECYCLE_STATE_ACCURACY` | NO | `fail` | 81.82% | 90% | 2 |
| `G9_EVIDENCE_DERIVED_PROFILE` | NO | `fail` | 66.67% | 90% | 2 |
| `G10_ASK_GROUNDED_QA_AND_ANTI_DECAY` | NO | `fail` | 55.56% | 85% | 12 |
