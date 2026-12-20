# Sigma Chess v1

Prefix HTTP routes with /v1. Pass the opaque token from /auth/login or /auth/verify as a Bearer authorization header. The server derives the actor. The client supplies no player ID. Interactive request definitions are available at /docs.

## Identity and lobby

- POST /auth/register takes email, username, password, firstName, lastName, birthDate and country. POST /auth/verify takes email and code. POST /auth/resend takes email and purpose (verify or reset). POST /auth/reset takes email, code and a new password. POST /auth/login accepts login and password. POST /auth/logout revokes one session. GET /me returns six ratings and any active match.
- GET /time-controls lists ten presets. POST /games takes mode (friend, random, ai or local), timeControl such as 10+5, rated, optional guest and optional code. Local is always unrated. Pending queue records have state waiting, version 0 and their own UUID. That UUID becomes the match ID when paired.
- GET /games/{id} reloads a snapshot. POST /games/{id}/leave with cancelOnly true only cancels a pending entry. A late cancellation returns 409 and cannot resign a paired game. Use cancelOnly false to confirm resignation. POST /games/{id}/local-finish accepts outcome white-resigns, black-resigns or draw.

## Commands

After 1. e4 d5 send POST /games/{id}/moves with the UUID returned by the lobby and a body like

```json
{"commandId":"m17","expectedVersion":2,"expectedPly":2,"uci":"e4d5"}
```

A command receipt is keyed by game, authenticated actor and commandId. Reusing the key and identical body returns the saved snapshot, including the original clock value. A different body with the same key returns COMMAND_REUSED. The server checks version separately from ply because draw offers and results also advance version. A stale version or ply returns HTTP 409. Reload before choosing another move. A FEN alone cannot recover repetition history, so rules use the recorded UCI sequence.

The server locks the game, verifies membership, receipt, deadline, turn and legality and stores UCI, SAN, new FEN, remaining milliseconds, next deadline, event and receipt in one transaction. With 600000 ms left, 3200 ms elapsed and a 5000 ms increment, the resulting time is 601800 ms. The current Sigma baseline replies inside this transaction. Move inference to a version-checked worker before increasing model latency.

POST /games/{id}/draw accepts expectedVersion and action offer, accept, decline or claim. Only an opponent can answer. A subsequent move clears the offer. Claims support threefold repetition and the fifty-move rule already present on the board. A claim based on an intended future move is not implemented. Run python -m backend.deadlines alongside the API to settle disconnected games.

## Live snapshots and review

Connect to /v1/games/{id}/live using WSS in deployment. Allowed browser origins match WEB_ORIGINS. The first frame must be a JSON object with a token field within eight seconds. Never put the token in the URL. The server checks membership and session validity, sends a snapshot on connection and sends subsequent snapshots on changes. The frame type is snapshot and its game field carries the seat-specific state. Text ping receives pong. A terminal snapshot closes the channel. Flutter falls back to REST and reopens a disconnected subscription. It discards older versions and a stale waiting state.

The initial service queries MySQL versions every half second per connection. It does not yet publish a separate event stream or guarantee replay of each intermediate event. Reconnection reads the latest committed position. GET /games/{id}/moves returns the initial FEN and all persisted positions, including SAN and UCI. GET /me/history returns up to 20 completed matches and a next cursor for ?before=.

Run python -m tests.live_smoke against a disposable MySQL _test database after resolving Flutter dependencies. It launches Uvicorn on loopback, seeds two temporary accounts and runs frontend/tool/live_smoke.dart with tokens passed through stdin. It needs no live email service.

### Private history and player lookup

GET /v1/me/history accepts optional speed (Rapid, Blitz, Bullet), mode (friend, random, local, ai), rated (true or false), outcome (win, loss, draw), opponent (exact account username) and before (exclusive event ID). Use the same filters for subsequent pages. Outcomes are from the authenticated player's seat. Shared-board nicknames never match a username filter.

With opponent, the reply includes profile (username, country, ratings) and record (win, draw, loss) for the viewer against that account. The record respects speed, mode and rated filters across all pages regardless of outcome. Unverified, unknown or mutually blocked accounts return the same 404. A profile query never grants access to another player's private game history.

## Friends and direct challenges

Authenticated GET /v1/social returns friends, incoming, outgoing, blocked, challenges and playing. Use q to search up to twenty other verified usernames excluding existing relationships and blocks. POST /v1/social takes username and action (request, accept, decline, cancel, remove, block, unblock or report). Reports also require a nonempty reason up to 500 characters. Blocking cancels the relationship and pending direct invitations. It excludes future random matches and private code joins in both directions. Existing games keep their normal rules.

POST /v1/challenges takes username, timeControl and rated. The server gives an accepted friend five minutes to answer. The recipient may POST /v1/challenges/{id}/accept or /decline and only the sender may POST /v1/challenges/{id}/cancel. An expired invitation is hidden and cannot be accepted. Acceptance checks both seats are free and creates a single friend game with the sender playing White. The sender can recover it through GET /v1/me.

### Friend conversations (S46)

Authenticated current friends only. Removing a friendship or blocking a player revokes access in both directions. Restoring friendship makes the original history available again.

- GET /v1/messages/{username} returns up to 40 items oldest first, more and seen (latest 40 read outgoing IDs). Use before or after with a positive exclusive message ID. Omit both for the newest page.
- POST to the same path with body (1–1000 characters, trimmed, nonblank) returns the new id.
- POST /v1/messages/{username}/read with ids (1–40) only acknowledges incoming messages from that friend. Friends list rows include unread. Active threads poll every three seconds and acknowledge loaded incoming messages.

### Temporary match messages (S47)

GET /v1/games/{gid}/chat uses the same before/after paging as friend conversations. POST accepts a body with the same limits. Only seated accounts in active random and friend matches can use this thread. There are no receipts. Nonparticipants receive 404, blocked pairs and nonhuman modes receive 403, and a finished match returns 410. A timeout discovered by a chat request commits the game result and purges the thread before returning 410.

### System inbox (S48)

GET /v1/me includes unreadNotifications. GET /v1/notifications returns items, more and unread for the current account. The optional before cursor is a positive, exclusive notification ID. Pages contain the newest 20 entries first. Legacy entries may have null created_at. POST /v1/notifications/{id}/read is idempotent and returns the remaining unread count. Another user's ID returns 404. Account notices do not contain chat messages.

### Account details (S49)

GET /v1/account returns the signed-in player's username, email, firstName, lastName, birthDate, country and photo. POST /v1/account accepts the four editable text/date fields plus optional base64 photo. Omitting photo keeps it, null removes it. The date uses YYYY-MM-DD. Identity fields and unknown keys are rejected. A changed row creates one account notice. The player history response includes a public thumbnail in photo, subject to the existing block rules. Email and birthday remain private.

### Signed-in password change (S49)

Use the signed-in session for all POSTs under /v1/account/password. The account row is locked and session validity rechecked before each operation.

- /send uses the registered address only and returns a masked email and sent flag. Reuse the previous code during the 60-second cooldown. A new code invalidates the previous code and any pending change grant.
- /verify accepts a six-digit code, valid for ten minutes and at most five failed attempts. It consumes the code and returns a five-minute grant bound to the verifying session. Keep the grant in memory only.
- /change accepts the grant and a password of 10–128 characters. Success invalidates outstanding recovery codes, grants and all account sessions, records an account notice and requires sign-in. The same invalidation applies to signed-out password recovery.

### Two-step registration (S15)

The credentials step validates locally. The profile step sends the complete request, including an optional base64 photo in /v1/auth/register or the profile object in /v1/auth/google/exchange. The same photo validation applies as for /v1/account. Invalid image data fails before the user is created or a code is issued. Email confirmation is still required.
