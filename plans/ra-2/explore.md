# RA-2 — Explore

- Baseline revision `ff25b94440b1bd3031551d0b2110a8e52d9ea7c0`.
- Started. The player can address an individual wingman or the whole flight, hear ordered replies or perform a check-in, and command channel changes. The accepted roadmap wording and examples live in `radio/ROADMAP/RA-2.md`.
- RA-1 has shipped frequency-based routing. The existing wingman radio client, worker and speech adapter live under `body-layer/src/wingbrain/`. Radio transport lives under `radio/src/flight_radio/`. Begin design from those boundaries.
- Next action for goal alignment is to check what the player should hear when the first wingman stays silent and when a flight-wide channel change takes effect relative to replies. The roadmap specifies skipping silent members, one full readback and player-commanded channel changes.
