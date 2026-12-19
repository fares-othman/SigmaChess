"""Run from repository root: python -m training.train labelled.csv"""

import json
import sys
from pathlib import Path
import numpy as np
import pandas as pd
from .corpus import partition
from sklearn.neural_network import MLPRegressor
from sklearn.svm import LinearSVC


def tune_blend(x, y, rng):
    def loss(weights):
        return np.mean(np.abs(x @ weights - y))

    population = rng.uniform(0, 1, (24, 4))
    for _ in range(30):
        elite = np.array(sorted(population, key=loss)[:8])
        a, b = elite[rng.integers(8, size=16)], elite[rng.integers(8, size=16)]
        children = np.where(rng.random((16, 4)) < 0.5, a, b) + rng.normal(
            0, 0.12, (16, 4)
        )
        population = np.vstack([elite, np.clip(children, 0, 2)])
    # PSO starts from the GA population.
    local = population.copy()
    velocity = np.zeros_like(local)
    for _ in range(30):
        best = min(local, key=loss)
        velocity = (
            0.55 * velocity
            + rng.random(local.shape) * (local - population)
            + 1.4 * rng.random(local.shape) * (best - population)
        )
        population = np.clip(population + velocity, 0, 2)
        for i, individual in enumerate(population):
            if loss(individual) < loss(local[i]):
                local[i] = individual
    return min(local, key=loss)


def tune_order(groups, rng):
    # Reward the position of a teacher-preferred move in the ordered move list.
    choices = np.array([0, 0.25, 0.5, 1, 2, 4])
    trail = np.ones((4, len(choices)))
    best, top = None, -1
    for _ in range(16):
        ants = []
        for _ in range(12):
            path = [rng.choice(len(choices), p=row / row.sum()) for row in trail]
            weights = choices[path].copy()
            weights[0] = [0.125, 0.25, 0.5, 1, 2, 4][path[0]]
            ranks = []
            for features, preferred in groups:
                scores = features @ weights
                target = scores[preferred].max()
                above = np.sum(scores > target)
                tied = np.sum(scores == target)
                ranks.append(1 / (1 + above + (tied - 1) / 2))
            score = np.mean(ranks)
            ants.append((score, path))
            if score > top:
                best, top = weights.copy(), score
        trail *= 0.8
        for score, path in sorted(ants, reverse=True)[:3]:
            trail[np.arange(4), path] += score
        trail = np.maximum(trail, 0.05)
    return best


def split_games(frame, seed=42):
    if frame.game.isna().any():
        raise ValueError("Missing game ID")
    if "split" in frame:
        if frame.split.isna().any() or set(frame.split) != {
            "train",
            "validation",
            "test",
        }:
            raise ValueError("Invalid split names")
        if (frame.groupby("game").split.nunique() != 1).any():
            raise ValueError("Game present in multiple splits")
        return tuple(
            frame[frame.split == key] for key in ("train", "validation", "test")
        )
    groups = partition(frame.game, seed)
    return tuple(frame[frame.game.isin(group)] for group in groups.values())


def train(frame):
    rng = np.random.default_rng(42)
    fit, valid, test = split_games(frame)
    pos = ["material", "placement", "centre", "turn"]
    mov = ["gain", "check", "promotion", "destination"]
    net = MLPRegressor(hidden_layer_sizes=(12,), max_iter=650, random_state=42)
    net.fit(fit[pos].values, fit.cp.values / 100)
    svm = LinearSVC(class_weight="balanced", random_state=42)
    svm.fit(fit[mov].values, fit.preferred)

    def blend_input(df):
        return np.column_stack(
            [
                100 * net.predict(df[pos].values),
                df.material * 100,
                df.placement * 100,
                df.centre * 20,
            ]
        )

    blend = tune_blend(blend_input(valid), valid.cp.values, rng)
    groups = []
    for _, group in valid.groupby(["game", "ply"]):
        x = group[mov].values
        groups.append(
            (
                np.column_stack([svm.decision_function(x), x[:, :3]]),
                group.preferred.values.astype(bool),
            )
        )
    order = tune_order(groups, rng)
    model = dict(
        hidden=net.coefs_[0].T.tolist(),
        bias=net.intercepts_[0].tolist(),
        out=(100 * net.coefs_[1].ravel()).tolist(),
        intercept=float(100 * net.intercepts_[1][0]),
        svm=svm.coef_[0].tolist(),
        svm_bias=float(svm.intercept_[0]),
        blend=blend.tolist(),
        order=order.tolist(),
    )
    print(
        "Held-out position MAE (centipawns):",
        np.mean(abs(blend_input(test) @ blend - test.cp.values)),
    )
    return model


if __name__ == "__main__":
    model = train(pd.read_csv(sys.argv[1]))
    p = Path(__file__).resolve().parents[1] / "server" / "engine_v1.json"
    p.with_suffix(".tmp").write_text(json.dumps(model))
    p.with_suffix(".tmp").replace(p)
