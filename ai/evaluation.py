"""White-relative, tapered centipawn evaluation for standard chess."""

import chess

from .classic import getPieceSquareValue, pieceValues
from .search import terminal

# Two queens, four rooks and eight minors give 24 phase units.
_UNITS = (0, 0, 1, 1, 2, 4, 0)
_FILES = chess.BB_FILES


def phase(board):
    return min(
        24,
        sum(
            _UNITS[k] * chess.popcount(board.pieces_mask(k, c))
            for c in chess.COLORS
            for k in range(2, 6)
        ),
    )


def _pawns(ours, theirs, color, mg):
    score = 0
    for file, mask in enumerate(_FILES):
        on_file = ours & mask
        if not on_file:
            continue
        adjacent = (mask >> 1 if file else 0) | (mask << 1 if file < 7 else 0)
        score -= 14 * (chess.popcount(on_file) - 1)
        if not adjacent & ours:
            score -= 12 * chess.popcount(on_file)
        for sq in chess.scan_forward(on_file):
            rank = chess.square_rank(sq)
            forward = (
                (chess.BB_ALL << (8 * (rank + 1))) if color else (1 << (8 * rank)) - 1
            )
            if forward & (on_file | ((mask | adjacent) & theirs)):
                continue
            advanced = (rank if color else 7 - rank) - 1
            score += (8 + 3 * advanced**2) * (48 - mg) // 24
    return score


def _side(b, c, mg):
    own, enemy = b.occupied_co[c], b.occupied_co[not c]
    pawns = b.pawns & own
    king = b.king(c)
    ring = chess.BB_KING_ATTACKS[king]
    attacks = mobility = pst = material = 0
    for sq in chess.scan_forward(own):
        kind = b.piece_type_at(sq)
        if kind != chess.KING:
            material += pieceValues[kind]
        targets = b.attacks_mask(sq)
        attacks |= targets
        if kind not in (chess.KING, chess.PAWN):
            mobility += chess.popcount(targets & ~own & b.pin_mask(c, sq))
        placement = getPieceSquareValue(kind, sq, c)
        if kind == chess.KING:
            # Centralize the king in endings, keeping the opening shelter incentive.
            central = 14 - 10 * min(
                chess.square_distance(sq, s) for s in (27, 28, 35, 36)
            )
            placement = (mg * placement + (24 - mg) * central) // 24
        pst += placement
    pressure = sum(
        chess.popcount(b.attackers_mask(not c, s)) for s in chess.scan_forward(ring)
    )
    safety = 8 * chess.popcount(ring & pawns) - 6 * pressure
    threats = 0
    for target in chess.scan_forward(attacks & enemy & ~b.kings):
        value = pieceValues[b.piece_type_at(target)]
        threats += min(55, value // (45 if b.is_attacked_by(not c, target) else 10))
    return dict(
        material=material,
        placement=pst,
        mobility=2 * mobility,
        center=5 * chess.popcount(attacks & chess.BB_CENTER),
        king=safety * mg // 24,
        threats=threats,
        pawns=_pawns(pawns, b.pawns & enemy, c, mg),
        bishop_pair=28 if chess.popcount(own & b.bishops) >= 2 else 0,
    )


def breakdown(board):
    """Static terms only. The search adjudicates draws and mates first."""
    mg = phase(board)
    white, black = (_side(board, color, mg) for color in chess.COLORS)
    return {term: value - black[term] for term, value in white.items()}


def static(board):
    return sum(breakdown(board).values())


def evaluate(board, ply=0):
    result = terminal(board, ply)
    return static(board) if result is None else result
