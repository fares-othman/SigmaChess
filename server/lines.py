"""Shared legal line sampling and adversarial backup for offline experiments."""

from random import Random
from time import perf_counter

import chess

from .classic import evaluateBoard
from .pso import entry
from .search import _Expired, terminal
from .versions import VERSIONS


class Lines:
    def __init__(self, board, depth, rng, deadline, evaluate=evaluateBoard):
        self.board, self.depth, self.rng = board, depth, rng
        self.deadline, self.evaluate = deadline, evaluate
        self.leaves = {}
        self.children = {}

    def check(self):
        if perf_counter() >= self.deadline:
            raise _Expired()

    def build(self, root, choose):
        board = self.board.copy()
        line = (root,)
        board.push(root)
        while True:
            self.check()
            if line in self.leaves:
                return line
            value = terminal(board, len(line))
            if value is not None or len(line) == self.depth:
                if value is None:
                    value = self.evaluate(board)
                self.check()
                self.leaves[line] = value
                for i, move in enumerate(line):
                    self.children.setdefault(line[:i], set()).add(move)
                return line
            move = choose(board, line, list(board.legal_moves))
            board.push(move)
            line += (move,)

    def rank(self, prefix=()):
        # Each player chooses its own best continuation among sampled replies.
        sign = 1 if self.board.turn else -1
        if len(prefix) % 2:
            sign *= -1
        results = []
        for move in self.children[prefix]:
            self.check()
            path = prefix + (move,)
            results.append(
                (self.leaves[path], path) if path in self.leaves else self.rank(path)[0]
            )
        return sorted(
            results, key=lambda row: (-sign * row[0], row[1][len(prefix)].uci())
        )


def candidates(ranking, depth, required=None, limit=5):
    rows = []
    for i, (value, line) in enumerate(ranking):
        if i < limit or line[0] == required:
            rows.append(
                entry(line[0], value, depth) | {"line": [m.uci() for m in line]}
            )
    return rows


def run(req, algorithm, generate, limit):
    if type(limit) is not int or not 1 <= limit <= 32:
        raise ValueError("Expected 1–32 candidates")
    board = req.position()
    required = chess.Move.from_uci(req.playedMove) if req.playedMove else None
    start = perf_counter()
    tree = Lines(board, req.depthPlies, Random(req.seed), start + req.timeMs / 1000)
    outcome = board.outcome()
    rows = []
    status = "ok"
    rounds = nodes = 0
    if not outcome:
        try:
            for ranking in generate(tree, list(board.legal_moves)):
                rows = candidates(ranking, tree.depth, required, limit)
                rounds += 1
                nodes = len(tree.leaves)
        except _Expired:
            status = "partial"
    best = entry(None, terminal(board, 0), 0) if outcome else (rows[0] if rows else {})
    return {
        "requestId": req.requestId,
        "algorithm": algorithm,
        "modelVersion": VERSIONS[algorithm],
        "status": status,
        "reason": outcome.termination.name.lower() if outcome else None,
        "bestMove": best.get("move"),
        "scoreCpWhite": best.get("scoreCpWhite"),
        "mate": best.get("mate"),
        "candidates": rows,
        "depthPlies": tree.depth if rows else 0,
        "generations": rounds,
        "evaluatedLines": nodes,
        "elapsedMs": round((perf_counter() - start) * 1000, 3),
    }
