"""文件作用：问答主编排。

项目关系：提供查询工具和回答接口；主流程由 agent.query_pipeline 编排。
"""

from __future__ import annotations

from core.lifecycle import traced

import json
import re
from datetime import datetime, timedelta
from typing import TYPE_CHECKING, Any

from agent.hooks import AgentRunContext, get_default_hook_manager
from core import settings
from core.answer_grounding import IDENTITY_EVIDENCE_RULES, identity_for_run
from core.llm_client import complete_json, embed_text
from core.observability import log_event, observe
from core.settings import MEMORY_QUERY_MIN_SCORE, QUERY_MIN_SCORE, QUERY_TOP_K, STORAGE_BACKEND
from core.taxonomy import is_valid_tag, is_valid_type, normalize_tag, normalize_type
from memory.service import memory_search, task_status_search
from memory.access import AccessContext
from memory.repository import get_memory, list_memories
from memory.consistency import wait_for_memory_barrier as wait_for_memory_barrier
from memory.trace import add_step, start_trace
from storage.note_storage import is_note_queryable, load_index
from storage.vector_store import search_related

if TYPE_CHECKING:
    pass

if STORAGE_BACKEND == "postgres":
    from repositories.postgres.notes import (
        find_note as _postgres_find_note,
        get_note_relations as _postgres_get_note_relations,
        list_provisional_notes as _postgres_list_provisional_notes,
        list_recent_notes as _postgres_list_recent_notes,
        query_notes_by_tags as _postgres_query_notes_by_tags,
        query_notes_by_type as _postgres_query_notes_by_type,
        hybrid_search_notes as _postgres_hybrid_search_notes,
        search_notes_memory_fallback as _postgres_search_notes_memory_fallback,
    )


DEFAULT_QUERY_MIN_SCORE = QUERY_MIN_SCORE
DEFAULT_MEMORY_MIN_SCORE = MEMORY_QUERY_MIN_SCORE


REMEDY_SYSTEM_PROMPT = """
你是随心记的空结果补查助手。先检查 observations 中已经执行的工具和查询，禁止重复同一工具和同一查询。
每步只输出 JSON：
{"action":"工具名","args":{},"thought":"还缺什么证据"}
或 {"final_answer":"回答","evidence_ids":["实际证据 ID"]}。
可用工具：search_notes(query,type,tags,days,limit,min_score)、get_note(note_id)、
get_related_notes(note_id,limit)、search_memories(query,memory_types,time_scope,limit,min_score)、
search_tasks(query,view,status,limit,min_score)。
memory_types 可选 preference、semantic、episodic；time_scope 为 current/history/all；view 为 current/timeline。
只基于实际证据回答；没有证据时说明无法确认。不要把 provisional 笔记当作已确认的长期状态。
""" + IDENTITY_EVIDENCE_RULES

FINAL_SYSTEM_PROMPT = """
你是“随心记 Agent”的最终回答器。

请只基于给定 observations 回答用户问题。
必须输出 JSON object：
{"final_answer":"...","evidence_ids":["直接支撑回答的记录 ID"]}
evidence_ids 优先使用 available_evidence_ids 中的顶层记忆或笔记 ID，不要混用卡片内部的细节或来源 ID。
只能引用 observations 中存在的 ID；没有证据时明确无法确认。provisional 记录尚未整理，不代表权威长期状态。
历史查询按证据说明变化过程，使用自然中文（todo=待办、done=已结束/已完成，取消或放弃不能称为完成），不要照抄检索拼接串。偏好 condition 是喜好适用时期；message_time 只是记录时间，不能把两者混淆。
query_constraints 含 task_inventory 时，额外输出 selection_scope:"all|filtered" 和 task_items:[{"number":原编号,"evidence_id":"任务ID","text":"该任务的自然中文说明"}]。
按问题主题筛选相关任务，无主题或日期筛选时必须列全、selection_scope=all；有筛选时为 filtered。必须保留原编号，不得重新编号或新增任务。evidence_ids 恰好等于所选任务ID。final_answer 仅写总结/口径/遗漏原因，不写任务编号列表，列表由 task_items 展示。不要在 task_items.text 中再写编号。
query_constraints 含 date_range 时，额外输出 interpretation 字符串，说明实际采用的时间口径，并在 final_answer 中用自然中文说明。
日期候选是宽取的，不表示满足用户选定口径：按问题选择记录时间、记录完成时间、所属周期或截止时间。
“上周已完成”默认按 completion_recorded，并明确说“按你记录完成的时间”，不能称为精确完成发生时间；“上周记录的已完成任务”按 recorded；“上周的任务里哪些完成了”按 period；“到期/截止”按 due。另一口径会明显改变结果时简短说明。
无合理默认且误解代价大时反问，可用 session_update.waiting_for。缺精确数据时说明可用口径/未知，不伪造日期。completion_recorded 是状态变为 done 的来源消息时间；本次不从补记原文推算真实完成日。

"""

FINAL_SYSTEM_PROMPT += IDENTITY_EVIDENCE_RULES

def _clip(text: str | None, limit: int = 500) -> str:
    """函数功能：`_clip` 负责处理 clip，服务于本文件职责：问答主编排。
    传参：
        text: 输入文本内容，类型为 `str | None`。
        limit: 数量上限，用于限制返回、扫描或处理规模，类型为 `int`，默认值为 `500`。
    返回结果说明：
        返回 `str`，通常是格式化后的文本、标识或路径。
    """
    if not text:
        return ""
    text = str(text)
    if len(text) <= limit:
        return text
    return text[:limit] + "..."


def _parse_ts(ts: str | None) -> datetime | None:
    """函数功能：`_parse_ts` 负责解析 ts，服务于本文件职责：问答主编排。
    传参：
        ts: ts 参数，由调用方传入，类型为 `str | None`。
    返回结果说明：
        返回 `datetime | None`；未命中或无需处理时可返回 `None`。
    """
    if not ts:
        return None
    try:
        value = datetime.fromisoformat(ts)
    except ValueError:
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=datetime.now().astimezone().tzinfo)
    return value


def _coerce_tags(value: Any) -> list[str]:
    """函数功能：`_coerce_tags` 负责处理 coerce tags，服务于本文件职责：问答主编排。
    传参：
        value: 待转换、校验或计算的值，类型为 `Any`。
    返回结果说明：
        返回 `list[str]`，表示按条件筛选、构造或查询得到的列表。
    """
    if value is None:
        return []
    if isinstance(value, str):
        return [value]
    if isinstance(value, list):
        return [str(item) for item in value]
    return []


def _coerce_bool(value: Any, default: bool = True) -> bool:
    """函数功能：`_coerce_bool` 负责处理 coerce bool，服务于本文件职责：问答主编排。
    传参：
        value: 待转换、校验或计算的值，类型为 `Any`。
        default: default 参数，由调用方传入，类型为 `bool`，默认值为 `True`。
    返回结果说明：
        返回 `bool`，表示判断、写入或处理是否成功。
    """
    if isinstance(value, bool):
        return value
    if value is None:
        return default
    if isinstance(value, str):
        lowered = value.strip().casefold()
        if lowered in {"0", "false", "no", "n", "否", "不是"}:
            return False
        if lowered in {"1", "true", "yes", "y", "是"}:
            return True
    return bool(value)


def _normalized_query(value: str) -> str:
    """函数功能：`_normalized_query` 负责查询 normalized，服务于本文件职责：问答主编排。
    传参：
        value: 待转换、校验或计算的值，类型为 `str`。
    返回结果说明：
        返回 `str`，通常是格式化后的文本、标识或路径。
    """
    return " ".join(value.strip().casefold().rstrip("?？").split())


def _safe_tool_args(action: str, args: dict[str, Any]) -> dict[str, Any]:
    """函数功能：`_safe_tool_args` 负责处理 safe tool args，服务于本文件职责：问答主编排。
    传参：
        action: action 参数，由调用方传入，类型为 `str`。
        args: args 参数，由调用方传入，类型为 `dict[str, Any]`。
    返回结果说明：
        返回 `dict[str, Any]`，表示结构化结果、载荷或状态映射。
    """
    safe: dict[str, Any] = {"tool": action}
    for key in (
        "type",
        "note_type",
        "tags",
        "tag",
        "limit",
        "top_k",
        "min_score",
        "days",
        "note_id",
        "match_all_tags",
        "memory_type",
        "memory_types",
        "time_scope",
        "view",
        "status",
        "operation",
    ):
        if key in args:
            safe[key] = args.get(key)
    if "query" in args:
        safe["query_len"] = len(str(args.get("query") or ""))
    return safe


def _result_ids(result: Any) -> list[str]:
    """函数功能：`_result_ids` 负责处理 result ids，服务于本文件职责：问答主编排。
    传参：
        result: 上游步骤返回的结果对象，类型为 `Any`。
    返回结果说明：
        返回 `list[str]`，表示按条件筛选、构造或查询得到的列表。
    """
    ids: list[str] = []
    for item in _evidence_items(result):
        item_id = item.get("id") or item.get("memory_id")
        if item_id:
            ids.append(str(item_id))
    return list(dict.fromkeys(ids))[:10]


def _evidence_items(evidence: Any) -> list[dict[str, Any]]:
    """函数功能：`_evidence_items` 负责处理 evidence items，服务于本文件职责：问答主编排。
    传参：
        evidence: evidence 参数，由调用方传入，类型为 `Any`。
    返回结果说明：
        返回 `list[dict[str, Any]]`，表示按条件筛选、构造或查询得到的列表。
    """
    items: list[dict[str, Any]] = []
    if isinstance(evidence, list):
        items.extend(item for item in evidence if isinstance(item, dict))
    elif isinstance(evidence, dict):
        if evidence.get("id") or evidence.get("memory_id"):
            items.append(evidence)
        items.extend(item for item in evidence.get("related", []) if isinstance(item, dict))
        items.extend(item for item in evidence.get("candidates", []) if isinstance(item, dict))
        slots = evidence.get("slots")
        if isinstance(slots, dict):
            for values in slots.values():
                if isinstance(values, list):
                    items.extend(item for item in values if isinstance(item, dict))
    return items


def _merge_evidence(current: list[dict[str, Any]], result: Any) -> list[dict[str, Any]]:
    """函数功能：`_merge_evidence` 负责合并 evidence，服务于本文件职责：问答主编排。
    传参：
        current: current 参数，由调用方传入，类型为 `list[dict[str, Any]]`。
        result: 上游步骤返回的结果对象，类型为 `Any`。
    返回结果说明：
        返回 `list[dict[str, Any]]`，表示按条件筛选、构造或查询得到的列表。
    """
    merged = list(current)
    seen = {str(item.get("id")) for item in merged if item.get("id")}
    for item in _evidence_items(result):
        item_id = str(item.get("id") or "")
        if item_id and item_id not in seen:
            merged.append(item)
            seen.add(item_id)
    return merged


def _source_lines(
    selected_evidence: Any,
    *,
    memory_limit: int = 5,
    note_limit: int = 5,
) -> list[str]:
    """函数功能：`_source_lines` 负责处理 source lines，服务于本文件职责：问答主编排。
    传参：
        selected_evidence: selected evidence 参数，由调用方传入，类型为 `Any`。
        memory_limit: memory limit 参数，由调用方传入，类型为 `int`，默认值为 `5`。
        note_limit: note limit 参数，由调用方传入，类型为 `int`，默认值为 `5`。
    返回结果说明：
        返回 `list[str]`，表示按条件筛选、构造或查询得到的列表。
    """
    lines: list[str] = []
    seen: set[str] = set()
    memory_count = 0
    note_count = 0

    for item in _evidence_items(selected_evidence):
        item_id = str(item.get("memory_id") or item.get("id") or "")
        if not item_id or item_id in seen:
            continue
        seen.add(item_id)
        if item.get("memory_type"):
            if memory_count >= memory_limit:
                continue
            source_count = len(item.get("sources") or [])
            lines.append(f"- memory:{item_id}｜{item.get('memory_type')}｜sources={source_count}")
            memory_count += 1
        else:
            if note_count >= note_limit:
                continue
            title = item.get("title") or item_id
            time = item.get("time") or item.get("ts") or ""
            lines.append(f"- note:{item_id}｜{title}｜{str(time)[:10]}")
            note_count += 1
    return lines


def _with_sources(answer: str, selected_evidence: Any) -> str:
    """函数功能：`_with_sources` 负责处理 with sources，服务于本文件职责：问答主编排。
    传参：
        answer: answer 参数，由调用方传入，类型为 `str`。
        selected_evidence: selected evidence 参数，由调用方传入，类型为 `Any`。
    返回结果说明：
        返回 `str`，通常是格式化后的文本、标识或路径。
    """
    sources = _source_lines(selected_evidence)
    if not sources:
        return answer
    return answer.rstrip() + "\n\n来源（最多展示 5 条记忆和 5 条笔记）：\n" + "\n".join(sources)


def _build_evidence_bundle(selected_evidence: Any, observations: list[dict[str, Any]] | None = None):
    """Build a structured evidence bundle from real runtime evidence only."""
    from agent.answer_models import EvidenceBundle, RetrievalEvidence

    selected_ids = set(_result_ids(selected_evidence))
    items: list[RetrievalEvidence] = []
    seen: set[str] = set()

    def add_item(item: dict[str, Any], *, tool: str | None = None, selected: bool = False, rank: int | None = None) -> None:
        item_id = str(item.get("id") or item.get("memory_id") or item.get("note_id") or "")
        if not item_id or item_id in seen:
            return
        seen.add(item_id)
        source_ids: list[str] = []
        # A timeline version is supported by its own source, not every source
        # on the parent memory. This preserves per-version provenance.
        if item.get("history") and item.get("source_note_id"):
            source_ids.append(str(item.get("source_note_id")))
        else:
            for source in item.get("sources") or []:
                if isinstance(source, dict):
                    note_id = str(source.get("note_id") or source.get("source_ref") or "")
                    if note_id:
                        source_ids.append(note_id)
                elif source:
                    source_ids.append(str(source))
            if item.get("source_note_id"):
                source_ids.append(str(item.get("source_note_id")))
        if item.get("selected_source_ids"):
            source_ids.extend(str(source_id) for source_id in item.get("selected_source_ids") if source_id)
        kind = "memory"
        if item.get("history"):
            kind = "version"
        elif not item.get("memory_type") and (item.get("title") or item.get("text") or item.get("ts")):
            kind = "source"
        role = "candidate"
        status = str(item.get("status") or "")
        if status in {"superseded", "expired", "archived", "forgotten"}:
            role = "stale_history"
        elif status == "conflicted":
            role = "conflict"
        elif status in {"pending_review", "pending"}:
            role = "candidate"
        elif item.get("history"):
            role = "history"
        else:
            role = "current"
        evidence = RetrievalEvidence(
            kind=kind,
            id=item_id,
            memory_id=str(item.get("memory_id") or item.get("id") or "") or None,
            version_id=str(item.get("version_id") or item.get("id") or "") if kind == "version" else None,
            source_ids=source_ids,
            memory_type=str(item.get("memory_type") or "") or None,
            status=status or None,
            task_status=str(item.get("task_status") or "") or None,
            score=float(item.get("score") or item.get("retrieval_fusion_score") or 0.0)
            if item.get("score") is not None or item.get("retrieval_fusion_score") is not None
            else None,
            rank=rank,
            channel=str(item.get("retrieval_channel") or item.get("channel") or "") or None,
            tool=tool,
            selected=selected or item_id in selected_ids,
            role=role,
            metadata={k: v for k, v in item.items() if k not in {"sources"}},
        )
        items.append(evidence)

    observations = observations or []
    for observation in observations:
        tool = str(observation.get("tool") or "") or None
        result = observation.get("result")
        if isinstance(result, list):
            for rank, item in enumerate(result, start=1):
                if isinstance(item, dict):
                    add_item(item, tool=tool, selected=str(item.get("id") or "") in selected_ids, rank=rank)
        elif isinstance(result, dict):
            for rank, item in enumerate(_evidence_items(result), start=1):
                add_item(item, tool=tool, selected=str(item.get("id") or item.get("memory_id") or "") in selected_ids, rank=rank)

    if isinstance(selected_evidence, list):
        for item in selected_evidence:
            if isinstance(item, dict):
                add_item(item, selected=True)
    elif isinstance(selected_evidence, dict):
        for item in _evidence_items(selected_evidence):
            add_item(item, selected=True)

    bundle = EvidenceBundle(items=items)
    if not bundle.selected_context_refs:
        bundle.selected_context_refs = list(dict.fromkeys(bundle.selected_memory_ids + bundle.selected_version_ids))
    return bundle


def _store_answer_evidence(
    hook_context: AgentRunContext | None,
    *,
    answer_source: str,
    selected_evidence: Any,
    observations: list[dict[str, Any]],
) -> None:
    bundle = _build_evidence_bundle(selected_evidence, observations)
    payload = bundle.to_dict()
    payload["answer_source"] = answer_source
    if hook_context is not None:
        hook_context.metadata["answer_evidence_bundle"] = payload
        hook_context.metadata["selected_context_refs"] = list(bundle.selected_context_refs)
        hook_context.metadata["selected_tool_refs"] = list(bundle.selected_tool_refs)
        hook_context.metadata["executed_tools"] = list(bundle.executed_tools)


def _log_final_answer(
    space_id: str,
    answer: str,
    *,
    source: str,
    observations: list[dict[str, Any]] | None = None,
) -> None:
    """函数功能：`_log_final_answer` 负责记录日志 final answer，服务于本文件职责：问答主编排。
    传参：
        space_id: 业务空间标识，用于隔离不同会话或租户下的数据，类型为 `str`。
        answer: answer 参数，由调用方传入，类型为 `str`。
        source: source 参数，由调用方传入，类型为 `str`。
        observations: observations 参数，由调用方传入，类型为 `list[dict[str, Any]] | None`，默认值为 `None`。
    返回结果说明：
        无返回值；主要通过副作用、状态更新、持久化写入或断言体现结果。
    """
    log_event(
        "query.final_answer",
        space_id=space_id,
        extra={
            "source": source,
            "answer_len": len(answer),
            "observation_count": len(observations or []),
        },
    )


def _note_brief(note: dict[str, Any], *, text_limit: int = 500) -> dict[str, Any]:
    """函数功能：`_note_brief` 负责处理 note brief，服务于本文件职责：问答主编排。
    传参：
        note: note 参数，由调用方传入，类型为 `dict[str, Any]`。
        text_limit: text limit 参数，由调用方传入，类型为 `int`，默认值为 `500`。
    返回结果说明：
        返回 `dict[str, Any]`，表示结构化结果、载荷或状态映射。
    """
    if settings.PREFERENCE_CARDS_ENABLED and note.get('space_id'):
        from memory.preference_cards import mask_note
        note = mask_note(note['space_id'], note)
    if settings.FACT_MEMORY_ENABLED and note.get("space_id"):
        from memory.fact_memory import mask_note
        note = mask_note(note["space_id"], note)
    return {
        "id": note.get("id"),
        "time": note.get("ts"),
        "title": note.get("title"),
        "type": note.get("type"),
        "tags": note.get("tags", []),
        "summary": note.get("summary"),
        "text": _clip(note.get("text"), text_limit),
        "related": note.get("related", []),
        "enrichment_status": note.get("enrichment_status", "ready"),
    }


def _safe_notes(space_id: str) -> list[dict[str, Any]]:
    """函数功能：`_safe_notes` 负责处理 safe notes，服务于本文件职责：问答主编排。
    传参：
        space_id: 业务空间标识，用于隔离不同会话或租户下的数据，类型为 `str`。
    返回结果说明：
        返回 `list[dict[str, Any]]`，表示按条件筛选、构造或查询得到的列表。
    """
    notes = [note for note in load_index(space_id) if is_note_queryable(note)]
    if settings.PREFERENCE_CARDS_ENABLED:
        from memory.preference_cards import mask_note
        notes = [mask_note(space_id, note) for note in notes]
    return notes


def _find_note(space_id: str, note_id: str) -> dict[str, Any] | None:
    """函数功能：`_find_note` 负责查找 note，服务于本文件职责：问答主编排。
    传参：
        space_id: 业务空间标识，用于隔离不同会话或租户下的数据，类型为 `str`。
        note_id: Note 标识，用于定位原始记录，类型为 `str`。
    返回结果说明：
        返回 `dict[str, Any] | None`，表示结构化结果、载荷或状态映射。
    """
    for note in _safe_notes(space_id):
        if note.get("id") == note_id:
            return note
    return None


@traced('按条件筛选笔记', 'retrieval')
def filter_notes(
    space_id: str,
    note_type: str | None = None,
    tags: list[str] | None = None,
    *,
    match_all_tags: bool = True,
    limit: int = 30,
) -> list[dict[str, Any]]:
    """函数功能：`filter_notes` 负责过滤 notes，服务于本文件职责：问答主编排。
    传参：
        space_id: 业务空间标识，用于隔离不同会话或租户下的数据，类型为 `str`。
        note_type: note type 参数，由调用方传入，类型为 `str | None`，默认值为 `None`。
        tags: tags 参数，由调用方传入，类型为 `list[str] | None`，默认值为 `None`。
        match_all_tags: match all tags 参数，由调用方传入，类型为 `bool`，默认值为 `True`。
        limit: 数量上限，用于限制返回、扫描或处理规模，类型为 `int`，默认值为 `30`。
    返回结果说明：
        返回 `list[dict[str, Any]]`，表示按条件筛选、构造或查询得到的列表。
    """
    limit = max(1, min(int(limit), 100))
    query_type = str(note_type or "").strip()
    query_tags = [normalize_tag(tag) for tag in (tags or []) if normalize_tag(tag)]

    if query_type:
        if not is_valid_type(query_type):
            return []
        query_type = normalize_type(query_type)

    if query_tags and not all(is_valid_tag(tag) for tag in query_tags):
        return []

    if STORAGE_BACKEND == "postgres":
        if query_tags:
            results = _postgres_query_notes_by_tags(
                space_id,
                query_tags,
                note_type=query_type or None,
                match_all_tags=match_all_tags,
                limit=limit,
            )
        elif query_type:
            results = _postgres_query_notes_by_type(space_id, query_type, limit=limit)
        else:
            results = _postgres_list_recent_notes(
                space_id,
                created_after=datetime(1970, 1, 1).astimezone(),
                limit=limit,
            )
        return [_note_brief(note) for note in results]

    results = []
    for note in _safe_notes(space_id):
        if query_type and note.get("type") != query_type:
            continue

        note_tags = set(note.get("tags", []))
        if query_tags:
            wanted = set(query_tags)
            if match_all_tags and not wanted.issubset(note_tags):
                continue
            if not match_all_tags and not wanted.intersection(note_tags):
                continue

        results.append(note)

    results.sort(key=lambda item: item.get("ts", ""), reverse=True)
    return [_note_brief(note) for note in results[:limit]]


@traced('按类型查询', 'retrieval')
def by_type(space_id: str, note_type: str, limit: int = 30) -> list[dict[str, Any]]:
    """函数功能：`by_type` 负责处理 by type，服务于本文件职责：问答主编排。
    传参：
        space_id: 业务空间标识，用于隔离不同会话或租户下的数据，类型为 `str`。
        note_type: note type 参数，由调用方传入，类型为 `str`。
        limit: 数量上限，用于限制返回、扫描或处理规模，类型为 `int`，默认值为 `30`。
    返回结果说明：
        返回 `list[dict[str, Any]]`，表示按条件筛选、构造或查询得到的列表。
    """
    return filter_notes(
        space_id,
        note_type=note_type,
        limit=limit,
    )


@traced('按标签查询', 'retrieval')
def by_tag(space_id: str, tag: str, limit: int = 10) -> list[dict[str, Any]]:
    """函数功能：`by_tag` 负责处理 by tag，服务于本文件职责：问答主编排。
    传参：
        space_id: 业务空间标识，用于隔离不同会话或租户下的数据，类型为 `str`。
        tag: tag 参数，由调用方传入，类型为 `str`。
        limit: 数量上限，用于限制返回、扫描或处理规模，类型为 `int`，默认值为 `10`。
    返回结果说明：
        返回 `list[dict[str, Any]]`，表示按条件筛选、构造或查询得到的列表。
    """
    return filter_notes(
        space_id,
        tags=[tag],
        match_all_tags=True,
        limit=limit,
    )


def semantic_search(
    space_id: str,
    query: str,
    top_k: int = QUERY_TOP_K,
    min_score: float = DEFAULT_QUERY_MIN_SCORE,
) -> list[dict[str, Any]]:
    """函数功能：`semantic_search` 负责搜索 semantic，服务于本文件职责：问答主编排。
    传参：
        space_id: 业务空间标识，用于隔离不同会话或租户下的数据，类型为 `str`。
        query: 检索或查询文本，类型为 `str`。
        top_k: top k 参数，由调用方传入，类型为 `int`，默认值为 `QUERY_TOP_K`。
        min_score: min score 参数，由调用方传入，类型为 `float`，默认值为 `DEFAULT_QUERY_MIN_SCORE`。
    返回结果说明：
        返回 `list[dict[str, Any]]`，表示按条件筛选、构造或查询得到的列表。
    """
    query = query.strip()
    if not query:
        return []

    top_k = max(1, min(int(top_k), 10))
    min_score = float(min_score)
    if STORAGE_BACKEND == "postgres" and settings.NOTE_HYBRID_RETRIEVAL_ENABLED:
        # Note 向量回填期间，稠密召回是可选路径；embedding provider 不可用或 Note 尚无向量时，混合检索仍会返回精确/稀疏证据。
        embedding = None
        if settings.NOTE_HYBRID_VECTOR_ENABLED:
            try:
                embedding = embed_text(query)
            except Exception:
                embedding = None
        return [
            _note_brief(note)
            | {
                "score": note.get("score", 0.0),
                "retrieval_channels": note.get("retrieval_channels", []),
            }
            for note in _postgres_hybrid_search_notes(
                space_id,
                query,
                query_embedding=embedding,
                limit=top_k,
            )
        ]
    embedding = embed_text(query)
    results = search_related(
        space_id,
        embedding,
        top_k=top_k,
        min_score=min_score,
    )

    rows = [
        {
            "id": result.note_id,
            "message_id": result.message_id,
            "score": round(result.score, 4),
            "title": result.metadata.get("title"),
            "type": result.metadata.get("type"),
            "tags": result.metadata.get("tags", []),
            "summary": result.metadata.get("summary"),
            "time": result.metadata.get("ts"),
            "text": result.text,
        }
        for result in results
    ]
    if settings.PREFERENCE_CARDS_ENABLED:
        from memory.preference_cards import mask_note
        rows = [mask_note(space_id, row) for row in rows]
    return [{**row, 'text': _clip(row['text'])} for row in rows]


_QUERY_FILLERS = (
    "请问",
    "帮我",
    "告诉我",
    "查一下",
    "看一下",
    "什么",
    "哪个",
    "哪些",
    "是否",
    "有没有",
    "相关内容",
    "相关记录",
    "刚才",
    "上次",
)


def _lexical_terms(text: str) -> set[str]:
    """函数功能：`_lexical_terms` 负责处理 lexical terms，服务于本文件职责：问答主编排。
    传参：
        text: 输入文本内容，类型为 `str`。
    返回结果说明：
        返回 `set[str]` 类型结果；具体字段和语义由调用方按该对象约定使用。
    """
    value = str(text or "").casefold()
    for filler in _QUERY_FILLERS:
        value = value.replace(filler, "")
    latin = set(re.findall(r"[a-z0-9][a-z0-9+#._-]*", value))
    cjk_runs = re.findall(r"[\u3400-\u9fff]+", value)
    terms = set(latin)
    for run in cjk_runs:
        if len(run) == 1:
            terms.add(run)
        else:
            terms.update(run[index : index + 2] for index in range(len(run) - 1))
    return {term for term in terms if term}


def provisional_search(space_id: str, query: str, limit: int = 5) -> list[dict[str, Any]]:
    """函数功能：`provisional_search` 负责搜索 provisional，服务于本文件职责：问答主编排。
    传参：
        space_id: 业务空间标识，用于隔离不同会话或租户下的数据，类型为 `str`。
        query: 检索或查询文本，类型为 `str`。
        limit: 数量上限，用于限制返回、扫描或处理规模，类型为 `int`，默认值为 `5`。
    返回结果说明：
        返回 `list[dict[str, Any]]`，表示按条件筛选、构造或查询得到的列表。
    """
    query_terms = _lexical_terms(query)
    if not query_terms:
        return []

    candidates = (
        _postgres_list_provisional_notes(space_id, limit=max(100, min(int(limit) * 20, 500)))
        if STORAGE_BACKEND == "postgres"
        else _safe_notes(space_id)
    )
    scored: list[tuple[float, dict[str, Any]]] = []
    for note in candidates:
        status = str(note.get("enrichment_status") or "ready")
        if status not in {"provisional", "enriching", "failed"}:
            continue
        note_terms = _lexical_terms(
            " ".join(
                (
                    str(note.get("title") or ""),
                    str(note.get("summary") or ""),
                    str(note.get("text") or ""),
                )
            )
        )
        overlap = len(query_terms & note_terms) / max(1, len(query_terms))
        if overlap < 0.34:
            continue
        scored.append((overlap, note))

    scored.sort(key=lambda item: (item[0], str(item[1].get("ts") or "")), reverse=True)
    return [{**_note_brief(note), "score": round(score, 4), "provisional": True} for score, note in scored[: max(1, min(int(limit), 10))]]


def memory_note_fallback(
    space_id: str,
    query: str,
    *,
    limit: int = QUERY_TOP_K,
    min_score: float = DEFAULT_QUERY_MIN_SCORE,
) -> list[dict[str, Any]]:
    """函数功能：`memory_note_fallback` 负责处理 memory note fallback，服务于本文件职责：问答主编排。
    传参：
        space_id: 业务空间标识，用于隔离不同会话或租户下的数据，类型为 `str`。
        query: 检索或查询文本，类型为 `str`。
        limit: 数量上限，用于限制返回、扫描或处理规模，类型为 `int`，默认值为 `QUERY_TOP_K`。
        min_score: min score 参数，由调用方传入，类型为 `float`，默认值为 `DEFAULT_QUERY_MIN_SCORE`。
    返回结果说明：
        返回 `list[dict[str, Any]]`，表示按条件筛选、构造或查询得到的列表。
    """
    if STORAGE_BACKEND == "postgres":
        if settings.NOTE_HYBRID_RETRIEVAL_ENABLED:
            return semantic_search(space_id, query, top_k=limit, min_score=min_score)
        return [_note_brief(note) for note in _postgres_search_notes_memory_fallback(space_id, query, limit=limit)]
    return semantic_search(space_id, query, top_k=limit, min_score=min_score)


def get_note(space_id: str, note_id: str) -> dict[str, Any]:
    """函数功能：`get_note` 负责获取 note，服务于本文件职责：问答主编排。
    传参：
        space_id: 业务空间标识，用于隔离不同会话或租户下的数据，类型为 `str`。
        note_id: Note 标识，用于定位原始记录，类型为 `str`。
    返回结果说明：
        返回 `dict[str, Any]`，表示结构化结果、载荷或状态映射。
    """
    note = _postgres_find_note(space_id, note_id) if STORAGE_BACKEND == "postgres" else _find_note(space_id, note_id)
    if note is not None and not is_note_queryable(note):
        note = None
    if note is None:
        return {"error": f"note not found: {note_id}"}
    return _note_brief(note, text_limit=1200)


def list_recent(space_id: str, days: int = 7, limit: int = 10) -> list[dict[str, Any]]:
    """函数功能：`list_recent` 负责列出 recent，服务于本文件职责：问答主编排。
    传参：
        space_id: 业务空间标识，用于隔离不同会话或租户下的数据，类型为 `str`。
        days: days 参数，由调用方传入，类型为 `int`，默认值为 `7`。
        limit: 数量上限，用于限制返回、扫描或处理规模，类型为 `int`，默认值为 `10`。
    返回结果说明：
        返回 `list[dict[str, Any]]`，表示按条件筛选、构造或查询得到的列表。
    """
    days = max(1, min(int(days), 365))
    limit = max(1, min(int(limit), 30))

    now = datetime.now().astimezone()
    cutoff = now - timedelta(days=days)

    if STORAGE_BACKEND == "postgres":
        return [_note_brief(note) for note in _postgres_list_recent_notes(space_id, created_after=cutoff, limit=limit)]

    notes = []
    for note in _safe_notes(space_id):
        ts = _parse_ts(note.get("ts"))
        if ts is not None and ts >= cutoff:
            notes.append(note)

    notes.sort(key=lambda item: item.get("ts", ""), reverse=True)
    return [_note_brief(note) for note in notes[:limit]]


def follow_links(space_id: str, note_id: str, limit: int = 5) -> dict[str, Any]:
    """函数功能：`follow_links` 负责处理 follow links，服务于本文件职责：问答主编排。
    传参：
        space_id: 业务空间标识，用于隔离不同会话或租户下的数据，类型为 `str`。
        note_id: Note 标识，用于定位原始记录，类型为 `str`。
        limit: 数量上限，用于限制返回、扫描或处理规模，类型为 `int`，默认值为 `5`。
    返回结果说明：
        返回 `dict[str, Any]`，表示结构化结果、载荷或状态映射。
    """
    limit = max(1, min(int(limit), 20))
    if STORAGE_BACKEND == "postgres":
        relations = _postgres_get_note_relations(space_id, note_id, limit=limit)
        if relations is None or relations.get("source") is None:
            return {"error": f"note not found: {note_id}"}
        source = _note_brief(relations["source"])
        outbound = [_note_brief(note) for note in relations["outbound"]]
        inbound = [_note_brief(note) for note in relations["inbound"]]
        return {
            "source": source,
            "outbound_related": outbound,
            "inbound_related": inbound,
            "related": outbound + inbound,
        }
    notes = _safe_notes(space_id)
    note = next((item for item in notes if item.get("id") == note_id), None)
    if note is None:
        return {"error": f"note not found: {note_id}"}

    notes_by_id = {item.get("id"): item for item in notes if item.get("id")}

    outbound = []
    for related_id in note.get("related", [])[:limit]:
        related_note = notes_by_id.get(related_id)
        if related_note is not None:
            outbound.append(_note_brief(related_note))

    inbound = []
    for item in notes:
        if item.get("id") == note_id:
            continue
        if note_id in item.get("related", []):
            inbound.append(_note_brief(item))
        if len(inbound) >= limit:
            break

    return {
        "source": _note_brief(note),
        "outbound_related": outbound,
        "inbound_related": inbound,
        "related": outbound + inbound,
    }


def related_notes(
    space_id: str,
    query: str,
    top_k: int = 3,
    min_score: float = DEFAULT_QUERY_MIN_SCORE,
    limit: int = 5,
) -> dict[str, Any]:
    """函数功能：`related_notes` 负责处理 related notes，服务于本文件职责：问答主编排。
    传参：
        space_id: 业务空间标识，用于隔离不同会话或租户下的数据，类型为 `str`。
        query: 检索或查询文本，类型为 `str`。
        top_k: top k 参数，由调用方传入，类型为 `int`，默认值为 `3`。
        min_score: min score 参数，由调用方传入，类型为 `float`，默认值为 `DEFAULT_QUERY_MIN_SCORE`。
        limit: 数量上限，用于限制返回、扫描或处理规模，类型为 `int`，默认值为 `5`。
    返回结果说明：
        返回 `dict[str, Any]`，表示结构化结果、载荷或状态映射。
    """
    candidates = semantic_search(
        space_id,
        query,
        top_k=top_k,
        min_score=min_score,
    )
    if not candidates:
        return {
            "query": query,
            "candidates": [],
            "related_groups": [],
        }

    related_groups = []
    for candidate in candidates:
        note_id = candidate.get("id")
        if not note_id:
            continue
        related_groups.append(follow_links(space_id, str(note_id), limit=limit))

    return {
        "query": query,
        "candidates": candidates,
        "related_groups": related_groups,
    }


def _memory_access_context(value: Any = None, *, requester: str | None = None) -> dict[str, Any] | None:
    if value is None and requester is None:
        return None
    if isinstance(value, AccessContext):
        return {
            "requester": value.requester,
            "owner_id": value.owner_id,
            "allow_sensitive": value.allow_sensitive,
            "allow_restricted": value.allow_restricted,
        }
    if isinstance(value, dict):
        data = dict(value)
        data.setdefault("requester", requester or "owner")
        data.setdefault("owner_id", "owner")
    else:
        data = {"requester": requester or "owner", "owner_id": requester or "owner"}
    return data


def _memory_search_compat(space_id: str, query: str, **kwargs: Any) -> list[dict[str, Any]]:
    try:
        return memory_search(space_id, query, **kwargs)
    except TypeError as exc:
        if "access_context" not in str(exc):
            raise
        kwargs.pop("access_context", None)
        return memory_search(space_id, query, **kwargs)


def _time_value(value: Any) -> str:
    parsed = _parse_ts(value if isinstance(value, str) else str(value or ""))
    return parsed.isoformat() if parsed is not None else ""


def _business_time_value(item: dict[str, Any]) -> str:
    return next((value for value in _business_time_sort_key(item) if value), "")


def _business_time_sort_key(item: dict[str, Any]) -> tuple[str, ...]:
    """Return business-time fields in priority order for stable comparisons."""
    scope = item.get("scope") if isinstance(item.get("scope"), dict) else {}
    event_candidates = (
        item.get("event_time"),
        item.get("event_at"),
        item.get("business_time"),
        scope.get("event_time"),
        scope.get("event_at"),
    )
    valid_candidates = (item.get("valid_from"), scope.get("valid_from"))
    content_date = re.search(r"20\d{2}-\d{1,2}-\d{1,2}", str(item.get("content") or ""))
    sources = item.get("sources") if isinstance(item.get("sources"), list) else []
    source_event_candidates: list[Any] = []
    source_observed_candidates: list[Any] = []
    for source in sources:
        if isinstance(source, dict):
            source_event_candidates.append(source.get("event_time"))
            source_observed_candidates.append(source.get("observed_at"))

    def latest(values: tuple[Any, ...] | list[Any]) -> str:
        return max((_time_value(value) for value in values if _time_value(value)), default="")

    # A tie in a higher-priority field must be resolved by the next field. For
    # example, equal ingestion valid_from values must not hide different event
    # dates stated in the episodic content.
    return (
        latest(event_candidates),
        latest(valid_candidates),
        _time_value(content_date.group(0)) if content_date else "",
        latest(source_event_candidates),
        latest(source_observed_candidates),
        _time_value(item.get("updated_at")),
        _time_value(item.get("created_at")),
    )


def _item_completeness_score(item: dict[str, Any]) -> int:
    score = 0
    if str(item.get("memory_type") or ""):
        score += 1
    if str(item.get("canonical_topic") or item.get("memory_key") or item.get("object_value") or ""):
        score += 1
    if str(item.get("task_status") or item.get("status") or ""):
        score += 1
    if str(item.get("current_value") or ""):
        score += 2
    if str(item.get("content") or ""):
        score += 1
    if item.get("sources"):
        score += 1
    if item.get("versions"):
        score += 1
    return score


def _item_business_score(item: dict[str, Any]) -> tuple[Any, ...]:
    content = str(item.get("content") or "")
    current_value = str(item.get("current_value") or "")
    task_status = str(item.get("task_status") or "")
    scope = item.get("scope") if isinstance(item.get("scope"), dict) else {}
    canonical_topic = str(
        scope.get("canonical_topic")
        or item.get("canonical_topic")
        or item.get("memory_key")
        or item.get("object_value")
        or item.get("content")
        or ""
    )
    source_count = len(item.get("sources") or [])
    source_text = " ".join(
        str(source.get("evidence_text") or source.get("content") or "")
        for source in (item.get("sources") or [])
        if isinstance(source, dict)
    )
    status_signal_text = " ".join((content, source_text, current_value, str(item.get("object_value") or "")))
    structured_status_signal = bool(
        re.search(
            r"(?:[:：=]|当前(?:状态)?(?:是|为)?|现在(?:状态)?(?:是|为)?)\s*"
            r"(todo|blocked|done|canceled|cancelled|pending_review|pending)\b",
            status_signal_text,
            flags=re.IGNORECASE,
        )
    )
    state_matches_record = bool(task_status) and str(item.get("object_value") or current_value or "").casefold() == task_status.casefold()
    current_signal = 1 if current_value or structured_status_signal or state_matches_record else 0
    explicit_current_signal = (
        1
        if any(marker in content for marker in ("当前", "现在"))
        or any(marker in source_text for marker in ("当前", "现在", "是todo", "是blocked", "是done"))
        or current_value
        or structured_status_signal
        or state_matches_record
        else 0
    )
    irrelevant_penalty = 1 if any(marker in source_text for marker in ("无关信息", "无关")) or "无关" in content else 0
    duplicate_signal = (
        1 if canonical_topic and ((content and canonical_topic in content) or (source_text and canonical_topic in source_text)) else 0
    )
    completeness = _item_completeness_score(item)
    business_time = _business_time_value(item)
    return (
        current_signal,
        explicit_current_signal,
        completeness,
        source_count,
        1 - irrelevant_penalty,
        duplicate_signal,
        {
            "todo": 5,
            "blocked": 4,
            "done": 3,
            "canceled": 2,
            "cancelled": 2,
            "pending_review": 1,
            "pending": 1,
            "active": 0,
        }.get(task_status, 0),
        business_time,
        str(item.get("updated_at") or ""),
    )


def _item_identity_key(item: dict[str, Any]) -> str:
    scope = item.get("scope") if isinstance(item.get("scope"), dict) else {}
    return str(
        scope.get("canonical_topic")
        or item.get("canonical_topic")
        or item.get("memory_key")
        or item.get("object_value")
        or item.get("id")
        or item.get("content")
        or ""
    )


def _sorted_business_items(items: list[dict[str, Any]], *, limit: int) -> list[dict[str, Any]]:
    best_by_key: dict[str, dict[str, Any]] = {}
    best_score_by_key: dict[str, tuple[Any, ...]] = {}
    for item in items:
        if not isinstance(item, dict):
            continue
        key = _item_identity_key(item)
        score = _item_business_score(item)
        if key not in best_by_key or score > best_score_by_key[key]:
            best_by_key[key] = item
            best_score_by_key[key] = score
    # Stable tie-breaker is id ascending; all business fields above remain
    # descending, so repository return order never changes a list answer.
    ordered = sorted(best_by_key.values(), key=lambda item: str(item.get("id") or ""))
    ordered.sort(key=_item_business_score, reverse=True)
    return ordered[: max(1, min(int(limit), 100))]


def memory_history(
    space_id: str, query: str, *, limit: int = 10, memory_type: str | None = None, min_score: float = DEFAULT_MEMORY_MIN_SCORE, access_context: Any = None
) -> list[dict[str, Any]]:
    # Use the existing search -> get_memory API pair so this helper works
    # against both SQLite and PostgreSQL repository implementations without a
    # separate timeline-only contract.
    query_terms = _lexical_terms(query)
    hits = _memory_search_compat(space_id, query, memory_type=memory_type, min_score=min_score, limit=limit, access_context=access_context)
    from core.lifecycle import event
    for hit in hits:
        hit["_history_relevant"] = (float(hit.get("lexical_score") or 0) > 0 or float(hit.get("semantic_score") or 0) >= .4) if "lexical_score" in hit or "semantic_score" in hit else float(hit.get("score") or 0) >= min_score
        event("history_relevance_checked", output={key: hit.get(key) for key in ("id", "score", "lexical_score", "semantic_score", "_history_relevant")})
    hits = [hit for hit in hits if hit["_history_relevant"]]
    fact_history = []
    if settings.FACT_MEMORY_ENABLED:
        fact_history = [{**hit, "history": True, "fact_history": True}
                        for hit in hits if str(hit.get("id", "")).startswith(("fact_", "fm_"))]
    timelines: list[dict[str, Any]] = []
    history_decisions = []
    preference_history = []
    for hit in hits:
        memory_id = str(hit.get("memory_id") or hit.get("id") or "")
        if not memory_id:
            continue
        hit_terms = _lexical_terms(
            " ".join(str(hit.get(key) or "") for key in ("content", "subject", "predicate", "object_value", "memory_key"))
        )
        overlap = len(query_terms & hit_terms) / max(1, len(query_terms))
        record = get_memory(memory_id)
        if record is None or str(record.space_id) != str(space_id):
            continue
        if access_context is not None:
            from memory.access import memory_access_allowed

            if not memory_access_allowed(record, access_context):
                continue
        if record.memory_key_version == "preference-card-v1":
            card = record.scope["preference_card"]
            for detail in card["details"]:
                if detail["status"] not in {"active", "history"}:
                    continue
                sources = detail.get("sources", [])
                times = sorted(source["message_time"] for source in sources if source.get("message_time"))
                preference_history.append({
                    **detail, "id": detail["id"], "memory_id": record.id,
                    "memory_type": "preference", "history": True,
                    "subject": card.get("subject"), "preference_object": card.get("preference_object"),
                    "content": "；".join(str(detail.get(key) or "") for key in ("condition", "description", "attitude")),
                    "message_time": times[0] if times else None,
                    "source_note_ids": list(dict.fromkeys(source["note_id"] for source in sources if source.get("note_id"))),
                    "sources": sources,
                })
            continue
        history_decisions.append({"id": memory_id, "content": hit.get("content"), "overlap": overlap,
                                  "score": float(hit.get("score") or 0.0), "threshold": 0.12,
                                  "accepted": not query_terms or overlap >= 0.12,
                                  "reason": "词法重合度通过" if not query_terms or overlap >= 0.12 else "词法重合度低于 0.12"})
        if query_terms and overlap < 0.12:
            continue
        timeline = record.to_dict()
        timeline["_query_overlap"] = overlap
        timeline["_search_score"] = float(hit.get("score") or 0.0)
        timelines.append(timeline)
    timelines.sort(
        key=lambda timeline: (
            float(timeline.get("_search_score") or 0.0),
            len(timeline.get("versions") or []),
            float(timeline.get("_query_overlap") or 0.0),
            str(timeline.get("updated_at") or ""),
        ),
        reverse=True,
    )
    selected_ids = {timeline["id"] for timeline in timelines[:1]}
    for decision in history_decisions:
        if decision["accepted"]:
            decision["accepted"] = decision["id"] in selected_ids
            decision["reason"] = "按检索分数、版本数、词法重合度、更新时间排序，选中首条" if decision["accepted"] else "通过门槛但排序未进入首条；不代表模型判断无关"
    event("history_candidates_selected", inputs={"query": query}, output={"decisions": history_decisions,
          "input_count": len(history_decisions), "output_count": len(selected_ids),
          "method": "固定规则筛选及排序，只展开排名首条普通记忆的版本链"})
    if timelines:
        timelines = timelines[:1]
    rows: list[dict[str, Any]] = []
    for timeline in timelines:
        for version in timeline.get("versions") or []:
            item = dict(version)
            item["id"] = item.get("id") or f"{timeline.get('id')}:v{item.get('version')}"
            item["memory_id"] = timeline.get("id")
            item["memory_type"] = timeline.get("memory_type")
            item["memory_key"] = timeline.get("memory_key")
            item["history"] = True
            item["sources"] = timeline.get("sources") or []
            rows.append(item)
    event("history_versions_expanded", output={"memory_ids": sorted(selected_ids), "records": rows,
          "input_count": len(timelines), "output_count": len(rows), "returned_count": min(limit, len(preference_history) + len(fact_history) + len(rows)),
          "method": "读取选中记忆的历史版本；展开结果还需经过后续过滤", "limit": limit})
    preference_history.sort(key=lambda row: (row.get("message_time") or "", row["id"]))
    return (preference_history + fact_history + rows)[:limit]


def list_tasks(
    space_id: str, *, limit: int = 30, access_context: Any = None, status: str | None = None, query: str = ""
) -> list[dict[str, Any]]:
    if settings.TASK_CARDS_ENABLED:
        from memory import task_cards, task_commands
        owner = str((access_context or {}).get("requester") or "owner") if isinstance(access_context, dict) else str(getattr(access_context, "requester", None) or "owner")
        records = [record for record in task_cards.records(space_id, owner)
                   if task_commands._allowed(record, space_id, owner, access_context)
                   and (status is None or record.task_status == status)]
        return [record.to_dict() for record in sorted(records, key=lambda record: (record.created_at, record.id))]
    fetch_limit = max(max(1, min(int(limit), 100)) * 4, 30)
    records = list_memories(space_id, status="active", memory_type="task", limit=fetch_limit)
    if access_context is not None:
        from memory.access import memory_access_allowed

        records = [record for record in records if memory_access_allowed(record, access_context)]
    items = [record.to_dict() for record in records]
    if status:
        items = [item for item in items if str(item.get("task_status") or "") == status]
    # `query` is retained as an explicit contract field for future topic/time
    # constraints; sorting itself only uses the returned business fields.
    del query
    return _sorted_business_items(items, limit=limit)


def list_recent_episodes(space_id: str, *, limit: int = 10, access_context: Any = None) -> list[dict[str, Any]]:
    fetch_limit = max(max(1, min(int(limit), 100)) * 4, 30)
    records = list_memories(space_id, status="active", memory_type="episodic", limit=fetch_limit)
    if access_context is not None:
        ctx = AccessContext.from_value(access_context)
        records = [
            record
            for record in records
            if not record.scope.get("sensitivity")
            or ctx.allow_sensitive
            or str(ctx.requester or "owner") == str(record.scope.get("owner_id") or ctx.owner_id or "owner")
        ]
    items = [record.to_dict() for record in records]
    if settings.FACT_MEMORY_ENABLED:
        from memory.fact_memory import recent_episodes
        items = recent_episodes(space_id, limit=limit, access_context=access_context) + items
    items.sort(key=lambda item: str(item.get("id") or ""))
    items.sort(
        key=lambda item: (
            _business_time_sort_key(item),
            _item_completeness_score(item),
            str(item.get("updated_at") or ""),
        ),
        reverse=True,
    )
    return items[: max(1, min(int(limit), 100))]


def profile_summary(space_id: str, query: str, *, limit: int = 20, access_context: Any = None) -> dict[str, Any]:
    slots: dict[str, list[dict[str, Any]]] = {}
    for memory_type in ("preference", "task", "semantic", "episodic"):
        hits = _memory_search_compat(
            space_id, query, memory_type=memory_type, min_score=0.0, limit=max(1, min(int(limit), 10)), access_context=access_context
        )
        if hits:
            slots[memory_type] = _sorted_business_items(hits, limit=limit)
    return {"query": query, "slots": slots, "source": "structured_profile_summary"}


_MEMORY_TOOL_TYPE_ALIASES = {
    "preference": "preference",
    "偏好": "preference",
    "semantic": "semantic",
    "语义": "semantic",
    "事实": "semantic",
    "fact": "semantic",
    "episodic": "episodic",
    "episode": "episodic",
    "event": "episodic",
    "情景": "episodic",
    "事件": "episodic",
    "task": "task",
    "任务": "task",
}


def _coerce_memory_types(value: Any) -> list[str]:
    if value is None:
        return []
    raw_values = value if isinstance(value, list) else re.split(r"[,，|/\s]+", str(value))
    normalized: list[str] = []
    for item in raw_values:
        memory_type = _MEMORY_TOOL_TYPE_ALIASES.get(str(item or "").strip().casefold())
        if memory_type and memory_type not in normalized:
            normalized.append(memory_type)
    return normalized


_NOTE_TOOL_TYPE_ALIASES = {
    "task": "任务",
    "todo": "任务",
    "learning": "学习",
    "study": "学习",
    "idea": "灵感",
    "inspiration": "灵感",
    "reference": "资料",
    "material": "资料",
    "life": "生活",
    "lifestyle": "生活",
    "emotion": "情绪",
    "mood": "情绪",
}


def search_notes(
    space_id: str,
    query: str = "",
    *,
    note_type: str | None = None,
    tags: list[str] | None = None,
    days: int | None = None,
    match_all_tags: bool = True,
    limit: int = 10,
    min_score: float = DEFAULT_QUERY_MIN_SCORE,
) -> list[dict[str, Any]]:
    """Unified public Note tool; retrieval algorithms remain backend details."""
    bounded_limit = max(1, min(int(limit), 30))
    query_text = str(query or "").strip()
    raw_query_type = str(note_type or "").strip()
    query_type = _NOTE_TOOL_TYPE_ALIASES.get(raw_query_type.casefold(), raw_query_type)
    query_tags = [normalize_tag(tag) for tag in (tags or []) if normalize_tag(tag)]
    if query_type and not is_valid_type(query_type):
        return []
    normalized_type = normalize_type(query_type) if query_type else ""
    if query_tags and not all(is_valid_tag(tag) for tag in query_tags):
        return []

    bounded_days: int | None = None
    if days is not None:
        try:
            bounded_days = max(1, min(int(days), 365))
        except (TypeError, ValueError):
            bounded_days = None

    fetch_limit = max(bounded_limit, min(100, bounded_limit * 4))
    if query_text:
        semantic_limit = min(fetch_limit, 10) if normalized_type or query_tags or bounded_days is not None else bounded_limit
        rows = semantic_search(
            space_id,
            query_text,
            top_k=semantic_limit,
            min_score=min_score,
        )
    elif normalized_type or query_tags:
        rows = filter_notes(
            space_id,
            note_type=normalized_type or None,
            tags=query_tags,
            match_all_tags=match_all_tags,
            limit=fetch_limit,
        )
    elif bounded_days is not None:
        rows = list_recent(space_id, days=bounded_days, limit=bounded_limit)
    else:
        rows = filter_notes(space_id, limit=bounded_limit)

    if normalized_type:
        rows = [row for row in rows if normalize_type(str(row.get("type") or "")) == normalized_type]
    if query_tags:
        wanted = set(query_tags)
        filtered: list[dict[str, Any]] = []
        for row in rows:
            note_tags = {normalize_tag(tag) for tag in row.get("tags") or [] if normalize_tag(tag)}
            if match_all_tags and wanted.issubset(note_tags):
                filtered.append(row)
            elif not match_all_tags and wanted.intersection(note_tags):
                filtered.append(row)
        rows = filtered
    if bounded_days is not None:
        cutoff = datetime.now().astimezone() - timedelta(days=bounded_days)
        rows = [
            row for row in rows if (timestamp := _parse_ts(str(row.get("time") or row.get("ts") or ""))) is not None and timestamp >= cutoff
        ]
    return rows[:bounded_limit]


def get_related_notes(space_id: str, note_id: str, *, limit: int = 5) -> dict[str, Any]:
    """Business-facing alias for the legacy graph traversal helper."""
    return follow_links(space_id, note_id, limit=limit)


def _merge_ranked_memory_rows(groups: list[list[dict[str, Any]]], *, limit: int) -> list[dict[str, Any]]:
    merged: dict[str, dict[str, Any]] = {}
    for group in groups:
        for row in group:
            row_id = str(row.get("id") or row.get("memory_id") or "")
            if not row_id:
                continue
            previous = merged.get(row_id)
            if previous is None or float(row.get("score") or 0.0) > float(previous.get("score") or 0.0):
                merged[row_id] = dict(row)
    return sorted(
        merged.values(),
        key=lambda row: (
            float(row.get("score") or 0.0),
            str(row.get("updated_at") or row.get("created_at") or ""),
            str(row.get("id") or row.get("memory_id") or ""),
        ),
        reverse=True,
    )[:limit]


def search_memories(
    space_id: str,
    query: str,
    *,
    memory_types: list[str] | str | None = None,
    time_scope: str = "current",
    limit: int = 8,
    min_score: float = DEFAULT_MEMORY_MIN_SCORE,
    access_context: Any = None,
) -> list[dict[str, Any]]:
    """Search non-task long-term memories with explicit type and time semantics."""
    bounded_limit = max(1, min(int(limit), 20))
    query_text = str(query or "").strip()
    requested_types = _coerce_memory_types(memory_types)
    scope = str(time_scope or "current").strip().casefold()
    if scope in {"timeline", "历史", "过程"}:
        scope = "history"
    elif scope in {"全部", "所有"}:
        scope = "all"
    elif scope not in {"current", "history", "all"}:
        scope = "current"

    if requested_types == ["task"]:
        return search_tasks(
            space_id,
            query_text,
            view="timeline" if scope == "history" else "current",
            limit=bounded_limit,
            min_score=min_score,
            access_context=access_context,
        )

    allowed_types = [memory_type for memory_type in requested_types if memory_type != "task"]
    current_rows: list[dict[str, Any]] = []
    if scope in {"current", "all"}:
        if allowed_types:
            groups = [
                _memory_search_compat(
                    space_id,
                    query_text,
                    memory_type=memory_type,
                    min_score=min_score,
                    limit=bounded_limit,
                    access_context=access_context,
                )
                for memory_type in allowed_types
            ]
            current_rows = _merge_ranked_memory_rows(groups, limit=bounded_limit)
        else:
            current_rows = [
                row
                for row in _memory_search_compat(
                    space_id,
                    query_text,
                    min_score=min_score,
                    limit=min(50, bounded_limit * 3),
                    access_context=access_context,
                )
                if str(row.get("memory_type") or "") != "task"
            ][:bounded_limit]

    history_rows: list[dict[str, Any]] = []
    if scope in {"history", "all"}:
        if allowed_types:
            for memory_type in allowed_types:
                history_rows = _merge_evidence(
                    history_rows,
                    memory_history(
                        space_id,
                        query_text,
                        limit=bounded_limit,
                        memory_type=memory_type,
                        min_score=min_score,
                        access_context=access_context,
                    ),
                )
        else:
            history_rows = [
                row
                for row in memory_history(
                    space_id,
                    query_text,
                    limit=bounded_limit,
                    min_score=min_score,
                    access_context=access_context,
                )
                if str(row.get("memory_type") or "") != "task"
            ]

    if scope == "history":
        return history_rows[:bounded_limit]
    if scope == "all":
        return _merge_evidence(current_rows, history_rows)[:bounded_limit]
    return current_rows[:bounded_limit]


def search_tasks(
    space_id: str,
    query: str = "",
    *,
    view: str = "current",
    status: str | None = None,
    limit: int = 8,
    min_score: float = DEFAULT_MEMORY_MIN_SCORE,
    access_context: Any = None,
) -> list[dict[str, Any]]:
    """Search current Task state or its timeline without status-value shortcuts."""
    bounded_limit = max(1, min(int(limit), 30))
    query_text = str(query or "").strip()
    normalized_view = str(view or "current").strip().casefold()
    if normalized_view in {"history", "历史", "过程"}:
        normalized_view = "timeline"
    elif normalized_view in {"all", "全部", "所有"}:
        normalized_view = "all"
    elif normalized_view not in {"current", "timeline", "all"}:
        normalized_view = "current"
    normalized_status = str(status or "").strip().casefold()
    if normalized_status not in {"todo", "done"}:
        normalized_status = ""

    current_rows: list[dict[str, Any]] = []
    if normalized_view in {"current", "all"}:
        if query_text:
            current_rows = task_status_search(
                space_id,
                query_text,
                min_score=min_score,
                limit=bounded_limit,
                access_context=access_context,
            )
        else:
            current_rows = list_tasks(
                space_id,
                limit=bounded_limit,
                status=normalized_status or None,
                access_context=access_context,
            )
        if normalized_status:
            current_rows = [
                row
                for row in current_rows
                if str(row.get("memory_type") or "") != "task" or str(row.get("task_status") or "").casefold() == normalized_status
            ]

    history_rows: list[dict[str, Any]] = []
    if normalized_view in {"timeline", "all"} and query_text:
        history_rows = [
            row
            for row in memory_history(
                space_id,
                query_text,
                limit=bounded_limit,
                memory_type="task",
                min_score=min_score,
                access_context=access_context,
            )
            if str(row.get("memory_type") or "") == "task"
        ]

    if normalized_view == "timeline":
        return history_rows[:bounded_limit]
    if normalized_view == "all":
        return _merge_evidence(current_rows, history_rows)[:bounded_limit]
    return current_rows[:bounded_limit]


@traced('工具调用与观察', 'tool')
def _execute_tool(space_id: str, action: str, args: dict[str, Any], *, access_context: Any = None) -> Any:
    """函数功能：`_execute_tool` 负责执行 tool，服务于本文件职责：问答主编排。
    传参：
        space_id: 业务空间标识，用于隔离不同会话或租户下的数据，类型为 `str`。
        action: action 参数，由调用方传入，类型为 `str`。
        args: args 参数，由调用方传入，类型为 `dict[str, Any]`。
    返回结果说明：
        返回 `Any` 类型结果；具体字段和语义由调用方按该对象约定使用。
    """
    if action in {"semantic_search", "search_notes", "memory_note_fallback"} and args.get("date_range"):
        from agent.query_dates import dated_notes
        return dated_notes(space_id, args["date_range"], access_context)
    if action == "search_notes":
        return search_notes(
            space_id,
            str(args.get("query", "")),
            note_type=args.get("type", args.get("note_type")),
            tags=_coerce_tags(args.get("tags")),
            days=args.get("days"),
            match_all_tags=_coerce_bool(args.get("match_all_tags"), True),
            limit=args.get("limit", args.get("top_k", QUERY_TOP_K)),
            min_score=args.get("min_score", DEFAULT_QUERY_MIN_SCORE),
        )
    if action == "get_related_notes":
        return get_related_notes(
            space_id,
            str(args.get("note_id", "")),
            limit=args.get("limit", 5),
        )
    if action == "search_memories":
        return search_memories(
            space_id,
            str(args.get("query", "")),
            memory_types=args.get("memory_types", args.get("memory_type")),
            time_scope=str(args.get("time_scope") or "current"),
            min_score=args.get("min_score", DEFAULT_MEMORY_MIN_SCORE),
            limit=args.get("limit", 8),
            access_context=access_context,
        )
    if action == "search_tasks":
        return search_tasks(
            space_id,
            str(args.get("query", "")),
            view=str(args.get("view") or "current"),
            status=args.get("status"),
            min_score=args.get("min_score", DEFAULT_MEMORY_MIN_SCORE),
            limit=args.get("limit", 8),
            access_context=access_context,
        )
    if action == "by_type":
        return by_type(
            space_id,
            str(args.get("type", args.get("note_type", ""))),
            args.get("limit", 30),
        )
    if action == "by_tag":
        return by_tag(space_id, str(args.get("tag", "")), args.get("limit", 10))
    if action == "filter_notes":
        return filter_notes(
            space_id,
            note_type=args.get("type", args.get("note_type")),
            tags=_coerce_tags(args.get("tags")),
            match_all_tags=_coerce_bool(args.get("match_all_tags"), True),
            limit=args.get("limit", 30),
        )
    if action == "semantic_search":
        return semantic_search(
            space_id,
            str(args.get("query", "")),
            args.get("top_k", QUERY_TOP_K),
            args.get("min_score", DEFAULT_QUERY_MIN_SCORE),
        )
    if action == "get_note":
        return get_note(space_id, str(args.get("note_id", "")))
    if action == "list_recent":
        return list_recent(space_id, args.get("days", 7), args.get("limit", 10))
    if action == "follow_links":
        return follow_links(space_id, str(args.get("note_id", "")), args.get("limit", 5))
    if action == "related_notes":
        return related_notes(
            space_id,
            str(args.get("query", "")),
            args.get("top_k", 3),
            args.get("min_score", DEFAULT_QUERY_MIN_SCORE),
            args.get("limit", 5),
        )
    if action == "memory_search":
        return _memory_search_compat(
            space_id,
            str(args.get("query", "")),
            memory_type=args.get("memory_type"),
            min_score=args.get("min_score", DEFAULT_MEMORY_MIN_SCORE),
            limit=args.get("limit", 8),
            access_context=access_context,
        )
    if action == "task_status_search":
        return task_status_search(
            space_id,
            str(args.get("query", "")),
            min_score=args.get("min_score", DEFAULT_MEMORY_MIN_SCORE),
            limit=args.get("limit", 8),
            access_context=access_context,
        )
    if action == "memory_history":
        return memory_history(
            space_id,
            str(args.get("query", "")),
            limit=args.get("limit", 10),
            memory_type=args.get("memory_type"),
            min_score=args.get("min_score", DEFAULT_MEMORY_MIN_SCORE),
            access_context=access_context,
        )
    if action == "list_tasks":
        return list_tasks(
            space_id,
            limit=args.get("limit", 30),
            status=args.get("status"),
            query=str(args.get("query") or ""),
            access_context=access_context,
        )
    if action == "list_recent_episodes":
        return list_recent_episodes(space_id, limit=args.get("limit", 10), access_context=access_context)
    if action == "profile_summary":
        return profile_summary(space_id, str(args.get("query", "")), limit=args.get("limit", 20), access_context=access_context)
    if action == "memory_note_fallback":
        return memory_note_fallback(
            space_id,
            str(args.get("query", "")),
            limit=args.get("limit", QUERY_TOP_K),
            min_score=args.get("min_score", DEFAULT_QUERY_MIN_SCORE),
        )

    return {"error": f"unknown tool: {action}"}


def _run_tool(
    space_id: str,
    action: str,
    args: dict[str, Any],
    *,
    trace: dict[str, Any] | None = None,
    hook_context: AgentRunContext | None = None,
) -> Any:
    """函数功能：`_run_tool` 负责运行 tool，服务于本文件职责：问答主编排。
    传参：
        space_id: 业务空间标识，用于隔离不同会话或租户下的数据，类型为 `str`。
        action: action 参数，由调用方传入，类型为 `str`。
        args: args 参数，由调用方传入，类型为 `dict[str, Any]`。
        trace: trace 参数，由调用方传入，类型为 `dict[str, Any] | None`，默认值为 `None`。
        hook_context: hook context 参数，由调用方传入，类型为 `AgentRunContext | None`，默认值为 `None`。
    返回结果说明：
        返回 `Any` 类型结果；具体字段和语义由调用方按该对象约定使用。
    """

    def execute() -> Any:
        """函数功能：`execute` 负责执行，服务于本文件职责：问答主编排。
        传参：
            无。
        返回结果说明：
            返回 `Any` 类型结果；具体字段和语义由调用方按该对象约定使用。
        """
        with observe(
            "query.tool_call",
            space_id=space_id,
            extra=_safe_tool_args(action, args),
        ):
            return _execute_tool(
                space_id, action, args, access_context=(hook_context.metadata.get("access_context") if hook_context else None)
            )

    result = get_default_hook_manager().run_tool(hook_context, action, args, execute) if hook_context else execute()
    if settings.FACT_MEMORY_ENABLED:
        from memory.fact_memory import mask_note
        # A Note fallback is still model evidence. Forgetting must cover every
        # tool path, including complex-query augmentation and cached results.
        def mask_result(value):
            if isinstance(value, list):
                return [mask_result(item) for item in value]
            if isinstance(value, dict):
                value = mask_note(space_id, value)
                return {key: mask_result(item) if isinstance(item, (list, dict)) else item
                        for key, item in value.items()}
            return value
        result = mask_result(result)
    from core.lifecycle import safe
    step = "memory_search" if action in {"search_memories", "search_tasks", "memory_search", "task_status_search"} else "note_search"
    add_step(
        trace,
        step,
        input_summary=_safe_tool_args(action, args),
        output_summary={"result_count": len(_result_ids(result)), "ids": _result_ids(result),
                        **({"records": safe(result)}
                           if settings.FACT_MEMORY_ENABLED else {})},
    )
    return result


def _inventory_fallback_answer(action: str, result: Any) -> str:
    items = result.get("slots", {}) if isinstance(result, dict) and action == "profile_summary" else result
    if action == "profile_summary":
        lines = ["用户画像摘要："]
        for memory_type, values in items.items():
            for item in values[:5]:
                lines.append(
                    f"- [{memory_type}] {item.get('content') or item.get('summary') or item.get('object_value') or item.get('id')}"
                )
        return chr(10).join(lines) if len(lines) > 1 else "暂无可用的画像记录。"
    values = [item for item in (items or []) if isinstance(item, dict)]
    if not values:
        return "暂无符合条件的记录。"
    # Keep one user-visible list item per evidence item.  A stand-alone title
    # is not a claim and otherwise weakens per-item answer/citation contracts.
    lines: list[str] = []
    for item in values[:10]:
        text = item.get("content") or item.get("object_value") or item.get("id")
        status = item.get("task_status") or item.get("status") or ""
        lines.append(f"- {text}" + (f"（{status}）" if status else ""))
    return chr(10).join(lines)


def _fallback_answer(observations: list[dict[str, Any]]) -> str:
    """函数功能：`_fallback_answer` 负责处理 fallback answer，服务于本文件职责：问答主编排。
    传参：
        observations: observations 参数，由调用方传入，类型为 `list[dict[str, Any]]`。
    返回结果说明：
        返回 `str`，通常是格式化后的文本、标识或路径。
    """
    candidates = []
    for observation in observations:
        result = observation.get("result")
        if isinstance(result, list):
            candidates.extend(item for item in result if isinstance(item, dict))
        elif isinstance(result, dict):
            if result.get("id"):
                candidates.append(result)
            for item in result.get("related", []):
                if isinstance(item, dict):
                    candidates.append(item)
            for group in result.get("related_groups", []):
                if not isinstance(group, dict):
                    continue
                source = group.get("source")
                if isinstance(source, dict):
                    candidates.append(source)
                for item in group.get("related", []):
                    if isinstance(item, dict):
                        candidates.append(item)

    if not candidates:
        return "我没有在随心记里找到足够相关的记录。"

    lines = ["我找到几条可能相关的记录："]
    for item in candidates[:3]:
        title = item.get("title") or item.get("id")
        summary = item.get("summary") or item.get("content") or item.get("text") or ""
        lines.append(f"- {title}：{summary}")
    return "\n".join(lines)


def _provisional_answer(notes: list[dict[str, Any]]) -> str:
    """函数功能：`_provisional_answer` 负责处理 provisional answer，服务于本文件职责：问答主编排。
    传参：
        notes: notes 参数，由调用方传入，类型为 `list[dict[str, Any]]`。
    返回结果说明：
        返回 `str`，通常是格式化后的文本、标识或路径。
    """
    lines = ["刚收到的记录还在后台完善分类，但已经可以查询："]
    for note in notes[:3]:
        content = note.get("text") or note.get("summary") or note.get("title") or ""
        lines.append(f"- {_clip(str(content), 220)}")
    return "\n".join(lines)


def _memory_still_updating_answer(notes: list[dict[str, Any]]) -> str:
    """函数功能：`_memory_still_updating_answer` 负责处理 memory still updating answer，服务于本文件职责：问答主编排。
    传参：
        notes: notes 参数，由调用方传入，类型为 `list[dict[str, Any]]`。
    返回结果说明：
        返回 `str`，通常是格式化后的文本、标识或路径。
    """
    prefix = "最新记录已保存，长期记忆仍在更新。"
    if not notes:
        return prefix + "请稍后再问一次。"
    return prefix + "\n\n" + _provisional_answer(notes)


@traced('Agent 模型决策', 'agent')
def _complete_json_with_hooks(
    context: AgentRunContext | None,
    *,
    name: str,
    system_prompt: str,
    user_prompt: str,
    model_role: str = "balanced",
    llm_task: str | None = None,
) -> dict[str, Any]:
    """函数功能：`_complete_json_with_hooks` 负责完成 json with hooks，服务于本文件职责：问答主编排。
    传参：
        context: 当前 Agent 或运行时上下文，携带租户、空间、请求和统计信息，类型为 `AgentRunContext | None`。
        name: name 参数，由调用方传入，类型为 `str`。
        system_prompt: system prompt 参数，由调用方传入，类型为 `str`。
        user_prompt: user prompt 参数，由调用方传入，类型为 `str`。
        model_role: model role 参数，由调用方传入，类型为 `str`，默认值为 `'balanced'`。
        llm_task: llm task 参数，由调用方传入，类型为 `str | None`，默认值为 `None`。
    返回结果说明：
        返回 `dict[str, Any]`，表示结构化结果、载荷或状态映射。
    """

    def call() -> dict[str, Any]:
        """函数功能：`call` 负责调用，服务于本文件职责：问答主编排。
        传参：
            无。
        返回结果说明：
            返回 `dict[str, Any]`，表示结构化结果、载荷或状态映射。
        """
        try:
            return complete_json(system_prompt=system_prompt, user_prompt=user_prompt, model_role=model_role, llm_task=llm_task)
        except TypeError as exc:
            if "llm_task" not in str(exc):
                raise
            return complete_json(system_prompt=system_prompt, user_prompt=user_prompt, model_role=model_role)

    if context is None:
        return call()
    request: dict[str, Any] = {
        "name": name,
        "system_prompt_len": len(system_prompt),
        "user_prompt": user_prompt,
        "model_role": model_role,
    }
    return get_default_hook_manager().run_llm(
        context,
        request,
        call,
    )


@traced('根据观察合成回答', 'agent')
def _synthesize_answer(question: str, observations: list[dict[str, Any]], *, hook_context: AgentRunContext | None = None, trace=None) -> str:
    """函数功能：`_synthesize_answer` 负责处理 synthesize answer，服务于本文件职责：问答主编排。
    传参：
        question: 用户问题文本，类型为 `str`。
        observations: observations 参数，由调用方传入，类型为 `list[dict[str, Any]]`。
        hook_context: hook context 参数，由调用方传入，类型为 `AgentRunContext | None`，默认值为 `None`。
    返回结果说明：
        返回 `str`，通常是格式化后的文本、标识或路径。
    """
    payload = {
        "question": question,
        "observations": observations,
        "query_constraints": hook_context.metadata.get("query_constraints", {}) if hook_context else {},
        "current_user": identity_for_run(hook_context),
        "available_evidence_ids": list(dict.fromkeys(row["id"] for observation in observations
            for row in _evidence_items(observation.get("result")) if row.get("id"))),
    }

    if settings.FACT_MEMORY_ENABLED and trace is not None:
        from core.lifecycle import safe
        add_step(trace, "model_context", input_summary=safe(payload), reason="query_synthesis")

    def fallback(error):
        add_step(trace, "answer_synthesis_degraded", status="partial", error=type(error).__name__,
                 reason="invalid_citations" if isinstance(error, ValueError) else "model_call_failed")
        if hook_context:
            hook_context.metadata["synthesis_degraded"] = True
        rows = [row for observation in observations for row in _evidence_items(observation.get("result"))
                if isinstance(row, dict)]
        constraints = payload["query_constraints"]
        if "task_inventory" in constraints:
            return "暂时未能按问题筛选，以下列出候选任务（编号保留；日期和主题需核对）：\n\n" + "\n\n".join(
                f"任务 {row['task_number']}：{row.get('task_label') or row.get('content')}" for row in rows if row.get("task_number") is not None)
        if settings.FACT_MEMORY_ENABLED and any(
            str(row.get("id", "")).startswith(("fact_", "fm_")) for row in rows
        ):
            log_event("query.fact_synthesis", status="failed", extra={"error_type": type(error).__name__})
            if hook_context:
                hook_context.metadata["synthesis_degraded"] = True
            content = list(dict.fromkeys(
                re.sub(r"【[^】]*】", "", str(row.get("content") or row.get("text") or "")).strip()
                for row in rows
            ))
            return "暂时未能生成综合回答，以下是已经找到的记录：\n" + "\n".join(
                "- " + value for value in content if value
            )
        return _fallback_answer(observations)

    try:
        data = _complete_json_with_hooks(
            hook_context,
            name="query_synthesis",
            system_prompt=FINAL_SYSTEM_PROMPT,
            user_prompt=json.dumps(payload, ensure_ascii=False, indent=2),
            llm_task="query_synthesis",
        )
    except Exception as error:
        return fallback(error)

    from agent.query_pipeline import AskState, accept_answer
    evidence = [row for observation in observations for row in _evidence_items(observation.get("result")) if row.get("id")]
    state = AskState("", question, hook_context, trace, observations=observations, evidence=evidence)
    answer = accept_answer(state, data)
    return answer if answer is not None else fallback(ValueError("invalid synthesis or citations"))


def _answer_question_impl(space_id: str, question: str, max_steps: int, hook_context: AgentRunContext | None) -> str:
    from agent.query_pipeline import run
    return run(space_id, question, max_steps, hook_context)


def _run_answer_question_with_context(
    space_id: str,
    question: str,
    max_steps: int,
    *,
    tenant_id: str = "default",
    user_id: str | None = None,
    message_id: str | None = None,
    task_id: str | None = None,
    access_context: dict[str, Any] | AccessContext | None = None,
    conversation_id: str | None = None,
) -> tuple[str, AgentRunContext]:
    context = AgentRunContext.create(
        space_id=space_id,
        run_type="query",
        tenant_id=tenant_id,
        user_id=user_id,
        message_id=message_id,
        task_id=task_id,
        metadata={
            "conversation_id": conversation_id,
            "question_len": len(question),
            "max_steps": max_steps,
            "access_context": _memory_access_context(access_context, requester=user_id or "owner"),
        },
    )
    answer = get_default_hook_manager().run_agent(
        context,
        lambda: _answer_question_impl(space_id, question, max_steps, context),
    )
    return answer, context


@traced('Ask 完整回答', 'agent')
def answer_question(
    space_id: str,
    question: str,
    max_steps: int = 4,
    *,
    tenant_id: str = "default",
    user_id: str | None = None,
    message_id: str | None = None,
    task_id: str | None = None,
    access_context: dict[str, Any] | AccessContext | None = None,
    conversation_id: str | None = None,
) -> str:
    """函数功能：`answer_question` 负责处理 answer question，服务于本文件职责：问答主编排。
    传参：
        space_id: 业务空间标识，用于隔离不同会话或租户下的数据，类型为 `str`。
        question: 用户问题文本，类型为 `str`。
        max_steps: max steps 参数，由调用方传入，类型为 `int`，默认值为 `4`。
        tenant_id: 租户标识，用于数据库和 Redis key 的租户隔离，类型为 `str`，默认值为 `'default'`。
        user_id: 用户标识，用于鉴权、限流、会话和数据归属，类型为 `str | None`，默认值为 `None`。
        message_id: 外部或本地消息标识，用于入口幂等和追踪，类型为 `str | None`，默认值为 `None`。
        task_id: 任务标识，用于查询、更新或幂等处理任务状态，类型为 `str | None`，默认值为 `None`。
    返回结果说明：
        返回 `str`，通常是格式化后的文本、标识或路径。
    """
    from memory.task_commands import handle_task_command
    task_answer = handle_task_command(space_id, question, tenant_id=tenant_id, user_id=user_id,
        message_id=message_id, conversation_id=conversation_id, access_context=access_context, allow_list=False)
    if task_answer is not None:
        from agent.query_pipeline import AskState, finish
        trace = start_trace("memory_query", space_id, query_len=len(question))
        add_step(trace, "ask_intake", output_summary={"question_len": len(question)})
        add_step(trace, "ask_precheck", reason="task_command")
        return finish(AskState(space_id, question, None, trace), task_answer, "task_command")
    answer, _ = _run_answer_question_with_context(
        space_id,
        question,
        max_steps,
        tenant_id=tenant_id,
        user_id=user_id,
        message_id=message_id,
        task_id=task_id,
        access_context=access_context,
        conversation_id=conversation_id,
    )
    return answer
