"""Store consented Web Push subscriptions for wicket alerts (Bonus)."""
from alembic import op

revision = "006"
down_revision = "005"


def upgrade():
    op.execute("""
    CREATE TABLE push_subscriptions (
        id bigserial PRIMARY KEY,
        match_id text NOT NULL REFERENCES matches(id),
        user_id bigint NULL REFERENCES users(id) ON DELETE SET NULL,
        endpoint text NOT NULL UNIQUE,
        p256dh text NOT NULL,
        auth text NOT NULL,
        last_wicket_seq bigint NOT NULL DEFAULT 0 CHECK (last_wicket_seq >= 0),
        created_at timestamptz NOT NULL DEFAULT now(),
        last_seen_at timestamptz NOT NULL DEFAULT now()
    );
    CREATE INDEX push_match_idx ON push_subscriptions(match_id);
    """)


def downgrade():
    op.execute("DROP TABLE push_subscriptions;")
