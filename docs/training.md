# Reproducing the GM data pilot

## Source and terms

The input is the [Lichess January 2025 broadcast export](https://database.lichess.org/broadcast/lichess_db_broadcast_2025-01.pgn.zst). The [broadcast section of the source catalogue](https://database.lichess.org/#broadcasts) identifies these games as [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). The general CC0 statement for other exports does not cover this collection. Retain credit to Lichess, the source and license links, and describe modifications when sharing. Share adapted material under the applicable ShareAlike terms. Review distribution terms before publishing any trained artifacts. This repository change distributes code and aggregate measurements only.

The archive SHA-256 matched the [published list](https://database.lichess.org/broadcast/sha256sums.txt) on 19 December 2026.

```text
301bb574c3aca71d51a070ef7c43954434c10601e90869a262adf21c38801423
```

## Local reproduction

Run in a Python 3.12 environment at the repository root. Put a local Stockfish 15.1 UCI executable on PATH. Use a fresh output directory for each run.

```sh
python -m pip install -r training/requirements.txt
mkdir -p training/local
curl --fail --location https://database.lichess.org/broadcast/lichess_db_broadcast_2025-01.pgn.zst -o training/local/jan25.pgn.zst
python -m training.corpus training/local/jan25.pgn.zst training/local/games.json --seed 42
python -m training.dataset training/local/games.json stockfish training/local/labels.csv --depth 8
```

The archive reader checks the checksum, keeps standard games with both title tags exactly GM, validates the main line and requires at least 20 plies. It discards names, comments, variations and other identifying header fields. A hash of the complete move sequence identifies each game. The seeded order assigns whole games before sampling. The sampler takes one position per game after 16 to 47 plies, skipping duplicate positions across all splits. This sample does not establish opening, endgame or player independence.

The teacher uses one thread and 16 MiB hash, with a fresh game for each position. Every legal candidate needs a line. Features describe the move and resulting position, and scores use White's perspective. The preferred flag identifies the teacher's first choice. Positions with any forced-mate label are left out of centipawn regression. Training honors explicit splits and rejects mixed membership. Older CSV files use whole-game assignment with seed 42.

## Measured pilot

The archive had 22,851 entries including 514 tagged GM on both sides. Fourteen short or excluded games and two duplicates left 498 distinct games. Two independent extractions produced identical manifests. Depth-eight labeling removed 24 positions with mate scores.

| Split | Games selected | Positions labelled | Candidate rows |
|---|---:|---:|---:|
| Training | 300 | 287 | 10,593 |
| Validation | 99 | 93 | 3,333 |
| Test | 99 | 94 | 3,446 |
| Total | 498 | 474 | 17,372 |

The existing bootstrap dataset and deployed model have separate provenance. No strength or generalization claim follows from this data preparation run.

## Independent position models (S56–57)

Generate a new CSV with the current labeler. It now includes the resulting FEN and candidate UCI move. Use the same seed and teacher settings above, then run the following commands.

```sh
python -m unittest training.test_fit_positions -v
python -m training.fit_positions training/local/labels.csv training/local/pilot --seed 42
```

This writes a candidate model and report to a new directory. The deployed engine remains unchanged. The [pilot report](position-pilot.json) contains the complete error curve, software versions, checksums and test measurements. Timings depend on hardware. Recreate the report with the same package versions when comparing weights.

- The ANN reads piece occupancy, material balance, side to move, castling rights and the en passant file. Training used 24 hidden units, a validation MAE checkpoint and patience of eight epochs. Epoch 3 won out of 11 epochs, with training MAE 159.32 and validation MAE 202.06 centipawns.
- A separate linear SVM reads material, piece placement, attacked squares, king shelter and pressure, center control, castling availability, checks and side to move. Its raw margin predicts the favored side. A linear mapping fitted on validation positions translates margins into estimated White scores. Neither model reports a confidence probability.
- Both methods scored every legal candidate from the same 94 held-out positions. Each picks the highest score for White or lowest for Black, resolving ties lexicographically by UCI. Mean loss measures the difference between the teacher's highest-ranked score for the mover and the chosen candidate's teacher score. The timing includes feature extraction and inference per candidate on this machine.

| Scorer | MAE in cp | First choice matches | Mean loss in cp | Median / p95 in µs |
|---|---:|---:|---:|---:|
| Material | 251.22 | 14/94 | 272.98 | Unmeasured |
| ANN | 206.69 | 9/94 | 215.81 | 54.02 / 82.00 |
| SVM | 205.29 | 16/94 | 292.26 | 20.56 / 26.70 |

The ANN reduced mean loss but agreed less often than material alone. The SVM chose more teacher moves but incurred larger losses. Treat these as offline baselines. This small sample excludes forced-mate candidates and does not measure playing strength. Validate future candidates against an unseen corpus before promotion.
