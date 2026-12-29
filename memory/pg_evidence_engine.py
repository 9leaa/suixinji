"""PostgreSQL-backed merged memory engine: ingestion, per-space FIFO queue, revisions, and CAS."""

from __future__ import annotations

from dataclasses import dataclass
import json
import re
from typing import Any

from sqlalchemy import text

from core.sensitive import contains_sensitive_data
from core.time_tools import beijing_now_iso
from memory.models import (
    PermissionDeniedError,
    StaleSourceRevisionError,
    VersionConflictError,
    new_id,
    normalize_content,
)
from memory.offline_extractor import (
    CandidateExtractorProtocol,
    ExtractedMemoryCandidate,
    OfflineMemoryExtractor,
)
from memory.pg_evidence_mutations import (
    MutationOutcome,
    cascade_invalidate_note_in_tx,
    create_memory_in_tx,
    recompute_space_watermark_in_tx,
    update_memory_in_tx,
)
from memory.pg_evidence_store import (
    EvidenceRef,
    MemoryCardView,
    PostgresEvidenceStore,
    RawNoteRecord,
    _as_dt,
    mapping_to_card,
    mapping_to_note,
)


@dataclass(frozen=True)
class IngestOutcome:
    note: RawNoteRecord
    extraction_status: str  # "completed" | "queued" | "failed" | "cancelled_stale_revision" | "idempotent_replay" | "blocked_sensitive"
    mutations: tuple[MutationOutcome, ...] = ()
    job_id: str = ""
    error_message: str = ""


def _extract_round_marker(val: str) -> str:
    m = re.search(r"第([一二三四五六七八九十\d]+)(?:轮|期|版|次)", val)
    if not m:
        return ""
    return {"一": "1", "二": "2", "三": "3", "四": "4", "五": "5"}.get(m.group(1), m.group(1))


def _title_dice(a: str, b: str) -> float:
    ca = re.sub(r"[^\w\u4e00-\u9fff]", "", a.lower())
    cb = re.sub(r"[^\w\u4e00-\u9fff]", "", b.lower())
    if not ca or not cb:
        return 0.0
    if ca in cb or cb in ca:
        return 0.9
    ga = {ca[i : i + 2] for i in range(len(ca) - 1)} if len(ca) >= 2 else {ca}
    gb = {cb[i : i + 2] for i in range(len(cb) - 1)} if len(cb) >= 2 else {cb}
    return (2.0 * len(ga & gb)) / (len(ga) + len(gb))


class PostgresMergedMemoryEngine:
    """Authoritative merged memory engine over Suixinji's PostgreSQL + pgvector tables."""

    def __init__(
        self,
        store: PostgresEvidenceStore,
        extractor: CandidateExtractorProtocol | None = None,
    ) -> None:
        self.store = store
        self.extractor = extractor or OfflineMemoryExtractor()

    def enqueue_note(
        self,
        space_id: str,
        content: str,
        *,
        user_id: str = "owner",
        source_type: str = "cli",
        event_time: str = "",
        created_at: str = "",
        idempotency_key: str = "",
        note_id: str = "",
    ) -> IngestOutcome:
        """Persist RawNote + monotonic sequence_no + durable FIFO job inside one transaction."""
        cleaned = str(content or "").strip()
        if not cleaned:
            raise ValueError("Note content must not be empty")
        if contains_sensitive_data(cleaned):
            dummy = RawNoteRecord(note_id="blocked_sensitive", space_id=space_id, user_id=user_id, content="")
            return IngestOutcome(note=dummy, extraction_status="blocked_sensitive", error_message="Sensitive data blocked")

        with self.store.transaction(space_id) as conn:
            self.store.ensure_space(conn, space_id)
            if idempotency_key:
                cached = conn.execute(
                    text("SELECT record_id FROM memory_idempotency_records WHERE space_id = :sid AND idempotency_key = :ik"),
                    {"sid": space_id, "ik": f"ingest:{idempotency_key}"},
                ).scalar_one_or_none()
                if cached:
                    row = conn.execute(text("SELECT * FROM notes WHERE id = :nid AND space_id = :sid"), {"nid": cached, "sid": space_id}).mappings().one_or_none()
                    if row:
                        return IngestOutcome(note=mapping_to_note(row), extraction_status="idempotent_replay")

            now_iso = created_at or beijing_now_iso()
            ev_iso = event_time or now_iso
            nid = note_id or new_id("note")
            seq = int(
                conn.execute(text("SELECT COALESCE(MAX(sequence_no), 0) + 1 FROM notes WHERE space_id = :sid"), {"sid": space_id}).scalar_one()
            )
            conn.execute(
                text(
                    """
                    INSERT INTO notes(
                        id, message_id, tenant_id, space_id, created_at, title, note_type, summary, text,
                        metadata_json, enrichment_status, enrichment_attempts, sensitivity, revision, sequence_no, user_id,
                        source_type, is_forgotten, forgotten_spans_json, event_time, updated_at, fts_tokens
                    ) VALUES (
                        :nid, :mid, :tid, :sid, :cdt, :title, 'note', :summary, :txt,
                        '{}'::jsonb, 'ready', 0, 'normal', 1, :seq, :uid,
                        :stype, false, '[]'::jsonb, :edt, :cdt, ''
                    )
                    """
                ),
                {
                    "nid": nid,
                    "mid": idempotency_key or nid,
                    "tid": self.store.tenant_id,
                    "sid": space_id,
                    "cdt": _as_dt(now_iso),
                    "title": cleaned[:40],
                    "summary": cleaned[:160],
                    "txt": cleaned,
                    "seq": seq,
                    "uid": user_id,
                    "stype": source_type,
                    "edt": _as_dt(ev_iso),
                },
            )
            note = mapping_to_note(conn.execute(text("SELECT * FROM notes WHERE id = :nid"), {"nid": nid}).mappings().one())
            self.store.sync_note_indexes(conn, note)

            job_id = new_id("job")
            conn.execute(
                text(
                    """
                    INSERT INTO memory_ingest_jobs(
                        job_id, tenant_id, space_id, note_id, sequence_no, actor_id, idempotency_key,
                        status, attempts, error_message, result_json, created_at, updated_at
                    ) VALUES (
                        :jid, :tid, :sid, :nid, :seq, :uid, :ik,
                        'queued', 0, '', '{}'::jsonb, :cdt, :cdt
                    )
                    """
                ),
                {
                    "jid": job_id,
                    "tid": self.store.tenant_id,
                    "sid": space_id,
                    "nid": nid,
                    "seq": seq,
                    "uid": user_id,
                    "ik": idempotency_key,
                    "cdt": _as_dt(now_iso),
                },
            )
            if idempotency_key:
                conn.execute(
                    text(
                        "INSERT INTO memory_idempotency_records(space_id, idempotency_key, record_id, result_json) "
                        "VALUES (:sid, :ik, :nid, CAST(:rj AS jsonb)) ON CONFLICT DO NOTHING"
                    ),
                    {"sid": space_id, "ik": f"ingest:{idempotency_key}", "nid": nid, "rj": json.dumps({"note_id": nid, "job_id": job_id})},
                )
            recompute_space_watermark_in_tx(conn, space_id)
            return IngestOutcome(note=note, extraction_status="queued", job_id=job_id)

    def drain_space_queue(self, space_id: str, *, max_jobs: int = 50) -> list[IngestOutcome]:
        """Conflict 02: Process queued jobs in strict per-space FIFO order by `sequence_no ASC`."""
        outcomes: list[IngestOutcome] = []
        for _ in range(max_jobs):
            claimed = self._claim_next_job(space_id)
            if claimed is None:
                break
            outcomes.append(self._execute_job(claimed))
        return outcomes

    def _claim_next_job(self, space_id: str) -> dict[str, Any] | None:
        with self.store.transaction(space_id) as conn:
            in_flight = conn.execute(
                text("SELECT 1 FROM memory_ingest_jobs WHERE space_id = :sid AND status = 'processing' LIMIT 1"),
                {"sid": space_id},
            ).scalar_one_or_none()
            if in_flight is not None:
                return None
            row = conn.execute(
                text(
                    "SELECT * FROM memory_ingest_jobs WHERE space_id = :sid AND status = 'queued' "
                    "ORDER BY sequence_no ASC, created_at ASC LIMIT 1 FOR UPDATE SKIP LOCKED"
                ),
                {"sid": space_id},
            ).mappings().one_or_none()
            if row is None:
                return None
            conn.execute(
                text("UPDATE memory_ingest_jobs SET status = 'processing', attempts = attempts + 1, updated_at = NOW() WHERE job_id = :jid"),
                {"jid": row["job_id"]},
            )
            return dict(row)

    def _execute_job(self, job: dict[str, Any]) -> IngestOutcome:
        space_id = str(job["space_id"])
        note_id = str(job["note_id"])
        job_id = str(job["job_id"])
        with self.store.read_conn() as conn:
            note_row = conn.execute(
                text("SELECT * FROM notes WHERE id = :nid AND space_id = :sid"),
                {"nid": note_id, "sid": space_id},
            ).mappings().one_or_none()
        if note_row is None or bool(note_row["is_forgotten"]):
            with self.store.transaction(space_id) as conn:
                conn.execute(
                    text("UPDATE memory_ingest_jobs SET status = 'cancelled', error_message = 'note_forgotten', updated_at = NOW() WHERE job_id = :jid"),
                    {"jid": job_id},
                )
                recompute_space_watermark_in_tx(conn, space_id)
            fallback = RawNoteRecord(note_id=note_id, space_id=space_id, content="", is_forgotten=True)
            return IngestOutcome(note=fallback, extraction_status="cancelled_stale_revision", job_id=job_id)

        note = mapping_to_note(note_row)
        start_revision = note.revision

        try:
            extracted = self.extractor.extract_candidates(note.visible_content(), note.event_time)
            return self.commit_extracted_candidates(
                space_id=space_id,
                note_id=note.note_id,
                expected_note_revision=start_revision,
                candidates=extracted.candidates,
                actor_id=note.user_id,
                job_id=job_id,
            )
        except Exception as exc:
            # Conflict 01: Terminal failure MUST be marked `failed` (never `completed`),
            # while still advancing memory_watermark and recording memory_gap_sequence_no.
            with self.store.transaction(space_id) as conn:
                conn.execute(
                    text(
                        "UPDATE memory_ingest_jobs SET status = 'failed', error_message = :err, "
                        "result_json = CAST(:rj AS jsonb), updated_at = NOW() WHERE job_id = :jid"
                    ),
                    {"err": str(exc)[:500], "rj": json.dumps({"extraction_status": "failed", "error": str(exc)[:300]}), "jid": job_id},
                )
                recompute_space_watermark_in_tx(conn, space_id)
            return IngestOutcome(note=note, extraction_status="failed", job_id=job_id, error_message=str(exc))

    def commit_extracted_candidates(
        self,
        *,
        space_id: str,
        note_id: str,
        expected_note_revision: int,
        candidates: tuple[ExtractedMemoryCandidate, ...],
        actor_id: str = "owner",
        job_id: str = "",
    ) -> IngestOutcome:
        """Conflict 05: Commit extracted candidates with transactional revision check (`FOR SHARE`)."""
        try:
            with self.store.transaction(space_id) as conn:
                note_row = conn.execute(
                    text("SELECT * FROM notes WHERE id = :nid AND space_id = :sid FOR SHARE"),
                    {"nid": note_id, "sid": space_id},
                ).mappings().one_or_none()
                if note_row is None or bool(note_row["is_forgotten"]):
                    raise StaleSourceRevisionError(note_id, expected_note_revision, -1, forgotten=True)
                actual_rev = int(note_row["revision"] or 1)
                if actual_rev != int(expected_note_revision):
                    raise StaleSourceRevisionError(note_id, expected_note_revision, actual_rev, forgotten=False)
                note = mapping_to_note(note_row)

                outcomes: list[MutationOutcome] = []
                for cand in candidates:
                    outcomes.append(self._apply_candidate_in_tx(conn, note, cand))

                if job_id:
                    conn.execute(
                        text(
                            "UPDATE memory_ingest_jobs SET status = 'completed', error_message = '', "
                            "result_json = CAST(:rj AS jsonb), updated_at = NOW() WHERE job_id = :jid"
                        ),
                        {"rj": json.dumps({"extraction_status": "completed", "mutation_count": len(outcomes)}), "jid": job_id},
                    )
                    recompute_space_watermark_in_tx(conn, space_id)
                return IngestOutcome(note=note, extraction_status="completed", mutations=tuple(outcomes), job_id=job_id)
        except StaleSourceRevisionError as stale:
            if job_id:
                with self.store.transaction(space_id) as conn:
                    conn.execute(
                        text("UPDATE memory_ingest_jobs SET status = 'cancelled', error_message = :err, updated_at = NOW() WHERE job_id = :jid"),
                        {"err": str(stale)[:400], "jid": job_id},
                    )
                    recompute_space_watermark_in_tx(conn, space_id)
            fallback = RawNoteRecord(note_id=note_id, space_id=space_id, content="", revision=stale.actual_revision)
            return IngestOutcome(note=fallback, extraction_status="cancelled_stale_revision", job_id=job_id, error_message=str(stale))

    def _find_matching_memory_in_tx(self, conn: Any, space_id: str, cand: ExtractedMemoryCandidate) -> MemoryCardView | None:
        if cand.canonical_key:
            row = conn.execute(
                text(
                    "SELECT * FROM memories WHERE space_id = :sid AND memory_key = :mk AND status = 'active' "
                    "ORDER BY updated_at DESC LIMIT 1"
                ),
                {"sid": space_id, "mk": cand.canonical_key},
            ).mappings().one_or_none()
            if row is not None:
                return mapping_to_card(conn, row)
        if cand.memory_type != "task":
            return None
        cand_assignee = str(cand.payload.get("assignee") or "self")
        cand_round = _extract_round_marker(cand.title + " " + cand.canonical_key)
        rows = conn.execute(
            text("SELECT * FROM memories WHERE space_id = :sid AND memory_type = 'task' AND status = 'active' ORDER BY updated_at DESC LIMIT 100"),
            {"sid": space_id},
        ).mappings().all()
        best: MemoryCardView | None = None
        best_sim = 0.0
        for row in rows:
            card = mapping_to_card(conn, row)
            if str(card.payload.get("assignee") or "self") != cand_assignee:
                continue
            if _extract_round_marker(card.title + " " + card.canonical_key) != cand_round:
                continue
            sim = _title_dice(cand.title, card.title)
            if sim > best_sim:
                best_sim = sim
                best = card
        return best if best_sim >= 0.55 else None

    def _apply_candidate_in_tx(self, conn: Any, note: RawNoteRecord, cand: ExtractedMemoryCandidate) -> MutationOutcome:
        ev = EvidenceRef(note_id=note.note_id, note_revision=note.revision, quote=cand.quote or note.visible_content()[:160])
        payload = dict(cand.payload)
        hint = cand.mutation_hint
        if cand.memory_type == "task" and hint == "upsert" and payload.get("task_status") == "done":
            hint = "cancel_task" if payload.get("close_reason") in ("cancelled", "dropped") else "complete_task"

        existing = self._find_matching_memory_in_tx(conn, note.space_id, cand)
        if existing is None:
            if hint in ("complete_task", "cancel_task"):
                payload["task_status"] = "done"
                payload["close_reason"] = "completed" if hint == "complete_task" else payload.get("close_reason") or "cancelled"
            return create_memory_in_tx(
                self.store,
                conn,
                space_id=note.space_id,
                memory_type=cand.memory_type,
                title=cand.title,
                summary=cand.summary,
                payload=payload,
                canonical_key=cand.canonical_key,
                tags=cand.tags,
                assertion_kind=cand.assertion_kind,
                evidences=(ev,),
                event_time=cand.event_time or note.event_time,
                actor_id=note.user_id,
                origin="ingest_extractor",
                reason=f"Extracted from {note.note_id} rev {note.revision}",
            )

        action = hint if hint in ("complete_task", "cancel_task", "reopen_task") else "update"
        return update_memory_in_tx(
            self.store,
            conn,
            space_id=note.space_id,
            memory_id=existing.memory_id,
            action=action,
            expected_version=existing.version,
            title="" if action != "update" else cand.title,
            summary=cand.summary,
            payload_patch=payload,
            tags=cand.tags,
            evidences=(ev,),
            event_time=cand.event_time or note.event_time,
            actor_id=note.user_id,
            origin="ingest_extractor",
            reason=f"Adjudicated from {note.note_id} rev {note.revision}",
        )

    def record_note(
        self,
        space_id: str,
        content: str,
        *,
        user_id: str = "owner",
        source_type: str = "cli",
        event_time: str = "",
        created_at: str = "",
        idempotency_key: str = "",
        note_id: str = "",
    ) -> IngestOutcome:
        """Enqueue and immediately drain the space queue in strict FIFO order."""
        queued = self.enqueue_note(
            space_id,
            content,
            user_id=user_id,
            source_type=source_type,
            event_time=event_time,
            created_at=created_at,
            idempotency_key=idempotency_key,
            note_id=note_id,
        )
        if queued.extraction_status != "queued":
            return queued
        drained = self.drain_space_queue(space_id)
        for out in drained:
            if out.note.note_id == queued.note.note_id:
                return out
        return queued

    def edit_raw_note(
        self,
        space_id: str,
        note_id: str,
        new_content: str,
        *,
        actor_id: str = "owner",
        re_extract: bool = True,
    ) -> tuple[RawNoteRecord, list[str], IngestOutcome | None]:
        """Conflict 04: Revise note atomically, cascade-invalidate sole-source cards, optionally re-extract."""
        with self.store.transaction(space_id) as conn:
            any_row = conn.execute(text("SELECT * FROM notes WHERE id = :nid FOR UPDATE"), {"nid": note_id}).mappings().one_or_none()
            if any_row is None:
                raise ValueError(f"Note {note_id!r} not found")
            if str(any_row["space_id"]) != space_id:
                raise PermissionDeniedError("Cross-space note edit denied")
            old = mapping_to_note(any_row)
            new_rev = old.revision + 1
            now_iso = beijing_now_iso()
            cleaned = str(new_content or "").strip()
            conn.execute(
                text(
                    "UPDATE notes SET text = :txt, title = :title, summary = :sum, "
                    "revision = :rev, updated_at = :udt WHERE id = :nid"
                ),
                {"txt": cleaned, "title": cleaned[:40], "sum": cleaned[:160], "rev": new_rev, "udt": _as_dt(now_iso), "nid": note_id},
            )
            updated_note = mapping_to_note(conn.execute(text("SELECT * FROM notes WHERE id = :nid"), {"nid": note_id}).mappings().one())
            self.store.sync_note_indexes(conn, updated_note)
            invalidated = cascade_invalidate_note_in_tx(
                self.store, conn, space_id=space_id, note_id=note_id, new_revision=new_rev, actor_id=actor_id
            )

        re_outcome: IngestOutcome | None = None
        if re_extract and updated_note.visible_content():
            extracted = self.extractor.extract_candidates(updated_note.visible_content(), updated_note.event_time)
            re_outcome = self.commit_extracted_candidates(
                space_id=space_id,
                note_id=updated_note.note_id,
                expected_note_revision=updated_note.revision,
                candidates=extracted.candidates,
                actor_id=actor_id,
            )
        return updated_note, invalidated, re_outcome

    def forget_note(
        self,
        space_id: str,
        note_id: str,
        *,
        span_to_forget: str = "",
        actor_id: str = "owner",
    ) -> dict[str, Any]:
        """Full or partial span forgetting with cascading memory & pgvector/FTS revocation."""
        span = str(span_to_forget or "").strip()
        with self.store.transaction(space_id) as conn:
            row = conn.execute(text("SELECT * FROM notes WHERE id = :nid FOR UPDATE"), {"nid": note_id}).mappings().one_or_none()
            if row is None:
                raise ValueError(f"Note {note_id!r} not found")
            if str(row["space_id"]) != space_id:
                raise PermissionDeniedError("Cross-space forget denied")
            old = mapping_to_note(row)
            now_iso = beijing_now_iso()
            now_dt = _as_dt(now_iso)
            dep_rows = conn.execute(
                text(
                    "SELECT DISTINCT m.* FROM memory_sources s JOIN memories m ON m.id = s.memory_id "
                    "WHERE m.space_id = :sid AND s.note_id = :nid AND m.status = 'active'"
                ),
                {"sid": space_id, "nid": note_id},
            ).mappings().all()

            forgotten_mids: list[str] = []
            if not span:
                conn.execute(
                    text(
                        "UPDATE notes SET text = '[FORGOTTEN]', title = '[FORGOTTEN]', summary = '[FORGOTTEN]', "
                        "is_forgotten = true, forgotten_spans_json = '[]'::jsonb, revision = revision + 1, updated_at = :udt "
                        "WHERE id = :nid"
                    ),
                    {"udt": now_dt, "nid": note_id},
                )
                for dr in dep_rows:
                    card = mapping_to_card(conn, dr)
                    conn.execute(
                        text(
                            "UPDATE memories SET status = 'forgotten', title = '[FORGOTTEN]', content = '[FORGOTTEN]', "
                            "normalized_content = '', scope_json = '{}'::jsonb, updated_at = :udt, current_version = current_version + 1 "
                            "WHERE id = :mid"
                        ),
                        {"udt": now_dt, "mid": card.memory_id},
                    )
                    conn.execute(text("DELETE FROM memory_sources WHERE memory_id = :mid"), {"mid": card.memory_id})
                    self.store.sync_memory_indexes(conn, MemoryCardView(**{**card.__dict__, "status": "forgotten"}))
                    forgotten_mids.append(card.memory_id)
            else:
                new_spans = list(dict.fromkeys([*old.forgotten_spans, span]))
                new_text = old.content.replace(span, "[REDACTED]")
                conn.execute(
                    text(
                        "UPDATE notes SET text = :txt, summary = :sum, forgotten_spans_json = CAST(:sp AS jsonb), "
                        "revision = revision + 1, updated_at = :udt WHERE id = :nid"
                    ),
                    {"txt": new_text, "sum": new_text[:160], "sp": json.dumps(new_spans, ensure_ascii=False), "udt": now_dt, "nid": note_id},
                )
                for dr in dep_rows:
                    card = mapping_to_card(conn, dr)
                    blob = card.title + " " + card.summary + " " + json.dumps(card.payload, ensure_ascii=False)
                    if span in blob:
                        conn.execute(
                            text(
                                "UPDATE memories SET status = 'forgotten', title = '[FORGOTTEN]', content = '[FORGOTTEN]', "
                                "normalized_content = '', scope_json = '{}'::jsonb, updated_at = :udt, current_version = current_version + 1 "
                                "WHERE id = :mid"
                            ),
                            {"udt": now_dt, "mid": card.memory_id},
                        )
                        conn.execute(text("DELETE FROM memory_sources WHERE memory_id = :mid"), {"mid": card.memory_id})
                        self.store.sync_memory_indexes(conn, MemoryCardView(**{**card.__dict__, "status": "forgotten"}))
                        forgotten_mids.append(card.memory_id)

            updated_note = mapping_to_note(conn.execute(text("SELECT * FROM notes WHERE id = :nid"), {"nid": note_id}).mappings().one())
            self.store.sync_note_indexes(conn, updated_note)
            return {"note_id": note_id, "revision": updated_note.revision, "forgotten_memory_ids": forgotten_mids}

    def manual_update_memory(
        self,
        space_id: str,
        memory_id: str,
        *,
        expected_version: int,
        action: str = "update",
        title: str = "",
        summary: str = "",
        payload_patch: dict[str, Any] | None = None,
        actor_id: str = "owner",
        lock_for_user: bool = True,
        reason: str = "user_manual_edit",
    ) -> MutationOutcome:
        """Conflict 07: User-direct edit enforcing strict CAS `expected_version` and `user_locked=True`."""
        with self.store.transaction(space_id) as conn:
            return update_memory_in_tx(
                self.store,
                conn,
                space_id=space_id,
                memory_id=memory_id,
                action=action,
                expected_version=expected_version,
                title=title,
                summary=summary,
                payload_patch=payload_patch,
                actor_id=actor_id,
                origin="user_direct",
                lock_for_user=lock_for_user,
                reason=reason,
                enforce_source_revision=False,
            )

    def get_space_watermark(self, space_id: str) -> dict[str, Any]:
        with self.store.read_conn() as conn:
            row = conn.execute(
                text(
                    "SELECT processed_sequence_no, note_watermark, memory_watermark, memory_gap_sequence_no, metadata_json "
                    "FROM spaces WHERE id = :sid"
                ),
                {"sid": space_id},
            ).mappings().one_or_none()
            if row is None:
                return {"space_id": space_id, "note_watermark": 0, "memory_watermark": 0, "memory_gap_sequence_no": None, "has_memory_gap": False, "succeeded_count": 0, "failed_count": 0, "failed_note_ids": []}
            meta = dict(row["metadata_json"] or {})
            return {
                "space_id": space_id,
                "processed_sequence_no": int(row["processed_sequence_no"] or 0),
                "note_watermark": int(row["note_watermark"] or 0),
                "memory_watermark": int(row["memory_watermark"] or 0),
                "memory_gap_sequence_no": int(row["memory_gap_sequence_no"]) if row["memory_gap_sequence_no"] is not None else None,
                "has_memory_gap": row["memory_gap_sequence_no"] is not None,
                "succeeded_count": int(meta.get("succeeded_job_count") or 0),
                "failed_count": int(meta.get("failed_job_count") or 0),
                "failed_note_ids": list(meta.get("failed_note_ids") or []),
            }

    def load_space_fixture(self, space_fixture: dict[str, Any]) -> None:
        """Load a frozen retrieval eval fixture space into PostgreSQL preserving stable IDs and versions."""
        space_id = str(space_fixture["space_id"])
        # Batch-prewarm neural embeddings in 1-2 GPU calls before entering DB transaction
        prewarm_texts: list[str] = []
        for n in space_fixture.get("raw_notes") or []:
            if not bool(n.get("is_forgotten", False)):
                txt = str(n.get("content") or "")
                for sp in n.get("forgotten_spans") or []:
                    if sp:
                        txt = txt.replace(str(sp), "[REDACTED]")
                if txt.strip():
                    prewarm_texts.append(txt)
        for m in space_fixture.get("memories") or []:
            if str(m.get("status") or "active") == "active":
                card_preview = MemoryCardView(
                    memory_id=str(m["memory_id"]),
                    space_id=space_id,
                    memory_type=str(m["memory_type"]),
                    title=str(m.get("title") or ""),
                    summary=str(m.get("summary") or ""),
                    payload=dict(m.get("payload") or {}),
                    tags=tuple(m.get("tags") or ()),
                )
                prewarm_texts.append(card_preview.searchable_text())
        if prewarm_texts:
            self.store.prewarm_embeddings(prewarm_texts, is_query=False)

        with self.store.transaction(space_id) as conn:
            self.store.ensure_space(conn, space_id, source="eval_fixture")
        self.store.clear_space(space_id)

        with self.store.transaction(space_id) as conn:
            self.store.ensure_space(conn, space_id, source="eval_fixture")
            # 1. Insert RawNotes
            for idx, n in enumerate(space_fixture.get("raw_notes") or [], start=1):
                created = str(n.get("created_at") or beijing_now_iso())
                updated = str(n.get("updated_at") or created)
                ev_time = str(n.get("event_time") or created)
                content = str(n.get("content") or "")
                conn.execute(
                    text(
                        """
                        INSERT INTO notes(
                            id, message_id, tenant_id, space_id, created_at, title, note_type, summary, text,
                            metadata_json, enrichment_status, enrichment_attempts, sensitivity, revision, sequence_no, user_id,
                            source_type, is_forgotten, forgotten_spans_json, event_time, updated_at, fts_tokens
                        ) VALUES (
                            :nid, :nid, :tid, :sid, :cdt, :title, 'note', :sum, :txt,
                            '{}'::jsonb, 'ready', 0, 'normal', :rev, :seq, :uid,
                            :stype, :forg, CAST(:spans AS jsonb), :edt, :udt, ''
                        )
                        """
                    ),
                    {
                        "nid": str(n["note_id"]),
                        "tid": self.store.tenant_id,
                        "sid": space_id,
                        "cdt": _as_dt(created),
                        "title": content[:40],
                        "sum": content[:160],
                        "txt": content,
                        "rev": int(n.get("revision") or 1),
                        "seq": idx,
                        "uid": str(n.get("actor_id") or "owner"),
                        "stype": str(n.get("source_type") or "web"),
                        "forg": bool(n.get("is_forgotten", False)),
                        "spans": json.dumps(list(n.get("forgotten_spans") or []), ensure_ascii=False),
                        "edt": _as_dt(ev_time),
                        "udt": _as_dt(updated),
                    },
                )
                note_obj = mapping_to_note(conn.execute(text("SELECT * FROM notes WHERE id = :nid"), {"nid": n["note_id"]}).mappings().one())
                self.store.sync_note_indexes(conn, note_obj)

            # 2. Insert Memories
            for m in space_fixture.get("memories") or []:
                mid = str(m["memory_id"])
                mtype = str(m["memory_type"])
                payload = dict(m.get("payload") or {})
                title = str(m.get("title") or "")
                summary = str(m.get("summary") or "")
                tstatus = payload.get("task_status") if mtype == "task" else None
                scope = {"owner_id": "owner", "access_scope": "owner", "payload": payload}
                created = str(m.get("created_at") or beijing_now_iso())
                updated = str(m.get("updated_at") or created)
                ev_time = str(m.get("event_time") or updated)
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
                            :mid, :tid, :sid, :mtype, :sum, :norm, 0.7, 0.9,
                            :status, :tstatus, :subj, :pred, :obj, :mkey, 'merged-v1',
                            :pol, CAST(:scope AS jsonb), :edt, NULL, :udt,
                            :cdt, :udt, NULL, 0, :ver,
                            :title, :edt, :locked, :akind, :plink, CAST(:tags AS jsonb)
                        )
                        """
                    ),
                    {
                        "mid": mid,
                        "tid": self.store.tenant_id,
                        "sid": space_id,
                        "mtype": mtype,
                        "sum": summary,
                        "norm": normalize_content(summary),
                        "status": str(m.get("status") or "active"),
                        "tstatus": tstatus,
                        "subj": str(payload.get("subject") or payload.get("assignee") or "user"),
                        "pred": str(payload.get("predicate") or mtype),
                        "obj": str(payload.get("value") or payload.get("target") or title),
                        "mkey": str(m.get("canonical_key") or ""),
                        "pol": payload.get("polarity") if mtype == "preference" else None,
                        "scope": json.dumps(scope, ensure_ascii=False),
                        "edt": _as_dt(ev_time),
                        "cdt": _as_dt(created),
                        "udt": _as_dt(updated),
                        "ver": int(m.get("version") or 1),
                        "title": title,
                        "locked": bool(m.get("user_locked", False)),
                        "akind": str(m.get("assertion_kind") or "stated"),
                        "plink": str(m.get("permalink") or ""),
                        "tags": json.dumps(list(m.get("tags") or []), ensure_ascii=False),
                    },
                )
                for ev in m.get("evidences") or []:
                    conn.execute(
                        text(
                            "INSERT INTO memory_sources(memory_id, note_id, relation, created_at, note_revision, quote) "
                            "VALUES (:mid, :nid, 'supported_by', :cdt, :nrev, :quote) ON CONFLICT DO NOTHING"
                        ),
                        {
                            "mid": mid,
                            "nid": str(ev["note_id"]),
                            "cdt": _as_dt(created),
                            "nrev": int(ev.get("note_revision") or 1),
                            "quote": str(ev.get("quote") or ""),
                        },
                    )
                card = mapping_to_card(conn, conn.execute(text("SELECT * FROM memories WHERE id = :mid"), {"mid": mid}).mappings().one())
                self.store.sync_memory_indexes(conn, card)

            # 3. Insert MemoryVersions
            for v in space_fixture.get("memory_versions") or []:
                vid = new_id("ver")
                evs = list(v.get("evidences") or [])
                src_nid = str(evs[-1]["note_id"]) if evs else None
                vpayload = dict(v.get("payload") or {})
                conn.execute(
                    text(
                        """
                        INSERT INTO memory_versions(
                            id, memory_id, version, content, status, task_status, confidence, importance,
                            valid_from, valid_until, reason, source_note_id, created_at,
                            title, payload_json, assertion_kind, actor_id, origin, evidences_json
                        ) VALUES (
                            :vid, :mid, :ver, :sum, :status, :tstatus, 0.9, 0.7,
                            :cdt, NULL, :reason, :src_nid, :cdt,
                            :title, CAST(:pjson AS jsonb), :akind, :actor, :origin, CAST(:ejson AS jsonb)
                        )
                        """
                    ),
                    {
                        "vid": vid,
                        "mid": str(v["memory_id"]),
                        "ver": int(v["version"]),
                        "sum": str(v.get("summary") or ""),
                        "status": str(v.get("status") or "active"),
                        "tstatus": vpayload.get("task_status"),
                        "cdt": _as_dt(str(v.get("created_at") or beijing_now_iso())),
                        "reason": str(v.get("change_reason") or ""),
                        "src_nid": src_nid,
                        "title": str(v.get("title") or ""),
                        "pjson": json.dumps(vpayload, ensure_ascii=False),
                        "akind": str(v.get("assertion_kind") or "stated"),
                        "actor": str(v.get("actor_id") or "owner"),
                        "origin": str(v.get("origin") or "eval_fixture"),
                        "ejson": json.dumps(evs, ensure_ascii=False),
                    },
                )
                for ev in evs:
                    conn.execute(
                        text(
                            "INSERT INTO memory_version_sources(version_id, note_id, created_at) "
                            "VALUES (:vid, :nid, :cdt) ON CONFLICT DO NOTHING"
                        ),
                        {"vid": vid, "nid": str(ev["note_id"]), "cdt": _as_dt(str(v.get("created_at") or beijing_now_iso()))},
                    )
