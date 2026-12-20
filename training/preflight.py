"""Validate the existing GM pilot and persistent storage before any model fit."""
import argparse
import hashlib
import json
from pathlib import Path
from tempfile import NamedTemporaryFile

from .corpus import ARCHIVE_SHA, build
from .dataset import positions


def prepare(archive: Path, root: Path):
    for folder in ("datasets", "checkpoints", "models", "runs"):
        directory = root / folder
        directory.mkdir(parents=True, exist_ok=True)
        with NamedTemporaryFile(dir=directory) as probe:
            probe.write(b"ok")
            probe.flush()
            assert Path(probe.name).read_bytes() == b"ok"
    manifest = build(archive, 42)
    samples = list(positions(manifest))
    counts = {k: len(v) for k, v in manifest["splits"].items()}
    if not all(counts.values()) or not samples:
        raise ValueError("Empty pilot partition or sample")
    payload = json.dumps(manifest, sort_keys=True).encode()
    digest = hashlib.sha256(payload).hexdigest()
    target = root / "datasets" / f"gm-{digest}.json"
    if not target.exists():
        with target.open("xb") as out:
            out.write(payload)
    if hashlib.sha256(target.read_bytes()).hexdigest() != digest:
        raise ValueError("Stored manifest checksum mismatch")
    return dict(source=ARCHIVE_SHA, manifest=digest, games=counts, positions=len(samples))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("root", type=Path)
    args = parser.parse_args()
    print(json.dumps(prepare(args.archive, args.root), indent=2))
