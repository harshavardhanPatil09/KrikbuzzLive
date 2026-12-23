import os
from sqlalchemy import text
from psycopg.types.json import Jsonb

from app.scoring import apply, draw, initial, snapshot
from app.predictions import rankings, settle, window

TEAMS = {
    1: ("Pune Comets", "Arin Dev Yash Samar Rishi Kunal Tej Om Neil Vir Ajay"),
    2: ("Kochi Tides", "Ravi Ishaan Zain Aman Jay Kabir Arun Siddh Vikram Raj Arya"),
}


def game_start(c, game):
    c.execute(text("INSERT INTO games(match_id,game_number,team_a,team_b) VALUES ('demo',:g,1,2)"),
              dict(g=game))
    c.execute(text("""INSERT INTO game_roster SELECT 'demo',:g,id FROM players
                      WHERE team_id IN (1,2)"""), dict(g=game))


def save_innings(c, s):
    c.execute(text("""
        INSERT INTO innings VALUES ('demo',:g,:i,:score,:status)
        ON CONFLICT (match_id,game_number,innings) DO UPDATE
        SET score=excluded.score,status=excluded.status"""),
        dict(g=s["game"], i=s["innings"], score=Jsonb(snapshot(s)), status=s["status"]))


def seed(engine):
    email = os.getenv("ADMIN_EMAIL", "").strip().lower()
    password = os.getenv("ADMIN_PASSWORD", "")
    if bool(email) != bool(password) or (email and ("@" not in email or len(password) < 12)):
        raise ValueError("Configure both admin email and a 12+ character password, or neither")
    with engine.begin() as c:
        c.execute(text("SELECT pg_advisory_xact_lock(92001)"))
        if email:
            from argon2 import PasswordHasher
            c.execute(text("""INSERT INTO users(email,password_hash,name,role)
                        VALUES (:email,:hash,'Administrator','admin') ON CONFLICT DO NOTHING"""),
                      dict(email=email, hash=PasswordHasher().hash(password)))
            if c.scalar(text("SELECT role FROM users WHERE email=:email"), dict(email=email)) != "admin":
                raise ValueError("Admin email already assigned to a fan")
        if c.scalar(text("SELECT 1 FROM matches WHERE id='demo'")):
            return
        for team, (name, names) in TEAMS.items():
            c.execute(text("INSERT INTO teams VALUES (:id,:name)"), dict(id=team, name=name))
            c.execute(text("INSERT INTO players VALUES (:id,:team,:slot,:name)"),
                      [dict(id=team*100+slot, team=team, slot=slot, name=player)
                       for slot, player in enumerate(names.split())])
        s = initial()
        c.execute(text("INSERT INTO matches(id,state) VALUES ('demo',:state)"), dict(state=Jsonb(s)))
        game_start(c, 1)
        save_innings(c, s)
        c.execute(text("INSERT INTO overs(match_id,game_number,innings,number) VALUES ('demo',1,1,1)"))


def deliver(c, outcome=None):
    """Caller owns the transaction. Tests can supply a specific outcome."""
    last, previous = c.execute(text(
        "SELECT last_seq,state FROM matches WHERE id='demo' FOR UPDATE")).one()
    s, event = apply(previous, draw() if outcome is None else outcome)
    game, innings = s["game"], s["innings"]
    if previous["game"] != game:
        game_start(c, game)
    save_innings(c, s)
    players = {(team, slot): (pid, name) for pid, team, slot, name in c.execute(
        text("SELECT id,team_id,slot,name FROM players WHERE team_id IN (1,2)"))}
    batter, bowler = previous["striker"], previous["bowler"]
    if previous["status"] != "live":
        batter, bowler = 0, 6
    for role, table, side, slot, stats in (
        ("batter", "batting_stats", innings, batter, s["batting"]),
        ("bowler", "bowling_stats", 3-innings, bowler, s["bowling"]),
    ):
        pid, name = players[side, slot]
        event[role], event[role+"Id"] = name, str(pid)
        c.execute(text(f"""INSERT INTO {table} VALUES ('demo',:g,:i,:pid,:stats)
                        ON CONFLICT (match_id,game_number,innings,player_id)
                        DO UPDATE SET stats=excluded.stats"""),
                  dict(g=game, i=innings, pid=pid, stats=Jsonb(stats[slot])))

    legal = s["legal"] - 6*(event["over"]-1)
    status = "settled" if legal == 6 or s["status"] != "live" else "locked"
    oid = c.scalar(text("""
        INSERT INTO overs(match_id,game_number,innings,number,runs,legal,status)
        VALUES ('demo',:g,:i,:n,:runs,:legal,:status)
        ON CONFLICT (match_id,game_number,innings,number) DO UPDATE
        SET runs=excluded.runs,legal=excluded.legal,status=excluded.status RETURNING id"""),
        dict(g=game, i=innings, n=event["over"], runs=s["overRuns"], legal=legal, status=status))
    now = c.scalar(text("SELECT clock_timestamp()"))
    if s["result"]:
        c.execute(text("""UPDATE games SET result=:result,ended_at=:ts
                          WHERE match_id='demo' AND game_number=:g"""),
                  dict(result=Jsonb(s["result"]), ts=now, g=game))
    changed = status == "settled" and settle(c, oid, s)
    event.update(seq=last+1, occurredAt=now.isoformat(), predictionWindow=window(s))
    args = dict(seq=last+1, payload=Jsonb(event), oid=oid, ts=now, state=Jsonb(s))
    c.execute(text("INSERT INTO balls VALUES ('demo',:seq,:oid,:ts,:payload)"), args)
    c.execute(text("""INSERT INTO outbox_events(match_id,ball_seq,event_type,payload)
                      VALUES ('demo',:seq,'ball',:payload)"""), args)
    if changed:
        board = dict(type="leaderboard", matchId="demo", gameNumber=game,
                     leaderboard=rankings(c, "demo", game))
        c.execute(text("""INSERT INTO outbox_events(match_id,ball_seq,event_type,payload)
                          VALUES ('demo',:seq,'leaderboard',:board)"""),
                  dict(seq=last+1, board=Jsonb(board)))
    c.execute(text("""INSERT INTO ai_jobs(match_id,ball_seq,kind)
                      VALUES ('demo',:seq,'commentary')"""), args)
    c.execute(text("""UPDATE matches SET state=:state,last_seq=:seq,updated_at=:ts
                      WHERE id='demo'"""), args)
    return event


if __name__ == "__main__":
    from app.config import database
    seed(database())
