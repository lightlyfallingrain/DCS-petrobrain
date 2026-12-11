# Review: RC-3 harppi stage (drawing compass) + ruler U28-U32

Video game add-on context: a measuring/drawing aid on the DCS World raster chart viewer
(browser-side, single-user LAN page). Nothing here touches real hardware.

Reviewed `main...feature/rc3-harppi` (merge-base `bba6596e`, 18 commits, tip `718cdb29` "record
user approval") against `plans/rc3-chart-measuring/harppi-spec.md` (H1-H16 + the Approval
section) and `plan.md`'s U28-U32, with `implementation.md`'s existing "Harppi stage" entry as
background. The user live-tested and approved this work on 2026-12-09 ("approved. review,
merge."); this review is about correctness, invariants, scope and tests, not re-deciding the
approved behaviour.

The ledger script (`accepted-items-ledger.sh`) does not engage on this plan: `plan.md`'s decisions
live under `## User decisions (2026-12-08)` / inline `**U<n>` bullets scattered under several
headings, not the one heading-string (`Decisions Requiring User Input`) the script matches, so it
printed nothing on either side (not a pass, a non-match). I read the decisions section (U28-U32)
and `harppi-spec.md` (H1-H16) by hand instead; see "Accepted-items check" below.

## What changed

New: `static/harppi.js` (955 lines, the drawing compass), `static/config-comments.js` (JSON
comment stripper, U29), plus their test files. Changed: `chart-tools.js` (gesture dispatch
generalised: `handleDrag`/`handleDragStart` now receive the whole hit-test zone object and a live
`mods` object instead of the ruler's bare end-index; `handleDrag` may return `lengthPx`; new
optional `handleDragStart`/`handleDragEnd` hooks; live Shift-switching between "move" and a tool's
own `shiftDragStart`/`shiftDrag` during a body drag, with grab-offset re-grab on release),
`ruler.js` (+`rotateAboutScaleCorner`/U30, +`shiftRotateStart`/`shiftRotate`/U31, +configurable
`width_km`/`label_size_km`/U28), `drawing.js` (+Cmd/Ctrl-Z undo, +`beginExternalStroke`/
`extendExternalStroke`/`endExternalStroke`/`selectedMarkerColor` for harppi's marker-driven
stroke), `index.html` (harppi wiring, config fetched as text and run through the comment
stripper), `tools-config.json` (+block-comment documentation, +`harppis` list with the new
optional fields), `raster-chart-viewer/CLAUDE.md` (Structure/Testing updated for the new/renamed
modules). No Python file touched.

## Verification performed

- Read the full diff (`git diff main...feature/rc3-harppi`) file by file against harppi-spec.md
  H1-H16 and plan.md U28-U32, tracing the geometry by hand (hinge/marker/needle triangle, the
  scale-corner pivot, the live-Shift state machine) rather than trusting the module comments'
  own account of it.
- Ran the full JS suite from the branch's own worktree (`/home/sg/Code/DCS-petrobrain-rc3-harppi`,
  since this agent's worktree cannot check out a branch already checked out elsewhere):
  `node --test tests/js/*.test.mjs` → **203/203 pass.**
- Ran `node --check` on every touched/new `static/*.js` file: clean.
- Ran the subproject's Python checks (no Python changed, confirming no regression): `ruff format
  --check src tests` (19 files already formatted), `ruff check src tests` (all checks passed),
  `mypy src` (strict, success, 9 files), `pytest tests -q` (55 passed). Run via the main
  checkout's `.venv` by absolute path, since a worktree has no venv of its own (gitignored).
- Checked the H11 "ticks on the marker side only, arc stays full width" claim against the actual
  draw() code: the bow arc itself is drawn once over the full `±apexHalfMaxRad` range; only the
  tick/label loop is restricted to `[-1].forEach` (one sign). Correct, matches spec.
- Checked the U30/U31 pivot-corner geometry (`rotateAboutScaleCorner`, `shiftRotateStart`/
  `shiftRotate`) against `ruler.test.mjs`'s own property-based assertions (pivot corner provably
  unmoved before/after, dragged point provably on the pivot-to-pointer ray) rather than only
  reading the formulas — the tests already do exactly this verification and pass.
- Checked every new float parsed from `tools-config.json` (`width_km`, `label_size_km` x2,
  `arm_length_km`, `bow_radius_km`) is `isFiniteNumber`-gated before use, with a sane range and a
  fallback-to-default-with-console-warning path, matching the project's finite-check standing rule
  and the existing `rulerSpecFromConfig`/`harppiSpecFromConfig` posture.
- Checked for leftover debug code (`TODO`/`FIXME`/`console.log`/`debugger;`) in the touched
  files: none found.
- Confirmed the branch tip's working tree is clean (`git status` on `feature/rc3-harppi`) — every
  file is committed.

## Accepted-items check (read by hand, ledger did not engage)

- **U28** (configurable text/tool sizes) — built: `ruler.js`'s `width_km`/`label_size_km`,
  `harppi.js`'s `label_size_km`/`arm_length_km`/`bow_radius_km`, all validated and defaulted.
- **U29** (config documents itself) — built: `tools-config.json`'s block comment,
  `config-comments.js`'s stripper, wired into `index.html`'s fetch, own test file.
- **U30** (ruler pivots on the scale-side corner) — built: `rotateAboutScaleCorner`, tested
  property-wise for both ends and three angles.
- **U31** (Shift + drag on the ruler body rotates, live-switchable) — built: `shiftRotateStart`/
  `shiftRotate`, wired into `chart-tools.js`'s pointermove dispatch with live `e.shiftKey` reads
  and grab-offset re-grab on release.
- **U32** (Cmd-Z/Ctrl-Z undo) — built: `drawing.js`'s `onKeyDown`, skips while a stroke is open or
  a text field is focused, same `undoLastStroke` the button uses.
- **H1-H14, H16** — built and consistent with the spec text (traced individually: chart-anchoring,
  hinge-sets-spread via along-line position (H9), marker-side-only ticks (H11), configurable bow
  ticks/labels (H12-H14), needle-Shift-drag (H16)).
- **H15** — built, but see Required Fix below: one sub-case deviates from the spec text.
- **H3** (two-finger touch spread) — not built, exactly as the task brief and `harppi.js`'s own
  module comment say; not re-raised here.

**Gap found, not in the behaviour but in the record:** `implementation.md`'s existing "Harppi
stage" section (lines ~891-1044) documents only the first harppi commit (H1-H8, `18aff72f`,
"51 tests... total 170"). None of H9 through H16, nor U28 through U32, appear anywhere in
`implementation.md` — a plain grep for `U28`, `U29`, `U30`, `U31`, `U32`, `H9`...`H16` across the
whole file returns nothing. Eleven further commits landed real, user-requested behaviour changes
(the hinge-axis swap, bow-tick configurability, the two Shift-drag free-adjust modes, the ruler's
pivot-corner and Shift-rotate geometry, the config block comment, Cmd-Z undo) with no corresponding
entry in the project's own decision log. This is exactly the shape the project's own ledger
mechanism exists to catch (root reviewer instructions, "worked example, this role's own miss");
the mechanism didn't fire here only because the heading string didn't match, not because there was
nothing to catch. See Required Fixes.

## Required Fixes

- **`harppi.js` lines 695-736, specifically line 703: a marker-end drag that engages Shift (H15)
  never resumes drawing after Shift is released mid-drag.** `markerDrawActive` is set once at
  `handleDragStart` (line 765) and is set permanently to `false` the first time the Shift branch
  of `handleDrag` runs (line 703); releasing Shift afterward falls into the plain-swing branch
  (lines 710-721), which only calls `extendStroke` when `markerDrawActive` is still true — and it
  never is again for the rest of that gesture. The spec (`harppi-spec.md` H15) says: *"Shift is
  read on every move: releasing it mid-drag returns to the plain swing... While Shift adjusts, the
  pen does not draw, and a stroke already open is ended so no jump line is drawn."* H6 defines
  "the plain swing" on the marker end as swing-and-draw together. As written, "ends drawing while
  Shift is held" is correctly implemented, but "returns to the plain swing" on release is not —
  releasing Shift resumes the swing but not the draw, for the remainder of that one gesture (a
  fresh press/release cycle does restore it, via `handleDragStart` re-reading `isMarkerActive()`).
  Concretely: hold a marker colour, drag the pen end (drawing an arc), tap Shift briefly to
  free-adjust the length, release Shift while still holding the mouse button — the arc stops being
  drawn for the rest of that drag. Fix by re-opening a stroke (a fresh `beginStroke` at the
  marker's current position, not `extendStroke`, since the old one was already closed to avoid the
  jump line) the first move after Shift is released while `isMarkerActive()` still holds, and
  flipping `markerDrawActive` back to `true` at that point. This exact state transition has zero
  test coverage (see note below), which is presumably how it survived the live test — plausible
  the user never tried tap-Shift-then-release while still holding the button down.

- **`plans/rc3-chart-measuring/implementation.md`'s "Harppi stage" entry needs extending (or a new
  dated entry appended) to cover H9-H16 and U28-U32**, not just the first harppi commit (H1-H8).
  As it stands, the project's own build log says nothing about: the hinge-axis swap (H9), bow
  tick/label configurability (H10-H14), either Shift-drag free-adjust mode (H15-H16), the ruler's
  scale-corner pivot and live-Shift rotation (U30-U31), the config file's self-documentation
  (U29), the tool-size settings (U28), or Cmd-Z/Ctrl-Z undo (U32) — eleven commits of real,
  user-requested, user-tested behaviour with no entry. This is docs-only (nothing here changes
  runtime behaviour) but it is the project's standing decision-ledger discipline, and it is what a
  future reviewer or DoD pass would be checking against.

## Optional Refinements

- `chart-tools.js`'s `registerKind` contract-comment (the canonical "this is the interface a kind
  implements" doc, near the bottom of the file) describes `handleDrag(zone, point)` and
  `handleDragStart(zone)` without the `mods` argument both actually receive at the call sites
  (the pointermove/pointerdown handlers' own inline comments do mention it). Harmless today since
  only the harppi reads `mods`, but a future tool author reading only the contract comment would
  miss that the hook exists. Worth a one-line addition for consistency (optional).
- `config-comments.js` and its test file are not mentioned in `raster-chart-viewer/CLAUDE.md`'s
  Structure/Testing sections, unlike every other new/renamed module this branch touches
  (`harppi.js` got a full write-up). Minor completeness gap, not a functional one (optional).

## Verdict

**APPROVED WITH MINOR FIXES.** Both required fixes are small (a few lines in `harppi.js`'s
`handleDrag`/`handleDragStart`, and a documentation addition to `implementation.md`) and neither
blocks the behaviour the user already live-tested and approved — the H15 gap is a narrow sub-case
(tap-Shift-then-release while still holding the marker-end drag) that most sessions will never hit,
and the `implementation.md` gap is a record-keeping miss, not a code defect. The rest of the branch
— the ruler's U28-U32, the harppi's H1-H14/H16, the config-comment stripper, the chart-tools
gesture-dispatch generalisation, Cmd-Z undo — is well-built: sane-values discipline is thorough (
every new parsed float is finite-checked with a range and a fallback; every new geometry function
returns null rather than NaN on degenerate input), the pure cores are tested with real
property-based assertions (not merely decorative), and the two-layer pure-core/DOM-wiring shape
matches the project's own established convention for this subproject (confirmed in
`raster-chart-viewer/CLAUDE.md`'s own "not separately unit-tested" language, which pre-dates this
branch).

## Review Confidence

Full read of every file in the diff (`static/harppi.js` in full, `static/ruler.js`,
`static/chart-tools.js`, `static/drawing.js`, `static/config-comments.js`,
`static/tools-config.json`, `static/index.html`, and both new/changed test files), plus the full
`harppi.test.mjs`/`ruler.test.mjs` test lists read against their own claims. Not independently
re-verified by hand: the canvas `draw()` paint code's exact pixel output (no rendering harness
available to this review, consistent with root `CLAUDE.md`'s "no visual smoke test" note — that
evidence is the live sortie the user already gave). The touch-gesture TBD items (H15/H16/U31) are,
by the spec's own words, not yet decided and are correctly out of scope here.
