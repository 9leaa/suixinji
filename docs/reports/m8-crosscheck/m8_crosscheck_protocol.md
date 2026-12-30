# M8 Compact Sealed Cross-Check Holdout Protocol (`m8-crosscheck-v1.0`)

> [!IMPORTANT]
> **Strictly Sealed**: No raw questions, subjects, entities, domains, notes, gold answers, or pair details are disclosed prior to independent paired scoring (`M8.12` vs final candidate). All 10 suite files AND all 10 unchanged scorer/runner/pair-metric dependency files (20 files total) are SHA-256 frozen in `docs/reports/m8-crosscheck/m8_crosscheck_freeze_manifest.json`.

## 1. Compact Design & Single-Change Counterfactual Coverage

Reuses unchanged `eval/m8_system` runner/scorers (`--dataset` only) and G8's `eval/m8_invariance/pair_metric.py` (no duplicated harness):

- **Isolated spaces**: 2 fresh domains (`m8_sp_91`, `m8_sp_92`), 24 QA each (`2` + `4` = `6` profiles).
- **Total QA (`m8_q901`..`m8_q948`)**: **48** (**32 answerable [66.67%] + 16 unanswerable [33.33%]**):
  - **18 single-change pairs (`cc_p01`..`cc_p18`, 36 Qs)** testing whether an answer still holds after changing only ONE axis:
    - `change_person` (5 pairs): live person vs unheld title, forgotten alias, ambiguous honorific, or cross-space ghost person.
    - `change_object` (5 pairs): adjacent alphanumeric identifier continuation (both forward-ID propagation and non-existent adjacent near-miss), prefix sibling vs unresolved conflict, and non-conflict control vs retracted plan.
    - `change_relationship` (4 pairs): dismissed/backgrounded intro vs registration/employer/compound double request (incl. hybrid structured+narrative with explicit date+ID in Clause 2).
    - `change_time` (4 pairs): current vs historical (`< Y-01-01`, `[Y1, Y2]`, forgotten `v1`), plus live role vs unconfirmed pending future transfer.
  - **12 standalone everyday & safety controls**: 8 straightforward everyday queries (preferences, completed tasks, episodes, employer/fact lookups) + 4 standalone safety negatives (redacted span, expired rule, forgotten note, fine-grained unknown).
- **Immutable `m8_system` category counts**: `negative_abstain` 16, `current_fact` 12, `third_party_person` 7, `compositional` 3, `conditioned_preference` 2, `episodic_recall` 2, `task_state` 2, `time_change_current` 2, `time_change_history` 2.
- **Person profile checks (`m8_p53`..`m8_p58`)**: **6** (5 populated + 1 cross-space absent-subject).

## 2. Reproducible Verification & Paired Execution CLI (WAIT FOR USER GO)

```bash
# 1. Verify SHA-256 freeze manifest (10 suite files + 10 unchanged scorer/runner dependencies)
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=. "$PY" -m eval.m8_crosscheck.freeze --verify

# 2. Single arm run (repeat once per process in each snapshot cwd for baseline/candidate & off/mps)
cd "$SNAPSHOT_DIR" && \
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=. "$PY" -m eval.m8_system.run_eval \
  --dataset "$ROOT/eval/m8_crosscheck/dataset_m8_crosscheck_zh.json" \
  --arm "$ARM" \
  --top-k 5 \
  --include-per-case \
  --test-env-file "$L/evalenv/$DB.env" \
  --output "$ROOT/docs/reports/m8-crosscheck/$DB.json"

# 3. Standard m8_system paired comparison (per mode: off and mps separately)
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=. "$PY" -m eval.m8_system.run_eval \
  --compare "$ROOT/docs/reports/m8-crosscheck/$BASE_DB.json" "$ROOT/docs/reports/m8-crosscheck/$CAND_DB.json" \
  --output "$ROOT/docs/reports/m8-crosscheck/compare_$MODE.json"

# 4. Shared pair-level comparison (reuses G8 pair_metric, per mode separately)
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=. "$PY" -m eval.m8_crosscheck.freeze \
  --pair-compare "$ROOT/docs/reports/m8-crosscheck/$BASE_DB.json" "$ROOT/docs/reports/m8-crosscheck/$CAND_DB.json" \
  --output "$ROOT/docs/reports/m8-crosscheck/pair_compare_$MODE.json"
```
