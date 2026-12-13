# SigmaChess

Flutter mobile and desktop starter, Python game service, engine and training inputs.
Follow [the Arabic roadmap](ROADMAP.md), [weekly plan](docs/SigmaChess-Roadmap.pdf) and [handoff](STATUS.md).

## Reproduce the baseline

Use Python 3.12 from the repository root.

```sh
python -m venv .venv
source .venv/bin/activate
python -m pip install -r server/requirements.txt
python -m unittest discover -s tests -v
python -m uvicorn server.api:app --port 8000
```

On Windows activate with .venv\Scripts\Activate.ps1. GET /v1/time-controls requires no account. Other starter routes require the original Supabase Auth and PostgreSQL setup in [STARTER.md](STARTER.md). The starter still polls. Timed matches, MySQL and WebSocket delivery are roadmap items. Do not use the starter as a production deployment.

For a fresh Flutter checkout run `python prepare_flutter.py`, then `cd client` and `flutter run -d chrome`. Edit app/, the source of truth. The client/ directory is a generated copy. Refresh it after changes using `python -c "import shutil; shutil.copytree('app','client',dirs_exist_ok=True)"` from the repository root. Keep credentials outside Git.

## Source map

- app/lib and app/assets hold the client and pieces. server contains the original service and a separate pure rules module. training includes the baseline data, labeler and trainer.
- db/reference contains the two SQLite attachments extracted from the database guide. Never apply them as MySQL migrations.
- docs/source-manifest.csv records the input hashes of all 58 files before changes. The numbered final guides take precedence over Past Design and Past Architecture. The course assignment is tracked separately from product scope.
- docs/sessions.csv records daily targets and evidence. docs/screens.csv covers 92 states in four platform/language combinations. Keep unverified states pending.

For the 58 original inputs see [restore instructions](sources/README.md). Read the [v1 move contract](docs/protocol.md) before integrating the next game route.
