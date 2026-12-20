"""Offline hybrid pilot. One clock, one score scale, no live API changes."""

import json
import sys
from random import Random
from time import perf_counter

import chess

from .aco import colony
from .compare import SearchRequest
from .ga import evolve
from .lines import Lines, candidates
from .position_models import VERSION, PositionModels
from .pso import entry, swarm, tactical
from .search import Search, _Expired, terminal
from .versions import PILOT_SHA256, VERSIONS

HYBRID_VERSION = "hybrid-1"


def shortlist(board, initial, tree, required, scores):
    # PSO's one-ply visits reuse the complete root pass. Anchor its leader.
    leader = initial[0][1][0]
    search = Search(
        lambda b: scores[b.peek()]["scoreCpWhite"],
        tactical,
        "alpha_beta",
        tree.deadline,
    )
    for ranking in swarm(board, tree.rng, search, 1, leader):
        selected = [move for move, _ in ranking[:4]]
    if leader not in selected:
        selected.insert(0, leader)
    # Reserve a slot for a different originating square where possible.
    used = {m.from_square for m in selected}
    alternatives = [path[0] for _, path in initial if path[0] not in selected]
    if alternatives:
        selected.append(
            next(
                (m for m in alternatives if m.from_square not in used), alternatives[0]
            )
        )
    if required and required not in selected:
        selected.append(required)
    return selected


def recommend(req, models):
    board = req.position()
    start = perf_counter()
    required = chess.Move.from_uci(req.playedMove) if req.playedMove else None
    scores = {}
    stages = {}
    rows = []
    status = "ok"
    depth = 0
    outcome = board.outcome()

    def blended(b):
        ann = models.ann(b)
        svm = models.svm(b)[1]
        score = round(0.4 * ann + 0.6 * svm)
        if depth == 0:
            scores[b.peek()] = {
                "annCpWhite": ann,
                "svmCpWhite": svm,
                "scoreCpWhite": score,
            }
        return score

    deadline = start + req.timeMs / 1000
    tree = Lines(board, req.depthPlies, Random(req.seed), deadline, blended)
    if not outcome:
        try:
            roots = Lines(board, 1, tree.rng, deadline, blended)
            for move in board.legal_moves:
                roots.build(move, None)
            initial = roots.rank()
            depth = 1
            rows = candidates(initial, depth, required)
            stages["initial"] = rows
            stages["evaluations"] = {m.uci(): v for m, v in scores.items()}
            selected = shortlist(board, initial, tree, required, scores)
            stages["PSO"] = [m.uci() for m in selected]
            if req.depthPlies > 1:
                for name, generate in (("ACO", colony), ("GA", evolve)):
                    for ranking in generate(tree, selected):
                        depth = tree.depth
                        rows = candidates(ranking, depth, required)
                        stages[name] = rows
        except _Expired:
            status = "partial"

    best = entry(None, terminal(board, 0), 0) if outcome else (rows[0] if rows else {})
    played = next((row for row in rows if row["move"] == req.playedMove), {})
    cp = best.get("scoreCpWhite")
    actual = played.get("scoreCpWhite")
    loss = None
    if cp is not None and actual is not None:
        loss = (cp - actual) * (1 if board.turn else -1)
    return {
        "requestId": req.requestId,
        "engine": "hyberdAi",
        "modelVersion": HYBRID_VERSION,
        "components": VERSIONS | {"position": VERSION},
        "modelSha256": models.digest,
        "status": status,
        "depthPlies": depth,
        "reason": outcome.termination.name.lower() if outcome else None,
        "bestMove": best.get("move"),
        "scoreCpWhite": cp,
        "mate": best.get("mate"),
        "playedMove": req.playedMove,
        "playedScoreCpWhite": actual,
        "playedMate": played.get("mate"),
        "lossCp": loss,
        "candidates": rows,
        "stages": stages,
        "elapsedMs": round((perf_counter() - start) * 1000, 3),
    }


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Expected pilot model path")
    try:
        req = SearchRequest.model_validate_json(sys.stdin.read())
        models = PositionModels(sys.argv[1], expected_sha256=PILOT_SHA256)
        print(json.dumps(recommend(req, models)))
    except ValueError as error:
        raise SystemExit(str(error)) from None
