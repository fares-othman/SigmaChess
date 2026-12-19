# Sigma Chess • 19 December 2026

[PR 2](https://github.com/fares-othman/SigmaChess/pull/2) merged at 12f7c88 after all checks passed. Continue S41–S45 on fares/live-review. Push tested increments without force and leave the new PR open for review.

## Branch checkpoint

The live review cursor passes three tests covering new moves, stale responses, interrupted requests and retry. Live and saved review are wired. 26 Flutter tests pass, including Arabic and English moves during review, live clock updates, timeout, retry and board flip. MySQL 8.4.13 passed the extended live smoke and two privacy tests. Profile lookup and filters are wired in My Games. 28 Flutter tests pass. Next run release build and final integration checks.


- 28 done, 16 partial, 46 planned. See docs/sessions.csv. These are task counts, not a release percentage.
- Play opens first. Compact layouts use bottom tabs. Wider layouts use the header. Arabic and English preferences persist on this device when preference storage is available. Tokens stay in memory.
- The Friends shortcut uses the existing private invitation flow. Puzzles, themes and subscription are coming-soon screens. The artwork comes from sources/6_Logo_Design/SigmaChess.png.
- Flutter tests cover both languages at 320×640, 360×800, 900×700 and 1440×900, changing window size, invitation drafts, promotion notation and board orientation. Mock HTTP tests double-tap a rated 2+1.5 game on an Arabic phone and English desktop, check one identical request each and return from a synthetic finished game. These tests do not replace device or design review.

## What works locally

- Flutter connects directly to FastAPI. MySQL 8.4 is the only runtime and test database. The 20 product tables and 4 operational tables are in server/schema.sql. The original starter and designs in sources/ are historical evidence only.
- Email registration, verification and resend, password reset, login by username or email, revocation and optional Google browser handoff are implemented. Browser/provider responses and outgoing mail were simulated in tests.
- Four play modes, ten clocks including 2+1.5, six independent ratings starting at 1000, promotion, castling, en passant, capture rows, checks, clock expiration, offers, claims, resignation, results, private history and post-game arrow replay are wired to the client. Friend games use invitation codes for now.
- Authorized live snapshots and REST recovery work with the same MySQL history. Run the deadline worker described in README.md when both players may disconnect.

## Verification

Flutter checks were rerun on this branch. Database, Python and live transport rows below describe the foundation run. Check GitHub Actions for the integration result at the current commit.

| Check | Observed locally |
|---|---|
| Python 3.12 against MySQL Community 8.4.13 | 21 passed, 0 skipped |
| Flutter 3.50.3 and Dart 3.14.3 | 20 widget and unit tests passed, analyzer clean |
| Release web compilation | Passed with a loopback API address |
| Real Dart transport to Uvicorn over HTTP and WebSocket | Two test accounts paired, moved, retried a capture, reconnected and retrieved history |
| MySQL upgrade | Applied 002 twice to the earlier 23-table schema, ending with 24 tables and all 10 clocks |
| Backup and restore | All 24 extended checksums matched a second schema on the same instance. 10 views and 4 triggers present |

See docs/mysql.md, docs/protocol.md and .github/workflows/sigma.yml for reproduction. The tests run on synthetic accounts. No production data was changed. GitHub Actions status is separate from local results. The Python test environment emitted HTTP client deprecation warnings.

## Remaining work and decisions

1. Run real SMTP and Google flows on HTTPS staging. Add durable session restoration on supported platforms, token rotation, avatar upload and route-level abuse protection. The current client stores its token only in memory and can recover an active match after signing back in.
2. Complete screen-by-screen mobile and desktop acceptance. The tested layouts are 320×640, 360×800, 900×700 and 1440×900 widget surfaces. Native builds and physical devices are unverified.
3. Add social relationships, named challenges, blocking, chat, reports and notifications. A filtered history, head-to-head views and browsing prior positions during live play remain open.
4. Benchmark matching and live subscriptions before scaling. They use a serialized queue and MySQL version polling. The event log has no separate delivery worker. The starter engine runs inside the move transaction. Complete independent models, hybrid inference, review jobs and developer diagnostics before release.
5. Confirm the provisional rating policy (K=24 and fixed AI baseline 1000), host, domain, physical restore drill and deployment approvals. No deployment, public release or automatic scheduler has been created.

## Resume

Check the remote branch SHA and uncommitted changes first. Resume with S12–S15 for identity and session persistence, or S41–S45 for player history and live review. Run dart analyze and flutter test from app/ after flutter pub get. Use python prepare_flutter.py --sync only with an existing generated client/. The original schedule is an estimate. docs/sessions.csv records finished and partial work out of order. Preserve sources/ and avoid force pushes. Log evidence before advancing an item to done.
