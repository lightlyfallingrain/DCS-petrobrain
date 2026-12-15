### Review Summary

*Video game add-on context: DCS World hobby add-on; nothing here touches real hardware.*

**Self-review** (non-agentic mode: the main loop wrote and reviewed the code). Read from
`git diff main..HEAD` at `ef70cad9` and the plan on disk; checklist walked item by item.

Scope matches the plan's single stage. Decisions (hand-ledgered): U1 one button, both layers,
empty layer not created — built (`_handle_post_draw_allied`, `test_draw_allied_skips_an_empty_layer`);
U2 lines only, single-point flight skipped — built (`test_allied_flight_with_one_route_point_is_skipped`);
U3 neutral/unknown → black — built (`coalition_color`, endpoint test parametrised on `neutrals`);
U4 256 m pen — built; U5 new sheets per press — no replace/bin in code.

Checklist:
- Player-facing correctness: the chart shows exactly what the page lists — the builders apply the
  same `relevant` filter as `pilot_brief_page._allied_flights`/`_friendly_ground` (`is not True`
  vs truthy: identical for the stored bools). Follow-folded flights are already one entry. Only
  `filter.crew_available`'s own-side groups reach `BriefingFacts`, so no hidden/late-activation
  group can be drawn. Same short key and terrain as the Map tab.
- Finite floats: stored x/y checked (`_stored_point`: missing, bool, non-finite, non-number), with
  nan/±inf/bool/None/str tests; endpoint answers 500 rather than drawing a wrong point.
- FPL unchanged: `draw_route` delegates to `publish_sheet` with "FPL"; MI-B10's tests untouched
  and green. Send/Draw page texts unchanged (`doneText`).
- mypy/ruff clean; fast-tests 252 passed; node 22 passed; page script parses.
- Tuning: no Petrovich behaviour; MI literals.
- Counterfactual on the listed-only filter recorded (implementation.md).

### Required Fixes
None.

### Optional Refinements
- `_stored_point`'s trailing `assert isinstance(...)` is there only to narrow types for mypy; it
  cannot fire after the loop's checks. Could be restructured to avoid an `assert` in service code.
  Cosmetic.
- The 409 test's "nothing listed" fixture is a single-point relevant flight plus no ground, so it
  exercises the empty-route skip, not the `relevant` filter; the filter itself is covered by the
  two builder tests that went red under the counterfactual.
- Allied operations is an editable brief section (MI-10); its edits are text only, so the drawing
  shows the mission's own listed units, not the pilot's text edits. Expected; worth one line to the
  user.

### Verdict
APPROVED

### Review Confidence
Full read of the diff. Self-review.
