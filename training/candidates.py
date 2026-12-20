"""Export deterministic, unlabelled JSON lines by split for later teacher runs."""

import argparse
from collections import Counter
import gzip
import hashlib
import json
from pathlib import Path
from .dataset import positions
from .phase02 import checked, identities, save

RELEASE = "6ec65ed1238c19af5488b1c5cc77a7039cc87661ce76e92fb43a0e1f221c6c1e"


def export(root, output):
    run = json.loads(checked(root / "runs/phase03-05-gm-v1.json", RELEASE))
    games, seen = set(), set()
    chunks = {s: bytearray() for s in ("train", "validation", "test")}
    totals = Counter()
    report = dict(
        release=RELEASE,
        status="unlabelled",
        sources=[],
        files={},
        license="https://creativecommons.org/licenses/by-sa/4.0/",
        attribution="Lichess broadcasts, January–May 2025. Sampled standard GM positions and enumerated legal UCI moves.",
    )
    for month, meta in run["months"].items():
        digest = meta["manifest"]
        batch = json.loads(checked(root / "datasets" / f"gm-{digest}.json", digest))
        report["sources"].append(
            dict(month=month, manifest=digest, url=batch["source"])
        )
        for split, key, ply, b in positions(batch):
            keys = set(identities(b))
            if key in games or seen.intersection(keys):
                raise ValueError("Game or position collision")
            games.add(key)
            seen.update(keys)
            moves = sorted(m.uci() for m in b.legal_moves)
            record = dict(
                game=key,
                month=int(month),
                ply=ply,
                fen=b.fen(),
                moves=moves,
                split=split,
            )
            chunks[split].extend(
                (json.dumps(record, separators=(",", ":")) + "\n").encode()
            )
            totals[split] += 1
            totals["legalCandidates"] += len(moves)
            totals["white" if b.turn else "black"] += 1
    if totals != run["totals"]:
        raise ValueError("Split totals differ from frozen release")
    for split, raw in chunks.items():
        name = f"gm-2025-01-05-{split}.jsonl.gz"
        payload = bytearray(gzip.compress(bytes(raw), compresslevel=9, mtime=0))
        payload[9] = 255  # portable gzip OS marker
        save(output / "datasets", name, bytes(payload))
        report["files"][name] = dict(
            sha256=hashlib.sha256(payload).hexdigest(), records=totals[split]
        )
    report["totals"] = dict(totals)
    save(
        output / "runs",
        "candidates-2025-01-05.json",
        json.dumps(report, indent=2, sort_keys=True).encode(),
    )
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    print(export(args.root, args.output)["totals"])
