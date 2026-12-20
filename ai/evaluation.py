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


def _activity(b, c, own, enemy, attacks, mg):
    pawns = b.pawns & own
    foes = b.pawns & enemy
    forward = chess.shift_up if c else chess.shift_down

    def coverage(mask):
        return chess.shift_left(mask) | chess.shift_right(mask)

    # Pawn spans include the current attack rank and every future rank.
    def span(mask, up):
        result = 0
        while mask:
            mask = up(mask)
            result |= mask
        return coverage(result)

    danger = coverage((chess.shift_down if c else chess.shift_up)(foes))
    supported = coverage(forward(pawns))
    challengers = span(foes, chess.shift_down if c else chess.shift_up)
    front = (
        chess.BB_RANK_5 | chess.BB_RANK_6 if c else chess.BB_RANK_4 | chess.BB_RANK_3
    )
    holes = front & ~challengers & ~foes
    rooks = 0
    for sq in chess.scan_forward(b.rooks & own):
        file = _FILES[sq % 8]
        if not file & pawns:
            rooks += 8 if file & foes else 16
        if sq // 8 == (6 if c else 1):
            rooks += 12
    backward = forward(pawns) & danger & ~span(pawns, forward) & ~b.occupied
    return dict(
        rook_activity=rooks,
        backward=-9 * chess.popcount(backward),
        outposts=18 * chess.popcount(holes & supported & own & b.knights),
        space=chess.popcount(front & attacks & ~danger & ~own) * mg // 12,
        weak_squares=3 * chess.popcount(holes & supported),
        coordination=3 * chess.popcount(own & attacks & ~b.pawns & ~b.kings),
        promotion=chess.popcount(
            forward(pawns) & ~b.occupied & (chess.BB_RANK_8 if c else chess.BB_RANK_1)
        )
        * 45
        * (24 - mg)
        // 24,
    )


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
        **_activity(b, c, own, enemy, attacks, mg),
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
