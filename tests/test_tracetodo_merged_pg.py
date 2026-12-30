"""PostgreSQL + pgvector regression tests verifying Conflicts 01-07 and merged memory capabilities."""

from __future__ import annotations

import os
import uuid
import pytest
from sqlalchemy import text

from core import settings
from memory.consistency import wait_for_memory_barrier
from memory.models import PermissionDeniedError, VersionConflictError
from memory.offline_extractor import ExtractedMemoryCandidate, OfflineMemoryExtractor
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



def test_answer_profile_history_backfill_uses_current_live_sources(pg_env):
    store, engine, ret, sid, other = pg_env
    old, current, oldest = [
        engine.record_note(sid, s, event_time=d+"T09:00:00+08:00").note
        for s, d in (("我住在成都", "2024-02-01"), ("我现在搬到上海了", "2025-07-01"), ("我住在杭州", "2022-03-02"))
    ]
    assert ret.profile(other, "我")["items"] == []
    profile = ret.profile(sid, "我")
    assert "上海" in profile["summary"] and "成都" not in str(profile) and "杭州" not in str(profile)
    for question, expected in (("我住在哪里", current), ("我最早住在哪里", oldest), ("我原来住在哪里", old)):
        resp = ret.retrieve_grounded_context(sid, question)
        assert resp["has_sufficient_evidence"]
        refs = resp["answer_citations"]
        assert refs["note_ids"] == [expected.note_id]
        source, = refs["sources"]
        assert source["note_revision"] == expected.revision and source["quote"] in expected.content
    timeline = ret.retrieve_grounded_context(sid, "我住在哪些城市，有哪些变化？")
    assert timeline["answer"].index("杭州") < timeline["answer"].index("成都") < timeline["answer"].index("上海")
    assert set(timeline["answer_citations"]["note_ids"]) == {oldest.note_id, old.note_id, current.note_id}
    engine.forget_note(sid, current.note_id)
    assert "上海" not in str(ret.profile(sid, "我"))
    assert "上海" not in str(ret.retrieve_grounded_context(sid, "我以前住在哪里？"))
    refused = ret.retrieve_grounded_context(sid, "我的工作单位是哪家？")
    assert not refused["has_sufficient_evidence"]
    assert not any(refused["answer_citations"].values())


def test_relationship_alias_requires_unique_live_person_across_the_space(pg_env):
    _, engine, ret, sid, other = pg_env

    def add(name, city, space):
        owner = "同学" + name
        phrase = f"{owner}目前在{city}办公"
        note = engine.enqueue_note(space, phrase).note
        cand = ExtractedMemoryCandidate("semantic", "工作地点", phrase, f"fact:{owner}:work_location",
                                        dict(subject=owner, predicate="work_location", value=city),
                                        quote=phrase, event_time=note.event_time)
        engine.commit_extracted_candidates(space_id=space, note_id=note.note_id, expected_note_revision=note.revision,
                                           candidates=(cand,))
        return note

    first = add("方林", "徐州", sid)
    add("丁宇", "柳州", other)
    q = "我同学在哪座城市工作？"
    for subject in ("我", "", "丁宇", "方琳"):
        assert not ret.profile(sid, subject)["items"]
    assert "徐州" in ret.profile(sid, "方林")["summary"]
    assert ret.retrieve_grounded_context(sid, q, top_k=1)["answer_citations"]["note_ids"] == [first.note_id]
    assert not ret.retrieve_grounded_context(sid, "我同学住在哪里？")["has_sufficient_evidence"]
    second = add("丁宇", "厦门", sid)
    assert not ret.profile(sid, "同学")["items"]
    assert not ret.retrieve_grounded_context(sid, q, top_k=1)["has_sufficient_evidence"]
    assert "徐州" in ret.profile(sid, "同学方林")["summary"]
    engine.forget_note(sid, second.note_id)
    assert "徐州" in ret.profile(sid, "同学")["summary"]


def test_top_one_switch_prefers_new_choice_without_reusing_another_revision(pg_env):
    _, engine, ret, sid, _ = pg_env
    original = "我现在不再喝桃汁了，改喝大麦茶"
    note = engine.enqueue_note(sid, original).note

    def item(title, quote, withdrawn):
        return ExtractedMemoryCandidate("preference", title, title, "pref:" + title, dict(
            subject="用户", target=title, withdrawn=withdrawn, attitude="不喜欢" if withdrawn else "喜欢",
            polarity="negative" if withdrawn else "positive", conditions=[],
        ), quote=quote, event_time=note.event_time)
    engine.commit_extracted_candidates(space_id=sid, note_id=note.note_id,
                                       expected_note_revision=note.revision, candidates=(
                                           item("桃汁", original.split("，")[0], True),
                                           item("大麦茶", original, False)))
    question = "我不再喝桃汁后改喝什么？"
    answer = ret.retrieve_grounded_context(sid, question, top_k=1)
    assert len(answer["pools"]["memories"]["linked_ids"]) == 2
    assert "大麦茶" in answer["answer"] and answer["answer_citations"]["note_ids"] == [note.note_id]
    assert len(answer["answer_citations"]["memory_ids"]) == 1
    engine.forget_note(sid, note.note_id)
    assert not ret.retrieve_grounded_context(sid, question, top_k=1)["has_sufficient_evidence"]


def test_legacy_parenthetical_owner_needs_a_live_unique_alias_for_profile_and_qa(pg_env):
    _, engine, ret, sid, other = pg_env

    def add(space, owner, city):
        phrase = f"{owner}现在定居在{city}"
        note = engine.enqueue_note(space, phrase).note
        candidate = ExtractedMemoryCandidate(
            "semantic", "居住地", phrase, f"fact:{owner}:residence",
            dict(subject=owner, predicate="residence", value=city), quote=phrase, event_time=note.event_time)
        engine.commit_extracted_candidates(space_id=space, note_id=note.note_id,
                                           expected_note_revision=note.revision, candidates=(candidate,))
        return note

    owner = "师姐宋芳（大家都喊她阿芳）"
    first = add(sid, owner, "义乌")
    add(other, "堂妹林芳（大家都喊她阿芳）", "金华")
    for name in ("阿芳", "师姐宋芳", "宋芳"):
        assert "义乌" in ret.profile(sid, name)["summary"]
        answer = ret.retrieve_grounded_context(sid, name + "目前住在哪座城市？", top_k=1)
        assert answer["answer_citations"]["note_ids"] == [first.note_id]
        assert "义乌" in answer["answer"] and "金华" not in answer["answer"]
    second = add(sid, "邻居赵芳（大家都喊她阿芳）", "天津")
    assert not ret.profile(sid, "阿芳")["items"]
    assert not ret.retrieve_grounded_context(sid, "阿芳住哪里？", top_k=1)["has_sufficient_evidence"]
    engine.forget_note(sid, second.note_id)
    assert "义乌" in ret.profile(sid, "阿芳")["summary"]
    engine.forget_note(sid, first.note_id)
    assert not ret.profile(sid, "宋芳")["items"]
    assert not ret.profile(sid, "阿芳")["items"]


def test_explicit_alias_uses_live_provenance_rechecks_at_rerank_and_never_mutates_identity(pg_env):
    _, engine, ret, sid, other = pg_env

    def fact(owner, phrase, value, predicate="statement", space=sid):
        note = engine.enqueue_note(space, phrase).note
        candidate = ExtractedMemoryCandidate(
            "semantic", phrase, phrase, f"fact:{owner}:{predicate}",
            dict(subject=owner, predicate=predicate, value=value), quote=phrase, event_time=note.event_time)
        engine.commit_extracted_candidates(space_id=space, note_id=note.note_id, expected_note_revision=note.revision,
                                           candidates=(candidate,))
        return note

    link = fact("林冉", "林冉也叫小笙", "小笙")
    home = fact("林冉", "林冉家住秦皇岛", "秦皇岛", "residence")
    job = fact("小笙", "小笙目前在北海工作", "北海", "work_location")
    fact("周檬", "周檬别名小笙", "小笙", space=other)
    nickname = "小笙现在住哪？"
    qualified = "同学群里大家喊的小笙现在住哪？"
    assert "秦皇岛" in ret.retrieve_grounded_context(sid, qualified)["answer"]
    profile = ret.profile(sid, "小笙")
    assert "秦皇岛" in profile["summary"] and "北海" in profile["summary"]
    assert {c["payload"]["subject"] for c in profile["items"]} == {"林冉", "小笙"}
    assert [s["note_id"] for s in profile["identity_sources"]] == [link.note_id]
    forward = ret.retrieve_grounded_context(sid, nickname, top_k=1)
    reverse = ret.retrieve_grounded_context(sid, "林冉在哪座城市工作？", top_k=1)
    for result, note, city in [(forward, home, "秦皇岛"), (reverse, job, "北海")]:
        assert city in result["answer"]
        assert {e["note_id"] for e in result["answer_citations"]["sources"]} == {link.note_id, note.note_id}
    collision = fact("李双", "李双的外号是小笙", "小笙")
    assert not ret.profile(sid, "小笙")["items"]
    assert not ret.retrieve_grounded_context(sid, nickname)["has_sufficient_evidence"]
    engine.forget_note(sid, collision.note_id)
    assert "秦皇岛" in ret.profile(sid, "小笙")["summary"]

    class ConcurrentErase:
        erased = False
        def score_pairs(self, q, docs):
            if not self.erased:
                engine.forget_note(sid, link.note_id)
                self.erased = True
            return [.99] * len(docs), [5.] * len(docs)

    ret.reranker = ConcurrentErase()
    result = ret.retrieve_grounded_context(sid, nickname)
    assert ret.reranker.erased and not result["has_sufficient_evidence"]
    assert not result["answer_citations"]["sources"]
    assert "秦皇岛" not in ret.profile(sid, "小笙")["summary"]
    assert "北海" not in ret.profile(sid, "林冉")["summary"]
    after = ret.retrieve_grounded_context(sid, qualified)
    assert not after["has_sufficient_evidence"] and not after["answer_citations"]["sources"]
    assert "秦皇岛" not in after["answer"]


def test_compound_direct_lookup_reserves_one_slot_per_named_subject(pg_env):
    store, engine, ret, sid, _ = pg_env

    class Low:
        def score_pairs(self, q, docs):
            return [0.01] * len(docs), [-5] * len(docs)

    ret.reranker = Low()
    expected = []
    for person, city in [("user", "德州"), ("汪沐", "淮安"), ("许林", "苏州")]:
        phrase = ("我" if person == "user" else person) + "住在" + city
        note = engine.enqueue_note(sid, phrase).note
        candidate = ExtractedMemoryCandidate("semantic", "地址", phrase, f"fact:{person}:residence",
                                            dict(subject=person, predicate="residence", value=city),
                                            quote=phrase, event_time=note.event_time)
        engine.commit_extracted_candidates(space_id=sid, note_id=note.note_id, expected_note_revision=note.revision,
                                           candidates=(candidate,))
        expected.append(note.note_id)
    for q in ("我与汪沐现在分别住在哪个城市？", "汪沐现居哪里？我现在住在哪座城市？"):
        result = ret.retrieve_grounded_context(sid, q, top_k=2)
        assert result["has_sufficient_evidence"] and set(result["answer_citations"]["note_ids"]) == set(expected[:2])
        assert "苏州" not in result["answer"] and "淮安" in result["answer"] and "德州" in result["answer"]
    missing = ret.retrieve_grounded_context(sid, "我与汪沐阳分别住在哪里？", top_k=2)
    assert "缺少" in missing["answer"] and missing["answer_citations"]["note_ids"] == expected[:1]


def test_direct_profile_slot_recovers_low_score_but_respects_custom_threshold(pg_env):
    store, engine, ret, sid, other = pg_env

    def add(city, year):
        phrase = f"我搬到了{city}"
        note = engine.enqueue_note(sid, phrase, event_time=f"{year}-03-03T12:00:00+08:00").note
        candidate = ExtractedMemoryCandidate("semantic", "常住地", phrase, "fact:user:residence",
                                            dict(subject="user", predicate="residence", value=city),
                                            quote=phrase, event_time=note.event_time)
        engine.commit_extracted_candidates(space_id=sid, note_id=note.note_id, expected_note_revision=note.revision,
                                           candidates=(candidate,))
        return note

    previous, current = add("成都", 2023), add("宁波", 2024)

    class Low:
        def score_pairs(self, q, docs):
            return [0.02] * len(docs), [-4] * len(docs)

    ret.reranker = Low()
    for q, expected in (("我目前住在哪里？", current), ("我最早住在哪里？", previous)):
        result = ret.retrieve_grounded_context(sid, q, top_k=1)
        assert result["has_sufficient_evidence"] and result["answer_citations"]["note_ids"] == [expected.note_id]
    assert not ret.retrieve_grounded_context(other, "我目前住在哪里？")["has_sufficient_evidence"]
    assert not ret.retrieve_grounded_context(sid, "小雷目前住在哪里？")["has_sufficient_evidence"]
    strict = PostgresHybridRetriever(store, reranker=Low(), abstain_rerank_threshold=.9)
    assert not strict.retrieve_grounded_context(sid, "我目前住在哪里？")["has_sufficient_evidence"]


def test_joint_ce_once_per_query_and_no_stale_result_during_forget(pg_env):
    store, engine, ret, sid, _ = pg_env
    note = engine.record_note(sid, "我现在住在上海。").note
    requests = []

    class CE:
        def score_pairs(self, q, docs):
            requests.append(len(docs))
            return [0.9] * len(docs), [2] * len(docs)

    ret.reranker = CE()
    answer = ret.retrieve_grounded_context(sid, "我现在住在哪个城市？")
    assert len(requests) == 1 and requests[0] >= 2 and "上海" in answer["answer"]
    requests.clear()
    answer = ret.retrieve_grounded_context(sid, "我原来住在哪里？我现在住在哪里？")
    assert len(requests) == 3

    class Delayed:
        def score_pairs(self, q, docs):
            engine.forget_note(sid, note.note_id)
            return [0.9] * len(docs), [2] * len(docs)

    ret.reranker = Delayed()
    answer = ret.retrieve_grounded_context(sid, "我现在住在哪里？")
    assert not answer["has_sufficient_evidence"]
    assert not answer["answer_citations"]["sources"]
    assert "上海" not in str(answer)


def test_unknown_person_and_private_notes_are_not_answered_by_a_high_ce_score(pg_env):
    store, engine, ret, sid, _ = pg_env
    engine.record_note(sid, "我现在住在上海。")
    sent = []

    class CE:
        def score_pairs(self, q, docs):
            sent.extend(docs)
            return [0.99] * len(docs), [4] * len(docs)

    ret.reranker = CE()
    other = ret.retrieve_grounded_context(sid, "小许现在住在哪里？")
    assert not other["has_sufficient_evidence"] and not other["answer_citations"]["sources"]
    sent.clear()
    private = ret.retrieve_grounded_context(sid, "我住在哪里？", access_context={"requester": "visitor"})
    assert not private["has_sufficient_evidence"] and "上海" not in str(private)
    assert not sent


def test_unstructured_citation_needs_a_completed_visible_revision_without_links(pg_env):
    _, engine, ret, sid, _ = pg_env
    story = "仓库夜班检修时给泵站KF-27换上了金属密封环"
    queued = engine.enqueue_note(sid, "单独记录。"+story+"。")

    class CE:
        def score_pairs(self, q, docs):
            return [0.99] * len(docs), [4] * len(docs)

    ret.reranker = CE()
    query = "仓库夜班检修时给泵站KF-27换了什么零件？"
    assert not ret.retrieve_grounded_context(sid, query)["has_sufficient_evidence"]
    n = queued.note
    engine.commit_extracted_candidates(space_id=sid, note_id=n.note_id, expected_note_revision=n.revision,
                                       job_id=queued.job_id, candidates=())
    result = ret.retrieve_grounded_context(sid, query)
    assert result["has_sufficient_evidence"] and result["answer"] == story
    assert result["answer_citations"]["sources"] == [dict(note_id=n.note_id, note_revision=n.revision, quote=story)]
    assert not ret.retrieve_grounded_context(sid, query, access_context={"requester": "guest"})["has_sufficient_evidence"]
    # A linked card, even if later withheld by authorization or validity
    # filters, must not be resurrected via the free-text path.
    item = ExtractedMemoryCandidate("semantic", "库房", "单独记录", "fact:user:room",
                                    dict(subject="user", predicate="statement", value="单独记录", retracted=True),
                                    quote="单独记录", event_time=n.event_time)
    engine.commit_extracted_candidates(space_id=sid, note_id=n.note_id, expected_note_revision=n.revision,
                                       candidates=(item,))
    assert not ret.retrieve_grounded_context(sid, query)["has_sufficient_evidence"]
    engine.forget_note(sid, n.note_id)
    assert story not in str(ret.retrieve_grounded_context(sid, query))


def test_top_one_cannot_revive_a_competing_single_value_or_a_scoped_withdrawal(pg_env):
    _, engine, ret, sid, _ = pg_env

    def add(kind, key, phrase, day, **fields):
        row = engine.enqueue_note(sid, phrase, event_time=f"2025-10-{day:02}T12:00:00+08:00")
        item = ExtractedMemoryCandidate(kind, phrase, phrase, key, dict(subject="user", **fields),
                                        quote=phrase, event_time=row.note.event_time)
        engine.commit_extracted_candidates(space_id=sid, note_id=row.note.note_id, expected_note_revision=1,
                                           job_id=row.job_id, candidates=(item,))

    class CE:
        def score_pairs(self, q, docs):
            vals = [0.99 if ("轻风" in d or "日常晨跑" in d) else .01 for d in docs]
            return vals, vals

    ret.reranker = CE()
    add("semantic", "s:1", "我的工作室代号是轻风", 10, predicate="statement", attribute="工作室代号", value="轻风")
    ask = "我的工作室代号是什么？"
    assert "轻风" in ret.retrieve_grounded_context(sid, ask, top_k=1)["answer"]
    add("semantic", "s:2", "我的工作室代号是河灯", 10, predicate="statement", attribute="工作室代号", value="河灯")
    assert ret.profile(sid, "user")["conflicts"]
    assert not ret.retrieve_grounded_context(sid, ask, top_k=1)["has_sufficient_evidence"]
    add("preference", "p:1", "日常晨跑我喜欢听电台", 10, target="电台", conditions=["日常晨跑"], polarity="positive")
    ask = "日常晨跑我喜欢听什么？"
    assert "电台" in ret.retrieve_grounded_context(sid, ask, top_k=1)["answer"]
    add("preference", "p:2", "周末晨跑不再听电台了", 12, target="电台", conditions=["周末晨跑"], withdrawn=True)
    assert not ret.retrieve_grounded_context(sid, ask, top_k=1)["has_sufficient_evidence"]


def test_empty_todo_list_does_not_cite_a_closed_task(pg_env):
    store, engine, ret, sid, _ = pg_env
    task = engine.record_note(sid, "明天必须交预算单").mutations[0].card
    engine.manual_update_memory(sid, task.memory_id, expected_version=task.version, action="cancel_task")
    for question in ("我有哪些未完成的任务", "已完成的任务有哪些"):
        result = ret.retrieve_grounded_context(sid, question)
        assert not result["has_sufficient_evidence"] and not result["answer_citations"]["sources"]
