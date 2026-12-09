# Review: RC-3 snap stage (marker-snap-to-ruler-edge)

Video game add-on context: a drawing aid on the DCS World raster chart viewer (browser-side,
single-user LAN page). Nothing here touches real hardware.

Reviewed `main..4991226d` (`feature/rc3-ruler-snap`, main at `5e51e89d`) against
`plans/rc3-chart-measuring/snap-spec.md` (S1-S5, user's answers) and `implementation.md`'s "Snap
stage" entry, with `plan.md` U18-U27 as background. The user has live-tested and approved this
stage (2026-12-09).

`HEAD` (4991226d) was checked out in two other worktrees, so this review ran against a `git
archive 4991226d` snapshot extracted to a scratch directory, per instructions.

## What changed

`chart-tools.js` (+primitives `projectPointOnSegment`/`distanceToEdge`/`pickNearestEdge`,
`findNearestSnapEdge`, a press-priority carve-out in `onPointerDownCapture`), `drawing.js`
(+duplicated `projectPointOnSegment`/`distanceBetweenPoints`, +`snapStateFromCandidate`/
`advanceSnap`/`setSnappedEndpoint`, wired into `onPress`/`onDrag`, +`isMarkerActive()`),
`ruler.js` (+`snapDistancesForWidth`, +per-instance `snapEdge()`), `index.html` (construction-order
fix for the new `chartTools` <-> `drawingController` cross-reference), plus matching tests and a
`CLAUDE.md` update. No Python files touched.

## Verification performed

- Read every line of the diff in the four `static/*.js` files and `index.html` against
  `snap-spec.md` S1-S5 and the plan's own "snap-to-edge stage" line (`getEdgeLine()` must stay
  correct after a handle rotation -- confirmed: `snapEdge()` recomputes `engravedEdgeLine` from
  the tool's *current* `center`/`angleDeg`/`lengthPx` on every call, not a cached value).
- Ran `node --test tests/js/*.test.mjs` (glob form, per this subproject's own documented Node 22
  quirk) from the snapshot's `raster-chart-viewer/`: **119/119 pass.**
- **Mutation-tested, not just read**, the two load-bearing guards:
  - Dropped the `proj.clamped` exclusion in `chart-tools.js`'s `pickNearestEdge` -> one test failed
    (`pickNearestEdge excludes a candidate whose projection falls past either end...`). Real
    coverage, not decorative.
  - Dropped the same clamp-check in `drawing.js`'s `advanceSnap` -> one test failed (`advanceSnap
    leaves (freehand) once its projection passes either end, even if still close`). Real coverage.
  - Both mutations reverted and the clean diff confirmed (`diff` against backup, empty).
- Checked the press-priority carve-out (`chart-tools.js` `onPointerDownCapture`) by reading: native
  `pointerdown` fires identically for mouse/pen/touch (confirmed no `pointerType` branch besides the
  pre-existing non-primary-mouse-button guard), so the new early-return is pointer-type-agnostic as
  claimed (S5). This code sits in the DOM-gated factory closure and is not reachable from
  `node --test`, same as every other per-instance method in this file (`hitTest`/`handleDrag`/
  `draw`) -- consistent with the file's pre-existing, documented testing boundary, not a gap
  introduced by this stage.
- Checked RC-2 regressions by reading: Space-pan (`state.spaceHeld`), two-finger-never-draws
  (`state.multiTouch`), and drawing-never-pans (`e.preventDefaultAction`) checks in `onPress`/
  `onDrag` are untouched; the only edits to those code paths are additive `state.snap = {snapped:
  false}` resets alongside the existing `state.activeStroke = null` resets, which cannot change
  their existing behaviour.
- Checked the duplicated `projectPointOnSegment`/distance helpers between `drawing.js` and
  `chart-tools.js`: this is a real, pre-existing convention, not an invented excuse -- `ruler.js`'s
  own `normalizeAngleDeg` comment (line ~99, predates this stage) states the same "each pure-core
  module stays self-contained, no cross-module `require` in the browser" rule, which this stage
  applies to a second geometry primitive. The two copies differ only in point representation
  (`{x,y}` vs `[x,y]`), matching each module's own pre-existing convention. Not a finding.
- Checked the construction-order fix in `index.html`: `var drawingController;` is forward-declared,
  `chartTools` is built with an `isMarkerActive` closure that reads `drawingController` by
  reference (not by value), and `drawingController` is assigned immediately after -- before any
  real pointer event can fire. `findNearestSnapEdge` is passed as a bare function reference (not
  wrapped), and the function itself uses no `this`, so detaching it from `chartTools` is safe.
  Confirmed by reading `findNearestSnapEdge`'s body -- closes only over `tools`/`kindEnabled`/
  `pickNearestEdge`.
- Checked the `plan.md` "Decisions Requiring User Input" ledger
  (`.claude/scripts/accepted-items-ledger.sh plans/rc3-chart-measuring`): empty output. This
  plan carries `U<n>` ids but has no section titled exactly "Decisions Requiring User Input" with
  an `**Answered` line in the format the script looks for, so it silently passes without checking
  anything -- read by hand instead. The one plan-level item specific to this stage ("The ruler's
  `getEdgeLine()` ... must stay correct after a handle rotation") is satisfied, per above. The
  stage's own decision record is `snap-spec.md`'s six-row proposal/answer table, and all six (S1-S5
  plus the touch/pen answer) are built exactly as answered -- verified line-by-line against the
  diff, not just mentioned in `implementation.md`.
- Checked for stale comments: none found. Every comment touched by the diff is additive
  (extending an existing docstring/paragraph); nothing durable (a dated quote, a measurement) was
  removed. `raster-chart-viewer/CLAUDE.md`'s structure section was updated in step.
- No Python files in this diff; `ruff`/`mypy`/`pytest` are not applicable. (Could not run this
  worktree's own `.venv` for a sanity pytest pass regardless -- `raster-chart-viewer/.venv` does
  not exist in this worktree, only in the main checkout, which this review did not touch per the
  "root belongs to the user" rule. Not needed: nothing Python changed.)
- No debug code, `console.log`, or `TODO`/`FIXME` left in the diff.
- Searched agent memory (`memory-search.py "raster-chart-viewer"`): turned up two pre-existing,
  still-open performance-reviewer notes (`drawing.js` redraws every stroke's every point every
  frame with no cached geometry, status MONITOR; `ruler.js`'s tick list was built twice per frame,
  already FIXED on RC-3's prior batch). This stage's per-move work while snapped
  (`advanceSnap`+`setSnappedEndpoint`+`redraw()`) is the same shape and cost as the pre-existing
  freehand path (`appendPoint`+`redraw()`) it replaces for a snapped stroke -- no new regression,
  and performance review is a separate pass per the project's own batching rule, not this review's
  job.

## The one open question the task flagged: `snapDistancePx <= leaveDistancePx`

Flagged, not guarded, in `implementation.md`'s own words, following the project's "say so even if
you do not guard it" convention for coupled constants. Assessed as **not a required fix**:

- `raster-chart-viewer` has no load-time-assertion precedent anywhere in this codebase (grepped
  `ruler.js`/`chart-tools.js`/`drawing.js` for `assert`/`throw new Error`: none). The body-layer
  `tuning.py` mechanism this project's "cross-key coupling" convention is written against does not
  exist outside body-layer, and this is a UI drawing aid, not aircraft-control or Petrovich-behaviour
  code the "sane values, always" rule targets.
- The failure mode if the invariant were ever violated is a quiet UX glitch (the very first move
  after a press would read as "already past leave distance" and fall back to freehand
  immediately), not a crash, not a safety issue, and not silent data corruption -- `advanceSnap`'s
  own fallback path is itself sane-values-safe (returns the raw point, never `NaN`/`undefined`).
- Today the two fractions (`0.5`/`1`) are named, both derived from the same
  `RULER_WIDTH_CHART_PX`, and ordered correctly by construction.

**Optional**, not required: a one-line `console.assert(SNAP_DISTANCE_WIDTH_FRACTION <=
LEAVE_DISTANCE_WIDTH_FRACTION)` (or equivalent) next to the two constants would turn a future
silent UX regression into an immediate, loud one if either fraction is ever retuned independently --
cheap, but there is no established pattern in this file for it and the current risk is low given
both are first cuts explicitly flagged "to tune live."

## Required Fixes

None.

## Optional Refinements

- Add a load-time assertion (or at least a one-line test) pinning
  `SNAP_DISTANCE_WIDTH_FRACTION <= LEAVE_DISTANCE_WIDTH_FRACTION` in `ruler.js`, so a future
  independent retune of either constant fails loudly instead of silently breaking `advanceSnap`'s
  first-point reuse trick. Low priority: both are stated first cuts the user is expected to tune
  live, and the current failure mode is a UX hiccup, not a correctness or safety defect.

## Verdict

APPROVED

## Review Confidence

Full read. Every changed line in the four `static/*.js` files and `index.html` was read against
`snap-spec.md`'s S1-S5 and the plan's own cross-stage requirement; the two state-machine guards
that matter most (projection-past-the-ends exclusion, in both `chart-tools.js` and `drawing.js`)
were verified by mutation, not just by reading the tests. The DOM-wiring press-priority carve-out
(`onPointerDownCapture`) was verified by reading only, consistent with this file's own pre-existing,
documented testing boundary (no DOM harness in this subproject's JS test suite) -- not a gap this
stage introduced, and not newly flagged here beyond noting it.
