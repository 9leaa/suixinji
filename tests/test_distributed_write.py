"""Run only against an isolated, migrated Postgres DB and dedicated Redis."""

import os
import uuid
from concurrent.futures import ThreadPoolExecutor

import pytest
from sqlalchemy import text

pytestmark = pytest.mark.skipif(os.getenv("RUN_WRITE_INTEGRATION") != "1", reason="requires isolated PG + Redis")


@pytest.fixture
def env():
    from apps.merged_eval_api import pipeline
    from fastapi.testclient import TestClient
    from apps.merged_eval_api import app

    assert pipeline and os.environ["DATABASE_URL"] == os.environ["TRACETODO_EVAL_PG_URL"]
    return pipeline, "test_" + uuid.uuid4().hex, TestClient(app)


def test_distributed_api_uses_configured_connection_budget(env):
    from infrastructure.database import get_engine

    pipe, *_ = env
    assert pipe.store.engine is get_engine("memory-api")


def test_trace_listing_is_scoped_even_with_a_blank_space(env):
    _, sid, client = env
    client.get("/api/tasks", params={"space_id": sid}).raise_for_status()
    own = client.get("/api/traces", params={"space_id": sid}).raise_for_status().json()["traces"]
    assert own and all(x["space_id"] == sid and not x["input"] for x in own)
    for other in ("", sid + "_other"):
        traces = client.get("/api/traces", params={"space_id": other}).raise_for_status().json()["traces"]
        assert not any(x["space_id"] == sid for x in traces)


def test_distributed_api_compresses_large_results_without_losing_evidence(env):
    pipe, sid, client = env
    pipe.receive(sid, "我今天参加了项目会议第500场")
    finish_write(pipe, sid, 1)
    q = dict(space_id=sid, q="我今天参加了项目会议第500场吗？")
    encoded = client.get("/api/ask", params=q, headers={"Accept-Encoding": "gzip"}).raise_for_status()
    plain = client.get("/api/ask", params=q, headers={"Accept-Encoding": "identity"}).raise_for_status()
    assert encoded.headers["content-encoding"] == "gzip" and "content-encoding" not in plain.headers
    assert len(encoded.content) > int(encoded.headers["content-length"])
    assert encoded.json()["answer_citations"] == plain.json()["answer_citations"]
    assert encoded.json()["answer"] == plain.json()["answer"]


def rows(pipe, sql, **kw):
    with pipe.store.engine.begin() as c:
        return c.execute(text(sql), kw).mappings().all()


def claim(pipe, sid, role, seq):
    from repositories.postgres.tasks import claim_task

    task = rows(
        pipe,
        """SELECT t.id FROM tasks t JOIN write_events e ON t.payload_json->>'event'=e.inbox_id
    WHERE e.space_id=:sid AND t.task_type=:role AND e.seq=:seq""",
        sid=sid,
        role="write_" + role,
        seq=seq,
    )[0]
    claimed = claim_task(task["id"], "test")
    assert claimed
    return claimed


def apply(pipe, task):
    from repositories.postgres.tasks import commit_prepared_task

    return commit_prepared_task(task, pipe.handle(task).apply_in_session)


def test_duplicate_and_window(env):
    pipe, sid, client = env

    def post(i):
        return pipe.receive(sid, "今天参加了会议" + str(i), idempotency_key=str(i))

    with ThreadPoolExecutor(max_workers=8) as pool:
        items = list(pool.map(post, [0] * 8 + list(range(1, 10))))
    assert len({r["note_id"] for r in items}) == 10
    assert sorted(set(r["sequence_no"] for r in items)) == list(range(1, 11))
    assert len(rows(pipe, "SELECT * FROM tasks WHERE space_id=:s AND task_type='write_extract'", s=sid)) == 8
    assert client.post("/api/notes", json=dict(space_id=sid, content="changed", idempotency_key="0")).status_code == 409
    assert client.get("/api/ask", params=dict(space_id=sid, q="任务", after_sequence=10)).status_code == 202
    assert apply(pipe, claim(pipe, sid, "extract", 1))
    assert apply(pipe, claim(pipe, sid, "commit", 1))
    assert rows(pipe, "SELECT phase FROM write_events WHERE seq=9 AND space_id=:s", s=sid)[0]["phase"] == "extract"


@pytest.mark.parametrize("inline", [False, True])
def test_out_of_order_and_fencing(env, inline, monkeypatch):
    from repositories.postgres.tasks import claim_task, commit_prepared_task

    pipe, sid, client = env
    monkeypatch.setattr(pipe, "inline_commit", inline)
    first = client.post("/api/notes", json=dict(space_id=sid, content="明天必须提交季度周报"))
    assert first.status_code == 202
    second = pipe.receive(sid, "刚才那个已经搞定了")
    assert apply(pipe, claim(pipe, sid, "extract", 2))
    assert not rows(pipe, "SELECT * FROM tasks WHERE space_id=:s AND task_type='write_commit'", s=sid)
    if not inline:
        assert apply(pipe, claim(pipe, sid, "extract", 1))
    t = claim(pipe, sid, "extract" if inline else "commit", 1)
    plan = pipe.handle(t)

    def crash(s):
        plan.apply_in_session(s)
        raise RuntimeError("injected")

    with pytest.raises(RuntimeError, match="injected"):
        commit_prepared_task(t, crash)
    assert not rows(pipe, "SELECT * FROM memories WHERE space_id=:s", s=sid)
    rows(pipe, "UPDATE tasks SET lease_expires_at=now()-interval '1 second' WHERE id=:i RETURNING id", i=t["id"])
    fresh = claim_task(t["id"], "replacement")
    assert not commit_prepared_task(t, plan.apply_in_session)
    assert apply(pipe, fresh)
    assert not commit_prepared_task(fresh, plan.apply_in_session)
    if inline:
        assert len(rows(pipe, "SELECT id FROM tasks WHERE space_id=:s AND task_type='write_commit'", s=sid)) == 1
    assert apply(pipe, claim(pipe, sid, "commit", 2))
    assert rows(pipe, "SELECT current_version,task_status FROM memories WHERE space_id=:s", s=sid) == [
        dict(current_version=2, task_status="done")
    ]
    status = client.get("/api/writes/" + second["inbox_id"], params={"space_id": sid}).json()
    assert status["memory_watermark"] == 2
    assert client.get("/api/tasks", params=dict(space_id=sid, after_sequence=2)).status_code == 200


def test_async_vector_commit_does_not_rewrite_fts(env):
    from repositories.postgres.tasks import claim_task
    from sqlalchemy import event

    pipe, sid, _ = env
    pipe.receive(sid, "我现在住在德清")
    finish_write(pipe, sid, 1)

    def current():
        return rows(pipe, """SELECT n.xmin AS nver, m.xmin AS mver, n.fts_tokens, m.fts_body_tokens
                        FROM notes n JOIN memories m USING (space_id) WHERE n.space_id=:s""", s=sid)

    before = current()
    assert len(before) == 1 and before[0]["fts_tokens"] and before[0]["fts_body_tokens"]
    jobs = rows(pipe, "SELECT id FROM tasks WHERE space_id=:s AND task_type='write_embed'", s=sid)
    assert len(jobs) == 2
    queries = []

    def record(_conn, _cursor, statement, *_args):
        queries.append(statement.lower())

    event.listen(pipe.store.engine, "before_cursor_execute", record)
    try:
        for job in jobs:
            assert apply(pipe, claim_task(job["id"], "embed"))
    finally:
        event.remove(pipe.store.engine, "before_cursor_execute", record)
    assert not any("memory_sources" in sql for sql in queries)
    assert before == current()
    assert rows(pipe, "SELECT n.id FROM notes n JOIN note_embeddings v ON v.note_id=n.id WHERE n.space_id=:s", s=sid)
    assert rows(pipe, "SELECT m.id FROM memories m JOIN memory_vectors v ON v.memory_id=m.id WHERE m.space_id=:s", s=sid)


@pytest.mark.parametrize("inline", [False, True])
def test_late_edit_and_vector(env, inline, monkeypatch):
    from repositories.postgres.tasks import claim_task, commit_prepared_task

    pipe, sid, client = env
    monkeypatch.setattr(pipe, "inline_commit", inline)
    r = pipe.receive(sid, "我现在住在成都")
    if not inline:
        assert apply(pipe, claim(pipe, sid, "extract", 1))
    t = claim(pipe, sid, "extract" if inline else "commit", 1)
    plan = pipe.handle(t)
    v = claim_task(rows(pipe, "SELECT id FROM tasks WHERE space_id=:s AND task_type='write_embed'", s=sid)[0]["id"], "embed")
    vector = pipe.handle(v)
    response = client.put("/api/notes/" + r["note_id"], json=dict(space_id=sid, new_content="我现在住在上海"))
    assert response.status_code == 202
    assert commit_prepared_task(t, plan.apply_in_session)
    assert commit_prepared_task(v, vector.apply_in_session)
    assert not rows(pipe, "SELECT * FROM note_embeddings WHERE note_id=:i", i=r["note_id"])
    assert not rows(pipe, "SELECT * FROM memories WHERE space_id=:s", s=sid)
    assert apply(pipe, claim(pipe, sid, "extract", 2))
    if not inline:
        assert apply(pipe, claim(pipe, sid, "commit", 2))
    else:
        assert not rows(pipe, "SELECT id FROM tasks WHERE space_id=:s AND task_type='write_commit'", s=sid)
    assert "上海" in rows(pipe, "SELECT content FROM memories WHERE space_id=:s", s=sid)[0]["content"]


def test_terminal_failure_and_republish(env):
    pipe, sid, _ = env
    pipe.receive(sid, "明天必须提交季度周报")
    pipe.receive(sid, "我现在住在上海")
    assert apply(pipe, claim(pipe, sid, "extract", 2))
    rows(
        pipe,
        "UPDATE tasks SET status='dead_letter' WHERE task_type='write_extract' AND space_id=:s AND status='queued' RETURNING id",
        s=sid,
    )
    pipe.recover()
    assert pipe.progress(sid)["memory_gap_sequence_no"] == 1
    assert apply(pipe, claim(pipe, sid, "commit", 2))
    assert pipe.progress(sid)["memory_watermark"] == 2
    t = rows(
        pipe, "UPDATE tasks SET created_at=now()-interval '2 minutes' WHERE task_type='write_embed' AND space_id=:s RETURNING id", s=sid
    )[0]
    from memory.distributed_write import RECOVERY_QUOTAS

    ahead = rows(pipe, """SELECT count(*) AS n FROM tasks WHERE task_type='write_embed'
        AND status IN ('queued','running') AND COALESCE(republish_after,created_at)
        <= (SELECT created_at FROM tasks WHERE id=:i)""", i=t["id"])[0]["n"]
    for _ in range(1 + ahead // dict(RECOVERY_QUOTAS)["write_embed"]):
        pipe.recover()
        if rows(pipe, "SELECT 1 FROM tasks WHERE id=:i AND republish_after IS NOT NULL", i=t["id"]):
            break
    pipe.recover()
    assert len(rows(pipe, "SELECT id FROM outbox_events WHERE aggregate_id=:i", i=t["id"])) == 2


def test_model_routes_dependent_message_once(env, monkeypatch):
    import json

    pipe, sid, _ = env
    calls = []

    class Model:
        def chat(self, messages, **kwargs):
            req = json.loads(messages[1]["content"])
            calls.append(req)
            action = "upsert" if not req["cards"] else "complete_task"
            return json.dumps(
                [
                    dict(
                        memory_type="task",
                        title="提交季度周报",
                        summary=req["text"],
                        canonical_key="task:weekly",
                        payload={"task_status": "todo", "assignee": "self"},
                        mutation_hint=action,
                        quote=req["text"],
                        target_id=req["cards"][0]["id"] if req["cards"] else None,
                    )
                ]
            )

    monkeypatch.setattr(pipe, "llm", Model())
    pipe.receive(sid, "明天提交季度周报")
    pipe.receive(sid, "刚才那个已经交了")
    for i in [2, 1]:
        assert apply(pipe, claim(pipe, sid, "extract", i))
    assert len(calls) == 1
    for i in [1, 2]:
        assert apply(pipe, claim(pipe, sid, "commit", i))
    assert len(calls) == 2 and calls[-1]["previous"] == ["明天提交季度周报"]
    assert rows(pipe, "SELECT task_status FROM memories WHERE space_id=:s", s=sid) == [{"task_status": "done"}]


def test_ambiguous_and_forget(env):
    from repositories.postgres.tasks import commit_prepared_task

    pipe, sid, client = env
    for i, raw in enumerate(["明天必须提交季度周报", "明天必须修复微信支付回调超时", "刚才那个搞定了"], 1):
        r = pipe.receive(sid, raw)
        assert apply(pipe, claim(pipe, sid, "extract", i))
        assert apply(pipe, claim(pipe, sid, "commit", i))
    assert client.get("/api/writes/" + r["inbox_id"], params=dict(space_id=sid)).json()["status"] == "pending_review"
    assert len(rows(pipe, "SELECT id FROM memories WHERE space_id=:s AND task_status='todo'", s=sid)) == 2
    r = pipe.receive(sid, "我现在住在上海")
    t = claim(pipe, sid, "extract", 4)
    plan = pipe.handle(t)
    res = client.post("/api/notes/" + r["note_id"] + "/forget", json=dict(space_id=sid))
    assert res.status_code == 200
    assert commit_prepared_task(t, plan.apply_in_session)
    assert apply(pipe, claim(pipe, sid, "commit", 4))
    assert client.get("/api/writes/" + r["inbox_id"], params=dict(space_id=sid)).json()["status"] == "superseded"


def test_batch_vectors():
    from apps.write_worker import BatchVectors

    class Fake:
        active_backend = "local"
        sizes = []

        def embed_batch(self, texts, is_query):
            self.sizes.append(len(texts))
            return [[int(x)] for x in texts]

    batch = BatchVectors(Fake())
    with ThreadPoolExecutor(max_workers=8) as pool:
        assert list(pool.map(batch, map(str, range(8)))) == [[i] for i in range(8)]
    assert max(Fake.sizes) > 1


@pytest.fixture
def dual_pipe(env, monkeypatch):
    import json
    from memory.dual_extraction import DualExtractor

    pipe, sid, _ = env

    class Model:
        model = "stub"

        def __init__(self):
            self.calls = []
            self.down = set()
            self.ambiguous = False

        def chat(self, messages, **kwargs):
            data = json.loads(messages[-1]["content"])
            raw = data["text"]
            if "cards" in data:
                self.calls.append(("resolve", raw))
                if self.ambiguous:
                    return '{"candidates":[]}'
                assert raw == "那个改到周五"
                assert data["previous"] == ["提交周报"]
                (card,) = data["cards"]
                return json.dumps(
                    {
                        "candidates": [
                            dict(
                                memory_type="task",
                                title=card["title"],
                                summary="周五交周报",
                                target_id=card["id"],
                                quote=raw,
                                payload={"due_expression": "周五"},
                            )
                        ]
                    }
                )
            lane = "A" if kwargs["response_schema"]["title"] == "TasksAndPreferences" else "B"
            self.calls.append((lane, raw))
            if lane in self.down:
                raise TimeoutError("test")
            result = dict(candidates=[])
            if lane == "A" and raw == "提交周报":
                result["candidates"] = [dict(memory_type="task", task=raw, task_status="todo", evidence_span=raw)]
            if lane == "A" and "那个改到周五" in raw:
                result["pending_fragments"] = [dict(fragment="那个改到周五", reason="改期")]
            if lane == "B" and "我住杭州" in raw:
                result["candidates"] = [
                    dict(memory_type="semantic", content="用户住杭州", evidence_span="我住杭州", predicate="residence", value="杭州")
                ]
            return json.dumps(result)

    model = Model()
    extractor = DualExtractor(model)
    monkeypatch.setattr(pipe, "llm", model)
    monkeypatch.setattr(pipe, "extractor", extractor)
    yield pipe, sid, model
    extractor.close()


@pytest.mark.parametrize("ambiguous", [False, True])
def test_dual_mixed_resolve_only_fragment_and_order(dual_pipe, ambiguous):
    pipe, sid, model = dual_pipe
    model.ambiguous = ambiguous
    pipe.receive(sid, "提交周报")
    pipe.receive(sid, "那个改到周五，我住杭州", event_time="2026-12-28T10:00:00+08:00")
    assert apply(pipe, claim(pipe, sid, "extract", 2))
    assert not rows(pipe, "SELECT id FROM tasks WHERE space_id=:s AND task_type='write_commit'", s=sid)
    assert apply(pipe, claim(pipe, sid, "extract", 1))
    assert apply(pipe, claim(pipe, sid, "commit", 1))
    assert apply(pipe, claim(pipe, sid, "commit", 2))
    assert model.calls[-1] == ("resolve", "那个改到周五")
    assert len(model.calls) == 5
    (event,) = rows(pipe, "SELECT phase,candidates FROM write_events WHERE space_id=:s AND seq=2", s=sid)
    assert event["phase"] == ("pending_review" if ambiguous else "completed")
    assert event["candidates"] is None
    cards = rows(pipe, "SELECT memory_type,current_version,scope_json FROM memories WHERE space_id=:s ORDER BY memory_type DESC", s=sid)
    assert len(cards) == (1 if ambiguous else 2)
    assert cards[0]["current_version"] == (1 if ambiguous else 2)
    if not ambiguous:
        assert cards[0]["scope_json"]["payload"]["due_at"] == "2027-01-01"
        assert cards[1]["memory_type"] == "semantic"
    assert pipe.progress(sid)["memory_watermark"] == 2


def test_inline_independent_dual_preserves_the_commit_gate_for_references(dual_pipe, monkeypatch):
    pipe, sid, model = dual_pipe
    monkeypatch.setattr(pipe, "inline_commit", True)
    pipe.receive(sid, "提交周报")
    assert apply(pipe, claim(pipe, sid, "extract", 1))
    assert not rows(pipe, "SELECT id FROM tasks WHERE space_id=:s AND task_type='write_commit'", s=sid)
    assert pipe.progress(sid)["memory_watermark"] == 1
    pipe.receive(sid, "那个改到周五，我住杭州", event_time="2026-12-28T10:00:00+08:00")
    assert apply(pipe, claim(pipe, sid, "extract", 2))
    assert pipe.progress(sid)["memory_watermark"] == 1
    assert len(model.calls) == 4
    assert apply(pipe, claim(pipe, sid, "commit", 2))
    assert model.calls[-1] == ("resolve", "那个改到周五")
    assert pipe.progress(sid)["memory_watermark"] == 2
    assert len(rows(pipe, "SELECT id FROM memories WHERE space_id=:s", s=sid)) == 2


def test_dual_empty_no_second_call(dual_pipe):
    pipe, sid, model = dual_pipe
    pipe.receive(sid, "好的，谢谢。")
    assert apply(pipe, claim(pipe, sid, "extract", 1))
    assert apply(pipe, claim(pipe, sid, "commit", 1))
    assert len(model.calls) == 2
    assert not rows(pipe, "SELECT * FROM memories WHERE space_id=:s", s=sid)
    assert rows(pipe, "SELECT phase FROM write_events WHERE space_id=:s", s=sid) == [{"phase": "completed"}]


def test_dual_partial_retry_reclaims_only_failed_lane(dual_pipe):
    from repositories.postgres.tasks import claim_task

    pipe, sid, model = dual_pipe
    pipe.receive(sid, "提交周报")
    task = claim(pipe, sid, "extract", 1)
    model.down.add("B")
    with pytest.raises(RuntimeError, match="B:TimeoutError"):
        pipe.handle(task)
    (event,) = rows(pipe, "SELECT * FROM write_events WHERE space_id=:s", s=sid)
    assert event["phase"] == "extract" and set(event["candidates"]["branches"]) == {"A"}
    assert pipe.progress(sid)["memory_watermark"] == 0
    assert not rows(pipe, "SELECT * FROM memories WHERE space_id=:s", s=sid)
    rows(pipe, "UPDATE tasks SET lease_expires_at=now()-interval '1 second' WHERE id=:i RETURNING id", i=task["id"])
    pipe.save_partial(task, event, {"invalid": "expired"})
    assert rows(pipe, "SELECT candidates FROM write_events WHERE space_id=:s", s=sid)[0]["candidates"] == event["candidates"]
    replacement = claim_task(task["id"], "replacement")
    pipe.save_partial(task, event, {"invalid": "stale"})
    model.down.clear()
    assert apply(pipe, replacement)
    assert apply(pipe, claim(pipe, sid, "commit", 1))
    assert model.calls.count(("A", "提交周报")) == 1
    assert model.calls.count(("B", "提交周报")) == 2
    assert rows(pipe, "SELECT current_version FROM memories WHERE space_id=:s", s=sid) == [{"current_version": 1}]


@pytest.mark.parametrize("forget", [True, False])
def test_dual_stale_checkpoints_and_results_discarded(dual_pipe, forget):
    from repositories.postgres.tasks import commit_prepared_task

    pipe, sid, model = dual_pipe
    rec = pipe.receive(sid, "我住杭州")
    task = claim(pipe, sid, "extract", 1)
    (event,) = rows(pipe, "SELECT * FROM write_events WHERE space_id=:s", s=sid)
    plan = pipe.handle(task)
    if forget:
        pipe.mutate(sid, "forget", rec["note_id"], span_to_forget="")
    else:
        pipe.receive(sid, "我住上海", edit_id=rec["note_id"])
    pipe.save_partial(task, event, {"invalid": "stale"})
    assert rows(pipe, "SELECT candidates FROM write_events WHERE space_id=:s AND seq=1", s=sid) == [{"candidates": None}]
    assert commit_prepared_task(task, plan.apply_in_session)
    assert apply(pipe, claim(pipe, sid, "commit", 1))
    assert rows(pipe, "SELECT phase FROM write_events WHERE space_id=:s AND seq=1", s=sid) == [{"phase": "superseded"}]
    assert not rows(pipe, "SELECT * FROM memories WHERE space_id=:s", s=sid)


def test_context_cannot_see_later_revision_of_earlier_note(dual_pipe, monkeypatch):
    pipe, sid, _ = dual_pipe
    pipe.receive(sid, "提交周报")
    previous = pipe.receive(sid, "好的，谢谢。")
    for seq in (1, 2):
        assert apply(pipe, claim(pipe, sid, "extract", seq))
        assert apply(pipe, claim(pipe, sid, "commit", seq))
    pipe.receive(sid, "刚才那个改到周五")
    pipe.receive(sid, "我住杭州", edit_id=previous["note_id"])
    seen = []

    def inspect(note, cards, context, *, fragment):
        seen.append((note.sequence_no, context))
        return []

    monkeypatch.setattr(pipe, "infer", inspect)
    assert apply(pipe, claim(pipe, sid, "extract", 3))
    assert apply(pipe, claim(pipe, sid, "commit", 3))
    assert seen == [(3, ["提交周报"])]


def finish_write(pipe, sid, seq):
    assert apply(pipe, claim(pipe, sid, "extract", seq))
    assert apply(pipe, claim(pipe, sid, "commit", seq))


@pytest.mark.parametrize("span", ["我住杭州", "住杭", ""])
def test_erasure_follows_evidence_through_history_and_overview(env, dual_pipe, span):
    import json

    pipe, sid, _ = dual_pipe
    client = env[2]
    r = pipe.receive(sid, "我住杭州。")
    finish_write(pipe, sid, 1)
    (m,) = rows(pipe, "SELECT id,content FROM memories WHERE space_id=:s", s=sid)
    assert m["content"] == "用户住杭州"
    history = "/api/memories/" + m["id"] + "/history"
    assert client.get(history, params=dict(space_id=sid)).json()["versions"]
    path = "/api/notes/" + r["note_id"] + "/forget"
    for invalid in ("不存在", "  "):
        before = client.post(path, json=dict(space_id=sid, span_to_forget=invalid))
        assert before.status_code >= 400
    response = client.post(path, json=dict(space_id=sid, span_to_forget=span))
    assert response.status_code == 200 and response.json()["revision"] == 2
    assert response.json()["forgotten_memory_ids"] == [m["id"]]
    assert client.get(history, params=dict(space_id=sid)).json()["versions"] == []
    view = client.get("/api/overview", params=dict(space_id=sid)).json()
    assert not view["memories"] and "杭州" not in json.dumps([view, response.json()], ensure_ascii=False)
    for table, field in (("memory_vectors", "memory_id"), ("memory_sources", "memory_id"), ("memory_versions", "memory_id")):
        assert not rows(pipe, f"SELECT 1 FROM {table} WHERE {field}=:i", i=m["id"])
    assert not rows(pipe, "SELECT 1 FROM notes n WHERE n.space_id=:s AND n::text LIKE '%杭州%'", s=sid)
    assert not rows(pipe, "SELECT 1 FROM memories m WHERE m.space_id=:s AND m::text LIKE '%杭州%'", s=sid)


def test_full_forget_after_edit_clears_superseded_history(env):
    pipe, sid, _ = env
    r = pipe.receive(sid, "我现在住在宁波")
    finish_write(pipe, sid, 1)
    pipe.receive(sid, "我现在住在长沙", edit_id=r["note_id"])
    finish_write(pipe, sid, 2)
    pipe.mutate(sid, "forget", r["note_id"])
    assert not rows(pipe, "SELECT 1 FROM memories WHERE space_id=:s AND status!='forgotten'", s=sid)
    assert not rows(pipe, """SELECT 1 FROM memory_versions v JOIN memories m ON m.id=v.memory_id WHERE m.space_id=:s""", s=sid)


def test_forget_rolls_back_to_supported_version(env):
    pipe, sid, client = env
    pipe.receive(sid, "我住在成都")
    change = pipe.receive(sid, "我现在搬到上海了")
    finish_write(pipe, sid, 1)
    finish_write(pipe, sid, 2)
    (cur,) = rows(pipe, "SELECT id,current_version,object_value FROM memories WHERE space_id=:s", s=sid)
    assert (cur["current_version"], cur["object_value"]) == (2, "上海")
    pipe.mutate(sid, "forget", change["note_id"])
    (new,) = rows(pipe, "SELECT current_version,object_value FROM memories WHERE space_id=:s AND status='active'", s=sid)
    assert (new["current_version"], new["object_value"]) == (3, "成都")
    history = client.get("/api/memories/" + cur["id"] + "/history", params=dict(space_id=sid)).json()["versions"]
    assert [v["version"] for v in history] == [1, 3] and "上海" not in str(history)


@pytest.mark.parametrize("already_extracted", [True, False])
def test_partial_forget_requeues_only_visible_revision(dual_pipe, already_extracted, monkeypatch):
    pipe, sid, _ = dual_pipe
    r = pipe.receive(sid, "删掉前半句，我住杭州")
    if already_extracted:
        assert apply(pipe, claim(pipe, sid, "extract", 1))
    monkeypatch.setenv("WRITE_BACKLOG_LIMIT", "1")
    receipt = pipe.mutate(sid, "forget", r["note_id"], span_to_forget="删掉前半句")
    assert (receipt["sequence_no"], receipt["revision"]) == (2, 2)
    if not already_extracted:
        assert apply(pipe, claim(pipe, sid, "extract", 1))
    assert apply(pipe, claim(pipe, sid, "extract", 2))
    for seq in (1, 2):
        assert apply(pipe, claim(pipe, sid, "commit", seq))
    assert rows(pipe, "SELECT phase FROM write_events WHERE space_id=:s ORDER BY seq", s=sid) == [
        {"phase": "superseded"}, {"phase": "completed"}
    ]
    assert rows(pipe, """SELECT note_revision, quote FROM memory_sources WHERE note_id=:n""", n=r["note_id"]) == [
        {"note_revision": 2, "quote": "我住杭州"}
    ]
    assert pipe.progress(sid)["memory_watermark"] == 2


def test_review_requeue_is_versioned_and_idempotent(dual_pipe, env):
    pipe, sid, model = dual_pipe
    client = env[2]
    r = pipe.receive(sid, "那个改到周五，我住杭州")
    finish_write(pipe, sid, 1)
    assert not rows(pipe, "SELECT 1 FROM memories WHERE space_id=:s", s=sid)
    view = client.get("/api/overview", params=dict(space_id=sid)).json()
    assert view["notes"][0]["review_inbox_id"] == r["inbox_id"]
    assert rows(pipe, "SELECT memory_status FROM inbox_messages WHERE id=:i", i=r["inbox_id"]) == [{"memory_status": "pending_review"}]
    path = "/api/notes/" + r["note_id"]
    body = dict(space_id=sid, new_content="我住杭州", review_inbox_id=r["inbox_id"], idempotency_key="retry-once")
    assert client.put(path, json=dict(body, re_extract=False)).status_code == 409
    with ThreadPoolExecutor(max_workers=4) as pool:
        receipts = list(pool.map(lambda _: client.put(path, json=body).json(), range(4)))
    assert len({item["inbox_id"] for item in receipts}) == 1
    assert client.put(path, json=dict(body, idempotency_key="stale")).status_code == 409
    finish_write(pipe, sid, 2)
    assert pipe.progress(sid)["memory_watermark"] == 2
    assert rows(pipe, "SELECT phase FROM write_events WHERE space_id=:s ORDER BY seq", s=sid) == [
        {"phase": "superseded"}, {"phase": "completed"}
    ]
    assert rows(pipe, "SELECT current_version FROM memories WHERE space_id=:s", s=sid) == [{"current_version": 1}]


@pytest.mark.parametrize("locked,extra", [(True, {}), (False, {"task_status": "done"}), (False, {"assignee": "乙"})])
def test_disallowed_change_blocks_entire_mixed_message(dual_pipe, monkeypatch, locked, extra):
    import json

    pipe, sid, model = dual_pipe
    pipe.receive(sid, "提交周报")
    finish_write(pipe, sid, 1)
    (task,) = rows(pipe, "SELECT id FROM memories WHERE space_id=:s", s=sid)
    if locked:
        pipe.mutate(sid, "manual", task["id"], expected_version=1, lock_for_user=True)
    chat = model.chat

    def resolver(messages, **kwargs):
        answer = json.loads(chat(messages, **kwargs))
        if "cards" in json.loads(messages[-1]["content"]):
            answer["candidates"][0]["payload"].update(extra)
        return json.dumps(answer)

    monkeypatch.setattr(model, "chat", resolver)
    pipe.receive(sid, "那个改到周五，我住杭州")
    finish_write(pipe, sid, 2)
    assert rows(pipe, "SELECT phase FROM write_events WHERE space_id=:s AND seq=2", s=sid) == [{"phase": "pending_review"}]
    assert rows(pipe, "SELECT task_status,current_version FROM memories WHERE space_id=:s", s=sid) == [
        {"task_status": "todo", "current_version": 2 if locked else 1}
    ]


def test_scoped_identity_is_preserved_through_commit(dual_pipe, monkeypatch):
    import json

    pipe, sid, model = dual_pipe
    inputs = {}
    for interval in ("本周", "下周"):
        raw = interval + "核对新设备入库清单"
        inputs[raw] = dict(memory_type="task", task=raw[2:], task_status="todo", period_expression=interval, evidence_span=raw)
    for when, stance in (("出差时", "喜欢"), ("休息时", "不喜欢"), ("休息时", "喜欢")):
        raw = when + stance + "坐高铁"
        inputs[raw] = dict(memory_type="preference", preference_object="坐高铁", condition=when, attitude=stance,
                           description=raw, is_general=False, evidence_span=raw)

    def chat(messages, response_schema, **kwargs):
        raw = json.loads(messages[-1]["content"])["text"]
        return json.dumps(dict(candidates=[inputs[raw]] if response_schema["title"] == "TasksAndPreferences" else []))

    monkeypatch.setattr(model, "chat", chat)
    for seq, raw in enumerate(inputs, 1):
        pipe.receive(sid, raw, event_time="2026-12-28T10:00:00+08:00")
        finish_write(pipe, sid, seq)
        if seq == 4:
            cards = rows(pipe, "SELECT polarity,scope_json FROM memories WHERE space_id=:s AND memory_type='preference'", s=sid)
            assert {c["scope_json"]["payload"]["conditions"][0]: c["polarity"] for c in cards} == {"出差时":"positive", "休息时":"negative"}
    tasks = rows(pipe, "SELECT scope_json FROM memories WHERE space_id=:s AND memory_type='task'", s=sid)
    assert {t["scope_json"]["payload"]["period"]["start"] for t in tasks} == {"2026-12-28", "2027-01-04"}
    assert rows(pipe, "SELECT polarity FROM memories WHERE space_id=:s AND memory_type='preference'", s=sid) == [{"polarity":"positive"}] * 2


def test_expired_commit_rescued_despite_vector_backlog(env):
    pipe, sid, _ = env
    pipe.receive(sid, "我住在成都")
    assert apply(pipe, claim(pipe, sid, "extract", 1))
    task = claim(pipe, sid, "commit", 1)
    rows(pipe, "UPDATE tasks SET lease_expires_at=now()-interval '1 minute' WHERE id=:t RETURNING id", t=task["id"])
    rows(pipe, """INSERT INTO tasks (id,task_type,tenant_id,space_id,idempotency_key,status,priority,attempt_count,max_attempts,payload_json,created_at)
            SELECT :s||g, 'write_embed','default',:s,:s||g,'queued',0,0,3,'{}',now()-interval '1 hour'
            FROM generate_series(1,3000) g RETURNING id""", s=sid)
    try:
        pipe.recover()
        assert rows(pipe, "SELECT republish_after IS NOT NULL AS sent FROM tasks WHERE id=:t", t=task["id"]) == [{"sent":True}]
        assert len(rows(pipe, "SELECT id FROM outbox_events WHERE aggregate_id=:t", t=task["id"])) == 2
        assert len(rows(pipe, "SELECT id FROM tasks WHERE space_id=:s AND republish_after IS NOT NULL AND task_type='write_embed'", s=sid)) <= 36
    finally:
        rows(pipe, "DELETE FROM tasks WHERE space_id=:s AND id LIKE :prefix RETURNING id", s=sid, prefix=sid+"%")


def test_removing_old_source_keeps_new_independent_assertion(env):
    pipe, sid, _ = env
    first = pipe.receive(sid, "我住在珠海")
    latest = pipe.receive(sid, "我现在搬到苏州了")
    finish_write(pipe, sid, 1)
    finish_write(pipe, sid, 2)
    pipe.mutate(sid, "forget", first["note_id"])
    card, = rows(pipe, "SELECT m.* FROM memories m WHERE space_id=:s AND status='active'", s=sid)
    assert card["object_value"] == "苏州" and "珠海" not in str(card)
    assert rows(pipe, "SELECT note_id FROM memory_sources WHERE memory_id=:id", id=card["id"]) == [{"note_id": latest["note_id"]}]
    assert not rows(pipe, "SELECT 1 FROM memory_versions v WHERE memory_id=:id AND v::text LIKE '%珠海%'", id=card["id"])


def test_v3_anchored_change_and_receipts_with_same_window(env, monkeypatch):
    from memory.anchored_extraction import AnchoredExtractor
    import json

    pipeline, sid, client = env

    class Model:
        model = "synthetic"

        def chat(self, messages, **kwargs):
            inp = json.loads(messages[-1]["content"])
            assert "cards" not in inp  # exact, single, anchored target does not need another LLM call
            raw = inp["text"]
            if "observations" in kwargs["response_schema"]["properties"]:
                obs = []
                if "住在" in raw:
                    obs = [dict(memory_type="semantic", subject="林晓", predicate="residence", value="岳阳",
                                content="林晓住在岳阳", evidence_span="林晓住在岳阳")]
                return json.dumps(dict(observations=obs))
            changes, tasks = [], []
            if raw.startswith("明天"):
                tasks.append(dict(subject="用户", task="交预算清单", description="交给采购组", due_expression="明天上午十点",
                                  evidence_span=raw))
            elif "顺延" in raw:
                changes.append(dict(operation="reschedule", intent="request", target=dict(unit=1, quote="预算清单"),
                                    action=dict(unit=2, quote="顺延"), argument=dict(unit=2, quote="顺延两天")))
            elif "取消" in raw:
                changes.append(dict(operation="cancel_task", intent="request", target=dict(unit=1, quote="预算清单"),
                                    action=dict(unit=1, quote="取消")))
            return json.dumps(dict(tasks=tasks, changes=changes, preferences=[]))

    model = Model()
    ex = AnchoredExtractor(model)
    monkeypatch.setattr(pipeline, "extractor", ex)
    monkeypatch.setattr(pipeline, "llm", model)
    try:
        original = pipeline.receive(sid, "明天上午十点交预算清单给采购组。", event_time="2026-12-31T23:59:00+08:00")
        update = pipeline.receive(sid, "预算清单，顺延两天。林晓住在岳阳。", event_time="2027-01-01T00:02:00+08:00")
        assert apply(pipeline, claim(pipeline, sid, "extract", 2))
        assert client.get("/api/profile", params=dict(subject="林晓", space_id=sid, after_sequence=2)).status_code == 202
        finish_write(pipeline, sid, 1)
        assert apply(pipeline, claim(pipeline, sid, "commit", 2))
        task, = client.get("/api/tasks", params=dict(space_id=sid)).json()["tasks"]
        assert task["version"] == 2
        assert task["payload"]["due_at"] == "2027-01-03T10:00:00+08:00"
        assert task["payload"]["description"] == "交给采购组"
        assert {e["note_id"] for e in task["evidences"]} == {original["note_id"], update["note_id"]}
        profile = client.get("/api/profile", params=dict(subject="林晓", space_id=sid, after_sequence=2)).json()
        assert "岳阳" in profile["summary"]
        assert not client.get("/api/profile", params=dict(subject="我", space_id=sid)).json()["items"]
        wrong = pipeline.receive(sid, "请不要取消预算清单。")
        finish_write(pipeline, sid, 3)
        receipt = client.get("/api/writes/" + wrong["inbox_id"], params=dict(space_id=sid)).json()
        assert (receipt["status"], receipt["review_reason"]) == ("pending_review", "unverified_change")
        task, = client.get("/api/tasks", params=dict(space_id=sid)).json()["tasks"]
        assert task["version"] == 2 and task["task_status"] == "todo"
        client.post(f"/api/notes/{update['note_id']}/forget", json=dict(space_id=sid)).raise_for_status()
        assert not client.get("/api/profile", params=dict(subject="林晓", space_id=sid)).json()["items"]
        task, = client.get("/api/tasks", params=dict(space_id=sid)).json()["tasks"]
        assert task["payload"]["due_at"] == "2027-01-01T10:00:00+08:00"
    finally:
        ex.close()


@pytest.mark.parametrize(("phrases", "targets", "marker"), [
    (("午饭我喜欢喝酸梅汤", "同事午饭喜欢酸梅汤", "我不再喝酸梅汤"), ("酸梅汤",) * 3, "午饭"),
    (("日常写生喜欢去东岸公园", "同事喜欢去东岸公园", "不再去东岸公园写生"), ("东岸公园", "东岸公园", "东岸公园写生"), "东岸公园"),
    (("我喜欢冰茶不加糖", "同事喜欢冰茶不加糖", "我不再喝冰茶了"), ("冰茶不加糖", "冰茶不加糖", "冰茶"), "冰茶不加糖"),
])
def test_scoped_withdrawal_isolated_from_other_people_and_reversible(env, monkeypatch, phrases, targets, marker):
    import json

    from memory.anchored_extraction import AnchoredExtractor

    pipe, sid, client = env

    class Model:
        model = "synthetic"

        def chat(self, messages, **kwargs):
            phrase = json.loads(messages[-1]["content"])["text"]
            if "observations" in kwargs["response_schema"]["properties"]:
                return '{"observations":[]}'
            ended = "不再" in phrase
            return json.dumps(dict(tasks=[], changes=[], preferences=[dict(
                subject="同事" if "同事" in phrase else "用户", preference_object=targets[phrases.index(phrase)], evidence_span=phrase,
                condition="午饭" if "午饭" in phrase else "", description=phrase,
                attitude="不喜欢" if ended else "喜欢", withdrawn=ended,
            )]))

    def profile(subject):
        return client.get("/api/profile", params={"space_id": sid, "subject": subject}).raise_for_status().json()

    ex = AnchoredExtractor(Model())
    monkeypatch.setattr(pipe, "extractor", ex)
    try:
        for i, phrase in enumerate(phrases, 1):
            receipt = pipe.receive(sid, phrase, event_time=f"2026-03-0{i}T10:00:00+08:00")
            finish_write(pipe, sid, i)
        assert not profile("")["items"]
        assert targets[1] in profile("同事")["summary"]
        client.post(f"/api/notes/{receipt['note_id']}/forget", json={"space_id": sid}).raise_for_status()
        assert marker in profile("我")["summary"]
        assert len(profile("同事")["items"]) == 1
    finally:
        ex.close()


@pytest.mark.parametrize("variant", ["complete", "existing_task", "other_subject", "request", "redaction"])
def test_revised_calendar_event_requires_independent_concurrence_and_no_task_conflict(env, monkeypatch, variant):
    import json

    from memory.anchored_extraction import AnchoredExtractor

    pipe, sid, _ = env
    title = "春季读书会"
    original = "明天参加春季读书会" if variant == "existing_task" else "明天买信封"
    body = "春季读书会改地点了，3月5日晚上移到文体中心。"
    if variant == "request":
        body = "请把" + body
    elif variant == "redaction":
        body = "[REDACTED]" + body

    class Model:
        model = "synthetic"

        def chat(self, messages, **kwargs):
            source = json.loads(messages[-1]["content"])
            raw = source["text"]
            if "observations" in kwargs["response_schema"]["properties"]:
                owner = title if variant != "other_subject" else "读书会"
                return json.dumps(dict(observations=[] if raw != body else [
                    dict(subject=owner, content="地点为文体中心", value="文体中心",
                         attribute="地点", evidence_span="3月5日晚上移到文体中心。"),
                ]))
            if raw == body:
                return json.dumps(dict(tasks=[], preferences=[], changes=[dict(
                    operation="reschedule", intent="request", target=dict(unit=1, quote=title),
                    action=dict(unit=1, quote="改地点了"), argument=dict(unit=2, quote="3月5日晚上移到文体中心"),
                )]))
            tasks = [dict(subject="用户", task=original[2:], description=original,
                          evidence_span=original)] if raw == original else []
            return json.dumps(dict(tasks=tasks, preferences=[], changes=[]))

    ex = AnchoredExtractor(Model())
    monkeypatch.setattr(pipe, "extractor", ex)
    try:
        pipe.receive(sid, original)
        finish_write(pipe, sid, 1)
        initial = pipe.receive(sid, "旧版通知")
        finish_write(pipe, sid, 2)
        pipe.receive(sid, body, edit_id=initial["note_id"])
        finish_write(pipe, sid, 3)
        state, = rows(pipe, "SELECT phase FROM write_events WHERE space_id=:sid AND seq=3", sid=sid)
        assert state["phase"] == ("completed" if variant == "complete" else "pending_review")
        items = rows(pipe, "SELECT title,task_status,current_version FROM memories WHERE space_id=:sid AND status='active'", sid=sid)
        assert [m["title"] for m in items if m["task_status"] == "todo" and m["current_version"] == 1] == [original[2:]]
        assert [m["title"] for m in items if m["task_status"] is None] == ([body] if variant == "complete" else [])
    finally:
        ex.close()


def test_unverified_optional_preference_only_permits_disjoint_new_facts(env, monkeypatch):
    import json

    from memory.anchored_extraction import AnchoredExtractor

    pipe, sid, client = env

    class Model:
        model = "synthetic"

        def chat(self, messages, **kwargs):
            raw = json.loads(messages[-1]["content"])["text"]
            if "observations" in kwargs["response_schema"]["properties"]:
                place = raw.split("我住")[1].split("。")[0]
                observations = [dict(subject="用户", predicate="residence", value=place,
                                     content="我住" + place, evidence_span="我住" + place + "。")]
                if "我有只狗" in raw:
                    observations.insert(0, dict(subject="用户", predicate="statement", content="我有只狗",
                                                evidence_span="我有只狗。"))
                return json.dumps(dict(observations=observations))
            return json.dumps(dict(changes=[], tasks=[], preferences=[
                dict(subject="用户", preference_object="钢琴", description="喜欢",
                     evidence_span="我喜欢胡琴", attitude="喜欢")
            ]))

    ex = AnchoredExtractor(Model())
    monkeypatch.setattr(pipe, "extractor", ex)
    monkeypatch.setattr(pipe, "llm", ex.llm)
    try:
        for seq, (msg, expected) in enumerate([
            ("我喜欢胡琴。我住广州。", "completed"),
            ("我喜欢胡琴。我有只狗。我住北京。", "pending_review"),
        ], 1):
            receipt = pipe.receive(sid, msg)
            finish_write(pipe, sid, seq)
            info = client.get("/api/writes/" + receipt["inbox_id"], params=dict(space_id=sid)).json()
            assert info["status"] == expected
            row, = rows(pipe, "SELECT title,current_version FROM memories WHERE space_id=:sid", sid=sid)
            assert "广州" in row.title and row.current_version == 1
        assert info["review_reason"] == "unverified_evidence"
    finally:
        ex.close()


def test_admission_limit_preserves_replay_and_contiguous_numbers(env, monkeypatch):
    pipe, sid, client = env
    monkeypatch.setenv("WRITE_BACKLOG_LIMIT", "1")
    body = dict(content="准备月报", space_id=sid, idempotency_key="one")
    r = client.post("/api/notes", json=body).json()
    changed = dict(body, content="准备年报", idempotency_key="two")
    assert client.post("/api/notes", json=changed).status_code == 429
    assert client.post("/api/notes", json=body).json()["inbox_id"] == r["inbox_id"]
    finish_write(pipe, sid, 1)
    assert client.post("/api/notes", json=changed).json()["sequence_no"] == 2
