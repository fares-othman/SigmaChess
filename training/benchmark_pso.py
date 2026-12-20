"""Measure PSO on held-out positions without feeding it the teacher's moves."""

import argparse
import csv
import json
from math import ceil
from pathlib import Path
from statistics import mean, median

import chess

from server.compare import SearchRequest
from server.pso import recommend

from .dataset import positions


def benchmark(manifest, labels, depth=2, budget=250, selector=recommend):
    groups = {}
    for row in csv.DictReader(labels):
        if row["split"] == "test":
            group = groups.setdefault(row["game"], {})
            if row["uci"] in group:
                raise ValueError("Duplicate candidate")
            group[row["uci"]] = row
    elapsed = []
    hits = shortlisted = partial = 0
    loss = []
    for split, key, ply, board in positions(manifest):
        if split != "test" or key not in groups:
            continue
        rows = groups.pop(key)
        if set(rows) != {m.uci() for m in board.legal_moves} or any(
            int(r["ply"]) != ply for r in rows.values()
        ):
            raise ValueError("Position mismatch")
        (preferred,) = [m for m, r in rows.items() if int(r["preferred"])]
        req = SearchRequest(
            requestId=key,
            mode="developer",
            task="play",
            startFen=chess.STARTING_FEN,
            movesUci=manifest["games"][key]["moves"][:ply],
            depthPlies=depth,
            timeMs=budget,
            seed=manifest["seed"],
        )
        result = selector(req)
        elapsed.append(result["elapsedMs"])
        partial += result["status"] == "partial"
        move = result["bestMove"]
        hits += preferred == move
        shortlisted += any(c["move"] == preferred for c in result["candidates"])
        if move:
            sign = 1 if board.turn else -1
            loss.append(
                max(sign * int(r["cp"]) for r in rows.values())
                - sign * int(rows[move]["cp"])
            )
    if groups or not elapsed:
        raise ValueError("Missing or unrelated test games")
    return {
        "positions": len(elapsed),
        "depthPlies": depth,
        "timeMs": budget,
        "seed": manifest["seed"],
        "partial": partial,
        "returned": len(loss),
        "firstChoice": hits,
        "topFive": shortlisted,
        "meanLossCp": mean(loss) if loss else None,
        "medianMs": median(elapsed),
        "p95Ms": sorted(elapsed)[ceil(0.95 * len(elapsed)) - 1],
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("labels", type=Path)
    args = parser.parse_args()
    with args.labels.open(newline="") as f:
        print(json.dumps(benchmark(json.loads(args.manifest.read_text()), f), indent=2))
