"""Opt-in owner-only evaluation endpoint, isolated from the write worker pool."""

import asyncio
from concurrent.futures import ThreadPoolExecutor
import hmac
import os
import time
import uuid

from fastapi import APIRouter, HTTPException, Request
import httpx
from pydantic import Field
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from agent.memory_qa import decide, run_agent
from memory.qa_tools import InvalidAction, ReadTools, StaleEvidence, Strict
from memory.semantic_embedder import NeuralUnavailable


class AskRequest(Strict):
    space_id: str = Field(min_length=1, max_length=160)
    question: str = Field(min_length=1, max_length=2000)
    after_sequence: int = Field(default=0, ge=0, strict=True)


def check_owner(sid, header):
    # Owner scope for the evaluation/console instance. M9_SPACE_ID="*" allows switching spaces in the local console.
    token = os.getenv("M9_OWNER_TOKEN")
    space = os.getenv("M9_SPACE_ID")
    if not space or not token:
        raise HTTPException(404, "Agent disabled")
    if (space != "*" and sid != space) or not hmac.compare_digest(header.encode(), ("Bearer " + token).encode()):
        raise HTTPException(403, "Agent owner scope required")


def coverage(ret, sid):
    with ret.store.read_conn() as conn:
        return dict(
            conn.execute(
                text("""
            SELECT EXISTS(SELECT 1 FROM write_events w JOIN notes n ON n.id=w.note_id AND w.revision=n.revision
                          WHERE w.space_id=:sid AND w.phase='pending_review' AND NOT n.is_forgotten) AS pending_review,
                   EXISTS(SELECT 1 FROM notes n WHERE n.space_id=:sid AND NOT n.is_forgotten AND NOT EXISTS
                          (SELECT 1 FROM note_embeddings e WHERE e.note_id=n.id AND e.model=:model
                           AND e.metadata_json->>'revision'=n.revision::text)) AS unindexed_notes,
                   EXISTS(SELECT 1 FROM memories m WHERE m.space_id=:sid AND m.status='active' AND NOT EXISTS
                          (SELECT 1 FROM memory_vectors v WHERE v.memory_id=m.id AND v.model=:model AND v.status='ready'
                           AND v.content_hash=m.current_version::text)) AS unindexed_cards
        """),
                dict(sid=sid, model=ret.store.embed_model_name),
            )
            .mappings()
            .one()
        )


def build_agent_router(ret, barrier, *, model=decide, on_complete=None, on_error=None, auth_manager=None):
    router = APIRouter()
    slots = asyncio.BoundedSemaphore(int(os.getenv("M9_INFLIGHT", "4")))
    workers = int(os.getenv("M9_READ_WORKERS", "2"))
    reads = asyncio.BoundedSemaphore(workers)
    models = asyncio.BoundedSemaphore(int(os.getenv("M9_MODEL_SLOTS", "2")))
    pool = ThreadPoolExecutor(max_workers=workers, thread_name_prefix="m9-read")

    async def read(fn):
        # The underlying synchronous operation may outlive cancellation. Release its slot on actual completion.
        await reads.acquire()
        future = asyncio.get_running_loop().run_in_executor(pool, fn)

        def finished(work):
            reads.release()
            if not work.cancelled():
                work.exception()  # collect failures even when the client already disconnected

        future.add_done_callback(finished)
        return await asyncio.shield(future)

    async def limited_model(*args):
        async with models:
            return await model(*args)

    async def process(req, deadline, trace):
        progress = await read(lambda: barrier(req.space_id, req.after_sequence))
        if progress is not None and not isinstance(progress, dict):
            return progress
        trace["stage"] = "coverage"
        flags = await read(lambda: coverage(ret, req.space_id))
        flags["memory_gap"] = (progress or {}).get("has_memory_gap")
        result = await run_agent(
            ReadTools(ret, req.space_id),
            req.question,
            read=read,
            model=limited_model,
            coverage=flags,
            deadline=deadline,
            trace=trace,
        )
        result.update(request_id=uuid.uuid4().hex, watermark=progress)
        return result

    @router.post("/api/ask/agent")
    async def ask(req: AskRequest, request: Request):
        auth_header = request.headers.get("authorization", "")
        if auth_manager is not None:
            auth_manager.authenticate(auth_header, requested_space_id=req.space_id, action="ask")
        else:
            check_owner(req.space_id, auth_header)
        if slots.locked():
            raise HTTPException(429, "Agent busy", headers={"Retry-After": "1"})
        async with slots:
            budget = request.headers.get("x-m9-budget-ms", "24000")
            if not budget.isdecimal() or len(budget) > 5:
                raise HTTPException(400, "Invalid deadline")
            deadline = time.monotonic() + min(24000, int(budget)) / 1000
            trace = {"stage": "watermark"}
            task = asyncio.create_task(process(req, deadline, trace))
            try:
                async with asyncio.timeout(max(0, deadline - time.monotonic())):
                    while not task.done():
                        await asyncio.wait([task], timeout=0.15)
                        if await request.is_disconnected():
                            raise HTTPException(499, "Client disconnected")
                    result = task.result()
                    if on_complete is not None and isinstance(result, dict):
                        try:
                            on_complete(req.space_id, req.question, result)
                        except Exception:
                            pass
                    return result
            except StaleEvidence:
                raise HTTPException(409, "stale") from None
            except InvalidAction as exc:
                if on_error is not None:
                    try:
                        on_error(req.space_id, req.question, 502, str(exc), trace)
                    except Exception:
                        pass
                raise HTTPException(502, {"reason": str(exc), "stage": trace["stage"], "tool": trace.get("tool")}) from None
            except (TimeoutError, httpx.TimeoutException):
                if on_error is not None:
                    try:
                        on_error(req.space_id, req.question, 504, "deadline", trace)
                    except Exception:
                        pass
                raise HTTPException(504, {"reason": "deadline", "stage": trace["stage"], "tool": trace.get("tool")}) from None
            except (NeuralUnavailable, httpx.HTTPError, SQLAlchemyError, RuntimeError):
                raise HTTPException(503, "Agent dependency unavailable") from None
            finally:
                if not task.done():
                    task.cancel()
                    await asyncio.gather(task, return_exceptions=True)

    return router
