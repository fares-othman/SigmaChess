# Sigma Chess

[Engine V2 setup and path map](docs/phase0.md) · [Colab preflight](training/phase0.ipynb)

Flutter client, FastAPI server and Python chess engine. MySQL 8.4 is the only application database, including tests. The integration suite uses a real dedicated MySQL instance. Review the [handoff](STATUS.md), [Arabic roadmap](ROADMAP.md), [session tracker](docs/sessions.csv) and [screen checklist](docs/screens.csv).

[Arabic comparison against the original design files](docs/design-audit-ar.md)

### Upgrading an existing MySQL installation

FastAPI checks MySQL before serving requests. It applies missing upgrades 002 through 006 once on supported older installations when the account has the required DDL permissions. Current schemas need no DDL privileges. For production, back up first and run `python -m backend.upgrade` as a deployment step with a separate migration account, then start the API with the restricted runtime account. See [upgrade notes](docs/mysql.md). Ship database/migrations/ with the server.

### Run the API

Use Python 3.12 and the MySQL 8.4 client and server. Create an empty schema once as an administrator, then run these commands from the checkout. Substitute your local user for sigma_admin. The schema is a fresh install. Do not run it against a populated database.

```sh
mysql -u sigma_admin -p -e 'CREATE DATABASE sigma CHARACTER SET utf8mb4'
mysql -u sigma_admin -p sigma < database/schema.sql
python -m venv .venv
source .venv/bin/activate
python -m pip install -r backend/requirements.txt
python -m uvicorn backend.api:app --host 127.0.0.1 --port 8000
```

Before starting the server set the environment variables in [the setup guide](docs/mysql.md). On Windows activate with .venv\Scripts\Activate.ps1 and run schema.sql from MySQL Workbench with sigma selected. Use a separate app user with SELECT, INSERT, UPDATE and DELETE on sigma.*. Keep database credentials and mail credentials on the server. The API is available at http://127.0.0.1:8000/docs locally.

### Run Flutter

Use Flutter 3.50.3 with Dart 3.14. From the root run `python prepare_flutter.py` for a fresh platform host, then

```sh
cd client
flutter run -d chrome --web-port 8080 --dart-define=API_URL=http://127.0.0.1:8000
```

Without API_URL, choose a play mode to preview the opening. Use the globe or Menu to switch between Arabic and English. The language follows the device on first use and can be saved independently of the signed-in account. The Friends tab supports direct challenges and private invitations by code. Puzzles, themes and subscriptions have preview pages only.

To check the UI locally, run `flutter pub get`, `dart analyze` and `flutter test --no-pub` in frontend/ without an API_URL override. The match request tests inject an in-memory HTTP client.

For physical devices use the reachable HTTPS API origin without a trailing slash or /v1. The generated client/ directory is ignored. Edit frontend/ and refresh the generated copy using `python prepare_flutter.py --sync`. Session tokens live in memory. Sign in after reopening to recover an active game.

### Friends and challenges

Sign in and open Friends. Search for another verified username, add the player and accept the request on their account. Choose Challenge, set the clock and rated switch, then send. The recipient has five minutes to accept or decline from Friends. The sender plays White. Both players must be free. A private code remains available without adding a friend.

Use Player options to remove a friend, submit a report or block a player. Blocking removes the friendship and cancels pending challenges. Unblocking does not restore a friendship. Reports are stored for later review.

### Review games and compare results

During a game, select a move in the list or use the arrows below the board. Hold the left arrow for the initial position and the right arrow to catch up. Clocks continue and new moves update the total while you browse. Return to the current position to play. After a game, open Review moves and use the flip button for the other perspective.

Open My games from the history icon. Filter by time category, game type, rated status or result. Enter the exact username of a verified player to see their country, six ratings and your shared results. The totals cover every page and include all outcomes. Other players' private games stay hidden.

### Review and test

- [MySQL schema, integration tests and backup drill](docs/mysql.md)
- [Move contract](docs/protocol.md)
- [Original 58-file archive](sources/README.md). Its historical code and PDFs remain unchanged. They are excluded from runtime and test discovery.
- Run `python -m unittest discover -s tests -v` and check the skip count. MySQL integration cases require an initialized database ending in _test.
- In frontend/ run `flutter pub get`, `dart analyze` and `flutter test`.

This development branch has no production deployment. Google sign-in and production mail delivery require real provider configuration and staging tests. No personal account or game records were imported.

Run `python -m backend.deadlines` in another process with the same MySQL configuration to settle games even when both players are offline. The server also checks deadlines when a player connects or submits a command.

For deterministic search comparisons and timing reports, see [Search comparison](docs/search.md).

See [GM data preparation](docs/training.md) for the source, license, checksums and split procedure.
