# Search comparison

Run locally with the server dependencies installed. No public endpoint or developer access is enabled by this command.

```sh
python -m server.compare <<'JSON'
{"requestId":"review-2","mode":"developer","task":"review","startFen":"rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1","movesUci":["a2a3"],"playedMove":"a7a6","depthPlies":4,"timeMs":250,"seed":7}
JSON
```

The engine validates and replays the supplied history. A review validates playedMove and searches the position before that move. The comparison does not classify the played move. For play, omit playedMove or use null. Both search methods are deterministic at fixed depth and ignore seed. They use identical leaf evaluation and move ordering. A tie keeps the first move.

Scores are centipawns from White's perspective. Automatic draws score zero. Forced mates report the winner and distance in plies separately. The shortest winning line and longest losing line take precedence. Node totals include the root and leaves. Each cutoff skips at least one immediate reply. skippedMoves counts those direct replies. savedNodes subtracts all visited nodes, including descendants.

Each method receives its own timeMs allowance. Timed searches deepen from one ply, include all iterations in their counters and mark unfinished runs partial. Only the last completed iteration supplies a move and score. An interrupted first iteration has no reported move or score. Live play can still choose a legal fallback. The comparison leaves savings and agreement null on partial runs. Fixed-depth Python comparisons omit the time limit and visit only the requested depth.

## Local regression sample

On the initial position with the bundled model, fixed-depth runs on 19 December 2026 returned the following. Counts describe these positions only.

| Plies | Move | Minimax nodes | Alpha-Beta nodes | Cutoffs | Nodes saved |
|---|---|---:|---:|---:|---:|
| 2 | e2e4 | 421 | 60 | 19 | 85.75% |
| 3 | d2d4 | 9323 | 635 | 55 | 93.19% |

The live server keeps depth three and caps search at two seconds, reserving 75 ms from the remaining clock. Deadlines are cooperative and the server rechecks the game clock before submitting a move. This search still holds the match row lock. Load testing and an external worker remain pending.

## Independent PSO candidates (S58)

Run `python -m server.pso` with the same JSON input as the comparison command. This local tool can be used without a model file or database. It does not change the live opponent.

Each particle has a preference and velocity for every legal root move. Up to eight particles start at distinct moves with seeded tie breaking and priority for promotions, checks and captures. Particles move toward personal and swarm leaders. One explorer visits an unseen move each round. Each depth runs up to six rounds, scoring each distinct candidate once with fixed material and piece-square evaluation and Alpha-Beta replies. White maximizes and Black minimizes. This is a sampled shortlist and can miss a stronger move.

The output includes the top five candidates, a mate result or White score, node count, elapsed time and the depth and generation of the last complete ranking. A legal playedMove is seeded first on review and appended if it falls outside the shortlist. On timeout the last whole generation is returned as partial. If none finished, the list is empty. Game-over positions return a reason and null move.

### Reproduce the local benchmark

Prepare games.json and the current labels.csv as described in [training](training.md). Run from the repository root.

```sh
python -m unittest tests.test_pso -v
python -m training.benchmark_pso training/local/games.json training/local/labels.csv
```

Using seed 42, two plies and 250 ms per position, the run completed all 94 held-out positions. The first move matched Stockfish 15.1 at depth eight in 22 positions. The shortlist contained the teacher move in 40. Mean loss was 104.87 centipawns. Median time was 31.99 ms, with a 47.38 ms 95th percentile on the test host. These are pilot measurements on one sample, not a playing-strength rating.

### S59 • Ant colony replies

Feed the same developer JSON to `python -m server.aco`. Each of five
rounds samples one line per root, favoring captures, checks, promotions
and reinforced edges. Local pheromone evaporates by 35% per round.
Only completed rounds count. White maximizes and Black minimizes over
sampled continuations. A mate in a sampled line can have unsampled
defenses. This is not a forced mate proof.

Pass `selector=server.aco.recommend` to training.benchmark_pso.benchmark
with the PSO pilot inputs. At 2 plies, 250 ms, seed 42, all 94 returned,
16 agreed first and 39 in five, mean teacher loss 163.55 cp, median
48.23 ms and p95 68.65 ms locally. Capture weighting was adjusted after
inspecting this pilot (initial mean loss 272.91 cp). Treat these as
exploratory measurements and use fresh data before deployment.

### S60 • Genetic lines and model identity

`python -m server.ga` reads the same JSON. Each root keeps its backed-up
line. Five generations use elite donors, single-point crossover and
mutation, repairing illegal inherited moves against the new position.
At depth one there is no suffix to evolve. Using the S59 benchmark with
`selector=server.ga.recommend`, 94/94 returned, 16 first choices, 42 in
five, mean teacher loss 198.64 cp, median 37.57 ms and p95 55.06 ms.
These pilot results do not establish playing strength.

`python -m server.ai path/to/model.json < request.json` checks the pilot
file against the SHA-256 recorded in docs/position-pilot.json before
running all five independent comparisons. ANN and SVM score the input
board once each. PSO, ACO and GA each get a fresh fixed evaluator and the
full requested time budget, so total runtime can exceed one budget.
Model files remain external. Record new algorithm identifiers in
server/versions.py when changing their behavior.

### S61 • Offline hybrid pilot

Run from the repository root with locally trained pilot weights matching
the recorded digest. The weights and original corpus remain external.

```sh
python -m training.blend model.json positions.csv
python -m server.hybrid model.json < request.json
python -m training.hybrid_games model.json
```

A 0.1 grid search on 3,333 validation examples minimized mean absolute
error at 40% ANN and 60% calibrated SVM (194.21 cp). The hybrid scores
every legal root, retains the initial leader in PSO and reserves a slot
for diversity. ACO samples replies. GA refines the same tree without
discarding previously discovered defenses. Depth one skips both suffix
stages. Each request has one search deadline. A partial response uses the
last complete ranking or no move if even the root pass timed out.

Review retains the played move and reports loss from the mover's side.
Scores are White-relative. Mate distances are separate, with no cp loss
when either value is mate. Sampled lines can miss defenses. Classification
and live serving remain separate tasks.

[Two replayable games](hybrid-games.json) at depth two, seed 42 and
2,000 ms per move ended in checkmate after 37 and 48 plies vs a random
player. All 43 hybrid moves were legal. This checks integration only.
On the same exploratory 94 positions as S59, 2 plies and 250 ms, all
completed, 26 first choices, 37 in five, mean loss 94.12 cp, median
18.40 ms and p95 21.20 ms locally. Independent evaluation against
the live baseline on fresh examples remains S65.
