"""Fit a convex ANN weight on validation rows only."""

import csv
import sys

import chess

from server.position_models import PositionModels
from server.versions import PILOT_SHA256


def fit(models, rows):
    loss = [0.0] * 11
    count = 0
    for row in rows:
        if row["split"] != "validation":
            continue
        board = chess.Board(row["fen"])
        ann, svm = models.ann(board), models.svm(board)[1]
        count += 1
        for i in range(11):
            loss[i] += abs((ann * i + (10 - i) * svm) / 10 - int(row["cp"]))
    if not count:
        raise ValueError("No validation rows")
    best = min(range(11), key=loss.__getitem__)
    return {"rows": count, "annWeight": best / 10, "maeCp": loss[best] / count}


if __name__ == "__main__":
    models = PositionModels(sys.argv[1], expected_sha256=PILOT_SHA256)
    with open(sys.argv[2], newline="") as labels:
        print(fit(models, csv.DictReader(labels)))
