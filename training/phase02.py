"""Build an independent February GM batch without changing the January holdout."""

import argparse
import hashlib
import io
import json
from collections import Counter
from pathlib import Path

import zstandard

from .corpus import LICENSE, partition, select
from .dataset import positions

SOURCE = "https://database.lichess.org/broadcast/lichess_db_broadcast_2025-02.pgn.zst"
ARCHIVE = "f92d0fea95e6c733898a920c0790a8c02f3f8a1e1c9ca0c42f15330cd5430434"
PILOT = "30a4799152cde8123aa21acb6986b4361f014a924368c4c9205facef742f6a85"
SEED = 42


def checked(path, digest):
    payload = path.read_bytes()
    if hashlib.sha256(payload).hexdigest() != digest:
        raise ValueError(f"Checksum mismatch for {path.name}")
    return payload


def identities(board):
    """Include all possible post-move training FENs, ignoring both clocks."""
    yield tuple(board.fen().split()[:4])
    for move in list(board.legal_moves):
        board.push(move)
        try:
            yield tuple(board.fen().split()[:4])
        finally:
            board.pop()


def separate(pilot, games):
    reserved = set()
    for _, _, _, board in positions(pilot):
        reserved.update(identities(board))
    remaining = {k: v for k, v in games.items() if k not in pilot["games"]}
    # Repartition only the new month. Removal can change the sampler's order.
    while True:
        data = {"games": remaining, "seed": SEED, "splits": partition(remaining, SEED)}
        seen = set()
        keep = {}
        counts = Counter()
        turns = Counter()
        candidates = 0
        for split, key, _, board in positions(data):
            keys = set(identities(board))
            if not keys.isdisjoint(reserved) or not keys.isdisjoint(seen):
                continue
            seen.update(keys)
            keep[key] = remaining[key]
            counts[split] += 1
            turns["white" if board.turn else "black"] += 1
            candidates += board.legal_moves.count()
        if len(keep) == len(remaining):
            return data, {
                "duplicateGamesFromPilot": len(games.keys() & pilot["games"].keys()),
                "excludedForOverlapOrNoSample": len(games)
                - len(keep)
                - len(games.keys() & pilot["games"].keys()),
                "positions": len(keep),
                "bySplit": dict(counts),
                "sideToMove": dict(turns),
                "legalCandidates": candidates,
            }
        remaining = keep


def save(folder, name, payload):
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / name
    if not path.exists():
        with path.open("xb") as out:
            out.write(payload)
    if path.read_bytes() != payload:
        raise ValueError(f"Conflicting output: {path.name}")


def prepare(pilot_path, archive_path, storage):
    pilot = json.loads(checked(pilot_path, PILOT))
    raw = io.BytesIO(checked(archive_path, ARCHIVE))
    with io.TextIOWrapper(
        zstandard.ZstdDecompressor().stream_reader(raw), encoding="utf-8-sig"
    ) as stream:
        games, counts = select(stream)
    data, audit = separate(pilot, games)
    data.update(
        source=SOURCE,
        license=LICENSE,
        attribution="Lichess broadcasts, February 2025",
        changes="Selected standard GM games, removed metadata, converted to UCI, excluded pilot games and overlapping sampled positions and candidate boards, split by game.",
        archiveSha256=ARCHIVE,
        pilotSha256=PILOT,
        counts=counts,
        audit=audit,
    )
    payload = json.dumps(data, sort_keys=True).encode()
    digest = hashlib.sha256(payload).hexdigest()
    save(storage / "datasets", f"gm-{digest}.json", payload)
    report = {k: v for k, v in data.items() if k not in ("games", "splits")}
    report.update(manifest=digest, teacher=None, depth=None, status="unlabelled")
    save(
        storage / "runs",
        f"phase02-{digest}.json",
        json.dumps(report, sort_keys=True, indent=2).encode(),
    )
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("pilot", "archive", "storage"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    print(json.dumps(prepare(args.pilot, args.archive, args.storage), indent=2))
