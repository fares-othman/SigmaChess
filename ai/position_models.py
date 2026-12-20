"""Inference for independent position models, separate from the live starter."""

import json
from hashlib import sha256
from pathlib import Path

import chess

from .classic import getPieceSquareValue, pieceValues

VERSION = "sigma-position-1"


def neural_features(board):
    # Six piece kinds for each side, each with 64 binary occupancy inputs.
    x = [0.0] * 768
    balance = 0
    for square, piece in board.piece_map().items():
        offset = 0 if piece.color else 384
        x[offset + (piece.piece_type - 1) * 64 + square] = 1.0
        balance += (1 if piece.color else -1) * pieceValues[piece.piece_type]
    x.extend([balance / 100, 1 if board.turn else -1])
    for side in chess.COLORS:
        x.extend(
            [
                int(board.has_kingside_castling_rights(side)),
                int(board.has_queenside_castling_rights(side)),
            ]
        )
    x.extend(
        int(board.ep_square is not None and chess.square_file(board.ep_square) == file)
        for file in range(8)
    )
    return x


def side_features(board, color):
    occupied = board.occupied_co[color]
    attacks = material = placement = 0
    for square in chess.scan_forward(occupied):
        kind = board.piece_type_at(square)
        material += pieceValues[kind]
        placement += getPieceSquareValue(kind, square, color)
        attacks |= board.attacks_mask(square)
    king = board.king(color)
    ring = chess.BB_KING_ATTACKS[king]
    shield = chess.popcount(ring & occupied & board.pawns)
    pressure = sum(
        board.is_attacked_by(not color, sq) for sq in chess.scan_forward(ring)
    )
    center = chess.popcount(attacks & chess.BB_CENTER)
    return [
        material / 100,
        placement / 100,
        chess.popcount(attacks & ~occupied) / 10,
        shield,
        pressure,
        center,
        int(board.has_castling_rights(color)),
        int(board.is_attacked_by(not color, king)),
    ]


def svm_features(board):
    white = side_features(board, chess.WHITE)
    black = side_features(board, chess.BLACK)
    return [w - b for w, b in zip(white, black)] + [1 if board.turn else -1]


def dot(a, b):
    return sum(x * y for x, y in zip(a, b, strict=True))


class PositionModels:
    def __init__(self, path, *, expected_sha256=None):
        payload = Path(path).read_bytes()
        self.digest = sha256(payload).hexdigest()
        if expected_sha256 is not None and self.digest != expected_sha256:
            raise ValueError("Position model checksum mismatch")
        self.data = json.loads(payload)
        if self.data["version"] != VERSION:
            raise ValueError("Unsupported position model")

    def ann(self, board):
        x = neural_features(board)
        model = self.data["ann"]
        active = [(i, v) for i, v in enumerate(x) if v]
        hidden = [
            max(0, b + sum(v * w[i] for i, v in active))
            for w, b in zip(model["weights"], model["bias"], strict=True)
        ]
        return dot(hidden, model["out"]) + model["intercept"]

    def svm(self, board):
        model = self.data["svm"]
        margin = dot(svm_features(board), model["weights"]) + model["intercept"]
        return margin, margin * model["scale"] + model["offset"]
