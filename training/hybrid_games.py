"""Reproducible legality smoke games against a seeded random player."""

import json
import sys
from random import Random

import chess

from server.compare import SearchRequest
from server.hybrid import recommend
from server.position_models import PositionModels
from server.versions import PILOT_SHA256


def game(models, color, seed=42):
    board = chess.Board()
    rng = Random(seed)
    turns = 0
    moves = []
    while not board.is_game_over():
        if board.turn == color:
            req = SearchRequest(
                requestId=f"pilot-{len(moves)}",
                mode="developer",
                task="play",
                startFen=chess.STARTING_FEN,
                movesUci=moves,
                depthPlies=2,
                timeMs=2000,
                seed=seed,
            )
            result = recommend(req, models)
            if result["status"] != "ok" or result["modelSha256"] != PILOT_SHA256:
                raise ValueError("Incomplete or unverified hybrid result")
            move = chess.Move.from_uci(result["bestMove"])
            turns += 1
        else:
            move = rng.choice(list(board.legal_moves))
        if move not in board.legal_moves:
            raise ValueError("Illegal move")
        moves.append(move.uci())
        board.push(move)
    return {
        "color": "white" if color else "black",
        "result": board.result(),
        "reason": board.outcome().termination.name.lower(),
        "hybridTurns": turns,
        "modelVersion": result["modelVersion"],
        "modelSha256": models.digest,
        "moves": moves,
    }


if __name__ == "__main__":
    models = PositionModels(sys.argv[1], expected_sha256=PILOT_SHA256)
    print(json.dumps([game(models, c) for c in chess.COLORS], indent=2))
