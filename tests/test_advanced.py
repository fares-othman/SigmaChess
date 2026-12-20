import unittest
import chess
from ai.advanced import analyze
from ai.evaluation import static
from ai.search import MATE, terminal


def reference(b, d, p=0):
    final = terminal(b, p)
    if final is not None:
        return final
    if not d:
        return static(b)
    values = []
    for m in b.legal_moves:
        b.push(m)
        values.append(reference(b, d - 1, p + 1))
        b.pop()
    return (max if b.turn else min)(values)


class AdvancedTests(unittest.TestCase):
    def test_full_width(self):
        b = chess.Board()
        for move in ("e4", "e5", "Nf3"):
            b.push_san(move)
            expected = reference(b, 2)
            for size in (0, 1, 500):
                r = analyze(b, 2, qdepth=0, capacity=size)
                self.assertEqual(r.score, expected)
                copy = b.copy()
                for m in r.pv:
                    self.assertIn(m, copy.legal_moves)
                    copy.push(m)
                self.assertEqual(static(copy), expected)

    def test_mate_and_repetition(self):
        white = chess.Board("7k/8/5KQ1/8/8/8/8/8 w - - 0 1")
        for b, sign in [(white, 1), (white.mirror(), -1)]:
            r = analyze(b, 2)
            self.assertEqual(r.score, sign * (MATE - 1))
            b.push(r.move)
            self.assertTrue(b.is_checkmate())
            self.assertIsNone(analyze(b).move)
        b = chess.Board()
        for m in ["Nf3", "Nf6", "Ng1", "Ng8"] * 4:
            b.push_san(m)
        self.assertEqual(analyze(b).score, 0)
        self.assertIsNone(analyze(b).move)

    def test_budget(self):
        b = chess.Board()
        b.push_san("e4")
        before = b.copy()
        first = analyze(b, 1)
        r = analyze(b, 4, node_limit=first.nodes + 2)
        self.assertEqual((r.completed_depth, r.pv, r.score), (1, first.pv, first.score))
        self.assertTrue(r.stopped)
        for kw in [dict(time_ms=0), dict(node_limit=0)]:
            r = analyze(b, **kw)
            self.assertIn(r.move, b.legal_moves)
            self.assertIsNone(r.score)
        self.assertEqual(b.move_stack, before.move_stack)
        self.assertEqual(b.fen(), before.fen())

    def test_poisoned_pawn(self):
        b = chess.Board("3r2k1/8/8/3p4/8/8/8/3Q2K1 w - - 0 1")
        self.assertEqual(analyze(b, 1, qdepth=0).move.uci(), "d1d5")
        self.assertNotEqual(analyze(b, 1, qdepth=3).move.uci(), "d1d5")

    def test_table(self):
        b = chess.Board()
        cached = analyze(b, 3)
        self.assertGreater(cached.hits, 0)
        self.assertEqual(cached.score, analyze(b, 3, capacity=0).score)

    def test_invalid(self):
        for kw in [
            dict(depth=0),
            dict(qdepth=-1),
            dict(time_ms=float("nan")),
            dict(node_limit=-1),
        ]:
            with self.assertRaises(ValueError):
                analyze(chess.Board(), **kw)

    def test_positional_terms(self):
        from ai.evaluation import breakdown

        for fen, term in [
            ("7k/8/8/3N4/2P5/8/8/7K w - - 0 1", "outposts"),
            ("7k/2P5/8/8/8/8/8/7K w - - 0 1", "promotion"),
            ("7k/R7/8/8/8/8/8/7K w - - 0 1", "rook_activity"),
            ("7k/8/8/8/pp6/8/2P5/7K w - - 0 1", "backward"),
        ]:
            b = chess.Board(fen)
            self.assertNotEqual(breakdown(b)[term], 0)
            self.assertEqual(breakdown(b)[term], -breakdown(b.mirror())[term])
