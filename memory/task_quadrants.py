"""Eisenhower 4-Quadrant task projection, dynamic deadline escalation, and close_reason protocol.

Hosted natively inside Suixinji, unified on `core.time_tools` Beijing Time (`+08:00`)
and Suixinji's binary `task_status` (`todo` / `done`) contract.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from core.time_tools import beijing_now, parse_iso_datetime, to_beijing

TASK_STATUSES = ("todo", "done")
TASK_CLOSE_REASONS = ("", "completed", "cancelled", "dropped")

QUADRANTS = (
    "Q1_do_first",
    "Q2_schedule",
    "Q3_delegate",
    "Q4_eliminate",
)

QUADRANT_CODES = {q.split("_", 1)[0]: q for q in QUADRANTS}

QUADRANT_LABELS = {
    "Q1_do_first": "Q1 重要且紧急（马上做）",
    "Q2_schedule": "Q2 重要不紧急（计划做）",
    "Q3_delegate": "Q3 紧急不重要（速办/授权）",
    "Q4_eliminate": "Q4 不重要不紧急（稍后/精简）",
}

_QUADRANT_BASE_SCORES = {
    "Q1_do_first": 80.0,
    "Q2_schedule": 60.0,
    "Q3_delegate": 40.0,
    "Q4_eliminate": 15.0,
}


def normalize_quadrant_code(value: str) -> str:
    """Accept either short code (`Q1`) or full canonical name (`Q1_do_first`)."""
    raw = str(value or "").strip()
    if raw in QUADRANTS:
        return raw
    upper = raw.upper()
    if upper in QUADRANT_CODES:
        return QUADRANT_CODES[upper]
    return ""


def compute_effective_urgency_and_quadrant(
    importance: int,
    base_urgency: int,
    due_at: str = "",
    now: datetime | None = None,
    has_blockers: bool = False,
) -> tuple[int, str, float]:
    """Compute effective urgency (1..5), Eisenhower quadrant, and priority score at `now`."""
    imp = max(1, min(5, int(importance)))
    urg = max(1, min(5, int(base_urgency)))
    ref_now = to_beijing(now) if now is not None else beijing_now()

    deadline_bonus = 0.0
    due_dt = parse_iso_datetime(due_at)
    if due_dt is not None:
        hours_left = (due_dt - ref_now).total_seconds() / 3600.0
        if hours_left <= 0:
            urg = 5
            deadline_bonus = 15.0
        elif hours_left <= 24:
            urg = max(urg, 5)
            deadline_bonus = 10.0
        elif hours_left <= 48:
            urg = max(urg, 4)
            deadline_bonus = 6.0
        elif hours_left <= 168:
            urg = max(urg, 3)
            deadline_bonus = 2.5

    is_important = imp >= 4
    is_urgent = urg >= 4

    if is_important and is_urgent:
        quadrant = "Q1_do_first"
    elif is_important and not is_urgent:
        quadrant = "Q2_schedule"
    elif not is_important and is_urgent:
        quadrant = "Q3_delegate"
    else:
        quadrant = "Q4_eliminate"

    blocker_penalty = -3.0 if has_blockers else 0.0
    score = round(
        _QUADRANT_BASE_SCORES[quadrant] + imp * 5.0 + urg * 4.0 + deadline_bonus + blocker_penalty,
        2,
    )
    return urg, quadrant, score


def normalize_task_payload(raw: dict[str, Any], *, now: datetime | None = None) -> dict[str, Any]:
    """Validate and normalize a task payload dict while preserving binary task_status and close_reason."""
    data = dict(raw or {})
    task_status = str(data.get("task_status") or "todo").strip().lower()
    if task_status not in TASK_STATUSES:
        raise ValueError(f"Invalid task_status: {task_status!r}")
    close_reason = str(data.get("close_reason") or "").strip().lower()
    if close_reason not in TASK_CLOSE_REASONS:
        raise ValueError(f"Invalid close_reason: {close_reason!r}")
    if task_status == "done" and not close_reason:
        close_reason = "completed"
    if task_status == "todo" and close_reason:
        close_reason = ""

    imp = max(1, min(5, int(data.get("importance", 3) or 3)))
    urg = max(1, min(5, int(data.get("urgency", 3) or 3)))
    due_at = str(data.get("due_at") or "").strip()
    blockers = [str(x) for x in (data.get("blockers") or []) if x]
    eff_urg, auto_quad, auto_score = compute_effective_urgency_and_quadrant(
        imp, urg, due_at, now=now, has_blockers=bool(blockers)
    )
    explicit_quad = normalize_quadrant_code(str(data.get("quadrant") or ""))
    quadrant = explicit_quad or auto_quad
    explicit_score = float(data.get("priority_score") or 0.0)
    priority_score = explicit_score if explicit_score > 0.0 and explicit_quad else auto_score

    normalized = dict(data)
    normalized.update(
        {
            "task_status": task_status,
            "close_reason": close_reason,
            "importance": imp,
            "urgency": urg,
            "effective_urgency": eff_urg,
            "quadrant": quadrant,
            "quadrant_label": QUADRANT_LABELS[quadrant],
            "priority_score": priority_score,
            "priority_reason": str(data.get("priority_reason") or ""),
            "due_at": due_at,
            "assignee": str(data.get("assignee") or "self").strip() or "self",
            "blockers": blockers,
            "progress_notes": [str(x) for x in (data.get("progress_notes") or []) if x],
        }
    )
    return normalized


def project_live_task_payload(
    payload: dict[str, Any],
    *,
    user_locked: bool = False,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Project live deadline urgency & Eisenhower quadrant at `now` without mutating storage."""
    ref_now = to_beijing(now) if now is not None else beijing_now()
    projected = normalize_task_payload(payload, now=ref_now)
    imp = int(projected.get("importance", 3))
    base_urg = int(projected.get("urgency", 3))
    due_at = str(projected.get("due_at") or "")
    has_blockers = bool(projected.get("blockers"))

    eff_urg, auto_quad, auto_score = compute_effective_urgency_and_quadrant(
        imp, base_urg, due_at, now=ref_now, has_blockers=has_blockers
    )
    projected["effective_urgency"] = eff_urg

    if user_locked:
        locked_quad = normalize_quadrant_code(str(projected.get("quadrant") or "")) or auto_quad
        projected["quadrant"] = locked_quad
        projected["quadrant_label"] = QUADRANT_LABELS[locked_quad]
        projected["priority_score"] = round(
            _QUADRANT_BASE_SCORES[locked_quad] + imp * 5.0 + eff_urg * 4.0, 2
        )
    else:
        projected["quadrant"] = auto_quad
        projected["quadrant_label"] = QUADRANT_LABELS[auto_quad]
        projected["priority_score"] = auto_score

    due_dt = parse_iso_datetime(due_at)
    if due_dt is not None:
        hours_left = round((due_dt - ref_now).total_seconds() / 3600.0, 1)
        projected["hours_until_due"] = hours_left
        projected["is_overdue"] = hours_left < 0 and projected.get("task_status") == "todo"
    else:
        projected["hours_until_due"] = None
        projected["is_overdue"] = False

    return projected
