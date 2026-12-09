# Review: compass rose (`feature/rc3-compass-rose`)

Video game add-on context: a browser measuring tool over DCS World's own RasterCharts; nothing
here touches real hardware.

Base `9b60f9fa`, tip `73cf9e82` (`git diff 9b60f9fa...73cf9e82`). Scope: `static/rose.js` (new),
`static/index.html` (wiring), `static/tools-config.json` (`roses` section), `tests/js/rose.test.mjs`
(new), `plans/rc3-chart-measuring/compass-rose-spec.md` (decision record). No Python touched.
Quick, correctness/invariant-focused pass per the task brief — no style nits.

`plans/rc3-chart-measuring` has no "Decisions Requiring User Input" heading
(`.claude/agent-memory/reviewer/rc3-chart-measuring-no-ledger-section.md`), so
`accepted-items-ledger.sh` finds nothing here. R2–R5 were checked by hand against
`compass-rose-spec.md` and the diff, one by one (see below), not via the script.

## R2–R5 traced against the code

- **R2 (sized in km, scales with zoom, radius from `tools-config.json`, existing roses keep their
  own radius)**: `roseSpecFromConfig` reads `roses[0].radius_km` (default 10, bounds 0.5–500 km);
  `draw()` computes `R = tool.lengthPx * screenPxPerChartPx()`, so it scales with zoom like the
  ruler/harppi. `restoredRadiusPx` keeps a persisted instance's own `lengthPx` if it is finite and
  within the *global* 0.5–500 km band, independent of whatever the current config says — matches
  "a rose already on the chart keeps its own radius."
- **R3 (plain drag moves, Shift-drag rotates about centre following the pointer, no rim circle)**:
  `hitTestRose` returns only `{zone: "body"}` — no handle zones, so `chart-tools.js` always runs
  the generic "move" gesture for a rose and only its `shiftDragStart`/`shiftDrag` hooks (reused
  from the ruler's U31 mechanism) turn it. `shiftRotateStart` records `offsetRad` so the angle at
  the press point is preserved — no-jump — and `shiftRotate` keeps the centre fixed and re-derives
  the angle from the live pointer vector on every move. Verified by
  `rose.test.mjs`'s "no jump at the press, then the angle follows the pointer about a fixed
  centre" test (also covers the wrap through 360°) and by reading `chart-tools.js`'s dispatch
  (`g.mode === "move"` is the only mode a rose ever gets).
- **R4 (the mock's look)**: tinted fill + darker rim/engraving colours, 1°/5°/10° ticks
  (`ROSE_TICKS`, verified 36/36/288 split in the test), numbers every 10° with N/E/S/W at the
  cardinals (`roseLabel`), a centre cross. Matches the spec text.
- **R5 (whole disc grabs, pen selected or not)**: `rose.js` defines no `snapEdge()`, so it never
  enters the marker-pass-through carve-out in `chart-tools.js`'s `onPointerDownCapture` (that
  carve-out only fires when `findNearestSnapEdge` finds a candidate, and only the ruler currently
  offers one) — a press on the rose's body is a plain `hitTestRose` hit and always grabs it,
  independent of whether a marker/pen is the active tool. Correct for "keep as is."

## Sane values

- Every float parsed from `tools-config.json` (`radius_km`, `label_size_km`) is checked with
  `isFiniteNumber` (`typeof === "number" && isFinite`) at the point it's read, with bounds, and a
  bad value falls the *whole* rose back to the built-in default with a console reason — consistent
  with the project's standing per-float-at-parse rule and with `roseSpecFromConfig`'s own tests
  (`NaN`, strings, out-of-range, missing/empty list all covered).
- `restoredRadiusPx` bounds a value coming out of `sessionStorage` the same way (a tampered or
  stale entry can't produce a million-km or sub-pixel disc) — this is *more* defensive than
  `ruler.js`'s own restore path, which only checks `isFiniteNumber && > 0` with no upper bound; not
  a regression, a genuine improvement, and not required to match the sibling exactly.
- `draw()` bails out before any canvas call if `scale` is non-finite/`<= 0`; `hitTestRose` and
  `shiftRotateStart`/`shiftRotate` all reject non-finite points/angles and a press on/through the
  exact centre (no direction to rotate by) rather than producing a NaN angle or a zero-radius hit
  box. Label/ring geometry degrades by omission (skipped when it would overlap or go negative)
  rather than drawing garbage — checked by hand since this path isn't under `node --test`-covered
  DOM wiring, consistent with the project's own convention for that layer.

## Persistence round-trip

`chart-tools.js` (unchanged by this diff) already finite-checks `center.x/y`/`angleDeg` on every
stored entry before calling a factory, and separately reads `lengthPx` only if finite, passing
`undefined` otherwise; `rose.js`'s factory then runs that through `restoredRadiusPx`. Traced
`serializeTools` → `parseTools` → `factory(initial)` → `restoredRadiusPx` end to end; no gap found
specific to the rose (its shape reuses the exact fields and hooks the ruler's own instances use).

## Known recurring pattern checked (per agent memory) and found again

Two things the diff should have touched and didn't, matching a documentation-currency gap already
flagged twice on this same plan (`.claude/agent-memory/reviewer/project_rc3_direct_commits_skip_docs.md`,
`.../project_rc3_harppi_implementation_log_gap_recurrence.md`):

- `plans/rc3-chart-measuring/implementation.md` has no "Rose stage" section at all — it ends at
  "Harppi stage, live-feedback passes." The rose's four commits (R2–R5) built real,
  user-approved behaviour and are undocumented in the project's own build log.
- `raster-chart-viewer/CLAUDE.md`'s Testing and Structure sections enumerate `drawing.js`,
  `chart-tools.js`, `ruler.js`, `harppi.js`, `config-comments.js`, `wheel-pan.js` and their test
  files by name, but not `rose.js` / `rose.test.mjs` — same gap, smaller file.

Neither is a code defect and neither was asked to be fixed as part of this quick pass, but both are
required record-keeping per this project's own prior review precedent on this exact plan
(`review-harppi.md` treated the equivalent gap as a Required Fix, "a record-keeping miss, not a
code defect").

## Tests / checks run

- `node --check raster-chart-viewer/static/rose.js` — pass.
- `node --test raster-chart-viewer/tests/js/*.test.mjs` — 206/206 pass (rose's own 10 tests plus
  every sibling module's, unaffected).
- No Python changed; no Python checks run.
- No security/performance pass — out of scope for a quick correctness review and not requested.

## Required Fixes

- **Extend `plans/rc3-chart-measuring/implementation.md` with a "Rose stage" entry** covering
  R2–R5, mirroring the existing per-stage entries (what was built, files changed, test count,
  checks run) — the same gap already backfilled once on this plan and flagged as recurring in
  agent memory.
- **Add `rose.js`/`rose.test.mjs` to `raster-chart-viewer/CLAUDE.md`'s Testing and Structure
  sections**, alongside the sibling tool modules already listed there.

## Optional Refinements

- `rose.js` hardcodes `1000 / 32` for `CHART_PX_PER_KM` instead of naming the intermediate
  `CHART_M_PER_PX` constant the way `ruler.js`/`harppi.js` do (both export it). Purely cosmetic —
  the value is identical and commented — not required.

## Verdict

APPROVED WITH MINOR FIXES. The built behaviour matches R2–R5 exactly as settled with the user, the
sane-values discipline is thorough and in places stricter than the sibling modules, the Shift-drag
no-jump behaviour is both implemented correctly and tested, and persistence round-trips cleanly
through the existing shared mechanism. The two required fixes are documentation-only and do not
block the behaviour the user already live-tested and approved.

## Review Confidence

Full read. All five changed files read in full; `compass-rose-spec.md`'s R2–R5 traced by hand
against the diff (no ledger section on this plan, per agent memory); `chart-tools.js` read in the
relevant sections (gesture dispatch, persistence, snap carve-out) to confirm the shared mechanism's
contract, though it was not itself modified by this branch. Tests run directly, not just read.
