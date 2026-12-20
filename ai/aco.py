"""Independent ant colony search over legal replies."""

import json
import sys

from .compare import SearchRequest
from .lines import run
from .pso import tactical


def colony(tree, roots, rounds=5):
    trails = {}

    def choose(board, prefix, moves):
        weights = [
            (1 + tactical(board, m) + 5 * (board.piece_type_at(m.to_square) or 0))
            * (1 + trails.get(prefix + (m,), 0))
            / (1 + 3 * (m in tree.children.get(prefix, ())))
            for m in moves
        ]
        return tree.rng.choices(moves, weights=weights)[0]

    for _ in range(rounds):
        for root in roots:
            tree.build(root, choose)
        ranking = tree.rank()
        yield ranking
        if tree.depth == 1:
            break
        # Evaporate old trails and reinforce each side's preferred edge.
        trails = {key: v * 0.65 for key, v in trails.items()}
        for prefix in tuple(tree.children):
            if prefix and len(prefix) < tree.depth:
                line = tree.rank(prefix)[0][1]
                edge = line[: len(prefix) + 1]
                trails[edge] = trails.get(edge, 0) + 1


def recommend(req: SearchRequest, limit=5):
    return run(req, "ACO", colony, limit)


if __name__ == "__main__":
    try:
        print(
            json.dumps(recommend(SearchRequest.model_validate_json(sys.stdin.read())))
        )
    except ValueError as error:
        raise SystemExit(str(error)) from None
