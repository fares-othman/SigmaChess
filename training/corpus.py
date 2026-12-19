"""Prepare a reproducible, local-only selection from the January 2025 Lichess broadcasts."""

import argparse
from collections import Counter
import hashlib
import io
import json
from pathlib import Path

import chess
import chess.pgn

SOURCE = "https://database.lichess.org/broadcast/lichess_db_broadcast_2025-01.pgn.zst"
LICENSE = "https://creativecommons.org/licenses/by-sa/4.0/"
ARCHIVE_SHA = "301bb574c3aca71d51a070ef7c43954434c10601e90869a262adf21c38801423"


def stable_id(moves):
    return hashlib.sha256(" ".join(moves).encode("ascii")).hexdigest()


def partition(ids, seed=42):
    unique = set(ids)
    if len(unique) < 3:
        raise ValueError("At least three games required")
    ordered = sorted(
        unique, key=lambda key: hashlib.sha256(f"{seed}:{key}".encode()).digest()
    )
    fifth = max(1, len(ordered) // 5)
    return {
        "train": ordered[2 * fifth :],
        "validation": ordered[fifth : 2 * fifth],
        "test": ordered[:fifth],
    }


class Candidates(chess.pgn.GameBuilder):
    def end_headers(self):
        h = self.game.headers
        if h.get("WhiteTitle") != "GM" or h.get("BlackTitle") != "GM":
            return chess.pgn.SKIP
        if h.get("Variant", "Standard") != "Standard" or h.get("Result") not in (
            "1-0",
            "0-1",
            "1/2-1/2",
        ):
            return chess.pgn.SKIP
        if h.get("FEN", chess.STARTING_FEN) != chess.STARTING_FEN:
            return chess.pgn.SKIP
        return super().end_headers()

    def begin_variation(self):
        return chess.pgn.SKIP

    def end_variation(self):
        # Skipping variations never pushes a node onto the builder stack.
        pass

    def handle_error(self, error):
        self.game.errors.append(error)


def select(stream):
    games = {}
    counts = Counter()
    while (game := chess.pgn.read_game(stream, Visitor=Candidates)) is not None:
        counts["entries"] += 1
        h = game.headers
        if h.get("WhiteTitle") != "GM" or h.get("BlackTitle") != "GM":
            continue
        counts["bothGM"] += 1
        if game.errors:
            counts["parseErrors"] += 1
            continue
        moves = [m.uci() for m in game.mainline_moves()]
        if len(moves) < 20:
            counts["shortOrExcluded"] += 1
            continue
        board = chess.Board()
        for move in moves:
            if (
                board.is_game_over()
                or chess.Move.from_uci(move) not in board.legal_moves
            ):
                counts["illegal"] += 1
                break
            board.push_uci(move)
        else:
            if board.is_game_over() and board.result() != h["Result"]:
                counts["inconsistent"] += 1
                continue
            key = stable_id(moves)
            if key in games:
                counts["duplicate"] += 1
                continue
            games[key] = {"moves": moves, "result": h["Result"]}
    counts["accepted"] = len(games)
    return games, dict(counts)


def build(path, seed):
    import zstandard

    with path.open("rb") as src:
        if hashlib.file_digest(src, "sha256").hexdigest() != ARCHIVE_SHA:
            raise ValueError("Unexpected archive checksum")
        src.seek(0)
        with io.TextIOWrapper(
            zstandard.ZstdDecompressor().stream_reader(src), encoding="utf-8-sig"
        ) as pgn:
            games, counts = select(pgn)
    splits = partition(games, seed)
    return {
        "source": SOURCE,
        "attribution": "Lichess broadcasts, January 2025",
        "license": LICENSE,
        "changes": "Selected standard GM games, stripped names and annotations, converted to UCI and split by game.",
        "archiveSha256": ARCHIVE_SHA,
        "seed": seed,
        "counts": counts,
        "splits": splits,
        "games": games,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    data = build(args.archive, args.seed)
    with args.output.open("x", encoding="utf8") as out:
        json.dump(data, out, sort_keys=True)
    print(data["counts"], {k: len(v) for k, v in data["splits"].items()})
