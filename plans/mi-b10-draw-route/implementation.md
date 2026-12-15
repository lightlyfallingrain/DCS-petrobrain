### Implementation Summary

*Video game add-on context: DCS World hobby add-on; nothing here touches real hardware.*

Stage 1 (only stage) of `plans/mi-b10-draw-route/plan.md`, non-agentic mode (main loop). "Draw on
map" button in the brief page's nav card → `POST /missions/{key}/draw-route` → MI server resolves
the plan exactly as `send-waypoints` does → chart viewer: create draft "FPL", add marks, publish.

### Files Changed
- `mission-interpreter/src/service/chart_route_sender.py` — new. `rows_to_marks` (circle r=300 m
  per row + one polyline, black, `width_m` 64 m; refuses unresolved or non-finite rows),
  `chart_mission_key` (first 12 hex, Map tab's rule), `draw_route` (create/marks/publish; deletes
  the draft best-effort on a failure after create; relays the viewer's `error`/`reason`).
- `mission-interpreter/src/service/server.py` — `_resolve_nav_request` lifted out of
  `_handle_post_send_waypoints` (key check, route/theatre lookup, body parse, world-model
  resolution), now shared by Send and the new `_handle_post_draw_route`; route + module docstring.
  One behaviour addition on the shared path: a world-model failure is now also logged (warning)
  with the action name; before, Send returned the 503 without a log line.
- `mission-interpreter/static/index.html` — `onNavSend` generalised to `postNavPlan(page, btn,
  action)` with two action records (`NAV_SEND`, `NAV_DRAW`); the busy flag is per action, so Send
  and Draw do not block each other. "Draw on map" button sits left of "Send to Petrovich". Send's
  texts and error message are unchanged.
- `mission-interpreter/tests/test_service_server.py` — `_running_server` takes `chart_viewer_url`.

### Tests Added
- `test_chart_route_sender.py`: marks shape/order/colour/sizes; single WP → no line; unresolved
  row refused; NaN/inf/-inf refused; short key; create→marks→publish against a fake viewer;
  refused marks → draft DELETEd, reason relayed, no publish; unreachable viewer → error.
- `test_service_server.py`: draw-route 503 unconfigured; 200 publishes "FPL" on the 12-hex key
  with WP0's `.miz` x/y; 400 unresolved, nothing sent to viewer; 502 viewer refusal with its
  reason and draft deleted.
- Counterfactual run: removing `rows_to_marks`' unresolved/finite guards turns
  `test_draw_route_unresolved_row_is_400_nothing_drawn` red; restored by checksum.

### Checks
mission-interpreter: ruff format/check pass; mypy --strict pass (55 files); fast-tests 229 passed;
`node --test tests/js/` 22 passed; inline page script `node --check` OK.

### Notable Discoveries
- The viewer sends no CORS headers, so any browser-side call to its API from the MI page would
  fail; server-side is the only route (plan already said so).
- Constants are MI module literals: no Petrovich behaviour, so no tuning mechanism wanted.
- Pruned comments: 0.
