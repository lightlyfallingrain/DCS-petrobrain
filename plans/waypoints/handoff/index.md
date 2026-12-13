# Waypoints (BL-B143) — OpenCode handoff index

DCS World video game add-on. Packets for Stages 1–2 of `plans/waypoints/plan.md`, written at
`0340f181`, handed over at `55ae183c`. Stage 3 packets come after these land.

| packet | tier | title | depends on | status | base sha | result sha | outcome |
|---|---|---|---|---|---|---|---|
| S1-P1 | C | WaypointList, batch parser | — | [x] | 55ae183c | 12baf544 | clean; docstring wording fixed by Claude in 1f9cdf19 |
| S1-P2 | C | waypoint listener (DELETE/POST /waypoints) | S1-P1 | [x] | 12baf544 | 5c1682ec | clean |
| S1-P3 | K | `body.py` wiring: start listener (`--waypoint-api-host`, LAN), clear at BL-15 reset, load `.miz` route once per mission start, ground heights via mark relay, run script | S1-P2 | [x] | 0946a4d6 | 29b49f9c | Claude-built; review fix 7be2f5b8 |
| S2-P1 | C | nav rows carry position; waypoint sender | — | [x] | 5c1682ec | 7eca5500 | fixed-by-claude: left uncommitted by OpenCode; sender let a read timeout escape, tests were placeholders; sender + tests rewritten |
| S2-P2 | C | send-waypoints endpoint, `--body-layer-url` | S2-P1 | [x] | 7eca5500 | c13ed7bd | fixed-by-claude: committed before S2-P1 (history rebuilt, branch unpushed); no tests, lint failed, 503 check after the work |
| S3-P1 | C | `waypoint` Lua namespace (get/count/fly_to), 3-arg `mark.from_waypoint`, `NO_SUCH_WAYPOINT` | — | [x] | c5ac1327 | 80dd4c0e | clean |
| S3-P2 | C | Lua rules: scan / fly to waypoint, set mark from waypoint | S3-P1 | [x] | 80dd4c0e | c0cbd629 | clean |
| S3-P3 | K | `body.py` closures: `waypoint_ops` (get/count/fly_to over `runner.waypoints`), real `from_waypoint`; fly-to arrival says "over waypoint N" (`MarkFlightGoal`/`fly_to_mark` gain a kind) | S3-P1 | [x] | 47e0d257 | b714b524 | Claude-built |
| S3-P4 | K | audio-adapter: "waypoint zero"/"oh" parse test; `/command-map` redraw | S3-P2 | [x] | b714b524 | d75e5c92 | Claude-built; zero parses ("zero", "oh", "0"); command map redraw deferred to merge (map shows `main` only) |

S1-P3 is Claude's: `body.py` is ~9000 lines, and the wiring touches the briefing reset order, the
terrain-points channel the flight law shares, and thread hand-off.

**Lesson for the tier limits:** the two body-layer packets (one new module each, pattern file
named) landed clean. The two MI packets that edited existing files with a test fixture to extend
both needed Claude: the model skipped the test steps it found hard (a synthetic theatre with no
MGRS projection) and wrote placeholders instead of stopping. Packets that extend an existing test
fixture should say what to do when the fixture cannot produce the case.

**Stage 3 (2026-12-13):** both C packets clean first time, real tests, no placeholders. Both
added new files plus small edits to named existing ones, with the "stop and ask, never a
placeholder test" line in the packet.
