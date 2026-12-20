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

    def test_clock(self):
        from ai.optimized import allocate_ms

        self.assertEqual(allocate_ms(60000, 1000), 2650)
        self.assertEqual(allocate_ms(100, 2000), 20)
        self.assertEqual(allocate_ms(0), 0)
        for args in [(-1,), (5, -2), (5, 0, 0)]:
            with self.assertRaises(ValueError):
                allocate_ms(*args)

    def test_exchanges(self):
        from ai.optimized import exchange

        b = chess.Board("3r2k1/8/8/3p4/8/8/8/3Q2K1 w - - 0 1")
        old = b.fen()
        self.assertEqual(exchange(b, b.parse_uci("d1d5")), -800)
        self.assertEqual(old, b.fen())
        b = chess.Board("7k/P7/8/8/8/8/8/6K1 w - - 0 1")
        self.assertEqual(exchange(b, b.parse_uci("a7a8q")), 800)
        b = chess.Board()
        for m in ("e4", "a6", "e5", "d5"):
            b.push_san(m)
        self.assertEqual(exchange(b, b.parse_uci("e5d6")), 0)

    def test_guards(self):
        from ai.optimized import Tuned

        b = chess.Board()
        policy = Tuned(null=True, lmr=True, futility=True)
        self.assertFalse(Tuned().selective)
        self.assertFalse(policy.try_null(b, 4, -1, 0, 0))
        self.assertTrue(policy.try_null(b, 4, -1, 0, 1))
        self.assertFalse(
            policy.try_null(chess.Board("8/8/4k3/8/8/2P5/6K1/8 w - - 0 1"), 4, -1, 0, 1)
        )
        m = b.parse_uci("b1c3")
        self.assertEqual(policy.reduction(b, m, 3, 4, 0, 1, 1), 1)
        self.assertIsNone(policy.reduction(b, m, 1, 4, 500, 501, 1))
        self.assertEqual(policy.reduction(b, b.parse_uci("d2d4"), 1, 4, 500, 501, 1), 0)

    def test_parallel(self):
        from ai.optimized import parallel
        from ai.advanced import analyze

        white = chess.Board("7k/8/5KQ1/8/8/8/8/8 w - - 0 1")
        for b in [chess.Board(), white, white.mirror()]:
            before = b.fen()
            r = parallel(b, 2, qdepth=1, workers=2)
            self.assertEqual(r.score, analyze(b, 2, qdepth=1).score)
            self.assertEqual(before, b.fen())
            self.assertIn(r.move, b.legal_moves)

    def test_search(self):
        from ai.optimized import Tuned
        from ai.advanced import analyze

        b = chess.Board()
        for move in ("d4", "d5", "c4"):
            b.push_san(move)
            plain = analyze(b, 2, qdepth=2)
            for policy in (Ordering, lambda: Tuned(see=True)):
                r = analyze(b, 2, qdepth=2, policy_factory=policy)
                self.assertEqual(plain.score, r.score)
                self.assertIn(r.move, b.legal_moves)
        r = analyze(
            b,
            4,
            node_limit=5000,
            policy_factory=lambda: Tuned(lmr=True, null=True, futility=True),
        )
        self.assertLessEqual(r.nodes, 5000)
        self.assertIn(r.move, b.legal_moves)

    def test_benchmark(self):
        from ai.optimized import benchmark

        runs = benchmark(chess.Board(), depth=1, qdepth=1)
        self.assertEqual(len(runs), 9)
        self.assertEqual(len({r.score for r in runs.values()}), 1)
