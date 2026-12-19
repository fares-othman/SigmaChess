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
