# RC-3 — Chart tools, stage 2: distance and bearing on the 32m chart

- [~] **RC-3 — Measuring tools on the chart: distance and bearing. 32m tier only. They are modelled
  as hand-held instruments that the user drags and rotates, the shape the user's guideline sets,
  with plain visuals for now.** #status/in-progress #needs-flight
  Filed 2026-12-08 by user direction. Stage 2 of two; drawing is [[RC-2]], which this follows. The
  user's words are quoted in full on [[RC-2]]. The guideline that shapes this entry:

  > *"Mi-24 is a pre-computer are aircraft. I'd like to bring that hand-held tools feel, like
  > simulated physical ruler, harppi, 360 degree compass rose. User could drag them around and
  > rotate. Silent Hunter III has that feel and I like it, I'm going for something similar. First,
  > though, get tools forwing, UI finesse is later."*

  **How the guideline is applied:** the instrument model comes **now**. A ruler, dividers
  (*harppi*) and a compass rose are chart-anchored objects the user can place, drag and rotate.
  The *look* comes later under [[RC-B3]]: textures, engraved scales, physical handling. That way
  the later work is a reskin rather than a rebuild, because a measure-by-click-two-points tool
  could not be reshaped into a draggable ruler. **Confirmed by the user 2026-12-08:** *"correct"*.

  **Why (inferred):** the pilot's planning question is "how far, and which way." Examples are
  distance and heading to the target area, or how far a threat ring reaches. A pre-computer crew
  answered it with a ruler, dividers and a protractor on a paper chart.

  ## The fact this depends on: the chart's scale and orientation

  Distance needs metres per chart pixel, and bearing needs to know which way is north on the
  chart. **Neither has been measured.** What is known:

  - **Scale: an inference, not a measurement.** The 32m tier is a 4 × 4 mosaic of 8192 px sheets,
    so 32,768 px across. The 64m tier covers the same ground in 2 × 2 sheets, so 16,384 px across
    (`raster-chart-viewer/research/2026-11-16-rastercharts-all-terrains-recon.md`). That fits a
    prefix that means **metres per base-level pixel**. Both tiers then come to about 1,049 km
    across. It must be checked against something printed on the chart before a distance is shown
    to the user. The chart's own UTM grid lines are the obvious ruler: their spacing is a known
    distance.
  - **North: unknown.** The scans carry a UTM grid, so "chart up" is roughly grid north. It
    differs from true north by the grid convergence, which grows away from the zone's central
    meridian. Magnetic variation is a separate offset again. Which north a bearing is read
    against is a plan-time question. A real crew reads the protractor against the printed grid or
    meridian, so the tool may need nothing more than that.
  - Georeferencing to DCS x/z (`world-model/src/raster/registration.py`) is **not** needed to
    measure. It covers Syria 64m only and is provisional.

  ## Scope

  - **Distance:** between two points on the chart, in km. Nautical miles too, if the user wants
    them; the Mi-24 instruments are metric.
  - **Bearing:** from one point to another, in degrees, against the north settled above.
  - **32m tier only.** Supporting 64m is [[RC-B2]].

  **Scope set — user, 2026-12-08:** *"note that north alignment can differ in different secions of
  the map. Alignning to notrh is out of scope. Getting the *scale* correct is important."*
  - **Scale is the requirement.** Distances must be right, so the metres-per-pixel calibration
    against the MGRS lines is the core of this milestone. It must also be checked in several parts
    of the mosaic, not only one.
  - **No north correction.** The tool does not compute or apply grid convergence or true or
    magnetic north. The "North" bullets above and below are background only, not work. Bearings are
    read against chart-up. A rotatable compass rose lets the user line it up with the
    printed grid lines by hand, the way it is done on paper. **Confirmed by the user 2026-12-08:**
    *"yes"*.

  **The calibration reference — user, 2026-12-08:** *"the chart tiles have MGRS lines (light blue)
  in them. That is a usefull tool for calibration."* MGRS is the UTM grid with lettered squares, so
  the light-blue lines are a printed metric ruler.
  - **Scale:** the pixel spacing between adjacent lines, divided into their known ground spacing
    (to be read off the chart), gives metres per pixel. **User's understanding, 2026-12-08:**
    *"Major grid lines 100 km and minor ticks 10 km"*. If the tier is 32 m/px, that predicts
    3,125 px between major lines and about 312 px between ticks. The measurement checks both. That settles the 32 m/px inference above.
    Measuring across many lines averages out scan error, and doing it in several parts of the
    mosaic shows whether the scale is uniform.
  - **North:** the lines' tilt from chart-vertical is grid north relative to chart-up, measured
    rather than assumed.
  - It can be measured on the tiles themselves, as a first plan step, before any distance is
    shown to the user.

  **Correction, 2026-12-08:** *harppi* is Finnish for a pair of **dividers**, not a protractor.
  The earlier text on this entry and [[RC-B3]] said protractor, and is corrected.

  **Scale measured, 2026-12-08** (`raster-chart-viewer/research/2026-12-08-chart-scale-mgrs.md`).
  The Syria 32m tier is **32.000 m/px**. Seven long-span measurements of the teal MGRS grid came
  within 0.3% of 32 on average. The individual spans ranged 31.0–32.6 m/px; the investigator
  attributes that to the measuring method, but it is unproven. The grid is a uniform 10 km line
  network, not 100 km lines with 10 km ticks. A 100 km boundary shows only by the change of square
  letters. **Acceptance therefore includes the user checking the ruler against ≥100 km of printed
  grid in several parts of the chart.** If it reads more than about 1% off anywhere, per-area
  calibration becomes a follow-up item.

  **Decisions — user, 2026-12-08** (answers to the questions below):
  *"Ruler first. Km only. No on screen read out. One of each tool. Reset at reload."*
  - **The ruler is built first.** Dividers and the compass rose follow, as later stages of this
    entry. Their order is not set yet.
  - **km only.**
  - **No on-screen readout.** The distance is read off the ruler's own engraved km scale, as on
    paper.
  - **One of each tool.** No tool position is stored: a reload puts the tools away.
  - Sketch of the three tools (throwaway): https://claude.ai/artifact/Gx9cjqte9QEb6XWbMBQM1R.
  - Plan: `plans/rc3-chart-measuring/plan.md`. Branch: `feature/rc3-chart-measuring`.

  **The harppi, described by the user 2026-12-08:** a drawing compass that holds a red, blue or
  black marker. The wheel sets the arm separation in km, read off a scale on the curved quadrant.
  Dragging the needle places it. Dragging the top swings the tool around the needle. Dragging the
  marker swings it and draws the arc. Verbatim, with open questions:
  `plans/rc3-chart-measuring/harppi-spec.md`. It is a later stage, after the ruler, and it
  replaces the plain "dividers" in the sketch.

  **Planned order of stages — user, 2026-12-08:**
  1. The ruler.
  2. *"when using marker to draw, snap to ruler edge when it's close. But the ruler first, this
     after."*
  3. Then the harppi (`plans/rc3-chart-measuring/harppi-spec.md`) and the compass rose
     (`plans/rc3-chart-measuring/compass-rose-spec.md`), in an order not yet set.
  All tools can be out on the glass together.

  **Amended 2026-12-08: the "glass" model abandoned, tools move to the chart.** Two live checks
  of the ruler (`docs/acceptance/2026-12-08-rc3-ruler-feedback.md`,
  `docs/acceptance/2026-12-08-rc3-tools-on-map-feedback.md`) found the screen-anchored "glass over
  the map" UX did not work: *"The glass over map and tool on glass concept has to be abandoned."*
  Tools now live in chart (image) coordinates, exactly like an RC-2 marker stroke, and move/scale
  with pan and zoom instead of staying screen-fixed. This also brought several further decisions
  forward that were originally left to later stages: the ruler is a fixed 200 km instrument
  (tick every 20 km, nothing more, for now); several instances of a tool can be out at once, added
  by its toolbar button and removed by dragging onto it or a "Clear tools" button; tools and
  drawings both survive a reload; the drawing layer gains real support for several layers,
  selected one at a time; and a right-click selects the hand (pan) tool. Full account and the
  superseded decisions: `plans/rc3-chart-measuring/plan.md` (U20–U25, C5–C11).

  ## Ruler stage — DONE 2026-12-09 (merge `fd37c99b`)

  RC-3 is **not** fully done — the ruler is only the first of this milestone's tools (the harppi
  and compass rose follow). Recorded here as a completed stage within the still-open milestone,
  the same way other subprojects record a multi-stage milestone's own stage completion.

  **What was built** (`plans/rc3-chart-measuring/plan.md`, `implementation.md`): a 10 km ruler
  (minor tick every 500 m, major every 1 km, U26 — superseding the first 200 km/20 km cut, U21),
  chart-anchored like an RC-2 marker stroke rather than screen-fixed (U20 — the "glass" model
  below was abandoned), dragged by its body and rotated by an end handle about the other end
  (U19), with km numbers drawn at its major ticks. Multiple ruler instances can be out at once,
  added by the toolbar button and removed by dragging onto it or "Clear tools" (U22), and they
  survive a page reload, terrain-keyed (U23). A ruler's length and tick spacing come from the
  first entry of a user-edited `static/tools-config.json` (U27), falling back to the 10 km
  default on anything invalid. `drawing.js` gained real multi-layer support — add/select/hide,
  Undo/Clear scoped to the selected layer, a tool always drawn above every layer (U24). A
  right-click anywhere on the chart selects the hand (pan) tool and suppresses the browser's
  native context menu (U25). A Mac trackpad two-finger scroll now pans the chart instead of
  zooming it (2026-12-09 feedback, `wheel-pan.js`), and `glass-tools.js` was renamed to
  `chart-tools.js` once the glass metaphor was gone (C8).

  **Key decision, mid-stage:** the stage shipped twice. The first build anchored the ruler to the
  *screen* ("glass over the map") with wheel/twist rotation, per the plan's original U8–U17. Two
  live checks (`docs/acceptance/2026-12-08-rc3-ruler-feedback.md`,
  `docs/acceptance/2026-12-08-rc3-tools-on-map-feedback.md`) found that UX did not read as
  intended — *"The glass over map and tool on glass concept has to be abandoned."* The user asked
  for chart-anchored tools (so a ruler pans/zooms with the chart like a drawn stroke, U20),
  end-handle rotation instead of wheel/twist (U18/U19), multiple instances, persistence, and real
  drawing layers, all in the same message — the rewrite that is U20–U27/C5–C11 above. The plan's
  own superseded-decision trail (`~~superseded by...~~`) is the full account; nothing from the
  first build survives except the geometry helpers it already got right (`rotateAboutHandle`,
  `engravedEdgeLine`, `normalizeAngleDeg`), which the rewrite reused rather than rebuilt.

  **Live-acceptance results.** The user tested on 2026-12-08–09 across both builds and approved
  the final ruler: *"ruler approved. perf, sec, merge. then drawing a line with the ruler."*
  (`plans/rc3-chart-measuring/snap-spec.md`). Confirmed live: body-drag moves without panning/
  flinging the map, end-handle rotation about the fixed other end (mouse and touch), pan/zoom
  tracking, the 10 km default, the touchpad-pan fix, the config file, and the major-tick numbers.
  **Not yet separately live-checked** (code-level only, confirmed by Reviewer/DoD against the
  source): reading the ruler against ≥100 km of printed MGRS grid in several corners of the chart
  (the scale-accuracy acceptance item `plan.md`'s "Stages" section itself asks for) and the
  32m↔64m tier-gating/reappear check — carried as `#needs-flight` on this entry rather than a
  blocker, per this project's live-acceptance-is-batched convention; the branch to fly for these
  is `main`, after this merge.

  **Second-order effect on what follows** (plan.md's own "Second-order effect" section):
  chart-anchored multi-instance tools and the layer list are exactly what `compass-rose.js` and
  `harppi.js` (the next two stages of this milestone) will need — the same coordinate frame, the
  same `registerTool`/instance-factory contract, several instances, survive-reload. This stage
  removes, rather than defers, the structural work those two stages would otherwise have had to
  redo on top of a screen-anchored, singleton model. The next stage is **snap-to-ruler**
  (`plans/rc3-chart-measuring/snap-spec.md`, already specified and answered by the user
  2026-12-09, not yet built), then the harppi and compass rose in an order not yet set.

  **Checks run at merge** (`plans/rc3-chart-measuring/dod-check.md`): `ruff format --check`,
  `ruff check`, `mypy --strict`, `pytest` (55/55), `node --check` on every touched `.js` file and
  the page's inline script, `node --test tests/js/*.test.mjs` (90/90) — all green at `fd37c99b`.
  Performance review's one NOW item (the ruler building its tick list twice per draw) was fixed in
  `fd37c99b` itself, confirmed by reading `ruler.js`'s `draw()`. Security: APPROVED, no findings.

  ## Snap-to-ruler-edge stage — DONE 2026-12-09, merged to main as `bba6596e`

  RC-3 is **still not** fully done — the harppi and compass rose follow. Built
  `plans/rc3-chart-measuring/snap-spec.md` (S1-S5, the user's six answers) exactly: a marker
  stroke that starts within half a ruler's width of its **ticked** edge (not the plain edge),
  between the ruler's ends, draws as the straight segment along that edge from the start point's
  projection to the current point's (`projectPointOnSegment`/`advanceSnap`/`setSnappedEndpoint`,
  `drawing.js`); leaves to freehand once the pointer is more than one ruler width from the edge or
  its projection passes either end, and never re-snaps within the same stroke; the nearest ticked
  edge wins among several rulers (`findNearestSnapEdge`/`pickNearestEdge`, `chart-tools.js`);
  mouse, pen and one finger behave alike (pointer-type-agnostic by construction). A body press
  near a tool's own snap band is left for drawing.js rather than moving the ruler, while a marker
  colour is selected — outside the snap band, or in hand mode, a body press still drags the ruler
  as before. Full account: `plans/rc3-chart-measuring/implementation.md` ("Snap stage" section).

  **Reviewer, Performance Reviewer and Security all APPROVED, no required fixes** —
  `plans/rc3-chart-measuring/{review-snap.md,performance-review-snap.md,security-review-snap.md}`.
  Reviewer's read was full, with two load-bearing guards (the past-either-end exclusion, in both
  `chart-tools.js` and `drawing.js`) verified by mutation, not just by reading the tests.
  Performance: APPROVED — MONITOR, no NOW items (the new pointerdown lookup is O(tool-count), the
  new per-move work is O(1), neither adds a new allocation class or redraw). Security: APPROVED,
  no findings — no server-side change, every new numeric function finite/degeneracy-guarded before
  any division.

  **Checks run at DoD** (`plans/rc3-chart-measuring/dod-check-snap.md`, tip `d98770ce`): `ruff
  format --check`, `ruff check`, `mypy --strict` (all from inside `raster-chart-viewer/`), `pytest`
  (55/55 — this subproject has no `slow`-marked test, so the full and fast suites are identical),
  `node --check` on every touched `.js` file and the page's extracted inline script, `node --test
  tests/js/*.test.mjs` (119/119) — all green. No chart image committed; tree clean.

  **Live acceptance: approved by the user, 2026-12-09.** The build at `4991226d` was handed to
  the user with a five-item test list, and they replied *"approved"* (recorded in `snap-spec.md`,
  "Live acceptance"). The DoD pass first reported this as pending because the approval had not
  been written to a file when it ran; corrected by the main loop. The DoD test card
  (https://claude.ai/artifact/VsdoWcRJXU3r1Mbj15rSxJ) is therefore not needed for the snap stage.

  ## Harppi stage — DONE 2026-12-09, merged to main as `da8e09b7` (`feature/rc3-harppi`, DoD at `ccf228bc`)

  RC-3 is **still not** fully done — the compass rose and toolbox UI follow. Built
  `plans/rc3-chart-measuring/harppi-spec.md` (H1-H16) and `plan.md`'s U28-U32 exactly: the
  drawing compass (`harppi.js`) — needle/marker/pivot/hinge hit zones, chart-anchored and
  multi-instance like the ruler, its spread set by dragging the yellow hinge circle along the
  needle-marker axis (H9), an engraved bow with configurable minor/major ticks and km numbers on
  majors only (H10-H14), two Shift-drag free-adjust modes (pen end free with the needle fixed,
  H15; needle free with the pen end fixed, H16) — plus, on the ruler: pivoting an end's rotation
  about the other end's scale-side corner (U30) and a Shift+drag-the-body rotation using the same
  pivot, live-switchable mid-drag (U31). Also: configurable text/tool sizes for both tools (U28),
  `tools-config.json` documenting its own fields in a block comment with a new comment-stripper
  module (U29), and Cmd-Z/Ctrl-Z as the Undo button (U32). `chart-tools.js`'s gesture dispatch was
  generalised to support this (`handleDrag` receives the whole hit-test zone and live modifier
  state, may return `lengthPx`; new `handleDragStart`/`handleDragEnd` hooks), and `drawing.js`
  gained a narrow external-stroke interface (`beginExternalStroke`/`extendExternalStroke`/
  `endExternalStroke`) for the harppi's marker-driven arc. Full account:
  `plans/rc3-chart-measuring/implementation.md` ("Harppi stage" entries).

  **Review, Performance and Security.** Reviewer: APPROVED WITH MINOR FIXES
  (`review-harppi.md`) — one real defect (releasing Shift mid pen-end drag did not resume
  drawing, H15's "returns to the plain swing" sub-case) and one record-keeping gap
  (`implementation.md` hadn't been extended past the first harppi commit); both fixed in
  `1ed3f9e1`, plus two optional refinements. Performance: APPROVED, MONITOR
  (`performance-review-harppi.md`) — the harppi's own per-frame tick-list rebuild is the one
  named cost shape, real only at the validated upper edge of `tools-config.json`, same
  proportionality call already made twice for the ruler's structurally identical list; no NOW
  items. Security: APPROVED, no findings (`security-review-harppi.md`) — no server-side change,
  every new parsed float finite/range-checked with a fallback, every new geometry function
  degenerate-input-guarded before its trig call.

  **Live-acceptance results.** The user live-tested and approved this stage on 2026-12-09,
  recorded in `harppi-spec.md` ("Approval"): *"approved. review, merge."*, naming the tested
  commit (`c7024c6c`, H1-H16/U28-U31/U29/U32) explicitly. **Not yet separately live-checked**
  (code-level only, confirmed by Reviewer/DoD against the source): the one required fix itself
  (`1ed3f9e1`, releasing Shift mid pen-end drag resumes drawing — has zero automated test
  coverage of this exact transition either, same gap Reviewer's own agent-memory records), and
  the still-TBD touch-gesture variants of H15/H16/U31. Carried forward as things to try next time
  the user is in the browser on RC-3, batched with the compass rose and toolbox UI below — not a
  blocker, per this project's batched-live-testing convention.

  **Second-order effect on what follows:** the compass rose and toolbox UI, RC-3's remaining
  work, are expected to reuse the same generalised `chart-tools.js` contract
  (`handleDrag(zone, point, mods)`, `handleDragStart`/`handleDragEnd`) this stage built — the same
  kind of structural reuse the ruler stage predicted for the harppi itself.

  **Checks run at DoD** (`plans/rc3-chart-measuring/dod-check-harppi.md`, tip `d8509ed4`): `ruff
  format --check`, `ruff check`, `mypy --strict` (all from inside `raster-chart-viewer/`, no
  Python changed this stage), `pytest` (55/55), `node --check` on every touched `.js` file and the
  page's inline script, `node --test tests/js/*.test.mjs` (203/203) — all green. No chart image or
  DCS-decoded data committed; tree clean.

  ## Harppi look and click redesign stage — DONE 2026-12-09, merged to main as `b640b2fc`

  RC-3 is **still not** fully done — the compass rose and an eraser follow (user's own order,
  below). Built `plans/rc3-chart-measuring/harppi-spec.md` H17-H24 and `plan.md`'s U33 exactly,
  on `feature/rc3-harppi-look`: the harppi is now drawn like a real drawing compass (tapered flat
  arms with width, a steel needle point, a pen in a dark clamp, a hinge block and grip, H17), the
  engraved bow drawn over the arms with a red reading-index mark on the pen arm's centre line
  (H18), and every handle circle removed (H19). The click model was then rebuilt from scratch at
  the user's direction (H20): the needle arm, pen arm, pen, hinge/grip and the new metal scale
  band (H23/H24) are each a whole-part grab target, every drag grab-relative so pressing anywhere
  on a part causes no jump; a Shift-drag on an arm solves for the spread and bearing that keep the
  exact grabbed spot under the cursor rather than a uniform scale about a fixed point (H21,
  `solveArmSpotDrag`, coarse-scan + bisection); the pen repaints in the newly selected colour
  immediately instead of on the next redraw (H22); the scale band is grabbable and move-only,
  refusing Shift (H24). Also U33: pen colour keys 1/2/3 (configurable, case-insensitive, one
  non-space character, validated with a console-warned fallback) — live debugging found two
  unrelated causes for "nothing happens on keypress" (the terrain `<select>` counted as a text
  field and ate the keys; the Vimium browser extension was intercepting digit keys before the
  page saw them) — fixed the first, worked around the second by the user adding a Vimium
  exclusion, and a focus-on-press change tried along the way was reverted as unneeded once the
  real cause was found. H20's click redesign supersedes H15/H16 — the old free-adjust Shift
  drags, their hit-test function, and the hinge-circle spread drag are all removed
  (`hitTestHarppi`, `hingeDragSpreadPx`, `snapSpreadKm`, `freeMarkerDrag`, `freeNeedleDrag`,
  `swingAngleDeg`; grep-confirmed no remaining callers). Full account:
  `plans/rc3-chart-measuring/harppi-spec.md` ("Click redesign").

  **Review, Performance and Security.** Reviewer: APPROVED, no required fixes
  (`review-harppi-look.md`) — a full read of `harppi.js` (all 1261 lines) plus the diffs of
  `chart-tools.js`, `drawing.js`, `index.html`, `tools-config.json` and both test files, with the
  gesture-dispatch state machine and `solveArmSpotDrag` traced by hand against the H21 tests, not
  just read; one optional refinement (the module's own top-of-file overview still described the
  pre-H20 four-circle design) landed as a follow-up commit (`51a5f200`) before this DoD pass.
  Performance: APPROVED — MONITOR, no NOW items (`performance-review-harppi-look.md`) — the new
  compass-body draw and `solveArmSpotDrag`'s bounded 64-sample-scan-plus-50-bisection solve are
  both O(1) per instance/per move, proportionate to this project's stated scale (single user, a
  handful of instances, one active drag at a time), the same call already made three times for
  this tool kind. Security: APPROVED, no findings (`security-review-harppi-look.md`) — no
  server-side change; the new `keys` config surface is validated the same way as every prior
  `tools-config.json` field, with `keyColor` only ever a vetted `ALLOWED_COLORS` value reaching
  `setMode`.

  **Live-acceptance results.** The user live-tested `feature/rc3-harppi-look` and approved it,
  recorded in `harppi-spec.md` ("Approval of the compass look and click redesign"): *"quick
  review, then merge. Next compass rose. After that eraser."* — a live test of H17-H24 and U33
  together (the pen-colour-key debugging above happened live, in the browser, not at code review
  time). **This resolves, by removing the code it was about, the one item the prior harppi stage
  carried as `#needs-flight`**: the post-approval Shift-release fix (`1ed3f9e1`) and the
  touch-gesture question both concerned H15/H16, which no longer exist (superseded by H20/H21
  above) — not fixed-and-flown, but moot. The equivalent new question carries forward instead:
  **touch versions of the H20/H21 Shift-drags are still TBD by the user** (`harppi.js`'s own
  module comment states this directly: on touch, the arms move and swing the harppi but cannot
  change its spread yet). The ruler's two unrelated outstanding items — the MGRS-grid scale check
  across ≥100 km of printed grid, and the 32m↔64m tier-gating reappear check — remain untried in
  the browser, unchanged by this stage. All three (ruler scale/tier-gating, harppi touch Shift
  -drag) are `#needs-flight` on this entry, batched for whichever sortie covers RC-3 next — not a
  blocker, per this project's batched-live-testing convention; the branch to fly is `main`, after
  this merge.

  **Second-order effect on what follows:** none structural — the compass rose and eraser were
  already expected to reuse `chart-tools.js`'s generalised `handleDrag(zone, point, mods)`
  contract, which this stage did not change. The one thing the compass rose should carry forward
  is the whole-part/grab-relative click model this stage just proved out (H20/H21), rather than
  reinventing a handle-circle design for the rose.

  **Checks run at DoD** (`plans/rc3-chart-measuring/dod-check-harppi-look.md`, tip `51a5f200`):
  `ruff format --check`, `ruff check`, `mypy --strict` (all from inside `raster-chart-viewer/`, no
  Python file touched this stage — checks run to confirm no regression), `pytest` (55/55, this
  subproject has no `slow`-marked test so fast and full are identical), `node --check` on every
  touched `.js` file and the page's extracted inline script, `node --test tests/js/*.test.mjs`
  (196/196) — all green. No chart image or DCS-decoded data committed (the user's own reference
  photo of a school compass was never committed, confirmed); tree clean.

  **Next, by the user's own order:** the compass rose (`compass-rose-spec.md`), then a new
  eraser tool — not previously scoped, named here for the first time.

  ## Compass rose stage — DONE 2026-12-09, merged to main as `4af82196`

  RC-3 is **still not** fully done — an eraser tool follows (user's own order). Built
  `plans/rc3-chart-measuring/compass-rose-spec.md` (R2-R5) exactly, on `feature/rc3-compass-rose`:
  a new `static/rose.js` — a tinted clear disc on the chart, radius from `tools-config.json`
  `roses[0].radius_km` (default 10 km, 0.5-500 km bound) and number size from `label_size_km`,
  reusing the ruler's chart-anchored/multi-instance/persistence shape. Degree engraving: 1° minor,
  5° medium, 10° major ticks, numbers every 10° with N/E/S/W at the cardinals, a centre cross,
  dropping out below a readable on-screen size (R4). The whole disc is one grab target — a plain
  drag moves it, Shift-drag rotates it about its fixed centre following the pointer with no jump
  at the press, reusing the ruler's `shiftDragStart`/`shiftDrag` hooks (R3). A pen still grabs the
  disc rather than drawing through it, by design — the rose offers no snap edge, so the marker
  pass-through carve-out in `chart-tools.js` never fires for it (R5). No on-screen bearing
  readout: the user turns the rose until N lines up with a drawn line and reads the degree off the
  rim, as on paper. Full account: `plans/rc3-chart-measuring/implementation.md` ("Compass rose
  stage"), added as a review required fix (see below).

  **Review, Performance and Security.** Reviewer: APPROVED WITH MINOR FIXES
  (`review-compass-rose.md`) — R2-R5 traced by hand against the diff and confirmed exact; no code
  defect. Two required fixes, both record-keeping: `implementation.md` had no "Rose stage" entry,
  and `raster-chart-viewer/CLAUDE.md` didn't list `rose.js`/`rose.test.mjs` alongside the sibling
  tool modules — both landed in `b90bcda9`, confirmed at DoD. One optional refinement (name the
  `1000/32` literal as `CHART_PX_PER_KM`, matching `ruler.js`/`harppi.js`) also landed in
  `b90bcda9`. This is the **third** time this exact documentation-currency gap has recurred on
  this plan (ruler, then harppi, now the rose) — flagged in reviewer agent memory
  (`project_rc3_rose_implementation_log_gap_third_recurrence.md`) as a structural pattern, not a
  one-off miss; see the DoD report for the process signal this raises. Performance: APPROVED,
  MONITOR (`performance-review-compass-rose.md`) — the rose's fixed 360-tick/36-label per-instance
  draw is bounded and non-scalable (nothing in its config can grow the count), a narrower cost than
  the ruler's/harppi's own accepted tick-list shape; no NOW items. Security: APPROVED, no findings
  (`security-review-compass-rose.md`) — no server-side change; every parsed float and every
  restored `sessionStorage` radius is finite/range-checked with a fallback, same posture as the
  ruler/harppi.

  **Live-acceptance results.** The user live-tested `feature/rc3-compass-rose` (R2-R5) and
  approved it directly: *"review + merge"* (`compass-rose-spec.md`, "Approval"). No separate test
  card was needed — this is a full live pass, not a pending one. The rotation re-settling (R1's
  proposed yellow rim circle, then superseded by R3's plain Shift-drag before any of R1 was built)
  and the drawing-through-the-disc question (R5, "keep as is") were both settled with the user
  before or during the build, not left open.

  **Second-order effect on what follows:** none structural. The eraser, RC-3's remaining stage,
  needs no new chart-tools.js contract the rose didn't already use (plain drag + optional
  Shift-drag, no handle zones) — it is likely to need a new interaction shape of its own (removing
  ink rather than moving an instrument), which is a planning question for that stage, not a
  carry-over from this one. The ruler's/harppi's outstanding `#needs-flight` items (MGRS-grid
  scale check, tier-gating reappear check, harppi touch Shift-drags) are unrelated to the rose and
  remain open, unchanged by this stage.

  **Checks run at DoD** (`plans/rc3-chart-measuring/dod-check-compass-rose.md`, tip `b90bcda9`):
  `ruff format --check`, `ruff check`, `mypy --strict` (all from inside `raster-chart-viewer/`, no
  Python file touched this stage — checks run to confirm no regression), `pytest` (55/55, this
  subproject has no `slow`-marked test so fast and full are identical), `node --check` on
  `rose.js` and the page's extracted inline script, `node --test tests/js/*.test.mjs` (206/206) —
  all green. No chart image or DCS-decoded data committed; tree clean.

  ## Eraser stage — DONE 2026-12-09, merged to main as `03202a64`

  Built `plans/rc3-chart-measuring/eraser-spec.md` (E1-E6) exactly, on `feature/rc3-eraser`: an
  `eraser` mode beside the pens in `drawing.js` (toolbar "Eraser", key `0`, configurable in
  `tools-config.json`'s `keys`). An eraser stroke is stored in the active layer with its own
  width (`eraser.width_km`, default 1 km, bounded 0.05-20 km; a stroke keeps the width it was made
  with) and drawn with `destination-out` on a per-layer offscreen canvas, composed back onto the
  overlay, so only that layer's lines clear (E1/E2). In eraser mode `isMarkerActive()`/
  `selectedMarkerColor()` report no pen, so tool bodies grab as in hand mode and the harppi pen
  does not draw; the eraser never snaps to a ruler edge (E3). A dashed black circle follows the
  pointer, the eraser's width across at the current zoom, gone outside eraser mode or off the
  chart (E5, user feedback). With a pen selected, Shift held erases instead of drawing
  (`effectiveMode()`); the toolbar and outline track Shift; a stroke keeps the kind it started as;
  Shift on a ruler body still turns the ruler (`chart-tools.js`'s snap-band carve-out now also
  excludes Shift), and the harppi pen still draws with Shift, unchanged (H20) (E6, user feedback).

  **Review, Performance and Security.** Reviewer: APPROVED, no required fixes
  (`review-eraser.md`) — a light review per the user's own instruction (*"quick review, then
  merge"*), scoped to correctness/invariants only. All four flagged risk areas (dpr/transform in
  the compositing path, Shift state never getting stuck, an external harppi stroke never becoming
  an eraser stroke, sane values on stored widths) traced by hand against the code and confirmed
  with the test suite. Two optional refinements noted, neither acted on (a cosmetic
  outline-vs-drag mismatch while Shift-dragging the harppi's own arm; a fourth independent copy of
  `CHART_PX_PER_KM`, pre-existing pattern). **Performance and Security were skipped for this stage
  on the user's own word** (*"skip perf and sec"*, `eraser-spec.md` "Approval") — recorded as the
  user's decision, not a gap in the process.

  **Live-acceptance results.** The user live-tested `feature/rc3-eraser` (E1-E6) directly and
  approved it: *"approved. light review and merge"* (`eraser-spec.md` "Approval"). This is a full
  live pass, not a pending one — no test card needed.

  **Second-order effect on what follows:** none structural. The eraser needed no new
  `chart-tools.js` contract — it lives entirely in `drawing.js`'s own mode/Shift handling, the one
  change to `chart-tools.js` being the one-line snap-band Shift exclusion E6 itself requires.
  **This completes the user's own named RC-3 sequence** (*"quick review, then merge. Next compass
  rose. After that eraser."*, `harppi-spec.md` "Approval") — every tool the user asked for in that
  sequence is built and live-tested. **RC-3 itself is not done**: three `#needs-flight` items
  predating this stage remain untried in the browser — the ruler's MGRS-grid scale check (≥100 km
  of printed grid), the 32m↔64m tier-gating reappear check, and touch-gesture Shift-drags on the
  harppi's arms (H20/H21, TBD by user) — unrelated to and unchanged by the eraser. They batch for
  one sortie on `main` once this merges.

  **Checks run at DoD** (`plans/rc3-chart-measuring/dod-check-eraser.md`, tip `1c1d8f09`):
  `ruff format --check`, `ruff check`, `mypy --strict` (main checkout's venv by absolute path, no
  `.venv` in this worktree; no Python file touched this stage), `pytest` (55/55, unchanged; this
  subproject has no `slow`-marked test so `fast-tests.sh --full` and the fast set are identical),
  `node --check` on `drawing.js`, `chart-tools.js` and the page's extracted inline script,
  `node --test tests/js/*.test.mjs` (213/213) — all green. No chart image or DCS-decoded data
  committed; tree clean.

  ## Tool cursor and toolbox stage — DONE 2026-12-09, merged to main as `acc76268`

  Built on `feature/rc3-tool-cursor` in the lightweight map-tool workflow the user set (*"this map
  tool work is very iterative and experimental and light. use a lightweight workflow for this."*):
  main loop, node checks plus headless-Chrome screenshots per step, one commit per request, no
  agent chain. Specs: `tool-cursor-spec.md` (P1-P4), `toolbox-spec.md` (T1-T20), `harppi-spec.md`
  (H25), `plan.md` (U34-U37).

  - **Pointer pictures:** a pen in the drawing colour, an eraser, or (T16) a small hand follow the
    pointer; none over a tool in pen mode. Default eraser = 10 x pen width.
  - **Harppi H25:** Shift held at the press on the pen part rotates/scales with no drawing.
  - **Map:** no click-to-zoom; key `0` no longer fits the map.
  - **Toolbox:** floating, draggable (by a 12 px light frame or any bare spot), 60% of the map
    height, partly off-screen allowed with 30% always visible (configurable). It holds Clear and
    layers at the top, then three pen pictures, Hand/Eraser pictures, and the ruler, harppi and
    rose pictures; pressing a tool picture takes that tool out under the pointer, and dropping a
    tool on the box puts it away. Clear tools is a bin picture at the bottom. No text buttons for
    tools, pens, Hand, Eraser or Undo (Ctrl/Cmd+Z still undoes).
  - **Ruler:** no yellow end circles and no end handles (U36; Shift-drag turns it); default 30 km x
    3 km (U37), the toolbox picture keeping the 10 km look.

  **Review, Performance, Security, DoD:** not run, by the user's lightweight-workflow direction;
  merged on the user's word (*"merge"*). Checks: `node --test` 219/219 on the merged tree, `node
  --check` on every touched module and the page script; no Python touched.

  **Live:** built request by request against the user's own reloads. **Live-accepted 2026-12-10**
  in a real browser — user: *"all of this has been tried on real browser and accepted"* (toolbox
  frame drag, picture spawn, drop-to-remove included).

  **Second-order effect on what follows:** the toolbox is now the home for any further tool: a new
  kind needs a picture (`drawPreview`) and `chartTools.addSpawnSource`, not a button. The UI
  concept's sliding toolbox (*"slides in/out. sliver is always visible"*) is **superseded, not
  pending** — user, 2026-12-09: *"replaced by the toolbox that was just implemented"* (the box
  pushed partly off-screen with 30% always visible, T9).

  ## Layer bar stage — DONE 2026-12-10, merged to main as `c0951fb0`

  The user's *"layer UX rework"*, built on `feature/rc3-layer-bar` in the lightweight map-tool
  workflow (main loop, node checks plus headless-Chrome checks per step, one commit per request,
  no agent chain). Spec: `plans/rc3-chart-measuring/layer-bar-spec.md` (L1-L14).

  - **Bar:** layers leave the toolbox for a 30 px bar down the left edge, the top bar's colour,
    one vertical tab per layer; the bin and "+" sit at its top.
  - **On/off and the drawing layer:** a click switches a layer on/off (grey when off); lines go on
    the top-most layer that is on (blue border); with all off nothing is drawn. The top tab is
    painted last. Clear button gone.
  - **Film:** switching on/off or deleting rolls the layer on/off from the left like a sheet of
    film (1.2 s), and a layer that is on tints the map faintly (`layers.roll_seconds`,
    `layers.film_opacity`).
  - **Reorder, delete, rename:** drag a tab to reorder; drag it onto the bin to delete (no undo);
    double-click to rename (a single click therefore waits 0.25 s).
  - **Font:** layer names and the top bar in a typewriter face from the machine's own fonts.

  **Review, Performance, Security, DoD:** not run, by the user's lightweight-workflow direction;
  merged on the user's word (*"merge"*). Checks: `node --test` 228/228 on the merged tree, `node
  --check` on the touched modules and the page script; no Python touched.

  **Live:** checked headlessly per step, then **live-accepted 2026-12-10** in a real browser —
  user: *"all of this has been tried on real browser and accepted"* (tabs, roll, film tint over
  the real chart).

  **Second-order effect on what follows:** the drawing layer is no longer chosen, it is derived
  (top-most on), so any future per-layer feature (colour, lock, opacity) has to fit that rule; and
  layer delete has no undo, which a later stage may want.

  ## Toolbox finesse stage — DONE 2026-12-10, merged to main as `9fefcf3f`

  The user's *"toolbox UI finesse"*, built on `feature/rc3-toolbox-finesse` in the lightweight
  map-tool workflow. Specs: `toolbox-spec.md` (T21-T28), `layer-bar-spec.md` (L15-L19).

  - **Toolbox:** as tall as its contents, starting in the bottom-right corner; a weathered,
    varnished wooden pencil case (frame and well, grain by inline SVG noise).
  - **Tools:** ruler, harppi, rose, pencils, eraser and bin restyled as a used 70s Soviet
    drafting kit, on the map and in the box — amber celluloid, worn nickel, lacquered pencils,
    a tin bin; shared wear texture (`static/wear.js`) and slanted drafting lettering. Ticks and
    numbers stay on top.
  - **Pens and eraser** can be dragged out of the box (the press selects them).
  - **Layer film:** yellowed acetate with light random scratches at every zoom (a repeating
    texture caused moiré and was removed); switching on/off, adding or deleting slides the
    visible sheet in from / out to the left, tilting counterclockwise and dipping as it is pulled
    off.

  **Review, Performance, Security, DoD:** not run, by the user's lightweight-workflow direction;
  merged on the user's word (*"merge"*). Checks: `node --test` 228/228 on the merged tree, `node
  --check` on the touched modules and the page script; no Python touched.

  **Live:** checked headlessly per step (screenshots, frozen-clock animation frames). **Live-accepted 2026-12-10** in a real browser (user: *"user test on browser PASS"*, after the textured tools stage merged; read as covering every RC-3 stage on `main` since the previous acceptance).

  **Deferred by the user ("later"):** fitting the tools to the 100-300 km main-use view — at that
  zoom the ruler's, rose's and harppi's numbers fall below the draw floor and the 10 km rose is
  small (`toolbox-spec.md`, "Main use range").

  **Second-order effect on what follows:** the deferred tool-size question is the one that
  matters for flying use; the look work does not change it.

  ## Tool size stage — DONE 2026-12-10, merged to main as `af02a625`

  Built on `feature/rc3-dynamic-tool-size` in the lightweight map-tool workflow. Specs:
  `plan.md` U38-U42, `toolbox-spec.md` T29, `compass-rose-spec.md` R5.

  - **Tools sized to the view at take-out** (U38/U40): ruler length 0.6, harppi widest opening
    0.4, rose diameter 0.4 of the map width (`screen_fraction`); then chart-anchored as before.
    Configured km sizes set proportions; ticks rounded to 1/2/2.5/5 x 10^n km. Resolves the
    deferred 100-300 km main-use question: numbers readable across that range.
  - **Harppi:** slimmer drawing, same reach and grab areas (U39); bow ticks shortened, one minor
    between majors, larger numbers thinned evenly where crowded (U41); the scale rides the needle
    arm from 0, no arc towards negative values (U42).
  - **Pointer picture above the tools** (T29); **rose:** faint 10-degree lines from the centre (R5).

  **Review, Performance, Security, DoD:** not run, by the user's lightweight-workflow direction;
  merged on the user's word (*"merge"*). Checks: `node --test` 234/234 on the merged tree.

  **Live:** headless renders at 100/300 km views and a stub pointer check. **Live-accepted 2026-12-10** in a real browser (user: *"user test on browser PASS"*, after the textured tools stage merged; read as covering every RC-3 stage on `main` since the previous acceptance).

  **Second-order effect on what follows:** none known; tool sizes no longer block in-flight use.

  ## Textured tools stage — DONE 2026-12-10, merged to main as `2b8461eb`

  Built on `feature/rc3-harppi-textures` in the lightweight map-tool workflow. Specs: `plan.md`
  U43-U45, `toolbox-spec.md` U46.

  - **Harppi** assembled from the user's pictures (arms, head, arc, pens; `static/textures/harppi/`),
    aligned on the measured dot points (kept as constants, the dots since removed from the head);
    the arc bent to the scale's span, the km scale drawn on it (U43).
  - **Ruler** from the steel picture, km scale drawn like the reference (its 1:100 000 lower scale
    left out); ends past the measuring length, grabbable; now opaque, the C4 see-through look gone
    (U44). **Toolbox** from the user's picture as a 9-slice border image (U44).
  - **Pens** in the toolbox and at the pointer are the pen pictures (U44, U45); the **pan tool**
    is a four-way arrow, box and pointer (U46). Eraser keeps its drawn look (no picture yet).

  **Review, Performance, Security, DoD:** not run, by the user's lightweight-workflow direction;
  merged on the user's word (*"merge"*). Checks: `node --test` 236/236 on the merged tree.

  **Live:** headless renders. **Live-accepted 2026-12-10** in a real browser (user: *"user test on browser PASS"*, after the textured tools stage merged; read as covering every RC-3 stage on `main` since the previous acceptance).

  **Second-order effect on what follows:** an opaque ruler hides the chart under it -- if that
  gets in the way in flight, a translucency setting is the cheap fix.

  ## Mouse buttons stage — DONE 2026-12-10, merged to main as `558917a3`

  Built on `feature/rc3-right-drag` in the lightweight map-tool workflow. Spec: `plan.md` U47-U48.

  - **Right button = Shift + left** (U47, U48): on a tool, a Shift press/drag (ruler and rose turn,
    harppi pen arm/tip turn and scale); on the map with a pen, the eraser (click or drag).
  - **Middle click selects the hand** (U48), replacing U25's right-click; the browser's context
    menu and middle-button autoscroll are suppressed on the chart.

  **Review, Performance, Security, DoD:** not run, by the user's lightweight-workflow direction;
  merged on the user's word (*"merge"*). Checks: `node --test` 236/236 on the merged tree.

  **Live:** headless stub (right-click and right-drag store eraser strokes). **Live-accepted
  2026-12-10** in a real browser (user: *"tested in browser and PASS."*).

  **Second-order effect on what follows:** none expected.

  ## Map buttons removed — DONE 2026-12-10, merged to main as `6e36ed1b`

  `feature/rc3-no-osd-buttons`, lightweight workflow. U49 (`toolbox-spec.md`): OpenSeadragon's
  zoom/home/full-page buttons off (*"remove these buttons from the map top-left corner"*); wheel,
  pinch and drag unchanged. Checks: `node --test` 236/236; headless page render shows no buttons.
  **Live:** `#needs-flight` on `main`.

  ## MGRS grid overlay — DONE 2026-12-10, merged to main as `de7bdc13`

  `feature/rc3-mgrs-overlay`, lightweight workflow. `toolbox-spec.md` U50, U51: a 100 km square
  with black 10 km lines labelled 00..90 (`grid.js`), always 100 km, grabbed only on its lines,
  dragged to move, Shift-/right-drag turns it about the corner opposite the press; its picture
  sits below the rose. Checks: `node --test` 243/243; headless renders of the grid and toolbox.
  **Live:** `#needs-flight` on `main`. Note from use: MGRS squares at a UTM zone edge (Syria 36°E)
  are narrower than 100 km and the grids meet at ~2-3° -- the overlay is a full square, read it
  only up to the zone line.

  ## Grid overlay frame, labels and ticks — DONE 2026-12-11, merged to main as `a324dd11`

  `feature/rc3-grid-labels`, lightweight workflow. `toolbox-spec.md` U52-U55: labels on all four
  sides, 2.5 km tall on the map; a 5 km amber celluloid frame (no wear pattern) carries them and
  is the only part that grabs, so drawing over the square is free; edge ticks every 1 km, long
  every 5 km. Checks: `node --test` 243/243; headless renders. **Live:** `#needs-flight` on `main`.

  ## Chart and top bar from the URL — DONE 2026-12-11, merged to main as `251daa1b`

  `feature/rc3-url-params`, lightweight workflow. `toolbox-spec.md` U56: `?terrain=<name>&tier=<tier>`
  opens that chart (case-insensitive, unknown names fall back to the default); `?toolbar=0` hides
  the top bar. Checks: `node --test` 243/243, `test_server.py` 13/13, headless page loads against a
  live server (Syria 64m without the bar, Kola). **Live:** `#needs-flight` on `main`.

  ## Snail grid overlay — DONE 2026-12-11, merged to main as `78fa2827`

  `feature/rc3-snail-grid`, lightweight workflow. `toolbox-spec.md` U57-U59: the MGRS grid tool's
  100 km square split into 3x3 major (thick) and 9x9 sub-squares (thin), red guidelines, black
  edge, no labels, no edge ticks; a variant of `grid.js`, below the MGRS grid in the toolbox.
  Checks: `node --test` 243/243; headless renders. **Live:** `#needs-flight` on `main`.

  ## Two-finger touch, harppi scale arc and head — DONE 2026-12-12, merged to main as `339e2dd9`

  `feature/rc3-touch-rotate`, lightweight workflow. `toolbox-spec.md` U60-U61:
  - a second finger on the tool being dragged turns and moves it, with both press points
    following the fingers;
  - harppi: one finger on each arm sets the spread (H3); a right drag or touch drag on the scale
    arc sets the spread; the head moves the harppi.

  Checks: `node --test` 254/254; headless-Chrome synthetic touch and mouse checks.
  **Live:** `#needs-flight` on `main` (a real touch screen).

  ## Open questions for plan time

  1. Which instruments come first: a ruler, a protractor, a compass rose, or a single combined
     tool? Which one answers "how far and which way" fastest?
  2. ~~Which north do bearings use?~~ Settled 2026-12-08: aligning to north is out of scope (above).
  3. Can one 32m scale constant serve every terrain, or does each need its own check? Syria,
     Afghanistan and Kola all have 32m tiers, and Caucasus has a 0.5M folder holding 32m tiles.
