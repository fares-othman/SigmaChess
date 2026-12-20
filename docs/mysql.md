# Database operations

The supported engine is MySQL Community Server 8.4 with InnoDB, UTC and utf8mb4. database/schema.sql is the sole executable bootstrap. No other database engine or hosted identity database is needed. The schema replaces the empty starter. No running system or preexisting account data was supplied. Importing a populated deployment requires a separately tested mapping and an explicit cutover.

## Configuration

| Environment variable | Value |
|---|---|
| MYSQL_HOST, MYSQL_PORT | Defaults 127.0.0.1 and 3306 |
| MYSQL_DATABASE, MYSQL_USER, MYSQL_PASSWORD | Required for database routes |
| MYSQL_SSL_CA | Path to the trusted CA bundle for a remote MySQL host. Enables certificate and hostname verification |
| CODE_SECRET | Server-only random secret of at least 32 characters. Generate with python -c "import secrets; print(secrets.token_urlsafe(48))" |
| SMTP_HOST, SMTP_PORT, SMTP_FROM | STARTTLS SMTP server, default port 587, sender address |
| SMTP_USER, SMTP_PASSWORD | Supply together if the mail server needs authentication |
| WEB_ORIGINS | Comma-separated allowed browser origins. Defaults to http://localhost:8080 |

Set variables in the process environment. Never commit values. Do not expose the service publicly without TLS, a restricted database user, request limits and production monitoring. Missing mail settings prevent sign-up. Tests inject an in-process mail capture. They send no messages.

## Storage decisions

The 20 product tables cover identity, email codes, sessions, six ratings per player, social data, games, analysis and puzzles. match_queue keeps unpaired entries out of the game table. command_receipts prevents a successful move retry from charging the clock twice. review_jobs stores a resume position for a future analysis worker. game_events persists each version with a publication marker. No worker is needed to record events.

MySQL enforces foreign keys immediately. Create the game in assembling state, insert both seats and activate in one transaction. A trigger rejects activation with fewer than two seats. Database checks enforce distinct seats and valid account, AI and guest identities. All four creation paths use this transaction. The current API serializes queue edits through one control row. Revisit contention before load testing. A submitted result updates ratings once inside the game lock. The provisional K factor is 24 and the baseline engine rating is 1000. Rated results are isolated by time category and opponent type. Local games are unrated.

## Clean test and restore drill

Use disposable schemas and a user with schema creation, view and trigger permissions. Set MYSQL_DATABASE=sigma_test and export the other connection variables for Python. Use matching credentials for the MySQL CLI. Tests generate unique synthetic accounts and leave them in the isolated test schema.

```sh
mysql -u sigma_admin -p -e 'CREATE DATABASE sigma_test CHARACTER SET utf8mb4'
mysql -u sigma_admin -p sigma_test < database/schema.sql
mysql -u sigma_admin -p sigma_test < database/reference/sigma_queries.sql
python -m unittest discover -s tests -v
mysqldump -u sigma_admin -p --single-transaction --no-tablespaces --set-gtid-purged=OFF --triggers sigma_test > sigma-test-backup.sql
mysql -u sigma_admin -p -e 'CREATE DATABASE sigma_restore_test CHARACTER SET utf8mb4'
mysql -u sigma_admin -p sigma_restore_test < sigma-test-backup.sql
python -m tests.verify_restore
```

The last step compares every base table by extended checksum and counts views and triggers. Keep backups outside Git. Restore into a new database before selecting it. DDL statements commit implicitly. On a failed fresh installation, keep the original schema intact and repeat on a new empty schema. No in-place production upgrade was attempted.

## Optional Google sign-in

The schema now has 25 tables. google_handoffs is the fourth operational table. It binds the browser confirmation code to the initiating app instance. The API stores the code hash, verified address, subject and expiry for the handoff. It deletes the row on successful exchange and clears expired rows on new callbacks. Provider tokens are not stored.

For an older 23-table installation, the upgrade runner first applies database/migrations/002_google_handoff.sql. This additive migration is safe to repeat. New installations already include it. To roll the service back, disable Google and use the previous MySQL build while leaving the extra table intact.

Set GOOGLE_CLIENT_ID, GOOGLE_CLIENT_SECRET, GOOGLE_COOKIE_SECRET (at least 32 random characters, separate from CODE_SECRET) and GOOGLE_REDIRECT_URI on the server. Register the identical HTTPS URL ending in /v1/auth/google/callback with the provider. Configure the reverse proxy to avoid recording query strings on callback requests. No Google credentials are embedded in Flutter.

When enabled, the app opens the browser and asks the player to copy a single-use handoff code back within five minutes. New accounts still require a profile, Sigma password and email confirmation. First-time linking of existing accounts requires the current Sigma password. Subsequent sign-ins resolve the provider subject. The tests simulate the provider and SMTP boundary. Run an external sign-in and actual email delivery on staging before launch.

## Automatic schema check

Before accepting HTTP or WebSocket traffic, the API checks the selected database. It verifies the foundation tables and applies missing 002 through 006 scripts in order. Both the startup hook and `python -m backend.upgrade` read the same files from database/migrations/. A named MySQL lock serializes concurrent upgrades. MySQL commits DDL implicitly, so retrying after an interruption checks each column again. Once current, startup skips DDL. An unexpected schema, lock timeout or insufficient privileges stops startup.

For existing databases, back up first. Run the command under a deployment identity with the needed CREATE and ALTER privileges if the runtime account is restricted. Use the usual MYSQL_* environment variables, then switch back to the normal application identity for Uvicorn. Use the default ASGI lifespan setting. External workers must be started after the deployment check.

Fresh installs still use database/schema.sql. Upgrade 003 adds rated and expires_at to challenges. Existing rows without expiration become ineligible at upgrade. Keep sessions in UTC. Leave additive columns in place if rolling back application code.

### Temporary game chat (004)

game_messages references the sender's seat. A game row lock serializes posting with the result transaction, which deletes that game's messages. Keep the deadline worker running to settle abandoned games. The API does not copy chat into moves, events or history. Deleting live rows does not erase database logs or existing snapshots. For operational logical backups exclude game_messages data (use --ignore-table=DATABASE.game_messages with the actual schema name and restore the empty table using 004). The checksum drill above uses synthetic data only.

### Account notices (005)

The upgrade adds nullable UTC created_at to notifications. Existing messages keep an unknown date. New notices are inserted in the same transaction as successful account verification or password reset. No password or verification code is saved in a notice.

### Profile images (006)

The users.avatar column is nullable MEDIUMBLOB. Existing users keep their original photo_url until they replace or remove the image. The client only renders image data returned by the API. The service accepts single-frame JPEG and PNG up to 2 MiB and 16 million pixels. It normalizes orientation, crops to a square and stores a 256px JPEG without original metadata. Set an appropriate HTTP request size limit at the reverse proxy for the base64 JSON upload.
