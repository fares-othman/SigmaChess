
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

### S64 • Validate engine replies and enforce game deadlines

The transaction locks the game before inference. Ignore a response with
the wrong request, version, ply, model or digest. Reject late and illegal
replies. Recheck the authoritative clock before any move. If time remains
and a response is unusable, play the first legal UCI in lexical order
and mark engineFallback in the move event. An expired clock ends play.

### S65 • Paired engine benchmark on 40 later positions

Run python -m training.compare_engines games.json stockfish model.json
with the manifest and model described in docs/training.md. See
[the measurement](engine-comparison.json). Both engines receive 250 ms
per position with the live depths (starter 3, hybrid 2). Stockfish 15.1
at depth 8 scores every legal move. Exclude positions with mate labels.
Ply 49 or 50 comes from the existing test games beyond the earlier
label range. This is a new position sample within the same corpus.

Across 19 White and 21 Black turns the starter matched 8 first choices
and the hybrid 6. Mean loss was 124.58 and 105.95 cp respectively.
Median search time was 104.02 and 24.24 ms. Two starter searches
returned a shallower result. The hybrid had no timeouts. Timing varies
by machine. The small mixed result does not justify default promotion.

### S66 • Resumable MySQL analysis per half-move

Set SIGMA_HYBRID_MODEL on both the API and a separate worker running
python -m server.reviews. Only participants may POST /v1/games/{gid}/review
for a finished game. Repeat the request to read progress or retry a failed
job. Empty games finish immediately. The worker uses FOR UPDATE SKIP LOCKED.
One transaction stores the best line score and advances nextPly. The first
move is ply 1 and its input position is position_ply 0. A crash rolls the
transaction back. Scoring the played alternative, classifications and
the Flutter analysis screen remain separate milestones.

### S32–33 • Endgame checks and announced draw claims

S32 and S33 close the game-ending fixtures and intended move claims.
The server returns claimMoves only to the acting seat or shared board.
POST /v1/games/{gid}/draw with action claim, expectedVersion and
optional intendedMove in UCI. The server validates on a copy, leaving
history unchanged. Checkmate takes precedence. A parallel resignation
and offer acceptance must produce a single game.finished event.
