import chess
from unittest import TestCase
from ai.hybrid_v2 import ablate, recommend, COMPONENTS
from ai.search import MATE


class Fixture:
    data = dict(winner="ANN", weight=0.8)

    def scores(self, b):
        return dict(ANN=50, SVM=-50, NNUE=100)


class HybridTests(TestCase):
    def test_advisors(self):
        b = chess.Board()
        b.push_san("e4")
        old = b.copy()
        a = recommend(b, Fixture(), 2, qdepth=0)
        second = recommend(b, Fixture(), 2, qdepth=0)
        self.assertEqual(a.advisors, second.advisors)
        self.assertEqual(a.search.move, second.search.move)
        self.assertEqual(set(a.advisors), {"PSO", "ACO", "GA"})
        for advice in a.advisors.values():
            for m in advice:
                self.assertIn(chess.Move.from_uci(m), b.legal_moves)
        self.assertEqual(a.search.score, 30)
        self.assertEqual(b.move_stack, old.move_stack)
        self.assertEqual(b.fen(), old.fen())

    def test_knockouts(self):
        b = chess.Board()
        result = ablate(b, Fixture(), depth=1, qdepth=0)
        self.assertEqual(len(result), 8)
        for name in COMPONENTS:
            r = result["without_" + name]
            self.assertNotIn(name, r.advisors)
            self.assertIn(r.search.move, b.legal_moves)
        self.assertEqual(result["without_ANN"].neural, "NNUE")
        self.assertEqual(result["without_ANN"].search.score, 70)
        self.assertEqual(result["without_SVM"].search.score, 50)
        self.assertEqual(result["without_NNUE"].search.score, 30)
        with self.assertRaises(ValueError):
            recommend(b, Fixture(), disabled=["unknown"])

    def test_budget_and_terminal(self):
        b = chess.Board()
        r = recommend(b, Fixture(), time_ms=0)
        self.assertTrue(r.search.stopped)
        self.assertIsNone(r.search.score)
        self.assertEqual(r.evaluations, 0)
        self.assertIn(r.search.move, b.legal_moves)
        b = chess.Board("7k/8/5KQ1/8/8/8/8/8 w - - 0 1")
        for board, sign in [(b.copy(), 1), (b.mirror(), -1)]:
            r = recommend(board, Fixture(), 2)
            self.assertEqual(r.search.score, sign * (MATE - 1))
            board.push(r.search.move)
            self.assertTrue(board.is_checkmate())
            self.assertIsNone(recommend(board, Fixture()).search.move)

    def test_benchmark(self):
        from ai.hybrid_v2 import benchmark

        rows = [
            dict(game=str(i), fen=chess.STARTING_FEN, split="test", best="e2e4")
            for i in range(10)
        ]
        self.assertEqual(len(benchmark(rows, Fixture(), limit=1, depth=1, qdepth=0)), 8)
        with self.assertRaises(ValueError):
            benchmark([dict(rows[0], split="train")], Fixture(), limit=1)
