# Training data

Keep raw games and generated rows outside Git. Use the Drive datasets directory or datasets/local/. The [GM pilot](../docs/training.md) is a reproducible subset of the January 2025 Lichess broadcast. Preserve attribution and the CC BY-SA 4.0 terms. The [evaluation export](https://database.lichess.org/#evals) is a separate CC0 source. Its top variations alone do not give scores for every legal candidate. Keep it separate until the Phase 6 adapter validates coverage and score orientation.

## Pilot contract

1. training.corpus.build verifies the source checksum and selects standard games between two GMs. The manifest carries provenance, seed, counts, UCI moves and non-overlapping train, validation and test game IDs.
2. training.dataset.positions yields split, game ID, ply and board. Deduplication uses the first four FEN fields. Pilot sampling targets one middlegame position per game.
3. training.dataset.generate writes one row per legal candidate. The header is training.dataset.COLUMNS. The FEN describes the position after the UCI move. The score is in centipawns from White's perspective. The first teacher choice is preferred. Forced mate samples are excluded from this regression set.

Record the input SHA-256, source terms, seed, teacher version, depth and dataset revision for each new batch. Keep the test partition out of tuning. Revisit features and sampling after Phase 5.
