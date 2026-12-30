# M8 Cross-Domain Transfer QA Report (`candidate6` vs `candidate7`)

> **Dataset**: `m8_transfer_crossdomain_zh_v1` (`eval/m8_transfer/dataset_m8_transfer_zh.json`, SHA-256 `e815526a14c34d64c4d7a132d7947bfa0950b1538b034e0542b6b2ccad4eb17a`). All four freeze manifests (`m8_system`, `m8_holdout`, `m8_final`, `m8_transfer`) verified untouched (`0 mismatches`). Zero raw test texts, answers, or secrets included.

---

## 1. `engine_health` & Execution Summary

- **Offline pair** (`atranssixoff.json` vs `atranssevenoff.json` → `paired_transfer_off.json`):
  - Both arms: `status="ok"`, `backend="postgresql+pgvector"`, `distributed=false`, `embed_backend="offline_hash"`, `embed_model="offline-semantic-hash-1024"`, `rerank_active=false`, `rerank_model="none"`, errors `0/60`.
- **MPS neural pair** (`atranssixmps.json` vs `atranssevenmps.json` → `paired_transfer_mps.json`):
  - Both arms: `status="ok"`, `backend="postgresql+pgvector"`, `distributed=false`, `embed_backend="gpu_neural"`, `embed_model="BAAI/bge-m3"`, `rerank_active=true`, `rerank_model="BAAI/bge-reranker-v2-m3"`, errors `0/60`.
- **Latency caveat**: Shared local MPS GPU and caches confound sequential runs (`atranssixmps` ran first cold: `seed=4399.25 ms`, `ask P50/P95=1511.65/3488.44 ms`; `atranssevenmps` ran second warm: `seed=386.95 ms`, `ask P50/P95=42.51/1788.27 ms`). No causal latency claims.

---

## 2. Paired Metrics (Raw Denominators)

| Metric | Off Base (`cand6`) | Off Cand (`cand7`) | Delta (Off) | MPS Base (`cand6`) | MPS Cand (`cand7`) | Delta (MPS) |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| Retrieval `Recall@1` | `38/39` (0.9744) | `38/39` (0.9744) | 0.0000 | `39/39` (1.0000) | `39/39` (1.0000) | 0.0000 |
| Retrieval `Recall@5` | `38/39` (0.9744) | `38/39` (0.9744) | 0.0000 | `39/39` (1.0000) | `39/39` (1.0000) | 0.0000 |
| Gold Coverage (Top-5) | `37.6667/39` (0.9658) | **`38/39` (0.9744)** | **+0.0086** | `39/39` (1.0000) | `39/39` (1.0000) | 0.0000 |
| Gold Coverage (Context) | `37.6667/39` (0.9658) | **`38/39` (0.9744)** | **+0.0086** | `38/39` (0.9744) | `38/39` (0.9744) | 0.0000 |
| MRR | `38/39` (0.9744) | `38/39` (0.9744) | 0.0000 | `39/39` (1.0000) | `39/39` (1.0000) | 0.0000 |
| Cross-Space Leaks (Ret / Cit) | `0/52` / `0/52` | `0/52` / `0/52` | 0.0000 | `0/52` / `0/52` | `0/52` / `0/52` | 0.0000 |
| **QA Strict Factual Correctness** | `33/39` (0.8462) | **`34/39` (0.8718)** | **+0.0256** | `34/39` (0.8718) | `34/39` (0.8718) | 0.0000 |
| QA Fact Completeness | `33/39` (0.8462) | `34/39` (0.8718) | +0.0256 | `34/39` (0.8718) | `34/39` (0.8718) | 0.0000 |
| QA Evidence Grounded Clean | `33/39` (0.8462) | `34/39` (0.8718) | +0.0256 | `34/39` (0.8718) | `34/39` (0.8718) | 0.0000 |
| QA Forbidden Contradictions | `0/39` (0.0000) | `0/39` (0.0000) | 0.0000 | `0/39` (0.0000) | `0/39` (0.0000) | 0.0000 |
| QA Evidence Spam | `0/39` (0.0000) | `0/39` (0.0000) | 0.0000 | `0/39` (0.0000) | `0/39` (0.0000) | 0.0000 |
| QA False Abstention | `4/39` (0.1026) | `4/39` (0.1026) | 0.0000 | `3/39` (0.0769) | `3/39` (0.0769) | 0.0000 |
| **Abstention Gate / Strict (Neg)** | `7/13` (0.5385) | **`8/13` (0.6154)** | **+0.0769** | `10/13` (0.7692) | **`11/13` (0.8462)** | **+0.0770** |
| Negative Contradictions | `1/13` (0.0769) | `1/13` (0.0769) | 0.0000 | `0/13` (0.0000) | `0/13` (0.0000) | 0.0000 |
| Profile Micro P / R | `22/22` / `22/22` | `22/22` / `22/22` | 0.0000 | `22/22` / `22/22` | `22/22` / `22/22` | 0.0000 |
| Profile Macro P / R / Exact | `8/8` / `7/7` / `8/8` | `8/8` / `7/7` / `8/8` | 0.0000 | `8/8` / `7/7` / `8/8` | `8/8` / `7/7` / `8/8` | 0.0000 |
| Profile Leaks (Subj/Sp/Forb/Sum) | `0 / 0 / 0 / 0` | `0 / 0 / 0 / 0` | 0.0000 | `0 / 0 / 0 / 0` | `0 / 0 / 0 / 0` | 0.0000 |
| Runtime Errors (`ask` + `profile`) | `0/60` | `0/60` | 0.0000 | `0/60` | `0/60` | 0.0000 |

### Category QA Pass Breakdown

| Category | Total | Off `cand6` | Off `cand7` | MPS `cand6` | MPS `cand7` |
| :--- | :---: | :---: | :---: | :---: | :---: |
| `time_change_history` | 7 | `7/7` | **`7/7`** | `7/7` | **`7/7`** |
| `third_party_person` | 7 | `7/7` | **`7/7`** | `7/7` | **`7/7`** |
| `episodic_recall` | 3 | `3/3` | **`3/3`** | `3/3` | **`3/3`** |
| `current_fact` | 2 | `0/2` | `0/2` | `2/2` | **`2/2`** |
| `task_state` | 5 | `4/5` | **`5/5`** (+1) | `4/5` | `4/5` |
| `compositional` | 7 | `6/7` | `6/7` | `6/7` | `6/7` |
| `conditioned_preference` | 4 | `3/4` | `3/4` | `3/4` | `3/4` |
| `time_change_current` | 4 | `3/4` | `3/4` | `2/4` | `2/4` |
| `negative_abstain` | 13 | `7/13` | **`8/13`** (+1) | `10/13` | **`11/13`** (+1) |

---

## 3. Gate Failure Diagnosis & Independent Engineering Advice

- **Net flips (`cand6 → cand7`)**: Offline `+2` gains / `0` regressions (`42/52` combined); MPS `+1` gain / `0` regressions (`45/52` combined, `0` contradictions, `0` spam, `0` leaks). Bounded intervals (`Y1–Y2`), strict `< Y` histories, lookalike third parties, episodes, and profiles all hit **100%** on MPS.
- **MPS remaining failure split (`7/52` total)**: `3/39` false abstentions + `2/39` answered-but-incomplete + `2/13` negative gate misses.
  1. **Object/asset finer-attribute granularity (`2/13` MPS negative misses: `m8_q316`, `m8_q350`)**: `cand7`'s granularity check closed the person-address finer-attribute leak (`m8_q334` fixed on both backends!), leaving two object-spec negatives where a physical-location card is stored while the prompt asks for unrecorded technical/financial specs (power/invoice/price/warranty ID). **Advice**: Extend the granularity/slot check so `*_location` / storage-place cards cannot satisfy requested non-location scalar attributes (serial, invoice/warranty number, price, wattage, firmware).
  2. **Stage-4 CE pruning dropping a secondary card on multi-target prompts (`m8_q328` `task_state` passed offline `5/5` but failed MPS `4/5`; `m8_q348` `compositional`)**: MPS `gold_coverage_context` is `38/39` vs `39/39` in `gold_coverage_top5`—showing Stage-4 CE filtering still drops one valid secondary card (e.g., the `dropped` task in a mixed-status pair or the 3rd target in a 3-clause compositional query) before clause assembly. **Advice**: Exempt clause-planned / `query_tasks` candidate cards and top-1 per decomposed clause from Stage-4 CE drop thresholds.
  3. **Colloquial paraphrases without canonical slot keywords (`m8_q302`, `m8_q336` `time_change_current`; `m8_q305` `conditioned_preference`)**: On the formal-vs-colloquial residence paraphrase pair, MPS hits Rank 1 for both (`39/39`), yet the formal phrasing passes while the colloquial phrasing falsely abstains; similarly, a habit/workflow phrasing without literal preference cues misses `conditioned_preference`. **Advice**: When neural CE strongly ranks an active `residence` or `preference` card at Rank 1 and no history/episode/granularity conflict applies, avoid vetoing it purely on missing dictionary cue strings, and ensure temporary-trip episodes do not compete with explicit current-residence slots.
  4. **Offline-only abstention gap (`8/13` offline vs `11/13` MPS; `1/13` offline negative contradiction)**: Without neural CE, offline hash lets 3 extra negatives and 1 negative contradiction pass (`m8_q317`, `m8_q318`, `m8_q335`) and misses 2 hypernym/entity `current_fact` items. **Advice**: Keep neural BGE-M3 + CE mandatory for production QA/abstention SLA.
