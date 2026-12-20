# Phase 1 • Starter engine regression review

Baseline commit `6c9c96ff1b2b382b494460fb774483252382e8c7`. No weights, live game records or training data changed. Hybrid inference still rejects expired results and uses the existing pinned checksum.

## Reproduction

Run `python -m unittest discover -s tests -p test_phase01.py` for assertions and `python -m tests.test_phase01` for measurements. To compare with the baseline, copy just the new test module into a clean checkout of that commit. Each line prints FEN, depth-two move, visited nodes, median milliseconds of five runs, static White score and depth-one move. Search is deterministic, without a clock cap for the timing sample. The request tests use seed 42 and exercise deadlines separately.

| Observation | Baseline | Phase 1 |
| --- | --- | --- |
| Starting position, White or Black to move (cp) | +0.0598 / −0.0422 | 0 / 0 |
| TRAP and its mirror (cp) | +647.0556 / −645.5819 | +646.1861 / −646.1861 |
| Queen takes guarded pawn at depth one | Both colors | Neither |
| Queen takes unguarded pawn at depth one | Both colors | Both colors |
| Depth-two nodes across 12 positions | 526 | 650 |
| Sum of per-position medians, local Python 3.12 | 30.555 ms | 33.819 ms |

The extra nodes came from the two open-rook castling positions. The small timing sample measures cost only. It cannot establish playing strength. The starter evaluates the ANN at neutral tempo and subtracts its color mirror before blending. At the capture horizon it considers one extra legal recapture, or every evasion when in check. This bounded heuristic can miss longer exchanges and quiet threats. The reported depth remains the completed nominal depth.

The tests compare legal reply pairs with python-chess for both colors, including promotions, castling and en passant. They cover a pinned defender, timeout restoration, canonical castling notation, and checkmate at the 75-move boundary. Missing starter weights use classic evaluation. Malformed weights give a warning and use the same fallback. With no completed iteration the starter returns the first legal UCI alphabetically and no score.
