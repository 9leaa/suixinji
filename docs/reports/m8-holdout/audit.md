# Phase A Paired Run Audit & Metric Blind-Spot Review

> Diagnostic record of the four frozen Phase A runs (`m8_system_holdout_zh_v1`, SHA-256 `9f97e19478284c0531278a0e4b406310b2ddc4feeb119e527df7d275da05522b`). Phase A artifacts under `eval/m8_system/` and `docs/reports/m8-system/` remain completely untouched (`freeze --verify` passes with 0 mismatches).

---

## 1. Verified Paired Results (Raw Denominators)

All four runs reported `0/60` runtime errors, `0/52` cross-space retrieval leaks, `0/52` cross-space citation leaks (where available), `0/42` forbidden contradictions, and `0/42` evidence spam.

| Metric | `aoldoff` (Baseline Off) | `anewoff` (Candidate Off) | `aoldmps` (Baseline MPS) | `anewmps` (Candidate MPS) |
| :--- | :--- | :--- | :--- | :--- |
| `engine_health` | `offline_hash` / `rerank=false` | `offline_hash` / `rerank=false` | `BAAI/bge-m3` / `bge-reranker-v2-m3` | `BAAI/bge-m3` / `bge-reranker-v2-m3` |
| Retrieval `Recall@1` | `40/42` (0.9524) | `42/42` (1.0000) | `42/42` (1.0000) | `42/42` (1.0000) |
| Retrieval `Recall@5` | `42/42` (1.0000) | `42/42` (1.0000) | `42/42` (1.0000) | `42/42` (1.0000) |
| Retrieval `gold_coverage_top5` | `42/42` (1.0000) | `42/42` (1.0000) | `41.6667/42` (0.9921) | `41.6667/42` (0.9921) |
| Retrieval `all_gold_groups_covered_top5` | `42/42` (1.0000) | `42/42` (1.0000) | `41/42` (0.9762) | `41/42` (0.9762) |
| Retrieval `gold_coverage_context` | `42/42` (1.0000) | `42/42` (1.0000) | `40.6667/42` (0.9683) | `40.6667/42` (0.9683) |
| Retrieval `MRR` | `41/42` (0.9762) | `42/42` (1.0000) | `42/42` (1.0000) | `42/42` (1.0000) |
| QA `strict_factual_correctness` | `unavailable` (unavail=42) | `28/42` (0.6667) | `unavailable` (unavail=42) | `24/42` (0.5714) |
| QA `evidence_grounded_clean` | `unavailable` (unavail=42) | `32/42` (0.7619) | `unavailable` (unavail=42) | `28/42` (0.6667) |
| QA `false_abstention_rate` | `unavailable` (unavail=42) | `6/42` (0.1429) | `unavailable` (unavail=42) | `11/42` (0.2619) |
| Abstention `gate_abstention_accuracy` | `5/10` (0.5000) | `8/10` (0.8000) | `7/10` (0.7000) | `10/10` (1.0000) |
| Abstention `strict_abstention_accuracy` | `unavailable` (unavail=10) | `8/10` (0.8000) | `unavailable` (unavail=10) | `10/10` (1.0000) |
| Profile Micro P / R | `unavailable` (unavail=8) | `21/21` / `21/21` (1.0) | `unavailable` (unavail=8) | `21/21` / `21/21` (1.0) |
| Profile Macro P / R / Exact Clean | `unavailable` (unavail=8) | `8/8` / `7/7` / `8/8` (1.0) | `unavailable` (unavail=8) | `8/8` / `7/7` / `8/8` (1.0) |
| Ask Latency P50 / P95 (ms, `n=52`) | `11.53 / 29.51` | `12.37 / 26.54` | `1043.58 / 3945.46` | `163.06 / 423.02` |
| Profile Latency P50 / P95 (ms, `n=8`) | `0.25 / 0.36` (404) | `2.09 / 2.77` | `0.81 / 1.62` (404) | `4.43 / 5.81` |

### Category QA Pass Rates (Candidate Only; Retrieval `R@5` = 100% Across All Answerable Categories)
- `time_change_current` (`n=5`): `5/5` off, `5/5` MPS
- `episodic_recall` (`n=3`): `3/3` off, `3/3` MPS
- `negative_abstain` (`n=10`): `8/10` off, `10/10` MPS
- `current_fact` (`n=4`): `4/4` off, `3/4` MPS
- `conditioned_preference` (`n=6`): `5/6` off, `5/6` MPS
- `third_party_person` (`n=7`): `4/7` off, `4/7` MPS
- `task_state` (`n=6`): `1/6` off, `2/6` MPS
- `compositional` (`n=4`): `1/4` off, `1/4` MPS
- `time_change_history` (`n=7`): `5/7` off, `1/7` MPS (primary MPS regression)

---

## 2. Key Diagnostic Takeaways
1. **MPS history regression**: Reranking active current-value cards *before* expanding `memory_versions` caused the Cross-Encoder to drop/abstain on historical questions (`5/7 -> 1/7`, lifting overall `false_abstention_rate` from `6/42` to `11/42`).
2. **Task & multi-clause answer loss**: `statement()` omitted task blockers/details and extra semantic attributes (e.g., role on `residence` cards), binary `want_status` hid mixed-status tasks, narrow single-intent matching filtered out secondary cards for the same person, and `compose_answer()` capped multi-part answers too early.
3. **Strong baseline invariants**: Zero cross-space leaks, zero contradictions, zero evidence spam, `10/10` strict abstention on MPS, and `8/8` (`21/21` micro P/R) clean profiles.

---

## 3. Timing Ambiguities & Metric Blind Spots

### Timing & Temporal Ambiguities
1. **Warm-cache & shared-GPU latency confound**: `aoldmps` ran first against a cold MPS neural server (`seed=3070.66 ms`), while `anewmps` ran immediately afterward on warm model/LRU caches (`seed=774.87 ms`). Observed MPS P50/P95 differences are non-causal. Similarly, baseline `/api/profile` latencies reflect instant HTTP 404 rejections rather than DB profile queries.
2. **Inclusive vs. exclusive Chinese temporal phrasing**: In Phase A, one history question phrased "2024年以前" for an observation dated inside 2024, and another phrased "2023年以前" for an observation dated inside 2023. While unambiguous against a single older snapshot in Phase A, strict temporal semantics require `"Y年之前"` to exclude year `Y` itself (`event_time < Y-01-01`). The new M8 holdout enforces strict exclusive bounds programmatically.

### Metric Blind Spots (Unchanged Frozen Scorer)
1. **Substring fact matching vs. negation/scope inversion**: `required_fact_groups` checks normalized substring presence plus `forbidden_contradictions`. If an answer swaps which condition/person owns which value without using a forbidden token, substring presence alone can over-credit unless forbidden pairs or disambiguated phrases are curated carefully.
2. **Evidence group union across memories & notes**: `Recall@1/5` and `all_groups_cited` credit an evidence group when *either* a gold `memory_id` or a gold `note_id` matches; a system returning only raw notes without linking the updated card still scores full retrieval credit unless checked separately.
3. **Profile summary coverage not aggregated at top level**: `scorer_profile.py` computes `summary_fact_coverage` per profile check, but aggregate `scorer.py` only rolls up item P/R and `summary_leak_cases`, so an empty/terse `summary` string with exact `items` still scores `exact_clean = True`.
4. **No per-category false-abstention breakdown**: `by_category` reports `retrieval_recall_at_5` and `qa_strict_pass`, requiring inspection of top-level `false_abstention_rate` to separate abstention failures from incomplete-fact failures.
5. **Fixture seeding bypasses write/extraction path**: `load_space_fixture` isolates read/retrieval/QA/profile behavior from extraction and distributed write-lag defects (covered separately in Phase B).
