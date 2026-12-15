# MI-B12 — Waypoint numbers on the drawn FPL route

DCS World video game add-on (Mi-24P), single-player; nothing here touches real hardware.

- [x] **MI-B12 — Label each waypoint circle of the "Draw on map" FPL sheet with its brief-page
  number (WP 0 is the start); widened 2026-12-15 to the allied sheets' labels (callsign at a
  flight's start, ground "what" beside its circle).** #status/done #needs-flight
  Filed 2026-12-15 from [[MI-B10]]'s U1 (`plans/mi-b10-draw-route/plan.md`): MI-B10's original
  wording (from `plans/hq-chart-layers/` goal check E9: *the numbers on the chart are the briefing
  page's numbers*) had labels; the user deferred them — *"U1 - later"*.

  When built: one `text` mark per waypoint in `chart_route_sender.rows_to_marks`, black, numbered
  by row index; the viewer's `size_m` bound is 50–10 000 m and its precedent
  (`raster-chart-viewer/tools/send_test_sheet.py --route`) uses `"WP{i}"` at 300 m beside a 300 m
  circle. Offset the label off the circle so the two do not overprint. Every text mark counts
  against the viewer's 500-mark sheet cap.

  **Done 2026-12-16** (`feature/mi-b12-labels`, merged `9f83cac5`; `plans/mi-b12-labels/`).
  - FPL: `WP<i>` beside each waypoint circle (U1 size = the circle's diameter, 1200 m).
  - Allied flights: a navaid-style tag 4 km back from the route's start, opposite its first leg,
    with a leader line — callsign over aircraft type (user: *"a tag and tag line pointing to the
    route. Kinda like navaids"*, then *"add aircraft type below callsign"*). No waypoint labels.
  - Allied ground: the same tag north-east of the 1 km circle — callsign (when a unit has one) over
    the group's main categories, up to 3 of `armor`/`AAA`/`SAM`/`INF` via MI's existing
    `filter.type_prior` table (user: *"just use "armor" for now"*); raw type when unmapped.
    `FriendlyGround` gained `unit_types` and `callsign` (additive; old readings need `--rebuild`).
  - Tag boxes have a translucent white backdrop: a new `"fill": "backdrop"` on closed polylines in
    `raster-chart-viewer` (`sheets.py`, `hq-sheets.js`, `drawing.js`) — the viewer must be
    redeployed for it; an older viewer just draws no backdrop.
  - Waypoint task labels for allied flights were explored and **cancelled by the user** (2026-12-16).
  - Risk accepted: a tag near the fitted chart's edge refuses its whole layer (`off_chart`, shown on
    the page).

  `#needs-flight` (desk check, no DCS): with the viewer redeployed from `main`, draw all three
  layers and read the tags.

  Next-milestone check: changes nothing downstream. [[RC-B15]] filed (a viewer test that cannot
  pass on a case-insensitive filesystem).
