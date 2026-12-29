"""Offline reproducible retrieval & citation benchmark comparing Suixinji baseline vs PG merged engine.

Usage:
    PYTHONPATH=. TRACETODO_EVAL_PG_URL=postgresql+psycopg://suixinji:suixinji_eval_pw@127.0.0.1:5439/suixinji_eval \
        python3 eval/eval_tracetodo_merged.py \
        --dataset local-reference/tracetodo-retrieval-eval-zh-100.json \
        --mode compare
"""

from __future__ import annotations

import argparse
from collections import defaultdict
from datetime import datetime
import json
import os
from pathlib import Path
import sys
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from memory.models import MemoryRecord
from memory.pg_evidence_engine import PostgresMergedMemoryEngine
from memory.pg_evidence_store import PostgresEvidenceStore
from memory.pg_hybrid_retrieval import PostgresHybridRetriever
from memory.retriever import score_memory
from memory.semantic_embedder import PluggableEmbedder, PluggableReranker
from memory.task_quadrants import normalize_quadrant_code, project_live_task_payload


def audit_dataset(data: dict[str, Any]) -> dict[str, Any]:
    """Validate dataset schema, fixture references, and dynamic-quadrant consistency before scoring."""
    smap = {s["space_id"]: s for s in data.get("spaces") or []}
    missing_notes = missing_mems = missing_vers = 0
    static_task_mismatches = live_task_mismatches = date_mismatches = 0

    for q in data.get("questions") or []:
        sp = smap[q["space_id"]]
        nids = {n["note_id"] for n in sp["raw_notes"]}
        mids = {m["memory_id"] for m in sp["memories"]}
        vids = {(v["memory_id"], int(v["version"])) for v in sp["memory_versions"]}
        for grp in q["gold"].get("evidence_groups") or []:
            for item in grp["any_of"]:
                k = item["kind"]
                if k == "raw_note" and item["id"] not in nids:
                    missing_notes += 1
                elif k == "memory" and item["id"] not in mids:
                    missing_mems += 1
                elif k == "memory_version" and (item["id"], int(item["version"])) not in vids:
                    missing_vers += 1

        if q["route"] == "notes_by_date":
            flt = q["gold"]["filters"]
            st = datetime.fromisoformat(flt["start_inclusive"])
            ed = datetime.fromisoformat(flt["end_exclusive"])
            actual = [
                n["note_id"]
                for n in sorted(sp["raw_notes"], key=lambda x: (datetime.fromisoformat(x["created_at"]), x["note_id"]))
                if not n.get("is_forgotten") and st <= datetime.fromisoformat(n["created_at"]) < ed
            ]
            if actual != q["gold"].get("expected_ids"):
                date_mismatches += 1
        elif q["route"] == "tasks":
            flt = q["gold"]["filters"]
            want_status = flt.get("task_status", "todo")
            want_cr = flt.get("close_reason") or ""
            want_q = {normalize_quadrant_code(x) for x in (flt.get("quadrants") or []) if normalize_quadrant_code(x)}
            as_of = datetime.fromisoformat(q["as_of"])
            static_ids, live_ids = [], []
            for m in sp["memories"]:
                if m["memory_type"] != "task" or m["status"] != "active":
                    continue
                p = m["payload"]
                if want_status != "all" and p.get("task_status") != want_status:
                    continue
                if want_cr and p.get("close_reason") != want_cr:
                    continue
                if not want_q or normalize_quadrant_code(p.get("quadrant", "")) in want_q:
                    static_ids.append(m["memory_id"])
                live_p = project_live_task_payload(p, user_locked=bool(m.get("user_locked")), now=as_of)
                if not want_q or live_p["quadrant"] in want_q:
                    live_ids.append(m["memory_id"])
            exp = set(q["gold"].get("expected_ids") or [])
            if set(static_ids) != exp:
                static_task_mismatches += 1
            if set(live_ids) != exp:
                live_task_mismatches += 1

    return {
        "dataset": data.get("dataset"),
        "spaces": len(smap),
        "questions": len(data.get("questions") or []),
        "missing_refs": {"notes": missing_notes, "memories": missing_mems, "versions": missing_vers},
        "date_annotation_mismatches": date_mismatches,
        "static_quadrant_mismatches": static_task_mismatches,
        "live_as_of_quadrant_mismatches": live_task_mismatches,
    }


def _group_hit(group: dict[str, Any], *, note_ids: set[str], mem_ids: set[str], mem_versions: set[tuple[str, int]]) -> bool:
    for item in group["any_of"]:
        k = item["kind"]
        if k == "raw_note" and item["id"] in note_ids:
            return True
        if k == "memory" and item["id"] in mem_ids:
            return True
        if k == "memory_version" and (item["id"], int(item["version"])) in mem_versions:
            return True
    return False


def _set_prf(pred: list[str], gold: list[str]) -> tuple[float, float, bool]:
    ps, gs = set(pred), set(gold)
    if not ps and not gs:
        return 1.0, 1.0, True
    inter = len(ps & gs)
    p = inter / len(ps) if ps else 0.0
    r = inter / len(gs) if gs else 0.0
    return p, r, ps == gs


def _evaluate_baseline_question(space_fixture: dict[str, Any], q: dict[str, Any], *, top_k: int = 8) -> dict[str, Any]:
    """Suixinji lexical baseline (pre-merge): active memory lexical overlap, static task filter, no FTS/pgvector/history."""
    route = q["route"]
    question = q["question"]
    if route == "tasks":
        flt = q["gold"]["filters"]
        want_status = flt.get("task_status", "todo")
        want_q = {normalize_quadrant_code(x) for x in (flt.get("quadrants") or []) if normalize_quadrant_code(x)}
        # Baseline Suixinji did not filter close_reason or compute live as_of quadrant escalation
        ids = []
        for m in space_fixture["memories"]:
            if m["memory_type"] != "task" or m["status"] != "active":
                continue
            p = m["payload"]
            if want_status != "all" and p.get("task_status") != want_status:
                continue
            if want_q and normalize_quadrant_code(p.get("quadrant", "")) not in want_q:
                continue
            ids.append(m["memory_id"])
        return {"route": route, "predicted_ids": ids}

    if route == "notes_by_date":
        # Baseline had no exact created_at range paging tool; falls back to lexical text matching over notes
        recs = [
            (
                n["note_id"],
                score_memory(
                    question,
                    MemoryRecord(
                        id=n["note_id"], space_id=q["space_id"], memory_type="episodic",
                        content=n["content"], normalized_content=n["content"],
                        importance=0.5, confidence=0.8, status="active",
                        valid_from=None, valid_until=None, created_at=n["created_at"],
                        updated_at=n["updated_at"], last_accessed_at=None, access_count=0, current_version=1,
                    ),
                ),
            )
            for n in space_fixture["raw_notes"]
            if not n.get("is_forgotten")
        ]
        recs = [(nid, sc) for nid, sc in recs if sc >= 0.45]
        recs.sort(key=lambda x: x[1], reverse=True)
        return {"route": route, "predicted_ids": [nid for nid, _ in recs[:top_k]]}

    # Search route: lexical score_memory over active memories only (no raw notes, no versions)
    scored = []
    for m in space_fixture["memories"]:
        if m["status"] != "active":
            continue
        p = m.get("payload") or {}
        rec = MemoryRecord(
            id=m["memory_id"], space_id=q["space_id"], memory_type=m["memory_type"],
            content=f"{m.get('title', '')} {m.get('summary', '')}".strip(),
            normalized_content=m.get("summary", ""), importance=0.7, confidence=0.9,
            status="active", valid_from=None, valid_until=None,
            created_at=m.get("created_at", ""), updated_at=m.get("updated_at", ""),
            last_accessed_at=None, access_count=0, current_version=int(m.get("version") or 1),
            task_status=p.get("task_status") if m["memory_type"] == "task" else None,
            subject=str(p.get("subject") or ""), predicate=str(p.get("predicate") or ""),
            object_value=str(p.get("value") or p.get("target") or ""),
            memory_key=m.get("canonical_key") or "",
        )
        sc = score_memory(question, rec)
        if sc >= 0.45:
            scored.append((m["memory_id"], sc))
    scored.sort(key=lambda x: x[1], reverse=True)
    mids = [mid for mid, _ in scored[:top_k]]
    return {
        "route": route,
        "pool_notes": set(),
        "pool_mems": set(mids),
        "fused_notes": set(),
        "fused_mems": set(mids),
        "ctx_notes": set(),
        "ctx_mems": set(mids),
        "ctx_versions": set(),
        "has_sufficient_evidence": bool(mids),
    }


def _evaluate_merged_question(retriever: PostgresHybridRetriever, q: dict[str, Any], *, top_k: int = 8) -> dict[str, Any]:
    route = q["route"]
    sid = q["space_id"]
    if route == "notes_by_date":
        flt = q["gold"]["filters"]
        notes, _ = retriever.list_notes_by_created_range(
            sid, start_inclusive=flt["start_inclusive"], end_exclusive=flt["end_exclusive"], limit=100
        )
        return {"route": route, "predicted_ids": [n.note_id for n in notes]}

    if route == "tasks":
        flt = q["gold"]["filters"]
        tasks, _ = retriever.query_tasks(
            sid,
            task_status=flt.get("task_status", "todo"),
            close_reason=flt.get("close_reason") or "",
            quadrants=flt.get("quadrants") or (),
            as_of=q["as_of"],
            limit=100,
        )
        return {"route": route, "predicted_ids": [t["memory_id"] for t in tasks]}

    res = retriever.retrieve_grounded_context(sid, q["question"], top_k=top_k)
    max_rr = None
    for st in (res.get("trace") or {}).get("stages") or []:
        if st.get("kind") == "rerank" and st.get("detail", {}).get("max_rerank_prob") is not None:
            max_rr = st["detail"]["max_rerank_prob"]
    return {
        "route": route,
        "pool_notes": set(res["pools"]["notes"]["bm25_ids"]) | set(res["pools"]["notes"]["vector_ids"]),
        "pool_mems": set(res["pools"]["memories"]["bm25_ids"]) | set(res["pools"]["memories"]["vector_ids"]),
        "fused_notes": set(res["fused_top_k"]["note_ids"]),
        "fused_mems": set(res["fused_top_k"]["memory_ids"]),
        "ctx_notes": set(res["citations"]["note_ids"]),
        "ctx_mems": set(res["citations"]["memory_ids"]),
        "ctx_versions": {(mid, int(ver)) for mid, ver in res["citations"]["memory_versions"]},
        "has_sufficient_evidence": bool(res["has_sufficient_evidence"]),
        "abstain_reason": res.get("abstain_reason", ""),
        "max_rerank_prob": max_rr,
        "top_mem_titles": [m.get("title", "") for m in (res["context"].get("memories") or [])[:4]],
    }


def score_run(data: dict[str, Any], outputs: dict[str, dict[str, Any]], *, split: str = "all") -> dict[str, Any]:
    qs = [q for q in data["questions"] if split == "all" or q["split"] == split]
    search_total_groups = search_pool_hits = search_fused_hits = search_ctx_hits = 0
    search_q_count = search_full_ctx_hits = 0
    by_cat: dict[str, dict[str, Any]] = defaultdict(lambda: {"questions": 0, "full_hit": 0, "groups_total": 0, "groups_hit": 0})

    date_p, date_r, date_em, date_order = [], [], [], []
    task_p, task_r, task_em = [], [], []
    unans_total = unans_abstain = 0
    failures: list[dict[str, Any]] = []

    for q in qs:
        qid = q["question_id"]
        cat = q["category"]
        out = outputs[qid]
        if not q["answerable"]:
            unans_total += 1
            abstained = not out.get("has_sufficient_evidence", False)
            if abstained:
                unans_abstain += 1
            else:
                failures.append({
                    "question_id": qid,
                    "split": q["split"],
                    "category": cat,
                    "route": q["route"],
                    "question": q["question"],
                    "failure_type": "unanswerable_false_positive",
                    "max_rerank_prob": out.get("max_rerank_prob"),
                    "top_mem_titles": out.get("top_mem_titles", []),
                })
            by_cat[cat]["questions"] += 1
            by_cat[cat]["full_hit"] += int(abstained)
            continue

        if q["route"] == "notes_by_date":
            exp = q["gold"]["expected_ids"]
            pred = out["predicted_ids"]
            p, r, em = _set_prf(pred, exp)
            ord_ok = pred == q["gold"].get("expected_ids_order", exp)
            date_p.append(p)
            date_r.append(r)
            date_em.append(int(em))
            date_order.append(int(ord_ok))
            by_cat[cat]["questions"] += 1
            by_cat[cat]["full_hit"] += int(em and ord_ok)
            if not (em and ord_ok):
                failures.append({
                    "question_id": qid, "split": q["split"], "category": cat, "route": q["route"],
                    "question": q["question"], "failure_type": "date_range_mismatch",
                    "expected_count": len(exp), "predicted_count": len(pred),
                })
            continue

        if q["route"] == "tasks":
            exp = q["gold"]["expected_ids"]
            pred = out["predicted_ids"]
            p, r, em = _set_prf(pred, exp)
            task_p.append(p)
            task_r.append(r)
            task_em.append(int(em))
            by_cat[cat]["questions"] += 1
            by_cat[cat]["full_hit"] += int(em)
            if not em:
                failures.append({
                    "question_id": qid, "split": q["split"], "category": cat, "route": q["route"],
                    "question": q["question"], "failure_type": "task_filter_mismatch",
                    "expected_ids": exp, "predicted_ids": pred,
                })
            continue

        groups = q["gold"].get("evidence_groups") or []
        search_q_count += 1
        search_total_groups += len(groups)
        q_pool_hits = q_fused_hits = q_ctx_hits = 0
        for g in groups:
            if _group_hit(g, note_ids=out["pool_notes"], mem_ids=out["pool_mems"], mem_versions=out["ctx_versions"]):
                search_pool_hits += 1
                q_pool_hits += 1
            if _group_hit(g, note_ids=out["fused_notes"], mem_ids=out["fused_mems"], mem_versions=out["ctx_versions"]):
                search_fused_hits += 1
                q_fused_hits += 1
            if _group_hit(g, note_ids=out["ctx_notes"], mem_ids=out["ctx_mems"], mem_versions=out["ctx_versions"]):
                search_ctx_hits += 1
                q_ctx_hits += 1
        if q_ctx_hits == len(groups):
            search_full_ctx_hits += 1
        else:
            if q_pool_hits < len(groups):
                ftype = "recall_miss"
            elif q_fused_hits < len(groups):
                ftype = "rerank_drop"
            else:
                ftype = "gate_over_abstain" if not out.get("has_sufficient_evidence", True) else "context_filter_drop"
            failures.append({
                "question_id": qid,
                "split": q["split"],
                "category": cat,
                "route": q["route"],
                "question": q["question"],
                "failure_type": ftype,
                "groups_total": len(groups),
                "pool_hits": q_pool_hits,
                "fused_hits": q_fused_hits,
                "ctx_hits": q_ctx_hits,
                "abstain_reason": out.get("abstain_reason", ""),
                "max_rerank_prob": out.get("max_rerank_prob"),
                "top_mem_titles": out.get("top_mem_titles", []),
            })
        by_cat[cat]["questions"] += 1
        by_cat[cat]["groups_total"] += len(groups)
        by_cat[cat]["groups_hit"] += q_ctx_hits
        by_cat[cat]["full_hit"] += int(q_ctx_hits == len(groups))

    def _avg(vals: list[float | int]) -> float:
        return round(sum(vals) / len(vals), 4) if vals else 0.0

    return {
        "split": split,
        "total_questions": len(qs),
        "search": {
            "questions": search_q_count,
            "pool_group_recall": round(search_pool_hits / max(1, search_total_groups), 4),
            "fused_group_recall": round(search_fused_hits / max(1, search_total_groups), 4),
            "context_group_recall": round(search_ctx_hits / max(1, search_total_groups), 4),
            "context_all_groups_hit_rate": round(search_full_ctx_hits / max(1, search_q_count), 4),
        },
        "notes_by_date": {
            "questions": len(date_em),
            "precision": _avg(date_p),
            "recall": _avg(date_r),
            "exact_match": _avg(date_em),
            "order_exact_match": _avg(date_order),
        },
        "tasks": {
            "questions": len(task_em),
            "precision": _avg(task_p),
            "recall": _avg(task_r),
            "exact_match": _avg(task_em),
        },
        "unanswerable": {
            "questions": unans_total,
            "abstain_rate": round(unans_abstain / max(1, unans_total), 4),
        },
        "by_category": {
            k: {
                "questions": v["questions"],
                "full_hit_rate": round(v["full_hit"] / max(1, v["questions"]), 4),
                **(
                    {"group_recall": round(v["groups_hit"] / max(1, v["groups_total"]), 4)}
                    if v["groups_total"]
                    else {}
                ),
            }
            for k, v in sorted(by_cat.items())
        },
        "failure_count": len(failures),
        "failures": failures,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Evaluate baseline vs PG-merged retrieval on TraceTodo zh-100 datasets.")
    parser.add_argument("--dataset", required=True, type=Path)
    parser.add_argument("--mode", choices=("baseline", "merged", "compare"), default="compare")
    parser.add_argument("--top-k", type=int, default=8)
    parser.add_argument("--pg-url", default=os.getenv("TRACETODO_EVAL_PG_URL") or os.getenv("DATABASE_URL") or "")
    parser.add_argument("--embed-url", default=os.getenv("TRACETODO_EMBED_URL") or "")
    parser.add_argument("--rerank-url", default=os.getenv("TRACETODO_RERANK_URL") or "")
    parser.add_argument("--min-vector-score", type=float, default=0.25)
    parser.add_argument("--rerank-min-prob", type=float, default=0.08)
    parser.add_argument("--abstain-threshold", type=float, default=0.28)
    parser.add_argument("--label", default="")
    parser.add_argument("--output", type=Path, default=None)
    args = parser.parse_args()

    data = json.loads(args.dataset.read_text(encoding="utf-8"))
    report: dict[str, Any] = {"audit": audit_dataset(data), "top_k": args.top_k, "label": args.label}
    smap = {s["space_id"]: s for s in data["spaces"]}

    if args.mode in ("baseline", "compare"):
        base_out = {q["question_id"]: _evaluate_baseline_question(smap[q["space_id"]], q, top_k=args.top_k) for q in data["questions"]}
        report["baseline"] = {sp: score_run(data, base_out, split=sp) for sp in ("all", "dev", "test")}

    if args.mode in ("merged", "compare"):
        if not args.pg_url:
            raise SystemExit("ERROR: --pg-url or TRACETODO_EVAL_PG_URL is required for merged PostgreSQL evaluation.")
        embedder = PluggableEmbedder(embed_url=args.embed_url) if args.embed_url else None
        reranker = PluggableReranker(rerank_url=args.rerank_url) if args.rerank_url else None
        store = PostgresEvidenceStore(args.pg_url, embedder=embedder, reranker=reranker)
        engine = PostgresMergedMemoryEngine(store)
        retriever = PostgresHybridRetriever(
            store,
            reranker=reranker,
            rerank_min_prob=args.rerank_min_prob,
            abstain_rerank_threshold=args.abstain_threshold,
        )
        report["engine_config"] = {
            "embed_backend": getattr(store.embedder, "active_backend", "offline_hash"),
            "embed_model": store.embed_model_name,
            "rerank_active": bool(reranker and reranker.active),
            "rerank_model": getattr(reranker, "active_model", "none") if reranker else "none",
            "rerank_min_prob": args.rerank_min_prob,
            "abstain_threshold": args.abstain_threshold,
        }
        try:
            for sp in data["spaces"]:
                engine.load_space_fixture(sp)
            merged_out = {q["question_id"]: _evaluate_merged_question(retriever, q, top_k=args.top_k) for q in data["questions"]}
            report["merged"] = {sp: score_run(data, merged_out, split=sp) for sp in ("all", "dev", "test")}
        finally:
            for sp in data["spaces"]:
                store.clear_space(sp["space_id"])
            store.close()

    rendered = json.dumps(report, ensure_ascii=False, indent=2)
    print(rendered)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
