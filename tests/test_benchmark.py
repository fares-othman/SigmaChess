from unittest import TestCase
from unittest.mock import patch

import chess

from tests.test_hybrid import Sample
from training.compare_engines import compare, summarize


class BenchmarkTest(TestCase):
    def test_measurements_include_incomplete(self):
        report = summarize([(2, True, 0, False), (9, False, 60, True)])
        self.assertEqual(
            report,
            {
                "positions": 2,
                "firstChoice": 1,
                "meanLossCp": 30,
                "medianMs": 5.5,
                "p95Ms": 9,
                "incomplete": 1,
            },
        )
        with self.assertRaises(ValueError):
            summarize([])

    def test_black_loss_and_missing_sample(self):
        board = chess.Board()
        board.push_uci("e2e4")

        class Teacher:
            def __init__(self):
                self.id = {"name": "fixture"}

        with (
            patch("training.compare_engines.sample", return_value=[board]),
            patch(
                "training.compare_engines.rows",
                return_value=[["e7e5", -30, 1], ["a7a6", 10, 0]],
            ),
            patch("training.compare_engines.checked_reply", return_value="a7a6"),
            patch("training.compare_engines.Engine") as starter,
        ):
            report = starter.return_value.analyze.return_value
            report.move = chess.Move.from_uci("e7e5")
            report.timed_out = False
            r = compare({}, Teacher(), Sample(), count=1)
            self.assertEqual(r["black"], 1)
            self.assertEqual(r["results"]["hybrid-1"]["meanLossCp"], 40)
            self.assertEqual(r["results"]["engine_v1"]["firstChoice"], 1)
            with self.assertRaises(ValueError):
                compare({}, Teacher(), Sample(), count=2)
