"""Extract opening and endgame positions without crossing game splits."""

import argparse
import csv
import json
from pathlib import Path
import random

import chess

from .corpus import partition, stable_id

FIELDS = ["game", "split", "phase", "ply", "fen", "result", "legal_moves"]


def phase_of(board):
    pieces = len(board.piece_map())
    if pieces <= 14:
        return "endgame"
    if board.fullmove_number <= 10:
        return "opening"
    return None


def extract(data, *, seed=42, per_phase=2):
    games = data["games"]
    splits = data["splits"]
    if splits != partition(games, data["seed"]):
        raise ValueError("Split mismatch")
    if per_phase < 1:
        raise ValueError("per_phase must be positive")

    assignments = {
        key: split for split, keys in splits.items() for key in keys
    }
    if len(assignments) != len(games) or set(assignments) != set(games):
        raise ValueError("Every game must belong to exactly one split")

    seen = set()
    rows = []
    for key in sorted(games):
        game = games[key]
        moves = game["moves"]
        if stable_id(moves) != key:
            raise ValueError("Game ID mismatch")
        board = chess.Board()
        candidates = {"opening": [], "endgame": []}
        rng = random.Random(f"{seed}:{key}:special")
        for ply, uci in enumerate(moves):
            if board.is_game_over() or chess.Move.from_uci(uci) not in board.legal_moves:
                raise ValueError("Illegal or post-terminal game move")
            board.push_uci(uci)
            phase = phase_of(board)
            if phase and board.legal_moves.count() >= 2:
                identity = tuple(board.fen().split()[:4])
                if identity not in seen:
                    candidates[phase].append((ply + 1, board.fen(), identity,
                                              board.legal_moves.count()))
        for phase, positions in candidates.items():
            rng.shuffle(positions)
            selected = positions[:per_phase]
            for ply, fen, identity, legal_count in selected:
                seen.add(identity)
                rows.append({
                    "game": key,
                    "split": assignments[key],
                    "phase": phase,
                    "ply": ply,
                    "fen": fen,
                    "result": game["result"],
                    "legal_moves": legal_count,
                })
    rows.sort(key=lambda row: (row["split"], row["game"], row["phase"], row["ply"]))
    counts = {
        split: {
            phase: sum(r["split"] == split and r["phase"] == phase for r in rows)
            for phase in ("opening", "endgame")
        }
        for split in ("train", "validation", "test")
    }
    return rows, counts


def write(rows, output):
    writer = csv.DictWriter(output, fieldnames=FIELDS)
    writer.writeheader()
    writer.writerows(rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--per-phase", type=int, default=2)
    args = parser.parse_args()
    data = json.loads(args.manifest.read_text(encoding="utf-8"))
    rows, counts = extract(data, seed=args.seed, per_phase=args.per_phase)
    with args.output.open("x", newline="", encoding="utf-8") as out:
        write(rows, out)
    print(json.dumps({"positions": len(rows), "counts": counts}, indent=2))
