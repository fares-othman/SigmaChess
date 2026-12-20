"""Per-search policy. Use ai.advanced.analyze(board, depth=3, policy_factory=Ordering)."""

import chess
from .search import MATE

_VALUES = (0, 100, 320, 330, 500, 900, 20000)


class Ordering:
    def __init__(self):
        self.killers = {}
        self.history = {}

    @staticmethod
    def aspiration(previous):
        return previous - 35, previous + 35

    @staticmethod
    def window(alpha, beta, ply):
        # Terminal nodes have already been checked. The earliest win is next ply.
        return max(alpha, -MATE + ply), min(beta, MATE - ply - 1)

    def cutoff(self, b, move, depth, ply):
        if b.is_capture(move) or move.promotion:
            return
        pair = self.killers.get(ply, ())
        self.killers[ply] = (move,) + tuple(m for m in pair if m != move)[:1]
        key = (b.turn, move)
        self.history[key] = min(1000000, self.history.get(key, 0) + depth * depth)

    def order(self, b, moves, ply, hint):
        killers = self.killers.get(ply, ())

        def rank(m):
            if m == hint:
                return (5, 0)
            if m.promotion or b.is_capture(m):
                victim = b.piece_type_at(m.to_square) or chess.PAWN
                gain = _VALUES[victim] if b.is_capture(m) else 0
                if m.promotion:
                    gain += _VALUES[m.promotion] - 100
                return (4, 32 * gain - _VALUES[b.piece_type_at(m.from_square)])
            if m in killers:
                return (3, -killers.index(m))
            return (2, self.history.get((b.turn, m), 0))

        moves.sort(key=rank, reverse=True)


def exchange(board, move):
    """Static exchange score on a single target, allowing either side to stop."""

    def recapture(m):
        captured = b.piece_type_at(m.to_square) or (
            chess.PAWN if b.is_en_passant(m) else 0
        )
        gain = _VALUES[captured] + (_VALUES[m.promotion] - 100 if m.promotion else 0)
        b.push(m)
        try:
            return gain - max(
                [0]
                + [
                    recapture(reply)
                    for reply in b.generate_legal_captures(to_mask=target)
                ]
            )
        finally:
            b.pop()

    if move not in board.legal_moves:
        raise ValueError("Expected a legal move")
    target = chess.BB_SQUARES[move.to_square]
    b = board.copy(stack=False)
    return recapture(move)


def allocate_ms(remaining_ms, increment_ms=0, moves_left=30):
    """Reserve five percent of the clock and spend at most a fifth per turn."""
    from math import isfinite

    if (
        not all(isfinite(x) and x >= 0 for x in (remaining_ms, increment_ms))
        or type(moves_left) != int
        or moves_left < 1
    ):
        raise ValueError("Invalid clock")
    return int(
        min(remaining_ms / 5, remaining_ms * 0.95 / moves_left + 0.75 * increment_ms)
    )


class Tuned(Ordering):
    """Make each heuristic measurable. Speculative pruning defaults to off."""

    def __init__(
        self,
        *,
        see=False,
        killers=True,
        history=True,
        aspiration=True,
        null=False,
        futility=False,
        lmr=False
    ):
        super().__init__()
        self.see = see
        self.use_killers = killers
        self.use_history = history
        self.use_windows = aspiration
        self.null, self.futility, self.lmr = null, futility, lmr
        self.selective = null or futility or lmr

    def aspiration(self, previous):
        return (
            super().aspiration(previous) if self.use_windows else (-MATE - 1, MATE + 1)
        )

    def cutoff(self, b, move, depth, ply):
        super().cutoff(b, move, depth, ply)
        if not self.use_killers:
            self.killers.clear()
        if not self.use_history:
            self.history.clear()

    def order(self, b, moves, ply, hint):
        super().order(b, moves, ply, hint)
        if self.see and ply and len(moves) > 1:

            def key(m):
                if m == hint:
                    return (3, 0)
                if not (m.promotion or b.is_capture(m)):
                    return (1, 0)
                value = exchange(b, m)
                return (2 if value >= 0 else 0, value)

            moves.sort(key=key, reverse=True)

    def try_null(self, b, d, a, z, p):
        from .evaluation import static

        return bool(
            self.null
            and p
            and d >= 3
            and z == a + 1
            and abs(z) < MATE - 256
            and not b.is_check()
            and b.halfmove_clock < 90
            and b.occupied_co[b.turn] & (b.rooks | b.queens)
            and (static(b) if b.turn else -static(b)) >= z
        )

    def reduction(self, b, m, d, i, a, z, p):
        from .evaluation import static

        if (
            not p
            or z != a + 1
            or abs(a) >= MATE - 256
            or b.is_check()
            or m.promotion
            or b.is_capture(m)
            or b.is_castling(m)
            or b.gives_check(m)
            or b.piece_type_at(m.from_square) == chess.PAWN
            or m in self.killers.get(p, ())
        ):
            return 0
        if (
            self.futility
            and d == 1
            and (static(b) if b.turn else -static(b)) + 150 <= a
        ):
            return None
        return int(self.lmr and d >= 3 and i >= 4)


def _child(job):
    from .advanced import analyze

    b, m, depth, qdepth = job
    b.push(m)
    return analyze(b, depth - 1, qdepth=qdepth, policy_factory=Ordering)


def parallel(board, depth=3, *, workers=2, qdepth=4):
    """Fixed-depth CPU root split. For timed games use analyze with allocate_ms."""
    from concurrent.futures import ProcessPoolExecutor
    from time import perf_counter
    from .advanced import analyze, Analysis

    if type(workers) != int or workers < 1:
        raise ValueError("Invalid worker count")
    start = perf_counter()
    # Use the public validator, including the root terminal adjudication.
    root = analyze(board, depth, qdepth=qdepth, node_limit=0)
    if depth == 1 or workers == 1 or root.move is None:
        return analyze(board, depth, qdepth=qdepth, policy_factory=Ordering)
    moves = list(board.legal_moves)
    with ProcessPoolExecutor(max_workers=min(len(moves), workers)) as pool:
        results = list(
            pool.map(_child, [(board.copy(), m, depth, qdepth) for m in moves])
        )
    pick = max if board.turn else min
    move, r = pick(zip(moves, results), key=lambda item: item[1].score)
    score = r.score
    if abs(score) > MATE - 256:
        score += -1 if score > 0 else 1
    return Analysis(
        move,
        score,
        (move,) + r.pv,
        depth,
        1 + sum(x.nodes for x in results),
        sum(x.qnodes for x in results),
        sum(x.cutoffs for x in results),
        sum(x.hits for x in results),
        False,
        (perf_counter() - start) * 1000,
    )


def benchmark(board, depth=4, qdepth=1):
    """Compare each variant on the same board, without timing assertions or shared tables."""
    from functools import partial
    from .advanced import analyze

    baseline = analyze(board, depth, qdepth=qdepth)
    results = {"plain": baseline}
    for name, settings in {
        "ordered": {},
        "see": {"see": True},
        "no_killers": {"killers": False},
        "no_history": {"history": False},
        "no_aspiration": {"aspiration": False},
        "null": {"null": True},
        "futility": {"futility": True},
        "lmr": {"lmr": True},
    }.items():
        results[name] = analyze(
            board, depth, qdepth=qdepth, policy_factory=partial(Tuned, **settings)
        )
    return results
