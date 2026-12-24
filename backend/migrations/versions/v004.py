"""Track inference provenance and independently ordered commentary updates."""
from alembic import op

revision = "004"
down_revision = "003"


def upgrade():
    op.execute("""
    ALTER TABLE ai_jobs ADD COLUMN provider text, ADD COLUMN model text,
        ADD COLUMN last_error_redacted text;
    CREATE INDEX commentary_ready ON ai_jobs(id)
        WHERE kind='commentary' AND status IN ('pending','running');
    CREATE UNIQUE INDEX commentary_once ON outbox_events(match_id,ball_seq)
        WHERE event_type='commentary';
    CREATE INDEX commentary_stream ON outbox_events(match_id,id)
        WHERE event_type='commentary';
    CREATE INDEX game_balls ON balls(match_id,(payload->>'gameNumber'),seq);
    """)


def downgrade():
    op.execute("""
    DROP INDEX game_balls, commentary_stream, commentary_once, commentary_ready;
    ALTER TABLE ai_jobs DROP COLUMN provider, DROP COLUMN model, DROP COLUMN last_error_redacted;
    """)
