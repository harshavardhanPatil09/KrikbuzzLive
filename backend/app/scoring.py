"""Pure T20 state transitions. Roster slots are zero-based within each team."""
from copy import deepcopy
from random import choices

OUTCOMES = ("0", "1", "2", "3", "4", "6", "W", "Wd", "Nb")
WEIGHTS = (30, 29, 12, 2, 13, 7, 4, 2, 1)


def draw():
    result = choices(OUTCOMES, WEIGHTS)[0]
    return "Nb" + choices("012346", [50, 26, 10, 1, 9, 4])[0] if result == "Nb" else result


def initial(game=1, innings=1, target=None):
    return dict(game=game, innings=innings, target=target, runs=0, wickets=0,
                legal=0, striker=0, partner=1, bowler=6, overRuns=0,
                status="live", result=None,
                batting=[dict(runs=0, balls=0, fours=0, sixes=0, out=False)
                         for _ in range(11)],
                bowling=[dict(runs=0, balls=0, wickets=0) for _ in range(11)])


def snapshot(s):
    runs, balls, target = s["runs"], s["legal"], s["target"]
    remaining = 120 - balls
    chasing = target is not None and remaining and s["status"] == "live"
    return dict(runs=runs, wickets=s["wickets"], legalBalls=balls,
                overs=f"{balls // 6}.{balls % 6}",
                runRate=round(runs * 6 / balls, 2) if balls else 0,
                target=target, requiredRunRate=round((target-runs)*6 / remaining, 2)
                if chasing else None)


def apply(previous, outcome):
    if outcome not in OUTCOMES and outcome not in {"Nb"+x for x in "012346"}:
        raise ValueError("Unsupported delivery")
    if previous["status"] == "innings_end":
        s = initial(previous["game"], 2, previous["runs"] + 1)
    elif previous["status"] == "game_end":
        s = initial(previous["game"] + 1)
    else:
        s = deepcopy(previous)

    wide, nb, wicket = outcome == "Wd", outcome.startswith("Nb"), outcome == "W"
    bat = int(outcome[-1]) if outcome[-1].isdigit() else 0
    extra = int(wide or nb)
    legal = not extra
    over, slot = divmod(s["legal"], 6)
    if slot == 0 and previous.get("lastOver") != over + 1:
        s["overRuns"] = 0
    s["lastOver"] = over + 1
    batter, bowler = s["striker"], s["bowler"]
    a, b = s["batting"][batter], s["bowling"][bowler]
    a["runs"] += bat
    a["balls"] += int(not wide)
    a["fours"] += int(bat == 4)
    a["sixes"] += int(bat == 6)
    a["out"] = wicket
    b["runs"] += bat + extra
    b["balls"] += int(legal)
    b["wickets"] += int(wicket)
    s["runs"] += bat + extra
    s["overRuns"] += bat + extra
    s["legal"] += int(legal)
    s["wickets"] += int(wicket)
    if wicket and s["wickets"] < 10:
        s["striker"] = s["wickets"] + 1
    if bat % 2:
        s["striker"], s["partner"] = s["partner"], s["striker"]
    ended = s["legal"] == 120 or s["wickets"] == 10
    if s["innings"] == 2 and (ended or s["runs"] >= s["target"]):
        s["status"] = "game_end"
        margin = s["target"] - 1 - s["runs"]
        s["result"] = (dict(winner=2, wickets=10-s["wickets"]) if margin < 0
                       else dict(winner=1, runs=margin) if margin else dict(tie=True))
    elif ended:
        s["status"] = "innings_end"
    elif legal and slot == 5:
        s["striker"], s["partner"] = s["partner"], s["striker"]
        s["bowler"] = 6 + (bowler - 5) % 5

    label = ("Bowled" if wicket else "Wide" if wide else f"No-ball, {bat} off the bat"
             if nb else f"{bat} off the bat")
    event = dict(type="ball", matchId="demo", gameNumber=s["game"], innings=s["innings"],
                 over=over+1, ballInOver=slot+1, batRuns=bat, extraRuns=extra,
                 extraType="wide" if wide else "no_ball" if nb else None,
                 totalRuns=bat+extra, isLegal=legal, isWicket=wicket,
                 score=snapshot(s), status=s["status"], result=s["result"],
                 commentary=f"{label}. Score {s['runs']}/{s['wickets']}.",
                 commentarySource="fallback", commentaryStatus="pending")
    return s, event
