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
