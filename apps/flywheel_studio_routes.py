"""Interactive Data Flywheel, Online-to-Offline Human Feedback, Live Experiment Playground,
A/B Diff Matrix, and Memory Provenance Graph API routes (inspired by Langfuse, Braintrust, Mem0 & Zep).
"""

from __future__ import annotations

from collections import defaultdict
import json
from pathlib import Path
import time
from typing import Any

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import text

from core.time_tools import beijing_now_iso
from eval.eval_tracetodo_merged import _evaluate_merged_question, score_run
from memory.models import new_id
from memory.pg_evidence_store import PostgresEvidenceStore, mapping_to_card, mapping_to_note
from memory.pg_hybrid_retrieval import PostgresHybridRetriever

FLYWHEEL_DIR = Path(__file__).resolve().parents[1] / "docs" / "reports" / "flywheel"
CATALOG_PATH = FLYWHEEL_DIR / "sandbox_catalog.json"
HUMAN_FEEDBACK_PATH = FLYWHEEL_DIR / "human_eval_dataset.jsonl"
LIVE_EXPERIMENTS_PATH = FLYWHEEL_DIR / "live_experiments.json"


class FeedbackReq(BaseModel):
    space_id: str
    question: str
    rating: str = Field(pattern="^(up|down)$")
    failure_type: str = ""
    expected_answer: str = ""
    notes: str = ""
    trace_id: str = ""
    observed_summary: str = ""


class LiveExperimentReq(BaseModel):
    name: str = "自定义实验"
    space_id: str = "all"  # "all" or specific space_id like "test_thesis"
    enable_rerank: bool = True
    enable_compound_split: bool = True
    rerank_min_prob: float = 0.01
    abstain_threshold: float = 0.35
    top_k: int = 8


def _read_catalog() -> dict[str, Any]:
    if not CATALOG_PATH.exists():
        return {"spaces": []}
    try:
        return json.loads(CATALOG_PATH.read_text(encoding="utf-8"))
    except Exception:
        return {"spaces": []}


def _read_human_feedback() -> list[dict[str, Any]]:
    if not HUMAN_FEEDBACK_PATH.exists():
        return []
    out: list[dict[str, Any]] = []
    for line in HUMAN_FEEDBACK_PATH.read_text(encoding="utf-8").splitlines():
        if line.strip():
            try:
                out.append(json.loads(line))
            except Exception:
                pass
    return list(reversed(out))


def _read_live_experiments() -> list[dict[str, Any]]:
    if not LIVE_EXPERIMENTS_PATH.exists():
        return []
    try:
        return json.loads(LIVE_EXPERIMENTS_PATH.read_text(encoding="utf-8"))
    except Exception:
        return []


def build_studio_router(store: PostgresEvidenceStore, reranker: Any) -> APIRouter:
    router = APIRouter(prefix="/api", tags=["studio"])

    @router.get("/spaces")
    def list_spaces() -> dict[str, Any]:
        """List all available PostgreSQL spaces with live record counts and sample hard test prompts."""
        cat = _read_catalog()
        cat_by_id = {s["space_id"]: s for s in cat.get("spaces") or []}
        with store.read_conn() as conn:
            rows = conn.execute(
                text(
                    """
                    SELECT * FROM (
                        SELECT s.id AS space_id,
                               (SELECT COUNT(*) FROM notes n WHERE n.space_id = s.id) AS notes_count,
                               (SELECT COUNT(*) FROM memories m WHERE m.space_id = s.id AND m.status = 'active') AS memories_count,
                               (SELECT COUNT(*) FROM memories m WHERE m.space_id = s.id AND m.memory_type = 'task' AND m.status = 'active') AS tasks_count
                        FROM spaces s
                    ) t
                    WHERE t.notes_count > 0 OR t.space_id = 'demo'
                    ORDER BY t.notes_count DESC, t.space_id ASC
                    """
                )
            ).mappings().all()

        items: list[dict[str, Any]] = []
        for r in rows:
            sid = str(r["space_id"])
            meta = cat_by_id.get(sid, {})
            items.append({
                "space_id": sid,
                "label": meta.get("label") or ("🧪 轻量演示空间 (demo)" if sid == "demo" else f"📁 {sid}"),
                "notes_count": int(r["notes_count"] or 0),
                "memories_count": int(r["memories_count"] or 0),
                "tasks_count": int(r["tasks_count"] or 0),
                "sample_questions": meta.get("sample_questions", [])[:12],
            })
        return {
            "total": len(items),
            "embed_model": store.embed_model_name,
            "spaces": items,
        }

    @router.get("/graph")
    def memory_graph(space_id: str = "test_mega_all_domains", limit: int = 45, memory_type: str = "") -> dict[str, Any]:
        """Return Memory <-> Evidence Note <-> Tag provenance graph + bi-temporal timeline."""
        with store.read_conn() as conn:
            t_sql = "AND m.memory_type = :mt" if memory_type else ""
            params: dict[str, Any] = {"sid": space_id, "lim": int(limit)}
            if memory_type:
                params["mt"] = memory_type
            m_rows = conn.execute(
                text(
                    f"SELECT * FROM memories m WHERE m.space_id = :sid AND m.status != 'forgotten' {t_sql} "
                    "ORDER BY m.updated_at DESC LIMIT :lim"
                ),
                params,
            ).mappings().all()
            cards = [mapping_to_card(conn, r) for r in m_rows]

            note_ids = {ev.note_id for c in cards for ev in c.evidences}
            notes_map: dict[str, dict[str, Any]] = {}
            if note_ids:
                n_rows = conn.execute(
                    text("SELECT * FROM notes WHERE space_id = :sid AND id = ANY(:nids)"),
                    {"sid": space_id, "nids": list(note_ids)},
                ).mappings().all()
                for nr in n_rows:
                    nd = mapping_to_note(nr).to_dict()
                    notes_map[nd["note_id"]] = nd

        nodes: list[dict[str, Any]] = []
        edges: list[dict[str, Any]] = []
        seen_tags: set[str] = set()
        timeline: list[dict[str, Any]] = []

        for c in cards:
            nodes.append({
                "id": c.memory_id,
                "kind": "memory",
                "memory_type": c.memory_type,
                "label": c.title[:22],
                "title": c.title,
                "summary": c.summary,
                "version": c.version,
                "status": c.status,
                "user_locked": c.user_locked,
                "event_time": c.event_time,
                "created_at": c.created_at,
                "tags": list(c.tags),
            })
            timeline.append({
                "id": c.memory_id,
                "title": c.title,
                "summary": c.summary,
                "memory_type": c.memory_type,
                "version": c.version,
                "event_time": c.event_time,
                "created_at": c.created_at,
                "evidence_count": len(c.evidences),
            })
            for ev in c.evidences:
                if ev.note_id in notes_map:
                    edges.append({"source": c.memory_id, "target": ev.note_id, "kind": "supported_by", "rev": ev.note_revision})
            type_cluster = {"semantic": "事实档案", "preference": "个人偏好", "task": "待办事项", "episodic": "事件经历"}
            eff_tags = list(c.tags[:2]) if c.tags else [type_cluster.get(c.memory_type, c.memory_type)]
            for tg in eff_tags:
                tid = f"tag:{tg}"
                if tid not in seen_tags:
                    seen_tags.add(tid)
                    nodes.append({"id": tid, "kind": "tag", "label": f"#{tg}"})
                edges.append({"source": c.memory_id, "target": tid, "kind": "tagged_as"})

        for nid, nd in notes_map.items():
            nodes.append({
                "id": nid,
                "kind": "note",
                "label": (nd.get("content") or "")[:20],
                "content": nd.get("content") or "",
                "revision": nd.get("revision", 1),
                "is_forgotten": nd.get("is_forgotten", False),
                "event_time": nd.get("event_time", ""),
                "created_at": nd.get("created_at", ""),
            })

        timeline.sort(key=lambda x: x.get("event_time") or x.get("created_at") or "", reverse=True)
        return {
            "space_id": space_id,
            "counts": {"memories": len(cards), "notes": len(notes_map), "tags": len(seen_tags), "edges": len(edges)},
            "nodes": nodes,
            "edges": edges,
            "timeline": timeline[:30],
        }

    @router.get("/feedback")
    def list_feedback() -> dict[str, Any]:
        items = _read_human_feedback()
        return {
            "total": len(items),
            "positive": sum(1 for x in items if x.get("rating") == "up"),
            "negative": sum(1 for x in items if x.get("rating") == "down"),
            "items": items,
        }

    @router.post("/feedback")
    def submit_feedback(req: FeedbackReq) -> dict[str, Any]:
        """Online-to-Offline Data Flywheel capture: save manual query thumbs-up/down into Golden Eval Set."""
        FLYWHEEL_DIR.mkdir(parents=True, exist_ok=True)
        entry = {
            "case_id": new_id("fb"),
            "created_at": beijing_now_iso(),
            "space_id": req.space_id,
            "question": req.question,
            "rating": req.rating,
            "failure_type": req.failure_type or ("pass" if req.rating == "up" else "unclassified"),
            "expected_answer": req.expected_answer,
            "notes": req.notes,
            "trace_id": req.trace_id,
            "observed_summary": req.observed_summary,
            "status": "resolved" if req.rating == "up" else "open_golden_case",
        }
        with HUMAN_FEEDBACK_PATH.open("a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")
        return {"status": "saved", "entry": entry}

    @router.get("/flywheel/experiments")
    def list_experiments() -> dict[str, Any]:
        """Return built-in flywheel iterations + live custom experiments + error taxonomy heatmap."""
        iter_file = FLYWHEEL_DIR / "iterations.json"
        built_in: list[dict[str, Any]] = []
        if iter_file.exists():
            data = json.loads(iter_file.read_text(encoding="utf-8"))
            for it in data.get("iterations") or []:
                hd = (it.get("tracetodo_zh100_hard") or {}).get("all") or {}
                zh = (it.get("tracetodo_zh100") or {}).get("all") or {}
                built_in.append({
                    "exp_id": it["iteration_id"],
                    "name": it["name"],
                    "kind": "benchmark_iteration",
                    "timestamp": it.get("timestamp", ""),
                    "metrics": {
                        "zh100_recall": zh.get("search", {}).get("context_group_recall", 0),
                        "zh100_unans": zh.get("unanswerable", {}).get("abstain_rate", 0),
                        "hard100_recall": hd.get("search", {}).get("context_group_recall", 0),
                        "hard100_full_hit": hd.get("search", {}).get("context_all_groups_hit_rate", 0),
                        "hard100_unans": hd.get("unanswerable", {}).get("abstain_rate", 0),
                        "hard100_failures": hd.get("failure_count", 0),
                    },
                    "failures": hd.get("failures", []),
                })
        custom = _read_live_experiments()
        return {"built_in": built_in, "custom": custom}

    @router.post("/flywheel/run-live-experiment")
    def run_live_experiment(req: LiveExperimentReq) -> dict[str, Any]:
        """Run a real live parameter experiment against the persistent rich PG test spaces."""
        cat = _read_catalog()
        spaces = [s for s in (cat.get("spaces") or []) if s["space_id"] != "test_mega_all_domains"]
        if req.space_id != "all":
            spaces = [s for s in spaces if s["space_id"] == req.space_id]
        if not spaces:
            raise HTTPException(status_code=400, detail="未找到可评测的测试空间，请先载入海量测试库")

        active_rr = reranker if (req.enable_rerank and reranker is not None) else None
        ret = PostgresHybridRetriever(
            store,
            reranker=active_rr,
            rerank_min_prob=req.rerank_min_prob,
            abstain_rerank_threshold=req.abstain_threshold,
        )
        # Build synthetic dataset view pointing to persistent test_* space IDs
        questions: list[dict[str, Any]] = []
        for s in spaces:
            for q in s.get("sample_questions") or []:
                qc = dict(q)
                qc["space_id"] = s["space_id"]
                questions.append(qc)
        if not questions:
            raise HTTPException(status_code=400, detail="当前空间没有关联的评测题集")

        t0 = time.perf_counter()
        outs: dict[str, dict[str, Any]] = {}
        latencies: list[float] = []
        for q in questions:
            qt0 = time.perf_counter()
            outs[q["question_id"]] = _evaluate_merged_question(ret, q, top_k=req.top_k)
            latencies.append((time.perf_counter() - qt0) * 1000)

        scored = score_run({"questions": questions}, outs, split="all")
        total_sec = round(time.perf_counter() - t0, 2)
        exp = {
            "exp_id": new_id("exp"),
            "name": req.name or "在线调参实验",
            "kind": "live_custom",
            "timestamp": beijing_now_iso(),
            "duration_sec": total_sec,
            "avg_latency_ms": round(sum(latencies) / max(1, len(latencies)), 1),
            "config": {
                "space_id": req.space_id,
                "enable_rerank": req.enable_rerank and bool(active_rr),
                "rerank_min_prob": req.rerank_min_prob,
                "abstain_threshold": req.abstain_threshold,
                "top_k": req.top_k,
                "embed_model": store.embed_model_name,
            },
            "metrics": {
                "questions": scored["total_questions"],
                "hard100_recall": scored["search"]["context_group_recall"],
                "hard100_full_hit": scored["search"]["context_all_groups_hit_rate"],
                "hard100_unans": scored["unanswerable"]["abstain_rate"],
                "notes_by_date_em": scored["notes_by_date"]["exact_match"],
                "tasks_em": scored["tasks"]["exact_match"],
                "hard100_failures": scored["failure_count"],
            },
            "by_category": scored["by_category"],
            "failures": scored["failures"],
        }

        existing = _read_live_experiments()
        existing.insert(0, exp)
        existing = existing[:20]
        FLYWHEEL_DIR.mkdir(parents=True, exist_ok=True)
        LIVE_EXPERIMENTS_PATH.write_text(json.dumps(existing, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return exp

    @router.get("/flywheel/diff")
    def diff_experiments(exp_a: str = Query(default="iter1"), exp_b: str = Query(default="iter4")) -> dict[str, Any]:
        """Braintrust-style Side-by-Side Experiment Diff: Wins, Regressions, Persistent Failures & Error Heatmap."""
        all_exps = list_experiments()
        by_id = {e["exp_id"]: e for e in (all_exps["built_in"] + all_exps["custom"])}
        a = by_id.get(exp_a)
        b = by_id.get(exp_b)
        if not a or not b:
            raise HTTPException(status_code=404, detail=f"找不到实验 {exp_a} 或 {exp_b}")

        fa = {f["question_id"]: f for f in a.get("failures") or []}
        fb = {f["question_id"]: f for f in b.get("failures") or []}
        wins = [fa[qid] for qid in sorted(set(fa) - set(fb))]
        regressions = [fb[qid] for qid in sorted(set(fb) - set(fa))]
        still_failing = [fb[qid] for qid in sorted(set(fa) & set(fb))]

        # Error taxonomy heatmap for Experiment B (category x failure_type)
        heatmap: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
        for f in fb.values():
            heatmap[str(f.get("category") or "other")][str(f.get("failure_type") or "other")] += 1

        ma, mb = a.get("metrics") or {}, b.get("metrics") or {}
        return {
            "exp_a": {"exp_id": a["exp_id"], "name": a["name"], "metrics": ma},
            "exp_b": {"exp_id": b["exp_id"], "name": b["name"], "metrics": mb},
            "deltas": {
                "recall_delta": round((mb.get("hard100_recall", 0) - ma.get("hard100_recall", 0)) * 100, 2),
                "full_hit_delta": round((mb.get("hard100_full_hit", 0) - ma.get("hard100_full_hit", 0)) * 100, 2),
                "unans_delta": round((mb.get("hard100_unans", 0) - ma.get("hard100_unans", 0)) * 100, 2),
                "failures_delta": int(mb.get("hard100_failures", 0)) - int(ma.get("hard100_failures", 0)),
            },
            "counts": {"wins": len(wins), "regressions": len(regressions), "still_failing": len(still_failing)},
            "wins": wins,
            "regressions": regressions,
            "still_failing": still_failing,
            "heatmap": {k: dict(v) for k, v in heatmap.items()},
        }

    return router
