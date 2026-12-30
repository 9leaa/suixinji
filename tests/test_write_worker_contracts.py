"""Contract tests for single-mechanism write worker, LLM client, and anchored authority checks."""

import asyncio
import json
from threading import Event

import httpx
import pytest

from apps.write_worker import ParallelWorker, build_pipeline
from core import settings
from memory.distributed_write import pending_operations, task_change
from memory.llm_helper import LLMHelper

CLOCK = "2026-12-28T10:00:00+08:00"


def test_worker_requires_model_credentials_for_extract_and_commit(monkeypatch):
    for name in ("MEMORY_PROVIDER_JSON", "MEMORY_LLM_BASE_URL", "MEMORY_LLM_API_KEY"):
        monkeypatch.delenv(name, raising=False)
    for role in ("extract", "commit"):
        with pytest.raises(RuntimeError, match="Missing model"):
            build_pipeline(None, role)


def test_llm_json_request_has_deadline_and_uses_provider_options(monkeypatch):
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


def test_provider_usage_is_reported_only_when_present(monkeypatch):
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


def test_free_worker_slot_can_read_next_event_while_first_is_blocked():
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


def test_unanchored_mutation_cannot_expand_authority():
    raw = "那个改到明天"
    conflict = dict(fragment=raw, start=0, end=len(raw), branch="A", operation="complete_task")
    assert pending_operations(raw, [conflict]) is None
    assert pending_operations(raw, [dict(conflict, branch="B")]) is None
    generic = dict(conflict, operation="reference")
    assert task_change(generic, "upsert", raw, {"due_expression": "明天"}, CLOCK) is None
