"""Select Sigma, Stockfish, or compare both engines."""

import os
from pathlib import Path

import chess
import chess.engine

from .engine import Engine as SigmaEngine

ENGINES = {"sigma", "stockfish", "both"}


def _sigma(board, time_ms):
    result = SigmaEngine().analyze(board, time_ms=time_ms)
    return {
        "engine": "sigma",
        "bestMove": result.move.uci() if result.move else None,
        "scoreCpWhite": result.score,
        "depth": result.completed_depth,
        "timedOut": result.timed_out,
    }


def _stockfish(board, time_ms, path=None):
    binary = path or os.getenv("STOCKFISH_PATH", "stockfish")
    limit = chess.engine.Limit(time=max(0.001, time_ms / 1000))
    with chess.engine.SimpleEngine.popen_uci(
        str(Path(binary)), timeout=max(1.0, time_ms / 1000 + 1.0)
    ) as engine:
        info = engine.analyse(board, limit)
    score = info["score"].pov(chess.WHITE).score(mate_score=100000)
    return {
        "engine": "stockfish",
        "bestMove": info.get("pv", [None])[0].uci()
        if info.get("pv")
        else None,
        "scoreCpWhite": score,
        "depth": info.get("depth"),
        "timedOut": False,
    }


def analyze(board, selector="sigma", *, time_ms=1000, stockfish_path=None):
    """Return one engine result or independent Sigma/Stockfish results.

    Both mode is a comparison, not an undocumented blended move.
    """
    if selector not in ENGINES:
        raise ValueError("Engine must be sigma, stockfish, or both")
    if not isinstance(board, chess.Board) or not board.is_valid():
        raise ValueError("Invalid chess position")
    if type(time_ms) not in (int, float) or time_ms <= 0:
        raise ValueError("time_ms must be positive")

    if selector == "sigma":
        return _sigma(board, time_ms)
    if selector == "stockfish":
        return _stockfish(board, time_ms, stockfish_path)

    return {
        "engine": "both",
        "sigma": _sigma(board, time_ms),
        "stockfish": _stockfish(board, time_ms, stockfish_path),
    }
