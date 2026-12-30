# M8 Cross-Domain Transfer Generalization Suite — Protocol & Freeze Record

> **Status**: Frozen & offline-validated (`m8_transfer_crossdomain_zh_v1`). Reuses the immutable `eval/m8_system` schema, scorer, env guard, and CLI runner via `--dataset`. Zero DB, network, API, credential, or product access performed. Zero case inputs, domains, subjects, or answers are disclosed prior to live scoring.

---

## 1. Sanitized Scope & Counts

- **Dataset**: `eval/m8_transfer/dataset_m8_transfer_zh.json` (`100%` synthetic Chinese, strictly opaque IDs `m8_sp_31..33`, `m8_s3X_nXXX`, `m8_s3X_mXXX`, `m8_q301..352`, `m8_p31..38`).
- **Spaces**: **3** isolated spaces — **59** raw notes (incl. `1` forgotten note & `1` redacted span), **52** memories (incl. uncertain/expired/invalidated distractors & short-travel vs explicit-fact contrasts), **15** `memory_versions` (incl. historical backfill).
- **Questions**: **52** total (**39** answerable + **13** negative/abstain; `18 / 17 / 17` across the 3 spaces):
  - `compositional` (**7**), `third_party_person` (**7**), `time_change_history` (**7**), `negative_abstain` (**13**), `task_state` (**5**), `conditioned_preference` (**4**), `time_change_current` (**4**), `episodic_recall` (**3**), `current_fact` (**2**).
- **Profile Checks**: **8** total (`4 / 3 / 1` across the 3 spaces).
- **Optional Supplementary Partial-Answer Suite**: Intentionally omitted in favor of the strict main suite because the immutable `eval/m8_system/scorer_qa.py` matches `_ABSTAIN_RE` anywhere in `answer` as a full `false_abstain` on `expect_abstain=False` cases (and requires empty `answer_citations` on `expect_abstain=True`), so mixed known+unknown partial answers cannot be cleanly scored without modifying the frozen scorer.

---

## 2. Offline Verification Passed (Zero DB / Network / Model)

- **Full Literal Quotes & Live Revisions**: `59/59` live memory evidences (`60` total incl. `1` intentional forgotten-note reference) and `24/24` version evidences verified as exact contiguous substrings of `visible_text(note)` matching live `note_revision`.
- **Cross-Suite Disjointness**: Zero overlapping IDs, note/question texts, or third-party subjects vs `m8_system`, `m8_holdout`, `m8_final`, and M5–M7.
- **Temporal Intervals & Answerability**: Strict exclusive `"Y年之前"` (`event_time < Y-01-01`), bounded closed intervals `"Y1年至Y2年期间"` (`Y1-01-01 <= event_time <= Y2-12-31`, current state strictly after `Y2`), alias/subject hygiene, and oracle proof (`39/39` strict QA, `13/13` strict abstention, `8/8` clean profiles, `0` errors).
- **Pytest & Freeze Verification**: `21 passed, 0 failed` (`0.24s`); all four freeze manifests (`m8_transfer`, `m8_final`, `m8_holdout`, `m8_system`) verified (`0 mismatches`).

---

## 3. Freeze Hashes & Execution CLI (Wait for `GO`)

- **Manifest**: `docs/reports/m8-transfer/m8_transfer_freeze_manifest.json` (`13` files, `verified: true`)
- **Dataset SHA-256**: `e815526a14c34d64c4d7a132d7947bfa0950b1538b034e0542b6b2ccad4eb17a`

```bash
# Offline verify (no DB/HTTP)
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=. "$PY" -m eval.m8_transfer.freeze --verify
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=. "$PY" -m eval.m8_system.run_eval \
  --validate-only --dataset "$ROOT/eval/m8_transfer/dataset_m8_transfer_zh.json"

# Live paired runs from snapshots (ONLY after GO, with explicit loopback env file)
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=. "$PY" -m eval.m8_system.run_eval \
  --dataset "$ROOT/eval/m8_transfer/dataset_m8_transfer_zh.json" \
  --arm ARM --top-k 5 --include-per-case \
  --test-env-file /PATH/TO/LOOPBACK.env \
  --output "$ROOT/docs/reports/m8-transfer/OUT.json"

# Offline paired comparison
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=. "$PY" -m eval.m8_system.run_eval \
  --compare "$ROOT/docs/reports/m8-transfer/BASE.json" \
            "$ROOT/docs/reports/m8-transfer/CAND.json" \
  --output "$ROOT/docs/reports/m8-transfer/paired_transfer.json"
```
