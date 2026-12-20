"""Iterative principal variation search for standard chess. Scores are centipawns."""

from dataclasses import dataclass
from math import isfinite
from time import perf_counter
import chess
from .core import zobrist
from .evaluation import static
from .search import MATE, terminal

LIMIT = MATE + 1


@dataclass(frozen=True)
class Analysis:
    move: chess.Move | None
    score: int | None  # White positive. None if no iteration completed.
    pv: tuple[chess.Move, ...]
    completed_depth: int
    nodes: int
    qnodes: int
    cutoffs: int
    hits: int
    stopped: bool
    elapsed_ms: float


@dataclass(frozen=True)
class Entry:
    depth: int
    score: int
    bound: str
    pv: tuple


class Stop(Exception):
    pass


class _Search:
    def __init__(self, deadline, budget, capacity, qdepth, policy):
        self.deadline, self.budget = deadline, budget
        self.capacity, self.qdepth, self.policy = capacity, qdepth, policy
        self.evaluate = getattr(policy, "evaluate", static)
        self.table = {}
        self.selective = getattr(policy, "selective", False)
        self.in_null = False
        self.nodes = self.qnodes = self.cutoffs = self.hits = 0

    def visit(self, b, d, a, z, p):
        if self.nodes >= self.budget or perf_counter() >= self.deadline:
            raise Stop
        self.nodes += 1
        self.qnodes += d <= 0
        sign = 1 if b.turn else -1
        result = terminal(b, p)
        if result is not None:
            return sign * result, ()
        if self.policy:
            a, z = self.policy.window(a, z, p)
            if a >= z:
                return a, ()
        low, high = a, z
        hint = key = None
        best, line = -LIMIT, ()
        if d <= 0:
            # Hard cap even on repeated checks. Before it, search every evasion.
            if d == -self.qdepth:
                return sign * self.evaluate(b), ()
            moves = list(b.legal_moves)
            if not b.is_check():
                best = sign * self.evaluate(b)
                if best >= z:
                    return best, ()
                a = max(a, best)
                moves = [m for m in moves if m.promotion or b.is_capture(m)]
        else:
            if (
                self.selective
                and not self.in_null
                and self.policy.try_null(b, d, a, z, p)
            ):
                b.push(chess.Move.null())
                self.in_null = True
                try:
                    probe, _ = self.visit(b, d - 3, -z, 1 - z, p + 1)
                finally:
                    self.in_null = False
                    b.pop()
                if -probe >= z:
                    self.cutoffs += 1
                    return z, ()
            if self.capacity and not self.in_null:
                # Fivefold repetition needs at least sixteen reversible plies.
                # Include ply for mate distances and clock for automatic draws.
                clock = b.halfmove_clock
                history = (
                    tuple(b.move_stack[-clock:])
                    if clock and clock + d + self.qdepth >= 16
                    else ()
                )
                key = (zobrist(b), p, clock, history)
                entry = self.table.get(key)
                if entry:
                    hint = entry.pv[0]
                    if entry.depth == d and (
                        entry.bound == "exact"
                        or (entry.bound == "lower" and entry.score >= z)
                        or (entry.bound == "upper" and entry.score <= a)
                    ):
                        self.hits += 1
                        return entry.score, entry.pv
            moves = list(b.legal_moves)
        if self.policy:
            self.policy.order(b, moves, p, hint)
        elif hint in moves:
            moves.insert(0, moves.pop(moves.index(hint)))
        for i, m in enumerate(moves):
            reduction = 0
            if self.selective and i and d > 0 and not self.in_null:
                reduction = self.policy.reduction(b, m, d, i, a, z, p)
                if reduction is None:
                    continue
            b.push(m)
            try:
                if reduction:
                    probe, _ = self.visit(b, d - 1 - reduction, -a - 1, -a, p + 1)
                    if -probe <= a:
                        continue
                # Scout subsequent moves, then verify improvements at full width.
                narrow = i > 0 and d > 0 and a + 1 < z
                value, pv = self.visit(b, d - 1, -a - 1 if narrow else -z, -a, p + 1)
                if narrow and a < -value < z:
                    value, pv = self.visit(b, d - 1, -z, -a, p + 1)
            finally:
                b.pop()
            if -value > best:
                best, line = -value, (m,) + pv
            a = max(a, best)
            if a >= z:
                self.cutoffs += 1
                if self.policy and d > 0:
                    self.policy.cutoff(b, m, d, p)
                break
        if key is not None:
            bound = "upper" if best <= low else "lower" if best >= high else "exact"
            if len(self.table) >= self.capacity and key not in self.table:
                self.table.pop(next(iter(self.table)))
            self.table[key] = Entry(d, best, bound, line)
        return best, line


def analyze(
    board,
    depth=3,
    *,
    qdepth=4,
    time_ms=None,
    node_limit=None,
    capacity=50000,
    policy_factory=None
):
    """Run with a fresh table and optional ordering policy per call. Limits are soft in time."""
    start = perf_counter()
    for value, minimum in (
        (depth, 1),
        (qdepth, 0),
        (capacity, 0),
        (node_limit if node_limit is not None else 0, 0),
    ):
        if type(value) is not int or value < minimum:
            raise ValueError("Invalid search bound")
    if (
        depth + qdepth > 128
        or not board.is_valid()
        or board.chess960
        or type(board) != chess.Board
    ):
        raise ValueError("Expected standard chess and at most 128 plies")
    if time_ms is not None and (not isfinite(time_ms) or time_ms < 0):
        raise ValueError("Invalid time budget")
    deadline = start + time_ms / 1000 if time_ms is not None else float("inf")
    policy = policy_factory() if policy_factory else None
    s = _Search(
        deadline,
        node_limit if node_limit is not None else float("inf"),
        capacity,
        qdepth,
        policy,
    )
    b = board.copy()
    score = terminal(b, 0)
    pv = ()
    move = None
    completed = 0
    stopped = False
    if score is None:
        move = min(b.legal_moves, key=chess.Move.uci)
        sign = 1 if b.turn else -1
        for d in range(1, depth + 1):
            try:
                a, z = (
                    (-LIMIT, LIMIT)
                    if not policy or score is None
                    else policy.aspiration(sign * score)
                )
                value, line = s.visit(b, d, a, z, 0)
                if value <= a or value >= z:
                    value, line = s.visit(b, d, -LIMIT, LIMIT, 0)
            except Stop:
                stopped = True
                break
            score, pv, move, completed = sign * value, line, line[0], d
    return Analysis(
        move,
        score,
        pv,
        completed,
        s.nodes,
        s.qnodes,
        s.cutoffs,
        s.hits,
        stopped,
        (perf_counter() - start) * 1000,
    )
