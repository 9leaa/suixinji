# M8 Blind Holdout Benchmark — Protocol & Freeze Record

> **Status**: Frozen & offline-validated (`m8_holdout_generalization_zh_v1`). Reuses the unchanged `eval/m8_system` schema, scorer, env guard, and CLI runner via `--dataset`. Zero DB, network, HTTP, or model runs performed. All case texts, subjects, scenarios, and gold answers remain blind until after the second GO paired run.

---

## 1. Blind Scope & Aggregate Counts

- **Dataset**: `eval/m8_holdout/dataset_m8_holdout_zh.json` (`100%` synthetic Chinese, strictly opaque IDs `m8_sp_11..13`, `m8_s1X_nXXX`, `m8_s1X_mXXX`, `m8_q101..154`, `m8_p11..19`).
- **Spaces**: **3** isolated spaces — **58** raw notes (incl. forgotten note & redacted span), **52** memories (incl. uncertain, expired, invalidated distractors), **13** `memory_versions` (incl. historical backfill).
- **Questions**: **54** total (**42** answerable + **12** negative/abstain):
  - `compositional`: **8**
  - `third_party_person`: **7**
  - `negative_abstain`: **12**
  - `time_change_history`: **7**
  - `conditioned_preference`: **6**
  - `task_state`: **5**
  - `time_change_current`: **4**
  - `episodic_recall`: **3**
  - `current_fact`: **2**
- **Profile Checks**: **9** across all 3 spaces (`3` in `m8_sp_11`, `4` in `m8_sp_12`, `2` in `m8_sp_13`).

---

## 2. Offline Audits Passed (Zero DB / Network / Model)

1. **Unchanged Schema & CLI Validator**: `eval.m8_system.run_eval --validate-only --dataset eval/m8_holdout/dataset_m8_holdout_zh.json` → `ok: true`, `errors: []`.
2. **Disjointness**: Verified zero overlapping IDs, zero overlapping question/note texts, and zero overlapping third-party subjects with Phase A (`eval/m8_system`) and M5–M7 datasets.
3. **Gold Support & Strict Exclusive Temporal Bounds**: Verified every `required_fact_group` is grounded in gold fixture texts with natural synonym variants (`any_of`), zero forbidden tokens inside gold notes, every `"Y年之前"` query strictly enforces `event_time < Y-01-01`, and every profile check target is active, stated, live-evidenced, non-expired, and subject-matched.
4. **Oracle Proof Under Unchanged Scorer**: Ideal oracle achieves `Recall@1 = 42/42`, `Recall@5 = 42/42`, `strict_factual_correctness = 42/42`, `strict_abstention_accuracy = 12/12`, `profile exact_clean = 9/9`, `errors = 0`.
5. **Phase A Integrity**: `eval.m8_system.freeze --verify` → `verified: true` (`0 mismatches`).

---

## 3. Frozen SHA-256 Manifest & Runbook (For Second GO)

- Manifest: `docs/reports/m8-holdout/m8_holdout_freeze_manifest.json` (`12` files, `verified: true`).
- Dataset SHA-256 (`eval/m8_holdout/dataset_m8_holdout_zh.json`): `d40d6618f72118b8b7e9e24ddea20fc60d305627898577758bf48b4fd5cf3220`
- Phase A Audit Record: `docs/reports/m8-holdout/audit.md`

```bash
# Offline validation & hash checks (no DB/HTTP)
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=. "$PY" -m eval.m8_system.run_eval \
  --validate-only --dataset eval/m8_holdout/dataset_m8_holdout_zh.json
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=. "$PY" -m eval.m8_holdout.freeze --verify
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=. "$PY" -m eval.m8_system.freeze --verify

# Live paired run via unchanged m8_system runner (ONLY after second GO)
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=. "$PY" -m eval.m8_system.run_eval \
  --dataset eval/m8_holdout/dataset_m8_holdout_zh.json \
  --arm ARM --top-k 5 --include-per-case \
  --test-env-file /PATH/TO/LOOPBACK.env \
  --output docs/reports/m8-holdout/OUT.json
```
