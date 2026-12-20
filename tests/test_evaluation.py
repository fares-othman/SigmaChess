from unittest import TestCase
from random import Random
import chess
from ai.evaluation import breakdown, evaluate, phase
from ai.search import MATE


class EvaluationTests(TestCase):
    def test_color_and_history(self):
        b = chess.Board()
        self.assertEqual(phase(b), 24)
        self.assertEqual(evaluate(b), 0)
        rng = Random(42)
        for _ in range(100):
            if b.is_game_over():
                b.reset()
            b.push(rng.choice(list(b.legal_moves)))
            before = b.fen(), list(b.move_stack)
            self.assertEqual(
                breakdown(b), {k: -v for k, v in breakdown(b.mirror()).items()}
            )
            self.assertEqual((b.fen(), b.move_stack), before)

    def test_pawn_structure(self):
        def term(rank):
            return breakdown(chess.Board(f"7k/8/8/{rank}/P7/8/8/7K w - - 0 1"))["pawns"]

        self.assertGreater(term("1P6"), term("P7"))
        self.assertEqual(term("1p6"), 0)
        self.assertGreater(term("P7"), term("8"))
        self.assertEqual(term("7p"), term("6p1"))

    def test_phase_and_threats(self):
        b = chess.Board("6k1/8/8/3p4/8/8/8/3Q2K1 w - - 0 1")
        self.assertEqual(phase(b), 4)
        terms = breakdown(b)
        self.assertEqual(terms["material"], 800)
        for k in ("threats", "mobility", "center"):
            self.assertGreater(terms[k], 0)
        b.turn = chess.BLACK
        self.assertEqual(terms, breakdown(b))
        b.remove_piece_at(chess.D1)
        self.assertEqual(phase(b), 0)

    def test_shelter_and_bishops(self):
        b = chess.Board()
        b.remove_piece_at(chess.E2)
        self.assertLess(breakdown(b)["king"], 0)
        b.remove_piece_at(chess.C8)
        self.assertGreater(breakdown(b)["bishop_pair"], 0)

    def test_terminal_overrides(self):
        b = chess.Board("7k/6Q1/6K1/8/8/8/8/8 b - - 0 1")
        self.assertEqual(evaluate(b, 3), MATE - 3)
        self.assertEqual(evaluate(b.mirror(), 3), 3 - MATE)
        self.assertEqual(evaluate(chess.Board("7k/5K2/6Q1/8/8/8/8/8 b - - 0 1")), 0)
