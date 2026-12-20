# Engine V2 preparation

Baseline commit 9d308f0a299e5f8968b21e7c06e978f8dbba72a3 is preserved on baseline/pre-phase-0. The original inputs under sources/ stay unchanged.

| Previous path | Current location |
| --- | --- |
| app/ | frontend/ for Flutter sources, client/ for generated hosts |
| server/ | backend/ for FastAPI, authentication, transport contracts and game state |
| server/ engine modules | ai/ for search, scoring, inference and the baseline weights |
| server/schema.sql and db/ | database/ for schema, migrations and reference queries |

[Deployment](../deployment/README.md) covers runtime packaging. [Dataset contract](../datasets/README.md) covers training rows. [Model registry](../models/README.md) describes artifact selection. Run the [Colab setup](../training/phase0.ipynb) on a free CPU runtime. For a local smoke test after installing training/requirements.txt and downloading the [pilot archive](training.md), run the following command from the repository root.

```sh
python -m training.preflight training/local/jan25.pgn.zst training/local
```

The pilot takes 498 unique positions from 22,851 entries. It writes a digest-named manifest and checks that the storage directories are writable. Repeating the run verifies the same artifact. It does not fit weights or evaluate new positions.

## Engine boundary

ai.inference.Request validates requestId, version, mode and task, startFen, movesUci, depthPlies, timeMs, seed and optional playedMove. The response carries position identity, model version and digest, status, elapsedMs, best move, optional played move, White-relative scores or mate details and optional loss. See [inference](engine-service.md). The backend remains responsible for validating moves and enforcing clocks. The planned post-game analysis choices are Sigma, Stockfish and Both for human and AI opponents.

## Next change

Branch ai/phase-01 from ai/engine-v2. Reproduce current defects with fixed FENs, seeds and limits, then add regression tests before each fix. Compare legal replies, mate and draw handling, both colors, timeout fallback and model loading with the baseline. Keep data preparation on ai/data-preparation. Merge each tested engine stage into ai/engine-v2. Review the integrated engine against main after stage 12.
