"""Independent replica lists for BGE embeddings and cross-encoder scoring."""
import asyncio
from contextlib import asynccontextmanager
from itertools import count
import json
import math
import os

from fastapi import FastAPI, HTTPException
import httpx
from fastapi.responses import JSONResponse

from memory.semantic_embedder import POOL_MODELS as MODELS


def validate(role, data, size):
    if not isinstance(data, dict) or data.get("model") != MODELS[role]:
        raise ValueError("wrong model")
    fields = ["vectors"] if role == "embed" else ["scores", "logits"]
    for field in fields:
        values = data[field]
        if not isinstance(values, list) or len(values) != size:
            raise ValueError("wrong batch size")
        if role == "embed":
            if data["dimension"] != 1024 or any(not isinstance(v, list) or len(v) != 1024 for v in values):
                raise ValueError("wrong embedding dimension")
            values = (x for v in values for x in v)
        if not all(type(x) in (int, float) and math.isfinite(x) for x in values):
            raise ValueError("invalid model output")


@asynccontextmanager
async def lifespan(app):
    limit = int(os.getenv("MODEL_MAX_INFLIGHT", "4"))
    if limit < 1:
        raise ValueError("MODEL_MAX_INFLIGHT")
    # Limits are per physical endpoint. When CE and embedding share a
    # device, they must also share its concurrency quota.
    limits = json.loads(os.getenv("MODEL_REPLICA_LIMITS", "{}"))
    if not isinstance(limits, dict) or any(type(v) is not int or v < 1 for v in limits.values()):
        raise ValueError("MODEL_REPLICA_LIMITS")
    app.state.routing = os.getenv("MODEL_ROUTE", "round_robin")
    if app.state.routing not in ("round_robin", "prefer_local"):
        raise ValueError("MODEL_ROUTE")
    app.state.wait_s = int(os.getenv("MODEL_QUEUE_MS", "1500")) / 1000
    app.state.max_waiters = int(os.getenv("MODEL_MAX_WAITERS", "64"))
    if app.state.wait_s < 0 or app.state.max_waiters < 0:
        raise ValueError("invalid model queue limits")
    app.state.waiters = {}
    app.state.rejected = 0
    app.state.capacity = {}
    app.state.nodes = {}
    app.state.turn = {}
    app.state.stats = {}
    for role, key in [("embed", "EMBED_REPLICAS"), ("rerank", "CE_REPLICAS")]:
        nodes = [s.strip().rstrip("/") for s in os.environ[key].split(",") if s.strip()]
        if not nodes or len(set(nodes)) != len(nodes):
            raise ValueError(key)
        for node in nodes:
            app.state.capacity.setdefault(node, asyncio.Semaphore(limits.get(node, limit)))
        app.state.nodes[role] = nodes
        app.state.turn[role] = count()
        app.state.stats[role] = [dict(ok=0, failed=0, busy=0) for _ in nodes]
    if limits.keys() - app.state.capacity.keys():
        raise ValueError("unknown endpoint in MODEL_REPLICA_LIMITS")
    app.state.limits = {role: [limits.get(n, limit) for n in nodes] for role, nodes in app.state.nodes.items()}
    async with httpx.AsyncClient(timeout=httpx.Timeout(6, connect=1), trust_env=False) as client:
        app.state.client = client
        yield


app = FastAPI(lifespan=lifespan)


@app.get("/health")
async def health():
    return dict(status="ok", embed_model=MODELS["embed"], rerank_model=MODELS["rerank"],
                dimension=1024, stats=app.state.stats, routing=app.state.routing,
                limits=app.state.limits, waiting=len(app.state.waiters), rejected=app.state.rejected)


@app.get("/ready")
async def ready():
    async def probe(node):
        try:
            response = await app.state.client.get(node + "/health", timeout=3)
            data = response.raise_for_status().json()
            if isinstance(data, dict) and data.get("status") == "ok":
                return data
        except (httpx.HTTPError, ValueError):
            pass
        return {}

    nodes = list(app.state.capacity)
    reports = dict(zip(nodes, await asyncio.gather(*(probe(n) for n in nodes))))
    ready = {
        role: [reports[n].get(role + "_model") == MODELS[role]
               and (role != "embed" or reports[n].get("dimension") == 1024)
               for n in replicas]
        for role, replicas in app.state.nodes.items()
    }
    return JSONResponse(ready, status_code=200 if all(map(any, ready.values())) else 503)


def _release(node):
    # Hand the occupied slot directly to the oldest compatible request.
    # A CE-only replica must not wait for an earlier embedding request.
    for grant, eligible in app.state.waiters.items():
        if node in eligible:
            del app.state.waiters[grant]
            grant.set_result(node)
            return
    app.state.capacity[node].release()


async def _reserve(role, nodes, remaining, budget):
    for index in remaining:
        node = nodes[index]
        capacity = app.state.capacity[node]
        if not capacity.locked():
            await capacity.acquire()
            return index
        app.state.stats[role][index]["busy"] += 1
    if budget <= 0 or len(app.state.waiters) >= app.state.max_waiters:
        return None
    grant = asyncio.get_running_loop().create_future()
    app.state.waiters[grant] = {nodes[i] for i in remaining}
    try:
        # Unlike wait_for, wait leaves the grant intact if the caller is
        # cancelled just as the preceding request releases its slot.
        await asyncio.wait({grant}, timeout=budget)
        if grant.done():
            return nodes.index(grant.result())
        return None
    except asyncio.CancelledError:
        if grant.done():
            _release(grant.result())
        raise
    finally:
        app.state.waiters.pop(grant, None)


@app.post("/{role}")
async def infer(role: str, payload: dict):
    if role not in MODELS:
        raise HTTPException(404)
    items = payload.get("texts" if role == "embed" else "documents")
    if not isinstance(items, list):
        raise HTTPException(422)
    nodes = app.state.nodes[role]
    start = 0 if app.state.routing == "prefer_local" else next(app.state.turn[role])
    remaining = [(start + i) % len(nodes) for i in range(len(nodes))]
    loop = asyncio.get_running_loop()
    budget = app.state.wait_s
    while remaining:
        queued = loop.time()
        index = await _reserve(role, nodes, remaining, budget)
        budget -= loop.time() - queued
        if index is None:
            break
        remaining.remove(index)
        stats = app.state.stats[role][index]
        try:
            response = await app.state.client.post(nodes[index] + "/" + role, json=payload)
            if response.status_code == 422:
                raise HTTPException(422, "invalid inference request")
            data = response.raise_for_status().json()
            validate(role, data, len(items))
        except (httpx.HTTPError, KeyError, ValueError, TypeError, OverflowError):
            stats["failed"] += 1
            continue
        finally:
            _release(nodes[index])
        stats["ok"] += 1
        return data
    if remaining:
        app.state.rejected += 1
        raise HTTPException(503, "model queue full or timed out", headers={"Retry-After": "1"})
    raise HTTPException(503, "no valid model replica")
