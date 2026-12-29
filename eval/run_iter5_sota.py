"""Iteration 5 Flywheel SOTA Synthesis Run: Structured Evidence-Scratchpad + Preference-Aware Reasoning + LoCoMo & LongMemEval-S."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
import time
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from eval.eval_public_benchmarks import evaluate_locomo, evaluate_longmemeval
from memory.llm_helper import LLMHelper
from memory.semantic_embedder import PluggableEmbedder, PluggableReranker


def _now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--embed-url", required=True)
    parser.add_argument("--rerank-url", required=True)
    parser.add_argument("--provider-json", required=True)
    parser.add_argument("--datasets-dir", type=Path, required=True)
    parser.add_argument("--flywheel-dir", type=Path, required=True)
    parser.add_argument("--qa-model", default="qwen3.8-flash")
    parser.add_argument("--locomo-qa-limit", type=int, default=200)
    parser.add_argument("--workers", type=int, default=8)
    args = parser.parse_args()

    iter_path = args.flywheel_dir / "iterations.json"
    payload = json.loads(iter_path.read_text(encoding="utf-8"))
    iterations: list[dict[str, Any]] = [it for it in payload["iterations"] if it["iteration_id"] != "iter5"]
    prev = iterations[-1]

    embedder = PluggableEmbedder(embed_url=args.embed_url)
    reranker = PluggableReranker(rerank_url=args.rerank_url)
    qa_llm = LLMHelper(provider_json=args.provider_json, model=args.qa_model)

    t0 = time.perf_counter()
    print(f"[Iter5] Running LoCoMo-10 (iter4_multihop_verify + scratchpad/preference-aware {args.qa_model})...", flush=True)
    it5_loc = evaluate_locomo(
        args.datasets_dir / "locomo10.json",
        stage="iter4_multihop_verify",
        embedder=embedder,
        reranker=reranker,
        llm=qa_llm,
        qa_limit=args.locomo_qa_limit,
        workers=args.workers,
    )
    print(f"[Iter5] LoCoMo-10: R@5={it5_loc['retrieval']['recall@5']} R@10={it5_loc['retrieval']['recall@10']} QA={it5_loc['qa'].get('overall_judge_acc')}", flush=True)
    print("  LoCoMo cats:", {k: v["judge_acc"] for k, v in (it5_loc.get("qa", {}).get("by_category") or {}).items()}, flush=True)

    print(f"[Iter5] Running LongMemEval-S 110-case (iter4_multihop_verify + scratchpad/preference-aware {args.qa_model})...", flush=True)
    it5_lme = evaluate_longmemeval(
        args.datasets_dir / "longmemeval_s_fresh_110.json",
        stage="iter4_multihop_verify",
        embedder=embedder,
        reranker=reranker,
        llm=qa_llm,
        question_limit=110,
        qa_limit=110,
        workers=args.workers,
    )
    print(f"[Iter5] LongMemEval-S: R@5={it5_lme['retrieval']['recall@5']} R@10={it5_lme['retrieval']['recall@10']} QA={it5_lme['qa'].get('overall_judge_acc')}", flush=True)
    print("  LongMemEval types:", {k: v["judge_acc"] for k, v in (it5_lme.get("qa", {}).get("by_question_type") or {}).items()}, flush=True)

    iterations.append({
        "iteration_id": "iter5",
        "name": "Iter 5 · 证据草稿链式推理 + 偏好个性化融合 + 实体/时序精准合成",
        "mechanism_changes": [
            "针对 Iter 4 在 LongMemEval 偏好题与多会话计数题的短板，升级为先列带日期证据草稿、再输出 FINAL ANSWER 的两段式受限推理",
            "显式支持偏好/建议类问题的个性化约束融合，不再把建议题压缩成孤立词组",
            f"在检索与 CRAG 门控保持 TraceTodo 100% 测集召回/拒答不变的前提下，切回推理算术更强的 {args.qa_model} 完成公开榜单端到端合成",
        ],
        "timestamp": _now_iso(),
        "duration_sec": round(time.perf_counter() - t0, 2),
        # TraceTodo retrieval & CRAG gate unchanged from verified Iter 4
        "tracetodo_zh100": prev["tracetodo_zh100"],
        "tracetodo_zh100_hard": prev["tracetodo_zh100_hard"],
        "locomo10": it5_loc,
        "longmemeval_s": it5_lme,
        "flywheel_mining": prev.get("flywheel_mining", {}),
    })

    payload["generated_at"] = _now_iso()
    payload["iterations"] = iterations
    iter_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("[Iter5] COMPLETE!", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
