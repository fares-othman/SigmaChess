"""Standard chess bitboards, reversible moves and a deterministic position key."""

from random import Random

import chess


def _keys():
    # Fixed order and seed for reproducible 64-bit Zobrist keys across processes.
    rng = Random(0x5349474D4102)
    return tuple(rng.getrandbits(64) for _ in range(12 * 64 + 4 + 8 + 1))


_KEYS = _keys()
_RIGHTS = (chess.BB_A1, chess.BB_H1, chess.BB_A8, chess.BB_H8)
_PROMOTIONS = (chess.QUEEN, chess.ROOK, chess.BISHOP, chess.KNIGHT)


def _piece(color, kind, square):
    return _KEYS[64 * (6 * int(color) + kind - 1) + square]


def _state(board):
    value = _KEYS[-1] if board.turn else 0
    for i, right in enumerate(_RIGHTS):
        if board.castling_rights & right:
            value ^= _KEYS[768 + i]
    if board.ep_square is not None and board.has_legal_en_passant():
        value ^= _KEYS[772 + chess.square_file(board.ep_square)]
    return value


def zobrist(board):
    """Rebuild from the twelve piece masks. Clocks and history are separate."""
    value = _state(board)
    for color in chess.COLORS:
        for kind in chess.PIECE_TYPES:
            for square in chess.scan_forward(board.pieces_mask(kind, color)):
                value ^= _piece(color, kind, square)
    return value


def _pawn_targets(board, source):
    step = 8 if board.turn else -8
    single = source + step
    targets = board.attacks_mask(source) & board.occupied_co[not board.turn]
    if board.ep_square is not None:
        targets |= board.attacks_mask(source) & chess.BB_SQUARES[board.ep_square]
    if not board.occupied & chess.BB_SQUARES[single]:
        targets |= chess.BB_SQUARES[single]
        if chess.square_rank(source) == (1 if board.turn else 6):
            targets |= chess.BB_SQUARES[single + step] & ~board.occupied
    return targets


def legal_moves(board, origins=chess.BB_ALL, destinations=chess.BB_ALL):
    """Enumerate standard moves. Delegate attack tables and king safety to python-chess."""
    own = board.occupied_co[board.turn]
    for source in chess.scan_reversed(own & origins):
        pawn = bool(board.pawns & chess.BB_SQUARES[source])
        targets = _pawn_targets(board, source) if pawn else board.attacks_mask(source)
        for target in chess.scan_reversed(targets & destinations & ~own):
            promote = pawn and chess.square_rank(target) in (0, 7)
            for kind in _PROMOTIONS if promote else (None,):
                move = chess.Move(source, target, kind)
                if not board.is_into_check(move):
                    yield move
    # The library's castling target mask refers to the rook, not the king.
    for move in board.generate_castling_moves(from_mask=origins):
        if destinations & chess.BB_SQUARES[move.to_square]:
            yield move


class Position:
    """Only make/undo may mutate the owned board until it is handed to search."""

    def __init__(self, fen=chess.STARTING_FEN):
        self.board = chess.Board(fen)
        if not self.board.is_valid():
            raise ValueError("Invalid starting position")
        self.key = zobrist(self.board)
        self._keys = []

    def parse(self, uci):
        move = chess.Move.from_uci(uci)
        if (
            not move
            or move.drop
            or move.uci() != uci
            or move
            not in legal_moves(
                self.board,
                chess.BB_SQUARES[move.from_square],
                chess.BB_SQUARES[move.to_square],
            )
        ):
            raise ValueError("Illegal UCI move")
        return move

    def make(self, uci):
        if self.board.is_game_over():
            raise ValueError("Move after game end")
        self._push(self.parse(uci))

    def _push(self, move):
        b = self.board
        color = b.turn
        src, dst = move.from_square, move.to_square
        kind = b.piece_type_at(src)
        key = self.key ^ _state(b) ^ _piece(color, kind, src)
        key ^= _piece(color, move.promotion or kind, dst)
        if b.is_castling(move):
            rank = 0 if color else 7
            start, end = (7, 5) if dst > src else (0, 3)
            key ^= _piece(color, chess.ROOK, chess.square(start, rank))
            key ^= _piece(color, chess.ROOK, chess.square(end, rank))
        elif b.is_capture(move):
            victim = dst
            if b.is_en_passant(move):
                victim += -8 if color else 8
            key ^= _piece(not color, b.piece_type_at(victim), victim)
        self._keys.append(self.key)
        b.push(move)
        self.key = key ^ _state(b)

    def undo(self):
        if not self._keys:
            raise IndexError("No move to undo")
        self.key = self._keys.pop()
        return self.board.pop()


def perft(position, depth):
    """Count exact-depth move paths, ignoring draw adjudication as perft requires."""
    if type(depth) is not int or depth < 0:
        raise ValueError("Expected nonnegative integer depth")
    if depth == 0:
        return 1
    moves = legal_moves(position.board)
    if depth == 1:
        return sum(1 for _ in moves)
    nodes = 0
    for move in moves:
        position._push(move)
        try:
            nodes += perft(position, depth - 1)
        finally:
            position.undo()
    return nodes
