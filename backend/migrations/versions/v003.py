"""An independent stream of approved chat messages per match."""
from alembic import op

revision = "003"
down_revision = "002"


def upgrade():
    op.execute("""
    CREATE TABLE chat_heads (
        match_id text PRIMARY KEY REFERENCES matches,
        last_id bigint NOT NULL CHECK (last_id > 0)
    );
    CREATE TABLE chat_messages (
        match_id text REFERENCES matches,
        id bigint CHECK(id > 0),
        user_id bigint NOT NULL REFERENCES users,
        display_name text NOT NULL,
        body text NOT NULL CHECK(char_length(body) BETWEEN 1 AND 300),
        created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
        moderation_status text NOT NULL CHECK(moderation_status='approved'),
        provider text NOT NULL, model text NOT NULL,
        PRIMARY KEY(match_id,id)
    );
    CREATE INDEX chat_by_time ON chat_messages(match_id,created_at DESC,id DESC);
    """)


def downgrade():
    raise RuntimeError("Restore a backup to preserve chat history")
