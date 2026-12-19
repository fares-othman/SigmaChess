"""Sample one distinct middlegame position per game, then label every legal candidate."""

import argparse
import csv
import json
from pathlib import Path
import random
import chess
import chess.engine

from server.engine import position, move_features
from .corpus import partition, stable_id

COLUMNS = "game ply material placement centre turn gain check promotion destination fen uci cp preferred split".split()


def positions(data):
    games = data["games"]
    groups = data["splits"]
    if groups != partition(games, data["seed"]):
        raise ValueError("Split mismatch")
    seen = set()
    for split in ("train", "validation", "test"):
        for key in groups[split]:
            moves = games[key]["moves"]
            if stable_id(moves) != key:
                raise ValueError("Game ID mismatch")
            rng = random.Random(f"{data['seed']}:{key}")
            plies = list(range(16, min(len(moves), 48)))
            rng.shuffle(plies)
            for ply in plies:
                board = chess.Board()
                for move in moves[:ply]:
                    board.push_uci(move)
                fen = tuple(board.fen().split()[:4])
                if fen in seen or board.is_game_over() or board.legal_moves.count() < 2:
                    continue
                seen.add(fen)
                yield split, key, ply, board
                break


def rows(teacher, board, depth):
    legal = set(board.legal_moves)
    lines = teacher.analyse(
        board, chess.engine.Limit(depth=depth), multipv=len(legal), game=object()
    )
    if len(lines) != len(legal) or {line["pv"][0] for line in lines} != legal:
        raise ValueError("Incomplete teacher coverage")
    result = []
    for rank, line in enumerate(lines):
        move = line["pv"][0]
        features = move_features(board, move)
        after = board.copy(stack=False)
        after.push(move)
        cp = line["score"].white().score(mate_score=100000)
        if abs(cp) >= 90000:
            # Do not train a centipawn regressor on forced-mate distances.
            return []
        result.append(
            [
                *position(after),
                *features,
                after.fen(en_passant="fen"),
                move.uci(),
                cp,
                int(rank == 0),
            ]
        )
    return result


def generate(data, teacher, out, depth):
    writer = csv.writer(out)
    writer.writerow(COLUMNS)
    counts = {k: 0 for k in data["splits"]}
    if depth < 1:
        raise ValueError("Positive depth required")
    for split, key, ply, board in positions(data):
        candidates = rows(teacher, board, depth)
        if candidates:
            counts[split] += 1
            writer.writerows([key, ply, *row, split] for row in candidates)
    if not all(counts.values()):
        raise ValueError("Missing labelled split")
    return counts


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("teacher")
    parser.add_argument("output", type=Path)
    parser.add_argument("--depth", type=int, default=8)
    args = parser.parse_args()
    data = json.loads(args.manifest.read_text())
    from io import StringIO

    buffer = StringIO()
    with chess.engine.SimpleEngine.popen_uci(args.teacher) as sf:
        sf.configure({"Threads": 1, "Hash": 16})
        counts = generate(data, sf, buffer, args.depth)
        with args.output.open("x", newline="") as file:
            file.write(buffer.getvalue())
        print(sf.id["name"], args.depth, counts)
