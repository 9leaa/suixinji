"""文件作用：敏感拦截与读后写一致性。

项目关系：本文件依赖 `agent`、`bot`、`core.sensitive`；被 暂无静态导入方或仅作为入口脚本执行。
"""


import json
from types import SimpleNamespace

from agent import query_agent
from bot import feishu_bot
from core.sensitive import assess_sensitive_text, safe_text_preview


def test_sensitive_detector_is_general_not_value_specific():
    """函数功能：`test_sensitive_detector_is_general_not_value_specific` 负责验证 sensitive detector is general not value specific 场景，服务于本文件职责：敏感拦截与读后写一致性。
    传参：
        无。
    返回结果说明：
        无显式返回值；主要通过副作用、状态更新、持久化写入或断言体现结果。
    """
    samples = [
        "密码是Abcd1234",
        "API_KEY: sk-examplevalue123456",
        "Authorization: Bearer abcdefghijklmnop",
        "银行卡号 6222 0212 3456 7890",
        "wss://example.invalid/ws?access_key=temporary-value&ticket=temporary-ticket",
    ]
    assert all(assess_sensitive_text(sample).blocks_storage for sample in samples)
    assert assess_sensitive_text("我喜欢喝乌龙茶").blocks_storage is False
    assert "Abcd1234" not in safe_text_preview(samples[0])


def test_sensitive_query_returns_locally_without_model_or_embedding(monkeypatch):
    """函数功能：`test_sensitive_query_returns_locally_without_model_or_embedding` 负责验证 sensitive query returns locally without model or embedding 场景，服务于本文件职责：敏感拦截与读后写一致性。
    传参：
        monkeypatch: monkeypatch 参数，由调用方传入。
    返回结果说明：
        无显式返回值；主要通过副作用、状态更新、持久化写入或断言体现结果。
    """
    monkeypatch.setattr(query_agent, "complete_json", lambda **kwargs: (_ for _ in ()).throw(AssertionError("must not call model")))
    monkeypatch.setattr(query_agent, "embed_text", lambda text: (_ for _ in ()).throw(AssertionError("must not embed")))
    monkeypatch.setattr(query_agent, "memory_search", lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("must not search")))

    answer = query_agent.answer_question("space-1", "我以前保存的密码是什么？")

    assert "不会保存或检索" in answer


def test_query_merges_provisional_note_and_queries_memory(monkeypatch):
    """函数功能：`test_query_reads_provisional_note_without_waiting_for_model` 负责验证 query reads provisional note without waiting for model 场景，服务于本文件职责：敏感拦截与读后写一致性。
    传参：
        monkeypatch: monkeypatch 参数，由调用方传入。
    返回结果说明：
        无显式返回值；主要通过副作用、状态更新、持久化写入或断言体现结果。
    """
    notes = [
        {
            "id": "note-new",
            "message_id": "message-new",
            "space_id": "space-1",
            "ts": "2026-07-15T21:00:00+08:00",
            "title": "我喜欢喝乌龙茶",
            "type": "生活",
            "tags": ["饮食", "日常"],
            "summary": "我喜欢喝乌龙茶",
            "text": "我喜欢喝乌龙茶",
            "related": [],
            "enrichment_status": "enriching",
            "sensitivity": "normal",
        }
    ]
    monkeypatch.setattr(query_agent, "load_index", lambda space_id: notes)
    from agent import query_intent
    monkeypatch.setattr(query_intent, "complete_json", lambda **k: {"intent": "preference", "confidence": .9, "reason": "饮料"})
    calls = []
    monkeypatch.setattr(query_agent, "memory_search", lambda *a, **k: calls.append(k) or [{"id": "mem-tea", "memory_type": "preference", "content": "喜欢乌龙茶"}])
    monkeypatch.setattr(query_agent, "complete_json", lambda **k: {"final_answer": "喜欢乌龙茶", "evidence_ids": ["mem-tea", "note-new"]})
    monkeypatch.setattr(query_agent, "embed_text", lambda text: (_ for _ in ()).throw(AssertionError("must not embed")))

    answer = query_agent.answer_question("space-1", "我喜欢喝什么？")

    assert "乌龙茶" in answer
    assert calls
    assert "memory:mem-tea" in answer
    assert "note:note-new" in answer


def test_legacy_sensitive_note_is_filtered_from_deterministic_queries(monkeypatch):
    """函数功能：`test_legacy_sensitive_note_is_filtered_from_deterministic_queries` 负责验证 legacy sensitive note is filtered from deterministic queries 场景，服务于本文件职责：敏感拦截与读后写一致性。
    传参：
        monkeypatch: monkeypatch 参数，由调用方传入。
    返回结果说明：
        无显式返回值；主要通过副作用、状态更新、持久化写入或断言体现结果。
    """
    notes = [
        {
            "id": "secret-note",
            "ts": "2026-07-15T21:00:00+08:00",
            "title": "账号",
            "type": "资料",
            "tags": ["备查"],
            "summary": "凭据",
            "text": "密码是Abcd1234",
            "related": [],
        }
    ]
    monkeypatch.setattr(query_agent, "load_index", lambda space_id: notes)

    assert query_agent.filter_notes("space-1", note_type="资料") == []
    assert query_agent.get_note("space-1", "secret-note")["error"].startswith("note not found")


def test_feishu_ingress_blocks_secret_before_command_or_wal_raw_text(monkeypatch):
    """函数功能：`test_feishu_ingress_blocks_secret_before_command_or_wal_raw_text` 负责验证 feishu ingress blocks secret before command or wal raw text 场景，服务于本文件职责：敏感拦截与读后写一致性。
    传参：
        monkeypatch: monkeypatch 参数，由调用方传入。
    返回结果说明：
        无显式返回值；主要通过副作用、状态更新、持久化写入或断言体现结果。
    """
    records = []
    replies = []
    message = SimpleNamespace(
        message_type="text",
        chat_id="chat-1",
        chat_type="p2p",
        message_id="message-1",
        content=json.dumps({"text": "/ask 密码是Abcd1234"}, ensure_ascii=False),
        mentions=[],
    )
    sender_id = SimpleNamespace(open_id="open-1", user_id=None, union_id=None)
    sender = SimpleNamespace(sender_type="user", tenant_key="tenant", sender_id=sender_id)
    data = SimpleNamespace(
        header=SimpleNamespace(event_id="event-1"),
        event=SimpleNamespace(message=message, sender=sender),
    )
    monkeypatch.setattr(feishu_bot, "append_message_once", lambda record: records.append(record) or True)
    monkeypatch.setattr(feishu_bot, "safe_send_text", lambda chat_id, text: replies.append(text) or True)
    monkeypatch.setattr(feishu_bot, "log_event", lambda *args, **kwargs: None)
    monkeypatch.setattr(feishu_bot, "get_task_executor", lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("must not queue command")))
    monkeypatch.setattr(feishu_bot, "TASK_QUEUE_BACKEND", "redis_streams")
    completed = []
    monkeypatch.setattr(feishu_bot, "complete_blocked_sensitive_inbox", lambda inbox_id: completed.append(inbox_id) or True)

    feishu_bot.handle_text_message(data)

    assert records[0].status == "blocked_sensitive"
    assert records[0].text == "[敏感内容已拦截，原文未保存]"
    assert "Abcd1234" not in records[0].text
    assert "未发送给模型" in replies[0]
    assert completed == [records[0].id]
