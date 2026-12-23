import unittest
from app.predictions import award, window
from app.scoring import apply, initial


class Predictions(unittest.TestCase):
    def test_boundaries(self):
        for runs, expected in [(0,[10,3,0]),(5,[10,3,0]),(6,[3,10,3]),
                               (10,[3,10,3]),(11,[0,3,10]),(36,[0,3,10])]:
            self.assertEqual([award(b,runs) for b in ("0-5","6-10","11+")], expected)

    def test_next_window(self):
        for illegal in ("Wd","Nb"):
            s = initial()
            self.assertEqual(window(s)["over"],1)
            s, _ = apply(s, illegal)
            self.assertEqual(window(s)["over"],2)
            for _ in range(6):
                s, _ = apply(s,"0")
            self.assertEqual(window(s)["over"],2)
            for _ in range(109):
                s, _ = apply(s,"0")
            self.assertIsNone(window(s))
