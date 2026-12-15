### Implementation Summary

*Video game add-on context: DCS World hobby add-on; nothing here touches real hardware.*

Stage 1 of `plans/mi-b12-labels/plan.md`, non-agentic mode. Text labels added to the existing
sheets, same colour, size 1200 m (U1), anchored 200 m east of the mark (viewer text is left-aligned,
vertically centred on its anchor).

### Files Changed
- `mission-interpreter/src/service/chart_route_sender.py` — `_label` (clips to the viewer's 40
  characters, drops control characters); FPL: `WP<i>` per row beside its circle; allied flights:
  callsign, else aircraft type, else none, at the route's start (U3), no waypoint labels; ground:
  `ground_label(unit_types)` beside its circle — up to 3 of `armor`/`AAA`/`SAM`/`INF`, most units
  first, ties in that order; first raw type when nothing maps (U2).
- `mission-interpreter/src/filter/type_prior.py` — `_op_class_for` made public as `op_class_for`
  (reused, no new table).
- `mission-interpreter/src/schema/briefing_facts.py` — `FriendlyGround.unit_types` (additive,
  default `()`), filled with every unit's type. Readings stored before this fall back to
  `unit_type`.
- `mission-interpreter/src/service/server.py` — draw-allied's `flights`/`ground` counts now count
  lines and circles only, not labels.

### Tests
- Modified (today's own MI-B10/MI-B13 tests that pinned exact mark lists, now that labels join
  them): `test_marks_are_one_circle_per_row_then_one_line_in_row_order`,
  `test_single_waypoint_is_a_circle_and_no_line`, `test_allied_flights_are_one_line_per_listed_flight_in_route_order`,
  `test_allied_ground_is_one_1km_circle_per_listed_group`, `test_draw_route_publishes_fpl_sheet_for_the_mission`.
- Added: WP labels; callsign label + no WP labels on allied flights; type fallback / no label;
  `ground_label` (7 cases incl. ties, max 3, unmapped, empty); stored `unit_types` used; 40-char
  clip; `test_friendly_ground_keeps_every_units_type_in_order` (schema).

### Checks
ruff/mypy clean; full suite 577 passed, 5 skipped; node 22 passed.

### Notable Discoveries
- No table anywhere splits tanks/IFVs/APCs (body-layer lumps them on purpose); the user chose
  "armor" for now.
- `type_prior._TYPE_TO_OP_CLASS` is deliberately incomplete (types from two sample missions): an
  unmapped ground type shows as its raw DCS name until the table grows.

### Amendment 1 — allied callsign as a navaid-style tag (2026-12-15)

User, after looking at the first build: *"The allied flight callsign gets mixed in with the other
lines and is nearly invisible. We'll need a tag and tag line pointing to the route. Kinda like
navaids"* (with screenshots: a bare label on a red route; a boxed navaid name joined to its symbol).

- `_tag`: box (closed polyline) around the text, set `TAG_DISTANCE_M` 4 km back from the route's
  start, opposite its first leg; leader line from the start to the box's near side; tag lines at
  `TAG_LINE_WIDTH_M` 128 m (half the route pen). Box width estimated at 0.65 × text height per
  character + padding (viewer font is sans-serif; no text measurement server-side). All first cuts.
- `shape_count` replaces the server's `kind != "text"` count, which tag lines would inflate; it
  counts circles and `LINE_WIDTH_M` polylines only.
- Tests: tag geometry (leader start/end, opposite first leg, box closed and on the correct side,
  text inside), east/west box side, zero-length first leg; route-line counts via `shape_count`.
  Full suite 579 passed.

### Amendment 2 — aircraft type under the callsign (2026-12-16)

User asked for task labels on allied flights' waypoints (*"waypoints that do the mission thing ...
add text label"*); a worked table of what would be labelled (and that `ControlledTask` wrappers hide
the real Orbit/AttackGroup inside) was shown, then **cancelled by the user**: *"cancel this. instead,
for the allied flights label, add aircraft type below callsign"*. Nothing of the task-label idea was
built.

- `_tag` takes `lines`: callsign over aircraft type, stacked 1.2 × text height apart, box sized to
  the longer line and the line count. Either line alone when the other is missing; no tag if both
  are.
- Test: `test_tag_puts_the_aircraft_type_below_the_callsign_inside_the_box`. Full suite 580 passed.

### Amendment 3 — ground tags (2026-12-16)

User: *"do similar box for allied ground units. If they have a callsign, show, if not just
class(/type)"*; on ground callsigns: *"most don't, mission important ones may have"*.

- `_tag` generalised (leader start, direction, distance); `_route_tag` keeps the flights' placement.
- Ground: the beside-circle label is replaced by a tag north-east of the circle (no direction to keep
  clear of), leader from the circle's edge, tag 4 km from the centre; lines = callsign (when present)
  over `ground_label`'s class/type.
- `FriendlyGround.callsign` (additive, default `None`): the first unit's callsign that has one,
  via the existing `_callsign_display`. None of the three stored missions' ground units has one;
  readings stored before this need `--rebuild` to pick it up.
- Tests: ground tag geometry; callsign over class; schema callsign pick-up. Full suite 582 passed.

### Amendment 4 — shaded tag boxes; touches raster-chart-viewer (2026-12-16)

User: *"add dark grey transparent bg to those boxes so that they are easier to read"*. The viewer
had no fill and only red/blue/black pens, so this crosses into `raster-chart-viewer`:

- `sheets.py`: polyline marks take an optional `fill`, one of `ALLOWED_FILLS = ("shade",)` — a
  named, page-defined backdrop, never a caller colour/alpha; only on a closed polyline (last point =
  first), else `422 invalid_mark`. Stored (`to_raw`), sent (`to_wire`), reloaded (`_mark_from_disk`).
- `hq-sheets.js` / `drawing.js`: both mark parsers keep `fill` (unknown fill drops the mark, like an
  unknown colour); `paintHqMarks` fills a shade polyline with `rgba(40, 40, 40, 0.55)` under its
  outline, then restores the pen colour for the text drawn after it. First cut.
- MI: tag boxes send `"fill": "shade"`. An older viewer ignores the extra field, so the two can
  deploy in either order.
- Tests: viewer `test_sheets.py` (fill reaches the page, survives restart, bad fill / open polyline
  refused), `hq-sheets.test.mjs` (kept / unknown dropped), `drawing.test.mjs` (fill order, parse);
  MI tag test asserts the fill. Viewer: ruff/mypy clean, node 359 + 3 new passing, pytest 475 passed
  and 1 failed — `test_server.py::test_put_fit_gate_not_passed_is_409_and_not_written`, the chart-fit
  upload gate, which this branch does not touch (its diff is `sheets.py`, two JS files and tests);
  not investigated. MI full suite 582 passed.
- The viewer had no venv on this Mac; one was made inside this worktree from its documented
  reinstall line (+ `pyproj`, `pytest-xdist`) and goes with the worktree.

