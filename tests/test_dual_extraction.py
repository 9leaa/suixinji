"""Contract tests for the two extraction lanes. No network access."""

from collections import Counter
from dataclasses import replace
import json
from threading import Barrier

import pytest

from memory.dual_extraction import DualExtractor
from memory.pg_evidence_store import RawNoteRecord

CLOCK = "2026-12-28T10:00:00+08:00"
NOTE = RawNoteRecord("note-101", "space-a", "我住杭州，昨天去了苏州。我不喜欢咖啡，明天下午三点提醒我交周报。", event_time=CLOCK)
TASK = dict(memory_type="task", task="交周报", task_status="todo", due_expression="明天下午三点", evidence_span="明天下午三点提醒我交周报")
PREF = dict(
    memory_type="preference",
    preference_object="咖啡",
    attitude="不喜欢",
    condition="",
    is_general=True,
    description="不喜欢咖啡",
    evidence_span="我不喜欢咖啡",
)
FACT = dict(memory_type="semantic", content="用户住杭州", predicate="residence", value="杭州", evidence_span="我住杭州")
EVENT = dict(memory_type="episodic", content="用户去了苏州", valid_from="昨天", evidence_span="昨天去了苏州")


class FakeModel:
    model = "fake"

    def __init__(self):
        self.responses = {"A": {"candidates": []}, "B": {"candidates": []}}
        self.calls = Counter()
        self.barrier = None

    def chat(self, messages, response_schema, **kwargs):
        lane = "B" if "FactsAndEvents" == response_schema["title"] else "A"
        self.calls[lane] += 1
        if self.barrier:
            self.barrier.wait(timeout=3)
        response = self.responses[lane]
        if isinstance(response, Exception):
            raise response
        return json.dumps(response, ensure_ascii=False)


@pytest.fixture
def dual():
    ex = DualExtractor(FakeModel(), max_workers=2)
    yield ex
    ex.close()


def test_parallel_four_types(dual):
    dual.llm.barrier = Barrier(2)
    dual.llm.responses["A"]["candidates"] = [TASK, PREF]
    dual.llm.responses["B"]["candidates"] = [FACT, EVENT]
    result = dual.extract(NOTE)
    assert result["status"] == "ready"
    task, pref, fact, event = result["independent"]
    assert task["payload"]["due_at"] == "2026-12-29T15:00:00+08:00"
    assert task["payload"]["due_expression"] == "明天下午三点"
    assert pref["payload"]["polarity"] == "negative"
    assert fact["canonical_key"] == "fact:user:residence"
    assert event["event_time"].startswith("2026-12-27")
    assert all(c["quote"] in NOTE.content for c in result["independent"])


def test_empty_and_pure_reference_are_different(dual):
    result = dual.extract(replace(NOTE, content="刚才那个改到周五。"))
    assert result["status"] == "needs_context" and not dual.llm.calls
    assert dual.extract(replace(NOTE, content="好的，谢谢。"))["status"] == "empty"
    assert dual.llm.calls == {"A": 1, "B": 1}


def test_mixed_reference_and_preference_exception(dual):
    text = "那个改到周五，我晚上不喝咖啡，值夜班除外。"
    dual.llm.responses["A"] = {
        "candidates": [dict(PREF, condition="晚上", exceptions=["值夜班除外"], is_general=False, evidence_span=text[7:-1])],
        "pending_fragments": [dict(fragment="那个改到周五", reason="改期")],
    }
    result = dual.extract(replace(NOTE, content=text))
    assert result["status"] == "mixed"
    assert dual.llm.calls == {"A": 1, "B": 1}
    (frag,) = result["pending_fragments"]
    assert text[frag["start"] : frag["end"]] == "那个改到周五"
    payload = result["independent"][0]["payload"]
    assert payload["conditions"] == ["晚上"] and payload["exceptions"] == ["值夜班除外"]


@pytest.mark.parametrize(
    "invalid",
    [
        {"candidates": [FACT]},
        {"candidates": [dict(TASK, evidence_span="不存在")]},
        {"candidates": [dict(TASK, due_expression="明年")]},
        {"candidates": [dict(PREF, exceptions=["节假日"])]},
        {"candidates": [], "pending_fragments": [{"fragment": "编造", "reason": "x"}]},
        {"candidates": [dict(TASK, task_status="todo", close_reason="completed")]},
        {},
        TimeoutError("private content"),
    ],
)
def test_partial_failure_reuses_empty_sibling_only_on_same_input(dual, invalid):
    dual.llm.responses["A"] = invalid
    saved = []
    with pytest.raises(RuntimeError, match="A:") as failure:
        dual.extract(NOTE, save_partial=saved.append)
    assert "private content" not in str(failure.value)
    assert set(saved[0]["branches"]) == {"B"}
    dual.llm.responses["A"] = {"candidates": [TASK]}
    assert dual.extract(NOTE, checkpoint=saved[0])["status"] == "ready"
    assert dual.llm.calls == {"A": 2, "B": 1}
    dual.extract(replace(NOTE, revision=2), checkpoint=saved[0])
    assert dual.llm.calls == {"A": 3, "B": 2}


def test_cancel_must_not_drop_independent_event(dual):
    dual.llm.responses["A"]["candidates"] = [
        dict(memory_type="task", task="交周报", task_status="done", close_reason="cancelled", evidence_span="取消周报")
    ]
    dual.llm.responses["B"]["candidates"] = [EVENT, EVENT]
    r = dual.extract(replace(NOTE, content="取消周报，昨天去了苏州。"))
    assert r["status"] == "mixed"
    assert r["pending_fragments"][0]["hint"] == "cancelled"
    assert len(r["independent"]) == 1


def test_dual_requires_config(monkeypatch):
    from apps.write_worker import build_pipeline

    monkeypatch.setenv("WRITE_EXTRACT_MODE", "dual")
    monkeypatch.delenv("WRITE_LLM", raising=False)
    with pytest.raises(RuntimeError, match="WRITE_LLM"):
        build_pipeline(None, "extract")
    monkeypatch.setenv("WRITE_LLM", "1")
    for name in ("MEMORY_PROVIDER_JSON", "MEMORY_LLM_BASE_URL", "MEMORY_LLM_API_KEY"):
        monkeypatch.delenv(name, raising=False)
    with pytest.raises(RuntimeError, match="Missing model"):
        build_pipeline(None, "commit")


def test_local_reference_and_event_time_do_not_leak_across_clauses(dual):
    dual.llm.responses["B"]["candidates"] = [
        dict(FACT, reference_status="resolved", valid_from="昨天"),
        dict(EVENT, reference_status="resolved"),
    ]
    result = dual.extract(NOTE)
    assert result["status"] == "ready"
    residence, visit = result["independent"]
    assert residence["payload"]["valid_from"] is None and residence["event_time"] == CLOCK
    assert visit["event_time"].startswith("2026-12-27")
    dual.llm.responses["B"]["candidates"] = [dict(FACT, reference_status="unresolved")]
    assert dual.extract(NOTE)["status"] == "needs_context"


def test_dual_json_request_has_deadline_and_uses_provider_options(monkeypatch):
    import asyncio
    import httpx
    from core import settings
    from memory.llm_helper import LLMHelper

    requests = []

    async def keep_alive(client, url, *, content, headers):
        requests.append(json.loads(content))
        while True:
            await asyncio.sleep(0.001)

    monkeypatch.setattr(settings, "DEEPSEEK_STRUCTURED_JSON_DISABLE_THINKING", True)
    monkeypatch.setattr(httpx.AsyncClient, "post", keep_alive)
    llm = LLMHelper(api_base="http://localhost", api_key="test", model="deepseek-test", timeout_seconds=0.05)
    with pytest.raises(TimeoutError):
        llm.chat([], retries=0, response_schema={"type": "object"})
    (request,) = requests
    assert request["response_format"] == {"type": "json_object"}
    assert request["thinking"] == {"type": "disabled"}


def test_free_worker_slot_can_read_next_event_while_first_is_blocked():
    from threading import Event
    from apps.write_worker import ParallelWorker

    slow, release, third = Event(), Event(), Event()

    class Client:
        def __init__(self):
            self.sizes = []

        def read(self, task_type, worker_id, *, count, block_ms):
            self.sizes.append(count)
            return [1, 2] if len(self.sizes) == 1 else [3]

    def handle(seq):
        if seq == 1:
            slow.set()
            assert release.wait(3)
        elif seq == 3:
            third.set()

    client = Client()
    worker = ParallelWorker("write_extract", None, client=client, concurrency=2)
    worker._handle = handle
    with worker.pool:
        try:
            assert worker.run_once() == 2
            assert slow.wait(2)
            assert worker.run_once() == 1
            assert third.wait(2)
            assert client.sizes == [2, 1]
        finally:
            release.set()


def test_exact_preference_restatement_is_excluded_but_shared_evidence_is_not(dual):
    duplicate = dict(memory_type="semantic", content="用户不喜欢咖啡。", evidence_span=PREF["evidence_span"])
    dual.llm.responses["A"]["candidates"] = [PREF]
    dual.llm.responses["B"]["candidates"] = [duplicate]
    (preference,) = dual.extract(NOTE)["independent"]
    assert preference["memory_type"] == "preference"
    shared = "我上周搬到了杭州，现在住杭州"
    dual.llm.responses["A"]["candidates"] = []
    dual.llm.responses["B"]["candidates"] = [
        dict(FACT, evidence_span=shared),
        dict(EVENT, content="用户上周搬到了杭州", valid_from="上周", evidence_span=shared),
    ]
    result = dual.extract(replace(NOTE, content=shared))
    assert [row["memory_type"] for row in result["independent"]] == ["semantic", "episodic"]


def test_provider_usage_is_reported_only_when_present(monkeypatch):
    from memory.llm_helper import LLMHelper

    usage = []
    responses = iter([{"usage": {"total_tokens": 104}}, {}])

    async def complete(url, payload, headers, timeout):
        body = json.loads(payload)
        assert body["response_format"]["type"] == "json_schema"
        return {**next(responses), "choices": [{"message": {"content": "{}"}}]}

    monkeypatch.setattr("memory.llm_helper._request_json", complete)
    llm = LLMHelper(api_base="http://localhost", api_key="test", model="test")
    for _ in range(2):
        assert llm.chat([], response_schema={"type": "object"}, retries=0, on_usage=usage.append) == "{}"
    assert usage == [{"total_tokens": 104}]


def test_checkpoint_is_invalidated_when_model_changes(dual):
    saved = []
    dual.llm.responses["B"] = TimeoutError()
    with pytest.raises(RuntimeError, match="B:TimeoutError"):
        dual.extract(NOTE, save_partial=saved.append)
    dual.llm.responses["B"] = {"candidates": []}
    dual.llm.model = "replacement"
    dual.extract(NOTE, checkpoint=saved[0])
    assert dual.llm.calls == {"A": 2, "B": 2}


@pytest.mark.parametrize("explicit", [False, True])
def test_event_alone_is_not_a_task_completion(dual, explicit):
    event = "我昨天参加了培训" if not explicit else "我昨天完成了培训任务"
    raw = "那个改到周五。" + event + "。"
    dual.llm.responses["A"] = {
        "pending_fragments": [dict(fragment="那个改到周五", reason="改期")],
        "candidates": [
            dict(
                memory_type="task",
                task="培训",
                intent="auto",
                task_status="done",
                close_reason="completed",
                change_evidence=event if explicit else None,
                evidence_span=event + "。",
            )
        ],
    }
    dual.llm.responses["B"]["candidates"] = [dict(memory_type="episodic", content=event, evidence_span=event)]
    result = dual.extract(replace(NOTE, content=raw))
    assert result["status"] == "mixed" and len(result["independent"]) == 1
    spans = [p["fragment"] for p in result["pending_fragments"]]
    assert spans == (["那个改到周五", event + "。"] if explicit else ["那个改到周五"])


def test_duplicate_reference_is_not_a_second_mutation(dual):
    from memory.distributed_write import pending_operations

    raw = "把那项延期到后天。她升职了。"
    dual.llm.responses["A"]["pending_fragments"] = [
        {"fragment": "把那项延期到后天", "reason": "任务目标未知", "operation": "reschedule"}
    ]
    dual.llm.responses["B"]["pending_fragments"] = [
        {"fragment": "那项延期到后天。", "reason": "对象未知"},
        {"fragment": "她升职了", "reason": "主体未知"},
    ]
    result = dual.extract(replace(NOTE, content=raw))
    assert [(p["operation"], p["fragment"]) for p in pending_operations(raw, result["pending_fragments"])] == [
        ("reschedule", "把那项延期到后天"), ("reference", "她升职了")
    ]


@pytest.mark.parametrize("raw,operation", [
    ("那个交了", "complete_task"),
    ("那个取消吧", "cancel_task"),
    ("那个重新开启", "reopen_task"),
    ("那个改到明天", "reschedule"),
])
def test_action_authority_is_bound_before_target_resolution(dual, raw, operation):
    from memory.distributed_write import task_change

    fragment, = dual.extract(replace(NOTE, content=raw))["pending_fragments"]
    assert fragment["operation"] == operation
    for action in ("complete_task", "cancel_task", "reopen_task"):
        assert task_change(fragment, action, raw, {}, CLOCK) == ({} if action == operation else None)
    if operation == "reschedule":
        assert task_change(fragment, "upsert", raw, {"due_expression": "明天"}, CLOCK)["due_at"] == "2026-12-29"
        assert task_change(fragment, "upsert", raw, {"due_expression": "后天"}, CLOCK) is None


def test_conflicting_mutation_cannot_expand_authority():
    from memory.distributed_write import pending_operations, task_change

    raw = "那个改到明天"
    conflict = dict(fragment=raw, start=0, end=len(raw), branch="A", operation="complete_task")
    assert pending_operations(raw, [conflict]) is None
    assert pending_operations(raw, [dict(conflict, branch="B")]) is None
    generic = dict(conflict, operation="reference")
    assert task_change(generic, "upsert", raw, {"due_expression": "明天"}, CLOCK) is None
