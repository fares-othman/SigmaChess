
### S62 • Bounded Python inference for play and review

Use server.inference.Request and infer(request, models) inside the backend.
Load the pinned pilot with configured() via SIGMA_HYBRID_MODEL. Leave it
unset to keep the starter. A 0–2000 ms cooperative search budget includes
position validation, excluding model startup. Late results return timeout
without a move. Terminal positions report a separate status. Clients
never receive the internal stage traces.
