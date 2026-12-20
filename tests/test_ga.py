from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory
from unittest import TestCase

import chess

from server.ga import offspring, recommend
from server.lines import Lines
from server.position_models import PositionModels
from server.versions import PILOT_SHA256
from tests.test_pso import request


class EvolutionTest(TestCase):
    def test_illegal_donor_and_mutation(self):
        board = chess.Board()
        tree = Lines(board, 4, Random(7), float("inf"))
        parent = tuple(map(chess.Move.from_uci, ["e2e4", "e7e5", "g1f3", "b8c6"]))
        child = offspring(tree, parent, (parent[0],) * 4)
        self.assertEqual(child[0], parent[0])
        self.assertNotEqual(parent, child)
        for m in child:
            self.assertIn(m, board.legal_moves)
            board.push(m)

    def test_review_both_sides_and_determinism(self):
        for moves, played in [([], "a2a3"), (["e2e4"], "h7h6")]:
            req = request(
                task="review", movesUci=moves, playedMove=played, depthPlies=3
            )
            a, b = recommend(req, 1), recommend(req, 1)
            for result in (a, b):
                result.pop("elapsedMs")
            self.assertEqual(a, b)
            self.assertEqual(a["modelVersion"], "ga-1")
            self.assertEqual(a["generations"], 6)
            self.assertIn(played, [r["move"] for r in a["candidates"]])
            for row in a["candidates"]:
                board = req.position()
                for move in row["line"]:
                    board.push_uci(move)

    def test_timeout_and_mate(self):
        self.assertEqual(recommend(request(timeMs=0))["status"], "partial")
        moves = ["f2f3", "e7e5", "g2g4"]
        self.assertEqual(recommend(request(movesUci=moves))["bestMove"], "d8h4")
        self.assertIsNone(recommend(request(movesUci=moves + ["d8h4"]))["bestMove"])

    def test_modified_weights_rejected(self):
        with TemporaryDirectory() as tmp:
            p = Path(tmp) / "model.json"
            p.write_text('{"version":"sigma-position-1"}')
            with self.assertRaisesRegex(ValueError, "checksum"):
                PositionModels(p, expected_sha256=PILOT_SHA256)

    def test_independent_report(self):
        from unittest.mock import Mock

        from server.ai import compare

        models = Mock(digest="sample")
        models.ann.return_value = 11
        models.svm.return_value = (-1, -30)
        rows = compare(request(depthPlies=1), models)["results"]
        self.assertEqual(
            [r["algorithm"] for r in rows], ["ANN", "SVM", "PSO", "ACO", "GA"]
        )
        self.assertEqual(rows[1]["scoreCpWhite"], -30)
        self.assertTrue(all(r["modelVersion"] for r in rows))
        models.ann.assert_called_once()
        models.svm.assert_called_once()
