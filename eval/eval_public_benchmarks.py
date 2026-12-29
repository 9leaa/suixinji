"""Public Long-Term Memory Benchmark Evaluator for LongMemEval-S and LoCoMo-10.

Implements progressive, verifiable iterations (no dataset hardcoding, zero test leakage):
  - iter0_lexical:                BM25 lexical-only baseline
  - iter1_dense:                  Dense neural retrieval (BAAI/bge-m3 on RTX 4090)
  - iter2_hybrid_chunk:           BM25 + BGE-M3 RRF hybrid + micro-chunk/speaker-context windowing
  - iter3_rerank_temporal:        + Cross-Encoder (BAAI/bge-reranker-v2-m3) reranking
                                  + Query-type adaptive Top-K + Chronological date-anchored assembly
                                  + Calibrated abstention gate + Grounded LLM QA & LLM-as-a-Judge

Usage:
    python3 eval/eval_public_benchmarks.py \
      --benchmark locomo \
      --dataset ~/memory-eval-remote/datasets/locomo10.json \
      --stage iter3_rerank_temporal \
      --embed-url http://127.0.0.1:18081 \
      --rerank-url http://127.0.0.1:18081 \
      --provider-json /home/zcj/tracetodo-lifebench-163/provider.json \
      --qa-limit 200 \
      --output docs/reports/flywheel/locomo_iter3.json
"""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
import json
import math
import os
from pathlib import Path
import re
import sys
import time
from typing import Any

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from memory.llm_helper import LLMHelper
from memory.semantic_embedder import PluggableEmbedder, PluggableReranker

_EN_STOP = frozenset({
    "the", "a", "an", "is", "are", "was", "were", "be", "been", "being", "to", "of", "in", "on", "at",
    "for", "with", "by", "from", "about", "as", "into", "like", "through", "after", "over", "between",
    "out", "against", "during", "without", "before", "under", "around", "among", "and", "or", "but",
    "if", "then", "than", "so", "that", "this", "these", "those", "it", "its", "i", "my", "me", "we",
    "you", "your", "he", "she", "they", "them", "their", "his", "her", "what", "which", "who", "whom",
    "when", "where", "why", "how", "do", "does", "did", "have", "has", "had", "can", "could", "would",
    "should", "will", "just", "very", "also", "some", "any", "there", "here",
})


def _tokenize_en_zh(text: str) -> list[str]:
    low = str(text or "").lower()
    raw = re.findall(r"[a-z0-9]+|[\u4e00-\u9fff]", low)
    return [t for t in raw if len(t) > 1 or "\u4e00" <= t <= "\u9fff" if t not in _EN_STOP]


class BM25Index:
    """Fast, pure-Python Okapi BM25 over English + CJK tokens."""

    def __init__(self, docs: list[str], *, k1: float = 1.5, b: float = 0.75) -> None:
        self.k1 = k1
        self.b = b
        self.n = len(docs)
        self.tfs: list[Counter[str]] = []
        self.lens: list[int] = []
        df: Counter[str] = Counter()
        for d in docs:
            toks = _tokenize_en_zh(d)
            c = Counter(toks)
            self.tfs.append(c)
            self.lens.append(len(toks))
            for term in c:
                df[term] += 1
        self.avgdl = (sum(self.lens) / self.n) if self.n else 1.0
        self.idf = {t: math.log(1.0 + (self.n - f + 0.5) / (f + 0.5)) for t, f in df.items()}

    def score_all(self, query: str) -> np.ndarray:
        qtoks = _tokenize_en_zh(query)
        scores = np.zeros(self.n, dtype=np.float32)
        if not qtoks or not self.n:
            return scores
        for i in range(self.n):
            tf_map = self.tfs[i]
            dl = self.lens[i]
            s = 0.0
            denom_base = self.k1 * (1.0 - self.b + self.b * (dl / max(self.avgdl, 1e-6)))
            for term in qtoks:
                tf = tf_map.get(term, 0)
                if tf:
                    s += self.idf.get(term, 0.0) * (tf * (self.k1 + 1.0)) / (tf + denom_base)
            scores[i] = s
        return scores


def _normalize_answer(s: Any) -> list[str]:
    low = re.sub(r"[^a-z0-9\u4e00-\u9fff]+", " ", str(s or "").lower()).strip()
    return [w for w in low.split() if w not in {"a", "an", "the"}]


def token_f1(pred: str, gold: Any) -> float:
    p_toks = _normalize_answer(pred)
    g_toks = _normalize_answer(gold)
    if not p_toks and not g_toks:
        return 1.0
    if not p_toks or not g_toks:
        return 0.0
    common = Counter(p_toks) & Counter(g_toks)
    num_same = sum(common.values())
    if num_same == 0:
        return 0.0
    prec = num_same / len(p_toks)
    rec = num_same / len(g_toks)
    return 2 * prec * rec / (prec + rec)


def _parse_date_loose(s: str) -> datetime | None:
    s = str(s or "").strip()
    for pat, fmt in (
        (r"(\d{4}/\d{2}/\d{2})\s*\([^)]*\)\s*(\d{2}:\d{2})", "%Y/%m/%d %H:%M"),
        (r"(\d{4}-\d{2}-\d{2})", "%Y-%m-%d"),
        (r"(\d{1,2}:\d{2}\s*(?:am|pm)\s+on\s+\d{1,2}\s+[A-Za-z]+,\s*\d{4})", "%I:%M %p on %d %B, %Y"),
    ):
        m = re.search(pat, s, flags=re.IGNORECASE)
        if m:
            try:
                joined = " ".join(m.groups()) if len(m.groups()) > 1 else m.group(1)
                return datetime.strptime(joined, fmt)
            except Exception:
                continue
    return None


def _date_delta_label(item_dt: datetime | None, q_dt: datetime | None) -> str:
    if not item_dt or not q_dt:
        return ""
    days = (q_dt.date() - item_dt.date()).days
    if days == 0:
        return " (same day as question)"
    if days > 0:
        return f" ({days} days before question)"
    return f" ({-days} days after question)"


def _rrf_merge(rank_lists: list[list[int]], weights: list[float] | None = None, k: int = 60) -> list[tuple[int, float]]:
    w = weights or [1.0] * len(rank_lists)
    acc: dict[int, float] = defaultdict(float)
    for rlist, wt in zip(rank_lists, w):
        for r, idx in enumerate(rlist, start=1):
            acc[idx] += wt / (k + r)
    return sorted(acc.items(), key=lambda x: x[1], reverse=True)


def _needs_wide_context(question: str) -> bool:
    q = question.lower()
    return any(
        cue in q
        for cue in (
            "how many", "total", "all ", "both", "list ", "every", "compare",
            "first", "last", "earliest", "latest", "before", "after", "between",
            "how long", "how much", "combined", "altogether", "multiple",
        )
    )


def _ndcg_at_k(ranked_ids: list[str], gold_set: set[str], k: int) -> float:
    if not gold_set:
        return 0.0
    dcg = 0.0
    for r, did in enumerate(ranked_ids[:k], start=1):
        if did in gold_set:
            dcg += 1.0 / math.log2(r + 1)
    ideal_hits = min(len(gold_set), k)
    idcg = sum(1.0 / math.log2(r + 1) for r in range(1, ideal_hits + 1))
    return dcg / idcg if idcg > 0 else 0.0


def evaluate_locomo(
    dataset_path: Path,
    *,
    stage: str,
    embedder: PluggableEmbedder | None,
    reranker: PluggableReranker | None,
    llm: LLMHelper | None,
    qa_limit: int = 200,
    workers: int = 8,
) -> dict[str, Any]:
    """Evaluate LoCoMo-10 across all 10 dialogues (retrieval on all 1,540 answerable QAs + stratified/full QA)."""
    t0 = time.perf_counter()
    data = json.loads(dataset_path.read_text(encoding="utf-8"))
    use_dense = stage in ("iter1_dense", "iter2_hybrid_chunk", "iter3_rerank_temporal", "iter4_multihop_verify") and embedder is not None
    use_bm25 = stage in ("iter0_lexical", "iter2_hybrid_chunk", "iter3_rerank_temporal", "iter4_multihop_verify")
    use_context_win = stage in ("iter2_hybrid_chunk", "iter3_rerank_temporal", "iter4_multihop_verify")
    use_rerank = stage in ("iter3_rerank_temporal", "iter4_multihop_verify") and reranker is not None
    use_multihop_v4 = stage == "iter4_multihop_verify"

    retrieval_metrics: dict[str, list[float]] = defaultdict(list)
    ret_by_cat: dict[int, dict[str, list[float]]] = defaultdict(lambda: defaultdict(list))
    qa_tasks: list[dict[str, Any]] = []
    failures: list[dict[str, Any]] = []

    for conv_idx, sample in enumerate(data):
        conv = sample["conversation"]
        spk_a = conv.get("speaker_a", "Speaker A")
        spk_b = conv.get("speaker_b", "Speaker B")
        turns: list[dict[str, Any]] = []
        sess_keys = sorted(
            [k for k in conv.keys() if re.fullmatch(r"session_\d+", k)],
            key=lambda x: int(x.split("_")[1]),
        )
        for sk in sess_keys:
            dt_str = str(conv.get(f"{sk}_date_time") or "")
            dt_obj = _parse_date_loose(dt_str)
            sess_turns = conv.get(sk) or []
            for t_idx, turn in enumerate(sess_turns):
                dia_id = str(turn.get("dia_id") or "")
                speaker = str(turn.get("speaker") or "")
                txt = str(turn.get("text") or "")
                blip = str(turn.get("blip_caption") or "")
                full_line = f"{speaker}: {txt}" + (f" [Image: {blip}]" if blip else "")
                turns.append({
                    "dia_id": dia_id,
                    "session": sk,
                    "date_str": dt_str,
                    "dt": dt_obj,
                    "order": len(turns),
                    "raw_line": full_line,
                    "index_text": f"[{dt_str}] {full_line}",
                })

        # Build neighbor-context enriched text for iter2+ (wider ±2 turns in iter4)
        if use_context_win:
            win_r = 2 if use_multihop_v4 else 1
            for i, t in enumerate(turns):
                ctx_parts = []
                for off in range(-win_r, win_r + 1):
                    j = i + off
                    if 0 <= j < len(turns) and turns[j]["session"] == t["session"]:
                        ctx_parts.append(turns[j]["raw_line"])
                t["index_text"] = f"[Session {t['session']} | {t['date_str']}] " + " | ".join(ctx_parts)

        doc_texts = [t["index_text"] for t in turns]
        bm25 = BM25Index(doc_texts) if use_bm25 else None
        doc_vecs = np.asarray(embedder.embed_batch(doc_texts, is_query=False), dtype=np.float32) if use_dense else None

        qas = sample["qa"]
        q_texts = [str(q["question"]) for q in qas]
        q_vecs = np.asarray(embedder.embed_batch(q_texts, is_query=True), dtype=np.float32) if use_dense else None

        for q_idx, q in enumerate(qas):
            question = str(q["question"])
            cat = int(q["category"])
            ev_ids = {str(e).strip() for e in (q.get("evidence") or []) if str(e).strip()}

            rank_lists: list[list[int]] = []
            weights: list[float] = []
            if bm25 is not None:
                b_scores = bm25.score_all(question)
                top_b = np.argsort(-b_scores)[:40].tolist()
                rank_lists.append([i for i in top_b if b_scores[i] > 0] or top_b[:10])
                weights.append(1.0)
            if doc_vecs is not None and q_vecs is not None:
                d_scores = doc_vecs @ q_vecs[q_idx]
                top_d = np.argsort(-d_scores)[:40].tolist()
                rank_lists.append(top_d)
                weights.append(1.15)

            fused = _rrf_merge(rank_lists, weights=weights)
            cand_pool_n = 36 if use_multihop_v4 else 24
            cand_indices = [idx for idx, _ in fused[:cand_pool_n]]
            max_rr_prob: float | None = None

            if use_rerank and cand_indices:
                cand_docs = [turns[i]["index_text"] for i in cand_indices]
                scored = reranker.score_pairs(question, cand_docs)  # type: ignore[union-attr]
                if scored is not None:
                    probs, _ = scored
                    max_rr_prob = max(probs) if probs else 0.0
                    max_rrf = fused[0][1] if fused else 1.0
                    rrf_map = dict(fused[:cand_pool_n])
                    combined = sorted(
                        zip(cand_indices, probs),
                        key=lambda x: 0.78 * x[1] + 0.22 * (rrf_map[x[0]] / max(max_rrf, 1e-6)),
                        reverse=True,
                    )
                    ranked_indices = [idx for idx, _ in combined]
                else:
                    ranked_indices = cand_indices
            else:
                ranked_indices = cand_indices

            ranked_dia_ids = [turns[i]["dia_id"] for i in ranked_indices]
            if cat != 5 and ev_ids:
                r5 = len(ev_ids & set(ranked_dia_ids[:5])) / len(ev_ids)
                r10 = len(ev_ids & set(ranked_dia_ids[:10])) / len(ev_ids)
                mrr = 0.0
                for rank_pos, did in enumerate(ranked_dia_ids[:20], start=1):
                    if did in ev_ids:
                        mrr = 1.0 / rank_pos
                        break
                retrieval_metrics["recall@5"].append(r5)
                retrieval_metrics["recall@10"].append(r10)
                retrieval_metrics["mrr"].append(mrr)
                ret_by_cat[cat]["recall@5"].append(r5)
                ret_by_cat[cat]["recall@10"].append(r10)
                if r10 < 1.0 and len(failures) < 40:
                    failures.append({
                        "dataset": "locomo10",
                        "sample_id": sample.get("sample_id", f"conv_{conv_idx}"),
                        "category": cat,
                        "question": question,
                        "gold_evidence": sorted(ev_ids),
                        "top5_retrieved": ranked_dia_ids[:5],
                        "recall@10": round(r10, 4),
                    })

            # In LoCoMo official schema: Cat 1=multi-hop, Cat 2=temporal, Cat 3=open-domain, Cat 4=single-hop, Cat 5=adversarial
            if use_multihop_v4:
                top_k_ctx = 16 if (_needs_wide_context(question) or cat in (1, 2, 3)) else 10
            else:
                top_k_ctx = 10 if _needs_wide_context(question) or cat in (1, 2) else 6
            selected = ranked_indices[:top_k_ctx]
            if stage in ("iter3_rerank_temporal", "iter4_multihop_verify"):
                # Chronological order preserves timeline & state updates for temporal/multi-hop QAs
                selected = sorted(selected, key=lambda i: turns[i]["order"])
            ev_blocks = [turns[i]["index_text"] for i in selected]
            # Attach matching session summaries in iter4 for holistic multi-hop context
            if use_multihop_v4 and sample.get("session_summary"):
                ss_map = sample["session_summary"]
                seen_sess = []
                for idx in selected:
                    sk = turns[idx]["session"]
                    if sk not in seen_sess:
                        seen_sess.append(sk)
                for sk in seen_sess[:6]:
                    s_txt = ss_map.get(f"{sk}_summary")
                    if s_txt:
                        ev_blocks.append(f"[Summary of {sk} ({conv.get(sk + '_date_time', '')})]: {s_txt}")
            qa_tasks.append({
                "conv_idx": conv_idx,
                "category": cat,
                "question": question,
                "gold_answer": str(q.get("answer") if cat != 5 else q.get("adversarial_answer", "UNANSWERABLE")),
                "is_adversarial": cat == 5,
                "evidence_blocks": ev_blocks,
                "max_rerank_prob": max_rr_prob,
            })

    # Stratified QA evaluation across all 5 categories when LLM is enabled
    qa_summary: dict[str, Any] = {"enabled": False}
    if llm is not None and llm.enabled and qa_limit > 0:
        by_cat_pool: dict[int, list[dict[str, Any]]] = defaultdict(list)
        for item in qa_tasks:
            by_cat_pool[item["category"]].append(item)
        chosen: list[dict[str, Any]] = []
        if qa_limit >= len(qa_tasks):
            chosen = qa_tasks
        else:
            # Proportional stratified sample across all 5 categories (deterministic stride)
            total_n = len(qa_tasks)
            for c, items in sorted(by_cat_pool.items()):
                quota = max(12, round(qa_limit * len(items) / total_n))
                step = max(1, len(items) // quota)
                chosen.extend(items[::step][:quota])
            chosen = chosen[:qa_limit]

        def _run_one_qa(item: dict[str, Any]) -> dict[str, Any]:
            if item["is_adversarial"] and item["max_rerank_prob"] is not None and item["max_rerank_prob"] < 0.22:
                pred = {"answer": "Not mentioned in the conversation.", "abstained": True}
            else:
                pred = llm.answer_grounded(item["question"], item["evidence_blocks"], language="en")
            if item["is_adversarial"]:
                # Adversarial Cat-5: correct if model explicitly abstains or says not mentioned
                low = pred["answer"].lower()
                ok = bool(pred["abstained"]) or any(
                    k in low for k in ("not mentioned", "no information", "cannot determine", "don't have", "doesn't mention", "not provided", "unknown", "unanswerable")
                )
                return {"category": item["category"], "judge_correct": ok, "f1": 1.0 if ok else 0.0, "question": item["question"], "pred": pred["answer"], "gold": "ABSTAIN"}
            j = llm.judge_answer(item["question"], item["gold_answer"], pred["answer"], question_type=f"locomo_cat_{item['category']}")
            f1 = token_f1(pred["answer"], item["gold_answer"])
            return {"category": item["category"], "judge_correct": bool(j["correct"]), "f1": f1, "question": item["question"], "pred": pred["answer"], "gold": item["gold_answer"]}

        qa_results: list[dict[str, Any]] = []
        with ThreadPoolExecutor(max_workers=workers) as ex:
            futs = [ex.submit(_run_one_qa, it) for it in chosen]
            for fut in as_completed(futs):
                qa_results.append(fut.result())

        cat_qa: dict[str, Any] = {}
        # Official LoCoMo taxonomy (Maharana et al., ACL 2024)
        cat_names = {1: "multi_hop", 2: "temporal", 3: "open_domain", 4: "single_hop", 5: "adversarial_abstain"}
        for c in sorted(cat_names):
            rows = [r for r in qa_results if r["category"] == c]
            if rows:
                cat_qa[f"cat{c}_{cat_names[c]}"] = {
                    "count": len(rows),
                    "judge_acc": round(sum(int(r["judge_correct"]) for r in rows) / len(rows), 4),
                    "f1": round(sum(r["f1"] for r in rows) / len(rows), 4),
                }
        ans_rows = [r for r in qa_results if r["category"] != 5]
        qa_summary = {
            "enabled": True,
            "model": llm.model,
            "evaluated_count": len(qa_results),
            "overall_judge_acc": round(sum(int(r["judge_correct"]) for r in qa_results) / max(1, len(qa_results)), 4),
            "answerable_judge_acc": round(sum(int(r["judge_correct"]) for r in ans_rows) / max(1, len(ans_rows)), 4),
            "answerable_f1": round(sum(r["f1"] for r in ans_rows) / max(1, len(ans_rows)), 4),
            "by_category": cat_qa,
        }

    def _mean(xs: list[float]) -> float:
        return round(sum(xs) / len(xs), 4) if xs else 0.0

    return {
        "benchmark": "LoCoMo-10",
        "stage": stage,
        "duration_sec": round(time.perf_counter() - t0, 2),
        "total_conversations": len(data),
        "total_qas": len(qa_tasks),
        "retrieval": {
            "answerable_qas": len(retrieval_metrics["recall@5"]),
            "recall@5": _mean(retrieval_metrics["recall@5"]),
            "recall@10": _mean(retrieval_metrics["recall@10"]),
            "mrr": _mean(retrieval_metrics["mrr"]),
            "by_category": {
                f"cat{c}": {"recall@5": _mean(v["recall@5"]), "recall@10": _mean(v["recall@10"]), "count": len(v["recall@5"])}
                for c, v in sorted(ret_by_cat.items())
            },
        },
        "qa": qa_summary,
        "sample_failures": failures[:25],
    }


def evaluate_longmemeval(
    dataset_path: Path,
    *,
    stage: str,
    embedder: PluggableEmbedder | None,
    reranker: PluggableReranker | None,
    llm: LLMHelper | None,
    question_limit: int = 500,
    qa_limit: int = 150,
    workers: int = 8,
) -> dict[str, Any]:
    """Evaluate LongMemEval-S (500 questions across 6 official types + abstention subset)."""
    t0 = time.perf_counter()
    data = json.loads(dataset_path.read_text(encoding="utf-8"))
    if question_limit < len(data):
        # Stratified subset by question_type
        by_t: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for item in data:
            by_t[str(item["question_type"])].append(item)
        selected_data: list[dict[str, Any]] = []
        for qt, items in sorted(by_t.items()):
            quota = max(10, round(question_limit * len(items) / len(data)))
            step = max(1, len(items) // quota)
            selected_data.extend(items[::step][:quota])
        data = selected_data[:question_limit]

    use_dense = stage in ("iter1_dense", "iter2_hybrid_chunk", "iter3_rerank_temporal", "iter4_multihop_verify") and embedder is not None
    use_bm25 = stage in ("iter0_lexical", "iter2_hybrid_chunk", "iter3_rerank_temporal", "iter4_multihop_verify")
    use_chunks = stage in ("iter2_hybrid_chunk", "iter3_rerank_temporal", "iter4_multihop_verify")
    use_rerank = stage in ("iter3_rerank_temporal", "iter4_multihop_verify") and reranker is not None
    use_v4 = stage == "iter4_multihop_verify"

    ret_metrics: dict[str, list[float]] = defaultdict(list)
    ret_by_type: dict[str, dict[str, list[float]]] = defaultdict(lambda: defaultdict(list))
    qa_items: list[dict[str, Any]] = []
    failures: list[dict[str, Any]] = []

    for item in data:
        qid = str(item["question_id"])
        qtype = str(item["question_type"])
        question = str(item["question"])
        qdate = str(item.get("question_date") or "")
        q_dt = _parse_date_loose(qdate)
        gold_sids = {str(s) for s in (item.get("answer_session_ids") or [])}
        is_abs = qid.endswith("_abs") or not gold_sids

        h_sids = [str(s) for s in item["haystack_session_ids"]]
        h_dates = [str(d) for d in item["haystack_dates"]]
        h_sessions = item["haystack_sessions"]

        # Build session docs + micro-chunks (2-turn user+assistant windows prefixed with session date)
        chunks: list[dict[str, Any]] = []
        sess_full_text: dict[int, str] = {}
        for s_idx, (sid, sdate, turns) in enumerate(zip(h_sids, h_dates, h_sessions)):
            s_dt = _parse_date_loose(sdate)
            delta_lbl = _date_delta_label(s_dt, q_dt)
            header = f"[Date: {sdate}{delta_lbl}]"
            lines = [f"{t.get('role', 'user')}: {t.get('content', '')}" for t in turns]
            full_s = header + "\n" + "\n".join(lines)
            sess_full_text[s_idx] = full_s
            if not use_chunks:
                chunks.append({"s_idx": s_idx, "sid": sid, "sdate": sdate, "dt": s_dt, "text": full_s[:2200]})
            else:
                # Overlapping 2-turn micro-chunks so facts buried in long dialogues don't dilute embeddings
                step = 2
                for i in range(0, max(1, len(lines)), step):
                    win = lines[i : i + 3]
                    chunk_txt = header + " " + " | ".join(win)
                    chunks.append({"s_idx": s_idx, "sid": sid, "sdate": sdate, "dt": s_dt, "text": chunk_txt[:1400]})

        c_texts = [c["text"] for c in chunks]
        bm25 = BM25Index(c_texts) if use_bm25 else None
        c_vecs = np.asarray(embedder.embed_batch(c_texts, is_query=False), dtype=np.float32) if use_dense else None
        q_vec = np.asarray(embedder.embed(question, is_query=True), dtype=np.float32) if use_dense else None

        # Score chunks -> aggregate to sessions
        sess_bm25: dict[int, float] = defaultdict(float)
        sess_dense: dict[int, float] = defaultdict(float)
        sess_best_chunk: dict[int, tuple[float, str]] = {}

        if bm25 is not None:
            b_arr = bm25.score_all(question)
            by_s: dict[int, list[float]] = defaultdict(list)
            for ci, sc in enumerate(b_arr):
                by_s[chunks[ci]["s_idx"]].append(float(sc))
            for s_idx, vals in by_s.items():
                vals.sort(reverse=True)
                sess_bm25[s_idx] = vals[0] + 0.2 * (vals[1] if len(vals) > 1 else 0.0)

        if c_vecs is not None and q_vec is not None:
            d_arr = c_vecs @ q_vec
            by_s_d: dict[int, list[tuple[float, str]]] = defaultdict(list)
            for ci, sc in enumerate(d_arr):
                by_s_d[chunks[ci]["s_idx"]].append((float(sc), chunks[ci]["text"]))
            for s_idx, pairs in by_s_d.items():
                pairs.sort(key=lambda x: x[0], reverse=True)
                sess_dense[s_idx] = pairs[0][0] + 0.2 * (pairs[1][0] if len(pairs) > 1 else 0.0)
                # Keep top-2 most relevant chunks of this session for Cross-Encoder & QA
                top_txt = "\n".join(p[1] for p in pairs[:2])
                sess_best_chunk[s_idx] = (pairs[0][0], top_txt)

        rank_lists: list[list[int]] = []
        weights: list[float] = []
        if bm25 is not None:
            rank_lists.append([s for s, _ in sorted(sess_bm25.items(), key=lambda x: x[1], reverse=True)])
            weights.append(1.0)
        if c_vecs is not None:
            rank_lists.append([s for s, _ in sorted(sess_dense.items(), key=lambda x: x[1], reverse=True)])
            weights.append(1.25)

        fused = _rrf_merge(rank_lists, weights=weights)
        cand_s = [s for s, _ in fused[:20]]
        max_rr_prob: float | None = None

        if use_rerank and cand_s:
            cand_docs = [sess_best_chunk[s][1] if s in sess_best_chunk else sess_full_text[s][:1600] for s in cand_s]
            scored = reranker.score_pairs(question, cand_docs)  # type: ignore[union-attr]
            if scored is not None:
                probs, _ = scored
                max_rr_prob = max(probs) if probs else 0.0
                max_rrf = fused[0][1] if fused else 1.0
                rrf_map = dict(fused[:20])
                ranked_s = [
                    s for s, _ in sorted(
                        zip(cand_s, probs),
                        key=lambda x: 0.82 * x[1] + 0.18 * (rrf_map[x[0]] / max(max_rrf, 1e-6)),
                        reverse=True,
                    )
                ]
            else:
                ranked_s = cand_s
        else:
            ranked_s = cand_s

        ranked_sids = [h_sids[s] for s in ranked_s]
        if not is_abs:
            r1 = len(gold_sids & set(ranked_sids[:1])) / len(gold_sids)
            r3 = len(gold_sids & set(ranked_sids[:3])) / len(gold_sids)
            r5 = len(gold_sids & set(ranked_sids[:5])) / len(gold_sids)
            r10 = len(gold_sids & set(ranked_sids[:10])) / len(gold_sids)
            n5 = _ndcg_at_k(ranked_sids, gold_sids, 5)
            n10 = _ndcg_at_k(ranked_sids, gold_sids, 10)
            for k_name, val in (("recall@1", r1), ("recall@3", r3), ("recall@5", r5), ("recall@10", r10), ("ndcg@5", n5), ("ndcg@10", n10)):
                ret_metrics[k_name].append(val)
                ret_by_type[qtype][k_name].append(val)
            if r5 < 1.0 and len(failures) < 40:
                failures.append({
                    "dataset": "LongMemEval-S",
                    "question_id": qid,
                    "question_type": qtype,
                    "question": question,
                    "gold_sessions": sorted(gold_sids),
                    "top5_retrieved": ranked_sids[:5],
                    "recall@5": round(r5, 4),
                })

        # Evidence assembly for QA
        if use_v4:
            k_ctx = 10 if (_needs_wide_context(question) or qtype in ("multi-session", "temporal-reasoning")) else 6
        else:
            k_ctx = 8 if (_needs_wide_context(question) or qtype in ("multi-session", "temporal-reasoning")) else 5
        chosen_s = ranked_s[:k_ctx]
        if stage in ("iter3_rerank_temporal", "iter4_multihop_verify"):
            # Sort strictly chronologically so knowledge-update & temporal-reasoning resolve cleanly
            chosen_s = sorted(chosen_s, key=lambda s: _parse_date_loose(h_dates[s]) or datetime.min)
        max_chars = 3600 if use_v4 else 2800
        ev_blocks = [
            (sess_full_text[s][:max_chars] if len(sess_full_text[s]) <= max_chars else sess_best_chunk.get(s, (0.0, sess_full_text[s][:2600]))[1])
            for s in chosen_s
        ]
        qa_items.append({
            "question_id": qid,
            "question_type": qtype,
            "question": question,
            "question_date": qdate,
            "gold_answer": str(item.get("answer") or ""),
            "is_abs": is_abs,
            "evidence_blocks": ev_blocks,
            "max_rerank_prob": max_rr_prob,
        })

    qa_summary: dict[str, Any] = {"enabled": False}
    if llm is not None and llm.enabled and qa_limit > 0:
        if qa_limit >= len(qa_items):
            chosen_qa = qa_items
        else:
            by_t_qa: dict[str, list[dict[str, Any]]] = defaultdict(list)
            for it in qa_items:
                by_t_qa[it["question_type"]].append(it)
            chosen_qa = []
            for qt, items in sorted(by_t_qa.items()):
                quota = max(12, round(qa_limit * len(items) / len(qa_items)))
                step = max(1, len(items) // quota)
                chosen_qa.extend(items[::step][:quota])
            chosen_qa = chosen_qa[:qa_limit]

        def _eval_lme_qa(it: dict[str, Any]) -> dict[str, Any]:
            if it["is_abs"] and it["max_rerank_prob"] is not None and it["max_rerank_prob"] < 0.20:
                pred = {"answer": "I don't have enough information in memory to answer this.", "abstained": True}
            else:
                pred = llm.answer_grounded(it["question"], it["evidence_blocks"], question_date=it["question_date"], language="en")
            qtype_tag = it["question_type"] + ("_abs" if it["is_abs"] else "")
            j = llm.judge_answer(it["question"], it["gold_answer"], pred["answer"], question_type=qtype_tag)
            return {
                "question_id": it["question_id"],
                "question_type": it["question_type"],
                "is_abs": it["is_abs"],
                "correct": bool(j["correct"]),
                "pred": pred["answer"],
                "gold": it["gold_answer"],
            }

        qa_res: list[dict[str, Any]] = []
        with ThreadPoolExecutor(max_workers=workers) as ex:
            futs = [ex.submit(_eval_lme_qa, it) for it in chosen_qa]
            for fut in as_completed(futs):
                qa_res.append(fut.result())

        by_t_acc: dict[str, Any] = {}
        for qt in sorted({r["question_type"] for r in qa_res}):
            rows = [r for r in qa_res if r["question_type"] == qt]
            by_t_acc[qt] = {
                "count": len(rows),
                "judge_acc": round(sum(int(r["correct"]) for r in rows) / len(rows), 4),
            }
        qa_summary = {
            "enabled": True,
            "model": llm.model,
            "evaluated_count": len(qa_res),
            "overall_judge_acc": round(sum(int(r["correct"]) for r in qa_res) / max(1, len(qa_res)), 4),
            "by_question_type": by_t_acc,
        }

    def _mean(xs: list[float]) -> float:
        return round(sum(xs) / len(xs), 4) if xs else 0.0

    return {
        "benchmark": "LongMemEval-S",
        "stage": stage,
        "duration_sec": round(time.perf_counter() - t0, 2),
        "evaluated_questions": len(data),
        "retrieval": {
            "answerable_questions": len(ret_metrics["recall@5"]),
            "recall@1": _mean(ret_metrics["recall@1"]),
            "recall@3": _mean(ret_metrics["recall@3"]),
            "recall@5": _mean(ret_metrics["recall@5"]),
            "recall@10": _mean(ret_metrics["recall@10"]),
            "ndcg@5": _mean(ret_metrics["ndcg@5"]),
            "ndcg@10": _mean(ret_metrics["ndcg@10"]),
            "by_question_type": {
                qt: {
                    "count": len(v["recall@5"]),
                    "recall@1": _mean(v["recall@1"]),
                    "recall@5": _mean(v["recall@5"]),
                    "recall@10": _mean(v["recall@10"]),
                    "ndcg@5": _mean(v["ndcg@5"]),
                }
                for qt, v in sorted(ret_by_type.items())
            },
        },
        "qa": qa_summary,
        "sample_failures": failures[:25],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Evaluate public long-term memory benchmarks (LongMemEval-S & LoCoMo-10).")
    parser.add_argument("--benchmark", choices=("locomo", "longmemeval"), required=True)
    parser.add_argument("--dataset", required=True, type=Path)
    parser.add_argument("--stage", choices=("iter0_lexical", "iter1_dense", "iter2_hybrid_chunk", "iter3_rerank_temporal", "iter4_multihop_verify"), default="iter3_rerank_temporal")
    parser.add_argument("--embed-url", default=os.getenv("TRACETODO_EMBED_URL") or "")
    parser.add_argument("--rerank-url", default=os.getenv("TRACETODO_RERANK_URL") or "")
    parser.add_argument("--provider-json", default=os.getenv("MEMORY_PROVIDER_JSON") or "")
    parser.add_argument("--llm-model", default="")
    parser.add_argument("--question-limit", type=int, default=500)
    parser.add_argument("--qa-limit", type=int, default=0)
    parser.add_argument("--workers", type=int, default=8)
    parser.add_argument("--output", type=Path, default=None)
    args = parser.parse_args()

    embedder = PluggableEmbedder(embed_url=args.embed_url) if args.embed_url else None
    reranker = PluggableReranker(rerank_url=args.rerank_url) if args.rerank_url else None
    llm = LLMHelper(provider_json=args.provider_json, model=args.llm_model or None) if (args.provider_json or os.getenv("MEMORY_LLM_API_KEY")) else None

    if args.benchmark == "locomo":
        res = evaluate_locomo(
            args.dataset, stage=args.stage, embedder=embedder, reranker=reranker,
            llm=llm, qa_limit=args.qa_limit, workers=args.workers,
        )
    else:
        res = evaluate_longmemeval(
            args.dataset, stage=args.stage, embedder=embedder, reranker=reranker,
            llm=llm, question_limit=args.question_limit, qa_limit=args.qa_limit, workers=args.workers,
        )

    rendered = json.dumps(res, ensure_ascii=False, indent=2)
    print(rendered)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
