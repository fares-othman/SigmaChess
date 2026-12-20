"""Compare deployed search settings with one budget on later test positions."""

import json
import sys
from math import ceil
from pathlib import Path
from statistics import mean, median
from time import perf_counter

import chess
import chess.engine

from server.engine import Engine
from server.inference import HYBRID_VERSION, Request, checked_reply, load_weights

from .dataset import positions, rows


def sample(data):
    seen = set()
    for split, key, _, board in positions(data):
        if split != "test":
            continue
        moves = data["games"][key]["moves"]
        if len(moves) <= 50:
            continue
        # Sample beyond the 16–47 ply range used to build the labels.
        target = 49 + len(seen) % 2
        for uci in moves[board.ply() : target]:
            board.push_uci(uci)
        fen = tuple(board.fen().split()[:4])
        if (
            fen not in seen
            and not board.is_game_over()
            and board.legal_moves.count() > 1
        ):
            seen.add(fen)
            yield board


def summarize(results):
    if not results:
        raise ValueError("No eligible positions")
    times = sorted(t for t, _, _, _ in results)
    return {
        "positions": len(times),
        "firstChoice": sum(hit for _, hit, _, _ in results),
        "meanLossCp": round(mean(loss for _, _, loss, _ in results), 2),
        "medianMs": round(median(times), 2),
        "p95Ms": round(times[ceil(0.95 * len(times)) - 1], 2),
        "incomplete": sum(partial for _, _, _, partial in results),
    }


def compare(data, teacher, models, count=40, budget=250):
    starter = Engine(depth=3)
    stats = {"engine_v1": [], HYBRID_VERSION: []}
    white = 0
    for board in sample(data):
        labels = rows(teacher, board, 8)
        if not labels:
            continue
        sign = 1 if board.turn else -1
        white += int(board.turn)
        scores = {r[-3]: sign * r[-2] for r in labels}
        req = Request(
            requestId="evaluation",
            version=0,
            mode="play",
            task="play",
            startFen=chess.STARTING_FEN,
            movesUci=[m.uci() for m in board.move_stack],
            depthPlies=2,
            timeMs=budget,
            seed=42,
        )
        for name, out in stats.items():
            start = perf_counter()
            if name == "engine_v1":
                report = starter.analyze(board, time_ms=budget)
                move = report.move.uci()
                incomplete = report.timed_out
            else:
                move = checked_reply(req, models, board)
                incomplete = move is None
                if incomplete:
                    move = min(m.uci() for m in board.legal_moves)
            ms = (perf_counter() - start) * 1000
            out.append(
                (
                    ms,
                    move == labels[0][-3],
                    max(scores.values()) - scores[move],
                    incomplete,
                )
            )
        if len(stats["engine_v1"]) == count:
            break
    if len(stats["engine_v1"]) != count:
        raise ValueError("Too few comparable positions")
    return {
        "teacher": teacher.id["name"],
        "teacherDepth": 8,
        "white": white,
        "black": count - white,
        "modelSha256": models.digest,
        "budgetMs": budget,
        "results": {k: summarize(v) for k, v in stats.items()},
    }


if __name__ == "__main__":
    data = json.loads(Path(sys.argv[1]).read_text())
    with chess.engine.SimpleEngine.popen_uci(sys.argv[2]) as teacher:
        teacher.configure({"Threads": 1, "Hash": 16})
        print(json.dumps(compare(data, teacher, load_weights(sys.argv[3])), indent=2))
