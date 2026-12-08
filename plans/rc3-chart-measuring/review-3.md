# Review: RC-3 — third implementation pass (chart-anchored tools, 200 km ruler, instances, persistence, layers, right-click hand)

Video game add-on context: the raster chart viewer is a browser measuring tool over DCS World's
own RasterCharts. Nothing here touches real hardware.

Branch: `feature/rc3-chart-measuring`. Fast-forwarded cleanly from `868db5a3` (HEAD at dispatch, a
strict ancestor) to the expected tip `8c2bd6e87bdc3546ef73610edc6f7606d252cb70` with a clean tree;
`git merge --ff-only` run as instructed.

This is the third build on this branch: stage 1 shipped a screen-anchored ("glass") ruler with
wheel/twist rotation (reviewed in `review.md`, APPROVED WITH MINOR FIXES); a second pass replaced
wheel/twist with end-handle rotation; two live checks then found the whole glass-anchoring model
did not work as UX and the user asked for chart-anchored tools, multiple instances, persistence
and real drawing layers in the same message. This review covers that rewrite, commit `8c2bd6e8`,
against `plan.md`'s U18–U25/C5–C11 amendment, the two 2026-12-08 feedback docs, and
`implementation.md`'s "Third pass" section.

## Checks run

- `raster-chart-viewer/.venv/bin/python -m ruff format --check src tests` (borrowed from the main
  checkout's venv — this worktree has none, matching `implementation.md`'s own note) — pass, 19
  files already formatted.
- `raster-chart-viewer/.venv/bin/python -m ruff check src tests` — pass.
- `cd raster-chart-viewer && .venv/bin/python -m mypy src` (run from inside the subproject, per
  its own `CLAUDE.md`) — pass, `Success: no issues found in 9 source files`.
- `raster-chart-viewer/.venv/bin/python -m pytest tests -q` — pass, 55 passed (no Python file
  touched this pass; run anyway per the subproject's verification rule).
- `node --check` on `static/chart-tools.js`, `static/ruler.js`, `static/drawing.js`, and the
  extracted inline script of `index.html` — all OK.
- `node --test tests/js/*.test.mjs` (glob form, per this subproject's own `CLAUDE.md` note on the
  bare-directory-form failing) — pass, 69/69 (8 `chart-tools.test.mjs` + 38 `drawing.test.mjs` +
  23 `ruler.test.mjs`, each independently recounted by `grep -c '^test('` against the files, not
  taken from `implementation.md`'s own count).

No security or performance pass, per the task's own instruction.

## Accepted-decisions ledger, by hand

`.claude/scripts/accepted-items-ledger.sh plans/rc3-chart-measuring` printed nothing, for the same
already-recorded reason as the first pass (the plan's own heading,
`## User decisions (2026-12-08)`, doesn't match the script's anchor string) — not evidence of a
clean ledger, just the script's known miss. Ledgered by hand instead, against the code (file:line
references are to the merged tip):

- **U20 (tools lie on the chart, chart px)** — built. `chart-tools.js`'s own module comment and
  every tool instance's `center`/`angleDeg`/`lengthPx` are chart (image) px throughout; painted via
  `viewer.viewport.imageToViewerElementCoordinates` (`chart-tools.js:247-252`), the same projection
  `drawing.js` uses for a stroke.
- **U21 (200 km fixed, tick every 20 km, nothing more)** — built and arithmetically verified by
  hand: `RULER_LENGTH_KM=200`, `CHART_M_PER_PX=32` → `RULER_LENGTH_CHART_PX = 200,000/32 = 6,250`;
  `RULER_TICK_STEP_KM=20` → `625` chart px. `buildTickList(6250, 625)` (traced by hand, confirmed
  by `ruler.test.mjs`'s own "lays out a tick every step" test) yields 11 ticks at
  `0, 625, …, 6250` — 0 and 200 km inclusive, nothing adaptive, no labels. The old
  `pickMinorStepKm`/`STEP_LADDER`/LOD machinery is gone (`grep` confirms no remaining reference).
- **U22 (multiple instances, add/remove by hand, last-touched-on-top)** — built:
  `addInstance`/`removeInstance`/`clearAll` on a plain array (`chart-tools.js:442-470`), drop-onto-
  button removal gated to `"move"`-mode gestures only (`:406-415`, matching `implementation.md`'s
  own account — a handle/"rotate" drag never checks the drop target), `moveToEnd` used on every
  grab (`:358`) and tested directly (`chart-tools.test.mjs`, 4 cases including identity-not-value).
- **U23/C9 (survives reload, terrain-keyed, same defensive posture as `parseStrokes`)** — built:
  `petrobrain-rc3-tools:<terrainKey>`, `{kind, center:{x,y}, angleDeg, lengthPx}` per instance
  (`chart-tools.js:144-159`); `parseTools` drops a malformed entry rather than throwing — see
  Optional Refinements for the one gap here (no dedicated test).
- **U24 (drawing layers)** — built: `drawing.js`'s store became `{layers, activeLayerId}`
  (`:66-138`), `beginStroke`/`undoStroke`/`clearStrokes`/`cancelStroke` all resolve
  `activeLayer(store)` first (verified each one individually), `redraw()` skips a hidden layer
  entirely (`:500-507`, not just dimming), tools are never on a layer and `#tools-overlay` paints
  after `#draw-overlay` in DOM order (`index.html:125-129`) so a tool is always on top regardless
  of layer selection/visibility. Migration (bare array → one `"Layer 1"`) and the
  all-layers-malformed → fresh-store fallback are both present in `parseStore`
  (`drawing.js:267-304`) and both have dedicated tests.
- **U25/C10 (right-click selects hand, native menu suppressed over the chart only)** — built:
  a bubble-phase (not capture-phase) `"contextmenu"` listener on `#chart-area`
  (`index.html:201-204`) — **independently re-verified against the vendored
  `openseadragon.min.js` 4.1.1**, not taken from the implementer's account: the minified
  `contextmenu` case sets `t.preventDefault=!1; t.stopPropagation=!1` unconditionally, and only
  calls a configured `contextMenuHandler` (nobody here sets one — `grep` confirms) before ever
  touching `preventDefault` — so OSD's own `contextmenu` handling never interferes, and a single
  bubble-phase listener is genuinely sufficient, matching
  `.claude/agent-memory/implementer/reference_openseadragon_contextmenu_no_default_preventdefault.md`.
  Both `chart-tools.js`'s capture-phase `onPointerDownCapture` and `drawing.js`'s `onPress` ignore
  a non-primary mouse button before either can grab a tool or place a mark (see Optional
  Refinements for a narrow inconsistency between the two guards).
- **C5 (150 chart-px width)**, **C7 (shared canvas + projection, not DOM+CSS transform)**, **C8
  (rename, `PetrobrainGlassTools`→`PetrobrainChartTools`, test file renamed)**, **C11 (minimal
  layer-list UI, no rename/delete/reorder)** — all built as specified;
  `clampCenter`/`reclampTool`/`boundingHalfExtent`/`rectHalfExtent` and the whole per-tool-DOM-
  element/`applyTransform` machinery are gone (`grep` confirms no remaining reference anywhere in
  `static/` or `tests/js/`).
- **C6 (handle radius: chart-px nominal + screen-px floor, no ceiling)** — built and verified by
  hand at both zoom extremes (see below), exactly the Risk item the plan itself flagged.

## C6 worked by hand at two extremes (plan's own Risk item)

`effectiveRadiusChartPx(nominalChartPx, floorScreenPx) = max(nominalChartPx, floorScreenPx / scale)`
for the **hit** radius (chart px, `ruler.js:306-312`); the **draw** radius is resolved separately,
directly in screen px, `max(nominalChartPx * scale, floorScreenPx)` (`ruler.js:357`).

- **Zoomed far out, `scale = 0.01`:** hit radius `= max(40, 14/0.01) = max(40, 1400) = 1400` chart
  px — the floor dominates; converted back to screen px at draw time that is
  `1400 * 0.01 = 14` px, i.e. exactly the floor, confirming the handle stays grabbable at a
  constant minimum screen size rather than shrinking to sub-pixel. Draw radius:
  `max(24*0.01, 9) = max(0.24, 9) = 9` — floor dominates there too, consistent.
- **Zoomed in, `scale = 10`:** hit radius `= max(40, 14/10) = max(40, 1.4) = 40` chart px — the
  nominal size dominates, drawn at `40*10=400` screen px (handle correctly allowed to look large).
  Draw radius: `max(24*10, 9) = 240` — nominal dominates, consistent with the body's own scaling.

Both read `screenPxPerChartPx()` fresh on every call (never cached), matching the plan's own Risk
item about a mid-animation press. The rotation-validity comment the plan asked for ("worth a
one-line comment... since it is exactly the kind of invariant that silently breaks") is present
verbatim in `ruler.js`'s `draw()`: *"tool.angleDeg is a chart-space angle, used here directly as a
screen-space rotation -- valid only because OpenSeadragon never rotates or flips its viewport
(U12); if that ever changes, this needs its own correction."*

## Stages — verified against the code, not just the summary

1. **Tools on the map** — verified above (U20/U21/C5/C6/C7).
2. **Multiple instances** — verified above (U22).
3. **Persistence** — verified above (U23/C9).
4. **Drawing layers** — verified above (U24), including the migration path (`parseStore` handles
   both the legacy bare array and the new `{layers, activeLayerId}` shape, with per-layer and
   per-stroke defensive parsing; a store with zero valid layers falls back to a fresh one).
5. **Right mouse click selects the hand tool** — verified above (U25/C10).
6. **`glass-tools.js` → `chart-tools.js` rename** — done; no surviving "glass" language or dead
   clamp code anywhere in `static/` (checked by `grep`, not assumed). One cosmetic note:
   `implementation.md` describes this as "via `git mv` (history preserved)" — true at a low
   similarity threshold (`git diff -M5%` detects the rename), but the rewrite is extensive enough
   (521 new lines vs. 296 old) that it falls under git's default 50% rename-detection threshold, so
   a plain `git log --follow` at default settings does not show it. Not a defect — the file
   genuinely was moved with history preserved in the object model — just a slightly optimistic
   phrasing for anyone checking with default git settings.

## Gesture/event routing — re-derived, not assumed

- **A press on a tool never pans/flicks/click-zooms the chart.** `onPointerDownCapture`'s
  `preventDefault()`/`stopPropagation()` fire the instant `findHit` matches
  (`chart-tools.js:349-372`), before the event can reach any `#viewer`-bound OpenSeadragon tracker
  — same structural argument the first pass established (sibling-subtree isolation; re-read, not
  re-derived again, since the DOM structure argument is unchanged by the chart-anchoring switch).
- **A press off every tool is untouched** — `findHit` returning `null` means the handler returns
  without consuming the event, so it falls through to `drawing.js`/OpenSeadragon exactly as
  before: pan in hand mode, draw in a colour mode.
- **Wheel over a tool zooms the chart.** No `"wheel"` listener exists anywhere in `chart-tools.js`
  or `ruler.js` (`grep` confirms) — U18's "must not be swallowed by the tool" holds by the absence
  of any interception at all, the simplest possible way to satisfy it.
- **Two-finger gestures never rotate a tool.** `onPointerDownCapture`'s second-pointer branch
  abandons any in-progress gesture (`gesture = null`) and lets the new pointerdown fall through
  untouched (`:340-348`) — no twist/momentum code remains anywhere (`grep` confirms), matching
  U18's full removal.
- **Mouse, pen, touch** — the manager binds plain `"pointerdown"`/`"pointermove"`/`"pointerup"`/
  `"pointercancel"` (Pointer Events), so all three pointer types are handled uniformly for
  grabbing/moving/rotating a tool; see Optional Refinements for one narrow inconsistency between
  this module's and `drawing.js`'s own non-primary-button guard.

## Multi-instance / layers / persistence acceptance items — code-level support confirmed

- Two rulers out, moved/rotated independently: each instance carries its own
  `center`/`angleDeg`/`lengthPx`, hit-tested and dragged independently via `gesture.tool`.
- Drag onto the "Ruler" button removes an instance; "Clear tools" empties the array; both call
  `save()`/`redraw()`.
- Reload: both `chart-tools.js`'s `onTerrainOpened` and `drawing.js`'s `onTierOpened` load from
  sessionStorage keyed by the open terrain, confirmed wired from `index.html`'s `openTier()`.
- A second drawing layer, hide one, Undo/Clear scoped to the active layer only, tool always above
  both layers — all confirmed at the code level above.
- Tier-gating is per-kind, not per-instance (`kindEnabled`), so a 64m switch hides every ruler
  instance without deleting it, and switching back to 32m on the same terrain re-shows them without
  a second load (`onTerrainOpened` is a no-op for a repeat terrain key) — this is what makes
  "reappears on switching back" true without a second persistence path.

Live acceptance itself (mouse and tablet) remains the user's, per the plan's own "Stages"
acceptance list — not re-run here.

## Required Fixes

None.

## Optional Refinements

- **`chart-tools.js`'s persistence defensive-parse (`parseTools`/`serializeTools`) has no automated
  test, unlike its RC-2 sibling.** `drawing.js`'s equivalent (`parseStore`) was factored into the
  testable pure `core` and carries 10+ dedicated tests (legacy migration, malformed layer entries,
  a stale `activeLayerId`, an all-malformed fallback). `chart-tools.js`'s `parseTools` lives
  entirely inside the DOM-guarded `createManager` closure (it needs `factories`, a closure
  variable, to validate `entry.kind`), so it is unreachable from `node --test` and has zero
  coverage. I hand-traced it against the same malformed-input cases `parseStore` is tested for
  (bad JSON, non-array, non-object entry, unregistered kind, non-finite `center`/`angleDeg`) and it
  behaves correctly in every case — so this is a coverage gap, not a known defect (per this role's
  own standing guidance on a boundary verified correct by hand: report as optional, not required).
  Worth factoring out the same way `parseStrokeList` was factored out of `drawing.js`, taking
  `factories` as a parameter, the next time this file is touched.
- **A narrow multi-touch gap, flagged at the first review, persists in the new architecture in the
  same shape.** If a draw stroke is already active (first finger on the open chart) and a second
  finger then lands on an *out* tool, `chart-tools.js`'s capture-phase listener on `#chart-area`
  consumes that second `pointerdown` before `drawing.js`'s own second-touch-cancel listener on
  `#viewer` ever sees it — so the first finger's stroke is not cancelled the way RC-2's
  "two-or-more touches draws nothing" rule cancels it when both touches land on the open chart.
  U18 only specifies a second finger landing anywhere *while the tool itself is already held*, not
  a finger drawing elsewhere while another independently grabs a tool, so this still is not a
  violation of any stated decision — carried forward from `.claude/agent-memory/reviewer/
  project_rc3_glass_tool_vs_drawing_multitouch_gap.md` as still live, worth the same deliberate
  live-acceptance try ("draw with one finger, touch a tool with the other, mid-stroke").
- **`drawing.js`'s and `chart-tools.js`'s "ignore a non-primary button" guards are scoped
  differently.** `chart-tools.js`'s is `e.pointerType === "mouse" && e.button !== 0`
  (`chart-tools.js:337`) — mouse only. `drawing.js`'s `isNonPrimaryMouseButton` checks
  `e.originalEvent.button !== 0` for **any** pointer type (`drawing.js:599-605`), despite its name
  and its own comment claiming "touch and pen have no secondary-button concept... unaffected." Per
  the Pointer Events spec, a pen's barrel-button press while the tip is in contact reports
  `button === 2` (distinct from the tip-only primary press), so a barrel-button pen stroke would be
  silently refused by `drawing.js` but **not** blocked from grabbing/moving a tool in
  `chart-tools.js` for the identical input — a genuine, if narrow, inconsistency beyond U25's
  literal mouse-only scope. One-line fix if wanted: `e.pointerType === "mouse" &&` added to
  `isNonPrimaryMouseButton`'s condition, for consistency with `chart-tools.js`'s own guard. Not
  blocking — no accepted decision covers pen barrel-button behaviour either way.
- The accepted-items ledger script found nothing for this plan for the same already-tracked
  heading-mismatch reason noted in the first pass's review — not a new defect, flagged only so a
  future reader doesn't mistake the script's silence for a clean ledger.

## Second-order effect / forward-looking note (not a defect in this stage)

The plan's own "Out of scope" section still asks that *"the ruler's code should expose its edge
line so [marker-snap] needs nothing more from it"* — satisfied: `center`/`angleDeg`/`lengthPx` are
plain public fields on each tool instance, and `engravedEdgeLine(center, lengthPx, widthPx,
angleDeg)` is exported at module level, unchanged and coordinate-agnostic. What is **not** exposed
by any module is a way to *enumerate* the current tool instances from outside `chart-tools.js` (no
`getInstances`/`listInstances` on the manager's returned API) — so whoever plans the marker-snap
stage next will still need `chart-tools.js` to grow an accessor before it can find a ruler to snap
against, even though the ruler's own geometry formula is ready. This reads as a gap in the
*manager's* API, not a failure of the literal "ruler's code should expose its edge line" sentence,
so it is not raised as a required fix here — flagged for whoever plans that stage next.

## Verdict

**APPROVED.** No required fixes. Every one of U18–U25/C5–C11 was traced against the code and
built correctly, the scale and handle-radius arithmetic were worked by hand at both zoom extremes
(not just read), the OpenSeadragon-internals claim this pass depends on (bubble-phase `contextmenu`
suffices) was independently re-derived from the vendored minified source rather than taken from the
implementer's or the agent-memory's account, and all required checks
(`ruff format --check`, `ruff check`, `mypy src`, `pytest`, `node --check`, `node --test`) pass
directly against this worktree at the merged tip. The optional refinements above are genuine but
narrow (a test-coverage gap verified correct by hand, a carried-forward multitouch edge case, and a
pen-barrel-button inconsistency) — none blocks merge.

Acceptance (live, desktop and tablet) is the user's. The branch to fly, once merged, is `main`; the
acceptance list is `plan.md`'s own "Stages" section: two rulers out, moved by body and rotated by
handle (mouse and one finger, never panning/flinging the map), two-finger pinch/pan still works,
200 km read against the printed MGRS grid in at least three corners of the Syria 32m chart, drag a
ruler onto its button and hit "Clear tools", reload with rulers and drawing both surviving, a
second layer with Undo/Clear scoped to it and the ruler still drawn above both, right-click
switching to the hand tool with no native context menu over the chart, and the ruler
tier-gating/reappearing correctly on 32m↔64m — plus the narrow two-finger draw/tool-touch case
flagged above as worth a deliberate try.

**Not held to `docs/acceptance/2026-12-08-rc3-ui-concept.md`** (toolbox drag-from/to-box, pencil
colours, minimap), per the task's own framing — that is a later UI pass. One thing worth flagging
now, though: this pass's "drag an instance onto its toolbar button to remove it" (U22) and "a tool
kind's button press adds an instance" are exactly the mechanics a future toolbox drag-out/drag-back
would reuse (`registerKind`'s `dropTargetElement` parameter is already a generic DOM element, not
tied to today's small toolbar button) — nothing here looks like it would need to be rebuilt rather
than reskinned for that later pass.

## Review Confidence

Full read of `plan.md` (the full U1–U25/C1–C11 history, Design Overview, Risks, Stages),
`implementation.md`'s "Third pass" section (and the earlier two passes' sections for context),
both 2026-12-08 feedback docs, the UI-concept doc (for the one forward-looking note above), and the
complete diff for this pass: `chart-tools.js`, `ruler.js`, `drawing.js`, `index.html`, both test
files rewritten/renamed and `drawing.test.mjs`. Every OpenSeadragon-internals claim load-bearing to
this pass (bubble-phase `contextmenu` sufficiency) was independently re-derived by grepping
`static/openseadragon/openseadragon.min.js` directly, not taken from the implementer's or agent
memory's account of it. The scale and handle-radius arithmetic were worked by hand at two zoom
extremes. All required checks were run directly against this worktree at the merged tip. The
accepted-decisions ledger was read by hand (U18–U25, C5–C11) after the script returned nothing, per
the task's own instruction for a plan whose decisions section the ledger script can't parse.
