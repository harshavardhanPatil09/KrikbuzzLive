"""Persist verified three-highlight innings summaries (G2)."""
from alembic import op

revision = "005"
down_revision = "004"


def upgrade():
    op.execute("""
    CREATE TABLE innings_summaries (
        match_id text NOT NULL REFERENCES matches(id),
        game_number integer NOT NULL CHECK (game_number >= 1),
        innings_number integer NOT NULL CHECK (innings_number IN (1, 2)),
        highlights jsonb NOT NULL CHECK (jsonb_array_length(highlights) = 3),
        status text NOT NULL CHECK (status IN ('verified_fallback', 'ai')),
        source_seq bigint NOT NULL CHECK (source_seq >= 0),
        provider text,
        model text,
        generated_at timestamptz NOT NULL DEFAULT now(),
        PRIMARY KEY (match_id, game_number, innings_number)
    );
    """)


def downgrade():
    op.execute("DROP TABLE innings_summaries;")
