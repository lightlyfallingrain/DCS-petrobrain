# RA-2 — Explore

- Baseline revision `ff25b94440b1bd3031551d0b2110a8e52d9ea7c0`.
- Started. The player can address an individual wingman or the whole flight, hear ordered replies or perform a check-in, and command channel changes. The accepted roadmap wording and examples live in `radio/ROADMAP/RA-2.md`.
- RA-1 has shipped frequency-based routing. The existing wingman radio client, worker and speech adapter live under `body-layer/src/wingbrain/`. Radio transport lives under `radio/src/flight_radio/`. Begin design from those boundaries.

## Readbacks

The source concept says the *first response* gives the full readback. If 2 stays silent after “Flight, speed 100,” the strongest reading is that 3 says “3, speed 100” after 2's timeout, then 4 says “4” after the reply gap. A bare “Flight” is a check-in and each responding member says only their number. Confirm whether a wingman whose reply slot expires should stay silent for the rest of that exchange.

## Channel changes

The roadmap requires a player command and leaves acknowledgment timing open. RA-1 configures a fixed wingman frequency, while the player's cockpit selection determines what they hear. If the flight acknowledges on the old channel, the player can hear who copied the order before retuning. If the flight checks in on the destination channel, the player can verify who arrived there after retuning. A change followed by a separate “Flight” call gives the player control over when to check the destination channel. Confirm the desired exchange and whether a member who misses the order is expected to remain on the old channel.
