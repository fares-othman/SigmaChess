from unittest import TestCase
from .test_phase02 import fixture
from .phase03_05 import filter_month, register
from .phase02 import identities
from .dataset import positions


class TestMonthly(TestCase):
    def test_frozen(self):
        seen, games = set(), set()
        first = filter_month(dict(fixture(i) for i in range(6)), games, seen)
        register(first, games, seen)
        with self.assertRaisesRegex(ValueError, "Duplicate game"):
            register(first, games, seen)
        candidates = dict(fixture(i) for i in range(4, 18))
        second = filter_month(candidates, games, seen)
        self.assertEqual(
            second, filter_month(dict(reversed(list(candidates.items()))), games, seen)
        )
        self.assertEqual(len(second["games"]), 12)
        counts = register(second, games, seen)
        self.assertEqual(counts["white"] + counts["black"], 12)
        self.assertEqual(len(games), 18)

    def test_successor_overlap(self):
        data = filter_month(dict(fixture(i) for i in range(8)), set(), set())
        _, key, _, b = next(positions(data))
        reserved = {list(identities(b))[1]}
        with self.assertRaisesRegex(ValueError, "Overlapping"):
            register(data, set(), reserved.copy())
        self.assertNotIn(key, filter_month(data["games"], set(), reserved)["games"])

    def test_split_tampering(self):
        batch = filter_month(dict(fixture(i) for i in range(8)), set(), set())
        batch["splits"]["train"].pop()
        with self.assertRaisesRegex(ValueError, "Split mismatch"):
            register(batch, set(), set())
