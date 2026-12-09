---
name: feedback_modifier_latched_flag_must_reset_on_release
description: when a gesture's behaviour is read live from a modifier key (Shift) on every move, a boolean side-effect flag set once at gesture start (e.g. "is this drag drawing a stroke") and only ever cleared inside the modifier's own branch will not re-arm when the modifier is released mid-gesture, even though the spec says releasing it "returns to the plain" behaviour. Found in harppi.js's H15 (RC-3), zero test coverage on this exact transition.
metadata:
  type: feedback
---

`raster-chart-viewer/static/harppi.js` (reviewed on `feature/rc3-harppi`,
`plans/rc3-chart-measuring/review-harppi.md`): H15 ("Shift + drag on the pen end sets spread and
bearing together") is read live every `pointermove` via a `mods.shiftKey` check in `handleDrag` —
correct per the spec's own "Shift is read on every move." But the side effect that decides whether
the drag is also drawing an arc (`markerDrawActive`, a closure-local boolean) is set once at
`handleDragStart` and is only ever flipped to `false` — inside the Shift branch, to stop the stroke
cleanly when Shift engages (lines 700-703). Nothing flips it back to `true` when Shift is released
mid-gesture, even though the spec text ("releasing it mid-drag returns to the plain swing") and the
sibling behaviour it refers to (plain marker-drag swings *and* draws) both imply it should resume.
The bug is invisible by reading either branch in isolation — each one, alone, does the right thing
for the condition it handles; the gap is only visible by tracing the flag's full lifecycle across a
press→Shift-on→Shift-off→release sequence.

**Why it survived:** the module's own two-layer shape (pure core tested with `node --test`, DOM
wiring — where this flag lives — explicitly documented as "not separately unit-tested, same
convention as every other guarded controller method") means this exact state machine has zero
test coverage by the project's own design, not an oversight in test-writing. The live user test
approved the feature as a whole ("I like it") without necessarily exercising tap-Shift-then-release
while still holding the drag.

**How to apply:** whenever a gesture handler reads a modifier live (not just at press) and also
latches a *different* boolean for a side effect (drawing, sound, a state transition), trace that
second boolean's full lifecycle across modifier-on then modifier-off within one gesture — not just
each branch's own correctness. A flag only ever cleared, never re-armed, inside the modifier's own
branch is the shape to look for. If the DOM-wiring layer where it lives is conventionally untested
(as here), this trace has to be done by reading, since no test will catch it; say so explicitly in
the review rather than letting the pure-core tests' thoroughness (which this module had, in
abundance) stand in for it.
