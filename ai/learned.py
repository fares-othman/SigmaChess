"""Sigma V2 CPU training and dependency-free (apart from chess) inference.
Run python -m ai.learned DATASETS OUTPUT. Requires numpy, scipy and scikit-learn for fitting.
"""

import argparse, gzip, json
from hashlib import sha256
from pathlib import Path
from math import isfinite
import chess
from .evaluation import breakdown, phase
from .position_models import svm_features
from .search import terminal

VERSION = "sigma-learned-v2.0"
DIM = 781


def active(b):
    features = {
        384 * int(not pc.color) + 64 * (pc.piece_type - 1) + sq
        for sq, pc in b.piece_map().items()
    }
    if b.turn:
        features.add(768)
    for i, c in enumerate(chess.COLORS):
        if b.has_kingside_castling_rights(c):
            features.add(769 + 2 * i)
        if b.has_queenside_castling_rights(c):
            features.add(770 + 2 * i)
    if b.has_legal_en_passant():
        features.add(773 + chess.square_file(b.ep_square))
    return features


def dense(b):
    terms = breakdown(b)
    return (
        [terms[k] for k in sorted(terms)]
        + svm_features(b)
        + [phase(b), int(b.is_check()) * (1 if b.turn else -1)]
    )


def dot(a, b):
    return sum(x * y for x, y in zip(a, b, strict=True))


class Accumulator:
    """Apply only changed piece-square and state rows to the NNUE hidden layer."""

    def __init__(self, net, b):
        self.net = net
        self.hidden = net["bias"].copy()
        self.keys = set()
        self.update(b)

    def update(self, b):
        keys = active(b)
        for i in sorted(self.keys ^ keys):
            sign = 1 if i in keys else -1
            for j, w in enumerate(self.net["weights"][i]):
                self.hidden[j] += sign * w
        self.keys = keys
        return self.value()

    def value(self):
        return self.net["offset"] + dot(
            [max(0, x) for x in self.hidden], self.net["out"]
        )


def neural(net, x):
    hidden = net["bias"].copy()
    for v, row in zip(x, net["weights"], strict=True):
        for j, w in enumerate(row):
            hidden[j] += v * w
    return net["offset"] + dot([max(0, v) for v in hidden], net["out"])


def clamp(cp):
    return max(-1000, min(1000, cp))


class Model:
    def __init__(self, path, digest):
        payload = Path(path).read_bytes()
        if sha256(payload).hexdigest() != digest:
            raise ValueError("Model digest mismatch")
        data = json.loads(payload)
        if (
            data["version"] != VERSION
            or data["winner"] not in ("ANN", "NNUE")
            or not 0 <= data["weight"] <= 1
        ):
            raise ValueError("Invalid model metadata")
        self.data = data
        self.digest = digest

    def scores(self, b, acc=None):
        final = terminal(b, 0)
        if final is not None:
            return dict.fromkeys(("ANN", "SVM", "NNUE", "blend"), final)
        data = self.data
        x = [
            (v - u) / s
            for v, u, s in zip(dense(b), data["mean"], data["scale"], strict=True)
        ]
        svm = data["SVM"]
        material = breakdown(b)["material"]
        raw = {
            "ANN": neural(data["ANN"], x) * 100,
            "SVM": (dot(svm["weights"], x) + svm["bias"]) * 100,
            "NNUE": material
            + 100
            * (
                acc.update(b)
                if acc is not None
                else Accumulator(data["NNUE"], b).value()
            ),
        }
        if not all(map(isfinite, raw.values())):
            raise ValueError("Nonfinite model score")
        scores = {k: clamp(v) for k, v in raw.items()}
        w = data["weight"]
        scores["blend"] = w * scores[data["winner"]] + (1 - w) * scores["SVM"]
        return scores


def samples(folder):
    meta = json.loads((folder / "sigma-gm-v2.json").read_bytes())
    if meta["version"] != "sigma-gm-v2" or meta["perspective"] != "white":
        raise ValueError("Incompatible data")
    games, seen = {}, set()
    for split in ("train", "validation", "test"):
        name = f"sigma-gm-v2-{split}.jsonl.gz"
        payload = (folder / name).read_bytes()
        if sha256(payload).hexdigest() != meta["files"][name]:
            raise ValueError("Dataset digest mismatch")
        for line in gzip.decompress(payload).splitlines():
            r = json.loads(line)
            key = " ".join(r["fen"].split()[:4])
            if (
                r["split"] != split
                or games.setdefault(r["game"], split) != split
                or key in seen
            ):
                raise ValueError("Split leakage")
            seen.add(key)
            if r["cp"] is not None:
                yield split, r


def fit(folder, out):
    import numpy as np
    import sklearn
    from scipy.sparse import csr_matrix
    from sklearn.neural_network import MLPRegressor
    from sklearn.svm import LinearSVR
    from sklearn.preprocessing import StandardScaler

    labels = []
    inputs = []
    idx = []
    ptr = [0]
    groups = []
    materials = []
    baseline = []
    for split, row in samples(folder):
        b = chess.Board(row["fen"])
        terms = breakdown(b)
        materials.append(terms["material"] / 100)
        baseline.append(clamp(sum(terms.values())))
        labels.append(clamp(row["cp"]) / 100)
        inputs.append(dense(b))
        idx.extend(sorted(active(b)))
        ptr.append(len(idx))
        groups.append(split)
    y = np.array(labels)
    material = np.array(materials)
    train, val, test = [np.array(groups) == k for k in ("train", "validation", "test")]
    if not all(mask.any() for mask in (train, val, test)):
        raise ValueError("Empty split")
    x = np.array(inputs)
    scaler = StandardScaler().fit(x[train])
    x = scaler.transform(x)
    sparse = csr_matrix((np.ones(len(idx)), idx, ptr), shape=(len(y), DIM))
    bundle = dict(
        version=VERSION,
        mean=scaler.mean_.tolist(),
        scale=scaler.scale_.tolist(),
        seed=42,
        source=sha256((folder / "sigma-gm-v2.json").read_bytes()).hexdigest(),
    )
    pred = {"static": np.array(baseline)}
    for name, X, target in [("ANN", x, y), ("NNUE", sparse, y - material)]:
        net = MLPRegressor(
            hidden_layer_sizes=(32,),
            random_state=42,
            batch_size=512,
            early_stopping=False,
            max_iter=80,
            n_iter_no_change=6,
        )
        # Stop only on the external game-disjoint validation split.
        from copy import deepcopy

        best_loss, stale = float("inf"), 0
        fit_x, fit_y = X[train], target[train]
        val_x = X[val]
        for epoch in range(80):
            net.partial_fit(fit_x, fit_y)
            estimate = net.predict(val_x) + (material[val] if name == "NNUE" else 0)
            loss = float(np.abs(np.clip(estimate, -10, 10) - y[val]).mean())
            if loss < best_loss - 0.0001:
                best_loss, stale, checkpoint, selected_epoch = (
                    loss,
                    0,
                    deepcopy(net),
                    epoch + 1,
                )
            else:
                stale += 1
                if stale >= 6:
                    break
        net = checkpoint
        bundle[name + "_epochs"] = selected_epoch
        pred[name] = np.clip(
            100 * (net.predict(X) + (material if name == "NNUE" else 0)), -1000, 1000
        )
        bundle[name] = dict(
            weights=net.coefs_[0].tolist(),
            bias=net.intercepts_[0].tolist(),
            out=net.coefs_[1][:, 0].tolist(),
            offset=float(net.intercepts_[1][0]),
        )
    svm = LinearSVR(
        random_state=42, dual="auto", C=0.01, max_iter=10000, epsilon=0.15
    ).fit(x[train], y[train])
    bundle["SVM"] = dict(weights=svm.coef_.tolist(), bias=float(svm.intercept_[0]))
    pred["SVM"] = np.clip(100 * svm.predict(x), -1000, 1000)

    def mae(values, mask):
        return float(np.abs(values[mask] - 100 * y[mask]).mean())

    winner = min(("ANN", "NNUE"), key=lambda k: mae(pred[k], val))

    def blend(w):
        return w * pred[winner] + (1 - w) * pred["SVM"]

    weight = min([i / 20 for i in range(21)], key=lambda w: mae(blend(w), val))
    bundle.update(winner=winner, weight=weight)
    pred["blend"] = blend(weight)
    report = dict(
        version=VERSION,
        sklearn=sklearn.__version__,
        source=bundle["source"],
        winner=winner,
        weight=weight,
        unit="White centipawns clipped at ±1000, forced mates excluded",
        train=int(train.sum()),
        validation=int(val.sum()),
        test=int(test.sum()),
        mae={
            k: dict(validation=mae(v, val), test=mae(v, test)) for k, v in pred.items()
        },
    )
    out.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(bundle, allow_nan=False, separators=(",", ":")).encode()
    report["sha256"] = sha256(payload).hexdigest()
    (out / (VERSION + ".json")).write_bytes(payload)
    (out / (VERSION + "-metrics.json")).write_text(json.dumps(report, indent=2))
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    print(fit(args.folder, args.out))
