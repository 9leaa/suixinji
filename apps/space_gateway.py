"""Stateless router for the single-tenant merged evaluation API."""
import asyncio
from collections import Counter
from contextlib import AsyncExitStack, asynccontextmanager
from hashlib import sha256
import os
import re
import time

from fastapi import FastAPI, HTTPException, Request, Response
import httpx

ROUTES = {
    "GET": r"overview|ask|profile|tasks|traces|writes/[\w-]+|notes/by-date|memories/[\w-]+/history",
    "POST": r"ask/agent|notes|notes/[\w-]+/forget|memories/[\w-]+/manual",
    "PUT": r"notes/[\w-]+",
}


def slots(config):
    owners = {}
    for entry in config.split(","):
        bounds, url = entry.strip().split("=", 1)
        first, last = map(int, bounds.split("-"))
        if not 0 <= first <= last <= 255 or not url.startswith(("http://", "https://")):
            raise ValueError("invalid WRITE_SHARDS")
        for i in range(first, last + 1):
            if i in owners:
                raise ValueError("overlapping slots")
            owners[i] = url.rstrip("/")
    if len(owners) != 256:
        raise ValueError("missing slots")
    return owners


class OwnerPool:
    """Bound active requests per shard. Reuse the most recently idle connection first."""

    def __init__(self, limit, stack):
        self.slots = asyncio.BoundedSemaphore(limit)
        self.stack = stack
        self.idle = []

    async def request(self, *args, **kwargs):
        deadline = kwargs.pop("deadline", None)
        if deadline and self.slots.locked():
            raise HTTPException(429, "Agent busy", headers={"Retry-After": "1"})
        try:
            await asyncio.wait_for(self.slots.acquire(), timeout=20)
        except asyncio.TimeoutError as exc:
            raise httpx.PoolTimeout("owner queue full") from exc
        try:
            if self.idle:
                client = self.idle.pop()
            else:
                # Avoid scanning all in-flight sockets for every queued request.
                client = await self.stack.enter_async_context(httpx.AsyncClient(
                    timeout=20, trust_env=False,
                    limits=httpx.Limits(max_connections=1, max_keepalive_connections=1, keepalive_expiry=4),
                ))
            try:
                if deadline:
                    remaining = max(0, deadline - time.monotonic())
                    kwargs["headers"]["X-M9-Budget-Ms"] = str(int(remaining * 1000))
                    try:
                        return await asyncio.wait_for(client.request(*args, **kwargs), remaining)
                    except asyncio.TimeoutError:
                        raise HTTPException(504, "Agent deadline reached") from None
                return await client.request(*args, **kwargs)
            finally:
                self.idle.append(client)
        finally:
            self.slots.release()


@asynccontextmanager
async def lifespan(app):
    app.state.owners = slots(os.environ["WRITE_SHARDS"])
    app.state.transport_errors = Counter()
    app.state.transport_retries = Counter()
    limit = int(os.getenv("WRITE_OWNER_CONNECTIONS", "80"))
    if limit < 1:
        raise ValueError("WRITE_OWNER_CONNECTIONS must be positive")
    async with AsyncExitStack() as stack:
        app.state.clients = {owner: OwnerPool(limit, stack) for owner in set(app.state.owners.values())}
        app.state.qa_clients = {owner: OwnerPool(int(os.getenv("M9_GATEWAY_SLOTS", "4")), stack)
                                for owner in set(app.state.owners.values())}
        yield


app = FastAPI(lifespan=lifespan)


@app.get("/health")
async def health():
    return {"distributed": True, "shards": len(set(app.state.owners.values())),
            "transport_errors": dict(app.state.transport_errors),
            "transport_retries": dict(app.state.transport_retries)}


@app.api_route("/api/{path:path}", methods=list(ROUTES))
async def forward(path: str, request: Request):
    started = time.monotonic()
    if not re.fullmatch(ROUTES[request.method], path):
        raise HTTPException(404)
    params = request.query_params
    body = None
    if request.method == "GET":
        sid = params.get("space_id")
    else:
        try:
            body = await request.json()
        except ValueError:
            raise HTTPException(422, "invalid JSON")
        sid = body.get("space_id") if isinstance(body, dict) else None
    if not isinstance(sid, str) or not sid.strip() or any(s != sid for s in params.getlist("space_id")):
        raise HTTPException(422, "one explicit space_id required")
    slot = sha256(sid.encode()).digest()[0]
    owner = app.state.owners[slot]
    agent = path == "ask/agent"
    options = {}
    if agent:
        from apps.qa_router import check_owner
        auth = request.headers.get("authorization", "")
        check_owner(sid, auth)
        options = dict(headers={"Authorization": auth}, deadline=started + 16)
    url = owner + "/api/" + path
    headers = {"X-Write-Slot": str(slot)}
    # A keep-alive socket can close after the owner's transaction commits.
    # Only distributed note creation and revision persist a request key.
    # Reuse the exact owner and body. Forget/manual never have that contract.
    key = body.get("idempotency_key") if body else None
    replayable = request.method == "GET" or (
        (request.method == "PUT" or path == "notes") and isinstance(key, str) and key.strip()
    )
    for attempt in range(2):
        try:
            client = (app.state.qa_clients if agent else app.state.clients)[owner]
            result = await client.request(request.method, url, params=params.multi_items(), json=body, **options)
            break
        except httpx.HTTPError as exc:
            app.state.transport_errors[type(exc).__name__] += 1
            if attempt == 0 and replayable and isinstance(exc, (httpx.RemoteProtocolError, httpx.NetworkError)):
                app.state.transport_retries[request.method] += 1
                continue
            raise HTTPException(503, "space owner unavailable", headers=headers) from exc
    if "retry-after" in result.headers:
        headers["Retry-After"] = result.headers["retry-after"]
    return Response(result.content, result.status_code, headers=headers,
                    media_type=result.headers.get("content-type"))
