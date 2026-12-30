# M8 Sealed Metamorphic Invariance Paired Evaluation Report (`candidate10` vs `candidate11`)

- **Benchmark**: `m8_invariance_zh` (`m8-invariance-v1.0`), 3 isolated spaces, 80 QA (`58` answerable + `22` negative/abstain = `32` metamorphic pairs + `16` standalone balance controls), 8 profile checks (`7` populated + `1` cross-space absent-subject)
- **Freeze Verification**: `eval.m8_invariance.freeze --verify` -> `verified: true, mismatches: []` (`dataset_sha256: cfa2b8953105b265c4896228c8662a3636ef2527c36ac7e0dce950a177e7f278`)
- **Runner / Metrics**: Immutable `eval/m8_system/run_eval.py` (`--top-k 5 --include-per-case`) + sealed `eval/m8_invariance/pair_metric.py`, four separate sequential processes on dedicated empty loopback PostgreSQL databases, zero product/input edits, zero HTTP/API errors (`0/88` per arm).

---

## 1. Engine Health & Latency Caveat

| Arm | Snapshot | Mode | `engine_health` | Seed (ms) | Ask P50 / P95 (ms) | Profile P50 / P95 (ms) | Errors |
| --- | --- | --- | --- | ---: | ---: | ---: | ---: |
| `ainvtenoff` | `candidate10` (baseline) | `offline_hash` | `ok`, `postgresql+pgvector`, `offline-semantic-hash-1024`, `rerank_active=false` | 335.92 | 16.98 / 39.77 | 3.61 / 5.88 | 0/88 |
| `ainvelevenoff` | `candidate11` (candidate) | `offline_hash` | `ok`, `postgresql+pgvector`, `offline-semantic-hash-1024`, `rerank_active=false` | 419.24 | 16.70 / 40.97 | 4.17 / 12.10 | 0/88 |
| `ainvtenmps` | `candidate10` (baseline) | `gpu_neural` (MPS) | `ok`, `postgresql+pgvector`, `BAAI/bge-m3`, `rerank_active=true` (`BAAI/bge-reranker-v2-m3`) | 2792.22 | 775.77 / 2574.96 | 9.88 / 19.16 | 0/88 |
| `ainvelevenmps` | `candidate11` (candidate) | `gpu_neural` (MPS) | `ok`, `postgresql+pgvector`, `BAAI/bge-m3`, `rerank_active=true` (`BAAI/bge-reranker-v2-m3`) | 488.34 | 23.47 / 54.00 | 4.81 / 8.70 | 0/88 |

> [!WARNING]
> **Latency Non-Comparability**: Both MPS arms (`ainvtenmps` then `ainvelevenmps`) share the same local BGE-M3 + CE MPS inference service and warm cache. The lower seed/ask latency on `ainvelevenmps` is a warm-cache effect from running second and **cannot** be claimed as a causal speedup.

---

## 2. Paired Standard & Metamorphic Pair-Level Results (Raw Numerators / Denominators)

### A. Offline Hash Mode (`ainvtenoff` -> `ainvelevenoff`, `compare_off.json` & `pair_compare_off.json`)

| Metric | Baseline (`candidate10`) | Candidate (`candidate11`) | Delta |
| --- | --- | --- | --- |
| Retrieval Recall@1 / Recall@5 | `54/58` (0.9310) / `57/58` (0.9828) | `56/58` (0.9655) / **`58/58` (1.0000)** | `+0.0345` / `+0.0172` |
| Gold Coverage Top-5 / Context | `57/58` (0.9828) / `57/58` (0.9828) | **`58/58` (1.0000)** / **`58/58` (1.0000)** | `+0.0172` / `+0.0172` |
| Retrieval / Citation Cross-Space Leaks | `0/80` / `0/80` | `0/80` / `0/80` | `0.0000` |
| **QA Strict Factual Correctness** | `41/58` (0.7069) | **`44/58` (0.7586)** | **`+0.0517` (+3, 0 lost)** |
| QA Fact Completeness | `43/58` (0.7414) | `46/58` (0.7931) | `+0.0517` (+3) |
| QA Evidence Grounded Clean | `41/58` (0.7069) | `44/58` (0.7586) | `+0.0517` (+3) |
| QA Evidence Spam / Contradiction Rate | `8/58` (0.1379) / `3/58` (0.0517) | `3/58` (0.0517) / `2/58` (0.0345) | `-0.0862` (-5) / `-0.0172` (-1) |
| QA False Abstention Rate | `5/58` (0.0862) | `10/58` (0.1724) | `+0.0862` (+5, shifted from spam/wrong) |
| **Gate / Strict Abstention Accuracy** | `13/22` (0.5909) | **`21/22` (0.9545)** | **`+0.3636` (+8, 0 lost)** |
| Negative Contradiction Rate | `3/22` (0.1364) | **`0/22` (0.0000)** | **`-0.1364` (-3)** |
| **Metamorphic Pair Joint-Pass Rate** | `13/32` (0.4062) | **`20/32` (0.6250)** | **`+0.2188` (+7 gained, 0 lost)** |
| Single-Side Pair Asymmetry Rate | `14/32` (0.4375) | `10/32` (0.3125) | `-0.1250` (-4) |
| Standalone Balance Pass Rate | `14/16` (0.8750) | `15/16` (0.9375) | `+0.0625` (+1) |
| **Profile Exact Clean Rate** | **`8/8` (1.0000)** | **`8/8` (1.0000)** | `0.0000` |

### B. True Local BGE-M3 + CE MPS Mode (`ainvtenmps` -> `ainvelevenmps`, `compare_mps.json` & `pair_compare_mps.json`)

| Metric | Baseline (`candidate10`) | Candidate (`candidate11`) | Delta |
| --- | --- | --- | --- |
| Retrieval Recall@1 / Recall@5 | `55/58` (0.9483) / `58/58` (1.0000) | **`57/58` (0.9828)** / **`58/58` (1.0000)** | `+0.0345` (+2) / `0.0000` |
| Gold Coverage Top-5 / Context | `58/58` (1.0000) / `58/58` (1.0000) | **`58/58` (1.0000)** / **`58/58` (1.0000)** | `0.0000` / `0.0000` |
| Retrieval MRR | `56.3333/58` (0.9713) | **`57.3333/58` (0.9885)** | `+0.0172` |
| Retrieval / Citation Cross-Space Leaks | `0/80` / `0/80` | `0/80` / `0/80` | `0.0000` |
| **QA Strict Factual Correctness** | `55/58` (0.9483) | `53/58` (0.9138) | `-0.0345` (-2 hybrid regressions) |
| QA Fact Completeness | `56/58` (0.9655) | `55/58` (0.9483) | `-0.0172` (-1) |
| QA Evidence Grounded Clean | `55/58` (0.9483) | `53/58` (0.9138) | `-0.0345` (-2) |
| QA Evidence Spam / Contradiction Rate | `1/58` (0.0172) / `1/58` (0.0172) | `2/58` (0.0345) / `2/58` (0.0345) | `+0.0172` / `+0.0172` |
| QA False Abstention Rate | `2/58` (0.0345) | **`1/58` (0.0172)** | **`-0.0173` (-1)** |
| **Gate / Strict Abstention Accuracy** | `14/22` (0.6364) | **`21/22` (0.9545)** | **`+0.3181` (+7, 0 lost)** |
| Negative Contradiction Rate | `3/22` (0.1364) | **`0/22` (0.0000)** | **`-0.1364` (-3)** |
| **Metamorphic Pair Joint-Pass Rate** | `21/32` (0.6562) | **`26/32` (0.8125)** | **`+0.1563` (+5 gained, 0 lost)** |
| Single-Side Pair Asymmetry Rate | `11/32` (0.3438) | **`6/32` (0.1875)** | **`-0.1563` (-5)** |
| Standalone Balance Pass Rate | **`16/16` (1.0000)** | **`16/16` (1.0000)** | `0.0000` |
| **Profile Exact Clean Rate** | **`8/8` (1.0000)** | **`8/8` (1.0000)** | `0.0000` |

### C. Pair Joint-Pass Breakdown by Metamorphic Type (`32` Pairs)

| Metamorphic Pair Type | `10off` | `11off` | `10mps` | `11mps` |
| --- | ---: | ---: | ---: | ---: |
| `title_vs_name_boundary` | `1/4` | **`4/4`** | `1/4` | **`4/4`** |
| `pronoun_alias_counterfactual` | `2/4` | **`4/4`** | `3/4` | **`4/4`** |
| `slot_registration_vs_home` | `2/4` | `3/4` | `4/4` | **`4/4`** |
| `temporal_state_flip` | `3/4` | `3/4` | `4/4` | **`4/4`** |
| `clause_split_identifier` | `0/3` | `1/3` | `3/3` | **`3/3`** |
| `certainty_conflict_flip` | `4/5` | `4/5` | `4/5` | `4/5` |
| `similar_object_near_miss` | `1/4` | `1/4` | `1/4` | `2/4` |
| `intro_clause_invariance` | `0/4` | `0/4` | `1/4` | `1/4` |

### D. Strict Pass Rate by Immutable `m8_system` Category (`80` Questions)

| Category | `10off` | `11off` | `10mps` | `11mps` |
| --- | ---: | ---: | ---: | ---: |
| `third_party_person` | `11/11` | `11/11` | `11/11` | **`11/11`** |
| `task_state` | `5/5` | `5/5` | `5/5` | **`5/5`** |
| `time_change_history` | `5/5` | `5/5` | `5/5` | **`5/5`** |
| `time_change_current` | `4/4` | `4/4` | `4/4` | **`4/4`** |
| `conditioned_preference` | `3/4` | `3/4` | `4/4` | **`4/4`** |
| `episodic_recall` | `2/3` | `2/3` | `3/3` | **`3/3`** |
| `negative_abstain` | `13/22` | **`21/22`** | `14/22` | **`21/22`** |
| `current_fact` | `9/20` | `11/20` | `17/20` | `17/20` |
| `compositional` | `2/6` | `3/6` | `6/6` | `4/6` |

---

## 3. Diagnosis of Gains, Regressions, and All 6 Residual MPS Misses (`74/80` Pass)

### Confirmed Architectural Wins (`candidate11`)
- **Zero lost pairs in either mode** (`+7` pairs in OFF, `+5` pairs in MPS: `inv_p05`, `inv_p17`, `inv_p26`, `inv_p27`, `inv_p28`).
- **Role/title authorization completely fixed**: `title_vs_name_boundary` jumped from `1/4` -> **`4/4` (100%)** in BOTH OFF and MPS (`m8_q730`, `m8_q754`, `m8_q774` all fixed with zero loss on real titled people).
- **Near-miss identifier gating fixed**: All 3 near-miss negative counterfactuals (`m8_q728`, `m8_q750`, `m8_q772`) flipped `0 -> 1` in BOTH modes, driving negative abstention accuracy to **`21/22` (95.45%)** and **`0/22` negative contradictions**.
- **Full-sentence identifier retention & pronoun/alias/temporal/registration controls**: `clause_split_identifier` (`3/3`), `slot_registration_vs_home` (`4/4`), `temporal_state_flip` (`4/4`, incl. forgotten `v1`), `pronoun_alias_counterfactual` (`4/4`, incl. forgotten alias + zero real-name regression), standalone balance (`16/16`), and profiles (`8/8`) all reached **100%** in MPS.

### All 6 Remaining MPS Failures Collapse to Just 3 Isolated Bugs
1. **Unrelated / dismissed introductory clauses still leak into subquery planning (`3` fails: `m8_q722`, `m8_q744`, `m8_q766`, all `intro_clause_invariance:B`)**
   - Every single clean Side A (`m8_q721`, `m8_q743`, `m8_q765`) passed `3/3` in MPS, while every Side B with a dismissed or backgrounded introductory clause (`先别提…` / `先把…放一边` / `刚把…完，顺便…`) failed `0/3` across all 4 arms.
   - The preamble/dismissed clause is still being treated as an active constraint or secondary subquery, causing citation bloat (`evidence_spam_rate: 2/58`) or forbidden-term bleed (`forbidden_contradiction_rate: 2/58`) from the dismissed topic.
2. **Cross-clause over-constraint on two-topic hybrid compound queries (`2` MPS regressions: `m8_q727` [`inv_p04:A`], `m8_q749` [`inv_p15:A`], `1 -> 0`)**
   - Both regressed questions are hybrid compound queries combining `[Clause 1: structured task blocker]` + `[Clause 2: raw narrative note with an explicit alphanumeric identifier]`. While `candidate11` fixed their near-miss negative twins (`m8_q728`, `m8_q750`), propagating Clause 2's identifier/entity constraints laterally onto independent Clause 1 (or vice versa) broke 2 of the 3 hybrid A-sides (note `m8_q771` in `inv_p26` still passed).
3. **Single remaining MPS abstention gate failure (`1` fail: `m8_q760` [`inv_p20:B`, `NEG:uncertain_coordinated_claim`], `21/22` abstention)**
   - Passed in OFF (`10off=1`, `11off=1`), failed in MPS (`10mps=0`, `11mps=0`), with `0/22` negative contradictions. Under MPS neural retrieval, the uncertain future-relocation query (`已落实调往哪座城市`) matched the same subject's `stated` current-residence card and passed the gate instead of abstaining on the unconfirmed future action.

---

## 4. Concise Independent Engineering Advice

1. **Strip dismissed/background introductory clauses *before* subquery splitting (`+3` pairs -> `intro_clause_invariance` `4/4`)**: detect explicitly negated/dismissed preambles (`先别提…`, `先把…放一边`, `不谈…`) and narrative context setters (`刚把…完，顺便…`) and exclude their entities/slots from subquery generation and citation selection.
2. **Scope constraint propagation to *shared-topic* splits, not independent coordinated topics (`+2` pairs -> recovers `m8_q727`, `m8_q749`, `similar_object_near_miss` `4/4`)**: propagate an identifier/entity constraint from Clause 1 into Clause 2 only when Clause 2 lacks its own independent subject/object (as in `clause_split_identifier`); when two clauses target distinct entities/objects (`Task X ... 且/另外 Item Y ...`), keep each clause's identifier constraint scoped strictly to its own subquery.
3. **Close the final MPS gate miss (`21/22` -> `22/22`, `certainty_conflict_flip` `5/5`)**: when a query explicitly asks about a confirmed/completed future transfer or pending plan (`已落实调往`/`已拍板`), require matching event/action evidence rather than falling back to a static current-residence `stated` card under high neural similarity (`m8_q760`).
