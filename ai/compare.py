"""Local developer search comparison. Read one JSON request from stdin."""

import json
import sys
from typing import Literal

from pydantic import Field

from backend.contracts import Contract, Token, UCI
from .core import Position
from .engine import Engine, MATE


class SearchRequest(Contract):
    requestId: Token
    mode: Literal["developer"]
    task: Literal["play", "review"]
    startFen: str = Field(max_length=160)
    movesUci: list[UCI] = Field(max_length=2000)
    playedMove: UCI | None = None
    depthPlies: int = Field(ge=1, le=12)
    timeMs: int = Field(ge=0, le=60000)
    seed: int

    def position(self):
        state = Position(self.startFen)
        for uci in self.movesUci:
            state.make(uci)
        if self.task == "review":
            if not self.playedMove or state.board.is_game_over():
                raise ValueError("Review requires a legal played move")
            state.parse(self.playedMove)
        elif self.playedMove is not None:
            raise ValueError("Play requires a null playedMove")
        return state.board


def serialize(run):
    mate = run.score is not None and abs(run.score) >= MATE - run.requested_depth - 1
    return {
        "status": "partial" if run.timed_out else "ok",
        "depthPlies": run.completed_depth,
        "bestMove": run.move.uci() if run.move and run.completed_depth else None,
        "scoreCpWhite": None if mate or run.score is None else round(run.score),
        "mate": (
            {
                "winner": "white" if run.score > 0 else "black",
                "plies": int(MATE - abs(run.score)),
            }
            if mate
            else None
        ),
        "nodes": run.nodes,
        "cutoffs": run.cutoffs,
        "skippedMoves": run.skipped_moves,
        "elapsedMs": round(run.elapsed_ms, 3),
    }


def compare(req: SearchRequest):
    board = req.position()
    result = Engine(req.depthPlies).compare(board, time_ms=req.timeMs)
    full, ab = result["minimax"], result["alpha_beta"]
    return {
        "requestId": req.requestId,
        "engine": "search",
        "status": "partial" if full.timed_out or ab.timed_out else "ok",
        "requestedDepth": req.depthPlies,
        "minimax": serialize(full),
        "alphaBeta": serialize(ab),
        "agreement": result["agreement"],
        "savedNodes": (
            full.nodes - ab.nodes if result["agreement"] is not None else None
        ),
        "savedPercent": result["pruning_percent"],
    }


if __name__ == "__main__":
    try:
        print(json.dumps(compare(SearchRequest.model_validate_json(sys.stdin.read()))))
    except ValueError as error:
        raise SystemExit(str(error)) from None
