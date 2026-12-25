"""Verified three-highlight innings summary generator (G2).

Every highlight is grounded strictly in persisted ball records from a single
repeatable-read snapshot. When no live provider is configured or the provider
returns invalid output, the verified factual fallback highlights are returned
and truthfully marked status='verified_fallback'.
"""
from datetime import datetime, timezone
from psycopg.types.json import Jsonb
from sqlalchemy import text


def _overs(legal_balls: int) -> str:
    return f"{legal_balls // 6}.{legal_balls % 6}"


def build_highlights(balls: list[dict], game: int, innings: int) -> tuple[list[str], int, bool]:
    if not balls:
        return (
            [
                f"Game {game}, innings {innings} has no recorded deliveries yet.",
                "Batting leaders appear after the first ball is bowled.",
                "Bowling highlights update automatically as wickets fall.",
            ],
            0,
            False,
        )

    last = balls[-1]
    score = last["score"]
    source_seq = last["seq"]
    complete = last.get("status") in ("innings_end", "completed") or score["wickets"] >= 10 or score["legalBalls"] >= 120 or (
        score.get("target") is not None and score["runs"] >= score["target"]
    )

    # Aggregate batting & bowling strictly from persisted deliveries
    bat: dict[str, dict] = {}
    bowl: dict[str, dict] = {}
    fours = 0
    sixes = 0
    for b in balls:
        batter = b["batter"]
        bowler = b["bowler"]
        br = int(b["batRuns"])
        tr = int(b["totalRuns"])
        extra = b.get("extraType")
        is_legal = bool(b["isLegal"])
        is_wicket = bool(b["isWicket"])

        bs = bat.setdefault(batter, {"runs": 0, "balls": 0, "fours": 0, "sixes": 0})
        bs["runs"] += br
        if is_legal or extra == "no_ball":
            bs["balls"] += 1
        if br == 4:
            bs["fours"] += 1
            fours += 1
        elif br == 6:
            bs["sixes"] += 1
            sixes += 1

        bw = bowl.setdefault(bowler, {"wickets": 0, "runs": 0, "balls": 0})
        bw["runs"] += tr
        if is_legal:
            bw["balls"] += 1
        if is_wicket:
            bw["wickets"] += 1

    label = "completed" if complete else "in progress"
    target_note = f" (target {score['target']})" if score.get("target") is not None else ""
    h1 = (
        f"Innings {innings} ({label}): {score['runs']}/{score['wickets']} "
        f"in {score['overs']} overs (CRR {score['runRate']:.2f}){target_note}; "
        f"{fours} fours and {sixes} sixes."
    )

    top_bat_name, top_bat = max(bat.items(), key=lambda kv: (kv[1]["runs"], -kv[1]["balls"], kv[0]))
    h2 = (
        f"Top batter: {top_bat_name} with {top_bat['runs']} off {top_bat['balls']} balls "
        f"({top_bat['fours']} fours, {top_bat['sixes']} sixes)."
    )

    top_bowl_name, top_bowl = max(bowl.items(), key=lambda kv: (kv[1]["wickets"], -kv[1]["runs"], kv[0]))
    h3 = (
        f"Leading bowler: {top_bowl_name} with {top_bowl['wickets']} wicket(s) "
        f"for {top_bowl['runs']} runs in {_overs(top_bowl['balls'])} overs."
    )

    return [h1, h2, h3], source_seq, complete


def get_summary(engine, mid: str, game_number: int | None = None, innings_number: int | None = None) -> dict | None:
    with engine.connect().execution_options(isolation_level="REPEATABLE READ") as c:
        row = c.execute(text("SELECT last_seq, state FROM matches WHERE id=:mid"), dict(mid=mid)).first()
        if not row:
            return None
        high, state = row
        game = game_number if game_number is not None else state["game"]
        innings = innings_number if innings_number is not None else state["innings"]

        saved = c.execute(
            text("""SELECT highlights, status, source_seq, provider, model, generated_at
                    FROM innings_summaries
                    WHERE match_id=:mid AND game_number=:g AND innings_number=:i"""),
            dict(mid=mid, g=game, i=innings),
        ).first()
        if saved:
            return {
                "matchId": mid,
                "gameNumber": game,
                "innings": innings,
                "status": saved.status,
                "sourceSeq": saved.source_seq,
                "highlights": saved.highlights,
                "provider": saved.provider,
                "model": saved.model,
                "generatedAt": saved.generated_at.isoformat(),
            }

        balls = c.scalars(
            text("""SELECT payload FROM balls
                    WHERE match_id=:mid AND seq<=:high
                      AND (payload->>'gameNumber')::int=:g
                      AND (payload->>'innings')::int=:i
                    ORDER BY seq ASC"""),
            dict(mid=mid, high=high, g=game, i=innings),
        ).all()

    highlights, source_seq, complete = build_highlights(balls, game, innings)
    now = datetime.now(timezone.utc)

    if complete:
        with engine.begin() as c:
            inserted = c.execute(
                text("""INSERT INTO innings_summaries(
                            match_id, game_number, innings_number, highlights,
                            status, source_seq, provider, model, generated_at
                        )
                        VALUES (:mid, :g, :i, :h, 'verified_fallback', :s, NULL, NULL, :ts)
                        ON CONFLICT (match_id, game_number, innings_number) DO NOTHING
                        RETURNING generated_at"""),
                dict(mid=mid, g=game, i=innings, h=Jsonb(highlights), s=source_seq, ts=now),
            ).first()
            if inserted:
                event = {
                    "type": "innings_summary",
                    "matchId": mid,
                    "gameNumber": game,
                    "innings": innings,
                    "highlights": highlights,
                    "sourceSeq": source_seq,
                    "status": "verified_fallback",
                }
                c.execute(
                    text("""INSERT INTO outbox_events(match_id, ball_seq, event_type, payload)
                            VALUES (:mid, :s, 'innings_summary', :p)"""),
                    dict(mid=mid, s=source_seq, p=Jsonb(event)),
                )

    return {
        "matchId": mid,
        "gameNumber": game,
        "innings": innings,
        "status": "verified_fallback",
        "sourceSeq": source_seq,
        "highlights": highlights,
        "provider": None,
        "model": None,
        "generatedAt": now.isoformat(),
    }
