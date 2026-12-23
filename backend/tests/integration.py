"""Run only on a fresh disposable PostgreSQL database ending in _test."""
from threading import Event, Timer
from alembic import command
from alembic.config import Config
from sqlalchemy import text
from app.config import database
from app.store import deliver, seed
from app.simulator import run

engine = database()
if not engine.url.database.endswith("_test"):
    raise RuntimeError("Refusing non-test database")
with engine.connect() as c:
    if c.scalar(text("SELECT to_regclass('matches')")):
        raise RuntimeError("Requires a fresh database")
command.upgrade(Config("alembic.ini"), "head")
seed(engine)
with engine.connect() as c:
    deliver(c, "6")
    c.rollback()
with engine.begin() as c:
    for n, outcome in enumerate(["Wd","0","4","Nb","1","0","2","1"]+["W"]*10+["6","6","Wd"], 1):
        ball = deliver(c, outcome)
        assert ball["seq"] == n
        if n == 5:
            assert ball["score"]["runRate"] == 14
        if n == 20:
            assert ball["result"] == {"winner":2,"wickets":10}
    assert ball["gameNumber"] == 2
    assert c.scalar(text("SELECT count(*) FROM game_roster")) == 44
    assert c.scalar(text("SELECT runs FROM overs WHERE id=(SELECT over_id FROM balls WHERE seq=1)")) == 10
    assert c.scalar(text("SELECT sum((stats->>'wickets')::int) FROM bowling_stats")) == 10
    assert c.scalar(text("SELECT sum((stats->>'runs')::int) FROM batting_stats")) == 20
    assert c.scalar(text("SELECT pg_try_advisory_lock(92002)"))
    stopped = Event()
    stopped.set()
    try:
        run(engine, stopped, 2.5)
    except RuntimeError as exc:
        assert "already owns" in str(exc)
    else:
        raise AssertionError("Duplicate worker allowed")
    c.execute(text("SELECT pg_advisory_unlock(92002)"))

for seconds in (8, 1):
    engine.dispose()
    seed(engine)
    stop = Event()
    Timer(seconds, stop.set).start()
    run(engine, stop, 2.5)
with engine.connect() as c:
    rows = c.execute(text("""SELECT b.seq,b.occurred_at FROM balls b
        JOIN outbox_events o ON o.match_id=b.match_id AND o.ball_seq=b.seq AND o.payload=b.payload
        JOIN ai_jobs j ON j.match_id=b.match_id AND j.ball_seq=b.seq ORDER BY b.seq""")).all()
    assert [r.seq for r in rows] == list(range(1,27))
    assert c.scalar(text("SELECT last_seq FROM matches")) == 26
    gaps = [(rows[i].occurred_at-rows[i-1].occurred_at).total_seconds() for i in (22,23,24)]
    print("26 contiguous deliveries, matching outbox and jobs. Healthy gaps (seconds)", gaps)
    assert max(gaps) <= 3

# Start two independent Python processes against the same durable state.
import subprocess
import sys

worker = """
import os,sys
sys.path.insert(0,os.getcwd())
from app.config import database
from app.simulator import run
from threading import Event, Timer
stop=Event()
Timer(1.5,stop.set).start()
run(database(),stop,2.5)
"""
for expected in (27, 28):
    subprocess.run([sys.executable, "-c", worker], check=True, timeout=30)
    with engine.connect() as c:
        assert c.scalar(text("SELECT last_seq FROM matches")) == expected
        assert c.scalar(text("SELECT count(*) FROM balls")) == expected
print("Independent process restarts passed at 27 and 28")
from tests.outbox_check import check_outbox
from tests.phase3 import check
check_outbox(engine)
check(engine)
print("Integration passed")
