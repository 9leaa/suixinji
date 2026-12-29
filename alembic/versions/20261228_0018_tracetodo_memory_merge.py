"""Extend host PostgreSQL tables for TraceTodo merged memory, revisions, FTS, and FIFO queue."""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "20261228_0018"
down_revision = "20261025_0017"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # 1. Extend notes table for revision tracking, partial/full forgetting, sequence ordering, and CJK FTS
    op.add_column("notes", sa.Column("revision", sa.Integer(), nullable=False, server_default="1"))
    op.add_column("notes", sa.Column("sequence_no", sa.BigInteger(), nullable=False, server_default="0"))
    op.add_column("notes", sa.Column("user_id", sa.String(length=255), nullable=False, server_default="owner"))
    op.add_column("notes", sa.Column("source_type", sa.String(length=64), nullable=False, server_default="cli"))
    op.add_column("notes", sa.Column("is_forgotten", sa.Boolean(), nullable=False, server_default=sa.text("false")))
    op.add_column(
        "notes",
        sa.Column("forgotten_spans_json", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'[]'::jsonb")),
    )
    op.add_column("notes", sa.Column("event_time", sa.DateTime(timezone=True), nullable=True))
    op.add_column("notes", sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("notes", sa.Column("fts_tokens", sa.Text(), nullable=False, server_default=""))
    op.create_index("ix_notes_space_forgotten_created", "notes", ["space_id", "is_forgotten", "created_at"])
    op.execute("CREATE INDEX IF NOT EXISTS ix_notes_fts_tokens_gin ON notes USING gin (to_tsvector('simple', fts_tokens))")

    # 2. Extend memories table for title, event_time, user_locked, assertion_kind, permalink, tags, and CJK FTS
    op.add_column("memories", sa.Column("title", sa.Text(), nullable=True))
    op.add_column("memories", sa.Column("event_time", sa.DateTime(timezone=True), nullable=True))
    op.add_column("memories", sa.Column("user_locked", sa.Boolean(), nullable=False, server_default=sa.text("false")))
    op.add_column("memories", sa.Column("assertion_kind", sa.String(length=32), nullable=False, server_default="stated"))
    op.add_column("memories", sa.Column("permalink", sa.String(length=255), nullable=True))
    op.add_column(
        "memories",
        sa.Column("tags_json", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'[]'::jsonb")),
    )
    op.add_column("memories", sa.Column("fts_title_tokens", sa.Text(), nullable=False, server_default=""))
    op.add_column("memories", sa.Column("fts_body_tokens", sa.Text(), nullable=False, server_default=""))
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_memories_fts_tokens_gin ON memories "
        "USING gin (to_tsvector('simple', coalesce(fts_title_tokens, '') || ' ' || coalesce(fts_body_tokens, '')))"
    )

    # 3. Extend memory_sources for revision-bound evidence provenance
    op.add_column("memory_sources", sa.Column("note_revision", sa.Integer(), nullable=False, server_default="1"))
    op.add_column("memory_sources", sa.Column("quote", sa.Text(), nullable=False, server_default=""))
    op.create_index("ix_memory_sources_note_id", "memory_sources", ["note_id"])

    # 4. Extend memory_versions for full historical payload & evidence snapshots
    op.add_column("memory_versions", sa.Column("title", sa.Text(), nullable=True))
    op.add_column(
        "memory_versions",
        sa.Column("payload_json", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'{}'::jsonb")),
    )
    op.add_column("memory_versions", sa.Column("assertion_kind", sa.String(length=32), nullable=False, server_default="stated"))
    op.add_column("memory_versions", sa.Column("actor_id", sa.String(length=255), nullable=False, server_default="owner"))
    op.add_column("memory_versions", sa.Column("origin", sa.String(length=64), nullable=False, server_default="system"))
    op.add_column(
        "memory_versions",
        sa.Column("evidences_json", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'[]'::jsonb")),
    )

    # 5. Durable per-space FIFO ingest queue & idempotency records
    op.create_table(
        "memory_ingest_jobs",
        sa.Column("job_id", sa.String(length=255), primary_key=True),
        sa.Column("tenant_id", sa.String(length=128), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("space_id", sa.String(length=255), sa.ForeignKey("spaces.id", ondelete="CASCADE"), nullable=False),
        sa.Column("note_id", sa.String(length=255), sa.ForeignKey("notes.id", ondelete="CASCADE"), nullable=False),
        sa.Column("sequence_no", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("actor_id", sa.String(length=255), nullable=False, server_default="owner"),
        sa.Column("idempotency_key", sa.String(length=255), nullable=False, server_default=""),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="queued"),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("error_message", sa.Text(), nullable=False, server_default=""),
        sa.Column("result_json", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_memory_ingest_jobs_fifo", "memory_ingest_jobs", ["space_id", "status", "sequence_no", "created_at"])
    op.create_index("ix_memory_ingest_jobs_note", "memory_ingest_jobs", ["space_id", "note_id"])

    op.create_table(
        "memory_idempotency_records",
        sa.Column("space_id", sa.String(length=255), sa.ForeignKey("spaces.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("idempotency_key", sa.String(length=255), primary_key=True),
        sa.Column("record_id", sa.String(length=255), nullable=False),
        sa.Column("result_json", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )


def downgrade() -> None:
    op.drop_table("memory_idempotency_records")
    op.drop_index("ix_memory_ingest_jobs_note", table_name="memory_ingest_jobs")
    op.drop_index("ix_memory_ingest_jobs_fifo", table_name="memory_ingest_jobs")
    op.drop_table("memory_ingest_jobs")
    for col in ("evidences_json", "origin", "actor_id", "assertion_kind", "payload_json", "title"):
        op.drop_column("memory_versions", col)
    op.drop_index("ix_memory_sources_note_id", table_name="memory_sources")
    for col in ("quote", "note_revision"):
        op.drop_column("memory_sources", col)
    op.execute("DROP INDEX IF EXISTS ix_memories_fts_tokens_gin")
    for col in ("fts_body_tokens", "fts_title_tokens", "tags_json", "permalink", "assertion_kind", "user_locked", "event_time", "title"):
        op.drop_column("memories", col)
    op.execute("DROP INDEX IF EXISTS ix_notes_fts_tokens_gin")
    op.drop_index("ix_notes_space_forgotten_created", table_name="notes")
    for col in ("fts_tokens", "updated_at", "event_time", "forgotten_spans_json", "is_forgotten", "source_type", "user_id", "sequence_no", "revision"):
        op.drop_column("notes", col)
