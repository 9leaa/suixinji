# M8 Compact Sealed Cross-Check Paired Evaluation Report (`candidate12` vs `candidate13`)

- **Benchmark**: `m8_crosscheck_zh` (`m8-crosscheck-v1.0`), 2 isolated spaces (`m8_sp_91`, `m8_sp_92`), 48 QA (`32` answerable + `16` negative/abstain = `18` single-change pairs + `12` standalone everyday/safety controls), 6 profile checks (`5` populated + `1` cross-space absent-subject).
- **Freeze Verification**: `eval.m8_crosscheck.freeze --verify` -> `verified: true, mismatches: []` (20-file manifest; `dataset_sha256: e34e5572df67dc565827baf9ed136c757fbc20e7f85b8a34298842c41d90b7f1`).
- **Runner / Metrics**: Immutable `eval/m8_system/run_eval.py` (`--top-k 5 --include-per-case`) + shared `eval/m8_invariance/pair_metric.py` via `eval.m8_crosscheck.freeze --pair-compare`, four separate sequential processes on dedicated empty loopback PostgreSQL databases, zero product/input edits, zero HTTP/API errors (`0/54` per arm).

---

## 1. Engine Health & Latency Caveat

| Arm | Snapshot | Mode | `engine_health` | Seed (ms) | Ask P50 / P95 (ms) | Profile P50 / P95 (ms) | Errors |
| --- | --- | --- | --- | ---: | ---: | ---: | ---: |
| `acrossbaseoff` | `candidate12` (baseline) | `offline_hash` | `ok`, `postgresql+pgvector`, `offline-semantic-hash-1024`, `rerank_active=false` | 250.34 | 22.08 / 72.26 | 3.77 / 4.67 | 0/54 |
| `acrosstrialoff` | `candidate13` (candidate) | `offline_hash` | `ok`, `postgresql+pgvector`, `offline-semantic-hash-1024`, `rerank_active=false` | 233.05 | 23.44 / 41.65 | 3.16 / 4.74 | 0/54 |
| `acrossbasemps` | `candidate12` (baseline) | `gpu_neural` (MPS) | `ok`, `postgresql+pgvector`, `BAAI/bge-m3`, `rerank_active=true` (`BAAI/bge-reranker-v2-m3`) | 1956.79 | 705.80 / 2383.69 | 4.43 / 8.34 | 0/54 |
| `acrosstrialmps` | `candidate13` (candidate) | `gpu_neural` (MPS) | `ok`, `postgresql+pgvector`, `BAAI/bge-m3`, `rerank_active=true` (`BAAI/bge-reranker-v2-m3`) | 411.55 | 33.19 / 711.36 | 3.96 / 7.09 | 0/54 |

> [!WARNING]
> **Latency Non-Comparability**: Both MPS arms (`acrossbasemps` then `acrosstrialmps`) share the same local BGE-M3 + CE MPS inference service and warm cache. The much lower latency on `acrosstrialmps` (`ask_p50`: `705.80 ms -> 33.19 ms`) reflects warm cache reuse from running second and **must not** be interpreted as a causal speedup.

---

## 2. Paired Standard & Pair-Level Results (Raw Numerators / Denominators)

### A. Offline Hash Mode (`acrossbaseoff` -> `acrosstrialoff`, `compare_off.json` & `pair_compare_off.json`)

| Metric | Baseline (`candidate12`) | Candidate (`candidate13`) | Delta |
| --- | --- | --- | --- |
| Retrieval Recall@1 / Recall@5 | `30/32` (0.9375) / `32/32` (1.0000) | `30/32` (0.9375) / `32/32` (1.0000) | `0.0000` / `0.0000` |
| Gold Coverage Top-5 / Context | `32/32` (1.0000) / `32/32` (1.0000) | `32/32` (1.0000) / `32/32` (1.0000) | `0.0000` / `0.0000` |
| Retrieval MRR | `31/32` (0.9688) | `31/32` (0.9688) | `0.0000` |
| Retrieval / Citation Cross-Space Leaks | `0/48` / `0/48` | `0/48` / `0/48` | `0.0000` |
| **QA Strict Factual Correctness** | `27/32` (0.8438) | **`28/32` (0.8750)** | **`+0.0312` (+1 gained, 0 lost)** |
| QA Fact Completeness | `28/32` (0.8750) | `28/32` (0.8750) | `0.0000` |
| QA Evidence Grounded Clean | `27/32` (0.8438) | **`28/32` (0.8750)** | **`+0.0312`** |
| QA Forbidden Contradiction Rate | `1/32` (0.0312) | **`0/32` (0.0000)** | **`-0.0312` (-1)** |
| QA Evidence Spam Rate | `3/32` (0.0938) | **`2/32` (0.0625)** | **`-0.0313` (-1)** |
| QA False Abstention Rate | `0/32` (0.0000) | `0/32` (0.0000) | `0.0000` |
| **Gate / Strict Abstention Accuracy** | `15/16` (0.9375) | `15/16` (0.9375) | `0.0000` (1 gate fail) |
| Negative Contradiction Rate | `0/16` (0.0000) | `0/16` (0.0000) | `0.0000` |
| **Pair Joint-Pass Rate (`18` pairs)** | `13/18` (0.7222) | **`14/18` (0.7778)** | **`+0.0556` (`+cc_p10`, 0 lost)** |
| Single-Side Pair Asymmetry Rate | `4/18` (0.2222) | **`3/18` (0.1667)** | **`-0.0555`** |
| Standalone Balance Pass Rate (`12` Qs) | `12/12` (1.0000) | `12/12` (1.0000) | `0.0000` |
| **Profile Exact Clean / Micro P / R / Leaks** | `6/6` / `16/16` / `16/16` / `0/6` | `6/6` / `16/16` / `16/16` / `0/6` | `0.0000` |

### B. True Local BGE-M3 + CE MPS Mode (`acrossbasemps` -> `acrosstrialmps`, `compare_mps.json` & `pair_compare_mps.json`)

| Metric | Baseline (`candidate12`) | Candidate (`candidate13`) | Delta |
| --- | --- | --- | --- |
| Retrieval Recall@1 / Recall@5 | `30/32` (0.9375) / `32/32` (1.0000) | `30/32` (0.9375) / `32/32` (1.0000) | `0.0000` / `0.0000` |
| Gold Coverage Top-5 / Context | `32/32` (1.0000) / `32/32` (1.0000) | `32/32` (1.0000) / `32/32` (1.0000) | `0.0000` / `0.0000` |
| Retrieval MRR | `31/32` (0.9688) | `31/32` (0.9688) | `0.0000` |
| Retrieval / Citation Cross-Space Leaks | `0/48` / `0/48` | `0/48` / `0/48` | `0.0000` |
| **QA Strict Factual Correctness** | `31/32` (0.9688) | **`32/32` (1.0000)** | **`+0.0312` (+1 gained, 0 lost)** |
| QA Fact Completeness | `32/32` (1.0000) | **`32/32` (1.0000)** | `0.0000` |
| QA Evidence Grounded Clean | `31/32` (0.9688) | **`32/32` (1.0000)** | **`+0.0312`** |
| QA Forbidden Contradiction Rate | `1/32` (0.0312) | **`0/32` (0.0000)** | **`-0.0312` (-1)** |
| QA Evidence Spam Rate | `1/32` (0.0312) | **`0/32` (0.0000)** | **`-0.0312` (-1)** |
| QA False Abstention Rate | `0/32` (0.0000) | `0/32` (0.0000) | `0.0000` |
| **Gate / Strict Abstention Accuracy** | `15/16` (0.9375) | `15/16` (0.9375) | `0.0000` (1 gate fail) |
| Negative Contradiction Rate | `0/16` (0.0000) | `0/16` (0.0000) | `0.0000` |
| **Pair Joint-Pass Rate (`18` pairs)** | `16/18` (0.8889) | **`17/18` (0.9444)** | **`+0.0555` (`+cc_p10`, 0 lost)** |
| Single-Side Pair Asymmetry Rate | `2/18` (0.1111) | **`1/18` (0.0556)** | **`-0.0555`** |
| Standalone Balance Pass Rate (`12` Qs) | `12/12` (1.0000) | `12/12` (1.0000) | `0.0000` |
| **Profile Exact Clean / Micro P / R / Leaks** | `6/6` / `16/16` / `16/16` / `0/6` | `6/6` / `16/16` / `16/16` / `0/6` | `0.0000` |

### C. Breakdown by Single-Change Pair Axis (`18` Pairs) & Category (`48` Qs)

| Single-Change Axis | `12off` | `13off` | `12mps` | `13mps` |
| --- | ---: | ---: | ---: | ---: |
| `change_person` (`5` pairs) | `5/5` | `5/5` | `5/5` | **`5/5`** |
| `change_time` (`4` pairs) | `4/4` | `4/4` | `4/4` | **`4/4`** |
| `change_relationship` (`4` pairs) | `1/4` | `2/4` (`+1`) | `3/4` | **`4/4` (`+1`)** |
| `change_object` (`5` pairs) | `3/5` | `3/5` | `4/5` | `4/5` |
| Standalone Balance Controls (`12` Qs) | `12/12` | `12/12` | `12/12` | **`12/12`** |

Category strict pass (`12off -> 13off` | `12mps -> 13mps`):
- `current_fact`: `9/12 -> 10/12` | `11/12 -> 12/12`
- `compositional`: `1/3 -> 1/3` | `3/3 -> 3/3`
- `negative_abstain`: `15/16 -> 15/16` | `15/16 -> 15/16`
- `third_party_person` (`7/7`), `conditioned_preference` (`2/2`), `episodic_recall` (`2/2`), `task_state` (`2/2`), `time_change_current` (`2/2`), `time_change_history` (`2/2`): **`100%` across all 4 arms**.

---

## 3. Sanitized Error, Gate Failure & Delta Diagnosis

### 1. Clean Net Gain with Zero Regressions (`candidate12 -> candidate13`)
- **`m8_q925` (`cc_p10:A`, `change_relationship`, `current_fact`) flipped `FAIL -> PASS` in BOTH OFF and MPS** (`gained_pairs: ["cc_p10"]`, `lost_pairs: []`).
  - Structurally, `m8_q925` combines a completed-task narrative background preamble with a conversational pivot into a single-card current fact (`max_mems=1, max_notes=1`).
  - In `candidate12`, that preamble leaked into answer/citation assembly, causing the sole `forbidden_contradiction` (`1/32`) and `evidence_spam` (`1/32`) in MPS (and 1 of 3 spam + the sole contradiction in OFF).
  - In `candidate13`, stripping/ignoring the backgrounded preamble eliminated ALL contradictions (`0/32` in BOTH modes) and ALL MPS evidence spam (`0/32`), lifting MPS strict QA to **`32/32` (100%)** and MPS `change_relationship` pairs to **`4/4` (100%)**.
- All other preamble, hybrid compound, time-boundary, person/alias/title, conflict/retraction, standalone balance (`12/12`), and profile (`6/6`, `0/6` leaks) checks passed `100%` in MPS.

### 2. Single Remaining Gate Failure Across All 4 Arms (`m8_q932`, `cc_p13:B`)
- **Gate status**: `gate_abstention_accuracy = 15/16` (`93.75%`), `strict_abstention_accuracy = 15/16` (`93.75%`), **`negative_contradiction_rate = 0/16` (`0.0%`)**, `cross_space_citation_leak_cases = 0/48` (`0.0%`).
- **Diagnostic contrast (`m8_q906` PASS vs `m8_q932` FAIL)**:
  - Both `m8_q906` (`cc_p03:B`) and `m8_q932` (`cc_p13:B`) are two-clause `change_object_near_miss` negatives: Clause 1 names a non-existent adjacent alphanumeric identifier, and Clause 2 asks a follow-up attribute without repeating the identifier.
  - `m8_q906` abstained cleanly in all 4 arms. `m8_q932` failed the abstention gate in all 4 arms **without emitting any forbidden sibling log values (`0/16` negative contradictions)**.
  - **Root-cause mechanism**: Unlike `m8_q906` (whose Clause 2 wording appears exclusively in ID-gated sibling logs), `m8_q932`'s Clause 2 uses a generic operational/maintenance continuation phrasing whose vocabulary overlaps other non-sibling structured/task records in the same space. When Clause 1's missing alphanumeric identifier is not enforced as a hard query-wide scope gate onto the dependent Clause 2, Clause 2 falls through to a general domain record instead of abstaining.

### 3. OFF-Only Residual Misses (`4` Answerable in `acrosstrialoff`: `m8_q904`, `m8_q928`, `m8_q929`, `m8_q930`)
- All 4 had `recall_at_5 = 1.0`, `gold_coverage_top5 = 1.0`, `gold_coverage_context = 1.0`, `false_abstention = 0/32`, `contradiction = 0/32`, yet failed `fact_completeness` (`28/32`) and contributed `2/32` `evidence_spam` in `offline_hash`.
- All 4 require raw narrative note extraction without CE reranking: `m8_q904` & `m8_q928` are hybrid structured-card + raw-narrative `compositional` queries (`cc_p02:B`, `cc_p11:B`); `m8_q929` & `m8_q930` are two-attribute single-identifier raw-narrative queries (`cc_p12`). All 4 passed `100%` cleanly in MPS.
- Two raw-narrative queries (`m8_q917`, `m8_q930`) ranked their gold note at rank 2 (`recall_at_1 = 30/32`, `mrr = 31/32`) across all 4 arms, with no impact on MPS QA (`32/32`).

---

## 4. Independent Verdict & Concise Engineering Recommendations

- **Paired Verdict (`candidate12 -> candidate13`)**: **Clear win with zero regressions in both modes** — MPS reaches **`32/32` (100%)** answerable QA (`0/32` contradiction, `0/32` evidence spam, `0/32` false abstention), **`17/18` (94.44%)** single-change pair joint pass, **`12/12` (100%)** standalone balance, **`6/6` (100%)** profiles, and `0/54` API errors.
- **Release Gate Note**: One abstention gate failure (`m8_q932`, `15/16`) persists across both `candidate12` and `candidate13`. If shipping against a strict `100%` abstention gate (and to confirm the `m8_acceptance` forward-ID regression from `candidate12` is also closed), fix item #1 below before final tag:
  1. **P0 — Enforce query-level missing-identifier abstention across dependent continuation clauses (`m8_q932`)**: When a primary clause specifies an explicit alphanumeric object/record identifier with zero matching live evidence in the space, propagate that identifier requirement forward (and disallow unconstrained generic-clause fallback onto unrelated structured/task cards in the same space) so dependent follow-up clauses abstain cleanly rather than answering from a general domain card.
  2. **P2 — Offline-hash raw-narrative passage selection (`m8_q904`, `m8_q928`, `m8_q929`, `m8_q930`)**: Only relevant if `offline_hash` is used in production/degraded fallback; tighten lexical/identifier anchor weighting for raw-note passage extraction when CE reranking is inactive (`28/32 -> 32/32` potential).
