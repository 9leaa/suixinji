# M8 Blinded Paired Consistency QA Report (`candidate7` vs `candidate8`)

> **Dataset**: `m8_consistency_paired_zh_v1` (`eval/m8_consistency/dataset_m8_consistency_zh.json`, SHA-256 `1b98baee16e3e55777d3ac369e1913ccfb8759654628dbd0e21a1fa01ab59084`, `96` questions = `48` fixed pairs, `12` profile checks, `4` isolated spaces). All five freeze manifests (`m8_system`, `m8_holdout`, `m8_final`, `m8_transfer`, `m8_consistency`) verified untouched (`0 mismatches`). Zero raw test texts, answers, or secrets included.

---

## 1. `engine_health` & Execution Summary

- **Offline pair** (`aconssevenoff.json` vs `aconseightoff.json` → `paired_consistency_off.json`, `pair_diag_off.json`):
  - Both arms: `status="ok"`, `backend="postgresql+pgvector"`, `distributed=false`, `embed_backend="offline_hash"`, `embed_model="offline-semantic-hash-1024"`, `rerank_active=false`, `rerank_model="none"`, errors `0/108`.
- **MPS neural pair** (`aconssevenmps.json` vs `aconseightmps.json` → `paired_consistency_mps.json`, `pair_diag_mps.json`):
  - Both arms: `status="ok"`, `backend="postgresql+pgvector"`, `distributed=false`, `embed_backend="gpu_neural"`, `embed_model="BAAI/bge-m3"`, `rerank_active=true`, `rerank_model="BAAI/bge-reranker-v2-m3"`, errors `0/108`.
- **Latency caveat**: Shared local MPS GPU & caches confound sequential timings (`aconssevenmps` cold: `seed=5552.71 ms`, `ask P50/P95=1376.64/4460.19 ms`; `aconseightmps` warm: `seed=526.47 ms`, `ask P50/P95=21.03/60.73 ms`). No causal latency claims.

---

## 2. Primary Metrics (Immutable `m8_system` Scorer, Raw Denominators)

| Metric | Off `cand7` | Off `cand8` | Delta (Off) | MPS `cand7` | MPS `cand8` | Delta (MPS) |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| Retrieval `Recall@1` | `75/78` (0.9615) | **`76/78` (0.9744)** | **+0.0129** | `78/78` (1.0000) | `78/78` (1.0000) | 0.0000 |
| Retrieval `Recall@5` | `76/78` (0.9744) | `76/78` (0.9744) | 0.0000 | `78/78` (1.0000) | `78/78` (1.0000) | 0.0000 |
| Gold Coverage (Top-5) | `76/78` (0.9744) | `76/78` (0.9744) | 0.0000 | `78/78` (1.0000) | `78/78` (1.0000) | 0.0000 |
| Gold Coverage (Context) | `76/78` (0.9744) | `76/78` (0.9744) | 0.0000 | `77/78` (0.9872) | `77/78` (0.9872) | 0.0000 |
| MRR | `75.25/78` (0.9647) | **`76/78` (0.9744)** | **+0.0097** | `78/78` (1.0000) | `78/78` (1.0000) | 0.0000 |
| Cross-Space Leaks (Ret / Cit) | `0/96` / `0/96` | `0/96` / `0/96` | 0.0000 | `0/96` / `0/96` | `0/96` / `0/96` | 0.0000 |
| **QA Strict Factual Correctness** | `73/78` (0.9359) | **`75/78` (0.9615)** | **+0.0256** | `73/78` (0.9359) | **`74/78` (0.9487)** | **+0.0128** |
| QA Forbidden Contradictions | `0/78` (0.0000) | `0/78` (0.0000) | 0.0000 | `0/78` (0.0000) | `0/78` (0.0000) | 0.0000 |
| QA Evidence Spam | `1/78` (0.0128) | **`0/78` (0.0000)** | **-0.0128** | `0/78` (0.0000) | `0/78` (0.0000) | 0.0000 |
| QA False Abstention | `3/78` (0.0385) | `3/78` (0.0385) | 0.0000 | `4/78` (0.0513) | `4/78` (0.0513) | 0.0000 |
| **Abstention Gate / Strict (Neg)** | `17/18` (0.9444) | **`18/18` (1.0000)** | **+0.0556** | `18/18` (1.0000) | **`18/18` (1.0000)** | 0.0000 |
| Negative Contradictions | `0/18` (0.0000) | `0/18` (0.0000) | 0.0000 | `0/18` (0.0000) | `0/18` (0.0000) | 0.0000 |
| Profile Micro P / R | `31/31` / `31/31` | `31/31` / `31/31` | 0.0000 | `31/31` / `31/31` | `31/31` / `31/31` | 0.0000 |
| Profile Macro P / R / Exact | `12/12` / `11/11` / `12/12` | `12/12` / `11/11` / `12/12` | 0.0000 | `12/12` / `11/11` / `12/12` | `12/12` / `11/11` / `12/12` | 0.0000 |
| Profile Leaks (Subj/Sp/Forb/Sum) | `0 / 0 / 0 / 0` | `0 / 0 / 0 / 0` | 0.0000 | `0 / 0 / 0 / 0` | `0 / 0 / 0 / 0` | 0.0000 |
| Runtime Errors (`ask` + `profile`) | `0/108` | `0/108` | 0.0000 | `0/108` | `0/108` | 0.0000 |

### Category QA Pass Breakdown (`cand7` → `cand8`)
- **8 of 9 categories hit 100% on MPS (`aconseightmps`)**: `compositional` (`8/9 → 9/9`), `conditioned_preference` (`10/10`), `current_fact` (`9/9`), `episodic_recall` (`4/4`), `negative_abstain` (`18/18`), `task_state` (`12/12`), `third_party_person` (`12/12`), `time_change_history` (`11/11`).
- **Sole non-100% MPS category**: `time_change_current` (`7/11` on MPS despite `11/11` retrieval; `9/11` on offline where `R@5 = 9/11`).
- **Offline gains**: `negative_abstain` `17/18 → 18/18` (`m8_q460`), `compositional` `7/9 → 8/9` (`m8_q464`, also eliminating `cand7`'s `1/78` evidence spam), `time_change_current` `8/11 → 9/11` (`m8_q446`); `0` regressions.

---

## 3. Separate 48-Pair Consistency Diagnostic (`eval.m8_consistency.pair_diagnostic`)

| Pair Diagnostic Slice | Total Pairs | Off `cand7` | Off `cand8` | MPS `cand7` | MPS `cand8` |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **Overall `pair_joint_pass_rate`** | 48 | `42/48` (0.8750) | **`45/48` (0.9375)** | `43/48` (0.8958) | **`44/48` (0.9167)** |
| **Overall `single_side_asymmetry_rate`** | 48 | `6/48` (0.1250) | **`3/48` (0.0625)** | `5/48` (0.1042) | **`4/48` (0.0833)** |
| `known_vs_unknown_granularity` | 14 | `13/14` | **`14/14` (1.0)** | `14/14` | **`14/14` (1.0)** |
| `temporal_current_vs_history` | 8 | `8/8` | **`8/8` (1.0)** | `8/8` | **`8/8` (1.0)** |
| `counterfactual_subject_swap` | 6 | `6/6` | **`6/6` (1.0)** | `6/6` | **`6/6` (1.0)** |
| `condition_default_vs_exception` | 5 | `5/5` | **`5/5` (1.0)** | `5/5` | **`5/5` (1.0)** |
| `mixed_clause_compositional_vs_atomic` | 5 | `3/5` | **`4/5` (0.8)** | `4/5` | **`5/5` (1.0)** |
| `true_vs_false_scalar` | 4 | `4/4` | **`4/4` (1.0)** | `4/4` | **`4/4` (1.0)** |
| `paraphrase_invariance` | 6 | `3/6` | **`4/6` (0.6667)** | `2/6` | `2/6` (0.3333) |

- Gained pairs (`cand7 → cand8`): Offline `+3` (`cp23`, `cp30`, `cp32`), `0` regressed; MPS `+1` (`cp32`), `0` regressed.

---

## 4. Gate Failure Diagnosis & Independent Engineering Advice

1. **Every single remaining MPS failure (`4/4` questions = `4/4` asymmetric `only_a` pairs) is colloquial residence paraphrase abstention (`cp01`, `cp12`, `cp23`, `cp34`)**:
   - All 4 formal residence prompts (`m8_q401`, `m8_q423`, `m8_q445`, `m8_q467`) pass on MPS, while all 4 colloquial paraphrases (`m8_q402`, `m8_q424`, `m8_q446`, `m8_q468`) falsely abstain—despite MPS achieving **`78/78` `Recall@1` (100%)** and **`78/78` `gold_coverage_top5` (100%)**.
   - Crucially, `m8_q446` (`cp23`) and `m8_q468` (`cp34`) **pass offline** (`rerank_active=False`) yet **falsely abstain on MPS** (`rerank_active=True`), while MPS `gold_coverage_context` sits at `77/78` (`98.72%`). This pinpoints a CE-threshold / `focus_attr` interaction on short colloquial paraphrases against terse residence card summaries, rather than a retrieval failure.
   - **Advice**: Inspect Stage-4/Stage-6 traces on colloquial residence paraphrases where Rank-1 is an active `semantic` (`predicate="residence"`) card. When the typed slot resolves to `residence` (or Rank-1 vector+CE agreement is clearly above the negative cluster and no finer-granularity/temporal conflict applies), calibrate CE gating against the card's structured slot rather than demanding literal surface overlap with colloquial verbs/nouns—while keeping `18/18` negative abstention intact.
2. **Offline-only residual (`3` misses: `m8_q402`, `m8_q424` offline-hash retrieval `R@5=0`, plus `m8_q442` `compositional`)**:
   - `m8_q442` (`cp21`) already passes on MPS (`9/9` compositional), confirming neural retrieval + CE resolves multi-clause recall; the two offline `R@5=0` misses are expected lexical-hash paraphrase limits.
3. **Readiness Assessment**: With `18/18` strict abstention, `14/14` known-vs-unknown granularity, `12/12` profiles, `12/12` tasks, `12/12` third parties, `11/11` histories, `10/10` conditioned preferences, `9/9` compositional, `9/9` current facts, `4/4` true/false scalar checks, `0` contradictions, `0` spam, and `0` leaks on MPS, closing the lone colloquial-paraphrase CE/slot abstention edge is the only remaining read-side barrier to near-ceiling generalization.
