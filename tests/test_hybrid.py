from unittest import TestCase
from unittest.mock import patch

import chess

from server.hybrid import recommend
from server.search import _Expired
from tests.test_pso import request


class Sample:
    digest = "synthetic"

    def ann(self, b):
        return b.peek().to_square * 10

    def svm(self, b):
        return (9999, 10)


class HybridTest(TestCase):
    def test_review_scale_and_sign(self):
        for moves, played in [([], "a2a3"), (["e2e4"], "h7h6")]:
            req = request(
                task="review", movesUci=moves, playedMove=played, depthPlies=1
            )
            result = recommend(req, Sample())
            expected = 4 * chess.Move.from_uci(played).to_square + 6
            self.assertEqual(result["playedScoreCpWhite"], expected)
            self.assertGreater(result["lossCp"], 0)
            self.assertEqual(result["lossCp"], abs(expected - result["scoreCpWhite"]))
            self.assertNotIn("GA", result["stages"])

    def test_stage_order_and_review(self):
        req = request(task="review", playedMove="a2a3", depthPlies=3)
        r = recommend(req, Sample())
        again = recommend(req, Sample())
        self.assertEqual(r["stages"], again["stages"])
        stages = r["stages"]
        self.assertEqual(len(stages["evaluations"]), 20)
        self.assertIn(stages["initial"][0]["move"], stages["PSO"])
        self.assertIn(req.playedMove, stages["PSO"])
        self.assertEqual(stages["GA"], r["candidates"])
        for name in ("ACO", "GA"):
            self.assertIn(req.playedMove, [row["move"] for row in stages[name]])
            for row in stages[name]:
                self.assertIn(row["move"], stages["PSO"])
                board = req.position()
                for move in row["line"]:
                    board.push_uci(move)
        self.assertGreaterEqual(r["lossCp"], 0)

    def test_deadline_fallback(self):
        r = recommend(request(timeMs=0), Sample())
        self.assertEqual(r["status"], "partial")
        self.assertIsNone(r["bestMove"])
        with patch("server.hybrid.evolve", side_effect=_Expired):
            r = recommend(request(), Sample())
        self.assertEqual(r["status"], "partial")
        self.assertEqual(r["candidates"], r["stages"]["ACO"])

    def test_mate_and_automatic_draw(self):
        moves = ["f2f3", "e7e5", "g2g4"]
        r = recommend(
            request(movesUci=moves, task="review", playedMove="a7a6"), Sample()
        )
        self.assertEqual(r["bestMove"], "d8h4")
        self.assertEqual(r["mate"], {"winner": "black", "plies": 1})
        self.assertIsNone(r["lossCp"])
        r = recommend(request(movesUci=["g1f3", "g8f6", "f3g1", "f6g8"] * 4), Sample())
        self.assertEqual(r["reason"], "fivefold_repetition")
        self.assertIsNone(r["bestMove"])

    def test_validation_only(self):
        from unittest.mock import Mock

        from training.blend import fit

        models = Mock()
        models.ann.return_value = 100
        models.svm.return_value = (20, 0)
        rows = [
            {"split": "test"},
            {"split": "train"},
            {"split": "validation", "fen": chess.STARTING_FEN, "cp": "40"},
        ]
        self.assertEqual(fit(models, rows), {"annWeight": 0.4, "maeCp": 0, "rows": 1})
        with self.assertRaises(ValueError):
            fit(models, rows[:2])
