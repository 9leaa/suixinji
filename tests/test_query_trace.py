"""文件作用：查询 Trace、来源及展示裁剪。

项目关系：本文件依赖 `agent`、`agent.query_planner`、`memory.trace`；被 暂无静态导入方或仅作为入口脚本执行。
"""


import json

from agent import query_agent
from memory.trace import latest_trace


def test_sources_render_only_final_selected_evidence():
    """函数功能：`test_sources_render_only_final_selected_evidence` 负责验证 sources render only final selected evidence 场景，服务于本文件职责：查询 Trace、来源及展示裁剪。
    传参：
        无。
    返回结果说明：
        无显式返回值；主要通过副作用、状态更新、持久化写入或断言体现结果。
    """
    selected = [
        {
            "id": "mem-garden",
            "memory_type": "episodic",
            "content": "今天逛了植物园。",
            "sources": [{"note_id": "note-garden"}],
        },
        {
            "id": "mem-agent-resume",
            "memory_type": "task",
            "content": "修改 Agent 简历。",
            "sources": [{"note_id": "note-resume"}],
        },
    ]
    answer = query_agent._with_sources("已找到相关记录。", selected)

    assert answer.split("来源（最多展示 5 条记忆和 5 条笔记）：\n", 1)[1].splitlines() == [
        "- memory:mem-garden｜episodic｜sources=1",
        "- memory:mem-agent-resume｜task｜sources=1",
    ]


def test_sources_limit_memory_and_notes_independently():
    """函数功能：`test_sources_limit_memory_and_notes_independently` 负责验证 sources limit memory and notes independently 场景，服务于本文件职责：查询 Trace、来源及展示裁剪。
    传参：
        无。
    返回结果说明：
        无显式返回值；主要通过副作用、状态更新、持久化写入或断言体现结果。
    """
    memories = [
        {"id": f"mem-{index}", "memory_type": "fact", "sources": []}
        for index in range(6)
    ]
    notes = [
        {"id": f"note-{index}", "title": f"笔记 {index}", "ts": "2026-07-27"}
        for index in range(6)
    ]

    lines = query_agent._source_lines(memories + notes)

    assert len(lines) == 10
    assert sum(line.startswith("- memory:") for line in lines) == 5
    assert sum(line.startswith("- note:") for line in lines) == 5
    assert "mem-5" not in "\n".join(lines)
    assert "note-5" not in "\n".join(lines)


def test_complex_question_keeps_one_model_selected_intent(monkeypatch):
    from agent import query_intent
    question = "我喜欢喝什么？我什么时候去的植物园？"
    monkeypatch.setattr(query_intent, "complete_json", lambda **k: {"intent": "preference", "confidence": .6, "reason": "主要问题"})
    monkeypatch.setattr(query_agent, "provisional_search", lambda *a, **k: [])
    calls = []
    def tool(space, action, args, **kwargs):
        calls.append((action, args))
        return [{"id": "mem-drink", "memory_type": "preference", "content": "喜欢茶", "sources": []}]
    monkeypatch.setattr(query_agent, "_run_tool", tool)
    monkeypatch.setattr(query_agent, "_complete_json_with_hooks", lambda *a, **k: {"final_answer": "喜欢茶；没有植物园证据。", "evidence_ids": ["mem-drink"]})
    answer = query_agent.answer_question("space-1", question)
    assert len(calls) == 1
    assert calls[0][1]["memory_type"] == "preference"
    assert "memory:mem-drink" in answer
    assert "没有植物园证据" in answer


def test_answer_question_writes_query_trace_with_safe_steps(monkeypatch):
    """函数功能：`test_answer_question_writes_query_trace_with_safe_steps` 负责验证 answer question writes query trace with safe steps 场景，服务于本文件职责：查询 Trace、来源及展示裁剪。
    传参：
        monkeypatch: monkeypatch 参数，由调用方传入。
    返回结果说明：
        无显式返回值；主要通过副作用、状态更新、持久化写入或断言体现结果。
    """
    decisions = iter(
        [
            {"thought": "查长期记忆", "action": "memory_search", "args": {"query": "我喜欢什么", "memory_type": "preference"}},
            {"final_answer": "你喜欢直接的评价。"},
        ]
    )
    monkeypatch.setattr(query_agent, "complete_json", lambda system_prompt, user_prompt: next(decisions))
    monkeypatch.setattr(
        query_agent,
        "memory_search",
        lambda space_id, query, memory_type=None, min_score=query_agent.DEFAULT_MEMORY_MIN_SCORE, limit=8: [
            {
                "id": "mem-1",
                "memory_type": "preference",
                "content": "用户喜欢直接的评价",
                "sources": [{"note_id": "note-1"}],
            }
        ],
    )

    answer = query_agent.answer_question("space-1", "我喜欢什么评价？", max_steps=2)
    trace = latest_trace()
    steps = [step["step"] for step in trace["steps"]]
    trace_text = json.dumps(trace, ensure_ascii=False)

    assert "来源（最多展示 5 条记忆和 5 条笔记）：" in answer
    assert trace["trace_type"] == "memory_query"
    assert "ask_intake" in steps
    assert "query_routed" in steps
    assert "memory_search" in steps
    assert "query_intent_classified" in steps
    assert "retrieval_result" in steps
    assert "answer_generated" in steps
    assert "answer_returned" in steps
    assert "api_key" not in trace_text


def test_answer_question_falls_back_when_react_llm_fails_after_prefetch(monkeypatch):
    """函数功能：`test_answer_question_falls_back_when_react_llm_fails_after_prefetch` 负责验证 answer question falls back when react llm fails after prefetch 场景，服务于本文件职责：查询 Trace、来源及展示裁剪。
    传参：
        monkeypatch: monkeypatch 参数，由调用方传入。
    返回结果说明：
        无显式返回值；主要通过副作用、状态更新、持久化写入或断言体现结果。
    """
    def fail_complete_json(system_prompt, user_prompt):
        """函数功能：`fail_complete_json` 负责完成 json，服务于本文件职责：查询 Trace、来源及展示裁剪。
        传参：
            system_prompt: system prompt 参数，由调用方传入。
            user_prompt: user prompt 参数，由调用方传入。
        返回结果说明：
            无显式返回值；主要通过副作用、状态更新、持久化写入或断言体现结果。
        """
        raise RuntimeError("LLM returned no message content")

    monkeypatch.setattr(query_agent, "complete_json", fail_complete_json)
    monkeypatch.setattr(
        query_agent,
        "memory_search",
        lambda space_id, query, memory_type=None, min_score=query_agent.DEFAULT_MEMORY_MIN_SCORE, limit=8: [
            {
                "id": "mem-1",
                "memory_type": "preference",
                "content": "用户讨厌喝牛奶",
                "sources": [{"note_id": "note-1"}],
            }
        ],
    )

    answer = query_agent.answer_question("space-1", "我讨厌喝什么？", max_steps=2)
    trace = latest_trace()
    steps = [step["step"] for step in trace["steps"]]

    assert "用户讨厌喝牛奶" in answer
    assert "来源（最多展示 5 条记忆和 5 条笔记）：" in answer
    assert "answer_failed" not in steps
    assert "answer_returned" in steps
