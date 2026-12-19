"""Deterministic chess search. Each invocation owns its statistics and clock."""

from dataclasses import dataclass
from math import inf, isfinite
from time import perf_counter
from typing import Literal

import chess

MATE = 1_000_000
Algorithm = Literal["minimax", "alpha_beta"]


def terminal(board, ply):
    outcome = board.outcome(claim_draw=False)
    if outcome is None:
        return None
    if outcome.winner is None:
        return 0
    return (MATE - ply) * (1 if outcome.winner else -1)


@dataclass(frozen=True)
class Report:
    algorithm: Algorithm
    move: chess.Move | None
    score: float | None
    requested_depth: int
    completed_depth: int
    nodes: int
    cutoffs: int
    skipped_moves: int
    elapsed_ms: float
    timed_out: bool


class _Expired(Exception):
    pass


class Search:
    def __init__(self, evaluate, priority, algorithm: Algorithm, deadline=inf):
        if algorithm not in ("minimax", "alpha_beta"):
            raise ValueError("Unknown search algorithm")
        self.evaluate = evaluate
        self.priority = priority
        self.prune = algorithm == "alpha_beta"
        self.deadline = deadline
        self.nodes = self.cutoffs = self.skipped = 0

    def check(self):
        if self.deadline != inf and perf_counter() >= self.deadline:
            raise _Expired()

    def visit(self, board, depth, alpha=-inf, beta=inf, ply=0):
        self.check()
        self.nodes += 1
        value = terminal(board, ply)
        if value is not None:
            return value, None
        if depth == 0:
            return self.evaluate(board), None
        white = board.turn
        best = -inf if white else inf
        choice = None
        # Python's stable sort preserves the same legal-move order for equal priorities.
        moves = sorted(
            board.legal_moves, key=lambda m: self.priority(board, m), reverse=True
        )
        for index, move in enumerate(moves):
            board.push(move)
            try:
                score, _ = self.visit(board, depth - 1, alpha, beta, ply + 1)
            finally:
                board.pop()
            if choice is None or (score > best if white else score < best):
                best, choice = score, move
            if self.prune:
                if white:
                    alpha = max(alpha, best)
                else:
                    beta = min(beta, best)
                if beta <= alpha and index + 1 < len(moves):
                    self.cutoffs += 1
                    self.skipped += len(moves) - index - 1
                    break
        return best, choice


def analyze(board, evaluate, priority, algorithm: Algorithm, depth: int, time_ms=None):
    if type(depth) is not int or depth < 1:
        raise ValueError("Depth must be a positive integer")
    if time_ms is not None and (not isfinite(time_ms) or time_ms < 0):
        raise ValueError("Invalid time budget")
    start = perf_counter()
    search = Search(
        evaluate,
        priority,
        algorithm,
        inf if time_ms is None else start + time_ms / 1000,
    )
    score = terminal(board, 0)
    move = None
    completed = 0
    timed_out = False
    if score is not None:
        search.nodes = 1
    else:
        # With no budget we still return a legal move, never a speculative score.
        move = next(iter(board.legal_moves))
        levels = [depth] if time_ms is None else range(1, depth + 1)
        try:
            for level in levels:
                value, candidate = search.visit(board, level)
                search.check()
                score, move, completed = value, candidate, level
        except _Expired:
            timed_out = True
    return Report(
        algorithm,
        move,
        score,
        depth,
        completed,
        search.nodes,
        search.cutoffs,
        search.skipped,
        (perf_counter() - start) * 1000,
        timed_out,
    )
