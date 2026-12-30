"""Explain pending writes and index per-subject profile lookups."""

from alembic import op

revision = "20261229_0021"
down_revision = "20261229_0020"


def upgrade():
    op.execute("""
        ALTER TABLE write_events ADD COLUMN review_reason varchar(64);
        CREATE INDEX ix_memory_live_subject ON memories(space_id,lower(subject),event_time DESC)
            WHERE status='active' AND memory_type IN ('semantic','preference');
    """)


def downgrade():
    op.execute("""
        DROP INDEX ix_memory_live_subject;
        ALTER TABLE write_events DROP COLUMN review_reason;
    """)
