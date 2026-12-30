"""PostgreSQL-backed memory persistence helpers: note writes, candidate application, edits, forgetting, and CAS."""

from __future__ import annotations

import json
from typing import Any

from sqlalchemy import text

from core.time_tools import beijing_now_iso
from memory.extraction_types import ExtractedMemoryCandidate
from memory.models import PermissionDeniedError, new_id, normalize_content
from memory.pg_evidence_mutations import (
    MutationOutcome,
    cascade_invalidate_note_in_tx,
    create_memory_in_tx,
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


class PostgresMergedMemoryEngine:
    """Transactional persistence operations invoked by the distributed write pipeline and test fixtures."""

    def __init__(self, store: PostgresEvidenceStore) -> None:
        self.store = store

    def insert_note_in_tx(
        self,
        conn: Any,
        space_id: str,
        cleaned: str,
        nid: str,
        seq: int,
        user_id: str,
        source_type: str,
        idempotency_key: str,
        now_iso: str,
        ev_iso: str,
        *,
        tokens: str = "",
    ) -> RawNoteRecord:
        inserted = conn.execute(
            text(
                """
                INSERT INTO notes(
                    id, message_id, tenant_id, space_id, created_at, title, note_type, summary, text,
                    metadata_json, enrichment_status, enrichment_attempts, sensitivity, revision, sequence_no, user_id,
                    source_type, is_forgotten, forgotten_spans_json, event_time, updated_at, fts_tokens
                ) VALUES (
                    :nid, :mid, :tid, :sid, :cdt, :title, 'note', :summary, :txt,
                    '{}'::jsonb, 'ready', 0, 'normal', 1, :seq, :uid,
                    :stype, false, '[]'::jsonb, :edt, :cdt, :tokens
                ) RETURNING *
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
                "tokens": tokens,
            },
        )
        return mapping_to_note(inserted.mappings().one())

    def _find_matching_memory_in_tx(
        self,
        conn: Any,
        space_id: str,
        cand: ExtractedMemoryCandidate,
    ) -> MemoryCardView | None:
        """Match strictly by canonical_key and memory_type; never fuzzy-merge by title similarity."""
        if not cand.canonical_key:
            return None
        row = conn.execute(
            text(
                "SELECT * FROM memories WHERE space_id = :sid AND memory_key = :mk AND memory_type = :kind AND status = 'active' "
                "ORDER BY updated_at DESC LIMIT 1"
            ),
            {"sid": space_id, "mk": cand.canonical_key, "kind": cand.memory_type},
        ).mappings().one_or_none()
        return mapping_to_card(conn, row) if row is not None else None

    def _apply_candidate_in_tx(
        self,
        conn: Any,
        note: RawNoteRecord,
        cand: ExtractedMemoryCandidate,
        existing: MemoryCardView | None,
        *,
        independent: bool = False,
    ) -> MutationOutcome:
        ev = EvidenceRef(note_id=note.note_id, note_revision=note.revision, quote=cand.quote or note.visible_content()[:160])
        payload = dict(cand.payload)
        hint = cand.mutation_hint
        if existing and cand.memory_type == "task" and hint == "upsert":
            payload.pop("task_status", None)
            payload.pop("close_reason", None)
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
            independent=independent,
            tags=cand.tags,
            evidences=(ev,),
            event_time=cand.event_time or note.event_time,
            actor_id=note.user_id,
            origin="ingest_extractor",
            reason=f"Adjudicated from {note.note_id} rev {note.revision}",
        )

    def edit_raw_note(
        self,
        space_id: str,
        note_id: str,
        new_content: str,
        *,
        actor_id: str = "owner",
    ) -> tuple[RawNoteRecord, list[str]]:
        """Revise the source and invalidate dependent snapshots atomically."""
        with self.store.transaction(space_id) as conn:
            any_row = conn.execute(text("SELECT * FROM notes WHERE id = :nid FOR UPDATE"), {"nid": note_id}).mappings().one_or_none()
            if any_row is None:
                raise ValueError(f"Note {note_id!r} not found")
            if str(any_row["space_id"]) != space_id:
                raise PermissionDeniedError("Cross-space note edit denied")
            old = mapping_to_note(any_row)
            if old.is_forgotten:
                raise ValueError("Cannot edit a forgotten note")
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
        return updated_note, invalidated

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
        if span_to_forget and not span:
            raise ValueError("Empty redaction span")
        with self.store.transaction(space_id) as conn:
            row = conn.execute(text("SELECT * FROM notes WHERE id = :nid FOR UPDATE"), {"nid": note_id}).mappings().one_or_none()
            if row is None:
                raise ValueError(f"Note {note_id!r} not found")
            if str(row["space_id"]) != space_id:
                raise PermissionDeniedError("Cross-space forget denied")
            old = mapping_to_note(row)
            visible = old.visible_content()
            if span and (span not in visible or "[REDACTED]" in span):
                raise ValueError("Span not present in visible note")
            if old.is_forgotten:
                return {"note_id": note_id, "revision": old.revision, "forgotten_memory_ids": []}
            masked = visible.replace(span, "[REDACTED]") if span else "[FORGOTTEN]"
            conn.execute(
                text("""UPDATE notes SET text=:txt, title=:title, summary=:summary, is_forgotten=:whole,
                      forgotten_spans_json='[]', revision=revision+1, updated_at=now() WHERE id=:nid"""),
                dict(txt=masked, title=masked[:40], summary=masked[:160], whole=not span, nid=note_id),
            )
            forgotten_mids = cascade_invalidate_note_in_tx(
                self.store, conn, space_id=space_id, note_id=note_id, new_revision=old.revision + 1,
                actor_id=actor_id, forget=True, original=visible, remaining=masked if span else "",
            )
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
        """User-direct edit enforcing strict CAS `expected_version` and `user_locked=True`."""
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

    def load_space_fixture(self, space_fixture: dict[str, Any]) -> None:
        """Load a frozen eval/test fixture space into PostgreSQL preserving stable IDs and versions."""
        space_id = str(space_fixture["space_id"])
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
