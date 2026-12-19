# Sigma Chess • 19 December 2026

[PR 4](https://github.com/fares-othman/SigmaChess/pull/4) merged at bbe22c0. See the [Arabic design audit](docs/design-audit-ar.md) for the current requirement gaps. API startup checks and applies missing 002 and 003 upgrades on supported existing MySQL installations. Restricted production accounts use the deployment command in docs/mysql.md.

## Branch checkpoint

- Verified four startup tests on disposable MySQL 8.4.13 schemas. Also booted the pre-PR-4 schema, ran live HTTP and WebSocket tests and repeated the check as a restricted user. No production database was connected.
- S36–S38 implemented. Find players, manage requests, remove friends, block or unblock, submit reports and challenge friends. Incoming direct invitations refresh on the Friends tab every five seconds. The sender plays White. Invitations expire after five minutes.
- S41–S45 implemented. Browse with arrows or select a move. Hold left for the start and right for the latest position. The live clock continues, and the board stays read-only until returning to the live position. Saved replay supports switching sides.
- My Games → Filter games supports an exact verified username, speed, mode, rating status and outcome. A profile contains only username, country and six ratings. Head-to-head totals are scoped to the signed-in player's games. Blocked accounts cannot look up one another.
- 36 done, 12 partial, 42 planned. See docs/sessions.csv. These are task counts, not a release percentage.
- Play opens first. Compact layouts use bottom tabs. Wider layouts use the header. Arabic and English preferences persist on this device when preference storage is available. Tokens stay in memory.
- Puzzles, themes and subscription are coming-soon screens. The artwork comes from sources/6_Logo_Design/SigmaChess.png.
- Flutter tests cover both languages at 320×640, 360×800, 900×700 and 1440×900, changing window size, invitation drafts, promotion notation and board orientation. Mock HTTP tests double-tap a rated 2+1.5 game on an Arabic phone and English desktop, check one identical request each and return from a synthetic finished game. These tests do not replace device or design review.

## What works locally

- Flutter connects directly to FastAPI. MySQL 8.4 is the only runtime and test database. The 20 product tables and 4 operational tables are in server/schema.sql. The original starter and designs in sources/ are historical evidence only.
- Email registration, verification and resend, password reset, login by username or email, revocation and optional Google browser handoff are implemented. Browser/provider responses and outgoing mail were simulated in tests.
- Four play modes, ten clocks including 2+1.5, six independent ratings starting at 1000, promotion, castling, en passant, capture rows, checks, clock expiration, offers, claims, resignation, results, private history and post-game arrow replay are wired to the client. Friend games support direct challenges and invitation codes.
- Authorized live snapshots and REST recovery work with the same MySQL history. Run the deadline worker described in README.md when both players may disconnect.

## Verification

This branch reran Flutter, the live transport test and the new MySQL tests locally. The upgrade and restore rows are from the foundation run. Check GitHub Actions for the integration result at the current commit.

| Check | Observed locally |
|---|---|
| Python 3.12 against MySQL Community 8.4.13 | 7 social tests and 3 player history tests passed, including concurrent acceptance and block enforcement |
| Flutter 3.50.3 and Dart 3.14.3 | 30 widget and unit tests passed, analyzer clean |
| Release web compilation | Passed with a loopback API address |
| Real Dart transport to Uvicorn over HTTP and WebSocket | Two test accounts paired, moved, retried a capture, reconnected and verified live positions, both result perspectives and filtered history |
| MySQL upgrade | Applied 002 twice to the earlier 23-table schema, ending with 24 tables and all 10 clocks |
| Backup and restore | All 24 extended checksums matched a second schema on the same instance. 10 views and 4 triggers present |

See docs/mysql.md, docs/protocol.md and .github/workflows/sigma.yml for reproduction. The tests run on synthetic accounts. No production data was changed. GitHub Actions status is separate from local results. The Python test environment emitted HTTP client deprecation warnings.

## Remaining work and decisions

1. Run real SMTP and Google flows on HTTPS staging. Add durable session restoration on supported platforms, token rotation, avatar upload and route-level abuse protection. The current client stores its token only in memory and can recover an active match after signing back in.
2. Complete screen-by-screen mobile and desktop acceptance. The tested layouts are 320×640, 360×800, 900×700 and 1440×900 widget surfaces. Native builds and physical devices are unverified.
3. Add chat, notifications and a moderation workflow for submitted reports. Verify invitation delivery with two physical devices.
4. Benchmark matching and live subscriptions before scaling. They use a serialized queue and MySQL version polling. The event log has no separate delivery worker. The starter engine runs inside the move transaction. Complete independent models, hybrid inference, review jobs and developer diagnostics before release.
5. Confirm the provisional rating policy (K=24 and fixed AI baseline 1000), host, domain, physical restore drill and deployment approvals. No deployment, public release or automatic scheduler has been created.

## Resume

Check the remote branch SHA and uncommitted changes first. Resume with S12–S15 for identity and session persistence, or S46–S48 for friend chat, in-game chat and system notifications. Run dart analyze and flutter test from app/ after flutter pub get. Use python prepare_flutter.py --sync only with an existing generated client/. The original schedule is an estimate. docs/sessions.csv records finished and partial work out of order. Preserve sources/ and avoid force pushes. Log evidence before advancing an item to done.
