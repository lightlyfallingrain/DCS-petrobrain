# MI-B12 — Waypoint numbers on the drawn FPL route

DCS World video game add-on (Mi-24P), single-player; nothing here touches real hardware.

- [~] **MI-B12 — Label each waypoint circle of the "Draw on map" FPL sheet with its brief-page
  number (WP 0 is the start); widened 2026-12-15 to the allied sheets' labels (callsign at a
  flight's start, ground "what" beside its circle).** #status/in-progress (feature/mi-b12-labels)
  Filed 2026-12-15 from [[MI-B10]]'s U1 (`plans/mi-b10-draw-route/plan.md`): MI-B10's original
  wording (from `plans/hq-chart-layers/` goal check E9: *the numbers on the chart are the briefing
  page's numbers*) had labels; the user deferred them — *"U1 - later"*.

  When built: one `text` mark per waypoint in `chart_route_sender.rows_to_marks`, black, numbered
  by row index; the viewer's `size_m` bound is 50–10 000 m and its precedent
  (`raster-chart-viewer/tools/send_test_sheet.py --route`) uses `"WP{i}"` at 300 m beside a 300 m
  circle. Offset the label off the circle so the two do not overprint. Every text mark counts
  against the viewer's 500-mark sheet cap.
