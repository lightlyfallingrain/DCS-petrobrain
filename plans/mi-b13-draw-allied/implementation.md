### Implementation Summary

*Video game add-on context: DCS World hobby add-on; nothing here touches real hardware.*

Stage 1 (only stage) of `plans/mi-b13-draw-allied/plan.md`, non-agentic mode (main loop). One
"Draw on map" button under the Allied operations card → `POST /missions/{key}/draw-allied` (no
body) → MI reads the stored reading's briefing facts → up to two new published sheets, "allied
flights" and "allied ground", in the own coalition's colour.

### Files Changed
- `mission-interpreter/src/service/chart_route_sender.py` — `publish_sheet(…, name, marks)` is
  `draw_route`'s old body with the sheet name as a parameter; `draw_route` now calls it with "FPL"
  (FPL behaviour unchanged, its tests untouched and passing). New: `coalition_color` (red/blue,
  else black — U3), `allied_flight_marks` (one polyline per `relevant` flight with ≥ 2 route
  points — U2), `allied_ground_marks` (one 1000 m circle per `relevant` group), `_stored_point`
  (refuses missing/bool/non-finite stored x/y). Pen 256 m, as FPL. Module docstring now covers
  both buttons.
- `mission-interpreter/src/service/server.py` — `POST /missions/{key}/draw-allied`: 503 no
  viewer URL, 400 bad key, 404 no reading/theatre, 500 non-finite stored position, 409 nothing to
  draw, 502 viewer failure (names a layer already published), 200 `{ok, flights, ground}`. Empty
  layers are not created (U1). Route list in the module docstring.
- `mission-interpreter/static/index.html` — `postNavPlan` → `postPageAction(page, btn, action)`;
  each action carries `body(page)` (or `null`) and `doneText(result)`. Nav Send/Draw behaviour and
  texts unchanged. Allied's button sits in a `.sec-footer` under the card, shown only when the page
  lists a flight or a ground group.

### Tests Added
- `test_chart_route_sender.py`: `coalition_color` (red, blue, neutrals, None, non-str); flights
  — listed only, in route order, colour/width; single-point flight skipped; non-list input; bad
  stored point (nan, ±inf, bool, None, str) refused; ground — listed only, 1000 m circle; non-finite
  refused; `publish_sheet` uses the given name.
- `test_service_server.py` (crafted facts planted into the stored reading — the synthetic mission
  has no own-side flights or ground): 503 unconfigured; 200 both layers in blue, and black when
  `neutrals`; empty flights layer skipped; 409 nothing to draw, nothing sent; 502 with viewer
  reason.
- Counterfactual: replacing the `relevant is not True` filter with `is None` turns the two
  listed-only tests red; restored by checksum.

### Checks
mission-interpreter: ruff format/check pass; mypy --strict pass (55 files); fast-tests 252 passed;
`node --test tests/js/` 22 passed; inline page script `node --check` OK.

### Notable Discoveries
- Allied operations is an editable brief section (MI-10): the page's edits are text only, with no
  positions, so the drawing always shows the mission's own listed flights/ground, not the pilot's
  text edits. Stated in the plan's data section; flagged to the user.
- The MI server is HTTP/1.0 (connection closes per request), so a bodyless POST needs no drain —
  same posture as `/readings/{key}/full`.
- Pruned comments: 1 (the old Send/Draw header comment, rewritten to cover the three actions).
