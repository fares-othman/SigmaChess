"""Independent, seeded particle swarm over legal root moves."""

import json
import sys
from dataclasses import dataclass
from random import Random
from time import perf_counter

import chess

from .classic import evaluateBoard
from .compare import SearchRequest
from .search import MATE, Search, _Expired, terminal
from .versions import VERSIONS


@dataclass
class Particle:
    preference: list[float]
    velocity: list[float]
    personal: int | None = None

    def advance(self, leader, rng):
        # Each remembered move is a one-hot target in preference space.
        for i, x in enumerate(self.preference):
            v = (
                0.65 * self.velocity[i]
                + 1.4 * rng.random() * ((i == self.personal) - x)
                + 1.4 * rng.random() * ((i == leader) - x)
            )
            self.velocity[i] = max(-2.0, min(2.0, v))
            self.preference[i] = x + self.velocity[i]


def tactical(board, move):
    return (
        4 * int(bool(move.promotion))
        + 2 * int(board.gives_check(move))
        + int(board.is_capture(move))
    )


def swarm(board, rng, search, depth, required):
    """Publish only whole generations. Reuse scores within one depth."""
    moves = sorted(board.legal_moves, key=lambda m: m.uci())
    count = len(moves)
    order = list(range(count))
    rng.shuffle(order)
    order.sort(key=lambda i: tactical(board, moves[i]), reverse=True)
    if required:
        index = moves.index(required)
        order.remove(index)
        order.insert(0, index)
    particles = []
    for i in order[:8]:
        values = [rng.random() for _ in moves]
        values[i] = 1.0
        particles.append(Particle(values, [0.0] * count))
    scores = {}
    side = 1 if board.turn else -1

    def rank(i):
        return (-side * scores[i], moves[i].uci())

    for generation in range(6):
        for particle in particles:
            search.check()
            chosen = max(range(count), key=particle.preference.__getitem__)
            if chosen not in scores:
                board.push(moves[chosen])
                try:
                    scores[chosen] = search.visit(board, depth - 1, ply=1)[0]
                finally:
                    board.pop()
            if particle.personal is None or rank(chosen) < rank(particle.personal):
                particle.personal = chosen
        search.check()
        ranking = sorted(scores, key=rank)
        yield [(moves[i], scores[i]) for i in ranking]
        if len(scores) == count:
            break
        for particle in particles:
            particle.advance(ranking[0], rng)
        # Restart one explorer on an unseen move to avoid early collapse.
        unseen = next(i for i in order if i not in scores)
        particles[-1].preference[unseen] = max(particles[-1].preference) + 1.0


def entry(move, score, depth):
    mate = abs(score) >= MATE - depth
    return {
        "move": move.uci() if move else None,
        "scoreCpWhite": None if mate else score,
        "mate": {
            "winner": "white" if score > 0 else "black",
            "plies": MATE - abs(score),
        }
        if mate
        else None,
    }


def recommend(req: SearchRequest, limit=5):
    if type(limit) is not int or not 1 <= limit <= 32:
        raise ValueError("Expected 1–32 candidates")
    board = req.position()
    required = chess.Move.from_uci(req.playedMove) if req.playedMove else None
    start = perf_counter()
    search = Search(evaluateBoard, tactical, "alpha_beta", start + req.timeMs / 1000)
    outcome = board.outcome()
    status = "ok"
    depth = rounds = 0
    best = entry(None, terminal(board, 0), 0) if outcome else None
    ranking = []
    if not outcome:
        try:
            for level in range(1, req.depthPlies + 1):
                search.check()
                for n, completed in enumerate(
                    swarm(board, Random(req.seed), search, level, required), 1
                ):
                    ranking, depth, rounds = completed, level, n
        except _Expired:
            status = "partial"
    candidates = [entry(move, value, depth) for move, value in ranking[:limit]]
    if candidates:
        best = candidates[0]
        if required and not any(r["move"] == req.playedMove for r in candidates):
            candidates.append(entry(required, dict(ranking)[required], depth))
    return {
        "requestId": req.requestId,
        "algorithm": "PSO",
        "modelVersion": VERSIONS["PSO"],
        "status": status,
        "reason": outcome.termination.name.lower() if outcome else None,
        "bestMove": best["move"] if best else None,
        "scoreCpWhite": best["scoreCpWhite"] if best else None,
        "mate": best["mate"] if best else None,
        "candidates": candidates,
        "depthPlies": depth,
        "generations": rounds,
        "evaluatedMoves": len(ranking),
        "nodes": search.nodes,
        "elapsedMs": round(1000 * (perf_counter() - start), 3),
    }


if __name__ == "__main__":
    try:
        print(
            json.dumps(recommend(SearchRequest.model_validate_json(sys.stdin.read())))
        )
    except ValueError as error:
        raise SystemExit(str(error)) from None
