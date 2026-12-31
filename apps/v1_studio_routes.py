"""Multi-tenant Bearer-authenticated `/api/v1/memory/*` studio routes for DSH visual plugins:
- Knowledge & provenance graph + evolved memory cards + bi-temporal timeline
- Memory card version evolution history (`v1 -> v2 -> ...`)
- Data Flywheel studio overview (online capture pool, hard cases bank, iteration metrics, AI diagnoses)
- Interactive thumbs-up/down feedback capture, manual AI diagnosis, and batch replay
"""

from __future__ import annotations

from collections import Counter
import json
from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import text

from memory.flywheel_pool import FlywheelPool
from memory.models import PermissionDeniedError
from memory.multi_tenant import TenantAuthManager
from memory.pg_evidence_store import PostgresEvidenceStore, mapping_to_card, mapping_to_note
from memory.pg_hybrid_retrieval import PostgresHybridRetriever

FLYWHEEL_DIR = Path(__file__).resolve().parents[1] / "docs" / "reports" / "flywheel"
EVAL_RESULTS_DIR = Path(__file__).resolve().parents[1] / "eval" / "results"


class V1FeedbackReq(BaseModel):
    space_id: str = ""
    question: str
    rating: str = Field(pattern="^(up|down)$")
    failure_type: str = ""
    expected_answer: str = ""
    notes: str = ""
    observed_summary: str = ""


class V1ReplayReq(BaseModel):
    space_id: str = ""
    limit: int = Field(default=15, ge=1, le=50)
    auto_resolve: bool = False


def _load_iterations_and_benchmarks() -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    iter_file = FLYWHEEL_DIR / "iterations.json"
    if iter_file.exists():
        try:
            data = json.loads(iter_file.read_text(encoding="utf-8"))
            for it in data.get("iterations") or []:
                hd = (it.get("tracetodo_zh100_hard") or {}).get("all") or {}
                zh = (it.get("tracetodo_zh100") or {}).get("all") or {}
                rows.append({
                    "id": it.get("iteration_id", ""),
                    "name": it.get("name", ""),
                    "kind": "iteration",
                    "recall": round(float(hd.get("search", {}).get("context_group_recall", 0)) * 100, 1),
                    "full_hit": round(float(hd.get("search", {}).get("context_all_groups_hit_rate", 0)) * 100, 1),
                    "abstain": round(float(hd.get("unanswerable", {}).get("abstain_rate", 0)) * 100, 1),
                    "zh_recall": round(float(zh.get("search", {}).get("context_group_recall", 0)) * 100, 1),
                    "failures": int(hd.get("failure_count", 0)),
                })
        except Exception:
            pass

    for fname, exp_id, label in [
        ("pref_stress_300_report.json", "pref_stress_300", "偏好专项300题"),
        ("task_stress_300_report.json", "task_stress_300", "任务专项300题"),
    ]:
        fpath = EVAL_RESULTS_DIR / fname
        if fpath.exists():
            try:
                raw = json.loads(fpath.read_text(encoding="utf-8"))
                qa = raw.get("qa") or raw
                cases = qa.get("cases") or []
                total = int(qa.get("total") or len(cases))
                passed = int(qa.get("passed") or sum(1 for c in cases if c.get("passed")))
                raw_rate = float(qa.get("pass_rate") or (passed / total if total else 0.0))
                pct = round(raw_rate if raw_rate > 1.0 else raw_rate * 100.0, 1)
                rows.append({
                    "id": exp_id,
                    "name": label,
                    "kind": "stress_300",
                    "recall": pct,
                    "full_hit": pct,
                    "abstain": pct,
                    "zh_recall": pct,
                    "passed": passed,
                    "total": total,
                    "failures": max(0, total - passed),
                })
            except Exception:
                pass
    return rows


def _load_hard_cases_bank(sample_limit: int = 40) -> dict[str, Any]:
    bank_file = FLYWHEEL_DIR / "hard_cases_bank.jsonl"
    if not bank_file.exists():
        return {"total": 0, "categories": [], "samples": []}
    items: list[dict[str, Any]] = []
    for line in bank_file.read_text(encoding="utf-8").splitlines():
        if line.strip():
            try:
                items.append(json.loads(line))
            except Exception:
                pass
    cat_counts = Counter(str(x.get("category") or x.get("failure_type") or "other") for x in items)
    samples = [
        {
            "id": str(x.get("question_id") or x.get("id") or f"bank_{i}"),
            "question": str(x.get("question") or ""),
            "category": str(x.get("category") or "other"),
            "failure_type": str(x.get("failure_type") or ""),
            "source": str(x.get("source_iteration") or x.get("source") or "hard_bank"),
        }
        for i, x in enumerate(items[:sample_limit], 1)
    ]
    return {
        "total": len(items),
        "categories": [{"name": k, "count": v} for k, v in cat_counts.most_common(12)],
        "samples": samples,
    }


def build_v1_studio_router(
    store: PostgresEvidenceStore,
    retriever: PostgresHybridRetriever,
    tenant_auth: TenantAuthManager,
    flywheel_pool: FlywheelPool,
    *,
    replay_ask_fn=None,
) -> APIRouter:
    router = APIRouter(prefix="/api/v1/memory", tags=["v1-studio"])

    @router.get("/graph")
    def v1_memory_graph(
        request: Request,
        space_id: str = "",
        limit: int = Query(default=55, ge=10, le=120),
        memory_type: str = "",
    ) -> dict[str, Any]:
        ident = tenant_auth.authenticate(
            request.headers.get("authorization", ""), requested_space_id=space_id, action="read"
        )
        sid = ident.space_id

        with store.read_conn() as conn:
            t_sql = "AND m.memory_type = :mt" if memory_type else ""
            params: dict[str, Any] = {"sid": sid, "lim": int(limit)}
            if memory_type:
                params["mt"] = memory_type

            m_rows = conn.execute(
                text(
                    f"SELECT * FROM memories m WHERE m.space_id = :sid AND m.status != 'forgotten' {t_sql} "
                    "ORDER BY (CASE WHEN m.current_version >= 2 THEN 0 ELSE 1 END), m.updated_at DESC LIMIT :lim"
                ),
                params,
            ).mappings().all()
            cards = [mapping_to_card(conn, r) for r in m_rows]

            # Total active breakdown for accurate graph stats
            dist_rows = conn.execute(
                text(
                    "SELECT memory_type, COUNT(*) AS cnt, "
                    "SUM(CASE WHEN current_version >= 2 THEN 1 ELSE 0 END) AS evolved "
                    "FROM memories WHERE space_id = :sid AND status != 'forgotten' GROUP BY memory_type"
                ),
                {"sid": sid},
            ).mappings().all()

            note_ids = {ev.note_id for c in cards for ev in c.evidences}
            notes_map: dict[str, dict[str, Any]] = {}
            if note_ids:
                n_rows = conn.execute(
                    text("SELECT * FROM notes WHERE space_id = :sid AND id = ANY(:nids)"),
                    {"sid": sid, "nids": list(note_ids)},
                ).mappings().all()
                for nr in n_rows:
                    nd = mapping_to_note(nr).to_dict()
                    notes_map[nd["note_id"]] = nd

        nodes: list[dict[str, Any]] = []
        edges: list[dict[str, Any]] = []
        seen_clusters: set[str] = set()
        timeline: list[dict[str, Any]] = []
        evolved: list[dict[str, Any]] = []

        type_label = {
            "preference": "个人偏好",
            "task": "四象限待办",
            "semantic": "事实档案",
            "episodic": "事件经历",
        }

        for c in cards:
            cluster_name = type_label.get(c.memory_type, c.memory_type)
            cid = f"cluster:{c.memory_type}"
            if cid not in seen_clusters:
                seen_clusters.add(cid)
                nodes.append({
                    "id": cid,
                    "kind": "cluster",
                    "memory_type": c.memory_type,
                    "label": cluster_name,
                })

            node_obj = {
                "id": c.memory_id,
                "kind": "memory",
                "memory_type": c.memory_type,
                "label": c.title[:24],
                "title": c.title,
                "summary": c.summary,
                "version": c.version,
                "status": c.status,
                "event_time": c.event_time,
                "created_at": c.created_at,
                "updated_at": c.updated_at,
                "tags": list(c.tags),
                "evidence_count": len(c.evidences),
            }
            nodes.append(node_obj)
            edges.append({"source": cid, "target": c.memory_id, "kind": "belongs_to"})

            for ev in c.evidences[:2]:
                if ev.note_id in notes_map:
                    edges.append({
                        "source": c.memory_id,
                        "target": ev.note_id,
                        "kind": "supported_by",
                        "rev": ev.note_revision,
                    })

            t_item = {
                "id": c.memory_id,
                "title": c.title,
                "summary": c.summary,
                "memory_type": c.memory_type,
                "version": c.version,
                "event_time": c.event_time,
                "created_at": c.created_at,
                "updated_at": c.updated_at,
                "evidence_count": len(c.evidences),
            }
            timeline.append(t_item)
            if c.version >= 2:
                evolved.append(t_item)

        used_note_ids = {e["target"] for e in edges if e["kind"] == "supported_by"}
        for nid in used_note_ids:
            nd = notes_map.get(nid)
            if not nd:
                continue
            nodes.append({
                "id": nid,
                "kind": "note",
                "label": (nd.get("content") or "")[:20],
                "content": nd.get("content") or "",
                "revision": nd.get("revision", 1),
                "event_time": nd.get("event_time", ""),
                "created_at": nd.get("created_at", ""),
            })

        timeline.sort(key=lambda x: x.get("updated_at") or x.get("event_time") or x.get("created_at") or "", reverse=True)
        evolved.sort(key=lambda x: (int(x.get("version") or 1), x.get("updated_at") or ""), reverse=True)

        type_counts = {str(r["memory_type"]): int(r["cnt"] or 0) for r in dist_rows}
        evolved_total = sum(int(r["evolved"] or 0) for r in dist_rows)

        return {
            "ok": True,
            "space_id": sid,
            "counts": {
                "memories_shown": len(cards),
                "memories_total": sum(type_counts.values()),
                "evolved_total": evolved_total,
                "notes": len(used_note_ids),
                "clusters": len(seen_clusters),
                "edges": len(edges),
                "by_type": type_counts,
            },
            "nodes": nodes,
            "edges": edges,
            "timeline": timeline[:35],
            "evolved": evolved[:24],
        }

    @router.get("/memories/{memory_id}/history")
    def v1_memory_history(memory_id: str, request: Request, space_id: str = "") -> dict[str, Any]:
        ident = tenant_auth.authenticate(
            request.headers.get("authorization", ""), requested_space_id=space_id, action="read"
        )
        try:
            versions = retriever.get_memory_history(ident.space_id, memory_id)
        except PermissionDeniedError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        return {"ok": True, "space_id": ident.space_id, "memory_id": memory_id, "versions": versions}

    @router.get("/flywheel")
    def v1_flywheel_overview(request: Request, space_id: str = "") -> dict[str, Any]:
        ident = tenant_auth.authenticate(
            request.headers.get("authorization", ""), requested_space_id=space_id, action="read"
        )
        pool_summary = flywheel_pool.status_summary()
        diagnoses = flywheel_pool.read_diagnoses()[:5]
        all_cases = list(reversed(flywheel_pool.read_all()))
        # Filter online cases to user's space unless owner/admin
        visible_cases = (
            all_cases
            if ident.role in ("admin", "owner")
            else [c for c in all_cases if str(c.get("space_id") or "") == ident.space_id]
        )
        return {
            "ok": True,
            "space_id": ident.space_id,
            "pool": pool_summary,
            "recent_diagnoses": diagnoses,
            "online_cases": visible_cases[:50],
            "feedback_stats": {
                "total": len(visible_cases),
                "positive": sum(1 for x in visible_cases if x.get("rating") == "up"),
                "negative": sum(1 for x in visible_cases if x.get("rating") == "down"),
                "open": sum(1 for x in visible_cases if x.get("status") == "open_golden_case"),
            },
            "iterations": _load_iterations_and_benchmarks(),
            "hard_cases_bank": _load_hard_cases_bank(sample_limit=45),
        }

    @router.post("/feedback")
    def v1_submit_feedback(req: V1FeedbackReq, request: Request) -> dict[str, Any]:
        ident = tenant_auth.authenticate(
            request.headers.get("authorization", ""), requested_space_id=req.space_id, action="write"
        )
        out = flywheel_pool.capture(
            space_id=ident.space_id,
            question=req.question,
            rating=req.rating,
            source="human_down" if req.rating == "down" else "human_up",
            failure_type=req.failure_type,
            expected_answer=req.expected_answer,
            notes=req.notes,
            observed_summary=req.observed_summary,
        )
        return {"ok": True, **out}

    @router.post("/flywheel/diagnose")
    def v1_flywheel_diagnose(request: Request, space_id: str = "") -> dict[str, Any]:
        tenant_auth.authenticate(
            request.headers.get("authorization", ""), requested_space_id=space_id, action="write"
        )
        res = flywheel_pool.diagnose(trigger="manual")
        return {"ok": True, **res, "pool": flywheel_pool.status_summary()}

    @router.post("/flywheel/replay")
    def v1_flywheel_replay(req: V1ReplayReq, request: Request) -> dict[str, Any]:
        tenant_auth.authenticate(
            request.headers.get("authorization", ""), requested_space_id=req.space_id, action="write"
        )
        if replay_ask_fn is None:
            raise HTTPException(status_code=503, detail="replay runner not configured")
        res = flywheel_pool.replay_open(replay_ask_fn, limit=req.limit, auto_resolve=req.auto_resolve)
        return {"ok": True, **res, "pool": flywheel_pool.status_summary()}

    return router
