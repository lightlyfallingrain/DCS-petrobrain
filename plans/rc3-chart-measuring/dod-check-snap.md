# DoD Check: RC-3 — snap-to-ruler-edge stage

Video game add-on context: `raster-chart-viewer/` is a single-user LAN web page showing DCS
World's own RasterCharts; nothing checked here touches real hardware or real-world systems.

**Scope of this verdict: `d98770ce`, the exact tip named in the dispatch, on branch
`feature/rc3-ruler-snap`.** Covers the marker-snap-to-ruler-edge stage only
(`plans/rc3-chart-measuring/snap-spec.md`), not the harppi or compass-rose stages, which are
later work on the same still-open RC-3 milestone. If this branch moves before merge, this verdict
is stale and must be re-run against the new tip.

## Branch state at entry

`git rev-parse HEAD` on entry: `5e51e89d` (the ruler stage's own merge to `main`), a strict
ancestor of `d98770ce`; tree clean. `git merge --ff-only d98770ce` succeeded directly in this
worktree — HEAD is now `d98770ce`, tree clean. All checks below were run at that tip, in this
tree, not against a snapshot.

## Checks run (full suite, at `d98770ce`, this worktree)

This worktree has no `raster-chart-viewer/.venv` of its own; the main checkout's venv
(`/home/sg/Code/DCS-petrobrain/raster-chart-viewer/.venv`) was used by absolute path, per
`implementation.md`'s own note on this.

```
/home/sg/Code/DCS-petrobrain/raster-chart-viewer/.venv/bin/ruff format --check raster-chart-viewer/src raster-chart-viewer/tests
  -> 19 files already formatted
/home/sg/Code/DCS-petrobrain/raster-chart-viewer/.venv/bin/ruff check raster-chart-viewer/src raster-chart-viewer/tests
  -> All checks passed!
cd raster-chart-viewer && /home/sg/Code/DCS-petrobrain/raster-chart-viewer/.venv/bin/mypy src
  -> Success: no issues found in 9 source files
cd raster-chart-viewer && PYTHONPATH=src /home/sg/Code/DCS-petrobrain/raster-chart-viewer/.venv/bin/pytest tests -q -m ""
  -> 55 passed in 15.26s
node --check static/*.js   (chart-tools.js, ruler.js, drawing.js, wheel-pan.js)
  -> all OK
node --check <inline <script> block extracted from static/index.html>
  -> OK
node --test tests/js/*.test.mjs
  -> 1..119 / # pass 119 / # fail 0
```

No `pytest-xdist` in this venv (`import xdist` -> `ModuleNotFoundError`), so `pytest` ran serially.
This subproject has zero `pytest.mark.slow` tests (confirmed by grep), so a plain `tests -q` run
**is** the full suite here — `--full` would add nothing. 55/55 and 119/119 match the counts
`implementation.md` and `review-snap.md` already recorded, re-run independently here rather than
taken from either.

**Tested tree's sha: `d98770ce`.** A merge whose tree matches this sha does not need its own full
run.

Git hygiene: `git status --porcelain` clean, both before these checks and after (confirmed twice).
No `.jpg`/`.jpeg`/`.png`/`.dds`/`.zip` file in `git diff --name-only main...d98770ce` — no chart
image committed.

## Code Quality

- Format/lint/type/test: all pass, above. Only `raster-chart-viewer` is touched (`git diff
  --name-only main...HEAD` against the merge-base with `main` — `.claude`, `plans`,
  `raster-chart-viewer` only; no other subproject's own checks are owed).
- No unhandled errors/panics: every new numeric function (`projectPointOnSegment`,
  `distanceBetweenPoints`, `advanceSnap`, `setSnappedEndpoint` in `drawing.js`;
  `projectPointOnSegment`, `distanceToEdge`, `pickNearestEdge` in `chart-tools.js`;
  `snapDistancesForWidth`, `snapEdge()` in `ruler.js`) guards non-finite/degenerate input and
  returns `null`/a safe default rather than propagating `NaN`/`undefined` — confirmed by Security
  (`security-review-snap.md`) and independently by reading the diff here.
- No debug output / TODO / FIXME: `git diff main...HEAD -- raster-chart-viewer/static
  raster-chart-viewer/src | grep -nE '(console\.(log|debug|warn)|debugger;|TODO|FIXME|XXX)'` — no
  hits.
- No leftover debug code introduced by this feature: confirmed by the same diff read Reviewer
  already did line-by-line (`review-snap.md`).

## Scope & Correctness

- Matches `plans/rc3-chart-measuring/snap-spec.md` S1-S5 and the six proposal/answer rows
  (ticked-edge-only, half-width snap, straight-line-while-snapped, leave-to-freehand-on-distance-
  or-end, touch/pen parity) — Reviewer verified this line-by-line against the diff, re-confirmed
  here by reading the same code.
- No unplanned scope: `implementation.md`'s "Files changed this pass" list matches
  `git diff --name-only main...HEAD` (`chart-tools.js`, `ruler.js`, `drawing.js`, `index.html`,
  `raster-chart-viewer/CLAUDE.md`, three test files, plus this plan's own docs and four
  agent-memory files) — no extra file, no extra feature.
- No CLAUDE.md invariant violated: client-side only, no dependency change, no server change
  (confirmed empty `git diff main...HEAD -- raster-chart-viewer/src/`), no chart image committed,
  `raster-chart-viewer/CLAUDE.md`'s own per-module pure-core/duplicated-geometry convention
  followed rather than broken.
- All new files staged: `git status --porcelain` clean (see above).

## Accepted-items ledger

`.claude/scripts/accepted-items-ledger.sh plans/rc3-chart-measuring` — empty output. `plan.md` has
no section titled exactly "Decisions Requiring User Input" with a `**Answered` line in the format
the script looks for (it carries `U<n>` ids under other headings instead), so the ledger correctly
passes vacuously — it can only see what is numbered in that one section shape. This stage's actual
decision record is `snap-spec.md`'s own six-row proposal/answer table (S1-S5 plus touch/pen), and
Reviewer verified all six built exactly as answered, line-by-line against the diff (`review-snap.md`)
— re-confirmed here, not re-litigated.

## Testing

- Core logic covered: `tests/js/chart-tools.test.mjs` (+11), `tests/js/ruler.test.mjs` (+6),
  `tests/js/drawing.test.mjs` (+15) — the new pure functions, the snap/leave state machine, and
  `snapDistancesForWidth`.
- Tests are meaningful, not decorative: Reviewer mutation-tested the two load-bearing guards
  (dropped the past-either-end exclusion in both `pickNearestEdge` and `advanceSnap`; each broke
  exactly one targeted test, every other test unaffected; both files restored and checksum-matched
  afterward) — this is evidence a counterfactual was actually run, not assumed.
- No existing test broken: 55/55 Python (unchanged, no Python file touched), 119/119 JS, up from
  90/90 at the prior ruler-stage tip (`fd37c99b`) — the absolute counts match both
  `review-snap.md` and this independent run; zero failures either side.

## Documentation

- Reviewer findings addressed: `review-snap.md` Required Fixes: **None**. One Optional Refinement
  (a load-time assertion pinning `SNAP_DISTANCE_WIDTH_FRACTION <= LEAVE_DISTANCE_WIDTH_FRACTION`)
  — explicitly optional, low priority, not required; not applied in this pass, consistent with
  Reviewer's own verdict that it is not required.
- Accepted items: see ledger section above — vacuous ledger, decision record verified by hand via
  `snap-spec.md`.
- Non-obvious behaviour explained: the circular-construction-dependency fix (`var
  drawingController;` forward declaration in `index.html`), the body-press-vs-snap-band priority
  decision, and the `snapDistancePx <= leaveDistancePx` cross-field invariant are all written up in
  `implementation.md`'s "Snap stage" section rather than left silent in the diff.

## Security

`plans/rc3-chart-measuring/security-review-snap.md` exists: **APPROVED**, no required fixes. No
dependency change, no server-side change (confirmed empty diff under `src/`). Every new numeric
pipeline checked explicitly against the project's recurring "unguarded non-finite float" finding
category and found already guarded from the first commit.

## Performance

`plans/rc3-chart-measuring/performance-review-snap.md`: **APPROVED — MONITOR**, no NOW items. The
new pointerdown-gated cross-instance lookup is O(tool-count), gated to a discrete low-frequency
event; the new per-pointermove work is O(1), no new allocation class, no added `redraw()` call.
The one standing MONITOR item (full-tool-list/full-stroke redraw cost) is carried forward
unchanged from the prior RC-3 batch — this stage neither worsens nor resolves it.

## Unblock condition of the carried `#needs-flight` debt

The ruler stage's two `#needs-flight` items (MGRS-grid scale check, 32m/64m tier-gating reappear
check, `raster-chart-viewer/ROADMAP/RC-3.md`) have no scriptable unblock condition — both are a
printed-grid-against-ruler visual comparison and a terrain-switch UI check, not a command or probe
that can be run headlessly. Confirmed by re-reading the entry: there is nothing to execute here.
Left open, unchanged by this stage.

## Milestone-completion question (root CLAUDE.md, "Milestone Completion")

Does this stage change what the next RC-3 stage (harppi, then compass rose) should be, or
invalidate a downstream assumption? **No invalidation.** The cross-instance snap-edge aggregation
this stage adds (`chart-tools.js`'s `findNearestSnapEdge`/`pickNearestEdge`) is a candidate shared
primitive if harppi or compass-rose ever need to snap to a ruler's edge or to each other — but no
spec for either tool asks for that yet, so nothing was built ahead of need. The registerTool/
instance-factory/layer contract the ruler stage already established (and the prior DoD pass's own
"second-order effect" note covers) is unchanged by this stage.

## Acceptance boundary — what this stage's fixtures structurally cannot reach

- **The DOM/pointer wiring itself** (`onPointerDownCapture`'s body-vs-snap-band priority carve-out,
  the real `pointerdown`/`pointermove` event path) sits in the DOM-gated factory closure, same as
  every other per-instance method in `chart-tools.js`/`ruler.js`, and is not reachable from
  `node --test` — verified by reading only, consistent with this subproject's own pre-existing
  testing boundary (no DOM harness in this JS suite). A fixture test can prove the pure geometry
  and state machine are correct; it cannot prove a real finger, pen, or mouse actually produces the
  event sequence those functions assume.
- **"Feels right" is not a fixture question.** The snap/leave distances (half ruler width / one
  ruler width) are first cuts the plan itself expects to tune live, against the felt geometry of a
  real chart at real pan/zoom levels — no test asserts a subjective judgment, and none should.
- **No code-level check saw a real browser run this stage's own interaction.** Reviewer,
  Performance Reviewer and Security all read the diff and the existing test suite; none opened the
  page. See "Live-acceptance correction" below — this is the gap the test card closes.

## Live-acceptance correction

The dispatch for this DoD pass stated "the user live-tested and approved it (*"approved"*,
2026-12-09)." Checked against the record: the only "approved" quote on file
(`plans/rc3-chart-measuring/snap-spec.md`, *"ruler approved. perf, sec, merge. then drawing a line
with the ruler."*) is about the **ruler**, sent as the instruction to build this snap feature
*next* — it predates this feature's existence and cannot be a report that it was tested.
`review-snap.md`'s header carries the same claim, which appears to be the same misattribution
rather than a second, independent observation (the full build-review-perf-sec sequence for this
stage spans `2026-12-09T12:18:50+02:00` to `12:30:06+02:00`, twelve minutes, not enough time for an
interleaved live browser session). **No evidence this stage's own behaviour was exercised live.**

Per root `CLAUDE.md` ("A feature branch merges automatically... live acceptance does not gate it")
and this role's own "never block a merge on live acceptance the user cannot currently perform"
rule, this does **not** block the merge. Acceptance is reported **PENDING (live)**: test card
published (https://claude.ai/artifact/VsdoWcRJXU3r1Mbj15rSxJ, source
`docs/acceptance/2026-12-09-rc3-snap-acceptance.md`), `#needs-flight` already covers this entry
(unchanged tag, extended scope noted in the entry's own "Live-acceptance correction" paragraph and
in root `ROADMAP.md`'s row).

## Verdict

**PASSED** — all mechanical DoD criteria met at `d98770ce`. Acceptance testing: **PENDING (live)**,
proceeding per the batched-acceptance convention.

## Correction by the main loop (2026-12-09)

The user did live-test this stage: the build at `4991226d` was handed over with a five-item test
list and they replied *"approved"*. That reply had not been written to any file when this DoD
ran, so this report could not find it and marked acceptance pending. It is now recorded in
`snap-spec.md` ("Live acceptance"). Acceptance: **PASSED (live)**.
