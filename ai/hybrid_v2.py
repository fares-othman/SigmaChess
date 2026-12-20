"""Offline hybrid. Search every root, using independent advisors only for ordering."""

from dataclasses import dataclass, replace
from math import isfinite, inf
from random import Random
from time import perf_counter
from .aco import colony
from .advanced import analyze, Analysis
from .evaluation import static
from .ga import evolve
from .lines import Lines
from .optimized import Ordering
from .pso import swarm, tactical
from .search import Search, _Expired

COMPONENTS = ("PSO", "ACO", "GA", "ANN", "SVM", "NNUE")


@dataclass(frozen=True)
class Result:
    search: Analysis
    advisors: dict
    neural: str
    evaluations: int


class Guided(Ordering):
    def __init__(self, priority, evaluate):
        super().__init__()
        self.priority = priority
        self.evaluate = evaluate

    def order(self, b, moves, ply, hint):
        super().order(b, moves, ply, hint)
        if ply == 0:
            moves.sort(key=lambda m: (m == hint, self.priority.get(m, 0)), reverse=True)


def recommend(board, model, depth=3, *, qdepth=2, time_ms=None, seed=42, disabled=()):
    """Use a Phase 7 Model. Timed searches reserve at least 80% for PVS, subject to one evaluation overrun."""
    start = perf_counter()
    off = set(disabled)
    if off.difference(COMPONENTS):
        raise ValueError("Unknown component")
    if time_ms is not None and (not isfinite(time_ms) or time_ms < 0):
        raise ValueError("Invalid clock")
    deadline = inf if time_ms is None else start + time_ms / 1000
    advice_end = inf if time_ms is None else start + time_ms / 5000
    # Validate before starting any advisor, including on terminal boards.
    root = analyze(board, depth, qdepth=qdepth, node_limit=0)
    primary = model.data["winner"]
    if primary in off:
        primary = "NNUE" if primary == "ANN" else "ANN"
    if primary in off:
        primary = None
    weight = model.data["weight"] if primary else 0
    if "SVM" in off:
        weight = 1
    votes, advisors = {}, {}
    count = 0

    def evaluate(b):
        nonlocal count
        count += 1
        if primary is None and "SVM" in off:
            return static(b)
        scores = model.scores(b)
        if primary is None:
            return round(scores["SVM"])
        if "SVM" in off:
            return round(scores[primary])
        return round(weight * scores[primary] + (1 - weight) * scores["SVM"])

    def record(name, ranking):
        chosen = ranking[:5]
        advisors[name] = tuple(m.uci() for m in chosen)
        for i, m in enumerate(chosen):
            votes[m] = votes.get(m, 0) + 5 - i

    if root.move is not None and time_ms != 0:
        b = board.copy()
        roots = sorted(b.legal_moves, key=lambda m: (-tactical(b, m), m.uci()))[:6]
        try:
            if "PSO" not in off:
                search = Search(evaluate, tactical, "alpha_beta", advice_end)
                for ranking in swarm(b, Random(seed), search, 1, roots[0]):
                    leaders = [m for m, _ in ranking]
                record("PSO", leaders)
                roots = list(dict.fromkeys(leaders[:4] + roots))[:6]
            for name, generate, offset in [("ACO", colony, 1), ("GA", evolve, 2)]:
                if name in off:
                    continue
                tree = Lines(
                    b, min(3, depth), Random(seed + offset), advice_end, evaluate
                )
                for result in generate(tree, roots, rounds=2):
                    ordered = [line[0] for _, line in result]
                record(name, ordered)
        except _Expired:
            pass
    budget = None if time_ms is None else max(0, (deadline - perf_counter()) * 1000)
    result = analyze(
        board,
        depth,
        qdepth=qdepth,
        time_ms=budget,
        policy_factory=lambda: Guided(votes, evaluate),
    )
    result = replace(result, elapsed_ms=(perf_counter() - start) * 1000)
    return Result(result, advisors, primary or "none", count)


def ablate(board, model, **options):
    """Compare against base search and each leave-one-out variant with the same seed."""
    result = {"full": recommend(board, model, **options)}
    for name in COMPONENTS:
        result["without_" + name] = recommend(board, model, disabled=(name,), **options)
    plain = analyze(
        board,
        policy_factory=Ordering,
        **{k: v for k, v in options.items() if k != "seed"}
    )
    result["base"] = Result(plain, {}, "none", 0)
    return result


def benchmark(rows, model, *, limit=120, depth=2, qdepth=2, seed=42):
    """Use the first position from every tenth distinct held-out game."""
    if limit < 1:
        raise ValueError("Positive sample required")
    seen = set()
    totals = {}
    count = 0
    import chess

    for row in rows:
        if row["split"] != "test":
            raise ValueError("Expected held-out games")
        if row["game"] in seen:
            continue
        seen.add(row["game"])
        if len(seen) % 10:
            continue
        board = chess.Board(row["fen"])
        for name, r in ablate(
            board, model, depth=depth, qdepth=qdepth, seed=seed
        ).items():
            line = r.search
            if line.move not in board.legal_moves or line.completed_depth != depth:
                raise ValueError("Incomplete search")
            stats = totals.setdefault(name, dict(nodes=0, match=0, ms=0.0))
            stats["nodes"] += line.nodes
            stats["match"] += int(line.move.uci() == row["best"])
            stats["ms"] += line.elapsed_ms
        count += 1
        if count == limit:
            break
    if count != limit:
        raise ValueError("Insufficient distinct games")
    return totals
