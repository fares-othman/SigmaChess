"""Pure match rules. The caller supplies server time and authenticated seat."""

import chess

CONTROLS = [
    dict(id=key, category=group, initialMs=minutes * 60000, incrementMs=inc)
    for group, presets in (
        ("Rapid", [(15, 10000), (15, 0), (10, 5000), (10, 0)]),
        ("Blitz", [(5, 3000), (5, 0), (3, 3000), (3, 0)]),
        ("Bullet", [(2, 0), (2, 1500)]),
    )
    for minutes, inc in presets
    for key in [f"{minutes}+{inc / 1000:g}"]
]


def apply_move(board, actor, uci, remaining_ms, elapsed_ms, increment_ms):
    if min(remaining_ms, elapsed_ms, increment_ms) < 0:
        raise ValueError("INVALID_TIME")
    if board.is_game_over():
        raise ValueError("FINISHED")
    if actor != board.turn:
        raise ValueError("WRONG_TURN")
    if elapsed_ms >= remaining_ms:
        raise TimeoutError("FLAG")
    try:
        move = board.parse_uci(uci)
    except ValueError as exc:
        raise ValueError("ILLEGAL_MOVE") from exc
    if not move or move.uci() != uci or move not in board.legal_moves:
        raise ValueError("ILLEGAL_MOVE")
    san = board.san(move)
    result = board.copy()
    result.push(move)
    return result, dict(
        uci=uci,
        san=san,
        fenAfter=result.fen(),
        clockAfterMs=remaining_ms - elapsed_ms + increment_ms,
        ply=len(result.move_stack),
    )


def material(board):
    """Report actual captures and current material, including promotion and en passant."""
    values = {
        chess.PAWN: 1,
        chess.KNIGHT: 3,
        chess.BISHOP: 3,
        chess.ROOK: 5,
        chess.QUEEN: 9,
    }
    diff = sum(
        value
        * (len(board.pieces(kind, chess.WHITE)) - len(board.pieces(kind, chess.BLACK)))
        for kind, value in values.items()
    )
    lost = {"white": [], "black": []}
    history = board.copy()
    while history.move_stack:
        move = history.pop()
        victim = history.piece_at(move.to_square)
        if history.is_en_passant(move):
            victim = chess.Piece(chess.PAWN, not history.turn)
        if victim:
            lost["white" if history.turn else "black"].append(victim.symbol().upper())
    for row in lost.values():
        row.sort(key="PNBRQ".index)
    return {"white": lost["white"], "black": lost["black"], "whiteAdvantage": diff}


def claim_reason(board, intended=None):
    """Evaluate an announced move without committing it to the game."""
    if intended is not None:
        try:
            move = board.parse_uci(intended)
        except ValueError:
            return None
        if not move or move.uci() != intended:
            return None
        board = board.copy()
        board.push(move)
        if board.is_checkmate():
            return None
    if board.is_repetition(3):
        return "threefold"
    return "fifty-move" if board.is_fifty_moves() else None


def claim_moves(board):
    # At least seven reversible half-moves precede an intended third occurrence.
    if board.halfmove_clock < 7:
        return []
    if not board.can_claim_threefold_repetition() and board.halfmove_clock < 99:
        return []
    return [m.uci() for m in board.legal_moves if claim_reason(board, m.uci())]
