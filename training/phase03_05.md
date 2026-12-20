# Frozen GM batches for phases 3–5

Use the data preparation branch and the same Python dependencies as phase 2.
Download the March, April and May 2025 broadcast archives from
[the Lichess broadcast index](https://database.lichess.org/broadcast/)
into a local archives directory. Keep their original filenames.
Provide the verified January and February JSON paths as the first two arguments.

```sh
python -m unittest training.test_phase02 training.test_phase03_05
python -m training.phase03_05 "$JANUARY" "$FEBRUARY" "$ARCHIVES" "$STORAGE"
```

The generator pins the archive digests, keeps both earlier manifests intact
and writes three content-addressed JSON files under datasets and one report
under runs. Open phase03_05.ipynb in Colab to check the five manifests
and the report against the frozen release. All outputs stay on project Drive.

Each new batch excludes earlier game IDs and overlaps among sampled positions
and their legal one-move successors, ignoring move counters. January is the
original pilot and is reserved as-is. This check does not cover every ply
in the original games. Keep the monthly assignments when labeling later.
Sample with training.dataset.positions per manifest. Do not repartition
the union. No teacher scores are included.

Lichess broadcasts, January–May 2025, [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/).
Selected standard GM games, removed player metadata, normalized moves to UCI
and partitioned by game. Preserve attribution and license with derived data.
