"""Public reads. A snapshot is pinned to a single PostgreSQL MVCC view."""
import json
from contextlib import contextmanager

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import StreamingResponse
from sqlalchemy import text
from app.scoring import snapshot
from app.predictions import window
from app.ai.summary import get_summary

router = APIRouter()
PAGE = 256


@contextmanager
def view(engine):
    with engine.connect().execution_options(isolation_level="REPEATABLE READ") as c:
        yield c


def match(c, mid):
    row = c.execute(text("SELECT last_seq,state FROM matches WHERE id=:mid"),
                    dict(mid=mid)).first()
    if not row:
        raise HTTPException(404, "Unknown match")
    return row


def page(engine, mid, after, high):
    with engine.connect() as c:
        return c.scalars(text("""SELECT payload FROM balls WHERE match_id=:mid
            AND seq>:after AND seq<=:high ORDER BY seq LIMIT :size"""),
            dict(mid=mid, after=after, high=high, size=PAGE)).all()


def describe(c, mid):
    high, s = match(c, mid)
    teams = [dict(id=str(i), name=name) for i, name in c.execute(text("""
        SELECT t.id,t.name FROM games g JOIN teams t ON t.id IN (g.team_a,g.team_b)
        WHERE g.match_id=:mid AND g.game_number=:g ORDER BY t.id"""),
        dict(mid=mid, g=s["game"]))]
    recent = c.scalars(text("""SELECT payload FROM balls WHERE match_id=:mid
        AND seq<=:high ORDER BY seq DESC LIMIT 12"""), dict(mid=mid, high=high)).all()
    return dict(id=mid, gameNumber=s["game"], innings=s["innings"], status=s["status"],
                lastSeq=high, teams=teams, score=snapshot(s), predictionWindow=window(s),
                recentBalls=list(reversed(recent)), result=s["result"])


@router.get("/api/matches")
def matches(request: Request):
    with view(request.app.state.engine) as c:
        ids = c.scalars(text("SELECT id FROM matches ORDER BY id")).all()
        return {"matches": [describe(c, mid) for mid in ids]}


@router.get("/api/matches/{id}")
def details(request: Request, id: str):
    with view(request.app.state.engine) as c:
        return describe(c, id)


@router.get("/api/matches/{id}/balls")
def history(request: Request, id: str, since: int = Query(0, ge=0)):
    engine = request.app.state.engine
    with engine.connect() as c:
        high, _ = match(c, id)
    if since > high:
        raise HTTPException(400, "Future cursor")

    def stream():
        cursor = since
        yield '{"balls":['
        while cursor < high:
            batch = page(engine, id, cursor, high)
            if not batch:
                raise RuntimeError("Incomplete history")
            for event in batch:
                if event["seq"] != cursor + 1:
                    raise RuntimeError("Non-contiguous history")
                yield ("," if cursor > since else "") + json.dumps(event)
                cursor += 1
        yield "]}"
    return StreamingResponse(stream(), media_type="application/json")


@router.get("/api/matches/{id}/scorecard")
def scorecard(request: Request, id: str):
    with view(request.app.state.engine) as c:
        high, s = match(c, id)
        result = dict(matchId=id, gameNumber=s["game"], innings=s["innings"],
                      asOfSeq=high, score=snapshot(s),
                      striker=s["striker"] if s["status"]=="live" else None,
                      bowler=s["bowler"] if s["status"]=="live" else None)
        for key, team in (("batting", s["innings"]), ("bowling", 3-s["innings"])):
            result[key] = [dict(playerId=str(pid), name=name, **s[key][slot])
                           for pid, name, slot in c.execute(text("""
                           SELECT id,name,slot FROM players WHERE team_id=:team ORDER BY slot"""),
                           dict(team=team))]
        return result


@router.get("/api/matches/{id}/summary")
def summary(request: Request, id: str,
            gameNumber: int | None = Query(None, ge=1),
            innings: int | None = Query(None, ge=1, le=2)):
    data = get_summary(request.app.state.engine, id, gameNumber, innings)
    if data is None:
        raise HTTPException(404, "Unknown match")
    return data
