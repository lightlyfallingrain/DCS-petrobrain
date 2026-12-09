# DoD Check — RC-3 eraser stage

Video game add-on context: an eraser for the marker drawing layer over DCS World's RasterCharts
in the (LAN-only, browser) raster chart viewer. Nothing here touches real hardware.

**Verdict scoped to:** `feature/rc3-eraser` tip `1c1d8f09`, base `main` `10ccd5a7`. This is a
statement about that one commit; if the branch moves before merge, re-check.

Light DoD per the user's own instruction (`eraser-spec.md` "Approval": *"approved. light review
and merge"*), following the same light pass already used for the ruler/harppi/rose stages on this
plan.

## Acceptance boundary — what this stage's fixtures cannot reach

The `node --test` suite (213/213, pure-core only for `drawing.js`'s eraser logic: layer
isolation, width validation, round-trip through storage, key config) cannot exercise: real DOM
canvas compositing (`destination-out` across two canvases, dpr scaling), real pointer/keyboard
events (Shift tracked across `keydown`/`keyup`/pointer events/window blur), or how the dashed
outline actually looks against a real chart at a real zoom. Those were checked manually in
headless Chrome by the Implementer (`implementation.md`, "Eraser stage") and then **live, in the
real browser, by the user** (`eraser-spec.md` "Approval") — which is what makes this pass safe to
close without a separate acceptance card: the live pass already covered exactly the DOM/pointer
surface the fixtures structurally cannot.

## Code Quality

- [x] **Checks for the touched subproject (`raster-chart-viewer`, the only one touched):**
  - `ruff format --check src tests` — pass (19 files already formatted; no Python changed)
  - `ruff check src tests` — pass
  - `cd raster-chart-viewer && mypy src` — pass (`Success: no issues found in 9 source files`)
  - `pytest tests -q` — pass, 55 passed, unchanged (no Python file touched by this feature)
  - `.claude/scripts/fast-tests.sh --full raster-chart-viewer` — pass, 55 passed. This subproject
    has no `slow`-marked test, so the full suite and the fast set are identical (confirmed:
    `grep -rn "slow" raster-chart-viewer/tests/*.py` finds no marker use, only an unrelated
    mention of "slower" in a comment). Run via the main checkout's venv, symlinked in
    temporarily at `raster-chart-viewer/.venv` (this worktree has none, gitignored, matching prior
    passes' own recorded finding) and removed again after.
  - `node --check static/drawing.js`, `static/chart-tools.js`, and the extracted inline script of
    `index.html` — all pass.
  - `node --test tests/js/*.test.mjs` — pass, 213/213, matching both `review-eraser.md`'s and
    `implementation.md`'s own recorded count.
  - Tested-tree sha: `1c1d8f09` (the branch tip; no later commit to re-test against).
- [x] No unhandled errors/panics in data paths — `beginStroke`/`parseStore` reject a bad eraser
  width defensively (drop, don't throw), matching this project's existing stroke-parsing posture.
- [x] No debug output left in committed code — `git diff 10ccd5a7...1c1d8f09` on `static/`
  searched for `console.log`/`debugger`/`TODO`/`FIXME`/`XXX` in added lines: none found.
- [x] No leftover debug code or TODO comments introduced by this feature.

## Scope & Correctness

- [x] Implementation matches `eraser-spec.md` E1-E6 exactly — verified by reading the full
  `drawing.js`/`chart-tools.js` diff against each of E1 (destination-out, per-layer composite),
  E2 (layer isolation), E3 (mode + key `0`, hand-mode grab, no snap), E4 (configurable width,
  per-stroke persisted), E5 (dashed hover outline, gone off-chart/out of eraser mode), E6 (Shift
  with a pen = eraser; toolbar/outline track it; stroke keeps its starting kind; ruler snap-band
  carve-out now excludes Shift; harppi still draws with Shift, H20 unchanged).
- [x] No unplanned scope added — the diff is exactly `drawing.js`, one line in `chart-tools.js`
  (the Shift exclusion E6 itself requires), `tools-config.json`, `raster-chart-viewer/CLAUDE.md`,
  and the test file; no other module touched.
- [x] No CLAUDE.md invariants violated — client-side only, no DCS data path touched, no chart
  image or decoded DCS data in the diff; "sane values, always" is upheld by `isSaneEraserWidth`
  (rejects NaN/Infinity, bounds 0.05-20 km) enforced at all three entry points (config parse,
  stroke creation, deserialization) — this is a drawing-layer tool, not aircraft control, so the
  stricter aircraft-limits ranking in that invariant does not apply, but the "only physically
  plausible values" half does and is met.
- [x] All new/modified files staged (see `git status` below).

## Testing

- [x] Core logic covered: `eraserWidthFromConfig`, `beginStroke`'s eraser branch, layer isolation,
  width-validation round-trip through `serializeStore`/`parseStore`, the eraser's key-config entry
  — all exercised by new tests in `drawing.test.mjs`, read in full above.
- [x] Tests are meaningful: each asserts a specific behavioural guarantee (an eraser stroke lands
  only in the active layer; a bad width is dropped, not stored; a pen stroke carries no `widthPx`
  field at all) rather than just not-throwing.
- [x] No existing tests broken — 213/213 pass, including every pre-existing case.

## Documentation

- [x] Reviewer findings addressed — `review-eraser.md`: **APPROVED, no required fixes.** Two
  optional refinements noted (cosmetic outline-vs-drag mismatch while Shift-dragging the harppi's
  arm; a fourth independent copy of `CHART_PX_PER_KM`), both explicitly low-value and not acted
  on — nothing outstanding to address.
- [x] Accepted-plan-decision ledger: `.claude/scripts/accepted-items-ledger.sh plans/rc3-chart-
  measuring` — no output, exit 0. `plan.md` has no "Decisions Requiring User Input" section at
  all (`grep -n -i "decisions requiring user input" plan.md` empty), so the ledger has no `U<n>`
  ids to check — this stage's accepted items are E1-E6 in `eraser-spec.md` itself, in the
  project's established "spec document" shape for a user-driven feature not folded into `plan.md`
  (same shape as `snap-spec.md`, `harppi-spec.md`, `compass-rose-spec.md`). Each of E1-E6 is
  individually traced as built above ("Scope & Correctness").
- [x] Every non-obvious behaviour explained: the `isMarkerActive()`/`effectiveMode()` split (why
  a Shift-drag on the harppi's own arm still draws, not erases) is recorded as reviewer agent
  memory (`project_rc3_eraser_shift_effectivemode_vs_ismarkeractive_split.md`), already staged on
  this branch — read and confirmed accurate against the code.

## Security

- [x] **Security pass explicitly skipped for this stage, on the user's own word**
  (`eraser-spec.md` "Approval": *"skip perf and sec"*) — recorded here as the user's decision,
  not a gap. No `security-review-eraser.md` exists, by design. This is a client-side-only
  drawing-layer change (canvas compositing, a config field, a keyboard mode) with no new
  server-side surface, no new dependency, and no new network/filesystem/process access — the
  same risk profile the Reviewer's own light-review scope (`review-eraser.md`'s header) already
  covered for correctness, which lowers the cost of skipping a separate deep pass here.

## Performance

**Performance pass explicitly skipped for this stage, on the user's own word** (same
`eraser-spec.md` line). Noted for the record: the eraser's one new per-frame cost (composing a
layer with an eraser stroke onto a second offscreen canvas before copying it to the overlay) is
gated behind `hasEraser` — a layer with no eraser stroke draws straight onto the overlay exactly
as before, so the added cost only exists on a layer actually holding an eraser stroke, proportionate
to this project's stated single-user/LAN scale.

## Git status

```
$ git status --porcelain
(clean before this report's own commit)
```

## Verdict

**DoD: PASSED** for `feature/rc3-eraser` at tip `1c1d8f09`.

Live acceptance: **PASSED** — the user live-tested E1-E6 directly and approved
(`eraser-spec.md` "Approval": *"approved. light review and merge"*). No acceptance card needed;
this is a closed live pass, not a pending one.

RC-3's named sequence (harppi look → compass rose → eraser) is now built and live-tested in full.
**RC-3 itself is not done**: three pre-existing `#needs-flight` items (ruler MGRS-grid scale
check, 32m↔64m tier-gating reappear check, harppi touch-gesture Shift-drags) remain untried in
the browser, unrelated to and unchanged by this stage — see `raster-chart-viewer/ROADMAP/RC-3.md`.

**Milestone-completion question:** does this stage's completion change what the next milestone
should be, or invalidate a downstream assumption? No — the eraser needed no new `chart-tools.js`
contract (it lives entirely in `drawing.js`'s mode/Shift handling plus the one-line snap-band
exclusion already in that diff), so nothing about RC-B3 (the later "look" pass) or any other
planned work is affected.
