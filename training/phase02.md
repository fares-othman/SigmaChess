# Phase 2 • February GM intake

Keep January fixed. Use the February 2025 [Lichess broadcast](https://database.lichess.org/broadcast/lichess_db_broadcast_2025-02.pgn.zst) with its [published checksum](https://database.lichess.org/broadcast/sha256sums.txt). The source and derived game manifests carry [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) attribution. Only preparation code and aggregate metrics belong in Git.

Run from the data branch with the Python requirements installed. Set PILOT to the January gm-*.json path and STORAGE to the folder containing datasets and runs.

```sh
python -m unittest training.test_phase02
python -m training.phase02 "$PILOT" /path/to/feb25.pgn.zst "$STORAGE"
```

| Batch | Train | Validation | Held out | Legal choices before labeling |
| --- | ---: | ---: | ---: | ---: |
| January | 300 | 99 | 99 | 18,245 |
| February | 793 | 264 | 264 | 48,753 |
| Total | 1,093 | 363 | 363 | 66,998 |

February yielded 1,333 accepted games from 18,834 entries. Exclusion of overlap or missing samples left 1,321 positions, with 668 White and 653 Black to move. Run the sampler separately per manifest. Combining the games before sampling would reassign the January test split. Deduplication checks sampled positions and all one-move successors across months and within the new batch. It does not exclude all shared opening sequences. Two independent runs produced the same manifest digest.

The accompanying Colab notebook checks Drive outputs read-only. The counts precede Stockfish labeling and mate exclusions. Keep test labels out of tuning. Recheck sampling if features or position selection change before Phase 6. Training and model promotion remain separate steps.
