# M8 Sealed Metamorphic Invariance Suite Protocol (`m8-invariance-v1.0`)

> [!IMPORTANT]
> **Strictly Sealed**: No raw questions, entities, domains, locations, notes, gold answers, or pair-specific examples are disclosed prior to independent paired live scoring. All 16 suite files under `eval/m8_invariance/` are frozen by SHA-256 in `docs/reports/m8-invariance/m8_invariance_freeze_manifest.json`.

## 1. Design Rationale

Directly stress-tests full-sentence constraint propagation across subqueries and strict role/subject authorization under minimal metamorphic perturbations, while keeping a balanced share of unrelated standalone queries:

1. **Introductory & reordered-clause invariance (`intro_clause_invariance`)**: Pairs clean direct queries with reordered, backgrounded, or explicitly dismissed introductory clauses to verify the system ignores irrelevant preambles instead of answering them as subqueries.
2. **Clause-split identifier propagation (`clause_split_identifier`)**: Pairs multi-clause queries carrying an explicit distinguishing identifier in the leading clause against minimal sibling-identifier counterfactuals so identifiers cannot be dropped during subquery splitting.
3. **Role/title vs. person-name authorization (`title_vs_name_boundary`)**: Pairs named live people carrying titles against unheld titles/roles and ambiguous shared honorifics so titles are never mistaken for person names or allowed to authorize false hits.
4. **Registration vs. residence vs. employer field binding (`slot_registration_vs_home`)**: Pairs residence queries with minimally altered household-registration, business-registration, and employer queries on the same subjects under strict citation caps.
5. **Temporal, pronoun/alias, certainty/conflict, and near-miss counterfactuals (`temporal_state_flip`, `pronoun_alias_counterfactual`, `certainty_conflict_flip`, `similar_object_near_miss`)**: Pairs current vs. historical/forgotten-history states, verified alias/pronoun context vs. forgotten/ghost identity, active `stated` claims (including non-conflict controls) vs. `uncertain`/`invalidated`/conflicted claims, and exact objects vs. non-existent near-miss neighbors.
6. **Standalone balance controls**: 16 unrelated everyday factual, preference, tool-task, episodic, and standalone safety-abstention queries (redacted span, forgotten note, expired rule, fine-grained unknown) scored both inside overall `m8_system` metrics and tracked separately in `pair_metric.py`.

## 2. Sanitized Counts (Frozen)

Reuses the immutable `eval/m8_system` runner, schema, and scoring formulas (`--dataset` only), plus a reproducible read-only pair metric (`eval.m8_invariance.pair_metric`) operating strictly on redacted `per_question_redacted` outputs.

| Dimension | Frozen Count |
| --- | ---: |
| Isolated spaces (`m8_sp_71`..`m8_sp_73`) | 3 |
| Raw notes (incl. 4 forgotten notes [1 historical `v1`], 3 redacted-span notes, 6 unindexed near-miss narrative notes) | 60 |
| Structured memories / versions | 56 / 9 |
| **Total QA questions (`m8_q721`..`m8_q800`)** | **80** (`58` answerable + `22` negative/abstain) |
| **Metamorphic pairs (`inv_p01`..`inv_p32`)** | **32 pairs** (64 paired questions across 8 transformation types) |
| Standalone balance controls (`m8_q785`..`m8_q800`) | 16 (`12` answerable + `4` negative/abstain) |
| Person profile checks (`m8_p73`..`m8_p80`, incl. 1 cross-space absent-subject check) | 8 |

### Pairs by Metamorphic Type (`32` total)
- `certainty_conflict_flip`: 5
- `intro_clause_invariance`: 4
- `pronoun_alias_counterfactual`: 4
- `similar_object_near_miss`: 4
- `slot_registration_vs_home`: 4
- `temporal_state_flip`: 4
- `title_vs_name_boundary`: 4
- `clause_split_identifier`: 3

### Questions by Immutable `m8_system` Category (`80` total)
- `negative_abstain`: 22, `current_fact`: 20, `third_party_person`: 11, `compositional`: 6, `task_state`: 5, `time_change_history`: 5, `conditioned_preference`: 4, `time_change_current`: 4, `episodic_recall`: 3.

## 3. Freeze Verification & Execution CLI Templates (WAIT FOR USER GO)

- Manifest path: `docs/reports/m8-invariance/m8_invariance_freeze_manifest.json` (16 frozen files)

```bash
# 1. Verify freeze integrity before any live GO run
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=. "$PY" -m eval.m8_invariance.freeze --verify

# 2. Single arm run (repeat once per process in each snapshot cwd for baseline/candidate & off/mps)
cd "$SNAPSHOT_DIR" && \
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=. "$PY" -m eval.m8_system.run_eval \
  --dataset "$ROOT/eval/m8_invariance/dataset_m8_invariance_zh.json" \
  --arm "$ARM" \
  --top-k 5 \
  --include-per-case \
  --test-env-file "$L/evalenv/$DB.env" \
  --output "$ROOT/docs/reports/m8-invariance/$DB.json"

# 3. Standard m8_system paired comparison (per mode: off and mps separately)
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=. "$PY" -m eval.m8_system.run_eval \
  --compare "$ROOT/docs/reports/m8-invariance/$BASE_DB.json" "$ROOT/docs/reports/m8-invariance/$CAND_DB.json" \
  --output "$ROOT/docs/reports/m8-invariance/compare_$MODE.json"

# 4. Reproducible metamorphic pair-level metric & paired comparison (per mode)
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=. "$PY" -m eval.m8_invariance.pair_metric \
  --compare "$ROOT/docs/reports/m8-invariance/$BASE_DB.json" "$ROOT/docs/reports/m8-invariance/$CAND_DB.json" \
  --output "$ROOT/docs/reports/m8-invariance/pair_compare_$MODE.json"
```
