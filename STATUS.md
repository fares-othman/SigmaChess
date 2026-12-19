# Sigma Chess • 19 December 2026

[Pull request 1](https://github.com/fares-othman/SigmaChess/pull/1) landed on main at 637c190. Continue S16 and S17 on fares/flutter-ar-en. Push each tested increment to this branch and leave the merge for owner review.

## Branch checkpoint

Language selection, persistent local preference and bilingual account dialogs pass 8 Flutter tests. Game, history and replay text translated. Both board orientations pass in both languages with 9 tests total. Responsive tabs and mode selection in place. 14 Flutter tests pass including tab journeys and resize. Next verify request payloads and build the final web client.

## What works locally

- Flutter connects directly to FastAPI. MySQL 8.4 is the only runtime and test database. The 20 product tables and 4 operational tables are in server/schema.sql. The original starter and designs in sources/ are historical evidence only.
- Email registration, verification and resend, password reset, login by username or email, revocation and optional Google browser handoff are implemented. Browser/provider responses and outgoing mail were simulated in tests.
- Four play modes, ten clocks including 2+1.5, six independent ratings starting at 1000, promotion, castling, en passant, capture rows, checks, clock expiration, offers, claims, resignation, results, private history and post-game arrow replay are wired to the client. Friend games use invitation codes for now.
- Authorized live snapshots and REST recovery work with the same MySQL history. Run the deadline worker described in README.md when both players may disconnect.

## Verification

| Check | Observed locally |
|---|---|
| Python 3.12 against MySQL Community 8.4.13 | 21 passed, 0 skipped |
| Flutter 3.50.3 and Dart 3.14.3 | 7 widget and unit tests passed, analyzer clean |
| Release web compilation | Passed with a loopback API address |
| Real Dart transport to Uvicorn over HTTP and WebSocket | Two test accounts paired, moved, retried a capture, reconnected and retrieved history |
| MySQL upgrade | Applied 002 twice to the earlier 23-table schema, ending with 24 tables and all 10 clocks |
| Backup and restore | All 24 extended checksums matched a second schema on the same instance. 10 views and 4 triggers present |

See docs/mysql.md, docs/protocol.md and .github/workflows/sigma.yml for reproduction. The tests run on synthetic accounts. No production data was changed. GitHub Actions status is separate from local results. The Python test environment emitted HTTP client deprecation warnings.

## Remaining work and decisions

1. Run real SMTP and Google flows on HTTPS staging. Add durable session restoration on supported platforms, token rotation, avatar upload and route-level abuse protection. The current client stores its token only in memory and can recover an active match after signing back in.
2. Build the Arabic and English navigation shell and complete screen-by-screen mobile and desktop acceptance. The tested layouts are 360×800 and 1440×900 widget surfaces. Native builds and physical devices are unverified.
3. Add social relationships, named challenges, blocking, chat, reports and notifications. A filtered history, head-to-head views and browsing prior positions during live play remain open.
4. Benchmark matching and live subscriptions before scaling. They use a serialized queue and MySQL version polling. The event log has no separate delivery worker. The starter engine runs inside the move transaction. Complete independent models, hybrid inference, review jobs and developer diagnostics before release.
5. Confirm the provisional rating policy (K=24 and fixed AI baseline 1000), host, domain, physical restore drill and deployment approvals. No deployment, public release or automatic scheduler has been created.

## Resume

Check the remote branch SHA and uncommitted changes first. Use S12–S17 for remaining identity, session and navigation work. The original schedule is an estimate. docs/sessions.csv records finished and partial work out of order. Preserve sources/ and avoid force pushes. Log evidence before advancing an item to done.
