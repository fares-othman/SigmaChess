from random import Random
from unittest import TestCase

from server.aco import recommend
from server.lines import Lines
from tests.test_pso import request


class ColonyTest(TestCase):
    def test_opponent_selects_adverse_reply(self):
        for moves, expected in [([], -50), (["e2e4"], 50)]:
            board = request(movesUci=moves).position()
            tree = Lines(
                board,
                2,
                Random(1),
                float("inf"),
                lambda b: 50 if b.peek().to_square % 2 else -50,
            )
            root = next(iter(board.legal_moves))
            for parity in (0, 1):
                tree.build(
                    root,
                    lambda b, p, moves, parity=parity: next(
                        m for m in moves if m.to_square % 2 == parity
                    ),
                )
            self.assertEqual(tree.rank()[0][0], expected)
            self.assertEqual(len(board.move_stack), len(moves))

    def test_seeded_legal_review(self):
        req = request(task="review", playedMove="a2a3", depthPlies=3)
        a, b = recommend(req, 1), recommend(req, 1)
        for result in (a, b):
            result.pop("elapsedMs")
        self.assertEqual(a, b)
        self.assertIn("a2a3", [r["move"] for r in a["candidates"]])
        for row in a["candidates"]:
            board = req.position()
            for move in row["line"]:
                board.push_uci(move)
            self.assertEqual(len(board.move_stack), 3)

    def test_terminal_and_timeout(self):
        self.assertIsNone(recommend(request(timeMs=0))["bestMove"])
        moves = ["f2f3", "e7e5", "g2g4"]
        self.assertEqual(recommend(request(movesUci=moves))["bestMove"], "d8h4")
        self.assertEqual(
            recommend(request(movesUci=moves + ["d8h4"]))["reason"], "checkmate"
        )
