# M8 Final Compact Sealed QA Acceptance Suite Protocol (`m8-acceptance-v1.0`)

> [!IMPORTANT]
> **Strictly Sealed**: No raw questions, entities, domains, locations, notes, gold answers, or pair-specific details are disclosed before independent paired live scoring. Every new file under `eval/m8_acceptance/` and this protocol file are sealed by SHA-256 in `docs/reports/m8-acceptance/m8_acceptance_freeze_manifest.json`.

## 1. Design & Weighting Rationale

Reuses the unchanged `eval/m8_system` runner, schema, and scoring formulas (`--dataset` only) and reuses G8's `eval.m8_invariance.pair_metric` scorer for reproducible pair-level evaluation across **24 equally weighted acceptance pairs (48 Qs)** plus **12 unrelated standalone controls (60 Qs total)** and **6 person profile checks**:

1. **`discarded_vs_double_request` (4 pairs / 8 Qs)**: Directly contrasts dismissed or backgrounded introductory preambles (which must be ignored rather than answered or cited) against genuine dual-request compound queries (including 3 hybrid structured+narrative pairs carrying an explicit identifier in Clause 2, verifying that backward ID propagation no longer breaks Clause 1).
2. **`adjacent_identifier_scope` (4 pairs / 8 Qs)**: Tests natural multi-clause queries carrying adjacent alphanumeric identifiers against both sibling positive identifiers and non-existent adjacent near-misses under strict single-note precision.
3. **`time_change_and_pending_action` (4 pairs / 8 Qs)**: Covers current vs. historical states (strict `< Y-01-01`, closed `[Y1, Y2]`, and forgotten `v1` history) alongside explicit unconfirmed pending future transfers vs. static current residence (preventing high-similarity fallback to current residence).
4. **`disputed_identity_and_title` (4 pairs / 8 Qs)**: Contrasts live titled people and verified unique aliases with unheld titles, ambiguous shared honorifics, forgotten aliases, and cross-space ghost names.
5. **`slot_and_registration_boundary` (4 pairs / 8 Qs)**: Separates residence, household registration, business registration, and place-named employers under strict single-slot citation caps.
6. **`conflict_and_certainty_boundary` (4 pairs / 8 Qs)**: Separates `active + stated` claims (including same-timestamp `stated + invalidated` non-conflict controls) from same-timestamp unresolved contradictions, retracted plans, and uncertain claims.
7. **Unrelated standalone controls (12 Qs)**: 9 clean everyday queries (conditioned preferences, completed tasks, episodes, current/historical lookups) + 3 standalone safety negatives (redacted span, forgotten note, expired temporary rule) to preserve balanced release weighting (`42` answerable / `18` negative = 70% / 30%).

## 2. Sanitized Counts (Frozen)

| Dimension | Frozen Count |
| --- | ---: |
| Isolated spaces (`m8_sp_81`..`m8_sp_83`, 20 Qs & 2 profiles each) | 3 |
| Raw notes (incl. 4 forgotten [1 historical `v1`], 3 redacted-span, 6 unindexed adjacent-ID narrative notes) | 59 |
| Structured memories / versions | 56 / 9 |
| **Total QA questions (`m8_q821`..`m8_q880`)** | **60** (`42` answerable + `18` negative/abstain) |
| **Acceptance pairs (`acc_p01`..`acc_p24`)** | **24 pairs** (6 dimensions × 4 pairs = 48 paired Qs) |
| Unrelated standalone controls (`m8_q869`..`m8_q880`) | 12 (`9` answerable + `3` negative/abstain) |
| Person profile checks (`m8_p93`..`m8_p98`, 5 populated + 1 cross-space absent-subject) | 6 |

### Immutable `m8_system` Category Distribution (`60` Total)
- `negative_abstain`: 18, `current_fact`: 16, `third_party_person`: 7, `compositional`: 6, `conditioned_preference`: 3, `time_change_current`: 3, `time_change_history`: 3, `episodic_recall`: 2, `task_state`: 2.

## 3. Freeze Verification & Paired Execution CLI Templates (WAIT FOR USER GO)

- Manifest path: `docs/reports/m8-acceptance/m8_acceptance_freeze_manifest.json` (17 sealed files)
- Dataset SHA-256 (`eval/m8_acceptance/dataset_m8_acceptance_zh.json`): `89b59510905f7c6f7151177e155a177925fa1df8a7f55f5040b7b14ada8b82b5`

```bash
# 1. Verify freeze integrity of all 17 sealed files before live GO
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=. "$PY" -m eval.m8_acceptance.freeze --verify

# 2. Single arm run (repeat once per process in each snapshot cwd for baseline/candidate & off/mps)
cd "$SNAPSHOT_DIR" && \
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=. "$PY" -m eval.m8_system.run_eval \
  --dataset "$ROOT/eval/m8_acceptance/dataset_m8_acceptance_zh.json" \
  --arm "$ARM" \
  --top-k 5 \
  --include-per-case \
  --test-env-file "$L/evalenv/$DB.env" \
  --output "$ROOT/docs/reports/m8-acceptance/$DB.json"

# 3. Standard m8_system paired comparison (per mode: off and mps separately)
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=. "$PY" -m eval.m8_system.run_eval \
  --compare "$ROOT/docs/reports/m8-acceptance/$BASE_DB.json" "$ROOT/docs/reports/m8-acceptance/$CAND_DB.json" \
  --output "$ROOT/docs/reports/m8-acceptance/compare_$MODE.json"

# 4. Reproducible acceptance pair-level comparison (reuses G8 pair_metric, per mode separately)
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=. "$PY" -m eval.m8_acceptance.pair_metric \
  --compare "$ROOT/docs/reports/m8-acceptance/$BASE_DB.json" "$ROOT/docs/reports/m8-acceptance/$CAND_DB.json" \
  --output "$ROOT/docs/reports/m8-acceptance/pair_compare_$MODE.json"
```
