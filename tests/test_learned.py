from unittest import TestCase
from tempfile import TemporaryDirectory
from pathlib import Path
import chess, json, hashlib, gzip
from ai.learned import Accumulator, Model, VERSION, DIM, active, dense, samples


def net(n):
    return dict(
        weights=[[i % 17 / 70, -i % 11 / 50] for i in range(n)],
        bias=[0.1, 0.2],
        out=[0.3, 0.4],
        offset=0,
    )


class LearnedTests(TestCase):
    def test_incremental(self):
        for fen, line in [
            (chess.STARTING_FEN, "e4 a6 e5 d5 exd6"),
            ("r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1", "O-O O-O-O"),
            ("7k/P7/8/8/8/8/8/7K w - - 0 1", "a8=Q+"),
        ]:
            b = chess.Board(fen)
            weights = net(DIM)
            acc = Accumulator(weights, b)
            for san in line.split():
                b.push_san(san)
                self.assertAlmostEqual(acc.update(b), Accumulator(weights, b).value())
                self.assertLess(max(active(b)), DIM)
            while b.move_stack:
                b.pop()
                self.assertAlmostEqual(acc.update(b), Accumulator(weights, b).value())

    def test_bundle(self):
        b = chess.Board()
        n = len(dense(b))
        obj = dict(
            version=VERSION,
            mean=[0] * n,
            scale=[1] * n,
            winner="ANN",
            weight=0.75,
            ANN=net(n),
            NNUE=net(DIM),
            SVM=dict(weights=[0] * n, bias=0.1),
        )
        with TemporaryDirectory() as d:
            path = Path(d) / "net.json"
            path.write_text(json.dumps(obj))
            with self.assertRaises(ValueError):
                Model(path, "wrong")
            model = Model(path, hashlib.sha256(path.read_bytes()).hexdigest())
            scores = model.scores(b)
            self.assertAlmostEqual(scores["blend"], 0.75 * scores["ANN"] + 2.5)
            self.assertEqual(scores["SVM"], 10)
            self.assertEqual(
                model.scores(chess.Board("7k/5K2/6Q1/8/8/8/8/8 b - - 0 1"))["blend"], 0
            )

    def test_leakage(self):
        with TemporaryDirectory() as d:
            folder = Path(d)
            meta = dict(version="sigma-gm-v2", perspective="white", files={})
            for split in ("train", "validation"):
                name = f"sigma-gm-v2-{split}.jsonl.gz"
                data = gzip.compress(
                    json.dumps(
                        dict(fen=chess.STARTING_FEN, game=split, cp=1, split=split)
                    ).encode()
                )
                (folder / name).write_bytes(data)
                meta["files"][name] = hashlib.sha256(data).hexdigest()
            (folder / "sigma-gm-v2.json").write_text(json.dumps(meta))
            with self.assertRaisesRegex(ValueError, "leakage"):
                list(samples(folder))

    def test_train_export_reload(self):
        from importlib.util import find_spec
        from ai.learned import fit
        import random

        if find_spec("sklearn") is None:
            self.skipTest("Offline fitting requires scikit-learn")
        rng = random.Random(42)
        seen = set()
        with TemporaryDirectory() as d:
            folder = Path(d)
            meta = dict(version="sigma-gm-v2", perspective="white", files={})
            for split, n in [("train", 512), ("validation", 30), ("test", 30)]:
                records = []
                b = chess.Board()
                while len(records) < n:
                    if b.is_game_over() or b.ply() > 50:
                        b.reset()
                    b.push(rng.choice(list(b.legal_moves)))
                    key = " ".join(b.fen().split()[:4])
                    if key in seen or b.is_game_over():
                        continue
                    seen.add(key)
                    records.append(
                        json.dumps(
                            dict(
                                fen=b.fen(),
                                game=split,
                                cp=len(records) % 30,
                                split=split,
                            )
                        )
                    )
                name = f"sigma-gm-v2-{split}.jsonl.gz"
                data = gzip.compress("\n".join(records).encode())
                (folder / name).write_bytes(data)
                meta["files"][name] = hashlib.sha256(data).hexdigest()
            (folder / "sigma-gm-v2.json").write_text(json.dumps(meta))
            report = fit(folder, folder)
            model = Model(folder / (VERSION + ".json"), report["sha256"])
            self.assertEqual(report["train"], 512)
            for name in ("ANN", "NNUE", "SVM", "blend"):
                errors = []
                for line in records:
                    row = json.loads(line)
                    errors.append(
                        abs(model.scores(chess.Board(row["fen"]))[name] - row["cp"])
                    )
                self.assertAlmostEqual(
                    sum(errors) / len(errors), report["mae"][name]["test"]
                )
