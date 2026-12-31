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

from memory.calendar_store import CalendarStore
from memory.flywheel_pool import FlywheelPool, classify_memory_domain
from memory.models import PermissionDeniedError, StaleSourceRevisionError, VersionConflictError, new_id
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


class V1TaskItemUpdate(BaseModel):
    memory_id: str
    action: str = Field(default="complete_task", pattern="^(complete_task|cancel_task|reopen_task|update_quadrant|update)$")
    title: str = ""
    summary: str = ""
    due_at: str | None = None
    quadrant: str | None = None
    importance: int | None = Field(default=None, ge=1, le=5)
    urgency: int | None = Field(default=None, ge=1, le=5)
    blockers: list[str] | None = None
    progress_note: str = ""
    close_reason: str = ""
    expected_version: int | None = None


class V1TasksBatchReq(BaseModel):
    space_id: str = ""
    updates: list[V1TaskItemUpdate] = Field(min_length=1, max_length=30)


class V1EditMemoryReq(BaseModel):
    space_id: str = ""
    action: str = Field(default="update", pattern="^(update|archive|restore)$")
    title: str = ""
    summary: str = ""
    payload_patch: dict[str, Any] = Field(default_factory=dict)
    lock_for_user: bool = True
    expected_version: int | None = None


class V1EditNoteReq(BaseModel):
    space_id: str = ""
    new_content: str
    re_extract: bool = True
    idempotency_key: str = ""


class V1ForgetNoteReq(BaseModel):
    space_id: str = ""
    span_to_forget: str = ""


class V1ConsolidatePrefsReq(BaseModel):
    space_id: str = ""
    force: bool = True


class V1PortraitRefreshReq(BaseModel):
    space_id: str = ""
    force: bool = True
    reset_locks: bool = False


class V1PortraitEditReq(BaseModel):
    space_id: str = ""
    action: str = Field(default="update", pattern="^(update|delete|add)$")
    target: str = Field(pattern="^(headline|section|trait)$")
    section_id: str = ""
    label: str = ""
    content: str = ""
    trait: str = ""


class V1DiagnoseReq(BaseModel):
    space_id: str = ""
    memory_domain: str = ""


class V1CalendarCreateReq(BaseModel):
    space_id: str = ""
    title: str
    start_at: str
    end_at: str = ""
    notes: str = ""
    location: str = ""
    all_day: bool = False
    quadrant: str = "Q2"


class V1CalendarUpdateReq(BaseModel):
    space_id: str = ""
    title: str | None = None
    start_at: str | None = None
    end_at: str | None = None
    notes: str | None = None
    location: str | None = None
    all_day: bool | None = None
    quadrant: str | None = None
    status: str | None = None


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
    pipeline=None,
    preference_organizer=None,
    user_portrait_organizer=None,
    calendar_store: CalendarStore | None = None,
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
            if memory_type:
                m_rows = conn.execute(
                    text(
                        "SELECT * FROM memories m WHERE m.space_id = :sid AND m.status != 'forgotten' "
                        "AND m.memory_type = :mt "
                        "ORDER BY (CASE WHEN m.current_version >= 2 THEN 0 ELSE 1 END), m.updated_at DESC LIMIT :lim"
                    ),
                    {"sid": sid, "mt": memory_type, "lim": int(limit)},
                ).mappings().all()
            else:
                # Balanced round-robin across all 4 domains so episodic/preference/semantic/task all show up cleanly.
                m_rows = conn.execute(
                    text(
                        "SELECT * FROM ("
                        "  SELECT m.*, ROW_NUMBER() OVER ("
                        "    PARTITION BY m.memory_type "
                        "    ORDER BY (CASE WHEN m.current_version >= 2 THEN 0 ELSE 1 END), m.updated_at DESC"
                        "  ) AS _rn "
                        "  FROM memories m WHERE m.space_id = :sid AND m.status != 'forgotten'"
                        ") sub "
                        "ORDER BY sub._rn ASC, (CASE WHEN sub.current_version >= 2 THEN 0 ELSE 1 END), sub.updated_at DESC "
                        "LIMIT :lim"
                    ),
                    {"sid": sid, "lim": int(limit)},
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
    def v1_flywheel_diagnose(request: Request, req: V1DiagnoseReq | None = None, space_id: str = "") -> dict[str, Any]:
        sid = (req.space_id if req else "") or space_id
        dom = req.memory_domain if req else ""
        tenant_auth.authenticate(
            request.headers.get("authorization", ""), requested_space_id=sid, action="write"
        )
        res = flywheel_pool.diagnose(trigger="manual", memory_domain=dom)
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

    # ==================== DIRECT MUTATION & CRUD ENDPOINTS ====================

    @router.post("/tasks/batch")
    def v1_batch_update_tasks(req: V1TasksBatchReq, request: Request) -> dict[str, Any]:
        """Batch complete / cancel / reopen / reschedule tasks strictly inside user's space."""
        ident = tenant_auth.authenticate(
            request.headers.get("authorization", ""), requested_space_id=req.space_id, action="write"
        )
        if pipeline is None:
            raise HTTPException(status_code=503, detail="write pipeline not configured")
        sid = ident.space_id
        quad_map = {
            "Q1": "Q1_do_first",
            "Q2": "Q2_schedule",
            "Q3": "Q3_delegate",
            "Q4": "Q4_eliminate",
        }
        results: list[dict[str, Any]] = []
        succeeded = 0
        for item in req.updates:
            mid = item.memory_id.strip()
            try:
                with store.read_conn() as conn:
                    row = conn.execute(
                        text("SELECT id, space_id, memory_type, title, current_version, scope_json FROM memories WHERE id = :mid"),
                        {"mid": mid},
                    ).mappings().one_or_none()
                if row is None:
                    results.append({"memory_id": mid, "ok": False, "error": "任务不存在"})
                    continue
                if str(row["space_id"]) != sid:
                    results.append({"memory_id": mid, "ok": False, "error": "无权操作其他空间的任务"})
                    continue
                if str(row["memory_type"]) != "task":
                    results.append({"memory_id": mid, "ok": False, "error": "该记录不是任务类型，请改用记忆编辑工具"})
                    continue

                ver = item.expected_version if item.expected_version is not None else int(row["current_version"])
                patch: dict[str, Any] = {}
                if item.due_at is not None:
                    patch["due_at"] = item.due_at
                if item.quadrant:
                    q_key = item.quadrant.strip().upper()
                    patch["quadrant"] = quad_map.get(q_key, item.quadrant.strip())
                if item.importance is not None:
                    patch["importance"] = int(item.importance)
                if item.urgency is not None:
                    patch["urgency"] = int(item.urgency)
                if item.blockers is not None:
                    patch["blockers"] = list(item.blockers)
                if item.close_reason:
                    patch["close_reason"] = item.close_reason.strip()
                if item.progress_note.strip():
                    existing_scope = row["scope_json"] if isinstance(row["scope_json"], dict) else {}
                    existing_payload = existing_scope.get("payload") if isinstance(existing_scope.get("payload"), dict) else {}
                    notes_list = list(existing_payload.get("progress_notes") or [])
                    notes_list.append(item.progress_note.strip())
                    patch["progress_notes"] = notes_list

                out = pipeline.mutate(
                    sid,
                    "manual",
                    mid,
                    expected_version=ver,
                    action=item.action,
                    title=item.title,
                    summary=item.summary,
                    payload_patch=patch or None,
                    lock_for_user=True,
                )
                card = out.card
                succeeded += 1
                results.append({
                    "memory_id": mid,
                    "ok": True,
                    "status": out.status,
                    "title": card.title if card else str(row["title"]),
                    "task_status": card.task_status if card else "",
                    "close_reason": (card.payload or {}).get("close_reason", "") if card else "",
                    "quadrant": (card.payload or {}).get("quadrant", "") if card else "",
                    "version": card.version if card else ver + 1,
                })
            except (VersionConflictError, PermissionDeniedError, ValueError, StaleSourceRevisionError) as exc:
                results.append({"memory_id": mid, "ok": False, "error": str(exc)})
        return {"ok": succeeded > 0, "space_id": sid, "updated": succeeded, "total": len(req.updates), "results": results}

    @router.patch("/memories/{memory_id}")
    def v1_edit_memory(memory_id: str, req: V1EditMemoryReq, request: Request) -> dict[str, Any]:
        """Directly edit, archive, or restore any structured memory card (preference / profile fact / episodic)."""
        ident = tenant_auth.authenticate(
            request.headers.get("authorization", ""), requested_space_id=req.space_id, action="write"
        )
        if pipeline is None:
            raise HTTPException(status_code=503, detail="write pipeline not configured")
        sid = ident.space_id
        with store.read_conn() as conn:
            row = conn.execute(
                text("SELECT id, space_id, memory_type, current_version FROM memories WHERE id = :mid"),
                {"mid": memory_id},
            ).mappings().one_or_none()
        if row is None:
            raise HTTPException(status_code=404, detail=f"记忆卡 {memory_id} 不存在")
        if str(row["space_id"]) != sid:
            raise HTTPException(status_code=403, detail="无权操作其他空间的记忆卡")

        ver = req.expected_version if req.expected_version is not None else int(row["current_version"])
        try:
            out = pipeline.mutate(
                sid,
                "manual",
                memory_id,
                expected_version=ver,
                action=req.action,
                title=req.title,
                summary=req.summary,
                payload_patch=req.payload_patch or None,
                lock_for_user=req.lock_for_user,
            )
        except VersionConflictError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except PermissionDeniedError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except (ValueError, StaleSourceRevisionError) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        # If a preference card changed, refresh preference theme projection in background/sync if fast
        if str(row["memory_type"]) == "preference" and preference_organizer is not None:
            try:
                preference_organizer.consolidate(sid, force=True, trigger="manual_edit")
            except Exception:
                pass

        return {
            "ok": True,
            "space_id": sid,
            "status": out.status,
            "message": out.message,
            "memory": out.card.to_dict() if out.card else None,
        }

    @router.get("/notes")
    def v1_list_notes(
        request: Request,
        space_id: str = "",
        q: str = "",
        start: str = "",
        end: str = "",
        limit: int = Query(default=30, ge=1, le=100),
    ) -> dict[str, Any]:
        """List or keyword-search raw notes strictly inside user's space so DSH can locate note_id before edit/forget."""
        ident = tenant_auth.authenticate(
            request.headers.get("authorization", ""), requested_space_id=space_id, action="read"
        )
        sid = ident.space_id
        with store.read_conn() as conn:
            clauses = ["space_id = :sid", "is_forgotten = FALSE"]
            params: dict[str, Any] = {"sid": sid, "lim": int(limit)}
            if q.strip():
                clauses.append("text ILIKE :kw")
                params["kw"] = f"%{q.strip()}%"
            if start.strip():
                clauses.append("created_at >= CAST(:st AS timestamptz)")
                params["st"] = start.strip()
            if end.strip():
                clauses.append("created_at < CAST(:ed AS timestamptz)")
                params["ed"] = end.strip()
            rows = conn.execute(
                text(f"SELECT * FROM notes WHERE {' AND '.join(clauses)} ORDER BY created_at DESC LIMIT :lim"),
                params,
            ).mappings().all()
            notes = [mapping_to_note(r).to_dict() for r in rows]
        return {
            "ok": True,
            "space_id": sid,
            "total": len(notes),
            "notes": [
                {
                    "note_id": n["note_id"],
                    "content": n.get("visible_content") or n.get("content") or "",
                    "revision": n.get("revision", 1),
                    "event_time": n.get("event_time", ""),
                    "created_at": n.get("created_at", ""),
                }
                for n in notes
            ],
        }

    @router.put("/notes/{note_id}")
    def v1_edit_note(note_id: str, req: V1EditNoteReq, request: Request) -> dict[str, Any]:
        """Edit an original raw note and re-extract derived memory cards."""
        ident = tenant_auth.authenticate(
            request.headers.get("authorization", ""), requested_space_id=req.space_id, action="write"
        )
        if pipeline is None:
            raise HTTPException(status_code=503, detail="write pipeline not configured")
        sid = ident.space_id
        with store.read_conn() as conn:
            row = conn.execute(
                text("SELECT id, space_id, is_forgotten FROM notes WHERE id = :nid"),
                {"nid": note_id},
            ).mappings().one_or_none()
        if row is None:
            raise HTTPException(status_code=404, detail=f"原话笔记 {note_id} 不存在")
        if str(row["space_id"]) != sid:
            raise HTTPException(status_code=403, detail="无权修改其他空间的原话笔记")
        if bool(row["is_forgotten"]):
            raise HTTPException(status_code=400, detail="已遗忘的笔记不可再修改")

        try:
            receipt = pipeline.receive(
                sid,
                req.new_content,
                user_id=ident.user_id,
                idempotency_key=req.idempotency_key or new_id("dsh_edit"),
                edit_id=note_id,
                re_extract=req.re_extract,
            )
        except PermissionDeniedError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return {"ok": True, "space_id": sid, "status": "accepted", **receipt}

    @router.post("/notes/{note_id}/forget")
    def v1_forget_note(note_id: str, req: V1ForgetNoteReq, request: Request) -> dict[str, Any]:
        """Forget an entire raw note or redact a specific span, cascading cleanup to derived memory cards."""
        ident = tenant_auth.authenticate(
            request.headers.get("authorization", ""), requested_space_id=req.space_id, action="write"
        )
        if pipeline is None:
            raise HTTPException(status_code=503, detail="write pipeline not configured")
        sid = ident.space_id
        with store.read_conn() as conn:
            row = conn.execute(
                text("SELECT id, space_id FROM notes WHERE id = :nid"),
                {"nid": note_id},
            ).mappings().one_or_none()
        if row is None:
            raise HTTPException(status_code=404, detail=f"原话笔记 {note_id} 不存在")
        if str(row["space_id"]) != sid:
            raise HTTPException(status_code=403, detail="无权遗忘其他空间的原话笔记")
        try:
            out = pipeline.mutate(sid, "forget", note_id, span_to_forget=req.span_to_forget)
        except PermissionDeniedError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        if preference_organizer is not None:
            try:
                preference_organizer.consolidate(sid, force=True, trigger="forget_note")
            except Exception:
                pass
        return {"ok": True, "space_id": sid, **out}

    @router.post("/preferences/consolidate")
    def v1_consolidate_preferences(req: V1ConsolidatePrefsReq, request: Request) -> dict[str, Any]:
        ident = tenant_auth.authenticate(
            request.headers.get("authorization", ""), requested_space_id=req.space_id, action="write"
        )
        if preference_organizer is None:
            raise HTTPException(status_code=503, detail="preference organizer not configured")
        proj = preference_organizer.consolidate(ident.space_id, force=req.force, trigger="manual")
        return {"ok": True, "space_id": ident.space_id, **proj}

    @router.post("/portrait/refresh")
    def v1_refresh_portrait(req: V1PortraitRefreshReq, request: Request) -> dict[str, Any]:
        ident = tenant_auth.authenticate(
            request.headers.get("authorization", ""), requested_space_id=req.space_id, action="write"
        )
        if user_portrait_organizer is None:
            raise HTTPException(status_code=503, detail="user portrait organizer not configured")
        try:
            proj = user_portrait_organizer.refresh(
                ident.space_id, force=req.force, reset_locks=req.reset_locks, trigger="manual"
            )
        except Exception as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc
        return {"ok": True, "portrait": proj}

    @router.post("/portrait/edit")
    def v1_edit_portrait(req: V1PortraitEditReq, request: Request) -> dict[str, Any]:
        ident = tenant_auth.authenticate(
            request.headers.get("authorization", ""), requested_space_id=req.space_id, action="write"
        )
        if user_portrait_organizer is None:
            raise HTTPException(status_code=503, detail="user portrait organizer not configured")
        proj = user_portrait_organizer.edit_portrait(
            ident.space_id,
            action=req.action,
            target=req.target,
            section_id=req.section_id,
            label=req.label,
            content=req.content,
            trait=req.trait,
        )
        return {"ok": True, "portrait": proj}

    # ==================== UNIFIED CALENDAR (EVENTS + TIMED TASKS) ====================

    @router.get("/calendar")
    def v1_list_calendar(
        request: Request,
        start: str = Query(...),
        end: str = Query(...),
        space_id: str = "",
    ) -> dict[str, Any]:
        ident = tenant_auth.authenticate(
            request.headers.get("authorization", ""), requested_space_id=space_id, action="read"
        )
        if calendar_store is None:
            raise HTTPException(status_code=503, detail="calendar store not configured")
        cards, _ = retriever.query_tasks(ident.space_id, task_status="all", subjects={"user"}, limit=120)
        try:
            out = calendar_store.list_unified(ident.space_id, start_iso=start, end_iso=end, timed_tasks=cards)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return {"ok": True, **out}

    @router.post("/calendar", status_code=201)
    def v1_create_calendar_event(req: V1CalendarCreateReq, request: Request) -> dict[str, Any]:
        ident = tenant_auth.authenticate(
            request.headers.get("authorization", ""), requested_space_id=req.space_id, action="write"
        )
        if calendar_store is None:
            raise HTTPException(status_code=503, detail="calendar store not configured")
        try:
            ev = calendar_store.create_event(
                ident.space_id,
                title=req.title,
                start_at=req.start_at,
                end_at=req.end_at,
                notes=req.notes,
                location=req.location,
                all_day=req.all_day,
                quadrant=req.quadrant,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return {"ok": True, "item": ev}

    @router.patch("/calendar/{item_id}")
    def v1_update_calendar_item(item_id: str, req: V1CalendarUpdateReq, request: Request) -> dict[str, Any]:
        ident = tenant_auth.authenticate(
            request.headers.get("authorization", ""), requested_space_id=req.space_id, action="write"
        )
        if calendar_store is None:
            raise HTTPException(status_code=503, detail="calendar store not configured")
        sid = ident.space_id
        # 1. Dedicated calendar event (`cal_*`)
        if item_id.startswith("cal_"):
            try:
                ev = calendar_store.update_event(sid, item_id, req.model_dump(exclude_none=True))
            except ValueError as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from exc
            if ev is None:
                raise HTTPException(status_code=404, detail=f"日程 {item_id} 不存在")
            return {"ok": True, "item": ev}

        # 2. Scheduled task memory projected onto the calendar
        if pipeline is None:
            raise HTTPException(status_code=503, detail="write pipeline not configured")
        with store.read_conn() as conn:
            row = conn.execute(
                text("SELECT id, space_id, memory_type, current_version FROM memories WHERE id = :mid"),
                {"mid": item_id},
            ).mappings().one_or_none()
        if row is None or str(row["space_id"]) != sid:
            raise HTTPException(status_code=404, detail=f"日程或任务 {item_id} 不存在")
        ver = int(row["current_version"])
        quad_map = {"Q1": "Q1_do_first", "Q2": "Q2_schedule", "Q3": "Q3_delegate", "Q4": "Q4_eliminate"}
        action = "update_quadrant"
        if req.status == "done":
            action = "complete_task"
        elif req.status == "cancelled":
            action = "cancel_task"
        elif req.status == "scheduled":
            action = "reopen_task"
        patch: dict[str, Any] = {}
        if req.start_at:
            patch["due_at"] = req.start_at
        if req.quadrant:
            patch["quadrant"] = quad_map.get(req.quadrant.upper(), req.quadrant)
        if req.location is not None:
            patch["location"] = req.location
        out = pipeline.mutate(
            sid,
            "manual",
            item_id,
            expected_version=ver,
            action=action,
            title=req.title or "",
            summary=req.notes or "",
            payload_patch=patch or None,
            lock_for_user=True,
        )
        return {"ok": True, "item": out.card.to_dict() if out.card else {"id": item_id}, "status": out.status}

    @router.delete("/calendar/{item_id}")
    def v1_delete_calendar_item(item_id: str, request: Request, space_id: str = "") -> dict[str, Any]:
        ident = tenant_auth.authenticate(
            request.headers.get("authorization", ""), requested_space_id=space_id, action="write"
        )
        if calendar_store is None:
            raise HTTPException(status_code=503, detail="calendar store not configured")
        if item_id.startswith("cal_"):
            ok = calendar_store.delete_event(ident.space_id, item_id)
            if not ok:
                raise HTTPException(status_code=404, detail=f"日程 {item_id} 不存在")
            return {"ok": True, "deleted": item_id}
        if pipeline is None:
            raise HTTPException(status_code=503, detail="write pipeline not configured")
        with store.read_conn() as conn:
            row = conn.execute(
                text("SELECT id, space_id, current_version FROM memories WHERE id = :mid"),
                {"mid": item_id},
            ).mappings().one_or_none()
        if row is None or str(row["space_id"]) != ident.space_id:
            raise HTTPException(status_code=404, detail=f"日程或任务 {item_id} 不存在")
        out = pipeline.mutate(
            ident.space_id,
            "manual",
            item_id,
            expected_version=int(row["current_version"]),
            action="cancel_task",
            lock_for_user=True,
        )
        return {"ok": True, "deleted": item_id, "status": out.status}

    return router
