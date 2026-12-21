from unittest import TestCase

import chess

from .corpus import partition, stable_id
from .phase06_special_positions import extract, phase_of
from .test_phase02 import fixture


class SpecialPositionTests(TestCase):
    def test_opening_and_endgame_classification(self):
        self.assertEqual(phase_of(chess.Board()), "opening")
        endgame = chess.Board("8/8/8/8/8/2k5/8/2K5 w - - 0 40")
        self.assertEqual(phase_of(endgame), "endgame")

    def test_extract_is_reproducible_and_split_safe(self):
        games = dict(fixture(i) for i in range(12))
        data = {
            "games": games,
            "seed": 42,
            "splits": partition(games, 42),
        }
        rows, counts = extract(data, seed=42, per_phase=2)
        again, _ = extract(data, seed=42, per_phase=2)
        self.assertEqual(rows, again)
        self.assertTrue(rows)
        self.assertTrue(all(row["split"] in ("train", "validation", "test") for row in rows))
        self.assertEqual(len({(r["game"], r["phase"], r["fen"]) for r in rows}), len(rows))
        for split in ("train", "validation", "test"):
            for phase in ("opening", "endgame"):
                self.assertLessEqual(counts[split][phase], 2 * sum(
                    key in data["splits"][split] for key in games
                ))

    def test_rejects_split_tampering(self):
        games = dict(fixture(i) for i in range(6))
        data = {"games": games, "seed": 42, "splits": partition(games, 42)}
        data["splits"]["train"].pop()
        with self.assertRaisesRegex(ValueError, "Split mismatch"):
            extract(data)

    def test_rejects_illegal_game_move(self):
        games = dict(fixture(i) for i in range(6))
        key = next(iter(games))
        games[key]["moves"][0] = "e2e5"
        data = {"games": games, "seed": 42, "splits": partition(games, 42)}
        with self.assertRaises(ValueError):
            extract(data)


if __name__ == "__main__":
    import unittest
    unittest.main()
