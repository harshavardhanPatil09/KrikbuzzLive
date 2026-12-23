"""Durable match storage. Refuse destructive downgrade of game history."""
from alembic import op

revision = "001"
down_revision = None


def upgrade():
    op.execute("""
    CREATE TABLE users (
        id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
        email text UNIQUE NOT NULL CHECK(email=lower(trim(email))),
        password_hash text NOT NULL, name text NOT NULL,
        role text NOT NULL DEFAULT 'fan' CHECK(role IN ('fan','admin')),
        created_at timestamptz NOT NULL DEFAULT now()
    );
    CREATE TABLE teams (id int PRIMARY KEY, name text UNIQUE NOT NULL);
    CREATE TABLE players (
        id int PRIMARY KEY, team_id int NOT NULL REFERENCES teams,
        slot int NOT NULL CHECK(slot BETWEEN 0 AND 10), name text NOT NULL,
        UNIQUE(team_id,slot)
    );
    CREATE TABLE matches (
        id text PRIMARY KEY, last_seq bigint NOT NULL DEFAULT 0 CHECK(last_seq>=0),
        state jsonb NOT NULL, updated_at timestamptz
    );
    CREATE TABLE games (
        match_id text REFERENCES matches, game_number int CHECK(game_number>0),
        team_a int NOT NULL REFERENCES teams, team_b int NOT NULL REFERENCES teams,
        started_at timestamptz DEFAULT now(), ended_at timestamptz, result jsonb,
        PRIMARY KEY(match_id,game_number)
    );
    CREATE TABLE game_roster (
        match_id text, game_number int, player_id int REFERENCES players,
        PRIMARY KEY(match_id,game_number,player_id),
        FOREIGN KEY(match_id,game_number) REFERENCES games
    );
    CREATE TABLE innings (
        match_id text, game_number int, innings int CHECK(innings IN (1,2)),
        score jsonb NOT NULL, status text NOT NULL,
        PRIMARY KEY(match_id,game_number,innings),
        FOREIGN KEY(match_id,game_number) REFERENCES games
    );
    CREATE TABLE overs (
        id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
        match_id text, game_number int, innings int, number int NOT NULL CHECK(number BETWEEN 1 AND 20),
        runs int NOT NULL DEFAULT 0 CHECK(runs>=0),
        legal int NOT NULL DEFAULT 0 CHECK(legal BETWEEN 0 AND 6),
        status text NOT NULL DEFAULT 'open' CHECK(status IN ('open','locked','settled','void')),
        FOREIGN KEY(match_id,game_number,innings) REFERENCES innings,
        UNIQUE(match_id,game_number,innings,number)
    );
    CREATE TABLE balls (
        match_id text REFERENCES matches, seq bigint CHECK(seq>0),
        over_id bigint NOT NULL REFERENCES overs, occurred_at timestamptz NOT NULL,
        payload jsonb NOT NULL, PRIMARY KEY(match_id,seq),
        CHECK((payload->>'seq')::bigint=seq),
        CHECK((payload->>'totalRuns')::int =
              (payload->>'batRuns')::int + (payload->>'extraRuns')::int)
    );
    CREATE INDEX ball_over ON balls(over_id,seq);
    CREATE TABLE outbox_events (
        id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
        match_id text NOT NULL REFERENCES matches, ball_seq bigint,
        event_type text NOT NULL, payload jsonb NOT NULL,
        created_at timestamptz DEFAULT now(), published_at timestamptz,
        attempts int NOT NULL DEFAULT 0,
        FOREIGN KEY(match_id,ball_seq) REFERENCES balls
    );
    CREATE INDEX pending_events ON outbox_events(match_id,id) WHERE published_at IS NULL;
    CREATE TABLE ai_jobs (
        id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
        match_id text NOT NULL, ball_seq bigint NOT NULL, kind text NOT NULL,
        status text NOT NULL DEFAULT 'pending', attempts int NOT NULL DEFAULT 0,
        available_at timestamptz DEFAULT now(), lease_until timestamptz,
        FOREIGN KEY(match_id,ball_seq) REFERENCES balls,
        UNIQUE(match_id,ball_seq,kind)
    );
    CREATE INDEX pending_jobs ON ai_jobs(status,available_at);
    """)
    for table in ("batting_stats", "bowling_stats"):
        op.execute(f"""
        CREATE TABLE {table} (
            match_id text, game_number int, innings int, player_id int,
            stats jsonb NOT NULL CHECK((stats->>'runs')::int>=0 AND (stats->>'balls')::int>=0),
            PRIMARY KEY(match_id,game_number,innings,player_id),
            FOREIGN KEY(match_id,game_number,innings) REFERENCES innings,
            FOREIGN KEY(match_id,game_number,player_id) REFERENCES game_roster
        )""")


def downgrade():
    raise RuntimeError("Restore a pre-migration backup to avoid deleting match history")
