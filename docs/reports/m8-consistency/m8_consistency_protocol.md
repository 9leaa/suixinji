# M8 Blinded Paired Consistency Evaluation — Technical Objections, Protocol & Freeze Record

> **Status**: Frozen & offline-validated (`m8_consistency_paired_zh_v1`, `m8_pair_diag_v1`). Reuses the immutable `eval/m8_system` runner, schema, env guard, and primary scoring formulas unchanged. Zero live service, DB, network, API, or product edits performed. All questions, answers, subjects, domains, and examples remain sealed until GO with two snapshots.

---

## 1. Technical Objections to the Proposed Read-Side Fix

1. **Closed Typed-Attribute Maps Create a Paraphrase vs. Near-Neighbor Trap**: Strict typed attribute checks cleanly block unknown scalar specs on storage-location cards, but a fixed keyword/regex taxonomy risks (a) falsely abstaining on colloquial paraphrases and hypernyms even when neural retrieval hits Rank 1, and (b) falsely matching Entity A's valid scalar attribute to Entity B's query unless entity-to-attribute binding is enforced jointly with slot type.
2. **Trace-Calibrated Clause Pruning Risks Distribution Shift Across Clause Lengths**: Avoiding blind top-1 exemption is right, yet calibrating global CE cutoffs on historical traces risks overfitting to specific clause lengths. Short 4-character decomposed clauses and long multi-field task clauses have shifted CE probability curves; moreover, independent per-clause recall without post-retrieval joint verification of `(subject, temporal_interval, condition_scope)` can mix mismatched scopes across clauses.
3. **Neural Dependency Must Not Substitute for Deterministic Structural Invariants**: Keeping BGE-M3 + CE mandatory for production recall/abstention SLA is sound, but structural invariants (`memory_type`, `status`, `valid_until`, `assertion_kind`, explicit residence vs. short travel episodes, `completed` vs. `cancelled`/`dropped` tasks, and strict temporal interval boundaries) must be enforced deterministically independent of CE probability noise.
4. **True/False Scalar & Premise-Rejection Blind Spot**: Template composers that echo card text without validating a false premise (e.g., asking if a cancelled/dropped task is completed, or if an exception condition still uses the default) risk ambiguous or contradictory replies unless scalar/status polarity is resolved explicitly before rendering.

---

## 2. Sealed Scope, Sanitized Counts & Pair Diagnostic

- **Dataset**: `eval/m8_consistency/dataset_m8_consistency_zh.json` (`100%` synthetic Chinese, strictly opaque IDs `m8_sp_41..44`, `m8_s4X_nXXX`, `m8_s4X_mXXX`, `m8_q401..496`, `m8_p41..52`).
- **Spaces**: **4** isolated spaces (`24` questions per space) — **83** raw notes (`2` forgotten notes, `1` redacted span), **72** memories (incl. uncertain/expired/invalidated distractors & explicit-fact vs. travel/plan contrasts), **23** `memory_versions` (incl. historical backfill).
- **Questions**: **96** total (**78** answerable + **18** negative/abstain):
  - `negative_abstain` (**18**), `task_state` (**12**), `third_party_person` (**12**), `time_change_current` (**11**), `time_change_history` (**11**), `conditioned_preference` (**10**), `compositional` (**9**), `current_fact` (**9**), `episodic_recall` (**4**).
- **Profile Checks**: **12** across all 4 spaces (`4 / 3 / 3 / 2`).
- **Separate Fixed Pair-Level Diagnostic** (`eval/m8_consistency/pair_diagnostic.py`, offline over `--include-per-case` outputs; leaves `eval/m8_system` primary formulas untouched):
  - **48** bijective fixed pairs (`cp01..cp48`, covering all `96` questions) that must succeed jointly (`both_pass`), plus `single_side_asymmetry_rate` (`(only_a + only_b) / den`) to expose memorization/brittleness:
    - `known_vs_unknown_granularity` (**14**), `temporal_current_vs_history` (**8**), `counterfactual_subject_swap` (**6**), `paraphrase_invariance` (**6**), `condition_default_vs_exception` (**5**), `mixed_clause_compositional_vs_atomic` (**5**), `true_vs_false_scalar` (**4**).

---

## 3. Offline Verification & Freeze Manifest

- **Offline Pytest** across all 5 suites (`m8_consistency`, `m8_transfer`, `m8_final`, `m8_holdout`, `m8_system`): **`26 passed, 0 failed` (`0.27s`)**.
- **Quote & Disjointness Proofs**: `82/82` live memory evidences (`84` total incl. `2` forgotten) and `36/36` version evidences verified as exact contiguous substrings of `visible_text(note)` with exact live `note_revision`; zero overlapping IDs, texts, or third-party subjects vs. all four prior suites + M5–M7; strict `< Y-01-01` and closed `Y1–Y2` intervals verified; oracle achieves `78/78` QA, `18/18` abstention, `12/12` profiles, `48/48` joint pairs, `0` errors.
- **Manifest**: `docs/reports/m8-consistency/m8_consistency_freeze_manifest.json` (`18` files, `verified: true`).
- **Dataset SHA-256**: `1b98baee16e3e55777d3ac369e1913ccfb8759654628dbd0e21a1fa01ab59084`.

---

## 4. Listening / Environment Requirements & CLI Templates (For GO Only)

### Runtime & Isolation Requirements (No Live Runs Until GO)
- **Test DBs**: 4 empty, isolated loopback PostgreSQL + `pgvector` databases (`127.0.0.1` / `localhost` / `::1`, `TRACETODO_DISTRIBUTED=0`, per-DB limited roles), passed strictly via explicit `--test-env-file PATH` (offline pair + MPS pair across the 2 fixed product snapshots).
- **Local Neural Service (MPS Pair)**: Loopback HTTP server exposing `/health`, `/embed` (`BAAI/bge-m3`), and `/rerank` (`BAAI/bge-reranker-v2-m3`) configured via `TRACETODO_EMBED_URL` and `TRACETODO_RERANK_URL` inside the MPS `.env` files; zero external network calls or LLM API keys.
- **Runner Parity**: Copy identical frozen `eval/m8_system` into both product snapshots, run each arm once in a fresh process from its snapshot cwd with `--include-per-case` (required for `pair_diagnostic.py`), and note shared-cache/GPU caveats for latency.

### Verify & Execution Commands
```bash
# 1) Manifest verify (workspace ROOT, offline)
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=. "$PY" -m eval.m8_consistency.freeze --verify
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=. "$PY" -m eval.m8_system.freeze --verify
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=. "$PY" -m eval.m8_system.run_eval \
  --validate-only --dataset "$ROOT/eval/m8_consistency/dataset_m8_consistency_zh.json"

# 2) Live arm template (from snapshot cwd, ONLY after GO)
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=. "$PY" -m eval.m8_system.run_eval \
  --dataset "$ROOT/eval/m8_consistency/dataset_m8_consistency_zh.json" \
  --arm ARM --top-k 5 --include-per-case \
  --test-env-file /PATH/TO/LOOPBACK.env \
  --output "$ROOT/docs/reports/m8-consistency/DB.json"

# 3) Primary paired diff (immutable m8_system comparator, offline)
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=. "$PY" -m eval.m8_system.run_eval \
  --compare "$ROOT/docs/reports/m8-consistency/BASE.json" \
            "$ROOT/docs/reports/m8-consistency/CAND.json" \
  --output "$ROOT/docs/reports/m8-consistency/paired_consistency_MODE.json"

# 4) Separate fixed pair-level consistency diagnostic (offline)
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=. "$PY" -m eval.m8_consistency.pair_diagnostic \
  --compare "$ROOT/docs/reports/m8-consistency/BASE.json" \
            "$ROOT/docs/reports/m8-consistency/CAND.json" \
  --output "$ROOT/docs/reports/m8-consistency/pair_diag_MODE.json"
```
