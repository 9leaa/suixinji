# M8 Final Blind Holdout — Protocol, Freeze & Prior Holdout Quote Audit

> **Status**: Frozen & offline-validated (`m8_final_unseen_zh_v1`). Zero live DB, network, HTTP, or model calls performed. Original Phase A (`eval/m8_system/`) and Holdout 1 (`eval/m8_holdout/`) remain completely untouched (`verified: true`, `0 mismatches` on all three manifests). Zero new case inputs, entities, or answers are disclosed here.

---

## 1. Sanitized Quote-vs-Raw-Note Audit of Frozen Holdout 1 (`m8_holdout`)

Read-only audit of every `evidences[].quote` against live visible `raw_notes[].content` and `note_revision`:
- **`eval/m8_holdout/dataset_m8_holdout_zh.json`** (unchanged):
  - **Memory evidences**: `1 / 59` non-substring (`m8_s13_m001` → `m8_s13_n001`), `0 / 59` revision mismatches, `0 / 59` empty quotes, `1` intentional forgotten-note reference.
  - **Version evidences**: `2 / 21` non-substring (`m8_s13_m001` v1 & v2 → `m8_s13_n001`), `0 / 21` revision mismatches.
  - **Cause**: A single shared evidence quote on `m8_s13_n001` elided a middle phrase from the raw note, so `quote in visible_content` evaluates to `False`.
  - **Impacted questions**: `m8_q138` (`time_change_history`, directly relies on `m8_s13_n001` historical quote) and `m8_q137` (`time_change_current`, shares `m8_s13_m001`'s older evidence list).
- **`eval/m8_system/dataset_m8_system_zh.json`** (reference check, unchanged):
  - `0 / 57` memory evidences and `0 / 21` version evidences non-substring; `0` revision mismatches; `0` empty quotes.

---

## 2. Final Blind Holdout Scope & Counts (`m8_final_unseen_zh_v1`)

- **Dataset**: `eval/m8_final/dataset_m8_final_zh.json` (`100%` synthetic Chinese, strictly opaque IDs `m8_sp_21..23`, `m8_s2X_nXXX`, `m8_s2X_mXXX`, `m8_q201..250`, `m8_p21..28`).
- **Spaces**: **3** isolated spaces — **57** raw notes (incl. 1 forgotten note & 1 redacted span), **51** memories (incl. uncertain, expired, invalidated distractors), **13** `memory_versions` (incl. historical backfill).
- **Questions**: **50** total (**38** answerable + **12** negative/abstain; `17` in `m8_sp_21`, `17` in `m8_sp_22`, `16` in `m8_sp_23`):
  - `compositional` (**7**), `third_party_person` (**6**), `negative_abstain` (**12**), `time_change_history` (**6**), `conditioned_preference` (**5**), `task_state` (**5**), `time_change_current` (**4**), `episodic_recall` (**3**), `current_fact` (**2**).
- **Profile Checks**: **8** total across all 3 spaces (`4` in `m8_sp_21`, `3` in `m8_sp_22`, `1` in `m8_sp_23`).

---

## 3. Offline Self-Checks Passed (Zero DB / Network / Model)

1. **Literal Quote Substring & Live Revision**: `100%` of live non-forgotten memory evidences (`57/57`, `58` total incl. `1` intentional forgotten-note reference) and version evidences (`21/21`) verified as exact contiguous substrings of `visible_text(note)` with exact matching `note_revision` (enforced at build time via `helpers.ev_exact` and re-verified in `test_final_offline.py`).
2. **Disjointness**: Verified zero overlapping IDs, zero overlapping question/note texts, and zero overlapping third-party subjects against Phase A (`eval/m8_system`), Holdout 1 (`eval/m8_holdout`), and M5–M7 datasets.
3. **Strict Temporal Bounds, Subjects & Gold Support**: Every `"Y年之前"` answerable item satisfies `event_time < Y-01-01`; negative pre-history item has zero notes `< Y-01-01`; every fact group is supported in gold text with flexible `any_of` forms and zero forbidden self-contradictions; every profile target is active, stated, live-evidenced, non-expired, and subject-matched.
4. **Oracle Under Unchanged Scorer**: `Recall@1 = 38/38`, `gold_coverage_top5 = 38/38`, `strict_factual_correctness = 38/38`, `strict_abstention_accuracy = 12/12`, `profile exact_clean = 8/8`, `errors = 0`.

---

## 4. Frozen Hashes & Execution Instructions (For GO Only)

- **Manifest**: `docs/reports/m8-final/m8_final_freeze_manifest.json` (`13` files, `verified: true`).
- **Dataset SHA-256**: `ba27e7cd476aa6e923d1fd252a982045046bb3f469cf598ec18f1b6edac0d47d`

```bash
# Offline manifest & schema checks (no DB/HTTP)
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=. "$PY" -m eval.m8_final.freeze --verify
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=. "$PY" -m eval.m8_system.run_eval \
  --validate-only --dataset eval/m8_final/dataset_m8_final_zh.json

# Live paired run via unchanged m8_system runner (ONLY after GO)
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=. "$PY" -m eval.m8_system.run_eval \
  --dataset "$ROOT/eval/m8_final/dataset_m8_final_zh.json" \
  --arm ARM --top-k 5 --include-per-case \
  --test-env-file /PATH/TO/LOOPBACK.env \
  --output "$ROOT/docs/reports/m8-final/OUT.json"

# Paired diff (offline)
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=. "$PY" -m eval.m8_system.run_eval \
  --compare "$ROOT/docs/reports/m8-final/BASE.json" \
            "$ROOT/docs/reports/m8-final/CAND.json" \
  --output "$ROOT/docs/reports/m8-final/paired_final.json"
```
