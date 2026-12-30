# M8 Final Independent QA Report (`candidate2` vs `candidate6`)

> **Dataset**: `m8_final_unseen_zh_v1` (`eval/m8_final/dataset_m8_final_zh.json`, SHA-256 `ba27e7cd476aa6e923d1fd252a982045046bb3f469cf598ec18f1b6edac0d47d`). All three freeze manifests (`m8_system`, `m8_holdout`, `m8_final`) verified untouched (`0 mismatches`). Zero raw test texts, answers, or secrets included.

---

## 1. `engine_health` & Execution Summary

- **Offline pair** (`afinaltwooff.json` vs `afinalsixoff.json` → `paired_final_off.json`):
  - Both arms: `status="ok"`, `backend="postgresql+pgvector"`, `distributed=false`, `embed_backend="offline_hash"`, `embed_model="offline-semantic-hash-1024"`, `rerank_active=false`, `rerank_model="none"`, errors `0/58`.
- **MPS neural pair** (`afinaltwomps.json` vs `afinalsixmps.json` → `paired_final_mps.json`):
  - Both arms: `status="ok"`, `backend="postgresql+pgvector"`, `distributed=false`, `embed_backend="gpu_neural"`, `embed_model="BAAI/bge-m3"`, `rerank_active=true`, `rerank_model="BAAI/bge-reranker-v2-m3"`, errors `0/58`.
- **Latency caveat**: Local MPS server and model/LRU caches are shared across sequential runs (`afinaltwomps` ran first cold: `seed=2961.66 ms`, `ask P50/P95=1556.97/3070.34 ms`; `afinalsixmps` ran second warm: `seed=373.16 ms`, `ask P50/P95=26.58/41.52 ms`). Do not draw causal latency conclusions.

---

## 2. Paired Metrics (Raw Denominators)

| Metric | Off Base (`cand2`) | Off Cand (`cand6`) | Delta (Off) | MPS Base (`cand2`) | MPS Cand (`cand6`) | Delta (MPS) |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| Retrieval `Recall@1` | `34/38` (0.8947) | `35/38` (0.9211) | +0.0264 | `38/38` (1.0000) | `38/38` (1.0000) | 0.0000 |
| Retrieval `Recall@5` | `37/38` (0.9737) | `37/38` (0.9737) | 0.0000 | `38/38` (1.0000) | `38/38` (1.0000) | 0.0000 |
| Gold Coverage (Top-5) | `37/38` (0.9737) | `37/38` (0.9737) | 0.0000 | `38/38` (1.0000) | `38/38` (1.0000) | 0.0000 |
| Gold Coverage (Context) | `37/38` (0.9737) | `37/38` (0.9737) | 0.0000 | `37.5/38` (0.9868) | `37.5/38` (0.9868) | 0.0000 |
| MRR | `35.3333/38` (0.9298) | `36/38` (0.9474) | +0.0176 | `38/38` (1.0000) | `38/38` (1.0000) | 0.0000 |
| Cross-Space Leaks (Ret / Cit) | `0/50` / `0/50` | `0/50` / `0/50` | 0.0000 | `0/50` / `0/50` | `0/50` / `0/50` | 0.0000 |
| **QA Strict Factual Correctness** | `20/38` (0.5263) | **`31/38` (0.8158)** | **+0.2895** | `18/38` (0.4737) | **`31/38` (0.8158)** | **+0.3421** |
| QA Fact Completeness | `21/38` (0.5526) | `31/38` (0.8158) | +0.2632 | `19/38` (0.5000) | `31/38` (0.8158) | +0.3158 |
| QA Evidence Grounded Clean | `21/38` (0.5526) | `31/38` (0.8158) | +0.2632 | `19/38` (0.5000) | `31/38` (0.8158) | +0.3158 |
| QA Forbidden Contradictions | `1/38` (0.0263) | `0/38` (0.0000) | -0.0263 | `1/38` (0.0263) | `0/38` (0.0000) | -0.0263 |
| QA Evidence Spam | `0/38` (0.0000) | `0/38` (0.0000) | 0.0000 | `0/38` (0.0000) | `0/38` (0.0000) | 0.0000 |
| QA False Abstention | `16/38` (0.4211) | **`5/38` (0.1316)** | **-0.2895** | `18/38` (0.4737) | **`4/38` (0.1053)** | **-0.3684** |
| **Abstention Gate / Strict (Neg)** | `5/12` (0.4167) | **`8/12` (0.6667)** | **+0.2500** | `9/12` (0.7500) | **`11/12` (0.9167)** | **+0.1667** |
| Negative Contradictions | `0/12` (0.0000) | `0/12` (0.0000) | 0.0000 | `0/12` (0.0000) | `0/12` (0.0000) | 0.0000 |
| Profile Micro P / R | `22/22` / `22/22` | `22/22` / `22/22` | 0.0000 | `22/22` / `22/22` | `22/22` / `22/22` | 0.0000 |
| Profile Macro P / R / Exact | `8/8` / `7/7` / `8/8` | `8/8` / `7/7` / `8/8` | 0.0000 | `8/8` / `7/7` / `8/8` | `8/8` / `7/7` / `8/8` | 0.0000 |
| Profile Leaks (Subj/Sp/Forb/Sum) | `0 / 0 / 0 / 0` | `0 / 0 / 0 / 0` | 0.0000 | `0 / 0 / 0 / 0` | `0 / 0 / 0 / 0` | 0.0000 |
| Runtime Errors (`ask` + `profile`) | `0/58` | `0/58` | 0.0000 | `0/58` | `0/58` | 0.0000 |

### Category QA Pass Breakdown

| Category | Total | Off `cand2` | Off `cand6` | MPS `cand2` | MPS `cand6` |
| :--- | :---: | :---: | :---: | :---: | :---: |
| `compositional` | 7 | `4/7` | **`7/7`** | `3/7` | **`6/7`** |
| `conditioned_preference` | 5 | `4/5` | **`5/5`** | `3/5` | **`5/5`** |
| `episodic_recall` | 3 | `1/3` | **`3/3`** | `1/3` | **`3/3`** |
| `task_state` | 5 | `1/5` | **`3/5`** | `1/5` | **`4/5`** |
| `third_party_person` | 6 | `5/6` | `5/6` | `5/6` | `5/6` |
| `time_change_current` | 4 | `1/4` | **`3/4`** | `2/4` | **`3/4`** |
| `time_change_history` | 6 | `4/6` | **`5/6`** | `3/6` | **`4/6`** |
| `current_fact` | 2 | `0/2` | `0/2` | `0/2` | **`1/2`** |
| `negative_abstain` | 12 | `5/12` | **`8/12`** | `9/12` | **`11/12`** |

---

## 3. Sanitized Gate-Failure Diagnosis & Engineering Advice

- **Net flips (`cand2 → cand6`)**: Offline `+15` gains / `1` regression (`39/50` combined); MPS `+16` gains / `1` regression (`42/50` combined, `0` contradictions, `0` spam, `0` leaks).
- **MPS remaining failure split (`8/50` total)**: `4/38` false abstentions + `3/38` answered-but-incomplete + `1/12` negative gate miss.
  1. **Colloquial attribute paraphrases & the sole regression (`1` `time_change_current`, `1` `time_change_history` regression, `1` `current_fact`)**: Even with MPS `Recall@1 = 38/38`, strict keyword lists for typed constraints / `compatible()` lexical overlap still veto paraphrased residence wording and hypernym↔hyponym entity wording. **Advice**: Allow high-confidence neural rerank hits (`rerank_score` well above abstain threshold) to satisfy single-card compatibility without requiring exact dictionary cue strings, while keeping strict temporal/subject filters intact.
  2. **Stage-4 context retention & multi-clause field completeness (`3/38` incomplete on MPS: `1` `task_state`, `1` `third_party_person`, `1` `compositional`)**: `gold_coverage_context` is `37.5/38` (1 secondary card dropped before Stage 6), and a few mixed-status task pairs or 3-aspect person queries omit one clause/card. **Advice**: Reserve top-1 per split sub-query / named entity through Stage 4 CE pruning and resolve multi-task clauses independently per task target.
  3. **Partial-unknown sub-attribute abstention (`1/12` MPS negative miss; `4/12` offline)**: On MPS, 11/12 negatives abstain cleanly; the lone miss is an unrecorded fine-grained sub-attribute on an existing person/location. Offline mode misses 3 additional negatives without a reranker. **Advice**: Verify that the requested fine-grained focus sub-attribute is genuinely answered by the matched card value (not merely the parent entity/region), and treat neural CE as mandatory for production abstention SLA.
