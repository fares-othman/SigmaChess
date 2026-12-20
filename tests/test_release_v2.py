import chess
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from training.release_v2 import sample, stage, stable_id, check, label, extract


class ReleaseTests(unittest.TestCase):
    def setUp(self):
        self.moves = "e2e4 e7e5 g1f3 b8c6 f1b5 a7a6 b5a4 g8f6 e1g1 f8e7 f1e1 b7b5 a4b3 d7d6 c2c3 e8g8 h2h3 c6b8 d2d4 b8d7".split()
        self.g = stable_id(self.moves)
        self.games = {self.g: dict(moves=self.moves)}
        self.split = {self.g: "validation"}
        self.board = chess.Board()
        for m in self.moves[:16]:
            self.board.push_uci(m)

    def test_frozen(self):
        pin = {self.g: (16, self.board.fen())}
        rows = list(sample(self.games, self.split, pin))
        self.assertEqual(rows, list(sample(self.games, self.split, pin)))
        self.assertEqual(len(rows), 10)
        self.assertEqual(rows[0]["fen"], self.board.fen())
        self.assertEqual({r["split"] for r in rows}, {"validation"})
        self.assertEqual(len({r["fen"] for r in rows}), 10)
        with self.assertRaises(ValueError):
            list(sample(self.games, self.split, {self.g: (16, chess.STARTING_FEN)}))

    def test_integrity(self):
        row = dict(
            game=self.g,
            split="validation",
            fen=self.board.fen(),
            best="h2h3",
            cp=7,
            mate=None,
        )
        seen = set()
        check(row, self.split, seen)
        with self.assertRaises(ValueError):
            check(row, self.split, seen)
        for change in [dict(best="a1a8"), dict(mate=1), dict(split="train")]:
            with self.assertRaises(ValueError):
                check({**row, **change}, self.split, set())
        with self.assertRaises(ValueError):
            list(sample({"bad": self.games[self.g]}, {"bad": "train"}, {}))

    def test_phases(self):
        self.assertEqual(stage(chess.Board(), 0), "opening")
        self.assertEqual(stage(self.board, 25), "middle")
        self.assertEqual(
            stage(chess.Board("8/8/4k3/8/8/2P5/6K1/8 w - - 0 1"), 48), "end"
        )

    def test_workload(self):
        with TemporaryDirectory() as d:
            with self.assertRaises(ValueError):
                label([], None, Path(d))
