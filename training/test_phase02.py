"""Fast fixtures for the independent February split."""

from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory
from unittest import TestCase

import chess

from .corpus import partition, stable_id
from .dataset import positions
from .phase02 import checked, identities, save, separate


def fixture(seed):
    rng = Random(seed)
    b = chess.Board()
    moves = []
    for _ in range(24):
        move = rng.choice(list(b.legal_moves))
        b.push(move)
        moves.append(move.uci())
    return stable_id(moves), {"moves": moves}


class BatchTests(TestCase):
    def test_no_leakage(self):
        old = dict(fixture(i) for i in range(3))
        pilot = dict(games=old, splits=partition(old), seed=42)
        new = dict(fixture(i) for i in range(2, 11))
        batch, audit = separate(pilot, new)
        self.assertEqual(audit["duplicateGamesFromPilot"], 1)
        self.assertEqual(audit["positions"], 8)
        self.assertTrue(old.keys().isdisjoint(batch["games"]))
        self.assertEqual(pilot["splits"], partition(old))
        self.assertEqual(separate(pilot, dict(reversed(list(new.items()))))[0], batch)
        seen = set()
        for data in (pilot, batch):
            for _, _, _, board in positions(data):
                before = board.fen()
                keys = set(identities(board))
                self.assertEqual(board.fen(), before)
                self.assertTrue(keys.isdisjoint(seen))
                seen.update(keys)

    def test_corruption_and_no_overwrite(self):
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            save(folder, "batch", b"first")
            save(folder, "batch", b"first")
            with self.assertRaises(ValueError):
                save(folder, "batch", b"second")
            self.assertEqual((folder / "batch").read_bytes(), b"first")
            with self.assertRaises(ValueError):
                checked(folder / "batch", "0" * 64)
