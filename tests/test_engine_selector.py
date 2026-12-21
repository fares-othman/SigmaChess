import shutil
import unittest
from unittest.mock import patch

import chess

from ai import engine_selector


class EngineSelectorTests(unittest.TestCase):
    def setUp(self):
        self.board = chess.Board()

    def test_sigma_selection(self):
        expected = {"engine": "sigma", "bestMove": "e2e4"}
        with patch.object(engine_selector, "_sigma", return_value=expected) as run:
            self.assertEqual(engine_selector.analyze(self.board, "sigma"), expected)
            run.assert_called_once()

    def test_stockfish_selection(self):
        expected = {"engine": "stockfish", "bestMove": "e2e4"}
        with patch.object(engine_selector, "_stockfish", return_value=expected) as run:
            self.assertEqual(engine_selector.analyze(self.board, "stockfish"), expected)
            run.assert_called_once()

    def test_both_returns_independent_results(self):
        sigma = {"engine": "sigma", "bestMove": "e2e4"}
        stockfish = {"engine": "stockfish", "bestMove": "d2d4"}
        with (
            patch.object(engine_selector, "_sigma", return_value=sigma),
            patch.object(engine_selector, "_stockfish", return_value=stockfish),
        ):
            result = engine_selector.analyze(self.board, "both")
        self.assertEqual(result["sigma"], sigma)
        self.assertEqual(result["stockfish"], stockfish)
        self.assertEqual(result["engine"], "both")
        self.assertNotIn("bestMove", result)

    def test_unknown_engine_rejected(self):
        with self.assertRaises(ValueError):
            engine_selector.analyze(self.board, "unknown")

    def test_invalid_position_rejected(self):
        with self.assertRaises(ValueError):
            engine_selector.analyze(chess.Board("invalid"), "sigma")

    def test_non_positive_time_rejected(self):
        with self.assertRaises(ValueError):
            engine_selector.analyze(self.board, "sigma", time_ms=0)

    @unittest.skipUnless(shutil.which("stockfish"), "Stockfish binary not installed")
    def test_stockfish_runtime_returns_legal_move(self):
        result = engine_selector.analyze(self.board, "stockfish", time_ms=100)
        self.assertEqual(result["engine"], "stockfish")
        self.assertIn(chess.Move.from_uci(result["bestMove"]), self.board.legal_moves)
        self.assertIsInstance(result["scoreCpWhite"], int)


if __name__ == "__main__":
    unittest.main()
