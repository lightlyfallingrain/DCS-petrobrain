# WM-M15 review (self-review)

Petrobrain is a single-player DCS World video game add-on; nothing controls real hardware.
Role: self-review (non-agentic workflow), not an independent DoD. Pre-merge verdict: `33663f55`.
Post-merge review of WM-M15 as merged (`38000fe8`, closed `a48de076`) at `main` `ec3bed07`.

## Verdict

Code sound; no correctness defect found. Two small follow-ups for the user (R1, R2).

## Findings

| # | Finding | Action |
|---|---|---|
| F1 | Elevation, scenery and roads take equal turns: heights get 1/3 of calls while roads have work. | Open (user): check a gather trace |
| F3 | A store holding a theatre build has each airfield twice (nearest wins). | Known; WM-M16 |
| F4 | Unflown: snapping cost far from roads, airbases datagram size, mission FARP category, runway heading = −`course` (one P1 runway). | First gather flight trace |
| F5 | `test_the_one_laws_writes_match_the_historical_samples` fails on `main` too (1e-12 float). | Pre-existing |
| R1 | D1 (user: small calls) not implemented literally: the road throttle starts with whole leaves (~7 ms) and turns to parts after two slow answers, so two ~7 ms frames per gatherer start. F2 accepted this without the user. Starting the road throttle deep matches D1; at ~50 µs a point it never recovers to whole leaves. | Accepted (user, 2026-12-29) |
| R2 | The closing commit's revised entry and index use `#status/done`, `[[WM-B21]]`, `[[WM-M12]]`, `[[WM-M15]]` after AGENTS.md retired them (`db70b539`). WM-M14's close does the same. | Ignored (user, 2026-12-29) |
| R3 | Chaining joins roads closer than 150 m. Simulated 100 m lattice snapping: one road → 1 line; X crossing → 4; parallel roads 250 m apart → no false link; 120 m apart → 1; 120 m street grid → 195 links across blocks. Distance error stays under ~60 m (half a block); `orientation_deg` unreliable in dense towns. | Accept for "near a road" |
| R4 | Navaids need `EXPECTED_BEACON_COUNT` and a `<theatre>-full` region; other theatres log once and get none. | WM-M16 |
| R5 | Airbase names are cut to printable ASCII; a non-ASCII name would lose letters. Fine on Syria (P1). | Watch on a new theatre |

## Checks at `ec3bed07`

| Subproject | Result |
|---|---|
| world-model | format, lint, mypy pass; 727 passed, 3 skipped |
| aircraft-layer | format, lint, mypy pass; 2491 passed, 1 failed (F5); Hook ops run under LuaJIT |
| body-layer | 5237 passed |
| mission-interpreter | 621 passed, 5 skipped |

Road pass (synthetic, 218k points): 1 s, at most every 30 s. `beacons.lua` path confirmed
(`world-model/research/2026-12-12-beacons-lua-path-no-map-subdir.md`).

## Risk surfaces

- **Security**: new Hook ops splice only validated `%d` integers; airbase names sanitised in Lua and
  parsed strictly in Python; `beacons.lua` joins the fixed allowlist, path confined, install read only.
- **Performance**: road requests bounded by their own 2 ms throttle (after R1's two calls); airbases
  one ~9 ms call per session; the 30 s road pass rebuilds all lines (cost above).
