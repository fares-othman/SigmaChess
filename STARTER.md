# Chess Studio

Flutter client and Python game service for Android, iOS, Windows, macOS and web. The included design preview can be opened independently. The server source requires a configured Supabase project. The shared opponent loads one trained parameter bundle from `server/engine_v1.json`.

## Run the interface

Install Flutter stable, Python 3.11 or newer and the build tools for the target. From this directory run the following commands. The preparation script generates native runners in a new directory and copies the Dart source and the original twelve chess piece images.

```sh
python prepare_flutter.py
cd client
flutter run -d chrome --web-port 8080
```

With no service configuration, explore the opening preview, match choices and account form. Select a target from `flutter devices` for desktop or mobile. Build Windows on Windows and the Apple targets on macOS with Xcode.

## Connect an account and data server

1. Create a Supabase project. Enable email/password authentication and configure the Google provider with a Google OAuth client ID and secret. Register the Supabase callback URL from the provider settings with Google. Enable email confirmation.
2. Add the exact web app URL and native callback `org.chessstudio.app://login-callback` to the Supabase redirect allowlist. The preparation script adds Android and Apple URL schemes. For Windows, register the installer protocol and configure the app_links Windows activation handoff for your executable before testing Google or email confirmation on Windows. Use the native callback as AUTH_REDIRECT on mobile and desktop. Use the published HTTPS origin for web. The Google secret belongs in Supabase.
3. Execute `server/schema.sql` in the project SQL editor. Keep the chess_app schema private. Configure a PostgreSQL login on the server with USAGE on chess_app and SELECT, INSERT and UPDATE on its tables. Use a direct or session-mode PostgreSQL connection with TLS. Supply the server environment variables below through the deployment environment or shell.
4. Install dependencies with `python -m pip install -r server/requirements.txt` and start the API from this directory with `python -m uvicorn server.api:app --host 0.0.0.0 --port 8000`. Use an HTTPS endpoint reachable by each test device for live play.
5. Start the generated Flutter client with public configuration.

```sh
flutter run -d chrome --web-port 8080 --dart-define=SUPABASE_URL=https://PROJECT.supabase.co --dart-define=SUPABASE_ANON_KEY=PUBLIC_KEY --dart-define=API_URL=https://YOUR_API --dart-define=AUTH_REDIRECT=http://localhost:8080
```

| Server environment variable | Value |
|---|---|
| SUPABASE_URL | Supabase project URL |
| SUPABASE_ANON_KEY | Public project key for Auth requests |
| DATABASE_URL | Private connection URL including the database login and sslmode=require |
| WEB_ORIGINS | Comma-separated exact browser origins, e.g. http://localhost:8080 |

## Source files

| File | Language or format | Responsibility |
|---|---|---|
| app/lib/main.dart | Dart | Start the client, manage game state, handle taps, polls and match actions. |
| app/lib/board.dart | Dart | Render the 64 squares and piece images from FEN and show the opening preview. |
| app/lib/move_history.dart | Dart | Group plies by turn, show White and Black separately, and display coordinates such as `e2 e4` with a piece name for promotion. |
| app/lib/account.dart | Dart | Register a player or sign in with email or Google. |
| app/lib/config.dart | Dart | Read client settings and make authenticated game API requests. |
| app/pubspec.yaml and app/assets/pieces/ | YAML and PNG | Declare Flutter dependencies and register the twelve piece images. |
| server/api.py | Python | Authenticate requests, validate turns and moves, match players and update ratings. |
| server/engine.py and server/classic.py | Python | Search and evaluate positions using the trained bundle and the original material and square tables. |
| server/engine_v1.json | JSON | Store trained parameters for the shared opponent. |
| server/schema.sql | SQL | Define the player and game tables, their constraints and the waiting-game index. |
| training/label.py and training/train.py | Python | Label PGN positions and train, tune and export the model. |
| training/bootstrap.csv | CSV | Supply labelled candidate moves for the initial fit. |
| server/requirements.txt and training/requirements.txt | Text | List Python dependencies for serving and training. |
| server/__init__.py | Python | Mark the server directory as a Python package. |
| prepare_flutter.py | Python | Generate platform projects and copy in the client code and assets. |

## Match flow and storage

Supabase Auth owns account identity, email and password hashes. Google users authenticate with Google. The API verifies the access token with the project's Auth service. The public-facing player name and server-owned Elo rating are stored in chess_app.profiles. The Flutter client connects to the API for game data. Its bundle includes only public auth configuration and the API address.

The first random player waits. The next player joins the waiting game. A friend creates a private invitation and shares its code; the other player enters that code using Challenge a friend. The creator plays White in this initial version. Studio AI plays Black. Random games are rated, with an initial rating of 1200 and Elo K of 24. Private and AI practice games are unrated. Online games use a three-second refresh interval. Opening the app again restores the user's active match.

The API reconstructs the position from the move list. It checks the player's identity, turn and expected ply, validates the move using python-chess and saves the updated game in a transaction. Match completion and rating changes share a transaction. Supported endings include resignation and automatic board outcomes. Play is untimed. Draw by agreement and optional draw claims are future controls.

| Endpoint | Purpose |
|---|---|
| GET /me | Profile, rating and active match |
| POST /games | Start or resume a game, join a friend's code or match a waiting opponent |
| GET /games/{id} | Read a participant's game and legal moves |
| POST /games/{id}/move | Submit a UCI move and expected ply |
| POST /games/{id}/leave | Cancel a waiting game or resign an active game |

## One engine

The classic material and piece-square tables from the original ai.py are retained in server/classic.py. The new search in server/engine.py runs depth-four minimax with alpha–beta bounds. Every internal node ranks its legal moves before expansion. The SVM margin, capture value, check flag and promotion value are ordering inputs. ACO chooses their relative weights. Ordering preserves all legal candidates. A small ANN evaluates ordinary leaf positions alongside material, placement and central occupation. Terminal outcomes take priority. GA evolves the evaluation blend, then PSO refines it. Training happens offline. The packaged model is used for every AI match.

The bundled bootstrap.csv contains 11,708 candidate positions sampled from 36 generated short games. Teacher targets and preferred replies come from a simple heuristic using material, piece placement, central occupation, checks and exposed pieces. The bootstrap corpus covers ordinary opening moves. It contains no promotion examples. The trained model is an integration baseline. Its strength against human players and speed at depth four still require measurement. On held-out games the blended evaluator's mean absolute error was 26.22 centipawns against this same heuristic. Opening positions repeat across games. This metric measures agreement with the bootstrap labels.

To repeat the fit with the included data, install training/requirements.txt and run the training module from the repository root. To train against Stockfish, supply a PGN with many varied games and a local Stockfish executable. The labeller analyses all legal candidate moves in positions before the first 20 plies, stores evaluations from White's perspective and labels the highest-ranked move for the SVM. The trainer splits games into training, tuning and held-out sets. Restart the API to load the new bundle.

```sh
python -m pip install -r training/requirements.txt
python -m training.train training/bootstrap.csv
python -m training.label games.pgn /path/to/stockfish labelled.csv
python -m training.train labelled.csv
```

## Integration checks

Check email and Google return flows on each target, including a cold launch on Windows. Use two accounts to match, invite, reconnect and complete a rated game. Check that an unrelated account cannot read the game, and that replaying a move request cannot apply a second move or rating change. Measure server latency for the complete AI reply; this starter computes it in the move request. Move AI search to a worker if that latency exceeds the service request budget.
