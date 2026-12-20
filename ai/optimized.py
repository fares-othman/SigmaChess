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
