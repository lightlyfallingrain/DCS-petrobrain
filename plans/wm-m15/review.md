# WM-M15 review (self-review)

Petrobrain is a single-player DCS World video game add-on; nothing controls real hardware.
Role: self-review (non-agentic workflow); not an independent DoD. Branch `feature/wm-m15`.

## Verdict

Ready for the user's integration decision. D1 and D2 are implemented as answered. Full suites pass,
except one aircraft-layer test that also fails on `main` (F5).

## Checks

| Subproject | Result |
|---|---|
| world-model | format, lint, mypy pass; full suite 727 passed, 3 skipped |
| aircraft-layer | format, lint, mypy pass; full suite 2479 passed, 1 failed (F5) |
| body-layer | full suite 5232 passed (in-process `describe_position` reader) |
| mission-interpreter | full suite 619 passed (airfield and runway labels) |

## Findings

- **F1 — Open (user): turn share.** Elevation, scenery and roads take equal turns. While all three
  have work, heights get 1/3 of the calls instead of WM-M14's 1/2, and road parts nearly always have
  work. The first gather flight's trace (`plan`, `roads_request`) shows whether heights fall behind
  the aircraft. Easy to change: a roads turn only every other round.
- **F2 — Accepted: two ~7 ms road calls per session.** The road throttle starts with whole leaves
  and switches to parts after two slow answers (`slow_answers` 2). P1: 17 ms peaks were not felt.
- **F3 — Known limit: build airfields.** A store with a theatre build also has `beacons.lua`-derived
  airfields; gathered ones are added beside them (nearest wins; a name search finds both). Theatre
  builds are moved aside (WM-M13 D1); WM-M16 makes the build optional.
- **F4 — Unflown.** Not yet seen in a real mission: snapping cost over desert and far from roads,
  the airbases datagram (~15 KB on Syria), the category of a mission FARP (expected 1, dropped;
  trace `airbases` `dropped`) and runway heading = −`course` (one P1 runway).
- **F5 — Pre-existing.** `test_flight_control_one_law_gate.py::test_the_one_laws_writes_match_the_historical_samples`
  fails on `main` too (a 1e-12 float difference); unrelated to this branch.

## Risk surfaces

- **Security**: the new Hook ops splice only validated `%d` integers (`roads` reuses `gather`'s
  checks; `airbases` takes one `seq`). Airbase names are cut to printable ASCII without `|;,"\` before
  they leave Lua, and parsed strictly again in Python. `beacons.lua` joins the fixed allowlist in
  `collector.dcs_files`; the path stays confined to `Mods/terrains/<theatre>/`, and the install is
  read only.
- **Performance**: the road pass rebuilds all lines from all road points every 30 s (cKDTree and a
  minimum spanning tree, O(N log N)), the same pattern as settlements. Road requests are bounded by
  the 2 ms budget through their own throttle; airbases cost one ~9 ms call per session.
