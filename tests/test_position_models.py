import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import chess

from server.position_models import (
    PositionModels,
    neural_features,
    svm_features,
    VERSION,
)


class FeaturesTest(unittest.TestCase):
    def test_neural_inputs(self):
        b = chess.Board()
        features = neural_features(b)
        self.assertEqual(len(features), 782)
        self.assertEqual(sum(features[:768]), 32)
        self.assertEqual(features[768:774], [0, 1, 1, 1, 1, 1])
        b.push_uci("e2e4")
        after = neural_features(b)
        self.assertEqual(after[769], -1)
        self.assertEqual(after[774:], [0, 0, 0, 0, 1, 0, 0, 0])
        b.castling_rights = 0
        self.assertEqual(neural_features(b)[770:774], [0, 0, 0, 0])

    def test_margin_inputs_mirror_and_leave_board_unchanged(self):
        b = chess.Board()
        for uci in ["e2e4", "d7d5", "e4d5"]:
            b.push_uci(uci)
        before = b.fen()
        features = svm_features(b)
        self.assertEqual(features[0], 1)
        self.assertEqual(features, [-v for v in svm_features(b.mirror())])
        self.assertEqual(b.fen(), before)

    def test_independent_inference(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "sample.json"
            weights = [0.0] * 782
            weights[769] = 1
            model = {
                "version": VERSION,
                "ann": {
                    "weights": [weights],
                    "bias": [0.0],
                    "out": [25],
                    "intercept": -10,
                },
                "svm": {
                    "weights": [0] * 8 + [1],
                    "intercept": -0.5,
                    "scale": 50,
                    "offset": 5,
                },
            }
            path.write_text(json.dumps(model))
            models = PositionModels(path)
            board = chess.Board()
            self.assertEqual(models.ann(board), 15)
            self.assertEqual(models.svm(board), (0.5, 30))
            board.push_uci("e2e4")
            self.assertEqual(models.ann(board), -10)
            self.assertEqual(models.svm(board), (-1.5, -70))
            path.write_text('{"version":"unknown"}')
            with self.assertRaises(ValueError):
                PositionModels(path)
