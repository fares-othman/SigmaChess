"""Extend frozen GM splits monthly. Never pool or reshuffle earlier games."""

import argparse, hashlib, io, json
from collections import Counter
from pathlib import Path
import zstandard
from .corpus import LICENSE, partition, select
from .dataset import positions
from .phase02 import PILOT, SEED, checked, identities, save

FEB = "0ae29d27f3f5061e7f3f0b1d1a0485bcd6e9f887107576267896be297994f20a"
ARCHIVES = {
    3: "840bdb7d640f82032f8373c86efcb69d0801c0d54cf3edf2152e4b8d25b8da87",
    4: "6b6fd9e9e79a94e80d0f556fb323ad951922fdff1f42089fc18a348e65d79624",
    5: "ed1b62de4c4f81e19d8e269a0ddbb4c5133361ff942439938f9d20f3d904795c",
}


def register(data, games, reserved, *, verify=True):
    if not games.isdisjoint(data["games"]):
        raise ValueError("Duplicate game")
    counts = Counter()
    for split, key, ply, board in positions(data):
        keys = set(identities(board))
        if verify and not reserved.isdisjoint(keys):
            raise ValueError("Overlapping position")
        reserved.update(keys)
        counts[split] += 1
        counts["white" if board.turn else "black"] += 1
        counts["legalCandidates"] += board.legal_moves.count()
    if counts["white"] + counts["black"] != len(data["games"]):
        raise ValueError("Missing sample")
    games.update(data["games"])
    return dict(counts)


def filter_month(candidates, games, reserved):
    remaining = {k: v for k, v in candidates.items() if k not in games}
    while True:
        group = dict(games=remaining, seed=SEED, splits=partition(remaining, SEED))
        keep, seen = {}, set()
        for _, key, _, board in positions(group):
            keys = set(identities(board))
            if keys.isdisjoint(reserved) and keys.isdisjoint(seen):
                keep[key] = remaining[key]
                seen.update(keys)
        if len(keep) == len(remaining):
            return group
        remaining = keep


def prepare(january, february, archives, storage):
    seen, games = set(), set()
    report = dict(seed=SEED, months={}, status="unlabelled", teacher=None, depth=None)
    for month, path, digest in ((1, january, PILOT), (2, february, FEB)):
        batch = json.loads(checked(path, digest))
        stats = register(batch, games, seen, verify=month != 1)
        report["months"][str(month)] = dict(manifest=digest, stats=stats)
    for month, digest in ARCHIVES.items():
        name = f"lichess_db_broadcast_2025-{month:02}.pgn.zst"
        raw = io.BytesIO(checked(archives / name, digest))
        with io.TextIOWrapper(
            zstandard.ZstdDecompressor().stream_reader(raw), encoding="utf-8-sig"
        ) as stream:
            candidates, counts = select(stream)
        group = filter_month(candidates, games, seen)
        stats = register(group, games, seen)
        group.update(
            source="https://database.lichess.org/broadcast/" + name,
            license=LICENSE,
            attribution=f"Lichess broadcasts, 2025-{month:02}",
            changes="Selected standard GM games, stripped metadata, converted to UCI, split by game and excluded duplicate games and overlapping sampled roots or successors.",
            archiveSha256=digest,
            counts=counts,
            audit=stats,
            prior=[r["manifest"] for r in report["months"].values()],
        )
        payload = json.dumps(group, sort_keys=True).encode()
        key = hashlib.sha256(payload).hexdigest()
        save(storage / "datasets", f"gm-{key}.json", payload)
        report["months"][str(month)] = dict(
            manifest=key,
            stats=stats,
            counts=counts,
            excluded=len(candidates) - len(group["games"]),
            source=group["source"],
            archiveSha256=digest,
        )
    totals = Counter()
    for row in report["months"].values():
        totals.update(row["stats"])
    report["totals"] = dict(totals)
    save(
        storage / "runs",
        "phase03-05-gm-v1.json",
        json.dumps(report, sort_keys=True, indent=2).encode(),
    )
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for field in ("january", "february", "archives", "storage"):
        parser.add_argument(field, type=Path)
    args = parser.parse_args()
    print(prepare(**vars(args))["totals"])
