# Waypoints (BL-B143) — OpenCode handoff index

DCS World video game add-on. Packets for Stages 1–2 of `plans/waypoints/plan.md`, written at
`0340f181`. Stage 3 packets come after these land.

| packet | tier | title | depends on | status | base sha | result sha | outcome |
|---|---|---|---|---|---|---|---|
| S1-P1 | C | WaypointList, batch parser | — | [ ] | handoff tip | | |
| S1-P2 | C | waypoint listener (DELETE/POST /waypoints) | S1-P1 | [ ] | | | |
| S1-P3 | K | `body.py` wiring: start listener (`--waypoint-api-host`, LAN), clear at BL-15 reset, load `.miz` route once per mission start, ground heights via mark relay, run script | S1-P2 | [K] | | | |
| S2-P1 | C | nav rows carry position; waypoint sender | — | [ ] | handoff tip | | |
| S2-P2 | C | send-waypoints endpoint, `--body-layer-url` | S2-P1 | [ ] | | | |

S1-P3 is Claude's: `body.py` is ~9000 lines, and the wiring touches the briefing reset order, the
terrain-points channel the flight law shares, and thread hand-off.
