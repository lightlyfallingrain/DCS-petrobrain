# Review: `fix/rc2-multitouch-dot` — two-finger drawing dot/line, then flick-pans-while-drawing

Video game add-on context: this is a fix to the raster chart viewer's browser drawing layer, which
sits over DCS World's own RasterCharts. Nothing here touches real hardware.

Branch tip at review time: `070c6dd45d110c6d92abe54b0ef98efa9f50a42b` (two commits on top of
`main`'s `e39f5182`, fast-forwarded into this worktree: `2ec6536b` then `070c6dd4`).

## Commit 1 — `2ec6536b`: a two-finger gesture never leaves a dot or stroke

**Mechanism.** Native `pointerdown`/`pointerup`/`pointercancel` listeners, capture phase, on the
viewer's outer element (`viewerElement`, `#viewer` — the same element OpenSeadragon itself was
given as `id`). Second touch sets `multiTouch` and calls the new pure `cancelStroke(store,
stroke)`, which removes a stroke by object identity; `onPress`/`onDrag` ignore input while
`multiTouch` is set; an `isPrimary` pointerdown resets the count so a missed `pointerup` cannot
leave it stuck.

**Verified against the vendored `openseadragon.min.js` (4.1.1), not taken on trust:**

- **Capture-phase ordering holds structurally, not by luck.** `Viewer.innerTracker` and
  `outerTracker` attach to `this.canvas` and `this.container` respectively, both of which are
  descendants of `this.element` — and `this.element` is exactly the caller's `#viewer` div (`index.html`'s
  `OpenSeadragon({id: "viewer", ...})` resolves `this.element = document.getElementById(this.id)`,
  then `this.element.appendChild(this.container)`). A capture-phase listener on an ancestor always
  runs before any listener (capture or bubble) on a descendant, regardless of which phase OSD's own
  trackers use — so this does not depend on reading OSD's own listener-registration code correctly,
  only on the DOM containment, which is confirmed.
- **`setPointerCapture` does not change this.** OSD calls `e.element.setPointerCapture(t.id)` on
  `canvas`/`container` (offset ~43706 in the vendored file), i.e. on a descendant of `viewerElement`.
  Pointer capture retargets the event's *target*, but the dispatch path (capture phase root→target,
  then bubble back) still passes through every real ancestor of the capturing element — `viewerElement`
  is such an ancestor, so our listener still receives `pointerup`/`pointercancel`.
  No interference confirmed.
- **A second finger cannot begin a new stroke via `canvas-press`.** `Viewer.innerTracker` binds
  `pressHandler` (which raises `canvas-press`) separately from `nonPrimaryPressHandler` (which does
  not); only the primary pointer's press reaches `canvas-press`/`onPress`. This matches the bug
  report's own diagnosis and means the fix only had to cancel the stroke already begun by finger
  one — there is no second `canvas-press` to also guard against.
- **One-finger drawing, pen and mouse are unaffected.** Both new listeners return immediately when
  `e.pointerType !== "touch"`, so `multiTouch` can never be set by mouse or pen input.
- **No stroke is ever left half-cancelled.** `cancelStroke` splices the whole stroke object out by
  `indexOf` identity, never trims points from it; `state.activeStroke` is always the same object
  reference `beginStroke` returned and pushed, so the identity match always succeeds when there is
  an active stroke to cancel.
- **Test coverage for `cancelStroke`** — two new `node --test` cases: removing the right stroke and
  leaving others, and a no-op (false) for a stroke not in the store / `null`. Both pass.

**One required fix found here** (comment placement — see below). No other issue in this commit.

## Commit 2 — `070c6dd4`: draw mode turns off flick, so a stroke never flings the map

**Mechanism.** `DRAW_MODE_OFF = ["clickToZoom", "flickEnabled"]` applied across
`viewer.gestureSettingsMouse`/`Touch`/`Pen`; each set's original per-key values are captured once
at controller construction and restored exactly (per pointer type, not a single shared original) on
leaving draw mode.

**Verified against the vendored source, with the specific questions asked:**

- **Is flick the only after-release motion path?** No — see the finding below. Flick itself is
  confirmed: `canvas-drag-end`'s handler (offset ~101939) runs
  `t.flickEnabled && e.speed >= t.flickMinSpeed` independently of whatever `canvas-drag` did, so
  cancelling the drag (the pre-existing `preventDefaultAction` mechanism) never touched it — this
  commit's reasoning is correct as far as it goes.
- **`dblClickDragToZoom` (touch default `true`) during a stroke** — already covered, correctly, by
  the *existing* `canvas-drag` `preventDefaultAction` gate. OSD's own `canvas-drag` handler (offset
  ~100800) gates **both** branches — `dblClickDragToZoom && draggingToZoom` **and**
  `dragToPan && !draggingToZoom` — behind the same `!i.preventDefaultAction` check that `onDrag`
  already sets to `true` whenever `state.activeStroke` is set. So no separate fix was needed for
  this path, and none was added — correct call.
- **Defaults cited in the acceptance doc, checked against the vendored `DEFAULT_SETTINGS` block
  (offset ~3855), not just read off the commit message:** `gestureSettingsMouse.flickEnabled: false`,
  `gestureSettingsTouch.flickEnabled: true`, `gestureSettingsPen.flickEnabled: false`,
  `gestureSettingsPen.clickToZoom: true` — all four match exactly what the acceptance doc and commit
  message claim.
- **Restore is correct.** `originalGestureSettings` is captured once, per pointer-type set, right
  after `OpenSeadragon(...)` returns (synchronous, no race with `createController`); each
  `applyDrawModeGestures(false)` call restores that same set's own saved value, not a shared one —
  matches the commit's own claim and the pre-existing `clickToZoom` pattern it's extending.

### Required fix — `dblClickToZoom` (touch default `true`) is not covered, and the gap is in the exact gesture this fix targets

`canvas-double-click`'s handler (offset ~99838) zooms when
`gestureSettingsByDeviceType(e.pointerType).dblClickToZoom` is true, and it is **not** gated by
`preventDefaultAction` from any handler `drawing.js` registers — `drawing.js` never subscribes to
`canvas-double-click` at all, and `dblClickToZoom` is not in `DRAW_MODE_OFF`. Default:
`gestureSettingsTouch.dblClickToZoom: true` (mouse and pen are both `false`, so this is touch-only —
the same device this whole fix round is about).

Concretely: two quick taps with one finger in draw mode on a tablet place two dots (as intended) and
also zoom the view, because the second tap is a "double click" to OpenSeadragon regardless of what
`drawing.js` does with it. That is the same defect family just fixed — draw-mode input moving the
map — on the same platform, via a path this commit's own sweep of `gestureSettingsMouse`/`Touch`/`Pen`
stopped one key short of covering. It fits the stated want in the acceptance doc ("in draw mode a
one-finger or pen stroke never moves the map") in spirit, even though a double-tap is two taps, not
one continuous stroke.

**Fix:** add `"dblClickToZoom"` to `DRAW_MODE_OFF`. No other change needed — the existing
capture/restore machinery already generalizes over the array.

### Required fix (commit 1, carried forward) — a doc comment now describes the wrong function

In `drawing.js` (current lines 90–103), the comment that was always `undoStroke`'s own
("Removes the last stroke (committed or still in progress ...)") now sits directly above the new
`cancelStroke`, because the new function and its own comment were inserted *before* that existing
block rather than after it:

```
90  // Removes the last stroke (committed or still in progress -- the caller is responsible for
91  // dropping its own reference to an in-progress stroke afterwards). Returns the removed stroke,
92  // or null if there was none.
93  // Remove one specific stroke (by identity) from the store -- used to drop a stroke that turned
94  // out to be the first finger of a two-finger pan/zoom gesture, not a drawing. Returns true when
95  // the stroke was found and removed.
96  function cancelStroke(store, stroke) {
...
103 }
104
105 function undoStroke(store) {
```

`undoStroke` (line 105) is now left with no comment at all, and the line-90 comment, read in place,
describes `cancelStroke` incorrectly (it says "the last stroke," i.e. undo semantics). This is
exactly the kind of misattached-comment defect the project's comment-pruning check exists to catch,
even though nothing here was pruned — it was misplaced on insertion. Required fix: reorder so the
original comment sits directly above `undoStroke` again and the new comment stays with
`cancelStroke`.

## Checks run

All run from `raster-chart-viewer/`, against this worktree's `static/drawing.js` at `070c6dd4`:

- `node --check static/drawing.js` — OK.
- `node --test tests/js/*.test.mjs` — 25/25 passed (23 pre-existing + the 2 new `cancelStroke`
  cases).
- `.../raster-chart-viewer/.venv/bin/python -m ruff format --check src tests` — 19 files already
  formatted.
- `.../raster-chart-viewer/.venv/bin/python -m ruff check src tests` — all checks passed.
- `.../raster-chart-viewer/.venv/bin/python -m mypy src` — no issues, 9 source files.
- `.../raster-chart-viewer/.venv/bin/python -m pytest tests -q` — 55 passed.

(Python side is untouched by either commit — both only touch `static/drawing.js` and
`docs/acceptance/`; these checks confirm the baseline is still clean, not that anything new was
exercised.)

## Scope and invariants

- No Python/server file touched, no DCS install access, no coordinate-transform code touched, no
  new float parsed from outside the process, no vocabulary change, no tuning-constant (this
  subproject has no tuning mechanism; not applicable). All inapplicable or clean.
- Responsibility stays where it was: all wiring lives in `drawing.js`'s DOM layer, the pure core
  gained exactly one new pure function (`cancelStroke`), tested like its siblings.
- Scope fit: both commits are narrowly targeted bug fixes matching their own acceptance docs; no
  drift into unrelated code.
- `raster-chart-viewer/ROADMAP/RC-2.md` was updated with the first feedback item and fix
  (`2ec6536b`) but not with the second (`070c6dd4`/flick). Not a blocker — the acceptance doc exists
  and is the record — but worth closing before/at merge so the roadmap entry's flight-feedback
  history stays complete, matching the pattern the first commit just set.

## Required Fixes

1. Add `"dblClickToZoom"` to `DRAW_MODE_OFF` in the second commit's gesture-settings sweep — a
   quick double-tap in draw mode on touch still zooms the view, via `canvas-double-click`, which is
   ungated by anything `drawing.js` currently does.
2. Fix the comment misplacement in the first commit: restore `undoStroke`'s original comment above
   `undoStroke`, keep `cancelStroke`'s own new comment above `cancelStroke`.

## Optional Refinements

- Record the second (`070c6dd4`) flight-feedback item and fix on `raster-chart-viewer/ROADMAP/RC-2.md`,
  the way the first one was, so the roadmap's own history stays complete (optional — the acceptance
  doc already carries the record).

## Verdict

NEEDS REVISION — two required fixes, both small and well-isolated (one array entry; one comment
reorder), no design change. Everything else in both commits — the capture-phase/DOM-containment
reasoning, the `setPointerCapture`/non-primary-press claims, the `preventDefaultAction` gating
already covering `dblClickDragToZoom`, and the restore logic — checked out against the vendored
OpenSeadragon source and the live test/lint/type runs.

## Review Confidence

Full read of both diffs and the surrounding `drawing.js` context. Every OpenSeadragon-internals
claim in both commits (listener attachment points, `nonPrimaryPressHandler` split, pointer-capture
retargeting, `canvas-drag`/`canvas-drag-end`/`canvas-double-click` gating, `DEFAULT_SETTINGS`
per-pointer-type defaults) was independently re-derived by grepping
`static/openseadragon/openseadragon.min.js` directly, not taken from the acceptance doc's or the
commit messages' account of it. All check suites (`node --check`, `node --test`, `ruff
format --check`, `ruff check`, `mypy --strict`, `pytest`) run directly against this worktree, not
assumed from a prior report.

## Re-review — fix round `17ee2006`

**First action:** `git rev-parse HEAD` at dispatch was `e39f5182` (one commit after the merge of
`feature/rc2-chart-drawing`), a strict ancestor of the expected tip
`17ee2006bb99f6bbe9c3b32f5bd5fa7f155eee29` with a clean tree, so `git merge --ff-only 17ee2006...`
was run as instructed — fast-forward, no conflicts.

**Round's own diff** (`git diff 7642978c..17ee2006`), confirmed to touch exactly two files:
`raster-chart-viewer/static/drawing.js` (+12/-4) and `raster-chart-viewer/ROADMAP/RC-2.md` (+3).
Nothing else changed — no python, no other static asset, no test file.

### Required fix 1 — `undoStroke` comment — FIXED, correctly

The block that read "Removes the last stroke (committed or still in progress...)" is back directly
above `undoStroke` (current lines 99–103); `cancelStroke`'s own comment ("Remove one specific
stroke (by identity)...") sits directly above `cancelStroke` (lines 89–91). Read the current file
around both functions to confirm — no cross-attachment, no duplication, no comment left orphaned.

### Required fix 2 — `dblClickToZoom` — FIXED, correctly

`DRAW_MODE_OFF` is now `["clickToZoom", "dblClickToZoom", "flickEnabled"]`, applied through the
pre-existing capture/restore sweep over `gestureSettingsMouse`/`Touch`/`Pen` — no new machinery, as
the original fix note said none was needed. The accompanying comment correctly scopes the new entry
to touch's double-tap-to-zoom default and correctly notes pinch is untouched.

### Optional refinement from the first pass — also addressed

The first review flagged (optional) that the roadmap entry recorded the first flight-feedback item
but not the second. This round's `RC-2.md` addition records the second report ("on tablet, drawing
a long line *also pans the map*") and the fix, in the same style as the first. Checked against the
code: the prose ("Draw mode now turns off flick, click-to-zoom and double-tap zoom for mouse, touch
and pen") matches `DRAW_MODE_OFF`'s three entries and the three gesture-settings sets exactly.

### Observation, not a finding on this round

`RC-2.md`'s top block says "**Accepted and closed 2026-12-08 by the user:** *'RC-2 PASS'*" with
`#status/done`, while prose further down (unchanged by this round, carried from before
`37f2477b`) still reads "**Live acceptance: PENDING (live), `#needs-flight`.**" That contradiction
predates this fix round — it was already present at `7642978c` and is not part of this diff, so it
is not a required fix here, but it is worth a cleanup pass on the entry (the PENDING/needs-flight
paragraph and acceptance-card prose look like they belong to the pre-acceptance state and were not
retired when `37f2477b` closed the item).

### Checks run (this fix round, on the worktree now at `17ee2006`)

- `node --check raster-chart-viewer/static/drawing.js` — OK.
- `node --test raster-chart-viewer/tests/js/*.test.mjs` — 25/25 passed. (Count unchanged from the
  first pass — this round added no new pure-core behaviour, and `drawing.js`'s DOM/OpenSeadragon
  gesture wiring is the project's one declared exception to unit coverage, per
  `raster-chart-viewer/CLAUDE.md` "Testing" — consistent with the first fix commit's own
  `flickEnabled`/`clickToZoom` sweep also having no dedicated test.)

No python file changed in this round, so ruff/mypy/pytest were not re-run; the first pass already
confirmed that baseline clean at `070c6dd4` and nothing since has touched it.

### Verdict

**APPROVED.** Both required fixes from the first pass are correctly applied, exactly as specified,
with no side effects outside the two touched files. The optional roadmap refinement was also taken.
Ready for merge; `main` remains the branch named for the pending live acceptance check
(`#needs-flight` on the acceptance-card prose, independent of the stale-looking "Accepted and
closed" line noted above).

### Review Confidence

Full read of the round's diff, the resulting `drawing.js` in context, and `RC-2.md`'s changed and
surrounding text. Both specified checks (`node --check`, `node --test`) run directly against this
worktree at the merged tip.
