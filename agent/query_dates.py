"""Date parameters and labelled evidence; query intent remains model-owned."""
from datetime import datetime
import re

from core.time_tools import local_time, resolve_range, timezone_name
from memory.time_query import EXPRESSION


def date_parameters(question, *, now=None):
    # Existing day/interval patterns precede the added whole-month pattern.
    match = re.search(EXPRESSION + r"|(?:\d{4}年)?\d{1,2}月", question)
    if not match:
        return None
    span = resolve_range(match[0], now or datetime.now().astimezone(), timezone_name())
    if not span:
        raise ValueError("暂时无法确定查询日期范围，请补充明确的起止日期。")
    return {**span, "expression": match[0],
            "candidate_interpretations": ["recorded", "completion_recorded", "period", "due"]}


def within(value, span):
    return bool(value) and span["start"] <= local_time(value, span["timezone"]).date().isoformat() <= span["end"]


def task_dates(record):
    from memory.task_cards import project
    card = project(record)
    sources = card.get("sources", [])
    messages = sorted({s["message_time"] for s in sources if s.get("message_time")})
    by_note = {s["note_id"]: s["message_time"] for s in sources if s.get("note_id") and s.get("message_time")}
    completions = []
    previous = None
    for version in sorted(record.versions, key=lambda v: v.version):
        if version.task_status == "done" and previous != "done":
            # Use this transition's source message, never the version write timestamp.
            notes = [version.source_note_id] if version.source_note_id else version.source_note_ids
            completions.extend(by_note[note] for note in notes if note in by_note)
        previous = version.task_status
    return {"first_recorded": messages[0] if messages else None,
            "recorded": messages, "completion_recorded": sorted(set(completions)),
            "period_start": card.get("period_start"), "period_end": card.get("period_end"),
            "due": card.get("due_at"),
            "completion_time_meaning": "状态变为 done 的来源消息时间，不是精确完成发生时间"}


def task_date_matches(times, span):
    matched = []
    for key in ("first_recorded", "due"):
        if within(times.get(key), span):
            matched.append(key)
    for key in ("recorded", "completion_recorded"):
        if any(within(value, span) for value in times.get(key, [])):
            matched.append(key)
    start, end = times.get("period_start"), times.get("period_end")
    if start and end and start <= span["end"] and end >= span["start"]:
        matched.append("period")
    elif within(start, span) or within(end, span):
        matched.append("period")
    return matched


def dated_notes(space_id, span, access_context):
    from storage.note_storage import load_queryable_index
    from memory.access import access_decision, AccessContext
    ctx = AccessContext.from_value(access_context)
    owner = ctx.requester or "owner"
    result = []
    for note in load_queryable_index(space_id):
        if str(note.get("user_id") or "owner") != owner or note.get("status") in {"deleted", "forgotten"}:
            continue
        if not access_decision({"owner_id": owner, "access_scope": note.get("access_scope", "owner"), "sensitivity": note.get("sensitivity")}, ctx)[0]:
            continue
        timestamp = note.get("ts") or note.get("created_at")
        if within(timestamp, span):
            result.append({**note, "date_evidence": {"recorded": timestamp}})
    return result
