"""PostgreSQL + pgvector regression tests verifying Conflicts 01-07 and merged memory capabilities."""

from __future__ import annotations

import os
import uuid
import pytest
from sqlalchemy import text

from core import settings
from memory.consistency import wait_for_memory_barrier
from memory.models import PermissionDeniedError, VersionConflictError
from memory.offline_extractor import ExtractedMemoryCandidate, ExtractionOutput, OfflineMemoryExtractor
from memory.pg_evidence_engine import PostgresMergedMemoryEngine
from memory.pg_evidence_store import PostgresEvidenceStore
from memory.pg_hybrid_retrieval import PostgresHybridRetriever

PG_URL = os.getenv("TRACETODO_EVAL_PG_URL") or os.getenv("DATABASE_URL") or ""
pytestmark = pytest.mark.skipif(not PG_URL, reason="PostgreSQL URL not configured (set TRACETODO_EVAL_PG_URL)")


@pytest.fixture()
def pg_env():
    store = PostgresEvidenceStore(PG_URL)
    engine = PostgresMergedMemoryEngine(store)
    retriever = PostgresHybridRetriever(store)
    space_id = f"pg_merge_{uuid.uuid4().hex[:8]}"
    other_space = f"pg_other_{uuid.uuid4().hex[:8]}"
    yield store, engine, retriever, space_id, other_space
    store.clear_space(space_id)
    store.clear_space(other_space)
    store.close()


def test_conflict_01_terminal_failure_advances_watermark_without_counting_as_success(pg_env, monkeypatch):
    store, _, _, space_id, _ = pg_env

    class _FlakyExtractor(OfflineMemoryExtractor):
        def extract_candidates(self, note_text, default_event_time, existing_memories=None):
            if "触发故障" in note_text:
                raise RuntimeError("Extractor 503 terminal failure")
            return super().extract_candidates(note_text, default_event_time, existing_memories)

    engine = PostgresMergedMemoryEngine(store, extractor=_FlakyExtractor())
    r1 = engine.record_note(space_id, "明天必须提交季度周报")
    r2 = engine.record_note(space_id, "这条消息会触发故障测试")
    r3 = engine.record_note(space_id, "我现在住在上海")

    assert r1.extraction_status == "completed"
    assert r2.extraction_status == "failed"
    assert r3.extraction_status == "completed"

    wm = engine.get_space_watermark(space_id)
    assert wm["note_watermark"] == 3
    assert wm["memory_watermark"] == 3  # Terminal failure advances watermark so later messages aren't blocked
    assert wm["has_memory_gap"] is True
    assert wm["memory_gap_sequence_no"] == 2
    assert wm["succeeded_count"] == 2  # Failed job is NEVER counted as completed
    assert wm["failed_count"] == 1
    assert r2.note.note_id in wm["failed_note_ids"]

    # Verify host wait_for_memory_barrier surfaces the memory gap
    monkeypatch.setattr(settings, "QUERY_MEMORY_BARRIER_ENABLED", True)
    monkeypatch.setattr(settings, "STORAGE_BACKEND", "postgres")
    barrier = wait_for_memory_barrier(space_id, progress_loader=lambda _: wm)
    assert barrier["status"] == "ready"
    assert barrier["has_memory_gap"] is True
    assert barrier["memory_gap_sequence_no"] == 2


def test_conflict_02_consecutive_messages_fifo_order(pg_env):
    store, engine, retriever, space_id, _ = pg_env
    # Enqueue 3 dependent messages before draining
    engine.enqueue_note(space_id, "明天必须修复微信支付回调超时")
    engine.enqueue_note(space_id, "微信支付回调超时已经修复完成了")
    engine.enqueue_note(space_id, "请重新开启微信支付回调超时")

    outcomes = engine.drain_space_queue(space_id)
    assert [o.extraction_status for o in outcomes] == ["completed", "completed", "completed"]
    todo_tasks, total = retriever.query_tasks(space_id, task_status="todo")
    assert total == 1
    assert todo_tasks[0]["version"] == 3
    assert todo_tasks[0]["payload"]["task_status"] == "todo"


def test_conflict_03_task_lifecycle_no_silent_reopen_and_dynamic_quadrants(pg_env):
    store, engine, retriever, space_id, _ = pg_env
    r1 = engine.record_note(space_id, "我负责整理接口压测报告")
    engine.record_note(space_id, "小王负责整理接口压测报告")
    engine.record_note(space_id, "完成第一轮系统回归测试")
    engine.record_note(space_id, "完成第二轮系统回归测试")
    all_todo, total = retriever.query_tasks(space_id, task_status="todo")
    assert total == 4  # Distinct assignees & rounds never false-merge

    # Complete task 1, then ensure ordinary update does NOT silently reopen it
    t1 = r1.mutations[0].card
    assert t1 is not None
    done_out = engine.manual_update_memory(space_id, t1.memory_id, expected_version=t1.version, action="complete_task")
    assert done_out.card is not None
    assert done_out.card.payload["task_status"] == "done"
    assert done_out.card.payload["close_reason"] == "completed"

    upd_out = engine.manual_update_memory(
        space_id,
        t1.memory_id,
        expected_version=done_out.card.version,
        action="update",
        payload_patch={"task_status": "todo", "priority_reason": "attempt silent reopen"},
    )
    assert upd_out.card is not None
    assert upd_out.card.payload["task_status"] == "done"

    # Dynamic deadline escalation at as_of (importance=4, base urgency=3, due in 20h -> Q1)
    engine.load_space_fixture(
        {
            "space_id": space_id,
            "raw_notes": [],
            "memories": [
                {
                    "memory_id": f"{space_id}_t_due",
                    "memory_type": "task",
                    "title": "上传报名凭证",
                    "summary": "上传报名凭证",
                    "status": "active",
                    "payload": {
                        "task_status": "todo",
                        "close_reason": "",
                        "importance": 4,
                        "urgency": 3,
                        "quadrant": "Q2_schedule",
                        "due_at": "2026-11-19T08:00:00+08:00",
                    },
                },
                {
                    "memory_id": f"{space_id}_t_cancel",
                    "memory_type": "task",
                    "title": "旧方案评审",
                    "summary": "已取消",
                    "status": "active",
                    "payload": {"task_status": "done", "close_reason": "cancelled", "importance": 3, "urgency": 2},
                },
            ],
            "memory_versions": [],
        }
    )
    q1_tasks, _ = retriever.query_tasks(space_id, task_status="todo", quadrants=["Q1"], as_of="2026-11-18T12:00:00+08:00")
    assert [t["memory_id"] for t in q1_tasks] == [f"{space_id}_t_due"]
    cancelled, _ = retriever.query_tasks(space_id, task_status="done", close_reason="cancelled")
    assert [t["memory_id"] for t in cancelled] == [f"{space_id}_t_cancel"]


def test_conflict_04_raw_note_edit_invalidates_old_card_and_purges_pgvector(pg_env):
    store, engine, retriever, space_id, _ = pg_env
    r1 = engine.record_note(space_id, "我现在住在杭州")
    old_card = r1.mutations[0].card
    assert old_card is not None

    updated_note, invalidated_ids, _ = engine.edit_raw_note(space_id, r1.note.note_id, "谢谢。")
    assert updated_note.revision == 2
    assert old_card.memory_id in invalidated_ids

    hits, _ = retriever.search_memories(space_id, "杭州")
    assert hits == []
    with store.read_conn() as conn:
        vec_cnt = conn.execute(text("SELECT COUNT(*) FROM memory_vectors WHERE memory_id = :mid"), {"mid": old_card.memory_id}).scalar_one()
        assert int(vec_cnt) == 0


def test_conflict_05_late_extraction_blocked_inside_pg_transaction(pg_env):
    store, engine, retriever, space_id, _ = pg_env
    queued = engine.enqueue_note(space_id, "我现在住在苏州")
    stale_rev = queued.note.revision
    stale_candidates = (
        ExtractedMemoryCandidate(
            memory_type="semantic",
            title="当前居住城市",
            summary="居住城市：苏州",
            canonical_key="fact:user:residence",
            payload={"subject": "user", "predicate": "residence", "value": "苏州"},
            quote="我现在住在苏州",
        ),
    )

    # User edits the raw note BEFORE the late extraction commits
    engine.edit_raw_note(space_id, queued.note.note_id, "哈哈", re_extract=False)

    # Late extraction tries to commit citing stale revision=1 -> MUST be blocked inside PG tx
    late_out = engine.commit_extracted_candidates(
        space_id=space_id,
        note_id=queued.note.note_id,
        expected_note_revision=stale_rev,
        candidates=stale_candidates,
        job_id=queued.job_id,
    )
    assert late_out.extraction_status == "cancelled_stale_revision"
    hits, _ = retriever.search_memories(space_id, "苏州")
    assert hits == []


def test_conflict_06_current_vs_history_and_causal_time_barrier(pg_env):
    store, engine, retriever, space_id, _ = pg_env
    engine.record_note(space_id, "我住在成都", event_time="2024-03-01T10:00:00+08:00")
    engine.record_note(space_id, "我现在搬到上海了", event_time="2026-10-01T10:00:00+08:00")
    backfill = engine.record_note(space_id, "2022年的时候我住在深圳", event_time="2022-05-01T10:00:00+08:00")

    assert backfill.mutations[0].status == "skipped_older_event"
    card = backfill.mutations[0].card
    assert card is not None
    assert card.payload["value"] == "上海"
    assert "成都" in card.payload["previous_values"]
    assert "深圳" in card.payload["previous_values"]

    cur_ctx = retriever.retrieve_grounded_context(space_id, "我现在常住哪个城市？")
    assert cur_ctx["query_mode"] == "current"
    assert cur_ctx["context"]["memory_versions"] == []
    assert any("上海" in m["summary"] for m in cur_ctx["context"]["memories"])

    hist_ctx = retriever.retrieve_grounded_context(space_id, "我以前常住哪个城市？后来搬去了哪里？")
    assert hist_ctx["query_mode"] == "history"
    versions = {v["version"] for v in hist_ctx["context"]["memory_versions"]}
    assert {1, 2}.issubset(versions)


def test_conflict_07_manual_cas_conflict_and_user_locked_protection(pg_env):
    store, engine, retriever, space_id, other_space = pg_env
    r1 = engine.record_note(space_id, "有空整理技术博客文章")
    task = r1.mutations[0].card
    assert task is not None

    # User manually locks into Q1 -> v2
    locked = engine.manual_update_memory(
        space_id, task.memory_id, expected_version=1, action="update_quadrant", payload_patch={"quadrant": "Q1_do_first"}
    )
    assert locked.card is not None
    assert locked.card.version == 2
    assert locked.card.user_locked is True

    # Stale CAS with expected_version=1 MUST raise VersionConflictError
    with pytest.raises(VersionConflictError) as exc_info:
        engine.manual_update_memory(
            space_id, task.memory_id, expected_version=1, action="update_quadrant", payload_patch={"quadrant": "Q4_eliminate"}
        )
    assert exc_info.value.actual == 2

    # Background extractor seeing the same task again MUST NOT overwrite user_locked card
    bg = engine.record_note(space_id, "有空整理技术博客文章")
    assert bg.mutations[0].status == "skipped_user_locked"
    assert bg.mutations[0].card is not None
    assert bg.mutations[0].card.payload["quadrant"] == "Q1_do_first"

    # Cross-space isolation check
    with pytest.raises(PermissionDeniedError):
        engine.manual_update_memory(other_space, task.memory_id, expected_version=2, action="update", summary="hijack")


def test_partial_forget_purges_target_while_preserving_sibling_memory(pg_env):
    store, engine, retriever, space_id, _ = pg_env
    res = engine.record_note(space_id, "我住在上海。平时喜欢喝拿铁咖啡。")
    assert len(res.mutations) == 2

    out = engine.forget_note(space_id, res.note.note_id, span_to_forget="上海")
    assert len(out["forgotten_memory_ids"]) == 1

    sh_mems, _ = retriever.search_memories(space_id, "上海")
    assert sh_mems == []
    sh_notes, _ = retriever.search_notes(space_id, "上海")
    assert all("上海" not in nh.note.visible_content() for nh in sh_notes)

    coffee_mems, _ = retriever.search_memories(space_id, "拿铁咖啡")
    assert len(coffee_mems) >= 1

