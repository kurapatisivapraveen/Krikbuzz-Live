import unittest
from cricket import next_ball


class ScoreTests(unittest.TestCase):
    def test_extras_and_wicket(self):
        ball = None
        for outcome in [4, "Wd", "Nb", "W"]:
            ball = next_ball(ball, outcome)
        self.assertEqual((ball["seq"], ball["runs"], ball["wickets"]), (4, 6, 1))
        self.assertEqual((ball["overs"], ball["runRate"]), ("0.2", 18))

    def test_new_over(self):
        ball = None
        for _ in range(6):
            ball = next_ball(ball, 1)
        self.assertEqual(ball["overs"], "1.0")
        self.assertEqual(next_ball(ball, 0)["over"], 2)

    def test_loop(self):
        ball = None
        for _ in range(30):
            ball = next_ball(ball, 0)
        self.assertTrue(ball["finished"])
        chase = next_ball(ball, 1)
        self.assertEqual(chase["target"], 1)
        self.assertTrue(chase["finished"])
        restart = next_ball(chase, 4)
        self.assertEqual((restart["game"], restart["innings"], restart["seq"]), (2, 1, 32))
