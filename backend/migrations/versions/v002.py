"""Per-over predictions, game rankings and shared authentication throttles."""
from alembic import op

revision = "002"
down_revision = "001"


def upgrade():
    op.execute("""
    CREATE TABLE predictions (
        id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
        user_id bigint NOT NULL REFERENCES users,
        over_id bigint NOT NULL REFERENCES overs,
        bucket text NOT NULL CHECK (bucket IN ('0-5','6-10','11+')),
        status text NOT NULL DEFAULT 'pending' CHECK(status IN ('pending','settled','void')),
        points smallint CHECK(points IN (0,3,10)),
        created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
        UNIQUE(user_id,over_id),
        CHECK ((status='pending')=(points IS NULL)),
        CHECK (status <> 'void' OR points=0)
    );
    CREATE INDEX predictions_settlement ON predictions(over_id,status);
    CREATE INDEX predictions_history ON predictions(user_id,id DESC);
    CREATE TABLE leaderboard_entries (
        match_id text, game_number int, user_id bigint REFERENCES users,
        points int NOT NULL, correct int NOT NULL, settled int NOT NULL,
        PRIMARY KEY(match_id,game_number,user_id),
        FOREIGN KEY(match_id,game_number) REFERENCES games
    );
    CREATE INDEX rankings ON leaderboard_entries(match_id,game_number,points DESC,correct DESC,user_id);
    CREATE TABLE auth_limits (
        subject text PRIMARY KEY, expires timestamptz NOT NULL, attempts int NOT NULL
    );
    CREATE INDEX auth_expiry ON auth_limits(expires);
    CREATE INDEX board_events ON outbox_events(match_id,ball_seq) WHERE event_type='leaderboard';
    """)


def downgrade():
    raise RuntimeError("Restore a backup to preserve prediction history")
