"""Reverse evidence lookup, pending reviews and fair per-role dispatch."""

from alembic import op

revision = "20261229_0020"
down_revision = "20261229_0019"


def upgrade():
    op.execute("""
    ALTER TABLE memory_versions ADD COLUMN source_payload_json jsonb;
    CREATE INDEX ix_version_sources_note ON memory_version_sources(note_id, version_id);
    CREATE INDEX ix_versions_source_note ON memory_versions(source_note_id, memory_id);
    CREATE INDEX ix_write_review ON write_events(space_id, seq) WHERE phase='pending_review';
    DROP INDEX ix_write_rescue;
    CREATE INDEX ix_write_rescue ON tasks(task_type, COALESCE(republish_after,created_at), id)
        WHERE status IN ('queued','running') AND task_type IN ('write_extract','write_commit','write_embed');
    """)


def downgrade():
    op.execute("""
    ALTER TABLE memory_versions DROP COLUMN source_payload_json;
    DROP INDEX ix_version_sources_note, ix_versions_source_note, ix_write_review, ix_write_rescue;
    CREATE INDEX ix_write_rescue ON tasks(republish_after, created_at)
        WHERE status IN ('queued','running') AND task_type IN ('write_extract','write_commit','write_embed');
    """)
