"""Match-row serialization is shared by predictions and scoring."""
from typing import Literal
from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import text

BUCKETS = ("0-5", "6-10", "11+")


class Pick(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    innings: int = Field(ge=1, le=2)
    over: int = Field(ge=1, le=20)
    bucket: Literal["0-5", "6-10", "11+"]


def window(state):
    # lastOver advances on a wide or no-ball even if the legal count is unchanged.
    number = state.get("lastOver", 0) + 1
    if state["status"] == "live" and number <= 20:
        return dict(gameNumber=state["game"], innings=state["innings"], over=number, status="open")
    return None


def bucket_index(runs):
    return 0 if runs <= 5 else 1 if runs <= 10 else 2


def award(bucket, runs):
    return (10, 3, 0)[abs(BUCKETS.index(bucket) - bucket_index(runs))]


def entry(row):
    return dict(id=str(row.id), userId=str(row.user_id), matchId=row.match_id,
                gameNumber=row.game_number, innings=row.innings, over=row.number,
                bucket=row.bucket, actualBucket=BUCKETS[bucket_index(row.runs)] if row.status=="settled" else None,
                status=row.status, points=row.points, createdAt=row.created_at)


HISTORY = """SELECT p.*, o.match_id,o.game_number,o.innings,o.number,o.runs FROM predictions p
             JOIN overs o ON p.over_id=o.id WHERE p.user_id=:uid AND o.match_id=:mid"""


def submit(c, mid, uid, pick, game=None):
    state = c.scalar(text("SELECT state FROM matches WHERE id=:mid FOR UPDATE"), dict(mid=mid))
    if state is None:
        raise HTTPException(404, "Unknown match")
    target = window(state)
    if (not target or (game is not None and game != state["game"]) or
            (pick.innings, pick.over) != (target["innings"], target["over"])):
        raise HTTPException(409, "Prediction window closed")
    data = dict(mid=mid, g=state["game"], i=pick.innings, n=pick.over, uid=uid, bucket=pick.bucket)
    c.execute(text("""INSERT INTO overs(match_id,game_number,innings,number)
        VALUES (:mid,:g,:i,:n) ON CONFLICT DO NOTHING"""), data)
    data["oid"] = c.scalar(text("""SELECT id FROM overs WHERE match_id=:mid AND game_number=:g
        AND innings=:i AND number=:n AND status='open' FOR UPDATE"""), data)
    if data["oid"] is None:
        raise HTTPException(409, "Prediction window closed")
    data["pid"] = c.scalar(text("""INSERT INTO predictions(user_id,over_id,bucket)
        VALUES (:uid,:oid,:bucket) ON CONFLICT DO NOTHING RETURNING id"""), data)
    if data["pid"] is None:
        raise HTTPException(409, "Already predicted this over")
    return entry(c.execute(text(HISTORY+" AND p.id=:pid"), data).one())


def settle(c, oid, state):
    args = dict(oid=oid, g=state["game"], i=state["innings"],
                low=award("0-5",state["overRuns"]), middle=award("6-10",state["overRuns"]),
                high=award("11+",state["overRuns"]))
    # Only freshly settled rows contribute, even if this operation is retried.
    changed = c.execute(text("""
        WITH awards AS (
          UPDATE predictions SET status='settled',
            points=CASE bucket WHEN '0-5' THEN :low WHEN '6-10' THEN :middle ELSE :high END
          WHERE over_id=:oid AND status='pending' RETURNING user_id,points
        )
        INSERT INTO leaderboard_entries AS l(match_id,game_number,user_id,points,correct,settled)
        SELECT 'demo',:g,user_id,points,(points=10)::int,1 FROM awards
        ON CONFLICT(match_id,game_number,user_id) DO UPDATE SET
          points=l.points+excluded.points, correct=l.correct+excluded.correct, settled=l.settled+1
        RETURNING user_id"""), args).first() is not None
    if state["status"] != "live":
        c.execute(text("""WITH unused AS (
            UPDATE overs SET status='void' WHERE match_id='demo' AND game_number=:g
              AND innings=:i AND status='open' RETURNING id)
            UPDATE predictions SET status='void',points=0 WHERE status='pending'
              AND over_id IN (SELECT id FROM unused)"""), args)
    return changed


def rankings(c, mid, game):
    rows = c.execute(text("""SELECT l.*,u.name FROM leaderboard_entries l JOIN users u ON u.id=l.user_id
        WHERE l.match_id=:mid AND l.game_number=:g ORDER BY points DESC,correct DESC,user_id"""),
        dict(mid=mid,g=game))
    return [dict(rank=i,userId=str(r.user_id),name=r.name,points=r.points,
                 correctPredictions=r.correct,settledPredictions=r.settled)
            for i,r in enumerate(rows,1)]
