from __future__ import annotations

from agent import query_agent


def test_stage4_current_focus_question_with_previous_marker_is_not_history():
    from agent.query_intent import is_history_question
    assert not is_history_question("之前说的那个当前重点是什么来着？")


def test_stage4_history_synthesis_uses_memory_history():
    from agent.query_intent import is_history_question
    assert is_history_question("总结上下文工程实验从开始到完成的过程。")


def test_stage4_memory_history_prefers_relevance_before_version_count(monkeypatch):
    class Record:
        def __init__(self, memory_id, versions):
            self.memory_key_version = "legacy"
            self.id = memory_id
            self.space_id = "space-1"
            self.versions = versions

        def to_dict(self):
            return {
                "id": self.id,
                "memory_type": "task",
                "memory_key": self.id,
                "sources": [],
                "versions": [{"id": f"{self.id}_v{i}", "version": i, "content": f"{self.id} version {i}"} for i in range(1, self.versions + 1)],
            }

    monkeypatch.setattr(
        query_agent,
        "_memory_search_compat",
        lambda *_args, **_kwargs: [
            {"id": "m6", "content": "上下文工程实验待处理", "score": 0.99},
            {"id": "m1", "content": "上下文工程实验已完成", "score": 0.90},
        ],
    )
    monkeypatch.setattr(
        query_agent,
        "get_memory",
        lambda memory_id: Record(memory_id, 1 if memory_id == "m6" else 3),
    )

    rows = query_agent.memory_history("space-1", "总结上下文工程实验从开始到完成的过程")

    assert rows
    assert {row["memory_id"] for row in rows} == {"m6"}
