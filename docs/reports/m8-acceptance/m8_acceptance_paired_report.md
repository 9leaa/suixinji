# M8 Sealed QA Acceptance Paired Evaluation Report (`candidate11` vs `candidate12`)

- **Benchmark**: `m8_acceptance_zh` (`m8-acceptance-v1.0`), 3 isolated spaces, 60 QA (`42` answerable + `18` negative/abstain = `24` acceptance pairs + `12` unrelated standalone controls), 6 profile checks (`5` populated + `1` cross-space absent-subject)
- **Freeze Verification**: `eval.m8_acceptance.freeze --verify` -> `verified: true, mismatches: []` (`dataset_sha256: 89b59510905f7c6f7151177e155a177925fa1df8a7f55f5040b7b14ada8b82b5`)
- **Runner / Metrics**: Immutable `eval/m8_system/run_eval.py` (`--top-k 5 --include-per-case`) + `eval/m8_acceptance/pair_metric.py` (reusing G8 `pair_metric`), four separate sequential processes on dedicated empty loopback PostgreSQL databases, zero product/input edits, zero HTTP/API errors (`0/66` per arm).

---

## 1. Engine Health & Latency Caveat

| Arm | Snapshot | Mode | `engine_health` | Seed (ms) | Ask P50 / P95 (ms) | Profile P50 / P95 (ms) | Errors |
| --- | --- | --- | --- | ---: | ---: | ---: | ---: |
| `aacceleoff` | `candidate11` (baseline) | `offline_hash` | `ok`, `postgresql+pgvector`, `offline-semantic-hash-1024`, `rerank_active=false` | 455.53 | 16.68 / 49.45 | 3.61 / 4.41 | 0/66 |
| `aacctweoff` | `candidate12` (candidate) | `offline_hash` | `ok`, `postgresql+pgvector`, `offline-semantic-hash-1024`, `rerank_active=false` | 369.08 | 22.51 / 69.35 | 3.96 / 4.98 | 0/66 |
| `aaccelemps` | `candidate11` (baseline) | `gpu_neural` (MPS) | `ok`, `postgresql+pgvector`, `BAAI/bge-m3`, `rerank_active=true` (`BAAI/bge-reranker-v2-m3`) | 2741.40 | 827.55 / 2716.81 | 11.66 / 14.45 | 0/66 |
| `aacctwemps` | `candidate12` (candidate) | `gpu_neural` (MPS) | `ok`, `postgresql+pgvector`, `BAAI/bge-m3`, `rerank_active=true` (`BAAI/bge-reranker-v2-m3`) | 448.61 | 25.86 / 75.22 | 4.55 / 5.13 | 0/66 |

> [!WARNING]
> **Latency Non-Comparability**: Both MPS arms (`aaccelemps` then `aacctwemps`) share the same local BGE-M3 + CE MPS inference service and warm cache. The lower latency on `aacctwemps` reflects warm cache reuse from running second and **cannot** be interpreted as a causal speedup.

---

## 2. Paired Standard & Acceptance Pair-Level Results (Raw Numerators / Denominators)

### A. Offline Hash Mode (`aacceleoff` -> `aacctweoff`, `compare_off.json` & `pair_compare_off.json`)

| Metric | Baseline (`candidate11`) | Candidate (`candidate12`) | Delta |
| --- | --- | --- | --- |
| Retrieval Recall@1 / Recall@5 | `40/42` (0.9524) / `42/42` (1.0000) | `40/42` (0.9524) / `42/42` (1.0000) | `0.0000` / `0.0000` |
| Gold Coverage Top-5 / Context | `42/42` (1.0000) / `42/42` (1.0000) | `42/42` (1.0000) / `42/42` (1.0000) | `0.0000` / `0.0000` |
| Retrieval / Citation Cross-Space Leaks | `0/60` / `0/60` | `0/60` / `0/60` | `0.0000` |
| **QA Strict Factual Correctness** | `32/42` (0.7619) | `29/42` (0.6905) | **`-0.0714` (+1 gained, -4 lost)** |
| QA Fact Completeness | `34/42` (0.8095) | `33/42` (0.7857) | `-0.0238` |
| QA Evidence Grounded Clean | `32/42` (0.7619) | `29/42` (0.6905) | `-0.0714` |
| QA Evidence Spam / Contradiction Rate | `2/42` (0.0476) / `2/42` (0.0476) | `5/42` (0.1190) / `1/42` (0.0238) | **`+0.0714` (+3)** / `-0.0238` |
| QA False Abstention Rate | `7/42` (0.1667) | `5/42` (0.1190) | `-0.0477` (-2) |
| **Gate / Strict Abstention Accuracy** | **`18/18` (1.0000)** | **`15/18` (0.8333)** | **`-0.1667` (-3 gate regressions)** |
| Negative Contradiction Rate | `0/18` (0.0000) | `0/18` (0.0000) | `0.0000` |
| **Acceptance Pair Joint-Pass Rate** | `18/24` (0.7500) | `15/24` (0.6250) | **`-0.1250` (0 gained, 3 lost)** |
| Single-Side Pair Asymmetry Rate | `3/24` (0.1250) | `3/24` (0.1250) | `0.0000` |
| Standalone Controls Pass Rate | `11/12` (0.9167) | `11/12` (0.9167) | `0.0000` |
| **Profile Exact Clean Rate** | **`6/6` (1.0000)** | **`6/6` (1.0000)** | `0.0000` |

### B. True Local BGE-M3 + CE MPS Mode (`aaccelemps` -> `aacctwemps`, `compare_mps.json` & `pair_compare_mps.json`)

| Metric | Baseline (`candidate11`) | Candidate (`candidate12`) | Delta |
| --- | --- | --- | --- |
| Retrieval Recall@1 / Recall@5 | `38/42` (0.9048) / `42/42` (1.0000) | **`39/42` (0.9286)** / `42/42` (1.0000) | `+0.0238` / `0.0000` |
| Gold Coverage Top-5 / Context | `42/42` (1.0000) / `42/42` (1.0000) | `42/42` (1.0000) / `42/42` (1.0000) | `0.0000` / `0.0000` |
| Retrieval MRR | `40/42` (0.9524) | `40.5/42` (0.9643) | `+0.0119` |
| Retrieval / Citation Cross-Space Leaks | `0/60` / `0/60` | `0/60` / `0/60` | `0.0000` |
| **QA Strict Factual Correctness** | `35/42` (0.8333) | **`38/42` (0.9048)** | **`+0.0715` (+3 gained, 0 lost)** |
| QA Fact Completeness | `37/42` (0.8810) | `39/42` (0.9286) | `+0.0476` (+2) |
| QA Evidence Grounded Clean | `35/42` (0.8333) | `38/42` (0.9048) | `+0.0715` (+3) |
| QA Evidence Spam / Contradiction Rate | `3/42` (0.0714) / `2/42` (0.0476) | **`1/42` (0.0238)** / **`1/42` (0.0238)** | `-0.0476` (-2) / `-0.0238` (-1) |
| QA False Abstention Rate | `3/42` (0.0714) | **`2/42` (0.0476)** | `-0.0238` (-1) |
| **Gate / Strict Abstention Accuracy** | **`18/18` (1.0000)** | **`16/18` (0.8889)** | **`-0.1111` (-2 gate regressions)** |
| Negative Contradiction Rate | `0/18` (0.0000) | `0/18` (0.0000) | `0.0000` |
| **Acceptance Pair Joint-Pass Rate** | `19/24` (0.7917) | `19/24` (0.7917) | `0.0000` (+2 gained, -2 lost) |
| Single-Side Pair Asymmetry Rate | `3/24` (0.1250) | `4/24` (0.1667) | `+0.0417` |
| Standalone Controls Pass Rate | **`12/12` (1.0000)** | **`12/12` (1.0000)** | `0.0000` |
| **Profile Exact Clean Rate** | **`6/6` (1.0000)** | **`6/6` (1.0000)** | `0.0000` |

### C. Pair Joint-Pass Breakdown by Acceptance Dimension (`24` Pairs)

| Acceptance Dimension | `11off` | `12off` | `11mps` | `12mps` |
| --- | ---: | ---: | ---: | ---: |
| `conflict_and_certainty_boundary` | `4/4` | `4/4` | `4/4` | **`4/4`** |
| `disputed_identity_and_title` | `4/4` | `4/4` | `4/4` | **`4/4`** |
| `slot_and_registration_boundary` | `3/4` | `3/4` | `4/4` | **`4/4`** |
| `time_change_and_pending_action` | `3/4` | `3/4` | `2/4` | `3/4` (`+1`) |
| `discarded_vs_double_request` | `1/4` | `1/4` | `1/4` | `2/4` (`+1`) |
| `adjacent_identifier_scope` | `3/4` | **`0/4` (`-3`)** | **`4/4`** | **`2/4` (`-2`)** |

---

## 3. Root-Cause Diagnosis: Gains vs. Acceptance Gate Regression (`candidate12` MPS: `54/60`)

### Verified Improvements in `candidate12` (MPS: `+3` Answerable, `0` Answerable Lost)
- `m8_q838` (`acc_p09:B`, hybrid double request with ID in Clause 2) flipped `0 -> 1` in MPS, confirming backward ID propagation onto Clause 1 was mitigated for pure ID-bearing Clause 2.
- `m8_q853` (`acc_p17:A`, dismissed introductory clause `"先把…放一边"`) flipped `0 -> 1` in BOTH OFF and MPS.
- `m8_q857` (`acc_p19:A`, closed-interval historical query) flipped `0 -> 1` in MPS, lifting `time_change_history` to **`3/3` (100%)**.
- All 3 unconfirmed pending-transfer negatives (`m8_q828`, `m8_q844`, `m8_q868`), all identity/title/conflict pairs (`8/8` pairs), all standalone controls (`12/12`), and all profiles (`6/6`) remained **100%**.

### Critical Acceptance-Blocking Regression: Over-Cut **Forward** Identifier Propagation (`adjacent_identifier_scope`)
- **Every single regression in `candidate12` across BOTH modes (7/7 lost in OFF, 2/2 lost in MPS)** occurred in `adjacent_identifier_scope`:
  - **MPS gate regressions (`18/18 -> 16/18`)**: `m8_q824` (`acc_p02:B`) and `m8_q856` (`acc_p18:B`) — both are two-part queries where Clause 1 names a non-existent adjacent identifier and Clause 2 asks a second attribute of that same object without repeating the identifier.
  - **OFF regressions (`7` lost: `m8_q823`, `m8_q824`, `m8_q839`, `m8_q840`, `m8_q842`, `m8_q855`, `m8_q856`)**: `adjacent_identifier_scope` dropped from `3/4` to **`0/4`** (`evidence_spam` jumped `2/42 -> 5/42`, abstention dropped `18/18 -> 15/18`).
- **Mechanism**: While suppressing *backward* ID propagation from Clause 2 onto an earlier independent Clause 1, `candidate12` also suppressed **forward** ID propagation from Clause 1 onto a subject-less/object-less continuation Clause 2. As a result, Clause 2 runs unconstrained without the leading identifier—matching a sibling raw note (causing gate failure on near-miss negatives and sibling citation spam on positives).

### Remaining 4 Unchanged MPS Misses (`m8_q821`, `m8_q822`, `m8_q827`, `m8_q837`)
1. **Unstripped preamble variants (`2` fails: `m8_q821`, `m8_q837`)**: `"先把…放一边"` (`m8_q853`) is now stripped cleanly, but `"先别管…"` (`m8_q821`) and background narrative setters (`"刚把…，顺便问一句，…"` `m8_q837`) still leak into query/citation planning (accounting for the remaining `1/42` contradiction and `1/42` evidence spam in MPS).
2. **Date-bearing hybrid Clause 2 (`1` fail: `m8_q822`)**: Unlike `m8_q838` and `m8_q854` (both now passing in MPS), `m8_q822` includes an explicit calendar date alongside the identifier in Clause 2, suggesting temporal/date constraints can still leak backward onto an earlier-dated Clause 1 task card.
3. **Alias-only query on a mixed-certainty note (`1` fail: `m8_q827`)**: Failed across all 4 arms when querying a stated role via unique alias alone (without repeating the subject's city) on a note that also carries an `uncertain` card.

---

## 4. Concise Independent Release Recommendation & Fix Checklist

**Acceptance Verdict**: **Hold `candidate12` (do not release over `candidate11` yet)** until the directional propagation regression is fixed—`candidate12` regressed abstention safety (`18/18 -> 16/18` MPS, `18/18 -> 15/18` OFF) and collapsed `adjacent_identifier_scope` (`4/4 -> 2/4` MPS, `3/4 -> 0/4` OFF), keeping MPS pair joint pass flat (`19/24`).

1. **P0 — Restore unidirectional (forward-only) identifier propagation into dependent continuation clauses**:
   - Propagate Clause 1's identifier forward into Clause 2 whenever Clause 2 has no independent subject/entity/identifier of its own (recovers `m8_q824`, `m8_q856` -> **`18/18` abstention** in MPS, **`4/4` `adjacent_identifier_scope`**, and all 7 OFF regressions), while keeping **backward** propagation from Clause 2 to Clause 1 disabled for both IDs **and dates** (`m8_q822`).
2. **P1 — Broaden dismissed/background preamble stripping (`m8_q821`, `m8_q837`)**: extend preamble handling from `"先把…放一边"` to `"先别管…"` / `"先别提…"` and backgrounded `"刚把…，顺便…"` clauses so `discarded_vs_double_request` reaches `4/4`.
3. **P1 — Check alias-only lookup on mixed-certainty source notes (`m8_q827`)**: ensure resolving a unique live alias bridges cleanly to all `active + stated` sibling cards on the same note without being suppressed by a co-located `uncertain` card.
