"""M9 guardrails and integration checks. PG tests require an isolated migrated database."""

import asyncio
import json
import os
import time
from uuid import uuid4

from fastapi import FastAPI
from fastapi.responses import JSONResponse
from fastapi.testclient import TestClient
import pytest
from pydantic import ValidationError
from sqlalchemy import text

from agent.memory_qa import Answer, Claim, CONTRACT, Lookup, pack, parse_turn, run_agent
from apps.qa_router import build_agent_router
from memory.fts_tokenizer import SemanticHashEmbedder
from memory.pg_evidence_engine import PostgresMergedMemoryEngine
from memory.pg_evidence_store import PostgresEvidenceStore, RawNoteRecord
from memory.pg_hybrid_retrieval import PostgresHybridRetriever
from memory.qa_tools import Batch, InvalidAction, Piece, ReadTools, StaleEvidence, TOOL, TOOLS


def test_contract():
    assert len(CONTRACT) == 8
    assert {t["function"]["name"] for t in CONTRACT} == set(TOOLS)
    call = {"function": {"name": "read_source", "arguments": '{"handle":"E1"}'}}
    assert parse_turn({"tool_calls": [call]}, True).call.handle == "E1"
    for calls, enabled in [([call], False), ([call, call], True)]:
        with pytest.raises(InvalidAction):
            parse_turn({"tool_calls": calls}, enabled)
    # Multi-quadrant Tasks validation (list, comma-separated, and Q1_do_first alias)
    t_multi = TOOL.validate_python({"tool": "query_tasks", "status": "todo", "quadrants": ["Q1_do_first", "Q2"]})
    assert t_multi.quadrants == ["Q1", "Q2"]
    t_csv = TOOL.validate_python({"tool": "query_tasks", "quadrant": "Q1,Q2"})
    assert t_csv.quadrant is None and t_csv.quadrants == ["Q1", "Q2"]


@pytest.mark.parametrize(
    "bad",
    [
        dict(tool="search", query="hello", space_id="other"),
        dict(tool="read_source", handle="note_id"),
        dict(tool="execute", query="write"),
        dict(tool="get_profile", subject=" "),
        dict(tool="query_tasks", status="unknown"),
        dict(tool="aggregate_events", subject="user", topic="", start="2024-01-01", end="2025-01-01"),
        dict(tool="search_by_time", start="2025-01-01", end="2025-01-01", clock="created"),
    ],
)
def test_reject_invalid(bad):
    with pytest.raises(ValidationError):
        TOOL.validate_python(bad)


def note(n, content):
    return Piece(RawNoteRecord(str(n), "s", content))


def test_evidence_budget():
    handles, rows = pack([note(i, "中文" * 1500) for i in range(20)])
    assert 0 < len(rows) == len(handles) <= 10
    assert len(json.dumps(rows, ensure_ascii=False, separators=(",", ":")).encode()) <= 6000


class MockTools:
    def search(self, query, initial):
        return Batch([note(1, "我四年前从祖国搬来"), Piece(RawNoteRecord("2", "s", "我的祖国是瑞典"), clue=True)])

    def execute(self, action, handles):
        assert action.tool == "search"
        return Batch([note(2, "我的祖国是瑞典")])

    def validate(self, pieces):
        pass


def run_flow(replies, tools=None):
    async def model(payload, allowed, timeout):
        assert allowed == (len(replies) == 2)
        return replies.pop(0), 1

    async def read(fn):
        return fn()

    return asyncio.run(run_agent(tools or MockTools(), "哪里搬来的", read=read, model=model, deadline=time.monotonic() + 16, coverage={}))


def answer(*tags):
    return Answer(action="answer", claims=[Claim(text="瑞典", evidence=list(tags))])


def test_one_followup_and_grounded_citations():
    result = run_flow([Lookup(action="lookup", call={"tool": "search", "query": "祖国是哪个国家"}), answer("E1", "E2")])
    assert result["status"] == "complete"
    assert [r["note_id"] for r in result["citations"]] == ["1", "2"]
    assert len(result["trace"]["turns"]) == 2


def test_low_score_hypothesis_requires_new_evidence():
    result = run_flow([answer("H2"), answer("E2")])
    assert result["trace"]["tool"] == "search"
    assert result["trace"]["turns"][0]["reason"] == "verify_weak_source"
    assert result["citations"][0]["clue"] is False


def test_reject_unseen_id_or_second_lookup():
    call = Lookup(action="lookup", call={"tool": "search", "query": "祖国"})
    with pytest.raises(InvalidAction):
        run_flow([call, answer("E9")])
    with pytest.raises(InvalidAction):
        run_flow([call, call])


def test_barrier_before_reads_and_model(monkeypatch):
    monkeypatch.setenv("M9_SPACE_ID", "s")
    monkeypatch.setenv("M9_OWNER_TOKEN", "test-key")
    app = FastAPI()
    app.include_router(build_agent_router(None, lambda sid, seq: JSONResponse({"target": seq}, status_code=202)))
    with TestClient(app) as client:
        endpoint = "/api/ask/agent"
        body = dict(space_id="s", question="测试", after_sequence=4)
        assert client.post(endpoint, json=body).status_code == 403
        client.headers["Authorization"] = "Bearer test-key"
        assert client.post(endpoint, json={**body, "space_id": "other"}).status_code == 403
        monkeypatch.setenv("M9_SPACE_ID", "*")
        assert client.post(endpoint, json={**body, "space_id": "other"}).status_code == 202
        monkeypatch.setenv("M9_SPACE_ID", "s")
        assert client.post(endpoint, json={**body, "actor": "admin"}).status_code == 422
        assert client.post(endpoint, json=body).status_code == 202
        monkeypatch.delenv("M9_OWNER_TOKEN")
        assert client.post(endpoint, json=body).status_code == 404


@pytest.fixture()
def pg():
    url = os.environ.get("TRACETODO_EVAL_PG_URL")
    if not url:
        pytest.skip("requires PG")
    store = PostgresEvidenceStore(url, embedder=SemanticHashEmbedder())
    sid = "m9_" + uuid4().hex
    texts = ["我现在住在杭州", "我的住处是杭州", "明天交报告", "小王参加比赛", "小王参加比赛", "小王在学校参加比赛"]
    now = "2025-03-01T12:00:00+08:00"
    first = "2025-01-01T12:00:00+08:00"
    last = "2025-02-01T00:00:00+08:00"
    notes = [dict(note_id=sid + str(i), content=s, created_at=now, event_time=last if i == 5 else first) for i, s in enumerate(texts)]
    refs = [dict(note_id=n["note_id"], note_revision=1, quote=n["content"]) for n in notes]

    def card(i, typ, payload):
        return dict(
            memory_id=sid + "c" + str(i),
            memory_type=typ,
            summary=texts[i],
            title=texts[i],
            payload=payload,
            event_time=notes[i]["event_time"],
            evidences=[refs[i]],
            canonical_key=sid + "k" + str(i),
            permalink=sid + str(i),
        )

    home = card(0, "semantic", dict(subject="user", predicate="residence", value="杭州"))
    home["evidences"].append(refs[1])
    cards = [home, card(2, "task", dict(task_status="todo", assignee="user"))] + [
        card(i, "episodic", dict(subject="小王", value=texts[i])) for i in range(3, 6)
    ]
    history = [dict(memory_id=home["memory_id"], version=1, summary=texts[0], evidences=[refs[0]])]
    try:
        PostgresMergedMemoryEngine(store).load_space_fixture(dict(space_id=sid, raw_notes=notes, memories=cards, memory_versions=history))
        yield ReadTools(PostgresHybridRetriever(store), sid)
    finally:
        store.clear_space(sid)
        store.close()


def test_pg_all_eight_tools(pg):
    def execute(tool, **kw):
        batch = pg.execute(TOOL.validate_python(dict(tool=tool, **kw)), handles)
        pg.validate(batch.items)
        return batch

    handles = {}
    assert execute("search", query="我现在住在杭州").items
    profile = execute("get_profile", subject="user")
    assert len(profile.items) == 1
    handles["E1"] = profile.items[0]
    assert execute("read_source", handle="E1").items[0] == profile.items[0]
    relations = execute("get_related_notes", handle="E1").items
    assert len(relations) == 1 and relations[0].note.note_id != profile.items[0].note.note_id
    assert execute("get_memory_history", handle="E1").items[0].history == 1
    assert len(execute("query_tasks", status="todo").items) == 1
    assert not execute("query_tasks", status="closed").items
    span = dict(start="2025-01-01", end="2025-02-01")
    assert len(execute("search_by_time", clock="event", **span).items) == 5
    assert not execute("search_by_time", clock="created", **span).items
    assert execute("aggregate_events", subject="小王", topic="比赛", **span).facts["distinct_records"] == 1
    assert (
        execute("aggregate_events", subject="小王", topic="活动", other_topics=["比赛"], start=span["start"], end="2025-03-01").facts[
            "distinct_records"
        ]
        == 2
    )
    assert not execute("aggregate_events", subject="小李", topic="比赛", **span).items
    with pytest.raises(InvalidAction):
        execute("get_memory_history", handle="E9")


@pytest.mark.parametrize("change", ["revision=revision+1", "is_forgotten=true", "sensitivity='sensitive'"])
def test_pg_stale_and_scope(pg, change):
    b = pg.execute(TOOL.validate_python(dict(tool="get_profile", subject="user")), {})
    assert b.items
    with pytest.raises(StaleEvidence):
        ReadTools(pg.ret, pg.sid + "_other").validate(b.items)
    with pg.ret.store.transaction(pg.sid) as conn:
        conn.execute(text("UPDATE notes SET " + change + " WHERE id=:id"), dict(id=b.items[0].note.note_id))
    with pytest.raises(StaleEvidence):
        pg.validate(b.items)


def test_empty_unknown_and_malformed_decisions():
    for message in ({"content": "{}"}, {"content": "not json"}, {"tool_calls": [{"function": {"name": "other", "arguments": "{}"}}]}):
        with pytest.raises(InvalidAction):
            parse_turn(message, True)


def test_weekday_uses_source_date():
    from agent.memory_qa import relative_dates

    assert relative_dates("2024-03-01T01:00:00+08:00", "Last Thu and next Friday") == {
        "Last Thu": "2024-02-29",
        "next Friday": "2024-03-08",
    }


def test_close_without_tool_call():
    from agent.memory_qa import Stop

    async def model(payload, allow, timeout):
        assert allow
        return Stop(action="abstain"), 0

    async def read(fn):
        return fn()

    r = asyncio.run(run_agent(MockTools(), "q", read=read, model=model, deadline=time.monotonic() + 16, coverage={}))
    assert r["status"] == "insufficient" and r["trace"]["tool"] is None


def test_pg_agent_http_full_cycle(pg, monkeypatch):
    monkeypatch.setenv("M9_SPACE_ID", pg.sid)
    monkeypatch.setenv("M9_OWNER_TOKEN", "test-key")
    app = FastAPI()

    async def model(payload, allow, timeout):
        if allow:
            return Lookup(action="lookup", call={"tool": "query_tasks", "status": "todo"}), 10
        assert payload["lookup"]["result"]["matching_tasks"] == 1
        tag = next(r["handle"] for r in payload["evidence"] if "交报告" in r["text"])
        return Answer(action="answer", claims=[Claim(text="明天交报告", evidence=[tag])]), 20

    app.include_router(build_agent_router(pg.ret, lambda sid, target: None, model=model))
    with TestClient(app) as client:
        result = client.post(
            "/api/ask/agent", headers={"Authorization": "Bearer test-key"}, json=dict(space_id=pg.sid, question="我现在住在杭州")
        )
        assert result.status_code == 200, result.text
        data = result.json()
        assert data["trace"]["tool"] == "query_tasks" and len(data["trace"]["turns"]) == 2
        assert data["citations"][0]["quote"] == "明天交报告"


def test_pg_inflight_forget_rejected(pg, monkeypatch):
    monkeypatch.setenv("M9_SPACE_ID", pg.sid)
    monkeypatch.setenv("M9_OWNER_TOKEN", "test-key")
    app = FastAPI()

    async def model(payload, allow, timeout):
        with pg.ret.store.transaction(pg.sid) as conn:
            conn.execute(text("UPDATE notes SET is_forgotten=true WHERE space_id=:sid"), {"sid": pg.sid})
        return answer("E1"), 10

    app.include_router(build_agent_router(pg.ret, lambda sid, target: None, model=model))
    with TestClient(app) as client:
        result = client.post(
            "/api/ask/agent", headers={"Authorization": "Bearer test-key"}, json=dict(space_id=pg.sid, question="我现在住在杭州")
        )
        assert result.status_code == 409 and "杭州" not in result.text


def test_gateway_does_not_retry_agent(monkeypatch):
    import httpx
    from apps import space_gateway as gateway

    calls = []
    monkeypatch.setenv("M9_SPACE_ID", "one")
    monkeypatch.setenv("M9_OWNER_TOKEN", "test-key")
    monkeypatch.setenv("WRITE_SHARDS", "0-255=http://owner")

    async def forward(self, method, url, **kwargs):
        calls.append(kwargs)
        raise httpx.ReadError("interrupted")

    monkeypatch.setattr(gateway.OwnerPool, "request", forward)
    with TestClient(gateway.app) as client:
        res = client.post("/api/ask/agent", headers={"Authorization": "Bearer test-key"}, json=dict(space_id="one", question="q"))
        assert res.status_code == 503
        assert len(calls) == 1 and calls[0]["headers"] == {"Authorization": "Bearer test-key"}


def test_pg_busy_and_timeout_release_slots(pg, monkeypatch):
    import httpx
    from agent.memory_qa import Stop

    monkeypatch.setenv("M9_SPACE_ID", pg.sid)
    monkeypatch.setenv("M9_OWNER_TOKEN", "test-key")
    monkeypatch.setenv("M9_INFLIGHT", "1")
    entered = asyncio.Event()
    release = asyncio.Event()
    app = FastAPI()

    async def model(payload, allow, timeout):
        entered.set()
        await release.wait()
        return Stop(action="abstain"), 0

    app.include_router(build_agent_router(pg.ret, lambda sid, target: None, model=model))

    async def requests():
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://local", headers={"Authorization": "Bearer test-key"}
        ) as c:
            body = dict(space_id=pg.sid, question="住在哪里")
            path = "/api/ask/agent"
            first = asyncio.create_task(c.post(path, json=body))
            await asyncio.wait_for(entered.wait(), 2)
            assert (await c.post(path, json=body)).status_code == 429
            release.set()
            assert (await first).status_code == 200
            release.clear()
            timed = await c.post(path, json=body, headers={"X-M9-Budget-Ms": "500"})
            assert timed.status_code == 504 and timed.json()["detail"]["stage"] == "initial_model"
            release.set()
            assert (await c.post(path, json=body)).status_code == 200

    asyncio.run(requests())


def test_event_mentions_do_not_increment_structured_count(pg):
    with pg.ret.store.transaction(pg.sid) as conn:
        conn.execute(text("UPDATE notes SET text='小王参加了徒步活动' WHERE id=:nid"), {"nid": pg.sid + "1"})
    call = TOOL.validate_python(dict(tool="aggregate_events", subject="小王", topic="徒步", start="2025-01-01", end="2025-02-01"))
    result = pg.execute(call, {})
    assert result.facts["distinct_records"] == 0 and result.facts["additional_mentions"] == 1
    assert len(result.items) == 1 and not result.items[0].card


def test_pg_card_change_detected(pg):
    result = pg.execute(TOOL.validate_python(dict(tool="get_profile", subject="user")), {})
    with pg.ret.store.transaction(pg.sid) as conn:
        conn.execute(text("UPDATE memories SET current_version=current_version+1 WHERE id=:mid"), {"mid": result.items[0].card})
    with pytest.raises(StaleEvidence):
        pg.validate(result.items)
