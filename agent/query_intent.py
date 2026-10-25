"""Five-way model-first routing; rules are used only after classifier failure."""
from __future__ import annotations

from dataclasses import dataclass
import json
import re
import time
from typing import Literal

from pydantic import BaseModel, Field, ValidationError
from core import settings
from core.lifecycle import traced
from core.llm_client import complete_json
from memory.prompts import QUERY_INTENT_PROMPT


class QueryIntent(BaseModel):
    intent: Literal["preference", "semantic", "episodic", "task", "note"]
    confidence: float = Field(ge=0, le=1)
    reason: str


@dataclass
class IntentDecision:
    intent: str | None
    intent_source: str
    confidence: float | None = None
    fallback_reason: str | None = None
    raw_output: str = ""
    reason: str = ""
    duration_ms: int = 0


def rule_intent(question: str) -> str | None:
    text = question.casefold()
    for kind, markers in (
        ("task", ("任务", "待办", "进度", "完成", "做到哪", "task", "todo")),
        ("preference", ("喜欢", "讨厌", "偏好", "习惯", "态度", "倾向", "一般怎么", "过敏", "避开")),
        ("episodic", ("经历", "发生", "那次", "上次", "去年", "昨天")),
        ("semantic", ("住哪", "身份", "背景", "负责", "项目", "目前", "现在", "当前")),
    ):
        if any(marker in text for marker in markers):
            return kind
    return None


@traced('查询意图五分类', 'planning')
def classify_query_intent(question: str) -> IntentDecision:
    started = time.perf_counter()
    raw = ""
    try:
        data = complete_json(
            system_prompt=QUERY_INTENT_PROMPT,
            user_prompt=json.dumps({"question": question}, ensure_ascii=False),
            model_role="fast", llm_task="query_intent",
            timeout_seconds=settings.QUERY_PLANNER_TIMEOUT_MS / 1000,
        )
        raw = json.dumps(data, ensure_ascii=False)[:2000]
        parsed = QueryIntent.model_validate(data)
        return IntentDecision(parsed.intent, "model", parsed.confidence,
                              raw_output=raw, reason=parsed.reason,
                              duration_ms=int((time.perf_counter() - started) * 1000))
    except ValidationError as error:
        types = {item["type"] for item in error.errors()}
        failure = "missing_field" if "missing" in types else "invalid_enum" if "literal_error" in types else "invalid_json"
    except (ValueError, TypeError) as error:
        failure = "invalid_json"
        raw = str(error)[:2000]
    except Exception as error:
        failure = "invalid_json" if "did not return valid JSON" in str(error) else "timeout" if isinstance(error, TimeoutError) or "timeout" in type(error).__name__.casefold() or "cause=APITimeoutError" in str(error) else "call_error"
    kind = rule_intent(question)
    return IntentDecision(kind, "rule_fallback" if kind else "rule_unmatched",
                          fallback_reason=failure, raw_output=raw,
                          duration_ms=int((time.perf_counter() - started) * 1000))


def is_task_inventory_question(question: str) -> bool:
    """函数功能：`is_task_inventory_question` 负责判断是否为 task inventory question，服务于本文件职责：查询意图识别。
    传参：
        question: 用户问题文本，类型为 `str`。
    返回结果说明：
        返回 `bool`，表示判断、写入或处理是否成功。
    """
    compact = re.sub(r"\s+", "", str(question or "")).casefold()
    has_task_noun = any(marker in compact for marker in ("任务", "待办", "todo"))
    has_listing_cue = any(marker in compact for marker in ("哪些", "有什么", "有啥", "清单", "列表", "列出"))
    return has_task_noun and has_listing_cue



def is_history_question(question: str) -> bool:
    """Explicit timelines take precedence; current-state questions stay current."""
    text = question.casefold()
    if any(word in text for word in ("状态变化", "经历了哪些", "从开始到完成", "开始到完成", "过程")):
        return True
    if any(word in text for word in ("现在", "当前", "目前", "focus", "重点是什么")):
        return False
    return any(word in text for word in ("历史", "以前", "曾经", "之前", "最初", "变化", "变成", "完成前", "过去", "版本"))


def route_for_intent(intent, question: str, *, memory_min_score: float, note_min_score: float, top_k: int):
    """Intent chooses the store; lifecycle wording selects its existing history view."""
    kind = intent.intent
    history = is_history_question(question)
    note = {"action": "semantic_search", "args": {"query": question, "top_k": top_k, "min_score": note_min_score}}
    memory = {"action": "memory_search", "args": {"query": question, "limit": top_k, "min_score": memory_min_score}}
    if kind is None:
        return {**memory, "also": note}
    if kind == "note":
        return {**note, "fallback": memory}
    if kind == "task":
        if history:
            return {"action": "search_tasks", "args": {"query": question, "view": "timeline", "limit": 10}, "fallback": note, "history": True}
        if is_task_inventory_question(question):
            return {"action": "list_tasks", "args": {"query": question, "limit": 30},
                    "fallback": {"action": "filter_notes", "args": {"type": "任务", "limit": 30}}}
        return {"action": "task_status_search", "args": {"query": question, "limit": 8}, "fallback": note}
    return {"action": "memory_history" if history else "memory_search",
            "args": {"query": question, "memory_type": kind, "limit": 10 if history else top_k, "min_score": memory_min_score},
            "fallback": note, "history": history}
