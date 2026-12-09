# Review: RC-3 stage 1 — the ruler

Video game add-on context: the raster chart viewer is a browser measuring tool over DCS World's
own RasterCharts. Nothing here touches real hardware.

Branch: `feature/rc3-chart-measuring`. Fast-forwarded cleanly from `868db5a3` (HEAD at dispatch,
a strict ancestor) to the expected tip `4ce3e88d64c43779b4b902ddbd30af0c8f6e423f` with a clean
tree; `git merge --ff-only` run as instructed.

## Checks run

- `raster-chart-viewer/.venv/bin/python -m ruff format --check src tests` — pass (19 files
  already formatted).
- `raster-chart-viewer/.venv/bin/python -m ruff check src tests` — pass.
- `cd raster-chart-viewer && raster-chart-viewer/.venv/bin/python -m mypy src` — pass (`Success:
  no issues found in 9 source files`).
- `raster-chart-viewer/.venv/bin/python -m pytest tests -q` — pass, 55 passed.
- `node --check` on `static/drawing.js`, `static/glass-tools.js`, `static/ruler.js` — all OK.
- `node --test tests/js/*.test.mjs` — pass, 59/59 (25 pre-existing `drawing.test.mjs` + 25
  `glass-tools.test.mjs` + 9 `ruler.test.mjs`; see Optional Refinements for a discrepancy against
  `implementation.md`'s own counts).

No Python file is touched by this stage; the venv borrowed from the main checkout per the task's
own path, cwd inside this worktree's `raster-chart-viewer/`.

## Accepted-decisions ledger

`.claude/scripts/accepted-items-ledger.sh plans/rc3-chart-measuring` printed nothing — the
script's heading anchor (`decisions requiring user input`) never matches this plan's own heading,
`## User decisions (2026-12-08)`. This is a known, already-recorded failure shape
(`.claude/agent-memory/dod/feedback_accepted_items_ledger_misses_non_canonical_heading_phrase.md`,
the same pattern on `rc2-chart-drawing`'s plan) — not a sign of no U<n> ids, and not evidence the
ledger is clean. **Ledgered by hand instead:** every one of U1–U17 was traced against
`implementation.md` and the code:

- U1 (32m-tier gating), U2 (no bearing/north), U4 (km only), U5 (no on-screen readout), U6 (one
  ruler, no stored position, reset on reload), U7 (instrument now, look later — RC-B3 stays
  deferred), U8 (fixed screen size, km scale recomputed on zoom), U9 (drag-anywhere moves, never
  rotates), U10 (wheel rotates 1°/event with acceleration, wheel-only momentum, wheel elsewhere
  still zooms), U11 (two-finger twist), U12 (map never rotated — no `viewport.setRotation` call
  anywhere in the diff), U13 (glass anchoring, the exact `screenPxPerChartPx * 1000 /
  CHART_M_PER_PX` formula), U14 (rotates about centre — confirmed via the CSS
  `translate()+rotate()` transform order and default `transform-origin: 50% 50%`), U15 (60% view
  width, 56px fixed width, re-clamped not re-derived on resize), U16 (momentum wheel-only, twist
  has none), U17 (tool list, press-priority arbitration, bring-to-front) — **all built**, matching
  the code read below.
- U3 (ruler first) — built; dividers/compass rose explicitly and correctly not built.

One plan line is not accounted for — see Required Fixes.

## Scale correctness — worked by hand

`CHART_M_PER_PX = 32` (`raster-chart-viewer/research/2026-12-08-chart-scale-mgrs.md`, 32.000 m/px
well supported). `screenPxPerKm = screenPxPerChartPx * 1000 / CHART_M_PER_PX`
(`ruler.js:262-268`), where `screenPxPerChartPx` is read from
`viewport.imageToViewerElementCoordinates` at two image points one chart-px apart (CSS-pixel
space, robust to any future rotation/flip, same method `drawing.js`'s `computeScale` already
uses).

Example at `screenPxPerChartPx = 0.1` (a zoomed-out view): `screenPxPerKm = 0.1 * 1000 / 32 =
3.125 px/km`. `pickMinorStepKm`: 1 km → 3.125 px (< the 10px target), 2 km → 6.25 px (still
short), 5 km → 15.625 px (clears it) → step = 5 km, medium = 25 km, major = 50 km. A 720px ruler
(60% of a 1200px-wide viewer) then holds `720 / 15.625 ≈ 46` minor ticks, i.e. `46 * 5 = 230 km`
of chart-ground distance — consistent with `720 / 3.125 = 230.4 km`, the ground span a
fixed-screen-length ruler covers at this zoom. At the opposite extreme
(`screenPxPerChartPx = 10`, heavily zoomed in): `screenPxPerKm = 312.5`, step picks 1 km, and the
same 720px ruler holds only `720 / 312.5 ≈ 2.3 km` — correctly shrinking the ground span shown as
the view zooms in, per U8 ("fixed size on screen, scale changes when zooming"). Both ends of the
arithmetic check out; "zero at one end" holds (`i = 0` is always `offsetPx = 0`, labelled "0").

**devicePixelRatio** is applied only to the canvas backing-store resolution
(`resizeRulerCanvas`'s `dpr` scaling plus `ctx.scale(dpr, dpr)`), never to the scale/tick
arithmetic itself, which stays in CSS-pixel space throughout (consistent with
`imageToViewerElementCoordinates`, which is also CSS-pixel). This is the standard hi-DPI canvas
pattern — crisp rendering, no double-counting.

**Recompute on viewport change**: `glass-tools.js`'s manager binds a single `update-viewport`
handler once, calling `tool.redrawFace()` for every registered tool on every pan/zoom tick — the
ruler's engraving is never stale.

## The RC-B4 fix (dropping `drawing.js`'s `"animation"` handler) — verified against the vendored source, not assumed

Read the vendored `openseadragon.min.js`'s own update loop directly (not taken from the commit
message). Its structure, paraphrased from the minified source around `"update-viewport"`:

```
viewportChanged = viewport.update()
anythingChanged = world.update() || viewportChanged
... (viewport-change, reference strip)
if (anythingChanged || animationJustEnded || forceRedraw || world.needsDraw()) {
    world.draw(); raiseEvent("update-viewport")   // always, inside this block
    drawOverlays(); navigator.update()
    if (anythingChanged) raiseEvent("animation")  // only inside the same block, gated by a subset
}
if (animationJustEnded) raiseEvent("animation-finish")
```

`"animation"` is raised **only** inside the same conditional block that unconditionally raises
`"update-viewport"` first, and only when `anythingChanged` — which is a strict subset of the
broader draw-block condition. So **every tick that would raise `"animation"` has already raised
`"update-viewport"` in the same tick**; dropping the redundant `animation` registration cannot
leave `drawing.js`'s redraw stale during a spring-animated zoom. The fix is correct, and the claim
in `RC-B4.md`/the commit comment is not merely asserted — it is reproduced here from the source.

## Gestures, verified against the vendored OpenSeadragon source

- **Sibling-subtree isolation** (`ruler.js`'s and `glass-tools.js`'s own module comments,
  `.claude/agent-memory/implementer/reference_openseadragon_sibling_dom_overlay_isolation.md`):
  spot-checked directly — `MouseTracker`'s real listener bindings are per-specific-element
  (`this.canvas`/`this.container`, both under `#viewer`), and the one `window.top` capture-phase
  fallback (`grep -o` confirms exactly one such call site, paired with its `removeEvent`
  counterpart) is armed only from inside the handler that already processes a `pointerdown`
  reaching OSD's own tracked element — never for a pointer OSD never saw. Confirms a tool's own
  first pointer structurally cannot pan/zoom/flick/click-zoom the chart; no `gestureSettings*`
  sweep is needed for it, unlike `drawing.js`.
- **Ruler drag never pans/flings/click-zooms**: `onPointerDownCapture` intercepts (`preventDefault`
  + `stopPropagation`) the instant `findTool` matches a grabbable tool, before the event can reach
  any `#viewer`-bound listener. Confirmed structurally, not just by convention.
- **Wheel over the ruler rotates, 1°/event, accelerated, wheel-only momentum; elsewhere still
  zooms**: the wheel listener is bound to the tool's own small `<canvas>` element only
  (`tool.element.addEventListener("wheel", ...)`), never to `#chart-area` — a wheel event anywhere
  else bubbles to OSD normally. `nextWheelRotation`/`decayMomentumStep` match U10/U16 exactly, and
  are unit-tested for the acceleration window, the velocity clamp, the `dtMs === 0` pass-through,
  and the stop-below-threshold snap.
- **Two-finger twist, second finger anywhere, no momentum**: confirmed in
  `onPointerDownCapture`'s second-pointer branch (no `findTool` call for `p2` — matches "the
  second finger may land anywhere"), and `applyTwist` never touches the momentum fields.
- **A second touch landing on the open chart still pinch-zooms**: if neither pointer's target
  resolves to a registered tool, `gesture` stays `null` throughout and both pointers' events
  propagate to OSD's own trackers untouched — verified by tracing the condition in
  `onPointerDownCapture`.
- **The map never rotates**: no `viewport.setRotation`/`rotateTo` call anywhere in this diff.
- **Space-hold still pans; RC-2 drawing off the ruler is unaffected**: neither `drawing.js`'s
  gesture-settings sweep nor its touch tracking is touched by this diff, and a press that resolves
  to no tool is a no-op for `glass-tools.js`, leaving the event path to `#viewer` exactly as RC-2
  left it.
- **One narrower case, not fully covered — see Optional Refinements.**

## Multi-tool readiness (U17)

Only the ruler is registered this stage, so z-order genuinely can't be exercised yet, but the
mechanism is in place and sound: `findTool` relies on the browser's own native hit-test resolving
`e.target` to whichever registered tool's element is topmost, and `bringToFront` is a plain
`appendChild` re-ordering (DOM append order = paint order for `z-index: auto` siblings) — no
manual z-index bookkeeping to get wrong. The press-priority contract (`onPointerDownCapture` is
the single decision point, ahead of anything OSD or `drawing.js` sees) does not depend on
registration order, per the plan's own requirement.

## Lifecycle and sane values

- 32m-only gating (`tool.enabled = tier === "32m"`), always put away on `onTierOpened`
  (`setOut(false)`), no persistence anywhere (no `localStorage`/cookie/query-param read for
  position) — confirmed.
- Every pure function (`normalizeAngleDeg`, `shortestAngleDeltaDeg`, `twistAngleDeg`,
  `nextWheelRotation`, `decayMomentumStep`, `clampCenter`, `pickMinorStepKm`, `buildTickList`,
  `rectHalfExtent`) rejects non-finite input to a sane default rather than propagating NaN/Inf,
  and each has a dedicated test for it.
- **Momentum loop cannot run away**: `cancelMomentum()` is called unconditionally at the top of
  `setOut()` (both directions — showing and hiding), so toggling the ruler away always tears down
  any running `requestAnimationFrame` immediately; `momentumTick` itself also self-terminates the
  moment velocity decays to 0, never re-scheduling. `startMomentumIfAny` guards against ever
  double-scheduling a second `rAF` loop for the same tool.

## Code structure

Shared handling correctly lifted into `glass-tools.js` rather than forked per-tool, exactly as
the plan's "Shape of the code" asked for; `ruler.js` supplies only its own shape (tick list,
rotated-rectangle bounding box, DOM element, toolbar button, tier lifecycle). The chosen DOM
sibling-element approach over routing through OpenSeadragon events is justified with source-level
evidence, not just asserted, and I independently re-derived the same conclusions from the vendored
file rather than taking the implementer's account on trust.

**Compass rose / harppi applicability** (checked per the task, not demanding either be built): the
shared manager's tool interface (`element`, `isGrabbable`, `isOut`, mutable `center`/`angleDeg`,
`applyTransform`, `redrawFace`, `boundingHalfExtent`) cleanly fits a future compass rose — same
drag-anywhere-moves / wheel-and-twist-rotates-about-centre / wheel-only-momentum model, differing
only in hit-shape (a disc) and engraving, matching `compass-rose-spec.md`'s own "handled like the
ruler" reading. It does **not** obviously fit the harppi as specified: the harppi's wheel sets an
arm-separation length, not a rotation; its needle/top/marker drag zones each need a different
motion (place / rotate-about-the-needle / rotate-and-draw) where the manager currently offers only
one whole-element "move" gesture; and its marker-drag needs to emit an RC-2 stroke, which neither
the manager nor the tool interface contemplates. None of this is a defect in this stage — the
harppi is explicitly a later, unordered stage — but whoever plans it should expect to extend the
manager's gesture model (or deliberately not reuse `registerTool` for the drag part) rather than
assume today's interface is already sufcient.

## Required Fixes

1. **The ruler does not expose its edge line, though the plan asks it to, now.** `plan.md`'s "Out
   of scope" section, under "Snapping the marker to the ruler's edge" (deferred feature, correctly
   not built here), states: *"The ruler's code should expose its edge line so this needs nothing
   more from it."* `ruler.js`'s `createController` currently returns only `{onTierOpened}` —
   `center`, `angleDeg`, `lengthPx` and `RULER_WIDTH_PX` are private closure state with no external
   accessor, and nothing in `implementation.md` mentions or disputes this line. As it stands, the
   harppi/marker-snap stage would need to reach into `ruler.js`'s internals (or `ruler.js` would
   need a follow-up change) to get the edge geometry — exactly the "needs nothing more from it"
   the plan asked to avoid. Fix is small and self-contained: add an accessor on the returned
   controller (e.g. `getEdgeLine()` returning the two long-edge segments in `#chart-area` screen
   coordinates, or simply exposing `center`/`angleDeg`/`lengthPx`/`RULER_WIDTH_PX` via a getter).
   No design change, no new test infrastructure — a few lines plus one or two unit tests on the
   pure geometry.

## Optional Refinements

- **A narrow multi-touch gap between drawing and a glass tool, not covered by any stated
  decision.** If a draw stroke is already active (first finger on the open chart, away from the
  ruler) and a second finger then lands specifically on the *out* ruler, `glass-tools.js`'s
  capture-phase listener on `#chart-area` consumes that second `pointerdown` (starting a new
  ruler "move" gesture) before it can reach `drawing.js`'s own second-touch-cancel listener on
  `#viewer`. The first finger's in-progress stroke is therefore **not** cancelled the way RC-2's
  "two-or-more touches draws nothing" rule cancels a stroke when both touches land on the open
  chart (verified that *that* case — both fingers on `#viewer`, neither touching a tool — is
  unaffected and still works). U17 only specifies a second finger landing anywhere *while the tool
  itself is already held*, not a finger drawing elsewhere while another independently grabs a
  tool, so this isn't a violation of a stated decision — but it's exactly the kind of accidental
  two-finger contact a tablet user produces, and worth a specific try during live acceptance
  ("draw with one finger, touch the ruler with the other, mid-stroke").
- **`implementation.md`'s self-reported test counts don't match the files.** "Tests Added" states
  "20 cases" for `glass-tools.test.mjs` and "11 cases" for `ruler.test.mjs"; "Checks" restates them
  as "20" and "14". The files actually hold 25 and 9 top-level `test()` blocks respectively
  (verified by direct count; the reported overall total, 59, and the real `node --test` result,
  59/59 passed, are both correct — only the per-file breakdown in the prose is off). Harmless to
  behaviour; worth a quick correction so the document's own evidence is internally consistent.
- The accepted-items ledger script found nothing for this plan because its heading
  (`## User decisions (2026-12-08)`) doesn't match the script's anchor string — a recurring,
  already-tracked failure shape (`.claude/agent-memory/dod/
  feedback_accepted_items_ledger_misses_non_canonical_heading_phrase.md`). Not a new defect to fix
  here; flagged only so a future reader of this review doesn't mistake the script's silence for a
  clean ledger.

## Verdict

**APPROVED WITH MINOR FIXES.** The one required fix is small, self-contained, and does not touch
the design the plan and `goal-aligner`/`plan-aligner`-equivalent reasoning (skipped here per the
plan's own "no Petrovich behaviour depends on this" note, matching RC-1/RC-2) already settled.
Everything else — scale arithmetic, glass anchoring, gesture isolation, momentum/wheel mechanics,
lifecycle, sane-values guards, and the RC-B4 fix — checked out against the vendored OpenSeadragon
source and the project's own checks, not merely against the implementer's account of them.

Acceptance (live, desktop and tablet) is the user's, per `plan.md`'s "Stages" section and
`raster-chart-viewer/ROADMAP/RC-3.md`. The branch to fly, once the required fix lands and this is
merged, is `main`; the acceptance list is unchanged from the plan: get the ruler out/away, move
and rotate it by mouse and one finger (no map pan/fling), two-finger pinch/pan still works, read
100 km against the printed MGRS grid in at least three corners of the Syria 32m chart (expect
agreement to within ~1%), check engraving readability at a few zoom levels, confirm the ruler is
gone after reload and on the 64m tier, and confirm drawing still works around it — plus the
narrow two-finger drawing/tool-touch case flagged above as worth a deliberate try.

## Review Confidence

Full read of `plan.md`, `implementation.md`, `compass-rose-spec.md`, `harppi-spec.md`,
`raster-chart-viewer/ROADMAP/RC-3.md`/`RC-B3.md`/`RC-B4.md`, the chart-scale research note, the
RC-2 flight-feedback and multitouch-fix review docs, and the full diff (`glass-tools.js`,
`ruler.js`, the `drawing.js`/`index.html` changes, both new test files, the updated
`raster-chart-viewer/CLAUDE.md`). Every OpenSeadragon-internals claim load-bearing to this stage's
design (sibling-subtree isolation, the `window.top` fallback's arming condition, the
`update-viewport`/`animation` co-occurrence) was independently re-derived by grepping
`static/openseadragon/openseadragon.min.js` directly, not taken from the implementer's account of
it. The scale formula was worked by hand at two different zoom extremes. All required checks
(`ruff format --check`, `ruff check`, `mypy src`, `pytest`, `node --check`, `node --test`) were run
directly against this worktree at the merged tip, not assumed from a prior report. The
accepted-decisions ledger was read by hand (U1–U17) after the script returned nothing, per the
task's own instruction for a plan whose decisions section the ledger can't parse.
