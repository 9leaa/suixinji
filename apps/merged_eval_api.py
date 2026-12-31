"""Distributed Memory API + Observability Console backed by PostgreSQL + pgvector."""

from __future__ import annotations

from collections import deque
from pathlib import Path
import json
import os
import time
from typing import Any

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.exc import OperationalError

from apps.flywheel_studio_routes import build_studio_router
from apps.v1_studio_routes import build_v1_studio_router
from apps.qa_router import build_agent_router, coverage as qa_coverage
from agent.memory_qa import decide as qa_decide, run_agent
from core.settings import DATABASE_URL
from core.time_tools import beijing_now_iso
from infrastructure.database import get_engine
from memory.calendar_store import CalendarStore
from memory.distributed_write import Conflict, Pipeline
from memory.flywheel_pool import FlywheelPool
from memory.models import PermissionDeniedError, StaleSourceRevisionError, VersionConflictError, new_id
from memory.multi_tenant import TenantAuthManager
from memory.pg_evidence_store import PostgresEvidenceStore, mapping_to_note, mappings_to_cards
from memory.pg_hybrid_retrieval import PostgresHybridRetriever
from memory.qa_tools import ReadTools
from memory.preference_themes import (
    PreferenceThemeOrganizer,
    list_non_user_memories,
    mark_non_user_kept,
)
from memory.profile_view import subject_id
from memory.semantic_embedder import NeuralUnavailable, PluggableEmbedder, PluggableReranker
from memory.user_portrait import UserPortraitOrganizer

PG_URL = os.getenv("TRACETODO_EVAL_PG_URL") or os.getenv("DATABASE_URL") or DATABASE_URL
if os.getenv("DATABASE_URL") and (PG_URL != os.environ["DATABASE_URL"] or PG_URL != DATABASE_URL):
    raise RuntimeError("Distributed API and workers must share DATABASE_URL")

CONSOLE_HTML_PATH = Path(__file__).resolve().parent / "memory_console.html"
FLYWHEEL_DIR = Path(__file__).resolve().parents[1] / "docs" / "reports" / "flywheel"

_embed_url = os.getenv("TRACETODO_EMBED_URL", "").strip()
_rerank_url = os.getenv("TRACETODO_RERANK_URL", "").strip() or _embed_url
_embedder = PluggableEmbedder(embed_url=_embed_url)
_reranker = PluggableReranker(rerank_url=_rerank_url)

_db_engine = get_engine("memory-api")
store = PostgresEvidenceStore(PG_URL, embedder=_embedder, reranker=_reranker, engine=_db_engine)
retriever = PostgresHybridRetriever(store, reranker=_reranker)
pipeline = Pipeline(store)
preference_organizer = PreferenceThemeOrganizer(store)
user_portrait_organizer = UserPortraitOrganizer(store)
flywheel_pool = FlywheelPool(FLYWHEEL_DIR, engine=_db_engine)
calendar_store = CalendarStore(_db_engine)
tenant_auth = TenantAuthManager(_db_engine)


def _replay_ask_sync(space_id: str, question: str) -> dict[str, Any]:
    """Run the live M9 QA agent in-process for flywheel batch replay without re-triggering auto-capture."""
    import asyncio

    async def _run():
        async def _read(fn):
            return await asyncio.to_thread(fn)

        flags = await _read(lambda: qa_coverage(retriever, space_id))
        return await run_agent(
            ReadTools(retriever, space_id),
            question,
            read=_read,
            model=qa_decide,
            coverage=flags,
            deadline=time.monotonic() + 24.0,
            trace={},
        )

    return asyncio.run(_run())

_TRACE_LOG: deque[dict[str, Any]] = deque(maxlen=100)


def _record_trace(
    space_id: str,
    operation: str,
    user_input: str,
    stages: list[dict[str, Any]],
    total_ms: float,
    result_summary: str,
) -> dict[str, Any]:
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
        **entry,
        "input": "",
        "stages": [{key: st[key] for key in ("stage", "kind", "start_ms", "duration_ms") if key in st} for st in stages],
    })
    return entry


app = FastAPI(title="记忆工作台 · 埋点与阶段观测", version="0.5.0")
app.add_middleware(GZipMiddleware, minimum_size=2048, compresslevel=1)
_STATIC_DIR = Path(__file__).resolve().parent / "static"
_STATIC_DIR.mkdir(parents=True, exist_ok=True)
app.mount("/static", StaticFiles(directory=str(_STATIC_DIR)), name="static")
app.include_router(build_studio_router(store, pool=flywheel_pool, replay_ask_fn=_replay_ask_sync))
app.include_router(
    build_v1_studio_router(
        store,
        retriever,
        tenant_auth,
        flywheel_pool,
        pipeline=pipeline,
        preference_organizer=preference_organizer,
        user_portrait_organizer=user_portrait_organizer,
        calendar_store=calendar_store,
        replay_ask_fn=_replay_ask_sync,
    )
)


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


class ResolveNonUserReq(BaseModel):
    space_id: str = "demo"
    action: str = Field(default="delete")


class ConsolidatePrefsReq(BaseModel):
    space_id: str = "demo"
    force: bool = True


class IssueKeyReq(BaseModel):
    user_id: str = Field(min_length=1, max_length=64)
    space_id: str = ""
    label: str = ""
    rpm_limit: int = Field(default=30, ge=1, le=600)
    daily_limit: int = Field(default=500, ge=10, le=100000)
    role: str = Field(default="user", pattern="^(user|admin)$")


class MemoryRememberReq(BaseModel):
    content: str = Field(min_length=1, max_length=4000)
    event_time: str = ""
    idempotency_key: str = ""
    space_id: str = ""


class MemoryAskReq(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    after_sequence: int = Field(default=0, ge=0)
    space_id: str = ""


@app.exception_handler(OperationalError)
async def database_unavailable(request, exc):
    return JSONResponse({"detail": "database unavailable"}, status_code=503, headers={"Retry-After": "2"})


@app.exception_handler(NeuralUnavailable)
async def unavailable(request, exc):
    return JSONResponse({"detail": str(exc)}, status_code=503)


@app.get("/", response_class=HTMLResponse)
def console_page(request: Request) -> HTMLResponse:
    if not CONSOLE_HTML_PATH.exists():
        return HTMLResponse("<h3>Console HTML not built yet.</h3>", status_code=200)
    html = CONSOLE_HTML_PATH.read_text(encoding="utf-8")
    host = request.client.host if request.client else ""
    token = os.getenv("M9_OWNER_TOKEN", "").strip()
    if token and host in ("127.0.0.1", "::1", "localhost"):
        boot = f"<script>window.__CONSOLE_AGENT_TOKEN__={json.dumps(token)};</script>"
        html = html.replace("</head>", f"  {boot}\n</head>", 1)
    return HTMLResponse(html)


@app.get("/health")
def health() -> dict[str, Any]:
    return {
        "status": "ok",
        "backend": "postgresql+pgvector",
        "distributed": True,
        "embed_backend": store.embedder.active_backend,
        "embed_model": store.embed_model_name,
        "rerank_active": bool(_reranker.active),
        "rerank_model": _reranker.active_model,
    }


@app.get("/api/overview")
def overview(space_id: str = "demo") -> dict[str, Any]:
    with store.read_conn() as conn:
        total_notes = int(
            conn.execute(text("SELECT count(*) FROM notes WHERE space_id = :sid AND NOT is_forgotten"), {"sid": space_id}).scalar() or 0
        )
        n_rows = conn.execute(
            text("SELECT * FROM notes WHERE space_id = :sid ORDER BY sequence_no DESC, created_at DESC LIMIT 60"),
            {"sid": space_id},
        ).mappings().all()
        notes = [mapping_to_note(r).to_dict() for r in n_rows]
        pending = conn.execute(
            text("""SELECT n.*, e.inbox_id, e.review_reason FROM write_events e
                 JOIN notes n ON n.id=e.note_id AND n.revision=e.revision
                 WHERE e.space_id=:sid AND e.phase='pending_review' AND NOT n.is_forgotten
                 ORDER BY e.seq LIMIT 30"""),
            {"sid": space_id},
        ).mappings().all()
        reviews = {
            r["id"]: dict(mapping_to_note(r).to_dict(), review_inbox_id=r["inbox_id"], review_reason=r["review_reason"])
            for r in pending
        }
        notes = [*reviews.values(), *(n for n in notes if n["note_id"] not in reviews)]

        m_rows = conn.execute(
            text(
                """
                SELECT * FROM (
                    (SELECT * FROM memories WHERE space_id = :sid AND status = 'active' AND current_version > 1 ORDER BY updated_at DESC LIMIT 60)
                    UNION ALL
                    (SELECT * FROM memories WHERE space_id = :sid AND status = 'active' AND current_version <= 1 ORDER BY updated_at DESC LIMIT 100)
                ) m
                ORDER BY m.updated_at DESC
                """
            ),
            {"sid": space_id},
        ).mappings().all()
        memories = [card.to_dict() for card in mappings_to_cards(conn, m_rows)]

    tasks, _ = retriever.query_tasks(space_id, task_status="all", limit=80)
    traces = [t for t in _TRACE_LOG if t["space_id"] == space_id][:25]
    raw_progress = pipeline.progress(space_id)
    watermark = raw_progress or {
        "note_watermark": total_notes,
        "memory_watermark": total_notes,
        "memory_gap_sequence_no": None,
        "has_memory_gap": False,
        "legacy_seeded": total_notes > 0,
    }
    non_user_alerts = list_non_user_memories(store, space_id)
    preference_themes = preference_organizer.get_projection(space_id)
    return {
        "space_id": space_id,
        "engine": health(),
        "watermark": watermark,
        "notes": notes,
        "memories": memories,
        "tasks": tasks,
        "traces": traces,
        "non_user_alerts": non_user_alerts,
        "preference_themes": preference_themes,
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


def accept(req: RecordNoteReq, **kwargs: Any) -> JSONResponse:
    try:
        receipt = pipeline.receive(**req.model_dump(), **kwargs)
    except PermissionDeniedError as exc:
        raise HTTPException(403, str(exc)) from exc
    except Conflict as exc:
        raise HTTPException(409, str(exc)) from exc
    except OverflowError as exc:
        raise HTTPException(429, str(exc), headers={"Retry-After": "1"}) from exc
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    return JSONResponse(receipt, status_code=202)


@app.get("/api/writes/{inbox_id}")
def write_status(inbox_id: str, space_id: str) -> dict[str, Any]:
    with store.read_conn() as conn:
        event = conn.execute(
            text("""SELECT e.note_id,e.inbox_id,e.seq AS sequence_no,e.revision,e.phase AS status,e.review_reason,
                       c.received AS note_watermark,h.applied AS memory_watermark,
                       h.first_gap AS memory_gap_sequence_no,h.first_gap IS NOT NULL AS has_memory_gap
                FROM write_events e JOIN write_counters c USING(space_id) JOIN write_heads h USING(space_id)
                WHERE e.space_id=:s AND e.inbox_id=:i"""),
            {"s": space_id, "i": inbox_id},
        ).mappings().first()
    if event:
        return dict(event)
    raise HTTPException(404, "Unknown receipt")


def barrier(space_id: str, target: int):
    if not target:
        return None
    until = time.monotonic() + 0.5
    while True:
        state = pipeline.progress(space_id)
        if not state or state["note_watermark"] < target:
            raise HTTPException(409, "Unknown sequence")
        if state["memory_watermark"] >= target:
            return state
        if time.monotonic() >= until:
            return JSONResponse({"status": "processing", **state}, status_code=202)
        time.sleep(0.05)


def _record_agent_trace(space_id: str, question: str, result: dict[str, Any]) -> None:
    tr = result.get("trace") or {}
    retrievals = tr.get("retrievals") or []
    turns = tr.get("turns") or []
    stages: list[dict[str, Any]] = []
    if retrievals:
        r0 = retrievals[0]
        band_labels = {
            "high_precision": "精准直达",
            "mid_expand": "胶着放宽",
            "low_confidence": "低分红灯",
            "lexical_only": "词法模式",
        }
        band_txt = band_labels.get(str(r0.get("confidence_band") or ""), "")
        hints_n = int(r0.get("catalog_hints_count") or 0)
        extra_txt = f" · {band_txt}" if band_txt else ""
        if hints_n:
            extra_txt += f"（已附个人目录 {hints_n} 条）"
        stages.append({
            "stage": "1. 首轮混合检索（BM25 + 向量 + 精排）",
            "kind": "recall",
            "duration_ms": r0.get("ms", 0),
            "summary": f"初排 {len(r0.get('pre') or [])} 条，精排前 {len(r0.get('top') or [])} 条{extra_txt}",
        })
    if turns:
        t0 = turns[0]
        stages.append({
            "stage": f"2. 首轮模型决策（{t0.get('action', '')}）",
            "kind": "tool" if t0.get("action") == "lookup" else "gate",
            "duration_ms": t0.get("ms", 0),
        })
    if tr.get("tool"):
        stages.append({
            "stage": f"3. 只读工具执行：{tr['tool']}",
            "kind": "tool",
            "duration_ms": tr.get("tool_ms", 0),
        })
    if len(turns) > 1:
        t1 = turns[1]
        stages.append({
            "stage": f"4. 终轮带证输出（{t1.get('action', '')}）",
            "kind": "gate",
            "duration_ms": t1.get("ms", 0),
        })
    total_ms = sum(float(st.get("duration_ms") or 0) for st in stages)
    status = result.get("status") or "done"
    tool_tag = f" · {tr['tool']}" if tr.get("tool") else ""
    summary = f"{status}{tool_tag} · {len(result.get('citations') or [])} 引用"
    _record_trace(space_id, "ask_agent", question[:80], stages, total_ms, summary)
    debug_path = os.getenv("QA_DEBUG_LOG_PATH", "").strip()
    if debug_path:
        try:
            entry = {
                "timestamp": beijing_now_iso(),
                "space_id": space_id,
                "question": question,
                "status": status,
                "stop_reason": result.get("stop_reason"),
                "answer": result.get("answer", ""),
                "tool": tr.get("tool"),
                "tool_args": tr.get("tool_args"),
                "r0_ms": retrievals[0].get("ms") if retrievals else None,
                "tool_ms": tr.get("tool_ms"),
                "total_ms": round(total_ms, 1),
                "turns": [{"action": t.get("action"), "ms": t.get("ms"), "tokens": t.get("tokens")} for t in turns],
                "citations": [
                    {"handle": c.get("handle"), "note_id": c.get("note_id"), "quote": c.get("quote")}
                    for c in (result.get("citations") or [])
                ],
            }
            p = Path(debug_path)
            p.parent.mkdir(parents=True, exist_ok=True)
            with p.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
        except Exception:
            pass


    # Auto-capture red-light low-confidence abstains into the flywheel pool (deduplicated).
    if status == "insufficient" and retrievals and retrievals[0].get("low_confidence"):
        try:
            r0 = retrievals[0]
            flywheel_pool.capture(
                space_id=space_id,
                question=question,
                rating="down",
                source="auto_low_conf",
                failure_type="recall_miss",
                observed_status=status,
                observed_summary=str(result.get("stop_reason") or "low_confidence_abstain"),
                trace_summary={
                    "confidence_band": r0.get("confidence_band"),
                    "top1_score": r0.get("top1_score"),
                    "tool": tr.get("tool"),
                    "tool_args": tr.get("tool_args"),
                },
            )
        except Exception:
            pass


def _record_agent_error(space_id: str, question: str, code: int, reason: str, trace: dict[str, Any]) -> None:
    try:
        flywheel_pool.capture(
            space_id=space_id,
            question=question,
            rating="down",
            source="auto_error",
            failure_type="http_error",
            observed_status=f"HTTP_{code}",
            observed_summary=str(reason)[:240],
            trace_summary={"stage": trace.get("stage"), "tool": trace.get("tool")},
        )
    except Exception:
        pass


app.include_router(
    build_agent_router(
        retriever,
        barrier,
        on_complete=_record_agent_trace,
        on_error=_record_agent_error,
        auth_manager=tenant_auth,
    )
)


@app.post("/api/admin/keys")
def admin_issue_key(req: IssueKeyReq, request: Request) -> dict[str, Any]:
    tenant_auth.require_admin(request.headers.get("authorization", ""))
    return tenant_auth.issue_key(
        req.user_id,
        space_id=req.space_id,
        label=req.label,
        rpm_limit=req.rpm_limit,
        daily_limit=req.daily_limit,
        role=req.role,
    )


@app.get("/api/admin/keys")
def admin_list_keys(request: Request) -> dict[str, Any]:
    tenant_auth.require_admin(request.headers.get("authorization", ""))
    items = tenant_auth.list_keys()
    return {"total": len(items), "keys": items}


@app.post("/api/admin/keys/{key_id}/revoke")
def admin_revoke_key(key_id: str, request: Request) -> dict[str, Any]:
    tenant_auth.require_admin(request.headers.get("authorization", ""))
    ok = tenant_auth.revoke_key(key_id)
    if not ok:
        raise HTTPException(status_code=404, detail="key not found or already revoked")
    return {"status": "revoked", "key_id": key_id}


@app.get("/api/v1/memory/me")
def v1_memory_me(request: Request, space_id: str = "") -> dict[str, Any]:
    ident = tenant_auth.authenticate(request.headers.get("authorization", ""), requested_space_id=space_id, action="meta")
    return {
        "key_id": ident.key_id,
        "user_id": ident.user_id,
        "space_id": ident.space_id,
        "role": ident.role,
        "rpm_limit": ident.rpm_limit,
        "daily_limit": ident.daily_limit,
    }


@app.post("/api/v1/memory/remember", status_code=202)
def v1_memory_remember(req: MemoryRememberReq, request: Request) -> dict[str, Any]:
    ident = tenant_auth.authenticate(request.headers.get("authorization", ""), requested_space_id=req.space_id, action="write")
    try:
        rec = pipeline.receive(
            ident.space_id,
            req.content,
            user_id=ident.user_id,
            event_time=req.event_time,
            idempotency_key=req.idempotency_key or new_id("dsh"),
        )
    except PermissionDeniedError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Conflict as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except OverflowError as exc:
        raise HTTPException(status_code=429, detail=str(exc)) from exc
    return {"status": "accepted", "space_id": ident.space_id, **rec}


@app.post("/api/v1/memory/ask")
def v1_memory_ask(req: MemoryAskReq, request: Request) -> dict[str, Any]:
    ident = tenant_auth.authenticate(request.headers.get("authorization", ""), requested_space_id=req.space_id, action="ask")
    res = _replay_ask_sync(ident.space_id, req.question)
    _record_agent_trace(ident.space_id, req.question, res)
    return res


@app.get("/api/v1/memory/context")
def v1_memory_context(request: Request, space_id: str = "", max_chars: int = Query(default=1200, ge=200, le=4000)) -> dict[str, Any]:
    """Compact dynamic prompt-injection payload for DSH `ctx.systemPrompt.section` (zero message bloat)."""
    ident = tenant_auth.authenticate(request.headers.get("authorization", ""), requested_space_id=space_id, action="context")
    sid = ident.space_id
    proj = preference_organizer.get_projection(sid)
    q1_tasks, _ = retriever.query_tasks(sid, task_status="todo", subjects={"user"}, quadrants=["Q1"], limit=8)

    lines: list[str] = []
    if q1_tasks:
        lines.append("【当前紧急待办 Q1】")
        for t in q1_tasks[:6]:
            p = t.get("payload") or {}
            due = str(p.get("due_at") or "")[:16]
            over = " [已逾期]" if p.get("is_overdue") else ""
            blk = f"（阻塞：{'; '.join(p['blockers'])}）" if p.get("blockers") else ""
            lines.append(f"- {t['title']}{f'（截止 {due}）' if due else ''}{over}{blk}")

    themes = proj.get("themes") or []
    if themes:
        lines.append("【个人核心偏好摘要】")
        for th in themes[:8]:
            summaries = [str(it.get("summary") or "").strip() for it in (th.get("items") or [])[:3] if it.get("summary")]
            if summaries:
                lines.append(f"- {th['theme']}：{'；'.join(summaries)}")

    prompt_text = "\n".join(lines)[:max_chars]
    return {
        "space_id": sid,
        "user_id": ident.user_id,
        "q1_count": len(q1_tasks),
        "preference_theme_count": len(themes),
        "prompt_text": prompt_text,
    }


@app.get("/api/v1/memory/tasks")
def v1_memory_tasks(
    request: Request,
    space_id: str = "",
    status: str = "todo",
    quadrant: str = "",
    limit: int = Query(default=60, ge=1, le=120),
) -> dict[str, Any]:
    ident = tenant_auth.authenticate(request.headers.get("authorization", ""), requested_space_id=space_id, action="read")
    quads = [q.strip().upper() for q in quadrant.split(",") if q.strip()] if quadrant else []
    cancelled = status == "cancelled"
    cards, total = retriever.query_tasks(
        ident.space_id,
        task_status="done" if cancelled or status == "closed" else status,
        close_reason="cancelled" if cancelled else ("completed" if status == "done" else ""),
        subjects={"user"},
        quadrants=quads,
        limit=limit,
    )
    return {"space_id": ident.space_id, "total": total, "tasks": cards}


@app.get("/api/v1/memory/profile")
def v1_memory_profile(request: Request, space_id: str = "", subject: str = "user") -> dict[str, Any]:
    ident = tenant_auth.authenticate(request.headers.get("authorization", ""), requested_space_id=space_id, action="read")
    prof = retriever.profile(ident.space_id, subject)
    is_user = subject_id(subject) == "user"
    themes = preference_organizer.get_projection(ident.space_id) if is_user else None
    portrait = user_portrait_organizer.get_projection(ident.space_id) if is_user else None
    episodic_items: list[dict[str, Any]] = []
    if is_user:
        with store.read_conn() as conn:
            ep_rows = conn.execute(
                text("""
                    SELECT * FROM memories
                    WHERE space_id = :sid AND status = 'active' AND memory_type = 'episodic'
                    ORDER BY COALESCE(event_time, updated_at) DESC, id
                    LIMIT 60
                """),
                {"sid": ident.space_id},
            ).mappings().all()
            episodic_items = [c.to_dict() for c in mappings_to_cards(conn, ep_rows)]
    return {
        "space_id": ident.space_id,
        **prof,
        "episodic_items": episodic_items,
        "preference_themes": themes,
        "portrait": portrait,
    }


@app.post("/api/notes")
def record_note(req: RecordNoteReq) -> JSONResponse:
    return accept(req)


@app.put("/api/notes/{note_id}")
def edit_note(note_id: str, req: EditNoteReq) -> JSONResponse:
    return accept(
        RecordNoteReq(space_id=req.space_id, content=req.new_content, idempotency_key=req.idempotency_key),
        edit_id=note_id,
        re_extract=req.re_extract,
        review_inbox_id=req.review_inbox_id,
    )


@app.post("/api/notes/{note_id}/forget")
def forget_note(note_id: str, req: ForgetNoteReq) -> dict[str, Any]:
    t0 = time.perf_counter()
    try:
        out = pipeline.mutate(req.space_id, "forget", note_id, span_to_forget=req.span_to_forget)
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
        out = pipeline.mutate(
            req.space_id,
            "manual",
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
    target = subject.strip() or "我"
    result = retriever.profile(space_id, target)
    if subject_id(target) == "user":
        result["preference_themes"] = preference_organizer.get_projection(space_id)
    if progress:
        result["progress"] = progress
    return result


@app.post("/api/profile/preferences/consolidate")
def consolidate_preferences(req: ConsolidatePrefsReq) -> dict[str, Any]:
    t0 = time.perf_counter()
    try:
        proj = preference_organizer.consolidate(req.space_id, force=req.force, trigger="manual")
    except Exception as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    total_ms = (time.perf_counter() - t0) * 1000
    themes = proj.get("themes") or []
    dyn = proj.get("dynamic_themes") or []
    summary = f"整理 {proj.get('active_count', 0)} 条偏好 → {len(themes)} 个主题（动态新增 {len(dyn)} 个）"
    trace = _record_trace(
        req.space_id,
        "consolidate_preferences",
        f"force={req.force}",
        [{
            "stage": "1. 动态主题偏好整理 + 条件保真校验",
            "kind": "mutate",
            "duration_ms": round(total_ms, 2),
            "summary": summary,
            "detail": {"themes": [t["theme"] for t in themes], "dynamic_themes": dyn},
        }],
        total_ms,
        summary,
    )
    return {**proj, "trace": trace}


@app.get("/api/non-user-memories")
def get_non_user_memories(space_id: str = "demo", include_kept: bool = False) -> dict[str, Any]:
    return list_non_user_memories(store, space_id, include_kept=include_kept)


@app.post("/api/non-user-memories/{memory_id}/resolve")
def resolve_non_user_memory(memory_id: str, req: ResolveNonUserReq) -> dict[str, Any]:
    t0 = time.perf_counter()
    action = req.action.strip().lower()
    if action not in ("delete", "keep"):
        raise HTTPException(status_code=400, detail="action must be 'delete' or 'keep'")
    scan = list_non_user_memories(store, req.space_id, include_kept=True)
    target = next((item for item in scan["items"] if item["memory_id"] == memory_id), None)
    if not target:
        raise HTTPException(status_code=404, detail="Non-user memory not found")

    if action == "keep":
        ok = mark_non_user_kept(store, req.space_id, memory_id)
        if not ok:
            raise HTTPException(status_code=404, detail="Memory not found")
        total_ms = (time.perf_counter() - t0) * 1000
        trace = _record_trace(
            req.space_id,
            "non_user_keep",
            memory_id,
            [{
                "stage": "1. 标记为「确认保留（归入他人信息）」",
                "kind": "gate",
                "duration_ms": round(total_ms, 2),
                "summary": f"保留「{target['title']}」，继续与本人画像隔离",
            }],
            total_ms,
            f"保留他人信息：{target['subject_label']}",
        )
        return {"status": "kept", "memory_id": memory_id, "trace": trace}

    # action == "delete": forget single-purpose note cleanly; otherwise archive only this memory card.
    single_note = target.get("single_purpose_note_id") or ""
    if single_note:
        out = pipeline.mutate(req.space_id, "forget", single_note)
        detail = {"mode": "forget_note", "note_id": single_note, "forgotten_memory_ids": out.get("forgotten_memory_ids", [])}
        summary = f"彻底清理他人信息「{target['title']}」（遗忘原话 + 清向量）"
    else:
        out = pipeline.mutate(
            req.space_id,
            "manual",
            memory_id,
            expected_version=int(target["version"]),
            action="archive",
            lock_for_user=True,
        )
        detail = {"mode": "archive_memory", "memory_id": memory_id, "status": out.status}
        summary = f"归档他人信息卡「{target['title']}」（同句本人原话保留）"

    total_ms = (time.perf_counter() - t0) * 1000
    trace = _record_trace(
        req.space_id,
        "non_user_delete",
        memory_id,
        [{
            "stage": "1. 一键清理非本人信息 + 刷新向量/画像",
            "kind": "gate",
            "duration_ms": round(total_ms, 2),
            "summary": summary,
            "detail": detail,
        }],
        total_ms,
        summary,
    )
    return {"status": "deleted", "memory_id": memory_id, "detail": detail, "trace": trace}


@app.get("/api/tasks")
def list_tasks(
    space_id: str = "demo",
    task_status: str = "todo",
    close_reason: str = "",
    quadrants: str = Query(default=""),
    as_of: str = Query(default=""),
    after_sequence: int = 0,
) -> Any:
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
