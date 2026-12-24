"""Read-only, fixed queries. No generated SQL or model-supplied statistics."""
from sqlalchemy import text
from app.reads import match

MISSING = "That information is unavailable in the recorded match."
REFUSAL = "I can only answer questions about recorded play in this simulated match."


def leaders(rows, key):
    high = max((r.stats[key] for r in rows), default=0)
    if not high:
        return f"No {key} recorded yet."
    tied = [r for r in rows if r.stats[key] == high]
    if key == "runs":
        return "Top score: " + ", ".join(f"{r.name} ({high} runs off {r.stats['balls']} balls)" for r in tied) + "."
    return "Most wickets: " + ", ".join(r.name for r in tied) + f" ({high} each)."


def summarize(c, args, plan, score, status, team):
    tool = plan.tool
    if tool == "score":
        return (f"{team} are {score['runs']}/{score['wickets']} in {score['overs']} overs "
                f"({score['legalBalls']} legal balls), run rate {score['runRate']}." +
                (f" Target {score['target']}." if score["target"] else ""))
    if tool == "chase":
        if not score["target"]:
            return "The chase has not started in this innings."
        if status == "game_end":
            margin = score["runs"] - score["target"] + 1
            return ("The match finished tied." if margin == 0 else
                    f"The chase ended at {score['runs']}/{score['wickets']} against a target of {score['target']}.")
        return (f"{team} need {score['target']-score['runs']} runs from {120-score['legalBalls']} balls. "
                f"Required rate {score['requiredRunRate']} per over.")
    if tool == "over":
        row = c.execute(text("""
            SELECT o.number,o.runs,o.legal,o.status,
                sum((b.payload->>'extraRuns')::int) extras,
                count(*) FILTER (WHERE (b.payload->>'isWicket')::boolean) wickets
            FROM overs o JOIN balls b ON b.over_id=o.id
            WHERE o.match_id=:mid AND o.game_number=:g AND o.innings=:i
              AND (o.number=:n OR (:n=0 AND o.status='settled'))
            GROUP BY o.id ORDER BY o.number DESC LIMIT 1"""), dict(args,n=plan.over)).first()
        if not row:
            return MISSING
        return (f"Over {row.number}: {row.runs} runs including {row.extras} extras, "
                f"{row.wickets} wickets, {row.legal} legal balls "
                f"({'complete' if row.status=='settled' else 'in progress'}).")
    if tool == "recent":
        balls = c.scalars(text("""SELECT payload FROM balls WHERE match_id=:mid
            AND payload->>'gameNumber'=:game AND payload->>'innings'=:inn
            ORDER BY seq DESC LIMIT :n"""),dict(args,game=str(args["g"]),inn=str(args["i"]),n=plan.limit)).all()
        return " ".join(f"#{b['seq']} {b['commentary']}" for b in reversed(balls)) or MISSING

    # A game has 22 roster entries. Player stats can span both innings.
    roster = c.execute(text("""SELECT p.id,p.name,p.team_id,t.name team,
              a.stats batting,d.stats bowling
        FROM game_roster r JOIN players p ON p.id=r.player_id JOIN teams t ON t.id=p.team_id
        LEFT JOIN batting_stats a ON (a.match_id,a.game_number,a.player_id)=(r.match_id,r.game_number,p.id)
        LEFT JOIN bowling_stats d ON (d.match_id,d.game_number,d.player_id)=(r.match_id,r.game_number,p.id)
        WHERE r.match_id=:mid AND r.game_number=:g ORDER BY p.id"""),args).all()
    if plan.player:
        roster = [r for r in roster if plan.player in (r.name.casefold(),str(r.id))]
        if len(roster)>1:
            return "Please specify a player ID to disambiguate the name."
        if not roster:
            return MISSING
    if tool == "player":
        if not plan.player:
            return "Please specify a player name or ID."
        r = roster[0]
        a,d = r.batting,r.bowling
        parts = []
        if a and (not plan.innings or r.team_id==plan.innings):
            parts.append(f"{a['runs']} runs off {a['balls']} balls, {a['fours']} fours, {a['sixes']} sixes")
        if d and (not plan.innings or r.team_id!=plan.innings):
            parts.append(f"{d['wickets']} wickets for {d['runs']} runs in {d['balls']} legal balls")
        return f"{r.name}: " + ". ".join(parts) + "." if parts else MISSING
    if plan.team:
        roster = [r for r in roster if plan.team in r.team.casefold().split()]
    if tool == "boundaries":
        bat = [r for r in roster if r.batting and (not plan.innings or r.team_id==plan.innings)]
        if not bat:
            return MISSING
        groups = {}
        for r in bat:
            group = groups.setdefault(r.name if plan.player else r.team,[0,0])
            group[0] += r.batting["fours"]
            group[1] += r.batting["sixes"]
        return " ".join(f"{k}: {f+s} boundaries ({f} fours, {s} sixes)." for k,(f,s) in groups.items())
    bowling = tool == "bowler"
    rows = c.execute(text("""SELECT p.name,s.stats FROM bowling_stats s JOIN players p ON p.id=s.player_id
        WHERE s.match_id=:mid AND s.game_number=:g AND (:scope=0 OR s.innings=:scope) ORDER BY p.id"""
        if bowling else """SELECT p.name,s.stats FROM batting_stats s JOIN players p ON p.id=s.player_id
        WHERE s.match_id=:mid AND s.game_number=:g AND (:scope=0 OR s.innings=:scope) ORDER BY p.id"""),
        dict(args,scope=plan.innings)).all()
    return leaders(rows,"wickets" if bowling else "runs")


def answer(engine, mid, plan, source):
    with engine.connect().execution_options(isolation_level="REPEATABLE READ") as c:
        c.execute(text("SET TRANSACTION READ ONLY"))
        c.execute(text("SET LOCAL statement_timeout='2s'"))
        high, state = match(c,mid)
        game = plan.game or state["game"]
        args = dict(mid=mid,g=game,scope=plan.innings)
        row = c.execute(text("""SELECT i.innings,i.score,i.status,t.name FROM innings i
            JOIN games g USING(match_id,game_number)
            JOIN teams t ON t.id=CASE WHEN i.innings=1 THEN g.team_a ELSE g.team_b END
            WHERE i.match_id=:mid AND i.game_number=:g AND (:scope=0 OR i.innings=:scope)
            ORDER BY i.innings DESC LIMIT 1"""),args).first()
        if plan.tool == "refuse":
            message = REFUSAL
        elif not row:
            message = MISSING
        else:
            args["i"] = row.innings
            message = summarize(c,args,plan,row.score,row.status,row.name)
        return dict(answer=message,asOfSeq=high,gameNumber=game,source=source,tool=plan.tool)
