"""A single opponent. Positive evaluations favour White."""

from pathlib import Path
import json
import chess
from .search import MATE, Search, analyze, terminal
from .classic import evaluateBoard, getPieceSquareValue, pieceValues

MODEL = Path(__file__).with_name("engine_v1.json")


def position(board):
    material = placement = centre = 0
    for sq, piece in board.piece_map().items():
        sign = 1 if piece.color else -1
        material += sign * pieceValues[piece.piece_type]
        placement += sign * getPieceSquareValue(piece.piece_type, sq, piece.color)
        if sq in (chess.D4, chess.E4, chess.D5, chess.E5):
            centre += sign
    return [material / 100, placement / 100, centre, 1 if board.turn else -1]


def move_features(board, move):
    victim = board.piece_type_at(move.to_square)
    gain = pieceValues.get(victim, 100 if board.is_en_passant(move) else 0)
    return [
        gain / 100,
        int(board.gives_check(move)),
        pieceValues.get(move.promotion, 0) / 100,
        getPieceSquareValue(
            board.piece_type_at(move.from_square), move.to_square, board.turn
        )
        / 100,
    ]


def dot(a, b):
    return sum(x * y for x, y in zip(a, b))


class Engine:
    def __init__(self, depth=4):
        self.depth = depth
        self.model = json.loads(MODEL.read_text()) if MODEL.exists() else None

    def score(self, board, ply=0):
        result = terminal(board, ply)
        return self._static(board) if result is None else result

    def _static(self, board):
        if not self.model:
            return evaluateBoard(board)
        m = self.model
        x = position(board)
        hidden = [
            max(0, dot(x, weights) + bias)
            for weights, bias in zip(m["hidden"], m["bias"])
        ]
        ann = dot(hidden, m["out"]) + m["intercept"]
        return dot([ann, x[0] * 100, x[1] * 100, x[2] * 20], m["blend"])

    def priority(self, board, move):
        f = move_features(board, move)
        if self.model:
            svm = dot(f, self.model["svm"]) + self.model["svm_bias"]
            return dot([svm, f[0], f[1], f[2]], self.model["order"])
        return dot(f, [1, 0.5, 1, 0.05])

    def search(self, board, depth, alpha, beta, ply):
        if depth < 0:
            raise ValueError("Invalid depth")
        return Search(self._static, self.priority, "alpha_beta").visit(
            board, depth, alpha, beta, ply
        )

    def analyze(self, board, algorithm="alpha_beta", *, time_ms=None):
        return analyze(
            board, self._static, self.priority, algorithm, self.depth, time_ms
        )

    def compare(self, board, *, time_ms=None):
        """Each algorithm receives the same optional time allowance."""
        full = self.analyze(board, "minimax", time_ms=time_ms)
        ab = self.analyze(board, "alpha_beta", time_ms=time_ms)
        comparable = (
            not full.timed_out
            and not ab.timed_out
            and full.completed_depth == ab.completed_depth
        )
        return {
            "minimax": full,
            "alpha_beta": ab,
            "agreement": (full.score, full.move) == (ab.score, ab.move)
            if comparable
            else None,
            "pruning_percent": 100 * (full.nodes - ab.nodes) / full.nodes
            if comparable
            else None,
        }

    def reply(self, board, *, time_ms=None):
        return self.analyze(board, time_ms=time_ms).move
