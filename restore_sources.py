"""Rebuild and verify all original inputs into an empty directory."""
from pathlib import Path
import csv
import hashlib
import sys

root = Path(__file__).resolve().parent
target = Path(sys.argv[1] if len(sys.argv)>1 else "original-project")
target.mkdir(exist_ok=False,parents=True)
with open(root/"docs/source-manifest.csv", encoding="utf8") as stream:
    rows = list(csv.DictReader(stream))
for row in rows:
    path = Path(row["Path"])
    if path.is_absolute() or ".." in path.parts:
        raise ValueError(path)
    original = root/"sources"/path
    if original.is_file():
        data = original.read_bytes()
    else:
        chunks = sorted((root/"sources/parts").glob(path.name+".part*"))
        data = b"".join(p.read_bytes() for p in chunks)
    if hashlib.sha256(data).hexdigest()!=row["SHA256"]:
        raise ValueError(f"Source hash mismatch for {path}")
    out = target/path
    out.parent.mkdir(exist_ok=True,parents=True)
    out.write_bytes(data)
print(f"Restored and verified {len(rows)} inputs")
