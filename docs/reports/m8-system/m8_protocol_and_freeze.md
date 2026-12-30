# M8 Whole-Pipeline Blind Benchmark — Protocol, Risk Audit & Freeze Record

> **Phase A Status**: Frozen & offline-validated (`m8_system_protocol_v1`). Zero live DB, network, HTTP, or model executions performed. All case texts, fixture contents, and gold answers remain private until after the paired baseline-vs-candidate run.

---

## 1. Brief Whole-Pipeline Risk Audit (Beyond Extraction)

1. **Subject Binding & Lookalike Names** (`memory/grounded_answers.py`, `memory/pg_hybrid_retrieval.py`): `named_subjects()` only scans subjects already inside `mem_hits`. When a queried third party misses initial recall (or only exists in another space), subject filtering can silently stay empty; if only a shorter-name prefix person hits, substring matching risks binding to the wrong person.
2. **Narrow Attribute Routing & Single-Part Truncation** (`memory/grounded_answers.py`): `_ATTRIBUTES` only models `residence` and `workplace`; other mutable facts lack slot reconciliation in `profile_assertions()`. `compose_answer()` also caps single-clause answers at 1 part, which can truncate compositional or multi-condition replies.
3. **History Cue Dependence & Offline Recall Gap** (`memory/pg_hybrid_retrieval.py`, `memory/fts_tokenizer.py`): `detect_query_mode()` relies on fixed history cues/years and only fetches history for `accepted_mems[:4]`. Offline `SemanticHashEmbedder` covers 9 fixed clusters, and without a reranker `abstain_rerank_threshold` is bypassed.
4. **Profile Filtering & Import-Time Env Coupling** (`memory/pg_hybrid_retrieval.py`, `apps/merged_eval_api.py`): `profile()` filters both SQL `memories.subject` and Python `payload.subject`, so alias/field drift hurts recall while expired/uncertain/forgotten cards must stay excluded. `apps/merged_eval_api.py` initializes DB/embedder singletons at import time, so the harness strictly scrubs inherited env vars and enforces loopback-only config before import.
5. **Distributed Read-After-Write Lag** (`memory/distributed_write.py`): Async vector backfill (`write_embed`) and non-shared `_TRACE_LOG` are tracked separately in Phase B write lifecycle.

---

## 2. Frozen Benchmark Scope (Blind Summary — No Case Text)

- **Dataset**: `eval/m8_system/dataset_m8_system_zh.json` (`m8_system_holdout_zh_v1`, 100% synthetic Chinese, zero PII/real data, strictly opaque IDs `m8_sp_01..03`, `m8_sXX_nXXX`, `m8_sXX_mXXX`, `m8_q001..052`, `m8_p01..08`).
- **Isolated Spaces**: **3** (`m8_sp_01`, `m8_sp_02`, `m8_sp_03`) — **56** raw notes (incl. forgotten note & redacted span), **50** memories (incl. uncertain, expired, invalidated distractors), **13** `memory_versions` (incl. historical backfill).
- **Questions**: **52** total (**42** answerable + **10** negative/abstain): `current_fact` (4), `time_change_current` (5), `time_change_history` (7), `conditioned_preference` (6), `third_party_person` (7), `task_state` (6), `episodic_recall` (3), `compositional` (4), `negative_abstain` (10).
- **Profile Checks**: **8** total across all 3 spaces (self + third parties + lookalike name pairs + cross-space mirror + absent cross-space subject).

---

## 3. Scoring Protocol & Anti-Gaming Invariants

- **Endpoints**: Seed via `PostgresMergedMemoryEngine.load_space_fixture`; query via `apps.merged_eval_api` FastAPI `TestClient` on `GET /api/ask?space_id=&q=&top_k=5` and `GET /api/profile?space_id=&subject=`.
- **Retrieval**: `Recall@1`, `Recall@5`, `gold_coverage_top5` / `gold_coverage_context`, `MRR`, `cross_space_leak_cases` (deduplicated, strictly capped to `top_k=5`).
- **Grounded QA**: `strict_factual_correctness` requires non-abstention + all `required_fact_groups` + zero `forbidden_contradictions` + all `evidence_groups` cited in `answer_citations` + zero `evidence_spam` (caps duplicates, excess extra IDs, and requires citation precision >= 0.5) + zero cross-space/invalid/forgotten IDs.
- **Abstention**: Reports `gate_abstention_accuracy` (`has_sufficient_evidence == False`), `strict_abstention_accuracy` (gate + zero citations + zero forbidden leaks), and `false_abstention_rate` on answerables.
- **Profiles**: Micro/macro precision & recall, `exact_clean_rate`, `subject_leak_items`, `cross_space_leak_items`, `forbidden_card_leak_items`, `summary_leak_cases`.
- **Capability Absence & Denominators**: Missing `answer`/`answer_citations` or HTTP 404/405/501 on `/api/profile` is recorded as `status: "unavailable"` (never counted as wrong or runtime error). Every ratio reports raw `numerator`, `denominator`, and `unavailable_count`. Latency uses nearest-rank P50/P95 (ms).

---

## 4. Freeze Verification & Runbook (Execute Only After GO)

- **Offline Validation**: `PYTHONPATH=. ../server/.venv/bin/pytest -q eval/m8_system/test_scorer_adversarial.py eval/m8_system/test_dataset_and_runner.py` → **9 passed, 0 failed**.
- **Hash Verify**: `PYTHONPATH=. ../server/.venv/bin/python -m eval.m8_system.freeze --verify` → `verified: true` (21 files; full manifest in `docs/reports/m8-system/m8_freeze_manifest.json`).
- **Key SHA-256 Fingerprints**:
  - `eval/m8_system/dataset_m8_system_zh.json`: `9f97e19478284c0531278a0e4b406310b2ddc4feeb119e527df7d275da05522b`
  - `eval/m8_system/scorer.py`: `6a766390ac8a64e324163be7e46e0c6934dc83a5635bb57aa79deed64baa0194`
  - `eval/m8_system/scorer_qa.py`: `f1ac184007973cc920600f7483a1243dc6e5e8f7ed2a518ad4ad2cf43539c23a`
  - `eval/m8_system/scorer_profile.py`: `000cf64983e73ebd287a906c1ec9a4515c941199be49c3e0f80282d395539564`
  - `eval/m8_system/scorer_retrieval.py`: `c5e4d03e0bcda0143ba26b246741fa3b2357a3ba01722889534cb15db5f5d5f5`
  - `eval/m8_system/run_eval.py`: `15e7d441e2bd25aabff33566fab755b071b211f2cf52660f033fa72889b6abf0`
  - `eval/m8_system/env_guard.py`: `d9a43fa4219be85cb1a1e7072026574b524bffd272cd774aae33ee2d81cd0457`
- **CLI Commands (on GO, with explicit loopback `--test-env-file PATH`)**:
  ```bash
  # 1) Offline integrity check (no DB/HTTP)
  PYTHONPATH=. ../server/.venv/bin/python eval/m8_system/run_eval.py --validate-only

  # 2) Baseline / Candidate live TestClient run (on GO only)
  PYTHONPATH=. ../server/.venv/bin/python eval/m8_system/run_eval.py \
    --arm baseline --test-env-file /PATH/TO/LOOPBACK_TEST.env \
    --output docs/reports/m8-system/baseline_results.json

  PYTHONPATH=. ../server/.venv/bin/python eval/m8_system/run_eval.py \
    --arm candidate --test-env-file /PATH/TO/LOOPBACK_TEST.env \
    --output docs/reports/m8-system/candidate_results.json

  # 3) Paired diff (offline, redacted)
  PYTHONPATH=. ../server/.venv/bin/python eval/m8_system/run_eval.py \
    --compare docs/reports/m8-system/baseline_results.json \
              docs/reports/m8-system/candidate_results.json \
    --output docs/reports/m8-system/paired_diff.json
  ```
