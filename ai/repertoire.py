"""Standard chess book and Syzygy lookup. A miss always leaves search available."""

from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path
import gzip, json, random
from urllib.parse import urlencode
from urllib.request import urlopen
import chess, chess.syzygy

LINES = {
    "Italian": "e4 e5 Nf3 Nc6 Bc4 Bc5 c3 Nf6",
    "Spanish": "e4 e5 Nf3 Nc6 Bb5 a6 Ba4 Nf6",
    "Sicilian": "e4 c5 Nf3 d6 d4 cxd4 Nxd4 Nf6",
    "French": "e4 e6 d4 d5 Nc3 Nf6",
    "Caro-Kann": "e4 c6 d4 d5 Nc3 dxe4 Nxe4",
    "Queens Gambit": "d4 d5 c4 e6 Nc3 Nf6",
    "Kings Indian": "d4 Nf6 c4 g6 Nc3 Bg7 e4 d6",
    "English": "c4 e5 Nc3 Nf6 g3 d5",
    "Reti": "Nf3 d5 c4 e6 g3 Nf6",
    "London": "d4 Nf6 Nf3 d5 Bf4 e6 e3",
}


def key(b):
    return " ".join(b.fen().split()[:4])


@dataclass(frozen=True)
class Hit:
    move: chess.Move
    source: str
    wdl: int | None = None
    dtz: int | None = None


class Book:
    def __init__(self, counts=None):
        self.manual = defaultdict(Counter)
        self.counts = counts or {}
        for line in LINES.values():
            b = chess.Board()
            for san in line.split():
                m = b.parse_san(san)
                self.manual[key(b)][m.uci()] += 1
                b.push(m)

    @classmethod
    def build(cls, games, minimum=2):
        counts = defaultdict(Counter)
        for game in games.values():
            if game["split"] != "train":
                continue
            b = chess.Board()
            for uci in game["moves"][:20]:
                m = b.parse_uci(uci)
                if not m:
                    raise ValueError("Null move in opening")
                counts[key(b)][uci] += 1
                b.push(m)
        return cls(
            {
                k: {m: n for m, n in row.items() if n >= minimum}
                for k, row in counts.items()
                if max(row.values()) >= minimum
            }
        )

    @classmethod
    def read(cls, path):
        with gzip.open(path) as f:
            data = json.load(f)
        if data["version"] != "sigma-book-1":
            raise ValueError("Invalid opening book")
        return cls(data["counts"])

    def choose(self, b, seed=42):
        if b.ply() >= 20 or b.is_game_over() or b.is_repetition(2):
            return None
        k = key(b)
        legal = {m.uci(): m for m in b.legal_moves}
        for source, table in [("gm", self.counts), ("manual", self.manual)]:
            entries = sorted(
                (m, n)
                for m, n in table.get(k, {}).items()
                if m in legal and type(n) is int and n > 0
            )
            if entries:
                uci = random.Random(f"{seed}/{k}").choices(
                    [m for m, n in entries], weights=[n for m, n in entries]
                )[0]
                return Hit(legal[uci], source)
        return None


def local(b, tb):
    """Rank every legal successor from the mover's perspective. Avoid incomplete tables."""
    choices = []
    for move in b.legal_moves:
        child = b.copy()
        child.push(move)
        outcome = child.outcome()
        if outcome:
            wdl, distance = (2, 1) if outcome.winner == b.turn else (0, 0)
        else:
            wdl = -tb.probe_wdl(child)
            distance = (
                0
                if not wdl
                else 1 if child.halfmove_clock == 0 else 1 + abs(tb.probe_dtz(child))
            )
            if (
                child.halfmove_clock
                and abs(wdl) == 2
                and b.halfmove_clock + distance > 100
            ):
                wdl = 1 if wdl > 0 else -1
            if wdl > 0 and child.can_claim_threefold_repetition():
                wdl = 0
        choices.append(
            (
                wdl,
                -distance if wdl > 0 else distance,
                move.uci(),
                Hit(
                    move,
                    "syzygy",
                    wdl,
                    distance if wdl > 0 else -distance if wdl < 0 else 0,
                ),
            )
        )
    return max(choices)[-1] if choices else None


def online(b, timeout):
    url = "https://tablebase.lichess.ovh/standard?" + urlencode({"fen": b.fen()})
    with urlopen(url, timeout=timeout) as response:
        payload = json.loads(response.read(131072))
    categories = {"win": 2, "cursed-win": 1, "draw": 0, "blessed-loss": -1, "loss": -2}
    if payload.get("category") not in categories or not payload.get("moves"):
        return None
    row = payload["moves"][0]
    move = chess.Move.from_uci(row["uci"])
    if (
        move not in b.legal_moves
        or categories.get(row.get("category")) != -categories[payload["category"]]
    ):
        return None
    return Hit(move, "lichess", categories[payload["category"]], payload.get("dtz"))


def lookup(board, book=None, tables=None, *, allow_online=False, timeout=0.35, seed=42):
    if not board.is_valid() or board.chess960 or board.is_game_over():
        return None
    pieces = board.occupied.bit_count()
    if pieces > 7:
        return book.choose(board, seed) if book else None
    if board.castling_rights:
        return None
    try:
        if pieces <= 5 and tables:
            with chess.syzygy.open_tablebase(str(tables)) as tb:
                return local(board, tb)
        if pieces in (6, 7) and allow_online and timeout > 0:
            return online(board, timeout)
    except (OSError, KeyError, ValueError, TypeError, IndexError, AttributeError):
        return None
    return None


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(
        description="Build a training-only book from GM games.json.gz"
    )
    parser.add_argument("games", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    with gzip.open(args.games) as f:
        book = Book.build(json.load(f))
    data = dict(
        version="sigma-book-1",
        counts=book.counts,
        source="Lichess broadcasts 2025, GM training split, first 20 plies grouped by position",
        license="https://creativecommons.org/licenses/by-sa/4.0/",
    )
    args.output.write_bytes(
        gzip.compress(json.dumps(data, sort_keys=True).encode(), mtime=0)
    )
    print(len(book.counts), sum(map(len, book.counts.values())))
