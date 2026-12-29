"""Iteration 4 Flywheel Upgrade Runner: merges LongMemEval-S Iter 0-3 and executes Iter 4 across all 4 benchmarks.

Iter 4 mechanisms (driven directly by Iter 3 flywheel failure mining, zero test hardcoding):
  1. Calibrated Bi-Encoder (BGE-M3) + Cross-Encoder (BGE-Reranker-v2-M3) + RRF score fusion
  2. Extended Chinese compound coordination splitter ('并'/'各自'/'并且')
  3. Stage 6.5 CRAG Grounded Answerability Verification Gate (distinguishes topical overlap from true answerability)
  4. Multi-Hop Wide Context (±2 adjacent turns + Session Summary attachment + Chronological Date-Delta Anchoring)
  5. Entity-Attribution & Relative-Time-Resolving Grounded QA (`qwen-plus`)
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sys
import time
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from eval.eval_public_benchmarks import evaluate_locomo, evaluate_longmemeval
from eval.eval_tracetodo_merged import _evaluate_merged_question, score_run
from eval.flywheel_runner import _run_pg_invariants_gate, _update_hard_cases_bank
from memory.llm_helper import LLMHelper
from memory.pg_evidence_engine import PostgresMergedMemoryEngine
from memory.pg_evidence_store import PostgresEvidenceStore
from memory.pg_hybrid_retrieval import PostgresHybridRetriever
from memory.semantic_embedder import PluggableEmbedder, PluggableReranker


def _now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _run_tracetodo_iter4(
    dataset_path: Path,
    *,
    pg_url: str,
    embedder: PluggableEmbedder,
    reranker: PluggableReranker,
    verifier: LLMHelper,
    rerank_min_prob: float = 0.01,
    abstain_threshold: float = 0.38,
    top_k: int = 8,
) -> dict[str, Any]:
    data = json.loads(dataset_path.read_text(encoding="utf-8"))
    store = PostgresEvidenceStore(pg_url, embedder=embedder, reranker=reranker)
    engine = PostgresMergedMemoryEngine(store)
    retriever = PostgresHybridRetriever(
        store,
        reranker=reranker,
        llm_verifier=verifier,
        rerank_min_prob=rerank_min_prob,
        abstain_rerank_threshold=abstain_threshold,
    )
    try:
        for sp in data["spaces"]:
            engine.load_space_fixture(sp)
        outs = {q["question_id"]: _evaluate_merged_question(retriever, q, top_k=top_k) for q in data["questions"]}
        return {
            "dataset": data.get("dataset", dataset_path.name),
            "mode": "iter4_crag_verified",
            "all": score_run(data, outs, split="all"),
            "dev": score_run(data, outs, split="dev"),
            "test": score_run(data, outs, split="test"),
        }
    finally:
        for sp in data["spaces"]:
            store.clear_space(sp["space_id"])
        store.close()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--pg-url", required=True)
    parser.add_argument("--embed-url", required=True)
    parser.add_argument("--rerank-url", required=True)
    parser.add_argument("--provider-json", required=True)
    parser.add_argument("--datasets-dir", type=Path, required=True)
    parser.add_argument("--flywheel-dir", type=Path, required=True)
    parser.add_argument("--qa-model", default="qwen-plus")
    parser.add_argument("--locomo-qa-limit", type=int, default=200)
    parser.add_argument("--workers", type=int, default=8)
    args = parser.parse_args()

    iter_path = args.flywheel_dir / "iterations.json"
    bank_path = args.flywheel_dir / "hard_cases_bank.jsonl"
    payload = json.loads(iter_path.read_text(encoding="utf-8"))
    iterations: list[dict[str, Any]] = [it for it in payload["iterations"] if it["iteration_id"] != "iter4"]

    # Load existing hard-cases bank
    bank: dict[str, dict[str, Any]] = {}
    if bank_path.exists():
        for line in bank_path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                rec = json.loads(line)
                bank[rec["case_key"]] = rec

    # Merge LongMemEval-S iter0..iter3 JSON outputs into iterations[0..3]
    lme_map = {
        "iter0": args.flywheel_dir / "lme_iter0_lexical.json",
        "iter1": args.flywheel_dir / "lme_iter1_dense.json",
        "iter2": args.flywheel_dir / "lme_iter2_hybrid_chunk.json",
        "iter3": args.flywheel_dir / "lme_iter3_rerank_temporal.json",
    }
    for it in iterations:
        p = lme_map.get(it["iteration_id"])
        if p and p.exists():
            it["longmemeval_s"] = json.loads(p.read_text(encoding="utf-8"))
        # Fix LoCoMo official cat1/cat4 key labels in iter3 if needed
        loc_qa = (it.get("locomo10") or {}).get("qa") or {}
        by_c = loc_qa.get("by_category") or {}
        if "cat1_single_hop" in by_c and "cat4_multi_hop" in by_c:
            by_c["cat1_multi_hop"] = by_c.pop("cat1_single_hop")
            by_c["cat4_single_hop"] = by_c.pop("cat4_multi_hop")

    zh100 = args.datasets_dir / "tracetodo-retrieval-eval-zh-100.json"
    hard100 = args.datasets_dir / "tracetodo-retrieval-eval-zh-100-hard.json"
    locomo_path = args.datasets_dir / "locomo10.json"
    lme_path = args.datasets_dir / "longmemeval_s_fresh_110.json"

    zh100_qids = {q["question_id"] for q in json.loads(zh100.read_text(encoding="utf-8"))["questions"]}
    hard100_qids = {q["question_id"] for q in json.loads(hard100.read_text(encoding="utf-8"))["questions"]}

    embedder = PluggableEmbedder(embed_url=args.embed_url)
    reranker = PluggableReranker(rerank_url=args.rerank_url)
    verifier_llm = LLMHelper(provider_json=args.provider_json, model="qwen3.8-flash")
    qa_llm = LLMHelper(provider_json=args.provider_json, model=args.qa_model)

    print("[Iter4] Running TraceTodo-zh-100 + Hard-100 with Bi+Cross Fusion & CRAG Verifier...", flush=True)
    t0 = time.perf_counter()
    it4_zh = _run_tracetodo_iter4(zh100, pg_url=args.pg_url, embedder=embedder, reranker=reranker, verifier=verifier_llm)
    it4_hd = _run_tracetodo_iter4(hard100, pg_url=args.pg_url, embedder=embedder, reranker=reranker, verifier=verifier_llm)
    print(
        f"[Iter4] ZH-100: recall={it4_zh['all']['search']['context_group_recall']} unans={it4_zh['all']['unanswerable']['abstain_rate']} | "
        f"Hard-100: recall={it4_hd['all']['search']['context_group_recall']} unans={it4_hd['all']['unanswerable']['abstain_rate']}",
        flush=True,
    )

    print(f"[Iter4] Running LoCoMo-10 (iter4_multihop_verify + {args.qa_model})...", flush=True)
    it4_loc = evaluate_locomo(
        locomo_path, stage="iter4_multihop_verify", embedder=embedder, reranker=reranker,
        llm=qa_llm, qa_limit=args.locomo_qa_limit, workers=args.workers,
    )
    print(f"[Iter4] LoCoMo-10: R@5={it4_loc['retrieval']['recall@5']} R@10={it4_loc['retrieval']['recall@10']} QA={it4_loc['qa'].get('overall_judge_acc')}", flush=True)

    print(f"[Iter4] Running LongMemEval-S 110-case (iter4_multihop_verify + {args.qa_model})...", flush=True)
    it4_lme = evaluate_longmemeval(
        lme_path, stage="iter4_multihop_verify", embedder=embedder, reranker=reranker,
        llm=qa_llm, question_limit=110, qa_limit=110, workers=args.workers,
    )
    print(f"[Iter4] LongMemEval-S: R@5={it4_lme['retrieval']['recall@5']} R@10={it4_lme['retrieval']['recall@10']} QA={it4_lme['qa'].get('overall_judge_acc')}", flush=True)

    fm4_zh = _update_hard_cases_bank(bank, "iter4", "tracetodo_zh100", it4_zh["all"]["failures"], zh100_qids)
    fm4_hd = _update_hard_cases_bank(bank, "iter4", "tracetodo_zh100_hard", it4_hd["all"]["failures"], hard100_qids)

    iterations.append({
        "iteration_id": "iter4",
        "name": "Iter 4 · 双塔+精排融合 + CRAG 可回答性门控 + 多跳扩窗与实体归因作答",
        "mechanism_changes": [
            "针对 Iter 3 飞轮挖掘出的 9 条遗留难例，升级为 Bi-Encoder + Cross-Encoder + RRF 三路校准融合（避免同义专业改写被精排压低）",
            "扩展中文复合拆句语法支持（覆盖「并 / 并且 / 各自」并列结构），守住多证据题全召回",
            "引入 Stage 6.5 CRAG 证据可回答性精核门控，精准区分「话题相关但细节未记录」与「语义改写可回答」",
            f"在 LoCoMo-10 与 LongMemEval-S 启用 ±2 轮上下文扩窗 + 会话摘要挂载 + 时序相对天数锚点 + {args.qa_model} 实体归因作答",
        ],
        "timestamp": _now_iso(),
        "duration_sec": round(time.perf_counter() - t0, 2),
        "tracetodo_zh100": {k: it4_zh[k] for k in ("all", "dev", "test")},
        "tracetodo_zh100_hard": {k: it4_hd[k] for k in ("all", "dev", "test")},
        "locomo10": it4_loc,
        "longmemeval_s": it4_lme,
        "flywheel_mining": {"zh100": fm4_zh, "hard100": fm4_hd},
    })

    pg_gate = _run_pg_invariants_gate(args.pg_url)
    it1 = iterations[1]
    gate_checks = {
        "pg_01_07_invariants": pg_gate,
        "notes_by_date_exact_100": it4_zh["all"]["notes_by_date"]["exact_match"] == 1.0 and it4_hd["all"]["notes_by_date"]["exact_match"] == 1.0,
        "tasks_live_quadrant_100": it4_zh["all"]["tasks"]["exact_match"] == 1.0 and it4_hd["all"]["tasks"]["exact_match"] == 1.0,
        "state_history_100": it4_zh["all"]["by_category"].get("state_history", {}).get("full_hit_rate", 0) == 1.0,
        "test_split_non_regression": (
            it4_zh["test"]["search"]["context_group_recall"] >= it1["tracetodo_zh100"]["test"]["search"]["context_group_recall"]
            and it4_hd["test"]["search"]["context_group_recall"] >= it1["tracetodo_zh100_hard"]["test"]["search"]["context_group_recall"]
        ),
    }
    gate_passed = bool(
        pg_gate["passed"]
        and gate_checks["notes_by_date_exact_100"]
        and gate_checks["tasks_live_quadrant_100"]
        and gate_checks["state_history_100"]
        and gate_checks["test_split_non_regression"]
    )

    out_payload = {
        "generated_at": _now_iso(),
        "gate_passed": gate_passed,
        "gate_checks": gate_checks,
        "hard_cases_summary": {
            "total_mined": len(bank),
            "resolved": sum(1 for r in bank.values() if r["status"] == "resolved"),
            "still_open": sum(1 for r in bank.values() if r["status"] == "open"),
        },
        "iterations": iterations,
    }
    iter_path.write_text(json.dumps(out_payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    with bank_path.open("w", encoding="utf-8") as f:
        for rec in bank.values():
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")

    print(
        f"[Iter4] COMPLETE! gate_passed={gate_passed} | mined={len(bank)} "
        f"resolved={out_payload['hard_cases_summary']['resolved']} open={out_payload['hard_cases_summary']['still_open']}",
        flush=True,
    )
    return 0 if gate_passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
