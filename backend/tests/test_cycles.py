import random
import unittest
from app.scoring import apply, initial, OUTCOMES, WEIGHTS


class Cycles(unittest.TestCase):
    def test_twenty_games_reconcile(self):
        rng = random.Random(24)
        state = initial()
        for game in range(1, 21):
            for innings in (1, 2):
                runs = wickets = legal = over_runs = 0
                last_bowler = None
                for attempt in range(400):
                    outcome = rng.choices(OUTCOMES, WEIGHTS)[0]
                    if outcome == "Nb":
                        outcome += rng.choice("012346")
                    state, ball = apply(state, outcome)
                    self.assertEqual((state["game"], state["innings"]), (game, innings))
                    self.assertEqual((ball["over"],ball["ballInOver"]), (legal//6+1,legal%6+1))
                    runs += ball["totalRuns"]
                    over_runs += ball["totalRuns"]
                    wickets += int(ball["isWicket"])
                    legal += int(ball["isLegal"])
                    self.assertEqual((state["runs"],state["wickets"],state["legal"]), (runs,wickets,legal))
                    self.assertEqual(state["overRuns"], over_runs)
                    bowlers = state["bowling"]
                    self.assertEqual(sum(p["runs"] for p in bowlers), runs)
                    self.assertEqual(sum(p["balls"] for p in bowlers), legal)
                    self.assertEqual(sum(p["wickets"] for p in bowlers), wickets)
                    self.assertLessEqual(max(p["balls"] for p in bowlers), 24)
                    self.assertEqual(sum(p["out"] for p in state["batting"]), wickets)
                    if state["status"] != "live":
                        self.assertTrue(wickets == 10 or legal == 120 or
                                        (innings == 2 and runs >= state["target"]))
                        break
                    if ball["isLegal"] and legal % 6 == 0:
                        over_runs = 0
                        self.assertNotEqual(state["bowler"], last_bowler)
                    last_bowler = state["bowler"]
                    for role in ("striker", "partner"):
                        self.assertFalse(state["batting"][state[role]]["out"])
                else:
                    self.fail("Innings did not finish")
