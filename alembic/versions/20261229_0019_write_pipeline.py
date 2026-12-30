"""Distributed ingestion for isolated merged spaces."""

from alembic import op

revision = "20261229_0019"
down_revision = "20261228_0018"


def upgrade():
    op.execute("""
    CREATE TABLE write_counters (
        space_id varchar PRIMARY KEY REFERENCES spaces(id) ON DELETE CASCADE,
        received bigint NOT NULL DEFAULT 0
    );
    CREATE TABLE write_heads (
        space_id varchar PRIMARY KEY REFERENCES write_counters(space_id) ON DELETE CASCADE,
        applied bigint NOT NULL DEFAULT 0,
        wakeup_gen bigint NOT NULL DEFAULT 0,
        first_gap bigint
    );
    CREATE TABLE write_events (
        note_id varchar NOT NULL REFERENCES notes(id) ON DELETE CASCADE,
        inbox_id varchar PRIMARY KEY REFERENCES inbox_messages(id),
        space_id varchar NOT NULL REFERENCES write_heads(space_id),
        seq bigint NOT NULL,
        digest varchar NOT NULL,
        revision int NOT NULL,
        phase varchar NOT NULL DEFAULT 'waiting',
        candidates jsonb,
        UNIQUE(space_id, seq), UNIQUE(note_id,revision)
    );
    CREATE INDEX ix_write_unfinished ON write_events(space_id, seq)
      WHERE phase IN ('waiting','extract','ready','commit','failed_ready');
    ALTER TABLE tasks ADD COLUMN republish_after timestamptz;
    CREATE INDEX ix_write_rescue ON tasks (republish_after, created_at)
      WHERE status IN ('queued','running') AND task_type IN ('write_extract','write_commit','write_embed');
    """)


def downgrade():
    op.execute(
        "DROP INDEX ix_write_rescue; ALTER TABLE tasks DROP COLUMN republish_after; DROP TABLE write_events, write_heads, write_counters"
    )
