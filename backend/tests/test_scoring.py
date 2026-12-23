import unittest
from app.scoring import initial, apply, snapshot


def play(outcomes, state=None):
    s = state or initial()
    for outcome in outcomes:
        s, event = apply(s, outcome)
    return s, event


class Scoring(unittest.TestCase):
    def test_example(self):
        s, e = play(["Wd","0","4","Nb","1"])
        self.assertEqual((s["runs"], s["legal"], e["score"]["overs"], e["score"]["runRate"]),
                         (7,3,"0.3",14))
        self.assertEqual(s["batting"][0], dict(runs=5, balls=4, fours=1, sixes=0, out=False))
        self.assertEqual(s["bowling"][6], dict(runs=7, balls=3, wickets=0))
        self.assertEqual(s["striker"], 1)
        s, _ = play(["0","2","1"], s)
        self.assertEqual((s["overRuns"],s["striker"],s["bowler"]), (10,1,7))

    def test_illegal(self):
        s, e = play(["Wd","Nb3","Wd"])
        self.assertEqual((s["runs"],s["legal"],s["striker"],e["ballInOver"]), (6,0,1,1))
        self.assertEqual(snapshot(s)["runRate"], 0)
        s, e = play(["0"]*6+["Wd","Wd"], s)
        self.assertEqual((s["overRuns"],e["over"],e["ballInOver"]), (2,2,1))

    def test_wicket(self):
        s, _ = play(["0"]*5+["W"])
        self.assertEqual((s["striker"],s["partner"],s["bowling"][6]["wickets"]), (1,2,1))
        self.assertTrue(s["batting"][0]["out"])

    def test_full_game(self):
        s, e = play(["0"]*120)
        self.assertEqual(e["score"]["overs"],"20.0")
        self.assertEqual([p["balls"] for p in s["bowling"][6:]], [24]*5)
        s, _ = play(["0"]*120, s)
        self.assertEqual(s["result"], {"tie":True})
        s, e = apply(s, "6")
        self.assertEqual((e["gameNumber"],s["runs"],s["innings"]), (2,6,1))

    def test_all_out_chase(self):
        s, _ = play(["W"]*10)
        self.assertEqual(s["status"], "innings_end")
        for extra in ("Wd","Nb"):
            chase, e = apply(s, extra)
            self.assertEqual(chase["result"], {"winner":2,"wickets":10})
            self.assertEqual(e["score"]["legalBalls"],0)
            self.assertIsNone(e["score"]["requiredRunRate"])
        s, _ = play(["4"]+["W"]*20)
        self.assertEqual(s["result"], {"winner":1,"runs":4})

    def test_invalid(self):
        with self.assertRaises(ValueError):
            apply(initial(),"NbW")
