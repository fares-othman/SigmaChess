# Proposed v1 move flow

This protocol is testable in server/contracts.py. The original /games/{gid}/move endpoint has not been migrated. GET /v1/time-controls is available.

POST /v1/games/g42/moves with an authenticated session after e2e4 d7d5

```json
{"commandId":"m17","expectedVersion":2,"expectedPly":2,"uci":"e4d5"}
```

1. Resolve the actor from the session and verify the seat. Lock the match in a transaction. Look up the receipt by game, actor and commandId before checking the version. Return the original response for an exact retry. Reject a different payload under that key with COMMAND_REUSED.
2. Check version and ply separately. On conflict return 409 with code, currentVersion and requestId. Reload GET /v1/games/g42. Do not auto-play an old intention on a new board.
3. Check the authoritative deadline and side. Charge elapsed time from the server, reject illegal moves and add the increment only on acceptance. With 600000 ms remaining, 3200 ms elapsed and 5000 ms increment, White has 601800 ms.
4. Write exd5 at ply 3, position, clocks, next deadline, version, command receipt and outbox record atomically. Settle terminal games once. Return Snapshot. Publish move.accepted only after commit. Event gameId and version must equal the snapshot. Deduplicate eventId and resync on version gaps.
5. Test a dropped acknowledgement, concurrent same-ply writes, a timeout at the exact deadline, a crash after commit and an unauthorized observer against real storage before marking integration complete.

The contract test covers shape and a single transition. It does not certify authorization, recovery, delivery, time synchronization or persistence.
