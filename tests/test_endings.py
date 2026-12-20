from unittest import TestCase
from unittest.mock import patch

import chess

from backend.api import expire
from backend.rules import apply_move, claim_moves, claim_reason


class EndingsTest(TestCase):
    def test_fifty_move_claim_and_mate_priority(self):
        b = chess.Board("7k/8/5KQ1/8/8/8/8/8 w - - 99 80")
        self.assertTrue(b.is_valid())
        self.assertEqual(claim_reason(b, "g6g5"), "fifty-move")
        self.assertIsNone(claim_reason(b, "g6g7"))
        self.assertNotIn("g6g7", claim_moves(b))
        self.assertEqual(b.halfmove_clock, 99)
        b.halfmove_clock = 149
        b.push_uci("g6g7")
        self.assertTrue(b.is_checkmate())

    def test_draw_endings(self):
        for fen, move, reason in [
            ("7k/8/5KQ1/8/8/8/8/8 w - - 0 1", "g6f7", "STALEMATE"),
            ("7k/8/8/8/8/4K3/3r4/8 w - - 0 1", "e3d2", "INSUFFICIENT_MATERIAL"),
            ("7k/8/5KQ1/8/8/8/8/8 w - - 149 80", "g6g5", "SEVENTYFIVE_MOVES"),
        ]:
            b = chess.Board(fen)
            self.assertTrue(b.is_valid())
            after, _ = apply_move(b, b.turn, move, 1000, 999, 0)
            self.assertEqual(after.outcome().termination.name, reason)

    def test_deadline_inclusive_and_mating_material(self):
        for fen, expected in [
            ("7k/8/8/8/4Q3/8/8/K7 w - - 0 1", "1/2-1/2"),
            (chess.STARTING_FEN, "0-1"),
        ]:
            game = {"state": "playing", "deadline": 100}
            board = chess.Board(fen)
            with patch("backend.api.finish") as finish, patch("backend.api.freeze"):
                self.assertFalse(expire(None, game, {}, board, 99))
                self.assertTrue(expire(None, game, {}, board, 100))
                finish.assert_called_once_with(None, game, {}, expected, "timeout", 100)
