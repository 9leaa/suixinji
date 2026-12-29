"""PostgreSQL transactional mutations enforcing Conflicts 01, 03, 04, 05, 06, and 07."""

from __future__ import annotations

from dataclasses import dataclass
import json
from typing import Any

from sqlalchemy import text
from sqlalchemy.engine import Connection

from core.time_tools import beijing_now_iso, parse_iso_datetime
from memory.models import MEMORY_TYPES, PermissionDeniedError, VersionConflictError, new_id, normalize_content
from memory.offline_extractor import slugify_permalink
from memory.pg_evidence_store import (
    EvidenceRef,
    MemoryCardView,
    PostgresEvidenceStore,
    _as_dt,
    mapping_to_card,
)
from memory.task_quadrants import QUADRANTS, normalize_task_payload


@dataclass(frozen=True)
class MutationOutcome:
    status: str  # "created" | "updated" | "skipped_older_event" | "skipped_user_locked" | "forgotten"
    card: MemoryCardView | None
    message: str = ""


def _write_version_and_sources_in_tx(
    conn: Connection,
    card: MemoryCardView,
    *,
    reason: str,
    actor_id: str,
    origin: str,
    now_iso: str,
) -> None:
    ver_id = new_id("ver")
    now_dt = _as_dt(now_iso)
    src_note_id = card.evidences[-1].note_id if card.evidences else None
    evidences_json = json.dumps([e.to_dict() for e in card.evidences], ensure_ascii=False)
    payload_json = json.dumps(card.payload, ensure_ascii=False)
    conn.execute(
        text(
            """
            INSERT INTO memory_versions(
                id, memory_id, version, content, status, task_status, confidence, importance,
                valid_from, valid_until, reason, source_note_id, created_at,
                title, payload_json, assertion_kind, actor_id, origin, evidences_json
            ) VALUES (
                :vid, :mid, :ver, :content, :status, :tstatus, 0.9, 0.7,
                :ev_dt, NULL, :reason, :src_nid, :now_dt,
                :title, CAST(:pjson AS jsonb), :akind, :actor, :origin, CAST(:ejson AS jsonb)
            )
            """
        ),
        {
            "vid": ver_id,
            "mid": card.memory_id,
            "ver": card.version,
            "content": card.summary,
            "status": card.status,
            "tstatus": card.task_status,
            "ev_dt": _as_dt(card.event_time or now_iso),
            "reason": reason,
            "src_nid": src_note_id,
            "now_dt": now_dt,
            "title": card.title,
            "pjson": payload_json,
            "akind": card.assertion_kind,
            "actor": actor_id,
            "origin": origin,
            "ejson": evidences_json,
        },
    )
    conn.execute(text("DELETE FROM memory_sources WHERE memory_id = :mid"), {"mid": card.memory_id})
    for ev in card.evidences:
        conn.execute(
            text(
                """
                INSERT INTO memory_sources(memory_id, note_id, relation, created_at, note_revision, quote)
                VALUES (:mid, :nid, 'supported_by', :now_dt, :nrev, :quote)
                ON CONFLICT(memory_id, note_id, relation) DO UPDATE SET
                    note_revision = EXCLUDED.note_revision,
                    quote = EXCLUDED.quote
                """
            ),
            {"mid": card.memory_id, "nid": ev.note_id, "now_dt": now_dt, "nrev": int(ev.note_revision), "quote": ev.quote},
        )
        conn.execute(
            text(
                "INSERT INTO memory_version_sources(version_id, note_id, created_at) "
                "VALUES (:vid, :nid, :now_dt) ON CONFLICT(version_id, note_id) DO NOTHING"
            ),
            {"vid": ver_id, "nid": ev.note_id, "now_dt": now_dt},
        )


def _merge_evidences(old_evs: tuple[EvidenceRef, ...], new_evs: tuple[EvidenceRef, ...]) -> tuple[EvidenceRef, ...]:
    merged: dict[tuple[str, int], EvidenceRef] = {(e.note_id, e.note_revision): e for e in old_evs}
    for e in new_evs:
        merged[(e.note_id, e.note_revision)] = e
    return tuple(merged.values())


def create_memory_in_tx(
    store: PostgresEvidenceStore,
    conn: Connection,
    *,
    space_id: str,
    memory_type: str,
    title: str,
    summary: str,
    payload: dict[str, Any],
    canonical_key: str = "",
    tags: tuple[str, ...] = (),
    assertion_kind: str = "stated",
    evidences: tuple[EvidenceRef, ...] = (),
    event_time: str = "",
    actor_id: str = "owner",
    origin: str = "ingest_extractor",
    lock_for_user: bool = False,
    reason: str = "created",
    memory_id: str = "",
    enforce_source_revision: bool = True,
) -> MutationOutcome:
    if memory_type not in MEMORY_TYPES:
        raise ValueError(f"Invalid memory_type: {memory_type!r}")
    store.ensure_space(conn, space_id)
    store.verify_evidences_in_tx(conn, space_id, evidences, enforce_revision=enforce_source_revision)

    now_iso = beijing_now_iso()
    now_dt = _as_dt(now_iso)
    ev_iso = event_time or now_iso
    ev_dt = _as_dt(ev_iso)
    mid = memory_id or new_id("mem")
    norm_payload = normalize_task_payload(payload) if memory_type == "task" else dict(payload or {})
    task_status = norm_payload.get("task_status") if memory_type == "task" else None
    permalink = slugify_permalink(memory_type, title or summary[:24], fallback_suffix=mid[-6:])
    scope = {"owner_id": actor_id or "owner", "access_scope": "owner", "payload": norm_payload}
    subj = str(norm_payload.get("subject") or norm_payload.get("assignee") or "user")
    pred = str(norm_payload.get("predicate") or memory_type)
    obj = str(norm_payload.get("value") or norm_payload.get("target") or title)

    conn.execute(
        text(
            """
            INSERT INTO memories(
                id, tenant_id, space_id, memory_type, content, normalized_content, importance, confidence,
                status, task_status, subject, predicate, object_value, memory_key, memory_key_version,
                polarity, scope_json, valid_from, valid_until, last_confirmed_at,
                created_at, updated_at, last_accessed_at, access_count, current_version,
                title, event_time, user_locked, assertion_kind, permalink, tags_json
            ) VALUES (
                :mid, :tid, :sid, :mtype, :summary, :norm, 0.7, 0.9,
                'active', :tstatus, :subj, :pred, :obj, :mkey, 'merged-v1',
                :pol, CAST(:scope AS jsonb), :ev_dt, NULL, :now_dt,
                :now_dt, :now_dt, NULL, 0, 1,
                :title, :ev_dt, :locked, :akind, :plink, CAST(:tags AS jsonb)
            )
            """
        ),
        {
            "mid": mid,
            "tid": store.tenant_id,
            "sid": space_id,
            "mtype": memory_type,
            "summary": summary,
            "norm": normalize_content(summary),
            "tstatus": task_status,
            "subj": subj,
            "pred": pred,
            "obj": obj,
            "mkey": canonical_key,
            "pol": norm_payload.get("polarity") if memory_type == "preference" else None,
            "scope": json.dumps(scope, ensure_ascii=False),
            "ev_dt": ev_dt,
            "now_dt": now_dt,
            "title": title,
            "locked": bool(lock_for_user),
            "akind": assertion_kind,
            "plink": permalink,
            "tags": json.dumps(list(tags), ensure_ascii=False),
        },
    )
    row = conn.execute(text("SELECT * FROM memories WHERE id = :mid"), {"mid": mid}).mappings().one()
    card = mapping_to_card(conn, row)
    card = MemoryCardView(**{**card.__dict__, "evidences": evidences})
    _write_version_and_sources_in_tx(conn, card, reason=reason, actor_id=actor_id, origin=origin, now_iso=now_iso)
    store.sync_memory_indexes(conn, card)
    return MutationOutcome(status="created", card=card, message="Memory created")


def update_memory_in_tx(
    store: PostgresEvidenceStore,
    conn: Connection,
    *,
    space_id: str,
    memory_id: str,
    action: str = "update",
    expected_version: int | None = None,
    title: str = "",
    summary: str = "",
    payload_patch: dict[str, Any] | None = None,
    tags: tuple[str, ...] = (),
    evidences: tuple[EvidenceRef, ...] = (),
    event_time: str = "",
    actor_id: str = "owner",
    origin: str = "ingest_extractor",
    lock_for_user: bool = False,
    reason: str = "updated",
    enforce_source_revision: bool = True,
) -> MutationOutcome:
    raw_row = conn.execute(
        text("SELECT * FROM memories WHERE id = :mid FOR UPDATE"),
        {"mid": memory_id},
    ).mappings().one_or_none()
    if raw_row is None:
        raise ValueError(f"Memory {memory_id!r} not found")
    if str(raw_row["space_id"]) != space_id:
        raise PermissionDeniedError("Access denied to target memory in another space")

    existing = mapping_to_card(conn, raw_row)
    if existing.status == "forgotten":
        raise ValueError("Forgotten memory cannot be modified")

    # Conflict 05: Lock & verify note revisions inside the SAME PG transaction
    store.verify_evidences_in_tx(conn, space_id, evidences, enforce_revision=enforce_source_revision)

    # Conflict 07: Optimistic CAS version check
    if expected_version is not None and int(expected_version) != existing.version:
        raise VersionConflictError(existing.memory_id, int(expected_version), existing.version)

    is_auto = origin in ("ingest_extractor", "consolidator")
    state_actions = ("complete_task", "cancel_task", "reopen_task")
    if is_auto and existing.user_locked and action not in state_actions:
        return MutationOutcome(
            status="skipped_user_locked",
            card=existing,
            message="Preserved user-locked card against automatic update",
        )

    now_iso = beijing_now_iso()
    now_dt = _as_dt(now_iso)
    merged_evs = _merge_evidences(existing.evidences, evidences)
    patch = dict(payload_patch or {})
    new_payload = dict(existing.payload)
    new_title = title.strip() or existing.title
    new_summary = summary.strip() or existing.summary
    new_event_time = event_time or existing.event_time
    outcome_status = "updated"
    outcome_msg = "Memory updated"

    if existing.memory_type == "task":
        if action == "complete_task":
            new_payload["task_status"] = "done"
            new_payload["close_reason"] = patch.get("close_reason") or "completed"
            new_title = existing.title
            new_summary = summary.strip() or f"已完成：{existing.title}"
        elif action == "cancel_task":
            new_payload["task_status"] = "done"
            new_payload["close_reason"] = patch.get("close_reason") or "cancelled"
            new_title = existing.title
            new_summary = summary.strip() or f"已取消：{existing.title}"
        elif action == "reopen_task":
            new_payload["task_status"] = "todo"
            new_payload["close_reason"] = ""
            new_title = existing.title
            new_summary = summary.strip() or existing.title
        elif action == "update_quadrant":
            for k in ("importance", "urgency", "quadrant", "priority_score", "priority_reason", "due_at"):
                if k in patch and patch[k] is not None:
                    new_payload[k] = patch[k]
            if patch.get("quadrant") in QUADRANTS and "importance" not in patch and "urgency" not in patch:
                defaults = {"Q1_do_first": (5, 5), "Q2_schedule": (5, 2), "Q3_delegate": (2, 5), "Q4_eliminate": (2, 2)}
                new_payload["importance"], new_payload["urgency"] = defaults[patch["quadrant"]]
        else:
            # Conflict 03: Ordinary update never silently reopens a finished task
            if existing.payload.get("task_status") == "done" and patch.get("task_status") == "todo":
                patch.pop("task_status", None)
                patch.pop("close_reason", None)
            if is_auto and existing.user_locked:
                for k in ("quadrant", "importance", "urgency", "priority_score", "priority_reason"):
                    patch.pop(k, None)
            new_payload.update(patch)
        new_payload = normalize_task_payload(new_payload)
    elif existing.memory_type == "semantic":
        # Conflict 06: Causal time fence — older backfill never overwrites newer truth
        inc_dt = parse_iso_datetime(event_time)
        cur_dt = parse_iso_datetime(existing.event_time)
        if inc_dt is not None and cur_dt is not None and inc_dt < cur_dt:
            older_val = str(patch.get("value") or "").strip()
            prev_vals = list(existing.payload.get("previous_values") or [])
            if older_val and older_val != existing.payload.get("value") and older_val not in prev_vals:
                prev_vals.append(older_val)
            new_payload["previous_values"] = prev_vals
            new_title = existing.title
            new_summary = existing.summary
            new_event_time = existing.event_time
            outcome_status = "skipped_older_event"
            outcome_msg = "Recorded older historical value without overwriting current truth"
            reason = "Historical backfill recorded without overwriting newer state"
        else:
            old_val = str(existing.payload.get("value") or "").strip()
            inc_val = str(patch.get("value", old_val) or "").strip()
            prev_vals = list(existing.payload.get("previous_values") or [])
            if old_val and inc_val and old_val != inc_val and old_val not in prev_vals:
                prev_vals.append(old_val)
            new_payload.update(patch)
            new_payload["previous_values"] = prev_vals
    elif existing.memory_type == "preference":
        conds = list(dict.fromkeys([*(existing.payload.get("conditions") or []), *(patch.get("conditions") or [])]))
        excs = list(dict.fromkeys([*(existing.payload.get("exceptions") or []), *(patch.get("exceptions") or [])]))
        new_payload.update(patch)
        new_payload["conditions"] = conds
        new_payload["exceptions"] = excs
    else:
        new_payload.update(patch)

    next_ver = existing.version + 1
    next_locked = existing.user_locked or lock_for_user
    next_scope = dict(existing.scope)
    next_scope["payload"] = new_payload
    next_tags = tuple(dict.fromkeys([*existing.tags, *tags]))
    next_task_status = new_payload.get("task_status") if existing.memory_type == "task" else None

    res = conn.execute(
        text(
            """
            UPDATE memories
            SET title = :title, content = :summary, normalized_content = :norm, task_status = :tstatus,
                object_value = :obj, scope_json = CAST(:scope AS jsonb), tags_json = CAST(:tags AS jsonb),
                user_locked = :locked, event_time = :ev_dt, updated_at = :now_dt,
                last_confirmed_at = :now_dt, current_version = :nver
            WHERE id = :mid AND space_id = :sid AND current_version = :ever
            """
        ),
        {
            "title": new_title,
            "summary": new_summary,
            "norm": normalize_content(new_summary),
            "tstatus": next_task_status,
            "obj": str(new_payload.get("value") or new_payload.get("target") or new_title),
            "scope": json.dumps(next_scope, ensure_ascii=False),
            "tags": json.dumps(list(next_tags), ensure_ascii=False),
            "locked": bool(next_locked),
            "ev_dt": _as_dt(new_event_time or now_iso),
            "now_dt": now_dt,
            "nver": next_ver,
            "mid": existing.memory_id,
            "sid": space_id,
            "ever": existing.version,
        },
    )
    if res.rowcount != 1:
        actual = conn.execute(text("SELECT current_version FROM memories WHERE id = :mid"), {"mid": existing.memory_id}).scalar_one_or_none()
        raise VersionConflictError(existing.memory_id, existing.version, int(actual) if actual is not None else -1)

    updated_card = MemoryCardView(
        **{
            **existing.__dict__,
            "title": new_title,
            "summary": new_summary,
            "payload": new_payload,
            "tags": next_tags,
            "task_status": next_task_status,
            "version": next_ver,
            "user_locked": next_locked,
            "scope": next_scope,
            "evidences": merged_evs,
            "event_time": new_event_time,
            "updated_at": now_iso,
        }
    )
    _write_version_and_sources_in_tx(conn, updated_card, reason=reason, actor_id=actor_id, origin=origin, now_iso=now_iso)
    store.sync_memory_indexes(conn, updated_card)
    return MutationOutcome(status=outcome_status, card=updated_card, message=outcome_msg)


def cascade_invalidate_note_in_tx(
    store: PostgresEvidenceStore,
    conn: Connection,
    *,
    space_id: str,
    note_id: str,
    new_revision: int,
    actor_id: str,
) -> list[str]:
    """Conflict 04: Cascade-invalidate sole-source memories & purge FTS/pgvector on note edit."""
    now_iso = beijing_now_iso()
    now_dt = _as_dt(now_iso)
    dep_rows = conn.execute(
        text(
            """
            SELECT DISTINCT m.*
            FROM memory_sources s
            JOIN memories m ON m.id = s.memory_id
            WHERE m.space_id = :sid AND s.note_id = :nid AND m.status = 'active'
            """
        ),
        {"sid": space_id, "nid": note_id},
    ).mappings().all()

    invalidated_ids: list[str] = []
    for row in dep_rows:
        card = mapping_to_card(conn, row)
        surviving = tuple(e for e in card.evidences if e.note_id != note_id)
        next_ver = card.version + 1
        if not surviving:
            conn.execute(
                text("UPDATE memories SET status = 'superseded', updated_at = :now_dt, current_version = :nver WHERE id = :mid"),
                {"now_dt": now_dt, "nver": next_ver, "mid": card.memory_id},
            )
            inv = MemoryCardView(**{**card.__dict__, "status": "superseded", "version": next_ver, "evidences": (), "updated_at": now_iso})
            _write_version_and_sources_in_tx(
                conn, inv, reason=f"Source note {note_id} revised to v{new_revision}", actor_id=actor_id, origin="user_direct", now_iso=now_iso
            )
            store.sync_memory_indexes(conn, inv)
            invalidated_ids.append(card.memory_id)
        else:
            conn.execute(
                text("UPDATE memories SET updated_at = :now_dt, current_version = :nver WHERE id = :mid"),
                {"now_dt": now_dt, "nver": next_ver, "mid": card.memory_id},
            )
            trimmed = MemoryCardView(**{**card.__dict__, "version": next_ver, "evidences": surviving, "updated_at": now_iso})
            _write_version_and_sources_in_tx(
                conn, trimmed, reason=f"Trimmed stale reference to {note_id}", actor_id=actor_id, origin="user_direct", now_iso=now_iso
            )
            store.sync_memory_indexes(conn, trimmed)

    if invalidated_ids:
        inferred_rows = conn.execute(
            text("SELECT * FROM memories WHERE space_id = :sid AND status = 'active' AND assertion_kind = 'inferred'"),
            {"sid": space_id},
        ).mappings().all()
        for row in inferred_rows:
            card = mapping_to_card(conn, row)
            target_ids = [
                str(r["target_memory_id"])
                for r in conn.execute(
                    text(
                        "SELECT target_memory_id FROM memory_relations "
                        "WHERE space_id = :sid AND source_memory_id = :mid AND relation = 'derived_from'"
                    ),
                    {"sid": space_id, "mid": card.memory_id},
                ).mappings().all()
            ]
            if not target_ids:
                continue
            active_cnt = conn.execute(
                text("SELECT COUNT(*) FROM memories WHERE space_id = :sid AND status = 'active' AND id = ANY(:ids)"),
                {"sid": space_id, "ids": target_ids},
            ).scalar_one()
            if int(active_cnt) == 0:
                next_ver = card.version + 1
                conn.execute(
                    text("UPDATE memories SET status = 'superseded', updated_at = :now_dt, current_version = :nver WHERE id = :mid"),
                    {"now_dt": now_dt, "nver": next_ver, "mid": card.memory_id},
                )
                inv = MemoryCardView(**{**card.__dict__, "status": "superseded", "version": next_ver, "updated_at": now_iso})
                _write_version_and_sources_in_tx(
                    conn, inv, reason="Underlying derived_from sources superseded", actor_id=actor_id, origin="system", now_iso=now_iso
                )
                store.sync_memory_indexes(conn, inv)
                invalidated_ids.append(card.memory_id)

    return invalidated_ids


def recompute_space_watermark_in_tx(conn: Connection, space_id: str) -> dict[str, Any]:
    """Conflict 01: Advance memory_watermark past terminal failures while recording gap on `spaces`."""
    note_wm = int(
        conn.execute(text("SELECT COALESCE(MAX(sequence_no), 0) FROM notes WHERE space_id = :sid"), {"sid": space_id}).scalar_one()
    )
    first_open = conn.execute(
        text("SELECT MIN(sequence_no) FROM memory_ingest_jobs WHERE space_id = :sid AND status IN ('queued', 'processing')"),
        {"sid": space_id},
    ).scalar_one()
    if first_open is not None:
        mem_wm = max(0, int(first_open) - 1)
    else:
        max_job_seq = int(
            conn.execute(text("SELECT COALESCE(MAX(sequence_no), 0) FROM memory_ingest_jobs WHERE space_id = :sid"), {"sid": space_id}).scalar_one()
        )
        mem_wm = max(note_wm, max_job_seq)

    failed_rows = conn.execute(
        text(
            "SELECT note_id, sequence_no FROM memory_ingest_jobs "
            "WHERE space_id = :sid AND status = 'failed' ORDER BY sequence_no ASC"
        ),
        {"sid": space_id},
    ).mappings().all()
    failed_note_ids = [str(r["note_id"]) for r in failed_rows]
    gap_seq = int(failed_rows[-1]["sequence_no"]) if failed_rows else None

    succeeded_count = int(
        conn.execute(
            text("SELECT COUNT(*) FROM memory_ingest_jobs WHERE space_id = :sid AND status = 'completed'"),
            {"sid": space_id},
        ).scalar_one()
    )
    failed_count = len(failed_note_ids)

    space_meta = conn.execute(text("SELECT metadata_json FROM spaces WHERE id = :sid"), {"sid": space_id}).scalar_one_or_none() or {}
    meta = dict(space_meta) if isinstance(space_meta, dict) else {}
    meta["failed_note_ids"] = failed_note_ids
    meta["succeeded_job_count"] = succeeded_count
    meta["failed_job_count"] = failed_count

    conn.execute(
        text(
            """
            UPDATE spaces
            SET note_watermark = :nwm,
                memory_watermark = :mwm,
                processed_sequence_no = GREATEST(processed_sequence_no, :mwm),
                memory_gap_sequence_no = :gseq,
                metadata_json = CAST(:meta AS jsonb)
            WHERE id = :sid
            """
        ),
        {
            "nwm": note_wm,
            "mwm": mem_wm,
            "gseq": gap_seq,
            "meta": json.dumps(meta, ensure_ascii=False),
            "sid": space_id,
        },
    )
    return {
        "space_id": space_id,
        "note_watermark": note_wm,
        "memory_watermark": mem_wm,
        "memory_gap_sequence_no": gap_seq,
        "has_memory_gap": gap_seq is not None,
        "succeeded_count": succeeded_count,
        "failed_count": failed_count,
        "failed_note_ids": failed_note_ids,
    }
