"""A single opponent. Positive evaluations favour White."""
from pathlib import Path
import json
import chess
from .classic import evaluateBoard, getPieceSquareValue, pieceValues

MODEL = Path(__file__).with_name("engine_v1.json")
MATE = 1_000_000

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
    return [gain / 100, int(board.gives_check(move)),
            pieceValues.get(move.promotion, 0) / 100,
            getPieceSquareValue(board.piece_type_at(move.from_square), move.to_square, board.turn) / 100]

def dot(a, b):
    return sum(x * y for x, y in zip(a, b))

class Engine:
    def __init__(self, depth=4):
        self.depth = depth
        self.model = json.loads(MODEL.read_text()) if MODEL.exists() else None

    def score(self, board):
        if not self.model:
            return evaluateBoard(board)
        m = self.model
        x = position(board)
        hidden = [max(0, dot(x, weights) + bias) for weights, bias in zip(m['hidden'], m['bias'])]
        ann = dot(hidden, m['out']) + m['intercept']
        return dot([ann, x[0] * 100, x[1] * 100, x[2] * 20], m['blend'])

    def priority(self, board, move):
        f = move_features(board, move)
        if self.model:
            svm = dot(f, self.model['svm']) + self.model['svm_bias']
            return dot([svm, f[0], f[1], f[2]], self.model['order'])
        return dot(f, [1, .5, 1, .05])

    def search(self, board, depth, alpha, beta, ply):
        outcome = board.outcome()
        if outcome:
            if outcome.winner is None:
                return 0, None
            return (1 if outcome.winner else -1) * (MATE - ply), None
        if depth == 0:
            return self.score(board), None
        white = board.turn
        best = -float('inf') if white else float('inf')
        choice = None
        moves = sorted(board.legal_moves, key=lambda m: self.priority(board, m), reverse=True)
        for move in moves:
            board.push(move)
            score, _ = self.search(board, depth - 1, alpha, beta, ply + 1)
            board.pop()
            if choice is None or (white and score > best) or (not white and score < best):
                best, choice = score, move
            if white:
                alpha = max(alpha, best)
            else:
                beta = min(beta, best)
            if beta <= alpha:
                break
        return best, choice

    def reply(self, board):
        return self.search(board, self.depth, -float('inf'), float('inf'), 0)[1]
