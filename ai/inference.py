"""Internal, bounded hybrid inference. Never expose hints to a live client."""

import os
from functools import lru_cache
from time import perf_counter
from typing import Literal

from pydantic import Field

from .compare import SearchRequest
from backend.contracts import UCI, Contract, Nonnegative, Token
from .hybrid import HYBRID_VERSION, recommend
from .position_models import PositionModels
from .versions import PILOT_SHA256


class Request(SearchRequest):
    mode: Literal["play", "review"]
    version: Nonnegative
    timeMs: int = Field(ge=0, le=2000)

    def position(self):
        if self.mode != self.task:
            raise ValueError("Inconsistent inference mode")
        return super().position()


class Mate(Contract):
    winner: Literal["white", "black"]
    plies: Nonnegative


class Result(Contract):
    requestId: Token
    version: Nonnegative
    ply: Nonnegative
    modelVersion: str
    modelSha256: str
    status: Literal["ok", "timeout", "terminal"]
    bestMove: UCI | None = None
    playedMove: UCI | None = None
    scoreCpWhite: int | None = None
    playedScoreCpWhite: int | None = None
    mate: Mate | None = None
    playedMate: Mate | None = None
    lossCp: Nonnegative | None = None
    elapsedMs: float


@lru_cache(maxsize=1)
def load_weights(path):
    return PositionModels(path, expected_sha256=PILOT_SHA256)


def configured():
    path = os.environ.get("SIGMA_HYBRID_MODEL")
    return load_weights(path) if path else None


def infer(req: Request, models):
    start = perf_counter()
    board = req.position()
    meta = {
        "requestId": req.requestId,
        "version": req.version,
        "ply": board.ply(),
        "modelVersion": HYBRID_VERSION,
        "modelSha256": models.digest,
        "playedMove": req.playedMove,
    }
    terminal = board.is_game_over()
    remaining = max(0, int(req.timeMs - (perf_counter() - start) * 1000))
    raw = (
        recommend(req.model_copy(update={"timeMs": remaining}), models)
        if remaining or terminal
        else None
    )
    elapsed = (perf_counter() - start) * 1000
    if not terminal and (not raw or raw["status"] != "ok" or elapsed > req.timeMs):
        return Result(**meta, status="timeout", elapsedMs=elapsed)
    return Result(
        **meta,
        status="terminal" if terminal else "ok",
        elapsedMs=elapsed,
        **{
            key: raw[key]
            for key in (
                "bestMove",
                "scoreCpWhite",
                "playedScoreCpWhite",
                "mate",
                "playedMate",
                "lossCp",
            )
        },
    )


def register_model(c):
    """Use the same identity in seats and review jobs across restarts."""
    c.execute(
        """INSERT INTO ai_models(name,version) VALUES('Sigma',%s)
           ON DUPLICATE KEY UPDATE model_id=LAST_INSERT_ID(model_id)""",
        (HYBRID_VERSION,),
    )
    return c.lastrowid


def play_request(game, board, budget):
    return Request(
        requestId=f"{game['game_id']}_{game['version']}",
        version=game["version"],
        mode="play",
        task="play",
        startFen=game["initial_fen"],
        movesUci=[move.uci() for move in board.move_stack],
        depthPlies=2,
        timeMs=int(budget),
        seed=42,
    )


def checked_reply(req, models, board):
    """The caller holds the game row lock through validation and commit."""
    start = perf_counter()
    try:
        result = infer(req, models)
    except (TimeoutError, ValueError):
        return None
    if (
        result.status != "ok"
        or result.requestId != req.requestId
        or result.version != req.version
        or result.ply != board.ply()
        or result.modelVersion != HYBRID_VERSION
        or result.modelSha256 != models.digest
        or not 0 <= result.elapsedMs <= req.timeMs
        or (perf_counter() - start) * 1000 > req.timeMs
        or not result.bestMove
    ):
        return None
    return (
        result.bestMove
        if any(m.uci() == result.bestMove for m in board.legal_moves)
        else None
    )
