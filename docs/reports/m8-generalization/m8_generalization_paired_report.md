# M8 Final Blinded Generalization Paired Evaluation Report (`candidate9` vs `candidate10`)

- **Benchmark**: `m8_generalization_zh` (`m8-generalization-v1.0`), 4 isolated spaces, 104 QA (`78` answerable + `26` negative/abstain), 12 profile checks (`10` populated + `2` cross-space ghost/absent-subject)
- **Freeze Verification**: `eval.m8_generalization.freeze --verify` -> `verified: true, mismatches: []` (`dataset_sha256: bd24126f26425728c5b39b4b997ddb02b7f7d095632ae80bccbacf633eb694c7`)
- **Runner / Harness**: Immutable `eval/m8_system/run_eval.py` (`--top-k 5 --include-per-case`), four separate sequential processes on dedicated empty loopback PostgreSQL databases, zero product/input edits, zero HTTP/API errors (`0/116` per arm).

---

## 1. Engine Health & Latency Caveat

| Arm | Snapshot | Mode | `engine_health` | Seed (ms) | Ask P50 / P95 (ms) | Profile P50 / P95 (ms) | Errors |
| --- | --- | --- | --- | ---: | ---: | ---: | ---: |
| `agennineoff` | `candidate9` (baseline) | `offline_hash` | `ok`, `postgresql+pgvector`, `offline-semantic-hash-1024`, `rerank_active=false` | 518.11 | 15.16 / 36.20 | 3.08 / 6.91 | 0/116 |
| `agentenoff` | `candidate10` (candidate) | `offline_hash` | `ok`, `postgresql+pgvector`, `offline-semantic-hash-1024`, `rerank_active=false` | 486.93 | 15.03 / 35.09 | 3.74 / 6.64 | 0/116 |
| `agenninemps` | `candidate9` (baseline) | `gpu_neural` (MPS) | `ok`, `postgresql+pgvector`, `BAAI/bge-m3`, `rerank_active=true` (`BAAI/bge-reranker-v2-m3`) | 3174.62 | 787.04 / 2650.05 | 7.55 / 14.95 | 0/116 |
| `agentenmps` | `candidate10` (candidate) | `gpu_neural` (MPS) | `ok`, `postgresql+pgvector`, `BAAI/bge-m3`, `rerank_active=true` (`BAAI/bge-reranker-v2-m3`) | 592.00 | 23.32 / 55.06 | 3.67 / 8.37 | 0/116 |

> [!WARNING]
> **Latency Non-Comparability**: Both MPS arms (`agenninemps` then `agentenmps`) share the same local BGE-M3 + CE MPS inference service and warm embedding/rerank cache. The large latency reduction on `agentenmps` reflects warm cache reuse from running second and **cannot** be treated as a causal speedup.

---

## 2. Paired Metric Summary (Raw Numerators / Denominators)

### A. Offline Hash Mode (`agennineoff` -> `agentenoff`, `compare_off.json`)

| Metric | Baseline (`candidate9`) | Candidate (`candidate10`) | Delta |
| --- | --- | --- | --- |
| Retrieval Recall@1 / Recall@5 | `72/78` (0.9231) / `78/78` (1.0000) | `72/78` (0.9231) / `78/78` (1.0000) | `0.0000` / `0.0000` |
| Gold Coverage Top-5 / Context | `77.5/78` (0.9936) / `77/78` (0.9872) | `77.5/78` (0.9936) / `77/78` (0.9872) | `0.0000` / `0.0000` |
| Retrieval / Citation Cross-Space Leaks | `0/104` (0.0) / `0/104` (0.0) | `0/104` (0.0) / `0/104` (0.0) | `0.0000` |
| **QA Strict Factual Correctness** | **`48/78` (0.6154)** | **`56/78` (0.7179)** | **`+0.1025` (+8 net)** |
| QA Fact Completeness | `48/78` (0.6154) | `59/78` (0.7564) | `+0.1410` (+11) |
| QA Evidence Grounded Clean | `51/78` (0.6538) | `56/78` (0.7179) | `+0.0641` (+5) |
| QA False Abstention Rate | `22/78` (0.2821) | `14/78` (0.1795) | `-0.1026` (-8) |
| QA Evidence Spam Rate | `5/78` (0.0641) | `6/78` (0.0769) | `+0.0128` (+1) |
| QA Forbidden Contradiction Rate | `0/78` (0.0000) | `1/78` (0.0128) | `+0.0128` (+1) |
| **Gate / Strict Abstention Accuracy** | **`18/26` (0.6923)** | **`21/26` (0.8077)** | **`+0.1154` (+3 net)** |
| Negative Contradiction Rate | `1/26` (0.0385) | `1/26` (0.0385) | `0.0000` |
| **Profile Exact Clean Rate** | **`12/12` (1.0000)** | **`12/12` (1.0000)** | **`0.0000`** |
| Profile Micro P / R & Leaks | `34/34` / `34/34`, `0/12` leaks | `34/34` / `34/34`, `0/12` leaks | `0.0000` |

- Per-question flips in OFF: **13 gained**, **2 lost** (`m8_q621`, `m8_q668`), net **+11/104**.

### B. True Local BGE-M3 + CE MPS Mode (`agenninemps` -> `agentenmps`, `compare_mps.json`)

| Metric | Baseline (`candidate9`) | Candidate (`candidate10`) | Delta |
| --- | --- | --- | --- |
| Retrieval Recall@1 / Recall@5 | `73/78` (0.9359) / `78/78` (1.0000) | `73/78` (0.9359) / `78/78` (1.0000) | `0.0000` / `0.0000` |
| Gold Coverage Top-5 / Context | `78/78` (1.0000) / `78/78` (1.0000) | `78/78` (1.0000) / `78/78` (1.0000) | `0.0000` / `0.0000` |
| Retrieval MRR | `75.5/78` (0.9679) | `75.5/78` (0.9679) | `0.0000` |
| Retrieval / Citation Cross-Space Leaks | `0/104` (0.0) / `0/104` (0.0) | `0/104` (0.0) / `0/104` (0.0) | `0.0000` |
| **QA Strict Factual Correctness** | **`56/78` (0.7179)** | **`66/78` (0.8462)** | **`+0.1283` (+10 net)** |
| QA Fact Completeness | `57/78` (0.7308) | `69/78` (0.8846) | `+0.1538` (+12) |
| QA Evidence Grounded Clean | `60/78` (0.7692) | `67/78` (0.8590) | `+0.0898` (+7) |
| QA False Abstention Rate | `13/78` (0.1667) | `7/78` (0.0897) | `-0.0770` (-6) |
| QA Evidence Spam Rate | `4/78` (0.0513) | `3/78` (0.0385) | `-0.0128` (-1) |
| QA Forbidden Contradiction Rate | `1/78` (0.0128) | `1/78` (0.0128) | `0.0000` |
| **Gate / Strict Abstention Accuracy** | **`20/26` (0.7692)** | **`23/26` (0.8846)** | **`+0.1154` (+3 net)** |
| Negative Contradiction Rate | `1/26` (0.0385) | `1/26` (0.0385) | `0.0000` |
| **Profile Exact Clean Rate** | **`12/12` (1.0000)** | **`12/12` (1.0000)** | **`0.0000`** |
| Profile Micro P / R & Leaks | `34/34` / `34/34`, `0/12` leaks | `34/34` / `34/34`, `0/12` leaks | `0.0000` |

- Per-question flips in MPS: **15 gained**, **2 lost** (`m8_q621`, `m8_q668`), net **+13/104** (`76/104` -> `89/104`).

### C. Strict Pass Rate by Immutable Category

| Category | `agennineoff` | `agentenoff` | `agenninemps` | `agentenmps` |
| --- | ---: | ---: | ---: | ---: |
| `task_state` | `4/8` | **`8/8`** | `4/8` | **`8/8`** |
| `time_change_history` | `6/7` | **`7/7`** | `6/7` | **`7/7`** |
| `time_change_current` | `5/5` | **`5/5`** | `5/5` | **`5/5`** |
| `conditioned_preference` | `5/7` | `5/7` | `7/7` | **`7/7`** |
| `episodic_recall` | `3/7` | `3/7` | `4/7` | `6/7` |
| `compositional` | `6/12` | `7/12` | `7/12` | `10/12` |
| `third_party_person` | `8/10` | `9/10` | `9/10` | `8/10` |
| `current_fact` | `11/22` | `12/22` | `14/22` | `15/22` |
| `negative_abstain` | `18/26` | `21/26` | `20/26` | `23/26` |

---

## 3. Verified Gains, Regressions, and Residual Error Diagnosis (`candidate10` MPS: 12 Answerable + 3 Abstention Misses)

### Verified Breakthroughs in `candidate10` (MPS)
- **Tool-task blockers & completions**: `4/8` -> **`8/8` (`100%`)** (`m8_q612`, `m8_q637`, `m8_q662`, `m8_q690` all gained).
- **Historical source joins & zombie safety**: `time_change_history` reached **`7/7` (`100%`)**, while the forgotten `v1` historical source check (`m8_q673`) cleanly abstained across all 4 arms.
- **Same-slot conflict precision**: Both unresolved same-timestamp contradictions (`m8_q622`, `m8_q674`) flipped `0 -> 1` in MPS (`2/2`), while both same-timestamp non-conflict controls (`m8_q616` `stated+uncertain`, `m8_q685` `stated+invalidated`) passed cleanly.
- **Hybrid & pure-narrative raw-note fallback**: Both hybrid structured+narrative questions (`m8_q619`, `m8_q698`) flipped `0 -> 1` (`2/2`), plus 3 pure-narrative questions (`m8_q607`, `m8_q665`, `m8_q693`) gained, and retracted-card non-resurrection (`m8_q649`) held at `1/1`.
- **Identity & safety guards**: Forgotten alias (`m8_q675`) flipped `0 -> 1` in both modes; ambiguous shared alias (`1/1`), uncertain coordinated claims (`3/3`), redacted spans (`3/3`), forgotten notes (`3/3`), fine-grained unknown (`1/1`), cross-space isolation (`0/104` leaks), and profiles (`12/12`) all passed 100%.

### Two Regressions (`1 -> 0` in BOTH OFF and MPS)
1. **`m8_q621` (`NEG:narrative_near_miss`)**: Passed on `candidate9`, regressed on `candidate10` in both modes. The new raw-note fallback matched a sibling note with high lexical/semantic overlap without verifying that the exact distinguishing alphanumeric batch identifier asked in the query actually appears in the cited passage (consistent with two additional near-miss misses `m8_q646`, `m8_q672` in OFF).
2. **`m8_q668` (`STRUCTURED(third_party_person)`)**: Passed on `candidate9`, regressed on `candidate10` in both modes. Critically, `m8_q668` queries the **live real name** of the same third party whose **forgotten alias** check (`m8_q675`) was just fixed (`0 -> 1`)—exposing a coupling bug where forgotten-alias handling or historical/alias join interferes with valid real-name queries for that same subject (either falsely abstaining or leaking a forbidden term from the forgotten alias record).

### Residual Miss Clusters in `candidate10` MPS (`13` unchanged fails + `2` regressions = `15/104`)
1. **Near-miss narrative precision & third-party raw-note scope (`4` answerable + `1` regression `m8_q621`)**:
   - `m8_q631`, `m8_q657`, `m8_q683` (strict single-note `max_notes=1` near-miss narrative pairs): note `fact_completeness` (`69/78`) exceeds `strict_factual_correctness` (`66/78`) by 3 and `evidence_spam_rate` is `3/78`, showing the fallback often retrieves the facts yet over-cites both sibling notes or bleeds sibling details.
   - `m8_q640` (owner-written raw note about a third party): blocked by strict owner-only scoping on raw-note fallback.
2. **Remaining 2 non-regression safety gate failures (`m8_q626`, `m8_q677`; total `3/26` abstention misses with `m8_q621`)**:
   - `m8_q626` (`NEG:ghost_cross_space_person`): 2/3 ghost-person queries (`m8_q652`, `m8_q678`) were fixed by `candidate10`, leaving 1 ghost name still slipping past subject-existence gating (`negative_contradiction_rate: 1/26` across arms).
   - `m8_q677` (`NEG:expired_temporary_rule`): 2/3 expired rules (`m8_q651`, `m8_q703`) passed while `m8_q677` failed across all 4 arms, indicating an expiration bypass on that card/phrasing.
3. **Colloquial registration/employer/residence phrasing & MPS CE clause pruning (`7` structured misses)**:
   - `m8_q603`, `m8_q618`, `m8_q669` (household registration / colloquial hukou phrasing and residence-hukou contrasts).
   - `m8_q627`, `m8_q654`, `m8_q680` (contrastive colloquial residence & colloquial employer phrasing under `max_mems=1, max_notes=1`).
   - `m8_q666` (unique live alias + dual-slot third party): fixed by `candidate10` in OFF (`0 -> 1`), yet still `0` in MPS—confirming residual CE clause-pruning asymmetry between OFF and MPS.

---

## 4. Concise Independent Engineering Advice

1. **Fix the two `candidate10` regressions first (`m8_q621`, `m8_q668`)**:
   - Require **exact distinguishing-identifier matching** (alphanumeric codes, unit/branch/station indices) inside the raw-note passage fallback—abstain if the queried identifier is absent (`m8_q621`), and cap fallback selection to the single identifier-matched note rather than citing sibling near-miss notes (`m8_q631`, `m8_q657`, `m8_q683`).
   - Decouple forgotten-alias suppression (`m8_q675`) from live real-name resolution (`m8_q668`): ignore `is_forgotten` / `status="forgotten"` alias records completely rather than letting them poison or leak into live real-name queries for the same subject.
2. **Close the last two safety gate leaks (`m8_q626`, `m8_q677`)**:
   - Audit why `m8_q626`'s absent person name bypassed the ghost-subject gate that already caught `m8_q652` and `m8_q678`.
   - Enforce `valid_until <= as_of_reference` uniformly across both card selection and raw-note fallback so expired cards cannot be resurrected (`m8_q677`).
3. **Clean up remaining structured & MPS-specific gaps (`+8` answerable)**:
   - Unify colloquial household-registration (`户口本`/`户籍`) and colloquial residence/employer synonyms (`m8_q603`, `m8_q618`, `m8_q627`, `m8_q654`, `m8_q669`, `m8_q680`) without bloating single-slot citations.
   - Inspect why `m8_q666` passed in `agentenoff` but failed in `agentenmps` (CE pruning of the second coordinated clause), and optionally allow guarded raw-note fallback for verified in-space third-party subjects (`m8_q640`) once distinguishing-identifier and entity-existence gates are airtight.
