"""Frozen GM release. Reuse the January-May split, reserve sampled roots first."""

from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
import argparse, gzip, io, json, random
from pathlib import Path
import chess, chess.engine
from .corpus import select, stable_id, partition, LICENSE
from .dataset import positions

PINS = {
    "old": [
        "30a4799152cde8123aa21acb6986b4361f014a924368c4c9205facef742f6a85",
        "0ae29d27f3f5061e7f3f0b1d1a0485bcd6e9f887107576267896be297994f20a",
        "7b51f1c417295a99de85ef301e479534f45d17aaf46ee8b0dc89b0ccb642f712",
        "e87f4143f0ed68627db780e3f539f0cc6a15cf9ef3581b4493fd6954740e4762",
        "911f286bd5e718a0eb79325aa12d3a939253366cf9c9e70210e3a0d1ea7229a8",
    ],
    "archives": {
        "6": "b226325f2798003e4811dca8ea9556dc91837ec9ae3493f00ba102b50a73a43c",
        "7": "1ffc6b775d27631ac988dd816a137b6dd0ec05561aeee8b45861e0c08dbcb10b",
        "8": "f925d1f3b494517c8eae223976a886bed77a7b8627b17ec287e50cdda766dae8",
        "9": "da3a261e926a2c0f5e79c393818e643d76448edf94cfdaefa3892258a6f9e7ba",
        "10": "77be4c998ca8d3b303928e1619f0f9dc2a03a71d5ab6a59d02d42291ae0524e3",
        "11": "39deb43faf6e2f4569a76f369ca0a3b87aa7787330c9e2ff87705c6f3bf32ff1",
        "12": "fadbe80ee65e9f8499578e934d7600ece69d09b1cf8abc75fdd3bd840f61e63f",
    },
}
SEED = 42


def key(board):
    return " ".join(board.fen().split()[:4])


def stage(board, ply):
    weight = (
        4 * len(board.pieces(chess.QUEEN, True) | board.pieces(chess.QUEEN, False))
        + 2 * board.rooks.bit_count()
        + board.knights.bit_count()
        + board.bishops.bit_count()
    )
    return "end" if weight <= 8 else "opening" if ply <= 20 else "middle"


def sample(games, split, pinned, per_game=10):
    if set(games) != set(split) or set(pinned) - set(games) or per_game < 1:
        raise ValueError("Invalid membership")
    seen = set()
    for _, fen in pinned.values():
        k = key(chess.Board(fen))
        if k in seen:
            raise ValueError("Duplicate frozen root")
        seen.add(k)
    for gid in sorted(games):
        moves = games[gid]["moves"]
        if stable_id(moves) != gid:
            raise ValueError("Game ID mismatch")
        rng = random.Random(gid)
        b = chess.Board()
        buckets = defaultdict(list)
        picked = []
        for ply, m in enumerate(moves):
            if ply >= 6:
                fen = b.fen()
                k = " ".join(fen.split()[:4])
                s = stage(b, ply)
                if gid in pinned and ply == pinned[gid][0]:
                    if fen != pinned[gid][1]:
                        raise ValueError("Frozen root mismatch")
                    picked.append((ply, fen, s))
                elif (
                    k not in seen
                    and b.legal_moves.count() >= 2
                    and not b.is_game_over()
                ):
                    buckets[s].append((ply, fen, s))
            b.push_uci(m)
        if gid in pinned and not picked:
            raise ValueError("Missing frozen root")
        for group in buckets.values():
            rng.shuffle(group)
        while len(picked) < per_game and any(buckets.values()):
            for s in ("end", "opening", "middle", "middle"):
                if buckets[s] and len(picked) < per_game:
                    item = buckets[s].pop()
                    k = " ".join(item[1].split()[:4])
                    if k not in seen:
                        picked.append(item)
                        seen.add(k)
        for ply, fen, s in picked:
            yield dict(game=gid, split=split[gid], ply=ply, fen=fen, stage=s)


def prepare(frozen, cache):
    games, split, pinned = {}, {}, {}
    for digest in PINS["old"]:
        payload = (frozen / f"gm-{digest}.json").read_bytes()
        if sha256(payload).hexdigest() != digest:
            raise ValueError("Manifest checksum")
        data = json.loads(payload)
        for s, gid, ply, b in positions(data):
            if gid in games:
                raise ValueError("Duplicate frozen game")
            games[gid] = data["games"][gid]
            split[gid] = s
            pinned[gid] = (ply, b.fen())
    fresh = {}
    for month in PINS["archives"]:
        group, _ = json.loads((cache / f"{month}.json").read_text())
        fresh.update({k: v for k, v in group.items() if k not in games})
    for s, ids in partition(fresh, SEED).items():
        split.update(dict.fromkeys(ids, s))
    games.update(fresh)
    return games, split, pinned


def label_part(job):
    sf, depth, rows, dest = job
    with chess.engine.SimpleEngine.popen_uci(str(sf)) as engine:
        engine.configure({"Threads": 1, "Hash": 1})
        stamp = dict(
            teacher=engine.id["name"],
            depth=depth,
            input=sha256(json.dumps(rows, sort_keys=True).encode()).hexdigest(),
        )
        if dest.exists():
            saved = json.loads(dest.read_bytes())
            if saved["stamp"] != stamp or len(saved["rows"]) != len(rows):
                raise ValueError("Stale checkpoint")
            return len(rows)
        for row in rows:
            b = chess.Board(row["fen"])
            if not b.is_valid() or b.is_game_over():
                raise ValueError("Invalid root")
            info = engine.analyse(b, chess.engine.Limit(depth=depth), game=object())
            best = info["pv"][0]
            score = info["score"].white()
            if best not in b.legal_moves or info["depth"] < depth:
                raise ValueError("Incomplete analysis")
            row.update(best=best.uci(), cp=score.score(), mate=score.mate())
        tmp = dest.with_suffix(".tmp")
        tmp.write_text(json.dumps(dict(stamp=stamp, rows=rows)))
        tmp.replace(dest)
    return len(rows)


def label(rows, sf, folder, depth=8, workers=6):
    if depth < 1 or workers < 1 or not rows:
        raise ValueError("Invalid workload")
    folder.mkdir(exist_ok=True, parents=True)
    tasks = [
        (sf, depth, rows[i : i + 2000], folder / f"{i:07}.json")
        for i in range(0, len(rows), 2000)
    ]
    with ProcessPoolExecutor(max_workers=workers) as pool:
        for i, n in enumerate(pool.map(label_part, tasks)):
            print(i * 2000 + n, flush=True)
    return [item[3] for item in tasks]


def extract(archives, cache):
    import zstandard

    cache.mkdir(parents=True, exist_ok=True)
    for month, digest in PINS["archives"].items():
        path = archives / f"lichess_db_broadcast_2025-{int(month):02}.pgn.zst"
        payload = path.read_bytes()
        if sha256(payload).hexdigest() != digest:
            raise ValueError("Archive checksum")
        with io.TextIOWrapper(
            zstandard.ZstdDecompressor().stream_reader(io.BytesIO(payload)),
            encoding="utf-8-sig",
        ) as stream:
            records = select(stream)
        (cache / f"{month}.json").write_text(json.dumps(records, sort_keys=True))


def check(row, split, seen):
    board = chess.Board(row["fen"])
    identity = key(board)
    if identity in seen or row["split"] != split[row["game"]]:
        raise ValueError("Split or root collision")
    if (
        not board.is_valid()
        or board.is_game_over()
        or chess.Move.from_uci(row["best"]) not in board.legal_moves
    ):
        raise ValueError("Invalid teacher move")
    if (row["cp"] is None) == (row["mate"] is None):
        raise ValueError("Invalid label")
    seen.add(identity)


def export(games, split, parts, out):
    by_split = defaultdict(bytearray)
    seen, used = set(), set()
    stages, counts = Counter(), Counter()
    teacher = None
    mates = 0
    for path in parts:
        part = json.loads(path.read_bytes())
        stamp = part["stamp"]
        signature = (stamp["teacher"], stamp["depth"])
        if teacher and signature != teacher:
            raise ValueError("Mixed teacher settings")
        teacher = signature
        for row in part["rows"]:
            check(row, split, seen)
            used.add(row["game"])
            stages[row["stage"]] += 1
            counts[row["split"]] += 1
            mates += int(row["mate"] is not None)
            by_split[row["split"]].extend(
                (json.dumps(row, sort_keys=True, separators=(",", ":")) + "\n").encode()
            )
    if (
        len(used) < 10000
        or len(seen) < 100000
        or set(counts) != {"train", "validation", "test"}
    ):
        raise ValueError("Incomplete V2")
    info = dict(
        version="sigma-gm-v2",
        pins=PINS,
        source="https://database.lichess.org/broadcast/",
        license=LICENSE,
        attribution="Lichess broadcasts 2025. Standard GM games without player metadata, sampled and labelled with Stockfish.",
        teacher=teacher[0],
        depth=teacher[1],
        threads=1,
        hashMiB=1,
        seed=SEED,
        perspective="white",
        positions=len(seen),
        games=len(used),
        stages=stages,
        counts=counts,
        mates=mates,
        files={},
    )
    by_split["games"] = json.dumps(
        {g: dict(**games[g], split=split[g]) for g in sorted(used)}, sort_keys=True
    ).encode()
    folder = out / "datasets"
    folder.mkdir(parents=True, exist_ok=True)
    for group, raw in by_split.items():
        ext = "json" if group == "games" else "jsonl"
        name = f"sigma-gm-v2-{group}.{ext}.gz"
        data = gzip.compress(bytes(raw), mtime=0)
        info["files"][name] = sha256(data).hexdigest()
        (folder / name).write_bytes(data)
    (folder / "sigma-gm-v2.json").write_text(json.dumps(info, sort_keys=True, indent=2))
    return info


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("frozen", "archives", "stockfish", "work", "out"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    cache = args.work / "selected"
    extract(args.archives, cache)
    g, s, p = prepare(args.frozen, cache)
    roots = list(sample(g, s, p))
    paths = label(roots, args.stockfish, args.work / "parts")
    print(export(g, s, paths, args.out))
