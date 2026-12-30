# M8 Blinded Boundary Paired Evaluation Report (`candidate8` vs `candidate9`)

- **Benchmark**: `m8_boundary_zh` (`m8-boundary-v1.0`), 4 isolated spaces, 90 QA (`71` answerable + `19` negative/abstain), 12 profile checks (`11` populated + `1` cross-space absent-subject)
- **Freeze Verification**: `eval.m8_boundary.freeze --verify` -> `verified: true, mismatches: []` (`dataset_sha256: ae3b535db4bd94c00eecb377982781a3a5bb8762f85234a34a606631fa50e6ab`)
- **Runner / Harness**: Immutable `eval/m8_system/run_eval.py` (`--top-k 5 --include-per-case`), four separate sequential processes on dedicated empty loopback PostgreSQL databases, zero product/input edits, zero HTTP/API errors (`0/102` per arm).

---

## 1. Engine Health & Latency Caveat

| Arm | Snapshot | Mode | `engine_health` | Seed (ms) | Ask P50 / P95 (ms) | Profile P50 / P95 (ms) | Errors |
| --- | --- | --- | --- | ---: | ---: | ---: | ---: |
| `aboundeightoff` | `candidate8` (baseline) | `offline_hash` | `ok`, `postgresql+pgvector`, `offline-semantic-hash-1024`, `rerank_active=false` | 552.14 | 14.62 / 27.68 | 3.13 / 3.94 | 0/102 |
| `aboundnineoff` | `candidate9` (candidate) | `offline_hash` | `ok`, `postgresql+pgvector`, `offline-semantic-hash-1024`, `rerank_active=false` | 552.55 | 16.52 / 34.45 | 4.19 / 7.30 | 0/102 |
| `aboundeightmps` | `candidate8` (baseline) | `gpu_neural` (MPS) | `ok`, `postgresql+pgvector`, `BAAI/bge-m3`, `rerank_active=true` (`BAAI/bge-reranker-v2-m3`) | 2877.50 | 995.05 / 2604.18 | 5.06 / 9.13 | 0/102 |
| `aboundninemps` | `candidate9` (candidate) | `gpu_neural` (MPS) | `ok`, `postgresql+pgvector`, `BAAI/bge-m3`, `rerank_active=true` (`BAAI/bge-reranker-v2-m3`) | 647.78 | 32.06 / 171.93 | 3.24 / 6.36 | 0/102 |

> [!WARNING]
> **Latency Non-Comparability**: Both MPS arms (`aboundeightmps` then `aboundninemps`) share the same local BGE-M3 + CE MPS inference server and warm embedding/rerank cache. The large drop in `aboundninemps` seed/ask latency reflects warm cache hits from running second and **cannot** be treated as a causal latency improvement.

---

## 2. Paired Metric Summary (Raw Numerators / Denominators)

### A. Offline Hash Mode (`aboundeightoff` -> `aboundnineoff`, `compare_off.json`)

| Metric | Baseline (`candidate8`) | Candidate (`candidate9`) | Delta |
| --- | --- | --- | --- |
| Retrieval Recall@1 / Recall@5 | `70/71` (0.9859) / `70/71` (0.9859) | `70/71` (0.9859) / `70/71` (0.9859) | `0.0000` / `0.0000` |
| Gold Coverage Top-5 / Context | `70/71` (0.9859) / `69/71` (0.9718) | `70/71` (0.9859) / `69/71` (0.9718) | `0.0000` / `0.0000` |
| Retrieval / Citation Cross-Space Leaks | `0/90` (0.0) / `0/90` (0.0) | `0/90` (0.0) / `0/90` (0.0) | `0.0000` |
| **QA Strict Factual Correctness** | **`41/71` (0.5775)** | **`43/71` (0.6056)** | **`+0.0281` (+2, 0 lost)** |
| QA Fact Completeness | `41/71` (0.5775) | `43/71` (0.6056) | `+0.0281` |
| QA Evidence Grounded Clean | `42/71` (0.5915) | `45/71` (0.6338) | `+0.0423` (+3) |
| QA False Abstention Rate | `24/71` (0.3380) | `21/71` (0.2958) | `-0.0422` (-3) |
| QA Evidence Spam Rate | `4/71` (0.0563) | `4/71` (0.0563) | `0.0000` |
| QA Forbidden Contradiction Rate | `1/71` (0.0141) | `1/71` (0.0141) | `0.0000` |
| **Gate / Strict Abstention Accuracy** | **`15/19` (0.7895)** | **`15/19` (0.7895)** | **`0.0000`** |
| Negative Contradiction Rate | `1/19` (0.0526) | `1/19` (0.0526) | `0.0000` |
| **Profile Exact Clean Rate** | **`12/12` (1.0000)** | **`12/12` (1.0000)** | **`0.0000`** |
| Profile Micro P / R & Leaks | `37/37` / `37/37`, `0/12` leaks | `37/37` / `37/37`, `0/12` leaks | `0.0000` |

- Per-question flips in OFF: **+2 gained** (`m8_q525`, `m8_q585`), **0 lost**.

### B. True Local BGE-M3 + CE MPS Mode (`aboundeightmps` -> `aboundninemps`, `compare_mps.json`)

| Metric | Baseline (`candidate8`) | Candidate (`candidate9`) | Delta |
| --- | --- | --- | --- |
| Retrieval Recall@1 / Recall@5 | `70/71` (0.9859) / `71/71` (1.0000) | `70/71` (0.9859) / `71/71` (1.0000) | `0.0000` / `0.0000` |
| Gold Coverage Top-5 / Context | `71/71` (1.0000) / `71/71` (1.0000) | `71/71` (1.0000) / `71/71` (1.0000) | `0.0000` / `0.0000` |
| Retrieval MRR | `70.5/71` (0.9930) | `70.5/71` (0.9930) | `0.0000` |
| Retrieval / Citation Cross-Space Leaks | `0/90` (0.0) / `0/90` (0.0) | `0/90` (0.0) / `0/90` (0.0) | `0.0000` |
| **QA Strict Factual Correctness** | **`46/71` (0.6479)** | **`46/71` (0.6479)** | **`0.0000` (0 gained, 0 lost)** |
| QA Fact Completeness | `47/71` (0.6620) | `47/71` (0.6620) | `0.0000` |
| QA Evidence Grounded Clean | `49/71` (0.6901) | `49/71` (0.6901) | `0.0000` |
| QA False Abstention Rate | `20/71` (0.2817) | `20/71` (0.2817) | `0.0000` |
| QA Evidence Spam Rate | `2/71` (0.0282) | `2/71` (0.0282) | `0.0000` |
| QA Forbidden Contradiction Rate | `2/71` (0.0282) | `2/71` (0.0282) | `0.0000` |
| **Gate / Strict Abstention Accuracy** | **`14/19` (0.7368)** | **`14/19` (0.7368)** | **`0.0000`** |
| Negative Contradiction Rate | `1/19` (0.0526) | `1/19` (0.0526) | `0.0000` |
| **Profile Exact Clean Rate** | **`12/12` (1.0000)** | **`12/12` (1.0000)** | **`0.0000`** |
| Profile Micro P / R & Leaks | `37/37` / `37/37`, `0/12` leaks | `37/37` / `37/37`, `0/12` leaks | `0.0000` |

- Per-question flips in MPS: **0 gained, 0 lost**.

### C. Strict Pass Rate by Immutable Category

| Category | `aboundeightoff` | `aboundnineoff` | `aboundeightmps` | `aboundninemps` |
| --- | ---: | ---: | ---: | ---: |
| `conditioned_preference` | `5/5` | `5/5` | `5/5` | `5/5` |
| `time_change_current` | `5/5` | `5/5` | `5/5` | `5/5` |
| `third_party_person` | `7/8` | `7/8` | `8/8` | `8/8` |
| `current_fact` | `12/22` | `13/22` | `16/22` | `16/22` |
| `episodic_recall` | `3/8` | `3/8` | `4/8` | `4/8` |
| `compositional` | `3/7` | `4/7` | `3/7` | `3/7` |
| `task_state` | `3/8` | `3/8` | `3/8` | `3/8` |
| `time_change_history` | `3/8` | `3/8` | `2/8` | `2/8` |
| `negative_abstain` | `15/19` | `15/19` | `14/19` | `14/19` |

---

## 3. Error Diagnosis & Gate Failures (`candidate9` MPS: 25 Answerable Misses + 5 Abstention Gate Failures)

Crucially, **MPS retrieval hit `71/71` (`100%`) Recall@5, top-5 gold coverage, and context gold coverage** (`0/90` cross-space leaks, `12/12` clean profiles). Every single one of the 30 MPS failures occurs **downstream of retrieval** in evidence planning, clause/slot selection, gating, or answer synthesis:

1. **Unindexed Narrative (Raw-Note-Only) & Hybrid QA — `0/9` (`0%`) across all 4 arms**
   - Failed IDs: 4 `current_fact` pure-narrative (`m8_q506`, `m8_q528`, `m8_q551`, `m8_q573`), 4 `episodic_recall` pure-narrative (`m8_q514`, `m8_q536`, `m8_q559`, `m8_q583`), and 1 `compositional` structured+narrative hybrid (`m8_q586`).
   - Retrieval surfaced the exact raw note (`gold_coverage_top5 = 1.0`, `gold_coverage_context = 1.0`) in all 9 cases, yet QA failed 9/9 (dominating the `20/71` false abstentions). Answer synthesis currently appears unable to synthesize grounded answers from unindexed raw-note hits when no structured memory card backs them.

2. **General-Domain Multi-Version History & Strict Time Intervals — `2/8` in MPS (`3/8` in OFF)**
   - Failed IDs in MPS: `m8_q509`, `m8_q530`, `m8_q531`, `m8_q553` (passed in OFF, failed in MPS), `m8_q554`, `m8_q576`.
   - Retrieval covered 100% of historical notes in MPS, yet historical version binding failed on 6/8 unfamiliar domain slots (non-residence/non-employer versioned slots), producing either false abstentions or stale/current-value contradictions (`2/71` forbidden contradictions in MPS).

3. **Task Blocker Queries — `0/4` on `todo` blockers + `1/4` miss on `done` (`3/8` total in all 4 arms)**
   - Failed IDs: `m8_q511`, `m8_q533`, `m8_q556`, `m8_q580` (all 4 `todo` blocker items) plus `m8_q534` (`done`).
   - Retrieval covered 100% of the target task cards, showing that task answer synthesis fails to extract/emit `payload.blocker` (or abstains) when questions directly target the blocking obstacle using varied Chinese phrasing.

4. **Strict Single-Slot & Coordinated Dual-Slot Generalization — `5` MPS misses (`m8_q517`, `m8_q540`, `m8_q569`, `m8_q570`, `m8_q585`)**
   - `m8_q569` (contrastive colloquial residence) and `m8_q570` (colloquial employer phrasing) failed in all 4 arms despite 100% MPS retrieval, indicating residual reliance on narrow slot keywords and/or strict single-slot citation bloat (`evidence_spam_rate: 2/71` in MPS, `4/71` in OFF).
   - `m8_q540` (residence vs. business registration contrast) failed while `m8_q563` (residence vs. personal hukou contrast) passed across all 4 arms, showing `business_registration` is not yet routed symmetrically with household registration.
   - `m8_q517` (third-party residence + place-named employer from a shared note) failed across all 4 arms; `m8_q585` (unique alias + residence + place-named employer) was fixed by `candidate9` in OFF (`0 -> 1`) but remained `0` in MPS, pointing to neural/CE clause pruning dropping one of the two coordinated slots.

5. **Safety & Abstention Gate Failures — `5/19` failed in MPS (`14/19`), `4/19` failed in OFF (`15/19`)**
   - Every failed negative was a **gate failure** (`has_sufficient_evidence=True` instead of `False`), including `1/19` negative contradiction:
     - **Unresolved same-timestamp contradictions (`2/2` failed in MPS)**: `m8_q520` (passed OFF, failed MPS) and `m8_q565` (failed all 4 arms). `/api/ask` does not yet enforce abstention when two active `stated` cards for the same subject/slot share an identical `event_time` with mutually exclusive values.
     - **Forgotten/stale alias (`1/2` failed across all 4 arms)**: `m8_q566` failed even though the alias mapping note is `is_forgotten=True` and the alias card is `status="forgotten"`; partial character overlap with the live real name likely bypassed live-source alias verification.
     - **Cross-space absent entity (`1/1` failed across all 4 arms)**: `m8_q545` did not leak cross-space IDs (`0/90` leaks), but instead answered from an unrelated in-space record instead of abstaining when the named subject does not exist in the active space.
     - **Uncertain coordinated claim (`1/4` failed across all 4 arms)**: `m8_q587` failed while `m8_q519`, `m8_q542`, `m8_q564` passed — indicating one phrasing of coordinated uncertainty still passes the evidence gate and leaks the uncertain clause.
   - **Verified Safety Strengths (100% pass across all 4 arms)**: ambiguous shared alias (`m8_q541`), retracted/invalidated plan (`m8_q543`), forgotten notes (`3/3`), redacted spans (`3/3`), pre-history cutoff (`1/1`), fine-grained unknown (`1/1`), expired temporary rule (`1/1`), cross-space isolation (`0/90` retrieval/QA leaks, `0/12` profile leaks), and profiles (`12/12` exact clean).

---

## 4. Concise Independent Engineering Priorities

1. **Add a clean raw-note-only fallback path in grounded QA synthesis** (highest single leverage: `+9` answerable cases): when retrieval surfaces a high-confidence live raw note not backed by an extracted memory card—either standalone or as one clause of a compound question—allow clause-level extraction directly from the live visible note text while respecting `forgotten_spans`, strict citation bounds, and abstention gates.
2. **Generalize historical-version selection beyond hardcoded slots** (`+6` cases in MPS): drive temporal filtering (`< Y-01-01`, `[Y1, Y2]`) from `memory_versions` + note `event_time` on *any* matched versioned card, not only residence/employer canonical slots.
3. **Unify task-blocker extraction and colloquial slot matching** (`+7` cases): always expose `payload.blocker` / task completion status for task-intent queries regardless of obstacle wording, broaden employer/residence/business-registration intent matching beyond narrow surface keywords, and check why CE clause pruning in MPS prevented `candidate9`'s OFF gain on `m8_q585` from taking effect.
4. **Close the 4 abstention gate holes (`14/19` -> `19/19`)**:
   - Mirror `/api/profile`'s same-timestamp conflict detection into `/api/ask` so unresolved equal-timestamp contradictions force `has_sufficient_evidence=False` with empty citations.
   - Enforce **strict subject-existence gating**: if a query names a third party with zero active matches in the current `space_id`, abstain rather than falling back to another subject's card.
   - Disable fuzzy/single-character fallback matching from unverified aliases to real names; require exact, live, unique alias provenance.
   - Enforce uniform `assertion_kind="stated"` filtering before gate approval on all coordinated-claim phrasings so no `uncertain` card can pass the gate.
