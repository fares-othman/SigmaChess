"""Seeded legal-line evolution for independent and hybrid searches."""

import json
import sys

from .compare import SearchRequest
from .lines import run
from .pso import tactical


def offspring(tree, parent, donor):
    # Protect the root. Inherited moves can be illegal after a crossover.
    cut = tree.rng.randrange(1, tree.depth)
    mutation = tree.rng.randrange(1, tree.depth)
    genes = parent[:cut] + donor[cut:]

    def choose(board, prefix, moves):
        i = len(prefix)
        inherited = genes[i] if i < len(genes) else None
        if inherited in moves:
            if i != mutation or len(moves) == 1 or tree.rng.random() < 0.25:
                return inherited
            moves.remove(inherited)
        weights = [
            1 + tactical(board, m) + 5 * (board.piece_type_at(m.to_square) or 0)
            for m in moves
        ]
        return tree.rng.choices(moves, weights=weights)[0]

    return tree.build(parent[0], choose)


def evolve(tree, roots, rounds=5):
    if not tree.leaves:
        for root in roots:
            tree.build(root, lambda b, p, moves: tree.rng.choice(moves))
        yield tree.rank()
    if tree.depth == 1:
        return
    for _ in range(rounds):
        # Backed-up lines preserve strong defenses, even when siblings mutate.
        population = tree.rank()
        elite = [line for _, line in population[: max(2, len(population) // 3)]]
        for _, parent in population:
            offspring(tree, parent, tree.rng.choice(elite))
        yield tree.rank()


def recommend(req: SearchRequest, limit=5):
    return run(req, "GA", evolve, limit)


if __name__ == "__main__":
    try:
        print(
            json.dumps(recommend(SearchRequest.model_validate_json(sys.stdin.read())))
        )
    except ValueError as error:
        raise SystemExit(str(error)) from None
