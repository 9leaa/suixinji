"""Multi-tenant PostgreSQL calendar store with unified timed-task projection.

Merges dedicated `calendar_events` rows with `memories` tasks carrying `due_at`
into a single weekly/daily schedule feed and computes `hot_hours` for elastic
hour-row expansion/compression in the DSH UI.
"""

from __future__ import annotations

from datetime import datetime, timedelta
import json
from typing import Any

from sqlalchemy import Engine, text

from core.time_tools import beijing_now_iso, parse_iso_datetime, to_beijing
from memory.models import new_id


def _normalize_iso(val: str) -> str:
    raw = str(val or "").strip()
    if not raw:
        return ""
    dt = parse_iso_datetime(raw)
    if dt is None:
        return raw
    return to_beijing(dt).isoformat(timespec="seconds")


def _default_end_iso(start_iso: str, minutes: int = 60) -> str:
    dt = parse_iso_datetime(start_iso)
    if dt is None:
        return start_iso
    return (to_beijing(dt) + timedelta(minutes=minutes)).isoformat(timespec="seconds")


def _short_quadrant(raw: str) -> str:
    s = str(raw or "").strip().upper()
    if s.startswith("Q1"):
        return "Q1"
    if s.startswith("Q2"):
        return "Q2"
    if s.startswith("Q3"):
        return "Q3"
    if s.startswith("Q4"):
        return "Q4"
    return "Q2"


class CalendarStore:
    def __init__(self, engine: Engine) -> None:
        self.engine = engine
        self._ensure_tables()

    def _ensure_tables(self) -> None:
        with self.engine.begin() as conn:
            conn.execute(
                text(
                    """
                    CREATE TABLE IF NOT EXISTS calendar_events (
                        id TEXT PRIMARY KEY,
                        space_id TEXT NOT NULL,
                        title TEXT NOT NULL,
                        notes TEXT NOT NULL DEFAULT '',
                        location TEXT NOT NULL DEFAULT '',
                        start_at TEXT NOT NULL,
                        end_at TEXT NOT NULL,
                        all_day BOOLEAN NOT NULL DEFAULT FALSE,
                        quadrant TEXT NOT NULL DEFAULT 'Q2',
                        status TEXT NOT NULL DEFAULT 'scheduled',
                        source_memory_id TEXT NOT NULL DEFAULT '',
                        created_at TEXT NOT NULL,
                        updated_at TEXT NOT NULL
                    )
                    """
                )
            )
            conn.execute(
                text(
                    "CREATE INDEX IF NOT EXISTS idx_calendar_events_space_start "
                    "ON calendar_events(space_id, start_at)"
                )
            )

    def create_event(
        self,
        space_id: str,
        *,
        title: str,
        start_at: str,
        end_at: str = "",
        notes: str = "",
        location: str = "",
        all_day: bool = False,
        quadrant: str = "Q2",
        source_memory_id: str = "",
    ) -> dict[str, Any]:
        clean_title = str(title or "").strip()
        if not clean_title:
            raise ValueError("title 不能为空")
        norm_start = _normalize_iso(start_at)
        if not norm_start or parse_iso_datetime(norm_start) is None:
            raise ValueError("start_at 必须是有效的 ISO-8601 时间，例如 2026-12-31T15:00:00+08:00")
        norm_end = _normalize_iso(end_at) if end_at else _default_end_iso(norm_start, 60)
        now = beijing_now_iso()
        ev = {
            "id": new_id("cal"),
            "space_id": space_id,
            "title": clean_title,
            "notes": str(notes or "").strip(),
            "location": str(location or "").strip(),
            "start_at": norm_start,
            "end_at": norm_end,
            "all_day": bool(all_day),
            "quadrant": _short_quadrant(quadrant),
            "status": "scheduled",
            "source_memory_id": str(source_memory_id or "").strip(),
            "created_at": now,
            "updated_at": now,
        }
        with self.engine.begin() as conn:
            conn.execute(
                text(
                    """
                    INSERT INTO calendar_events(
                        id, space_id, title, notes, location, start_at, end_at,
                        all_day, quadrant, status, source_memory_id, created_at, updated_at
                    ) VALUES (
                        :id, :space_id, :title, :notes, :location, :start_at, :end_at,
                        :all_day, :quadrant, :status, :source_memory_id, :created_at, :updated_at
                    )
                    """
                ),
                ev,
            )
        return {**ev, "source": "calendar"}

    def get_event(self, space_id: str, event_id: str) -> dict[str, Any] | None:
        with self.engine.connect() as conn:
            row = conn.execute(
                text("SELECT * FROM calendar_events WHERE id = :id AND space_id = :sid"),
                {"id": event_id, "sid": space_id},
            ).mappings().one_or_none()
        if row is None:
            return None
        return {**dict(row), "all_day": bool(row["all_day"]), "source": "calendar"}

    def update_event(self, space_id: str, event_id: str, patch: dict[str, Any]) -> dict[str, Any] | None:
        existing = self.get_event(space_id, event_id)
        if existing is None:
            return None
        updated = dict(existing)
        if patch.get("title") is not None and str(patch["title"]).strip():
            updated["title"] = str(patch["title"]).strip()
        if patch.get("notes") is not None:
            updated["notes"] = str(patch["notes"]).strip()
        if patch.get("location") is not None:
            updated["location"] = str(patch["location"]).strip()
        if patch.get("start_at"):
            norm_s = _normalize_iso(str(patch["start_at"]))
            if parse_iso_datetime(norm_s) is None:
                raise ValueError("start_at 格式无效")
            updated["start_at"] = norm_s
            if not patch.get("end_at"):
                updated["end_at"] = _default_end_iso(norm_s, 60)
        if patch.get("end_at"):
            norm_e = _normalize_iso(str(patch["end_at"]))
            if parse_iso_datetime(norm_e) is None:
                raise ValueError("end_at 格式无效")
            updated["end_at"] = norm_e
        if patch.get("all_day") is not None:
            updated["all_day"] = bool(patch["all_day"])
        if patch.get("quadrant"):
            updated["quadrant"] = _short_quadrant(str(patch["quadrant"]))
        if patch.get("status") in ("scheduled", "done", "cancelled"):
            updated["status"] = str(patch["status"])
        updated["updated_at"] = beijing_now_iso()

        with self.engine.begin() as conn:
            conn.execute(
                text(
                    """
                    UPDATE calendar_events
                    SET title = :title, notes = :notes, location = :location,
                        start_at = :start_at, end_at = :end_at, all_day = :all_day,
                        quadrant = :quadrant, status = :status, updated_at = :updated_at
                    WHERE id = :id AND space_id = :space_id
                    """
                ),
                updated,
            )
        return {**updated, "source": "calendar"}

    def delete_event(self, space_id: str, event_id: str) -> bool:
        with self.engine.begin() as conn:
            res = conn.execute(
                text("DELETE FROM calendar_events WHERE id = :id AND space_id = :sid"),
                {"id": event_id, "sid": space_id},
            )
        return bool(res.rowcount and res.rowcount > 0)

    def list_unified(
        self,
        space_id: str,
        *,
        start_iso: str,
        end_iso: str,
        timed_tasks: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        start_dt = parse_iso_datetime(start_iso)
        end_dt = parse_iso_datetime(end_iso)
        if start_dt is None or end_dt is None:
            raise ValueError("start 和 end 必须是有效 ISO-8601 时间")
        start_bj = to_beijing(start_dt)
        end_bj = to_beijing(end_dt)

        items: list[dict[str, Any]] = []
        with self.engine.connect() as conn:
            rows = conn.execute(
                text(
                    "SELECT * FROM calendar_events "
                    "WHERE space_id = :sid AND status != 'cancelled' "
                    "ORDER BY start_at ASC"
                ),
                {"sid": space_id},
            ).mappings().all()

        for r in rows:
            s_dt = parse_iso_datetime(str(r["start_at"]))
            if s_dt is None:
                continue
            s_bj = to_beijing(s_dt)
            if start_bj <= s_bj < end_bj:
                items.append({
                    "id": str(r["id"]),
                    "source": "calendar",
                    "title": str(r["title"]),
                    "notes": str(r["notes"] or ""),
                    "location": str(r["location"] or ""),
                    "start_at": s_bj.isoformat(timespec="seconds"),
                    "end_at": _normalize_iso(str(r["end_at"])) or _default_end_iso(s_bj.isoformat(timespec="seconds"), 60),
                    "all_day": bool(r["all_day"]),
                    "quadrant": _short_quadrant(str(r["quadrant"])),
                    "status": str(r["status"] or "scheduled"),
                    "is_overdue": False,
                })

        for t in timed_tasks or []:
            payload = t.get("payload") if isinstance(t.get("payload"), dict) else {}
            due_raw = str(payload.get("due_at") or t.get("due_at") or "").strip()
            if not due_raw:
                continue
            d_dt = parse_iso_datetime(due_raw)
            if d_dt is None:
                continue
            d_bj = to_beijing(d_dt)
            if not (start_bj <= d_bj < end_bj):
                continue
            # Project timed task onto its 1-hour slot ending at due_at (or starting at due_at hour)
            slot_start = d_bj.replace(minute=0, second=0, microsecond=0)
            slot_end = slot_start + timedelta(hours=1)
            t_status = str(t.get("task_status") or payload.get("task_status") or "todo")
            items.append({
                "id": str(t.get("memory_id") or t.get("id") or ""),
                "source": "task",
                "title": str(t.get("title") or t.get("summary") or "").strip(),
                "notes": str(t.get("summary") or "").strip(),
                "location": str(payload.get("location") or "").strip(),
                "start_at": d_bj.isoformat(timespec="seconds"),
                "end_at": slot_end.isoformat(timespec="seconds"),
                "all_day": bool(payload.get("is_all_day", False)),
                "quadrant": _short_quadrant(str(payload.get("quadrant") or t.get("quadrant") or "Q2")),
                "status": "done" if t_status == "done" else "scheduled",
                "is_overdue": bool(payload.get("is_overdue", False)),
            })

        items.sort(key=lambda x: x["start_at"])
        hot_hours_set: set[int] = set()
        for it in items:
            if it.get("all_day"):
                continue
            s_dt = parse_iso_datetime(it["start_at"])
            e_dt = parse_iso_datetime(it["end_at"])
            if s_dt is None:
                continue
            s_h = to_beijing(s_dt).hour
            hot_hours_set.add(s_h)
            if e_dt is not None:
                e_bj = to_beijing(e_dt)
                end_h = e_bj.hour if e_bj.minute > 0 else max(s_h, e_bj.hour - 1)
                for hh in range(s_h, min(24, end_h + 1)):
                    hot_hours_set.add(hh)

        return {
            "space_id": space_id,
            "start": start_bj.isoformat(timespec="seconds"),
            "end": end_bj.isoformat(timespec="seconds"),
            "total": len(items),
            "hot_hours": sorted(hot_hours_set),
            "items": items,
        }
