import asyncio

import httpx
import pytest
from fastapi.testclient import TestClient

from apps import neural_pool, space_gateway
from memory.semantic_embedder import NeuralUnavailable, PluggableEmbedder, PluggableReranker

SHARDS = "0-127=http://one,128-255=http://two"


@pytest.mark.parametrize("config", [
    "0-126=http://one,128-255=http://two",
    "0-128=http://one,128-255=http://two",
    "0-256=http://one",
])
def test_invalid_mapping(config):
    with pytest.raises(ValueError):
        space_gateway.slots(config)


def test_single_owner(monkeypatch):
    monkeypatch.setenv("WRITE_SHARDS", SHARDS)
    seen = []

    async def request(method, url, **kwargs):
        seen.append(url.split("/")[2])
        if method == "PUT":
            raise httpx.ReadTimeout("unknown outcome")
        return httpx.Response(202 if method == "POST" else 200, json={"ok": True})

    with TestClient(space_gateway.app) as client:
        clients = space_gateway.app.state.clients
        assert len(clients) == 2 and clients["http://one"] is not clients["http://two"]
        for owner in clients.values():
            monkeypatch.setattr(owner, "request", request)
        assert client.post("/api/notes", json={}).status_code == 422
        assert client.post("/api/notes?space_id=b", json={"space_id": "a"}).status_code == 422
        assert client.get("/api/ask?space_id=a&space_id=b").status_code == 422
        assert client.post("/api/demo/seed", json={"space_id": "a"}).status_code == 404
        for sid in ["a", "d"]:
            data = {"space_id": sid}
            assert client.post("/api/notes", json=data).status_code == 202
            assert client.get("/api/writes/id", params=data).status_code == 200
            assert client.put("/api/notes/id", json=data).status_code == 503
    assert seen == ["two"] * 3 + ["one"] * 3


def test_gateway_queues_per_owner_and_releases_after_cancellation(monkeypatch):
    monkeypatch.setenv("WRITE_SHARDS", SHARDS)
    monkeypatch.setenv("WRITE_OWNER_CONNECTIONS", "1")

    async def check():
        waiting = asyncio.Event()
        sockets = []

        async def fake(client, method, url):
            sockets.append(client)
            if url.endswith("slow"):
                waiting.set()
                await asyncio.Event().wait()
            return httpx.Response(200)

        monkeypatch.setattr(httpx.AsyncClient, "request", fake)
        async with space_gateway.lifespan(space_gateway.app):
            a, b = space_gateway.app.state.clients.values()
            slow = asyncio.create_task(a.request("GET", "http://one/slow"))
            await asyncio.wait_for(waiting.wait(), 2)
            queued = asyncio.create_task(a.request("GET", "http://one/fast"))
            await asyncio.wait_for(b.request("GET", "http://two/fast"), 2)
            assert not queued.done()
            slow.cancel()
            with pytest.raises(asyncio.CancelledError):
                await slow
            await asyncio.wait_for(queued, 2)
            assert sockets[0] is sockets[2] and sockets[0] is not sockets[1]
        assert all(c.is_closed for c in sockets)

    asyncio.run(check())


def test_gateway_recovers_a_closed_read_connection_but_not_a_keyless_post(monkeypatch):
    monkeypatch.setenv("WRITE_SHARDS", SHARDS)
    calls = []

    async def request(method, url, **kwargs):
        calls.append((method, url))
        if len(calls) != 2:
            raise httpx.RemoteProtocolError("server disconnected")
        return httpx.Response(200, json={})

    with TestClient(space_gateway.app) as client:
        for owner in space_gateway.app.state.clients.values():
            monkeypatch.setattr(owner, "request", request)
        assert client.get("/api/profile?space_id=a&subject=owner").status_code == 200
        broken = client.post("/api/notes", json={"space_id": "a"})
        assert broken.status_code == 503 and broken.headers["x-write-slot"]
        assert len(calls) == 3 and calls[0] == calls[1] and calls[2][0] == "POST"
        assert client.get("/health").json()["transport_errors"] == {"RemoteProtocolError": 2}


@pytest.mark.parametrize("method,path,key,attempts", [
    ("POST", "notes", "k", 2), ("PUT", "notes/one", "k", 2),
    ("POST", "notes", " ", 1), ("PUT", "notes/one", "", 1),
    ("POST", "notes/one/forget", "k", 1), ("POST", "memories/one/manual", "k", 1),
])
def test_gateway_retries_same_owner_and_only_for_durable_request_keys(monkeypatch, method, path, key, attempts):
    monkeypatch.setenv("WRITE_SHARDS", SHARDS)
    calls = []

    async def request(method, url, **kwargs):
        calls.append((method, url, kwargs["json"]))
        raise httpx.RemoteProtocolError("ambiguous outcome")

    with TestClient(space_gateway.app) as client:
        for owner in space_gateway.app.state.clients.values():
            monkeypatch.setattr(owner, "request", request)
        body = {"space_id": "a", "idempotency_key": key, "content": "a"}
        assert client.request(method, "/api/" + path, json=body).status_code == 503
        assert calls == [(method, "http://two/api/" + path, body)] * attempts
        assert client.get("/health").json()["transport_retries"] == ({method: 1} if attempts == 2 else {})


@pytest.mark.parametrize("role,payload,valid", [
    ("embed", {"texts": ["doc"]}, {"dimension": 1024, "vectors": [[0.1]*1024]}),
    ("rerank", {"query": "q", "documents": ["doc"]}, {"scores": [0.9], "logits": [2.2]}),
])
def test_model_pool(role, payload, valid, monkeypatch):
    monkeypatch.setenv("EMBED_REPLICAS", "http://embed1,http://embed2")
    monkeypatch.setenv("CE_REPLICAS", "http://rerank1,http://rerank2")
    calls = []

    async def post(url, json):
        calls.append(url)
        if len(calls) > 3:
            raise httpx.ConnectError("down")
        model = "wrong" if len(calls) == 1 else neural_pool.MODELS[role]
        return httpx.Response(200, request=httpx.Request("POST", url), json=dict(valid, model=model))

    with TestClient(neural_pool.app) as client:
        monkeypatch.setattr(neural_pool.app.state.client, "post", post)
        for code in (200, 200, 503):
            assert client.post("/"+role, json=payload).status_code == code
        assert calls == [f"http://{role}{n}/{role}" for n in (1, 2, 2, 1, 2)]
        assert client.get("/health").json()["stats"][role][1]["ok"] == 2


def test_invalid_output():
    with pytest.raises(ValueError):
        neural_pool.validate("embed", dict(model="BAAI/bge-m3", dimension=1024, vectors=[[0]]), 1)
    with pytest.raises(ValueError):
        neural_pool.validate("rerank", dict(model=neural_pool.MODELS["rerank"], scores=[float("nan")], logits=[0]), 1)


def test_model_replica_limits_are_shared_across_roles(monkeypatch):
    monkeypatch.setenv("EMBED_REPLICAS", "http://slow,http://fast")
    monkeypatch.setenv("CE_REPLICAS", "http://fast,http://slow")
    monkeypatch.setenv("MODEL_MAX_INFLIGHT", "3")
    monkeypatch.setenv("MODEL_REPLICA_LIMITS", '{"http://slow":1}')

    async def exercise():
        async with neural_pool.lifespan(neural_pool.app):
            limits = (await neural_pool.health())["limits"]
            assert limits == {"embed": [1, 3], "rerank": [3, 1]}
            async def acquire(role):
                return await neural_pool._reserve(role, neural_pool.app.state.nodes[role], [0, 1], 0)
            assert await acquire("embed") == 0
            assert [await acquire("rerank") for _ in range(4)] == [0, 0, 0, None]
            neural_pool._release("http://slow")
            assert await acquire("rerank") == 1
    asyncio.run(exercise())


@pytest.mark.parametrize("value", ['{"http://slow":false}', '{"http://slow":0}', '{"http://unused":2}', '[]'])
def test_invalid_replica_limit_fails_startup(monkeypatch, value):
    monkeypatch.setenv("EMBED_REPLICAS", "http://slow")
    monkeypatch.setenv("CE_REPLICAS", "http://slow")
    monkeypatch.setenv("MODEL_REPLICA_LIMITS", value)
    with pytest.raises(ValueError, match="MODEL_REPLICA_LIMITS"), TestClient(neural_pool.app):
        pass


def test_model_queue_prefers_local_spills_and_bounds_wait(monkeypatch):
    monkeypatch.setenv("EMBED_REPLICAS", "http://local")
    monkeypatch.setenv("CE_REPLICAS", "http://local,http://peer")
    monkeypatch.setenv("MODEL_ROUTE", "prefer_local")
    monkeypatch.setenv("MODEL_MAX_INFLIGHT", "1")
    monkeypatch.setenv("MODEL_MAX_WAITERS", "1")
    calls = []

    async def exercise():
        async with neural_pool.lifespan(neural_pool.app):
            state = neural_pool.app.state
            release = asyncio.Event()

            async def post(url, json):
                calls.append(url)
                await release.wait()
                return httpx.Response(200, request=httpx.Request("POST", url), json={
                    "model": neural_pool.MODELS["rerank"], "scores": [0.8], "logits": [1.38]})

            monkeypatch.setattr(state.client, "post", post)

            async def run():
                return await neural_pool.infer("rerank", {"query": "q", "documents": ["d"]})

            group = [asyncio.create_task(run()) for _ in range(3)]
            await asyncio.sleep(0)
            assert len(state.waiters) == 1
            with pytest.raises(neural_pool.HTTPException) as busy:
                await run()
            assert busy.value.status_code == 503
            release.set()
            assert len(await asyncio.gather(*group)) == 3
            assert calls == ["http://local/rerank", "http://peer/rerank", "http://local/rerank"]
            assert not state.waiters and state.rejected == 1
            state.wait_s = 0.01
            async with state.capacity["http://local"], state.capacity["http://peer"]:
                with pytest.raises(neural_pool.HTTPException) as busy:
                    await run()
                assert busy.value.status_code == 503
            assert state.rejected == 2 and not state.waiters

    asyncio.run(exercise())


def test_model_capacity_handoff_respects_order_roles_and_cancellation(monkeypatch):
    monkeypatch.setenv("MODEL_MAX_INFLIGHT", "1")
    monkeypatch.setenv("EMBED_REPLICAS", "http://a")
    monkeypatch.setenv("CE_REPLICAS", "http://a,http://b")

    async def exercise():
        async with neural_pool.lifespan(neural_pool.app):
            state = neural_pool.app.state
            a, b = state.nodes["rerank"]
            await state.capacity[a].acquire()
            await state.capacity[b].acquire()

            def wait(role):
                replicas = state.nodes[role]
                return asyncio.create_task(neural_pool._reserve(role, replicas, list(range(len(replicas))), 2))

            first, second, third, fourth = wait("embed"), wait("embed"), wait("rerank"), wait("embed")
            await asyncio.sleep(0)
            assert len(state.waiters) == 4
            neural_pool._release(b)
            assert await third == 1 and not first.done()
            neural_pool._release(a)
            # Cancel right after the handoff, before the waiter can resume.
            first.cancel()
            with pytest.raises(asyncio.CancelledError):
                await first
            assert await second == 0 and not fourth.done()
            neural_pool._release(a)
            newcomer = wait("embed")
            assert await fourth == 0 and not newcomer.done()
            newcomer.cancel()
            with pytest.raises(asyncio.CancelledError):
                await newcomer
            neural_pool._release(a)
            neural_pool._release(b)
            assert not state.waiters and all(not c.locked() for c in state.capacity.values())

    asyncio.run(exercise())


def test_distributed_no_hash_substitution(monkeypatch):
    monkeypatch.setenv("TRACETODO_DISTRIBUTED", "1")
    calls = []

    def unavailable(*args, **kwargs):
        calls.append(args[0].full_url)
        raise TimeoutError()

    monkeypatch.setattr("memory.semantic_embedder.urllib_request.urlopen", unavailable)
    embed = PluggableEmbedder(embed_url="http://pool")
    rerank = PluggableReranker(rerank_url="http://pool")
    assert not calls and embed.model_tag == neural_pool.MODELS["embed"]
    assert embed.active_backend == "pending" and not rerank.active
    with pytest.raises(NeuralUnavailable):
        embed.embed("hello")
    with pytest.raises(NeuralUnavailable):
        rerank.score_pairs("q", ["doc"])
    assert calls == ["http://pool/embed", "http://pool/rerank"]


def test_readiness_and_saturation(monkeypatch):
    monkeypatch.setenv("EMBED_REPLICAS", "http://one,http://two")
    monkeypatch.setenv("CE_REPLICAS", "http://one")
    monkeypatch.setenv("MODEL_MAX_INFLIGHT", "1")

    async def get(url, **kwargs):
        if url.startswith("http://one/"):
            raise httpx.ConnectError("offline")
        return httpx.Response(200, request=httpx.Request("GET", url),
                              json=dict(status="ok", embed_model="BAAI/bge-m3", dimension=1024))

    with TestClient(neural_pool.app) as client:
        state = neural_pool.app.state
        monkeypatch.setattr(state.client, "get", get)
        result = client.get("/ready")
        assert result.status_code == 503
        assert result.json() == {"embed": [False, True], "rerank": [False]}
        client.portal.call(state.capacity["http://one"].acquire)
        assert client.post("/rerank", json={"documents": ["doc"]}).status_code == 503
        assert state.stats["rerank"][0]["busy"] == 1


@pytest.mark.parametrize("role", ["embed", "rerank"])
def test_lazy_pool_validates_first_real_response(monkeypatch, role):
    import io
    import json

    monkeypatch.setenv("TRACETODO_DISTRIBUTED", "1")
    models = iter(["other-model", neural_pool.MODELS[role]])

    def response(*args, **kwargs):
        body = dict(model=next(models), vectors=[[1.0] * 1024], scores=[0.9], logits=[2.0])
        return io.BytesIO(json.dumps(body).encode())

    monkeypatch.setattr("memory.semantic_embedder.urllib_request.urlopen", response)
    embed = PluggableEmbedder(embed_url="http://pool")
    rerank = PluggableReranker(rerank_url="http://pool")

    def request():
        return embed.embed("text") if role == "embed" else rerank.score_pairs("question", ["passage"])

    with pytest.raises(NeuralUnavailable):
        request()
    assert request() == ([1.0] * 1024 if role == "embed" else ([0.9], [2.0]))
