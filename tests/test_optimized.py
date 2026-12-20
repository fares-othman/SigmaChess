import unittest
import chess
from ai.optimized import Ordering, MATE


class TestOrdering(unittest.TestCase):
    def setUp(self):
        self.policy = Ordering()

    def ordered(self, b, hint=None, ply=0):
        legal = list(b.legal_moves)
        moves = legal.copy()
        self.policy.order(b, moves, ply, hint)
        self.assertCountEqual(moves, legal)
        return moves

    def test_capture_and_hint(self):
        b = chess.Board("3q2k1/8/8/8/3R3p/8/8/6K1 w - - 0 1")
        self.assertEqual(self.ordered(b)[0].uci(), "d4d8")
        hint = b.parse_uci("g1h1")
        self.assertEqual(self.ordered(b, hint)[0], hint)
        self.policy.cutoff(b, b.parse_uci("d4h4"), 2, 1)
        self.assertFalse(self.policy.history)

    def test_special_moves(self):
        b = chess.Board()
        for m in ("e4", "a6", "e5", "d5"):
            b.push_san(m)
        self.assertTrue(b.is_en_passant(self.ordered(b)[0]))
        b = chess.Board("7k/P7/8/8/8/8/8/6K1 w - - 0 1")
        self.assertEqual(self.ordered(b)[0].promotion, chess.QUEEN)

    def test_history_and_killers(self):
        b = chess.Board()
        a, c, d = map(b.parse_uci, ("a2a3", "c2c3", "d2d3"))
        for move, depth in [(a, 6), (c, 2), (d, 1), (d, 1)]:
            self.policy.cutoff(b, move, depth, 2)
        self.assertEqual(self.ordered(b, ply=2)[:3], [d, c, a])
        self.assertEqual(self.ordered(b, ply=3)[0], a)
        self.assertFalse(Ordering().killers)
        self.assertFalse(Ordering().history)

    def test_windows(self):
        self.assertEqual(self.policy.window(-MATE, MATE, 5), (-MATE + 5, MATE - 6))
        self.assertEqual(self.policy.window(-30, 40, 2), (-30, 40))
        self.assertEqual(self.policy.aspiration(-60), (-95, -25))
