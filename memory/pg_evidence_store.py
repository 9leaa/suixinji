"""PostgreSQL + pgvector single-store persistence for distributed memory.

Operates directly on PostgreSQL tables (`spaces`, `notes`, `note_embeddings`,
`memories`, `memory_sources`, `memory_versions`, `memory_version_sources`,
`memory_vectors`, `memory_relations`, `write_counters`, `write_heads`, `write_events`).
"""

from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime
import json
from typing import Any, Iterator

from sqlalchemy import Engine, create_engine, text
from sqlalchemy.engine import Connection

from core.time_tools import beijing_now_iso, parse_iso_datetime, to_beijing
from memory.fts_tokenizer import tokenize_for_fts
from memory.models import PermissionDeniedError, StaleSourceRevisionError
from memory.semantic_embedder import POOL_MODELS, PluggableEmbedder
from memory.task_quadrants import normalize_task_payload

DEFAULT_EMBED_MODEL = POOL_MODELS["embed"]


def normalize_pg_url(url: str) -> str:
    if url.startswith("postgres://"):
        return "postgresql+psycopg://" + url.removeprefix("postgres://")
    if url.startswith("postgresql://") and "+" not in url.split("://", 1)[0]:
        return "postgresql+psycopg://" + url.removeprefix("postgresql://")
    return url


def _iso_beijing(val: Any) -> str:
    if val is None:
        return ""
    if isinstance(val, datetime):
        return to_beijing(val).replace(microsecond=0).isoformat()
    parsed = parse_iso_datetime(str(val))
    return parsed.replace(microsecond=0).isoformat() if parsed else str(val)


def _as_dt(val: str | datetime | None) -> datetime:
    if isinstance(val, datetime):
        return to_beijing(val)
    parsed = parse_iso_datetime(str(val or ""))
    return parsed if parsed is not None else parse_iso_datetime(beijing_now_iso())  # type: ignore[return-value]


def _vector_literal(vec: list[float]) -> str:
    return "[" + ",".join(f"{float(v):.6f}" for v in vec) + "]"


@dataclass(frozen=True)
class EvidenceRef:
    note_id: str
    note_revision: int = 1
    quote: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {"note_id": self.note_id, "note_revision": int(self.note_revision), "quote": self.quote}


@dataclass(frozen=True)
class RawNoteRecord:
    note_id: str
    space_id: str
    content: str
    user_id: str = "owner"
    source_type: str = "cli"
    revision: int = 1
    sequence_no: int = 0
    is_forgotten: bool = False
    forgotten_spans: tuple[str, ...] = field(default_factory=tuple)
    event_time: str = ""
    created_at: str = ""
    updated_at: str = ""

    def visible_content(self) -> str:
        if self.is_forgotten:
            return ""
        out = self.content
        for span in self.forgotten_spans:
            if span:
                out = out.replace(span, "[REDACTED]")
        return out

    def to_dict(self) -> dict[str, Any]:
        return {
            "note_id": self.note_id,
            "space_id": self.space_id,
            "user_id": self.user_id,
            "content": self.visible_content(),
            "source_type": self.source_type,
            "revision": self.revision,
            "sequence_no": self.sequence_no,
            "is_forgotten": self.is_forgotten,
            "forgotten_span_count": len(self.forgotten_spans),
            "event_time": self.event_time,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }


@dataclass(frozen=True)
class MemoryCardView:
    memory_id: str
    space_id: str
    memory_type: str
    title: str
    summary: str
    payload: dict[str, Any]
    canonical_key: str = ""
    permalink: str = ""
    tags: tuple[str, ...] = field(default_factory=tuple)
    assertion_kind: str = "stated"
    status: str = "active"
    task_status: str | None = None
    version: int = 1
    user_locked: bool = False
    owner_id: str = "owner"
    scope: dict[str, Any] = field(default_factory=dict)
    evidences: tuple[EvidenceRef, ...] = field(default_factory=tuple)
    event_time: str = ""
    created_at: str = ""
    updated_at: str = ""

    def searchable_text(self, *, for_rerank=False) -> str:
        tags = self.tags
        if for_rerank:
            # Internal type markers are not user content. Repeated literal
            # fields (title/summary/event_summary) can otherwise fill the CE
            # context, and a verbatim card cannot share its source's score.
            tags = [tag for tag in tags if tag not in {"episode", "episodic", "fact", "semantic", "task", "preference"}]
        parts = [self.title, self.summary, " ".join(tags)]
        p = self.payload or {}
        if p.get("subject") and self.memory_type != "semantic":
            parts.append(str(p["subject"]))
        if self.memory_type == "task":
            if (description := p.get("description")) and description not in parts:
                parts.append(description)
            if (location := p.get("location")) and location not in parts:
                parts.append(location)
            parts.extend(p.get("related_items") or [])
            parts.extend(p.get("blockers") or [])
            parts.extend(p.get("progress_notes") or [])
            if p.get("priority_reason"):
                parts.append(str(p["priority_reason"]))
            if p.get("assignee") and p.get("assignee") != "self":
                parts.append(str(p["assignee"]))
        elif self.memory_type == "preference":
            parts.append(str(p.get("target") or ""))
            parts.extend(p.get("conditions") or [])
            parts.extend(p.get("exceptions") or [])
            parts.append(str(p.get("details") or ""))
        elif self.memory_type == "semantic":
            parts.extend([str(p.get("subject") or ""), str(p.get("predicate") or ""), str(p.get("value") or "")])
        elif self.memory_type == "episodic":
            parts.extend([str(p.get("event_summary") or ""), str(p.get("location") or ""), str(p.get("outcome") or "")])
        aliases = [str(a).strip() for a in (p.get("search_aliases") or []) if str(a).strip()]
        if aliases:
            parts.extend(aliases[:4] if for_rerank else aliases[:6])
        fields = [str(x) for x in parts if str(x or "").strip()]
        return " | ".join(dict.fromkeys(fields) if for_rerank else fields)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.memory_id,
            "memory_id": self.memory_id,
            "space_id": self.space_id,
            "memory_type": self.memory_type,
            "title": self.title,
            "summary": self.summary,
            "content": self.summary,
            "payload": self.payload,
            "canonical_key": self.canonical_key,
            "permalink": self.permalink,
            "tags": list(self.tags),
            "assertion_kind": self.assertion_kind,
            "status": self.status,
            "task_status": self.task_status,
            "version": self.version,
            "current_version": self.version,
            "user_locked": self.user_locked,
            "owner_id": self.owner_id,
            "scope": self.scope,
            "evidences": [e.to_dict() for e in self.evidences],
            "event_time": self.event_time,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }


def mapping_to_note(row: Any) -> RawNoteRecord:
    spans = row["forgotten_spans_json"]
    if isinstance(spans, str):
        spans = json.loads(spans or "[]")
    return RawNoteRecord(
        note_id=str(row["id"]),
        space_id=str(row["space_id"]),
        user_id=str(row["user_id"] or "owner"),
        content=str(row["text"] or ""),
        source_type=str(row["source_type"] or "cli"),
        revision=int(row["revision"] or 1),
        sequence_no=int(row["sequence_no"] or 0),
        is_forgotten=bool(row["is_forgotten"]),
        forgotten_spans=tuple(spans or ()),
        event_time=_iso_beijing(row["event_time"] or row["created_at"]),
        created_at=_iso_beijing(row["created_at"]),
        updated_at=_iso_beijing(row["updated_at"] or row["created_at"]),
    )


def mappings_to_cards(conn: Connection, rows: list[Any]) -> list[MemoryCardView]:
    """Hydrate one result set in one query, checking live source revisions at read time."""
    if not rows:
        return []
    sources: dict[str, list[Any]] = {}
    for source in conn.execute(text("""
        SELECT s.memory_id,s.note_id,s.note_revision,s.quote
        FROM memory_sources s JOIN notes n ON n.id=s.note_id JOIN memories m ON m.id=s.memory_id
        WHERE s.memory_id = ANY(:ids) AND n.space_id=m.space_id AND NOT n.is_forgotten
          AND s.note_revision=n.revision
        ORDER BY n.event_time,n.sequence_no,s.created_at,s.note_id
    """), {"ids": [r["id"] for r in rows]}).mappings():
        sources.setdefault(source["memory_id"], []).append(source)
    return [mapping_to_card(conn, r, sources.get(r["id"], ())) for r in rows]


def mapping_to_card(conn: Connection, row: Any, src_rows=None) -> MemoryCardView:
    scope = row["scope_json"]
    if isinstance(scope, str):
        scope = json.loads(scope or "{}")
    scope = dict(scope or {})
    payload = dict(scope.get("payload") or {})
    mtype = str(row["memory_type"])
    if not payload and mtype == "task":
        payload = normalize_task_payload({"task_status": row["task_status"] or "todo"})
    elif not payload and mtype == "semantic":
        payload = {
            "subject": row["subject"] or "user",
            "predicate": row["predicate"] or "fact",
            "value": row["object_value"] or row["content"],
        }
    if src_rows is None:
        # Mutation and invalidation code also needs links to superseded revisions.
        src_rows = conn.execute(
            text("SELECT note_id, note_revision, quote FROM memory_sources "
                 "WHERE memory_id = :mid ORDER BY created_at ASC, note_id ASC"),
            {"mid": row["id"]},
        ).mappings().all()
    evidences = tuple(
        EvidenceRef(note_id=str(s["note_id"]), note_revision=int(s["note_revision"] or 1), quote=str(s["quote"] or ""))
        for s in src_rows
    )
    tags = row["tags_json"]
    if isinstance(tags, str):
        tags = json.loads(tags or "[]")
    return MemoryCardView(
        memory_id=str(row["id"]),
        space_id=str(row["space_id"]),
        memory_type=mtype,
        title=str(row["title"] or row["object_value"] or str(row["content"])[:40]),
        summary=str(row["content"]),
        payload=payload,
        canonical_key=str(row["memory_key"] or ""),
        permalink=str(row["permalink"] or ""),
        tags=tuple(tags or ()),
        assertion_kind=str(row["assertion_kind"] or "stated"),
        status=str(row["status"]),
        task_status=row["task_status"],
        version=int(row["current_version"] or 1),
        user_locked=bool(row["user_locked"]),
        owner_id=str(scope.get("owner_id") or "owner"),
        scope=scope,
        evidences=evidences,
        event_time=_iso_beijing(row["event_time"] or row["updated_at"]),
        created_at=_iso_beijing(row["created_at"]),
        updated_at=_iso_beijing(row["updated_at"]),
    )


class PostgresEvidenceStore:
    """Single-DB PostgreSQL + pgvector evidence store bound to a dedicated SQLAlchemy Engine."""

    def __init__(
        self,
        database_url: str,
        *,
        tenant_id: str = "default",
        embedder: Any = None,
        reranker: Any = None,
        engine: Engine | None = None,
    ) -> None:
        self.database_url = normalize_pg_url(database_url)
        self.tenant_id = tenant_id
        self.embedder = embedder if embedder is not None else PluggableEmbedder()
        self.reranker = reranker
        self._owns_engine = engine is None
        self.engine = engine or create_engine(self.database_url, pool_pre_ping=True, future=True)

    @property
    def embed_model_name(self) -> str:
        return str(getattr(self.embedder, "model_tag", None) or getattr(self.embedder, "active_model", None) or DEFAULT_EMBED_MODEL)

    def embed_text(self, text_value: str, *, is_query: bool = False) -> list[float]:
        try:
            return self.embedder.embed(text_value, is_query=is_query)
        except TypeError:
            return self.embedder.embed(text_value)

    def prewarm_embeddings(self, texts: list[str], *, is_query: bool = False) -> None:
        """Batch-embed texts up front to populate the embedder's LRU cache in 1 GPU call."""
        clean = [str(t) for t in texts if str(t or "").strip()]
        if not clean:
            return
        batch_fn = getattr(self.embedder, "embed_batch", None)
        if callable(batch_fn):
            try:
                batch_fn(clean, is_query=is_query)
            except TypeError:
                batch_fn(clean)

    def close(self) -> None:
        if self._owns_engine:
            self.engine.dispose()

    @contextmanager
    def transaction(self, space_id: str | None = None) -> Iterator[Connection]:
        with self.engine.begin() as conn:
            if space_id:
                conn.execute(
                    text("SELECT pg_advisory_xact_lock(hashtext(:k))"),
                    {"k": f"{self.tenant_id}:{space_id}"},
                )
            yield conn

    @contextmanager
    def read_conn(self) -> Iterator[Connection]:
        with self.engine.connect() as conn:
            yield conn

    def ensure_space(self, conn: Connection, space_id: str, *, source: str = "merged") -> None:
        conn.execute(
            text(
                "INSERT INTO tenants(id, name) VALUES (:tid, :name) ON CONFLICT(id) DO NOTHING"
            ),
            {"tid": self.tenant_id, "name": self.tenant_id},
        )
        conn.execute(
            text(
                """
                INSERT INTO spaces(id, tenant_id, source, source_space_id, space_type, metadata_json)
                VALUES (:sid, :tid, :src, :sid, 'merged', '{}'::jsonb)
                ON CONFLICT(id) DO NOTHING
                """
            ),
            {"sid": space_id, "tid": self.tenant_id, "src": source},
        )

    def clear_space(self, space_id: str) -> None:
        """Delete all records for an isolated test/eval space."""
        with self.transaction(space_id) as conn:
            conn.execute(text("DELETE FROM write_events WHERE space_id = :sid"), {"sid": space_id})
            conn.execute(text("DELETE FROM write_heads WHERE space_id = :sid"), {"sid": space_id})
            conn.execute(text("DELETE FROM write_counters WHERE space_id = :sid"), {"sid": space_id})
            conn.execute(text("DELETE FROM memory_relations WHERE space_id = :sid"), {"sid": space_id})
            conn.execute(text("DELETE FROM memories WHERE space_id = :sid"), {"sid": space_id})
            conn.execute(text("DELETE FROM notes WHERE space_id = :sid"), {"sid": space_id})
            conn.execute(text("DELETE FROM inbox_messages WHERE space_id = :sid"), {"sid": space_id})
            conn.execute(text("DELETE FROM tasks WHERE space_id = :sid"), {"sid": space_id})

    def sync_note_indexes(self, conn: Connection, note: RawNoteRecord, *, vector=None) -> None:
        visible = note.visible_content()
        tokens = "" if (note.is_forgotten or not visible.strip()) else tokenize_for_fts(visible)
        conn.execute(
            text("UPDATE notes SET fts_tokens = :toks WHERE id = :nid"),
            {"toks": tokens, "nid": note.note_id},
        )
        if note.is_forgotten or not visible.strip():
            conn.execute(text("DELETE FROM note_embeddings WHERE note_id = :nid"), {"nid": note.note_id})
            return
        vec = vector if vector is not None else self.embed_text(visible, is_query=False)
        self.write_note_vector(conn, note, vec)

    def write_note_vector(self, conn: Connection, note: RawNoteRecord, vec: list[float]) -> None:
        model_name = self.embed_model_name
        conn.execute(
            text("DELETE FROM note_embeddings WHERE note_id = :nid AND model <> :model"),
            {"nid": note.note_id, "model": model_name},
        )
        conn.execute(
            text(
                """
                INSERT INTO note_embeddings(note_id, model, dimensions, embedding, text, metadata_json, created_at)
                VALUES (:nid, :model, :dim, CAST(:vec AS vector), :txt, CAST(:meta AS jsonb), NOW())
                ON CONFLICT(note_id, model) DO UPDATE SET
                    dimensions = EXCLUDED.dimensions,
                    embedding = EXCLUDED.embedding,
                    text = EXCLUDED.text,
                    metadata_json = EXCLUDED.metadata_json
                """
            ),
            {
                "nid": note.note_id,
                "model": model_name,
                "dim": len(vec),
                "vec": _vector_literal(vec),
                "txt": note.visible_content(),
                "meta": json.dumps({"space_id": note.space_id, "revision": note.revision, "is_forgotten": False}, ensure_ascii=False),
            },
        )

    def sync_memory_indexes(self, conn: Connection, card: MemoryCardView, *, vector=None) -> None:
        if card.status != "active":
            conn.execute(
                text("UPDATE memories SET fts_title_tokens = '', fts_body_tokens = '' WHERE id = :mid"),
                {"mid": card.memory_id},
            )
            conn.execute(text("DELETE FROM memory_vectors WHERE memory_id = :mid"), {"mid": card.memory_id})
            return
        searchable = card.searchable_text()
        conn.execute(
            text("UPDATE memories SET fts_title_tokens = :ft, fts_body_tokens = :fb WHERE id = :mid"),
            {"ft": tokenize_for_fts(card.title), "fb": tokenize_for_fts(searchable), "mid": card.memory_id},
        )
        vec = vector if vector is not None else self.embed_text(searchable, is_query=False)
        self.write_memory_vector(conn, card, vec)

    def write_memory_vector(self, conn: Connection, card: MemoryCardView, vec: list[float]) -> None:
        model_name = self.embed_model_name
        now_dt = _as_dt(beijing_now_iso())
        conn.execute(
            text(
                """
                INSERT INTO memory_vectors(
                    memory_id, embedding, model, dimension, content_hash, embedding_version,
                    status, attempt_count, created_at, updated_at
                ) VALUES (:mid, CAST(:vec AS vector), :model, :dim, :ch, 'merged-v1', 'ready', 1, :now, :now)
                ON CONFLICT(memory_id) DO UPDATE SET
                    embedding = EXCLUDED.embedding,
                    model = EXCLUDED.model,
                    dimension = EXCLUDED.dimension,
                    content_hash = EXCLUDED.content_hash,
                    status = 'ready',
                    updated_at = EXCLUDED.updated_at
                """
            ),
            {
                "mid": card.memory_id,
                "vec": _vector_literal(vec),
                "model": model_name,
                "dim": len(vec),
                "ch": str(card.version),
                "now": now_dt,
            },
        )

    def verify_evidences_in_tx(
        self,
        conn: Connection,
        space_id: str,
        evidences: tuple[EvidenceRef, ...],
        *,
        enforce_revision: bool = True,
    ) -> None:
        """Conflict 05: Lock and verify every cited note revision INSIDE the write transaction (`FOR SHARE`)."""
        for ev in evidences:
            row = conn.execute(
                text("SELECT space_id, revision, is_forgotten FROM notes WHERE id = :nid FOR SHARE"),
                {"nid": ev.note_id},
            ).mappings().one_or_none()
            if row is None:
                raise ValueError(f"Evidence note {ev.note_id!r} not found")
            if str(row["space_id"]) != space_id:
                raise PermissionDeniedError("Cross-space source reference denied")
            actual_rev = int(row["revision"] or 1)
            if bool(row["is_forgotten"]):
                raise StaleSourceRevisionError(ev.note_id, ev.note_revision, actual_rev, forgotten=True)
            if enforce_revision and actual_rev != int(ev.note_revision):
                raise StaleSourceRevisionError(ev.note_id, ev.note_revision, actual_rev, forgotten=False)
