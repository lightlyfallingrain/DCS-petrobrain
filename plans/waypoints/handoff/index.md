# Waypoints (BL-B143) — OpenCode handoff index

DCS World video game add-on. Packets for Stages 1–2 of `plans/waypoints/plan.md`, written at
`0340f181`, handed over at `55ae183c`. Stage 3 packets come after these land.

| packet | tier | title | depends on | status | base sha | result sha | outcome |
|---|---|---|---|---|---|---|---|
| S1-P1 | C | WaypointList, batch parser | — | [x] | 55ae183c | 12baf544 | clean; docstring wording fixed by Claude in 1f9cdf19 |
| S1-P2 | C | waypoint listener (DELETE/POST /waypoints) | S1-P1 | [x] | 12baf544 | 5c1682ec | clean |
| S1-P3 | K | `body.py` wiring: start listener (`--waypoint-api-host`, LAN), clear at BL-15 reset, load `.miz` route once per mission start, ground heights via mark relay, run script | S1-P2 | [x] | 0946a4d6 | (this commit) | Claude-built |
| S2-P1 | C | nav rows carry position; waypoint sender | — | [x] | 5c1682ec | 7eca5500 | fixed-by-claude: left uncommitted by OpenCode; sender let a read timeout escape, tests were placeholders; sender + tests rewritten |
| S2-P2 | C | send-waypoints endpoint, `--body-layer-url` | S2-P1 | [x] | 7eca5500 | c13ed7bd | fixed-by-claude: committed before S2-P1 (history rebuilt, branch unpushed); no tests, lint failed, 503 check after the work |

S1-P3 is Claude's: `body.py` is ~9000 lines, and the wiring touches the briefing reset order, the
terrain-points channel the flight law shares, and thread hand-off.

**Lesson for the tier limits:** the two body-layer packets (one new module each, pattern file
named) landed clean. The two MI packets that edited existing files with a test fixture to extend
both needed Claude: the model skipped the test steps it found hard (a synthetic theatre with no
MGRS projection) and wrote placeholders instead of stopping. Packets that extend an existing test
fixture should say what to do when the fixture cannot produce the case.
