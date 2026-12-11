# RC-2 — Definition of Done check

Video game add-on context: this checks a browser drawing layer over DCS World's own RasterCharts
in the raster chart viewer. Nothing here touches real hardware.

**Scoped to tip `62cc2373fd0cefa5fcdb818f0db9fcfecae2153f`** on `feature/rc2-chart-drawing`. This
worktree's branch (`worktree-agent-aa57c794f3a12b959`, previously at `56e23d56`, a strict ancestor,
clean tree) was fast-forwarded to that sha with `git merge --ff-only`, no conflicts. If the branch
moves past this sha before merge, this verdict is stale.

Diff checked: `ca2de19b..62cc2373` (22 files: `static/drawing.js` new, `static/index.html` +39/-0,
`tests/js/drawing.test.mjs` new, plus `CLAUDE.md`, 5 new `ROADMAP/` entries, `plans/rc2-chart-drawing/`
docs, and 6 agent-memory files from implementer/performance-reviewer/reviewer/security).

## Verdict: PASSED

## Code Quality

- **Subprojects touched:** `raster-chart-viewer` only (`git diff --name-only ca2de19b..62cc2373`
  confirms no other subproject's `src`/`tests` changed). Full suite run myself, cwd
  `raster-chart-viewer`, this worktree's own freshly built `.venv` (the main checkout's venv was
  reported incomplete by the implementer; this worktree had none at all, rebuilt per
  `raster-chart-viewer/CLAUDE.md`'s documented reinstall command):
  - `ruff format --check src tests` — pass (19 files already formatted)
  - `ruff check src tests` — pass (all checks passed)
  - `cd raster-chart-viewer && .venv/bin/mypy src` — pass (`Success: no issues found in 9 source
    files`)
  - `.claude/scripts/fast-tests.sh --full raster-chart-viewer` (pytest-xdist, parallel) — pass, **55
    passed** in 3.65s. No Python file was touched by this feature (unchanged-code baseline); the
    full suite still ran, not skipped.
  - `node --check static/drawing.js` — pass
  - `node --check` on the inline script extracted from `index.html` (lines 96–282) — pass
  - `node --test tests/js/*.test.mjs` — pass, **23/23**
  - Tested tree sha: `62cc2373fd0cefa5fcdb818f0db9fcfecae2153f` (matches the merge target; a merge
    whose tree matches this sha can skip its own full run).
- **No unhandled errors/panics in data paths.** `parseStrokes`/`loadStrokes` never throw on
  malformed storage; `saveStrokes` catches quota-exceeded. Confirmed by reading, matches Security's
  independent finding.
- **No debug output, no leftover TODO/FIXME.** `git diff ca2de19b..62cc2373 -- static/drawing.js
  static/index.html | grep -nE '^\+.*(console\.(log|debug|warn)|debugger;|TODO|FIXME|XXX)'` —
  no hits.
- **File sizes:** `drawing.js` 504 lines, `drawing.test.mjs` 165 lines — ordinary.

## Scope & Correctness

- **Matches the plan.** U1–U5 hand-checked directly against `drawing.js` (ledger script output is
  empty because the plan answers decisions inline rather than in the `**Answered` header shape the
  script parses — same gap the reviewer's own agent-memory flagged
  (`feedback_ledger_script_misses_inline_answered_plans.md`); not trusted at face value, re-derived
  independently):
  - **U1** — `ALLOWED_COLORS`/`MARKER_WIDTH_CHART_PX = 16`/`MIN_SCREEN_WIDTH_PX = 1` at
    `drawing.js:18,24,28`; `state.enabled` gated on tier, toolbar disabled when not — grepped and
    confirmed live in the file (`state.enabled`, `onTierOpened`, toolbar `.disabled` wiring).
  - **U2** — `state.spaceHeld` set/cleared by `window` `keydown`/`keyup`, gated through
    `isTypingTarget`; `onDrag` sets `e.preventDefaultAction = true` only mid-stroke with Space not
    held (`drawing.js:349,359,377,384`). Two-finger touch routing away from `canvas-drag` and the
    `gestureSettingsMouse.clickToZoom` mutation are OpenSeadragon-internals claims — not re-verified
    against the vendored source a third time (Reviewer already did this by grep against
    `openseadragon.min.js` and reported exact line matches); accepted on that independent check.
  - **U3** — same constants as above; `screenLineWidth`'s NaN/Infinity/zero/negative-scale
    fallback is unit-tested (`drawing.test.mjs`).
  - **U4** — `storageKey` keyed by `terrainKey` (`drawing.js:209-210`); `loadStrokes`/`parseStrokes`
    defensive on absent/malformed data, unit-tested (9 cases).
  - **U5** — `undoStroke`/`clearStrokes` (`drawing.js:93,100`) wired to toolbar buttons
    (`:441,457`); no eraser anywhere in the diff.
- **No unplanned scope.** Only `static/index.html`, `static/drawing.js`, `tests/js/drawing.test.mjs`,
  and the documented `CLAUDE.md`/`ROADMAP/` updates. No Python/server file touched, consistent with
  the plan's own stated boundary ("The server, cache and tile code are untouched").
- **No CLAUDE.md invariant violated.** Sane-values rule applied client-side
  (`isFiniteNumber`/`isFinitePoint` gate every point from a pointer event or storage before it
  reaches the stroke list, canvas, or JSON) — Reviewer and Security both independently confirmed
  this is exhaustive across every creation path. No multiplayer scope, no DCS-install write, no
  provenance/uncertainty concern (this is a crew reference tool with no Petrovich dependency, per
  `raster-chart-viewer/CLAUDE.md`).
- **All new files staged.** `git status --porcelain` is empty at the checked-out tip — everything
  in the diff is already committed; nothing left unstaged.
- **Alignment roles correctly skipped** — no Petrovich behaviour depends on this (same reasoning as
  RC-1), stated in `plan.md`'s own header.

## Testing

- Core logic (`drawing.js`'s pure, DOM-free layer: stroke creation/colour allow-list, point
  thinning, undo/clear, `screenLineWidth` including the sane-values fallback,
  `serializeStrokes`/`parseStrokes` round-tripping and defensive parsing) is covered by 23
  meaningful cases — each targets a distinct behaviour (not decorative: e.g. separate cases for
  floored vs. normal vs. non-finite-scale `screenLineWidth`, and for a stroke left empty after
  point-filtering being dropped entirely).
- Python suite (55 tests) unaffected — unchanged code, same 55 as the RC-1 baseline.
- No existing test broken.

## Documentation

- **Reviewer findings addressed.** The one required fix (test file's own header naming the broken
  `node --test <dir>/` form instead of the working glob) was applied in `e85bc767` — confirmed by
  reading that commit's diff and the current file header, which now reads `node --test
  raster-chart-viewer/tests/js/*.test.mjs` with the reason noted inline. Both optional refinements
  were left as-is per the Reviewer's own framing (not blockers).
- **Accepted-items ledger:** `.claude/scripts/accepted-items-ledger.sh plans/rc2-chart-drawing`
  produces no output — the plan's `## User decisions (2026-12-08)` section answers U1–U5 inline
  rather than in the `**Answered` shape the script parses, so there is nothing for it to print (not
  a failure of the check; the gap is already documented in the reviewer's own agent-memory). All
  five are accounted for by hand above: **U1 through U5 are all built** (code + unit test), none
  deferred.
- **Non-obvious behaviour explained.** `implementation.md`'s account of OpenSeadragon 4.1.1
  internals (press/release not carrying `preventDefaultAction`, single-pointer `canvas-drag`
  gating, live `gestureSettingsMouse`, `Point`-instance requirement, image-coordinate basis in the
  tile source's declared dimensions) is independently re-derived by the Reviewer against the
  vendored source, not merely asserted — this is the code's own non-obvious-behaviour explanation,
  not a separate `notes/` entry.

## Security

- `plans/rc2-chart-drawing/security-review.md` — **APPROVED**, no required fixes, no new
  dependency, no new LAN surface. Confirmed read.

## Performance

- `plans/rc2-chart-drawing/performance-review.md` — **APPROVED — MONITOR**. Both findings (double
  redraw per frame; no cached-geometry bitmap for finished strokes) filed as
  `raster-chart-viewer/ROADMAP/RC-B4.md`, `#status/open`, not required fixes. The entry's own "when
  to act" clause (user reports lag, or RC-B3's rendering work) names a live-observation trigger, not
  a command — there is nothing to execute mechanically to clear it; it is correctly left open rather
  than falsely marked resolved.

## Milestone-completion question

Does RC-2 change what RC-3 (measuring) should be, or invalidate a downstream assumption?

**No invalidation — a confirmation.** The Reviewer's coordinate-transform finding (OpenSeadragon
"image coordinates" are basis on the tile source's *declared* `width`/`height`, which
`buildTileSource` sets to the padded power-of-two square, so chart pixel and image pixel coincide
at full resolution, and `computeScale()`'s two-point-distance method is rotation/flip-robust) is
exactly the transform RC-3's distance/bearing tool will need against the same tile source. RC-2
does not touch the scale-in-metres or true/grid-north questions RC-3's own `RC-3.md` already flags
as open and unmeasured — those remain RC-3's problem to resolve at its own plan time, unaffected by
this stage.

## Acceptance boundary — what these fixtures cannot reach

The Node unit tests exercise only the DOM-free core (stroke math, storage round-trip). They
structurally cannot catch: whether a real finger on a real tablet draws a stroke that looks right at
30+ fps; whether Space-hold actually feels like "the usual desktop convention" in a real browser;
whether two-finger pan/zoom on touch hardware ever reaches the drag handler in a way the vendored
OpenSeadragon source doesn't show (the Reviewer traced the dispatch logic by reading minified JS, not
by touching a tablet); whether the chosen 16-chart-px marker width looks right at any zoom level on
the actual chart imagery; and whether `sessionStorage` behaves identically across the tablet's actual
browser engine. None of this is a gap in the tests — it is the category of defect only a hand on a
screen can surface, the same class the F10-vocabulary worked example names.

## Live acceptance — PENDING (live)

Cannot be performed from here (needs a real browser, a tablet, and DCS/the chart server running on
the Windows box). Per root `CLAUDE.md`'s auto-merge workflow, this does not block the merge.

**Recorded on `raster-chart-viewer/ROADMAP/RC-2.md`** (kept `[~]`, `#needs-flight`):
- DoD result: PASSED (this report)
- Branch to test after merge: `main`
- What the user must verify: draw in red/blue/black; Space-hold pan and two-finger touch pan/zoom
  (never drawing); mouse wheel zoom; a tap leaves a dot (implementer's own resolution of an open
  design question — flag if unwanted); undo and clear; survives reload and a terrain switch-and-back
  in the same tab, gone in a new tab; tools disabled on 64m; marker width (first cut 16 chart px,
  "width TBD" per the user).

An acceptance card is published separately (test-card skill) rather than only written here, per the
rule that live-acceptance instructions belong where the user can read them at the controls, not
buried in a plan file.
