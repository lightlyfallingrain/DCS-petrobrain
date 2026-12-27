# RA-2 — Explore

- Baseline revision `ff25b94440b1bd3031551d0b2110a8e52d9ea7c0`.
- Started. The player can address an individual wingman or the whole flight, hear ordered replies or perform a check-in, and command channel changes. The accepted roadmap wording and examples live in `radio/ROADMAP/RA-2.md`.
- RA-1 has shipped frequency-based routing. The existing wingman radio client, worker and speech adapter live under `body-layer/src/wingbrain/`. Radio transport lives under `radio/src/flight_radio/`. Begin design from those boundaries.

## Accepted decisions

- **U1 Answered.** If 2 misses their turn and 3 gives the full readback, a late reply from 2 is “two” at the end of the exchange. If 4 replies in their scheduled turn, the player hears the full readback from 3, “four,” then “two.”
- **U2 Answered.** Acknowledge the channel change on the old channel before switching. The new channel has no automatic check-in.

Next action is goal alignment using the updated roadmap.
