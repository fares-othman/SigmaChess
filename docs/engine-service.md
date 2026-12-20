
### S62 • Bounded Python inference for play and review

Use server.inference.Request and infer(request, models) inside the backend.
Load the pinned pilot with configured() via SIGMA_HYBRID_MODEL. Leave it
unset to keep the starter. A 0–2000 ms cooperative search budget includes
position validation, excluding model startup. Late results return timeout
without a move. Terminal positions report a separate status. Clients
never receive the internal stage traces.

### S63 • Random AI seats with pinned hybrid openings

Set SIGMA_HYBRID_MODEL to the verified file before starting the API
to enable the pilot for new AI games. Keep the same file available for
active games on all workers. Model identity is recorded on the AI seat.
Existing starter games keep their original engine. The server randomly
assigns sides, plays White before returning a Black human's first board
and deduplicates retried commands. No schema migration is needed.
