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
