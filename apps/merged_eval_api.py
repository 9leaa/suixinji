"""Local FastAPI server + Memory Observability Console backed by PostgreSQL + pgvector."""

from __future__ import annotations

from collections import deque
from pathlib import Path
import json
import os
import time
from typing import Any

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.exc import OperationalError

from apps.flywheel_studio_routes import build_studio_router
from apps.qa_router import build_agent_router
from core.time_tools import beijing_now_iso
from memory.models import PermissionDeniedError, StaleSourceRevisionError, VersionConflictError, new_id
from memory.pg_evidence_engine import PostgresMergedMemoryEngine
from memory.pg_evidence_store import PostgresEvidenceStore, mappings_to_cards, mapping_to_note
from memory.pg_hybrid_retrieval import PostgresHybridRetriever
from memory.semantic_embedder import NeuralUnavailable, PluggableEmbedder, PluggableReranker

PG_URL = os.getenv("TRACETODO_EVAL_PG_URL") or os.getenv("DATABASE_URL") or (
    "postgresql+psycopg://suixinji:suixinji_eval_pw@127.0.0.1:5439/suixinji_eval"
)
CONSOLE_HTML_PATH = Path(__file__).resolve().parent / "memory_console.html"
FLYWHEEL_DIR = Path(__file__).resolve().parents[1] / "docs" / "reports" / "flywheel"

_embed_url = os.getenv("TRACETODO_EMBED_URL", "").strip()
_rerank_url = os.getenv("TRACETODO_RERANK_URL", "").strip() or _embed_url
_embedder = PluggableEmbedder(embed_url=_embed_url) if _embed_url else None
_reranker = PluggableReranker(rerank_url=_rerank_url) if _rerank_url else None

_distributed = os.getenv("TRACETODO_DISTRIBUTED") == "1"
_db_engine = None
if _distributed:
    from core.settings import DATABASE_URL
    from infrastructure.database import get_engine
    from memory.distributed_write import Conflict, Pipeline

    if PG_URL != os.environ["DATABASE_URL"] or PG_URL != DATABASE_URL:
        raise RuntimeError("Distributed API and workers must share DATABASE_URL")
    # Use the same pool budget and connection lifecycle as the write workers.
    _db_engine = get_engine("memory-api")

store = PostgresEvidenceStore(PG_URL, embedder=_embedder, reranker=_reranker, engine=_db_engine)
engine = PostgresMergedMemoryEngine(store)
retriever = PostgresHybridRetriever(store, reranker=_reranker)
pipeline = Pipeline(store) if _distributed else None

_TRACE_LOG: deque[dict[str, Any]] = deque(maxlen=100)


def _record_trace(space_id: str, operation: str, user_input: str, stages: list[dict[str, Any]], total_ms: float, result_summary: str) -> dict[str, Any]:
    entry = {
        "trace_id": new_id("tr"),
        "timestamp": beijing_now_iso(),
        "space_id": space_id,
        "operation": operation,
        "input": user_input,
        "total_duration_ms": round(total_ms, 2),
        "result_summary": result_summary,
        "stages": stages,
    }
    # A replica cannot revoke raw traces cached by another API process.
    # Keep only timing and operation metadata in the shared history view.
    _TRACE_LOG.appendleft({
        **entry, "input": "",
        "stages": [{key: st[key] for key in ("stage", "kind", "start_ms", "duration_ms") if key in st} for st in stages],
    })
    return entry


app = FastAPI(title="记忆工作台 · 埋点与阶段观测", version="0.4.0")
if pipeline is not None:
    # Full traces and evidence repeat many of the same spans on the WAN hop.
    app.add_middleware(GZipMiddleware, minimum_size=2048, compresslevel=1)
_STATIC_DIR = Path(__file__).resolve().parent / "static"
_STATIC_DIR.mkdir(parents=True, exist_ok=True)
app.mount("/static", StaticFiles(directory=str(_STATIC_DIR)), name="static")
app.include_router(build_studio_router(store, _reranker))


class RecordNoteReq(BaseModel):
    space_id: str = "demo"
    content: str
    user_id: str = "owner"
    event_time: str = ""
    idempotency_key: str = ""


class EditNoteReq(BaseModel):
    idempotency_key: str = ""
    review_inbox_id: str = ""
    space_id: str = "demo"
    new_content: str
    re_extract: bool = True


class ForgetNoteReq(BaseModel):
    space_id: str = "demo"
    span_to_forget: str = ""


class ManualUpdateReq(BaseModel):
    space_id: str = "demo"
    expected_version: int
    action: str = Field(default="update")
    title: str = ""
    summary: str = ""
    payload_patch: dict[str, Any] = Field(default_factory=dict)
    lock_for_user: bool = True


@app.exception_handler(OperationalError)
async def database_unavailable(request, exc):
    return JSONResponse({"detail": "database unavailable"}, status_code=503, headers={"Retry-After": "2"})


@app.exception_handler(NeuralUnavailable)
async def unavailable(request, exc):
    return JSONResponse({"detail": str(exc)}, status_code=503)


@app.get("/", response_class=HTMLResponse)
def console_page() -> HTMLResponse:
    if not CONSOLE_HTML_PATH.exists():
        return HTMLResponse("<h3>Console HTML not built yet.</h3>", status_code=200)
    return HTMLResponse(CONSOLE_HTML_PATH.read_text(encoding="utf-8"))


@app.get("/health")
def health() -> dict[str, Any]:
    return {
        "status": "ok",
        "backend": "postgresql+pgvector",
        "distributed": pipeline is not None,
        "embed_backend": getattr(store.embedder, "active_backend", "offline_hash"),
        "embed_model": store.embed_model_name,
        "rerank_active": bool(_reranker and _reranker.active),
        "rerank_model": getattr(_reranker, "active_model", "none") if _reranker else "none",
    }


@app.get("/api/overview")
def overview(space_id: str = "demo") -> dict[str, Any]:
    with store.read_conn() as conn:
        n_rows = conn.execute(
            text("SELECT * FROM notes WHERE space_id = :sid ORDER BY sequence_no DESC, created_at DESC LIMIT 60"),
            {"sid": space_id},
        ).mappings().all()
        notes = [mapping_to_note(r).to_dict() for r in n_rows]
        if pipeline:
            pending = conn.execute(
                text("""SELECT n.*, e.inbox_id, e.review_reason FROM write_events e
                     JOIN notes n ON n.id=e.note_id AND n.revision=e.revision
                     WHERE e.space_id=:sid AND e.phase='pending_review' AND NOT n.is_forgotten
                     ORDER BY e.seq LIMIT 30"""), {"sid": space_id},
            ).mappings().all()
            reviews = {r["id"]: dict(mapping_to_note(r).to_dict(), review_inbox_id=r["inbox_id"],
                                     review_reason=r["review_reason"]) for r in pending}
            notes = [*reviews.values(), *(n for n in notes if n["note_id"] not in reviews)]

        m_rows = conn.execute(
            text("SELECT * FROM memories WHERE space_id = :sid AND status = 'active' ORDER BY updated_at DESC LIMIT 80"),
            {"sid": space_id},
        ).mappings().all()
        memories = [card.to_dict() for card in mappings_to_cards(conn, m_rows)]

    tasks, _ = retriever.query_tasks(space_id, task_status="all", limit=80)
    traces = [t for t in _TRACE_LOG if t["space_id"] == space_id][:25]
    return {
        "space_id": space_id,
        "engine": health(),
        "watermark": (pipeline.progress(space_id) if pipeline else None) or engine.get_space_watermark(space_id),
        "notes": notes,
        "memories": memories,
        "tasks": tasks,
        "traces": traces,
    }


@app.get("/api/memories/{memory_id}/history")
def memory_history(memory_id: str, space_id: str = "demo") -> dict[str, Any]:
    try:
        versions = retriever.get_memory_history(space_id, memory_id)
    except PermissionDeniedError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    return {"memory_id": memory_id, "versions": versions}


@app.get("/api/flywheel")
def get_flywheel_report() -> dict[str, Any]:
    """Serve multi-iteration flywheel metrics, public leaderboard curves, and mined hard cases."""
    iter_file = FLYWHEEL_DIR / "iterations.json"
    bank_file = FLYWHEEL_DIR / "hard_cases_bank.jsonl"
    if not iter_file.exists():
        return {"available": False, "iterations": [], "hard_cases": [], "gate_passed": None}
    payload = json.loads(iter_file.read_text(encoding="utf-8"))
    hard_cases: list[dict[str, Any]] = []
    if bank_file.exists():
        for line in bank_file.read_text(encoding="utf-8").splitlines():
            if line.strip():
                hard_cases.append(json.loads(line))
    return {"available": True, **payload, "hard_cases": hard_cases}


@app.get("/api/traces")
def list_traces(space_id: str = "demo", limit: int = 30) -> dict[str, Any]:
    items = [t for t in _TRACE_LOG if t["space_id"] == space_id][:limit]
    return {"total": len(items), "traces": items}


def accept(req, **kwargs):
    try:
        receipt = pipeline.receive(**req.model_dump(), **kwargs)
    except PermissionDeniedError as exc:
        raise HTTPException(403, str(exc)) from exc
    except Conflict as exc:
        raise HTTPException(409, str(exc)) from exc
    except OverflowError as exc:
        raise HTTPException(429, str(exc), headers={"Retry-After":"1"}) from exc
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    return JSONResponse(receipt, status_code=202)


@app.get("/api/writes/{inbox_id}")
def write_status(inbox_id: str, space_id: str):
    if pipeline:
        with store.read_conn() as conn:
            event = conn.execute(text("""SELECT e.note_id,e.inbox_id,e.seq AS sequence_no,e.revision,e.phase AS status,e.review_reason,
                       c.received AS note_watermark,h.applied AS memory_watermark,
                       h.first_gap AS memory_gap_sequence_no,h.first_gap IS NOT NULL AS has_memory_gap
                FROM write_events e JOIN write_counters c USING(space_id) JOIN write_heads h USING(space_id)
                WHERE e.space_id=:s AND e.inbox_id=:i"""),
                                 {"s":space_id,"i":inbox_id}).mappings().first()
        if event:
            return dict(event)
    raise HTTPException(404, "Unknown receipt")


def barrier(space_id, target):
    if not target:
        return None
    if not pipeline:
        raise HTTPException(400, "Distributed mode required")
    until = time.monotonic()+0.5
    while True:
        state = pipeline.progress(space_id)
        if not state or state["note_watermark"] < target:
            raise HTTPException(409,"Unknown sequence")
        if state["memory_watermark"] >= target:
            return state
        if time.monotonic() >= until:
            return JSONResponse({"status":"processing",**state},status_code=202)
        time.sleep(0.05)


app.include_router(build_agent_router(retriever, barrier))


@app.post("/api/notes")
def record_note(req: RecordNoteReq) -> dict[str, Any]:
    if pipeline:
        return accept(req)
    t0 = time.perf_counter()
    stages: list[dict[str, Any]] = []

    t_enq = time.perf_counter()
    queued = engine.enqueue_note(
        req.space_id,
        req.content,
        user_id=req.user_id,
        event_time=req.event_time,
        idempotency_key=req.idempotency_key,
    )
    stages.append({
        "stage": "1. 原话落库 + 入队（PG + 全文 + 向量）",
        "kind": "write",
        "duration_ms": round((time.perf_counter() - t_enq) * 1000, 2),
        "summary": f"状态={queued.extraction_status}，note_id={queued.note.note_id}，序号=#{queued.note.sequence_no}，rev={queued.note.revision}",
        "detail": {"note_id": queued.note.note_id, "sequence_no": queued.note.sequence_no, "revision": queued.note.revision, "status": queued.extraction_status},
    })

    out = queued
    if queued.extraction_status == "queued":
        t_drain = time.perf_counter()
        drained = engine.drain_space_queue(req.space_id)
        for item in drained:
            if item.note.note_id == queued.note.note_id:
                out = item
        stages.append({
            "stage": "2. FIFO 抽取 + 事务内修订校验 + 记忆演化",
            "kind": "mutate",
            "duration_ms": round((time.perf_counter() - t_drain) * 1000, 2),
            "summary": f"抽取状态={out.extraction_status}，产生 {len(out.mutations)} 条变更："
                       + ("，".join(f"{m.status}({m.card.title})" for m in out.mutations if m.card) or "无新记忆"),
            "detail": {
                "extraction_status": out.extraction_status,
                "error_message": out.error_message,
                "mutations": [
                    {
                        "status": m.status,
                        "message": m.message,
                        "memory_id": m.card.memory_id if m.card else None,
                        "title": m.card.title if m.card else None,
                        "version": m.card.version if m.card else None,
                    }
                    for m in out.mutations
                ],
            },
        })

    wm = engine.get_space_watermark(req.space_id)
    stages.append({
        "stage": "3. 空间水位推进检查",
        "kind": "gate",
        "duration_ms": 0.1,
        "summary": f"原话水位={wm['note_watermark']}，记忆水位={wm['memory_watermark']}，成功={wm['succeeded_count']}，失败={wm['failed_count']}",
        "detail": wm,
    })

    total_ms = (time.perf_counter() - t0) * 1000
    trace = _record_trace(req.space_id, "record_note", req.content, stages, total_ms, f"{out.extraction_status} / {len(out.mutations)} 条变更")
    return {
        "extraction_status": out.extraction_status,
        "note": out.note.to_dict(),
        "mutations": [
            {"status": m.status, "message": m.message, "memory": m.card.to_dict() if m.card else None}
            for m in out.mutations
        ],
        "watermark": wm,
        "trace": trace,
    }


@app.put("/api/notes/{note_id}")
def edit_note(note_id: str, req: EditNoteReq) -> dict[str, Any]:
    if pipeline:
        return accept(
            RecordNoteReq(space_id=req.space_id, content=req.new_content, idempotency_key=req.idempotency_key),
            edit_id=note_id, re_extract=req.re_extract, review_inbox_id=req.review_inbox_id,
        )
    t0 = time.perf_counter()
    try:
        note, invalidated, re_out = engine.edit_raw_note(
            req.space_id, note_id, req.new_content, re_extract=req.re_extract
        )
    except PermissionDeniedError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    total_ms = (time.perf_counter() - t0) * 1000
    stages = [
        {
            "stage": "1. 原文修订号递增 + 级联失效旧卡 & 清理向量",
            "kind": "mutate",
            "duration_ms": round(total_ms * 0.6, 2),
            "summary": f"{note_id} 升级到 rev={note.revision}，级联失效 {len(invalidated)} 张旧记忆卡",
            "detail": {"note_id": note_id, "new_revision": note.revision, "invalidated_memory_ids": invalidated},
        },
        {
            "stage": "2. 基于新修订号重新抽取",
            "kind": "write",
            "duration_ms": round(total_ms * 0.4, 2),
            "summary": "未触发重抽取" if re_out is None else f"重抽取完成，写入 {len(re_out.mutations)} 条新变更",
            "detail": {"new_memories": [m.card.title for m in (re_out.mutations if re_out else ()) if m.card]},
        },
    ]
    trace = _record_trace(req.space_id, "edit_note", f"{note_id} -> {req.new_content}", stages, total_ms, f"rev={note.revision}，失效 {len(invalidated)} 张旧卡")
    return {
        "note": note.to_dict(),
        "invalidated_memory_ids": invalidated,
        "trace": trace,
    }


@app.post("/api/notes/{note_id}/forget")
def forget_note(note_id: str, req: ForgetNoteReq) -> dict[str, Any]:
    t0 = time.perf_counter()
    try:
        out = (pipeline.mutate(req.space_id, "forget", note_id, span_to_forget=req.span_to_forget)
               if pipeline else engine.forget_note(req.space_id, note_id, span_to_forget=req.span_to_forget))
    except PermissionDeniedError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    total_ms = (time.perf_counter() - t0) * 1000
    mode_txt = "片段遗忘" if req.span_to_forget.strip() else "整条彻底遗忘"
    stages = [{
        "stage": "1. 脱敏原话 + 级联遗忘相关记忆 + 物理清向量",
        "kind": "gate",
        "duration_ms": round(total_ms, 2),
        "summary": f"{mode_txt}，清除 {len(out['forgotten_memory_ids'])} 张记忆卡（同句其它记忆保留）",
        "detail": out,
    }]
    trace = _record_trace(req.space_id, "forget_note", f"{note_id} ({mode_txt})", stages, total_ms, f"清除 {len(out['forgotten_memory_ids'])} 张卡")
    return {**out, "trace": trace}


@app.post("/api/memories/{memory_id}/manual")
def manual_update(memory_id: str, req: ManualUpdateReq) -> dict[str, Any]:
    t0 = time.perf_counter()
    try:
        from functools import partial
        update = partial(pipeline.mutate, req.space_id, "manual") if pipeline else partial(engine.manual_update_memory, req.space_id)
        out = update(
            memory_id,
            expected_version=req.expected_version,
            action=req.action,
            title=req.title,
            summary=req.summary,
            payload_patch=req.payload_patch,
            lock_for_user=req.lock_for_user,
        )
    except VersionConflictError as exc:
        total_ms = (time.perf_counter() - t0) * 1000
        _record_trace(
            req.space_id,
            "manual_update_conflict",
            f"{memory_id} expected=v{req.expected_version}",
            [{
                "stage": "1. CAS 乐观锁版本比对（拦截并发覆盖）",
                "kind": "gate",
                "duration_ms": round(total_ms, 2),
                "summary": f"版本冲突！传入 v{exc.expected}，库中已是 v{exc.actual}，拒绝写入（HTTP 409）",
                "detail": {"memory_id": memory_id, "expected": exc.expected, "actual": exc.actual},
            }],
            total_ms,
            f"CAS 冲突 409（v{exc.expected} != v{exc.actual}）",
        )
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except PermissionDeniedError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except (ValueError, StaleSourceRevisionError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    total_ms = (time.perf_counter() - t0) * 1000
    stages = [{
        "stage": "1. CAS 乐观锁通过 + 写入新版本 + 加 user_locked 保护",
        "kind": "mutate",
        "duration_ms": round(total_ms, 2),
        "summary": f"action={req.action}，升级至 v{out.card.version if out.card else '?'}，user_locked={out.card.user_locked if out.card else False}",
        "detail": out.card.to_dict() if out.card else {},
    }]
    trace = _record_trace(req.space_id, "manual_update", f"{memory_id} ({req.action})", stages, total_ms, f"更新至 v{out.card.version if out.card else '?'}")
    return {"status": out.status, "message": out.message, "memory": out.card.to_dict() if out.card else None, "trace": trace}


@app.get("/api/profile")
def profile(subject: str = "我", space_id: str = "demo", after_sequence: int = 0):
    progress = barrier(space_id, after_sequence)
    if isinstance(progress, JSONResponse):
        return progress
    result = retriever.profile(space_id, subject.strip() or "我")
    if progress:
        result["progress"] = progress
    return result


@app.get("/api/ask")
def ask(
    q: str = Query(..., description="提问内容"),
    space_id: str = "test_mega_all_domains",
    top_k: int = Query(8, ge=1, le=50),
    enable_rerank: bool = True,
    abstain_threshold: float = 0.28,
    after_sequence: int = 0,
) -> dict[str, Any]:
    progress = barrier(space_id, after_sequence)
    if isinstance(progress, JSONResponse):
        return progress
    active_ret = (
        retriever
        if (enable_rerank and abs(abstain_threshold - retriever.abstain_rerank_threshold) < 1e-6)
        else PostgresHybridRetriever(
            store,
            reranker=_reranker if enable_rerank else None,
            rerank_min_prob=0.01,
            abstain_rerank_threshold=abstain_threshold,
        )
    )
    res = active_ret.retrieve_grounded_context(space_id, q, top_k=top_k)
    tr = res["trace"]
    # Attach cumulative start_ms offsets for Langfuse-style Gantt waterfall rendering
    cursor_ms = 0.0
    for st in tr.get("stages") or []:
        st["start_ms"] = round(cursor_ms, 2)
        cursor_ms += float(st.get("duration_ms") or 0.0)
    logged = _record_trace(
        space_id,
        "ask",
        q,
        tr["stages"],
        tr["total_duration_ms"],
        f"模式={res['query_mode']} | 证据充分={res['has_sufficient_evidence']} | 引用 {len(res['citations']['memory_ids'])} 卡 / {len(res['citations']['note_ids'])} 原话",
    )
    res["trace"] = logged
    if progress:
        res["progress"] = progress
    return res


@app.get("/api/tasks")
def list_tasks(
    space_id: str = "demo",
    task_status: str = "todo",
    close_reason: str = "",
    quadrants: str = Query(default=""),
    as_of: str = Query(default=""),
    after_sequence: int = 0,
) -> dict[str, Any]:
    progress = barrier(space_id, after_sequence)
    if isinstance(progress, JSONResponse):
        return progress
    t0 = time.perf_counter()
    q_list = [x.strip() for x in quadrants.split(",") if x.strip()]
    items, total = retriever.query_tasks(
        space_id, task_status=task_status, close_reason=close_reason, quadrants=q_list, as_of=as_of or None
    )
    total_ms = (time.perf_counter() - t0) * 1000
    trace = _record_trace(
        space_id,
        "tool:query_tasks",
        f"status={task_status} quadrants={q_list or 'all'} as_of={as_of or 'now'}",
        [{
            "stage": "1. 工具调用：query_tasks（动态四象限计算与过滤）",
            "kind": "tool",
            "duration_ms": round(total_ms, 2),
            "summary": f"命中 {total} 条任务",
            "detail": {"task_ids": [t["memory_id"] for t in items]},
        }],
        total_ms,
        f"命中 {total} 条任务",
    )
    return {**({"progress": progress} if progress else {}), "total": total, "tasks": items, "trace": trace}


@app.get("/api/notes/by-date")
def notes_by_date(
    start_inclusive: str = Query(...),
    end_exclusive: str = Query(...),
    space_id: str = "demo",
) -> dict[str, Any]:
    t0 = time.perf_counter()
    notes, total = retriever.list_notes_by_created_range(
        space_id, start_inclusive=start_inclusive, end_exclusive=end_exclusive, limit=100
    )
    total_ms = (time.perf_counter() - t0) * 1000
    trace = _record_trace(
        space_id,
        "tool:list_notes_by_date",
        f"[{start_inclusive}, {end_exclusive})",
        [{
            "stage": "1. 工具调用：list_notes_by_date（精确时间区间原话分页）",
            "kind": "tool",
            "duration_ms": round(total_ms, 2),
            "summary": f"按录入时间升序命中 {total} 条原话",
            "detail": {"note_ids": [n.note_id for n in notes]},
        }],
        total_ms,
        f"命中 {total} 条原话",
    )
    return {"total": total, "notes": [n.to_dict() for n in notes], "trace": trace}


@app.post("/api/demo/seed")
def seed_demo(space_id: str = "demo") -> dict[str, Any]:
    if pipeline:
        raise HTTPException(409, "Use an isolated fixture database")
    """One-click seed a rich demo story to try current/history, preferences, 4-quadrant tasks, and partial forget."""
    store.clear_space(space_id)
    samples = [
        ("我住在成都，日常通勤也从这里出发。", "2024-03-01T10:00:00+08:00"),
        ("我现在搬到上海了，平时喜欢喝冰美式咖啡，但是晚上八点后不喝。", "2026-10-01T10:00:00+08:00"),
        ("2022年的时候我住在深圳。", "2022-05-01T10:00:00+08:00"),
        ("明天必须修复线上微信支付回调超时 bug", "2026-12-28T09:00:00+08:00"),
        ("有空整理技术博客文章", "2026-12-28T09:10:00+08:00"),
        ("小王负责整理接口压测报告", "2026-12-28T09:20:00+08:00"),
    ]
    created = []
    for txt, ev_t in samples:
        out = engine.record_note(space_id, txt, event_time=ev_t)
        created.append({"note_id": out.note.note_id, "status": out.extraction_status, "mutations": len(out.mutations)})
    _record_trace(
        space_id,
        "demo_seed",
        "一键载入 6 条演示数据",
        [{
            "stage": "1. 写入演示语料（居住历史 + 咖啡偏好 + 四象限待办）",
            "kind": "write",
            "duration_ms": 12.0,
            "summary": f"已写入 {len(created)} 条原话，包含早时间补录测试（2022 深圳不覆盖 2026 上海）",
            "detail": {"items": created},
        }],
        12.0,
        f"载入 {len(created)} 条演示原话",
    )
    return {"status": "seeded", "count": len(created), "items": created}


@app.delete("/api/spaces/{space_id}")
def clear_space(space_id: str) -> dict[str, str]:
    if pipeline:
        raise HTTPException(409, "Disable distributed mode before resetting fixtures")
    store.clear_space(space_id)
    return {"status": "cleared", "space_id": space_id}
