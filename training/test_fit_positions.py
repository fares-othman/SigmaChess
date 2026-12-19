"""Run with the optional training dependencies installed."""

import tempfile
from pathlib import Path
import unittest
import chess

from .fit_positions import metrics, load
from .train import split_games
import pandas as pd


class ModelEvaluationTest(unittest.TestCase):
    def test_move_choice_is_relative_to_mover(self):
        after_white = chess.Board()
        after_white.push_uci("e2e4")
        after_black = chess.Board()
        rows = [
            (after_white, 100, "a", "e2e4", 1),
            (after_white, 80, "a", "d2d4", 0),
            (after_black, -70, "b", "c7c5", 1),
            (after_black, 30, "b", "e7e5", 0),
        ]
        right = metrics(rows, [4, 1, -2, 3])
        self.assertEqual(right["top1"], 1)
        self.assertEqual(right["lossCp"], 0)
        wrong = metrics(rows, [1, 2, 3, 2])
        self.assertEqual(wrong["top1"], 0)
        self.assertEqual(wrong["lossCp"], 60)
        tied = metrics(rows, [0] * 4)
        self.assertEqual(tied["top1"], 0.5)
        self.assertEqual(tied["lossCp"], 10)
        self.assertEqual(tied, metrics(rows[::-1], [0] * 4))

    def test_reject_partition_overlap(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "labels.csv"
            frame = pd.DataFrame(
                [
                    dict(
                        game=g,
                        split=s,
                        fen=chess.STARTING_FEN,
                        uci="b1c3",
                        cp=12,
                        preferred=1,
                    )
                    for g, s in zip("abca", ["train", "test", "validation", "test"])
                ]
            )
            frame.to_csv(path, index=False)
            with self.assertRaises(ValueError):
                load(path)
            with self.assertRaises(ValueError):
                split_games(frame)
