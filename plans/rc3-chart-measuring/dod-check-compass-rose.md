# DoD Check: compass rose stage (`feature/rc3-compass-rose`)

Video game add-on context: a bearing tool over DCS World's own RasterCharts, in the LAN-only
`raster-chart-viewer`. Nothing here touches real hardware.

Base `main` `9b60f9fa`, **tip `b90bcda9`**. This verdict is scoped to that commit; if the branch
has moved since, re-run before merging. `git diff 9b60f9fa...b90bcda9` assessed.

## Verdict: PASSED

## Scope of the diff

```
.claude/agent-memory/performance-reviewer/project_rc3_rose_fixed_tick_count_cost_shape.md   (new)
.claude/agent-memory/reviewer/project_rc3_rose_implementation_log_gap_third_recurrence.md   (new)
plans/rc3-chart-measuring/compass-rose-spec.md                                              (mod)
plans/rc3-chart-measuring/implementation.md                                                 (mod)
plans/rc3-chart-measuring/performance-review-compass-rose.md                                (new)
plans/rc3-chart-measuring/review-compass-rose.md                                            (new)
plans/rc3-chart-measuring/security-review-compass-rose.md                                   (new)
raster-chart-viewer/CLAUDE.md                                                               (mod)
raster-chart-viewer/static/index.html                                                       (mod)
raster-chart-viewer/static/rose.js                                                          (new)
raster-chart-viewer/static/tools-config.json                                                (mod)
raster-chart-viewer/tests/js/rose.test.mjs                                                  (new)
```

No Python source file touched. No chart image, no DCS-decoded tile, no `.gitignore`d data path
anywhere in the diff.

## Code Quality

- **`node --check raster-chart-viewer/static/rose.js`** — pass.
- **`node --check` on `index.html`'s extracted inline script** — pass.
- **`node --test raster-chart-viewer/tests/js/*.test.mjs`** (glob form) — **206/206 pass**
  (rose's own 10 tests, plus every sibling module's, unaffected).
- **Python side, full suite, run from the main checkout's `.venv`** (this worktree has none —
  confirmed by `ls raster-chart-viewer/.venv/bin/`; used
  `/home/sg/Code/DCS-petrobrain/raster-chart-viewer/.venv` by absolute path, `.venv/bin/python -m
  <tool>`, `mypy` run from inside `raster-chart-viewer/`):
  - `ruff format --check raster-chart-viewer/src raster-chart-viewer/tests` — 19 files already
    formatted.
  - `ruff check raster-chart-viewer/src raster-chart-viewer/tests` — all checks passed.
  - `mypy src` (cwd `raster-chart-viewer/`) — Success: no issues found in 9 source files.
  - `pytest raster-chart-viewer/tests -q` — **55/55 passed** (no `slow`-marked test in this
    subproject, so fast and full are identical — `--full` would run the same 55).
  - None of this is new code from this stage; run to confirm no regression, per the rule that a
    change touching a subproject re-runs that subproject's own commands.
- No `console.log`/`console.debug`, `TODO`, `FIXME`, or `XXX` anywhere in the diff's touched
  static files (grepped directly, not from memory).
- No unhandled error/panic path in `rose.js`: `draw()` bails before any canvas call on a
  non-finite/`<= 0` scale; `hitTestRose`/`shiftRotateStart`/`shiftRotate` reject non-finite
  points/angles and a press on the exact centre rather than propagating a NaN — matches
  "sane values, always" and the Reviewer's own trace of the same paths.

## Scope & Correctness

- **Matches the plan.** `compass-rose-spec.md` R2–R5 traced by Reviewer against the diff
  function-by-function (radius-from-config scaling, plain-drag-moves/Shift-drag-rotates-about-
  centre-no-jump, the mock's look, whole-disc-grabs-pen-or-not) and independently spot-checked
  here against `rose.js` and `rose.test.mjs` directly — all four match.
- **No unplanned scope.** The only change outside `rose.js`/its test/`tools-config.json`/
  `index.html` wiring is the named-constant refinement (`CHART_PX_PER_KM` now built from
  `CHART_M_PER_PX` the way `ruler.js`/`harppi.js` already do) and the two documentation fixes
  below — both review-requested, neither new behaviour.
- **No CLAUDE.md invariant violated.** Single-player, LAN-only scope untouched; no server-side
  surface changed (confirmed by Security: `git diff ... raster-chart-viewer/src` is empty); no
  dependency added.
- **All new files staged** — confirmed via `git status --short` (clean; nothing outside the
  committed tip).
- **Required Fixes from `review-compass-rose.md` confirmed landed in `b90bcda9`:**
  - `plans/rc3-chart-measuring/implementation.md` now has a "Compass rose stage" entry (verified
    by reading the file's tail — present, describing R2–R5, files changed, test count).
  - `raster-chart-viewer/CLAUDE.md`'s Testing/Structure sections now list `rose.js`/
    `rose.test.mjs` alongside the sibling tool modules (grep-confirmed, lines 102/120-126/
    186-196).
  - Optional refinement (named `CHART_PX_PER_KM`/`CHART_M_PER_PX` constants instead of the bare
    `1000 / 32` literal) also landed — grep-confirmed in `rose.js` lines 26-29, matching
    `ruler.js`/`harppi.js`'s own shape.

## Testing

- `rose.test.mjs`'s 10 tests cover: config parsing with bounds/fallback (`roseSpecFromConfig`),
  the restored-radius sessionStorage round-trip (`NaN`/huge/negative/undefined all rejected, a
  sane value kept), the 1°/5°/10° tick split (36/36/288), and the Shift-drag no-jump-at-press +
  angle-follows-pointer-about-fixed-centre behaviour (including the 360° wrap) — the one piece of
  genuinely new interaction logic this stage adds. Meaningful, not decorative: they assert the
  actual geometry (counts, angles, fallback values), not just that a function returns without
  throwing.
- No existing test broken — 206/206 Node, 55/55 pytest, both clean runs above.
- **Ledger check:** `accepted-items-ledger.sh plans/rc3-chart-measuring` prints nothing — this
  plan carries no "Decisions Requiring User Input" heading (Reviewer's own confirmed finding,
  `.claude/agent-memory/reviewer/rc3-chart-measuring-no-ledger-section.md`), so there is no U<n>
  ledger to account for on this plan. R2–R5 are tracked as spec items in
  `compass-rose-spec.md` directly, and all four were traced against the diff above and by
  Reviewer — no accepted decision found unbuilt.

## Documentation

- Reviewer findings addressed: both Required Fixes and the one Optional Refinement confirmed
  landed (above).
- **Recurring pattern, now a third occurrence:** this exact documentation-currency gap
  (`implementation.md` not extended, `CLAUDE.md`'s module listing not extended) has now recurred
  three times on this same plan — ruler, then harppi, then the rose — each caught and backfilled
  by Reviewer as a Required Fix. Added `.claude/agent-memory/dod/
  project_rc3_doc_currency_gap_recurring_at_reviewer_not_structural.md` and a bullet in
  `notes/planning-and-process-lessons.md` naming it as a process signal: catching it after the
  fact has now been shown three times not to prevent the next occurrence, and the next RC-3 stage
  (the eraser) should be checked for the same gap at DoD even if Reviewer's own pass doesn't flag
  it. This is process debt, not code debt — a candidate for an earlier structural check (folding
  the doc update into the same commit as the behaviour, or a mechanical gate scoped to this
  plan's file pair) rather than a fifth required-fix line.
- Non-obvious behaviour (`shiftRotateStart`/`shiftRotate`'s no-jump mechanism, the fixed
  360-tick/36-label draw being bounded rather than config-scalable) is explained in
  `review-compass-rose.md` and `performance-review-compass-rose.md`; no separate `notes/` entry
  needed beyond the process-signal one above, per the "skip what's already documented" rule.

## Security

`plans/rc3-chart-measuring/security-review-compass-rose.md` exists: **APPROVED**, no findings, no
required fixes. No server-side surface touched; every new config-parsed float and every restored
`sessionStorage` radius is finite/range-checked with a fallback before use.

## Performance

`plans/rc3-chart-measuring/performance-review-compass-rose.md`: **APPROVED — MONITOR**. One
finding (the rose's fixed 360-tick/36-label per-instance draw), assessed as bounded and
non-scalable — narrower than the already-accepted ruler/harppi tick-list cost class, since
nothing in `tools-config.json`'s `roses` entry can grow the tick or label count. No NOW items.

## Acceptance boundary — what this feature's fixtures structurally cannot reach

`rose.test.mjs` (Node's built-in test runner, pure functions only — no DOM, no canvas, no real
pointer events) can and does verify: the config-parsing fallback arithmetic, the tick-count
split, and the Shift-drag angle math in isolation. It **cannot** verify, and never claims to:

- **That the mock's visual look (R4 — tinted plastic, engraving colour, cross) actually reads
  that way on a real screen.** "Looks right" is an eyeball judgement; the fixture only checks the
  numeric tick/label counts and colour string constants, not rendered pixels.
- **That a real mouse/touch Shift-drag in the browser feels like "no jump, angle follows the
  pointer."** The test calls `shiftRotateStart`/`shiftRotate` directly with synthetic point
  objects — it proves the algebra is correct, not that `chart-tools.js`'s real `pointermove`
  dispatch delivers those points at a rate and precision that feels right while dragging.
- **Multi-instance interaction** (several roses, a ruler and a harppi all out at once, one
  dragged near another) — no fixture constructs that scene; only a live browser session with
  several tool buttons pressed does.
- **OpenSeadragon's own pan/zoom pipeline** feeding `screenPxPerChartPx()` real values during an
  actual zoom gesture, as opposed to the fixed test-harness scale factors used in `rose.test.mjs`.

This is why the "F10 vocabulary / Scan-wrong-subsystem" class of gap (code doing exactly what it
says, against the wrong real target, or an output correct as text but wrong as something a human
sees) cannot be ruled out by this test suite alone — it is why this feature needed, and got, a
live pass.

## Live acceptance

**Already done, not pending.** The user live-tested `feature/rc3-compass-rose` (R2–R5) directly in
the browser and approved it: *"review + merge"* (`compass-rose-spec.md`, "Approval"). No test
card is needed — this crosses exactly the boundary named above (real rendering, real pointer
drags, real multi-tool scene), and it already happened. Three earlier rounds inside this same
stage (the rotation re-settling R1→R3, the drawing-through-the-disc question R5) were each put to
the user and settled before the build that shipped, not left open.

## Milestone-completion question

Does this stage's completion change what RC-3's next milestone should be, or invalidate a
downstream assumption? **No.** The eraser (named next, user's own order) needs no new
`chart-tools.js` contract the rose didn't already use (plain drag + optional Shift-drag, no
handle zones); it is likely to need its own interaction shape (removing ink rather than moving an
instrument), which is a planning question for that stage, not something this stage's completion
changes or forecloses. The ruler's/harppi's unrelated `#needs-flight` items (MGRS-grid scale
check, tier-gating reappear check, harppi touch Shift-drags) remain open and unchanged by this
stage.

## Reviewer confidence

Full read, stated explicitly in `review-compass-rose.md`: all five changed files read in full,
R2–R5 traced by hand against the diff, tests run directly (not just read). Not a spot-check.

## Knowledge harvest

- `notes/browser-input-quirks.md` already has the one durable insight from this plan's recent
  work (the Vimium-intercepts-digit-keys lesson, from the harppi-look stage) — nothing new from
  the rose stage duplicates or supersedes it.
- Added one new bullet to `notes/planning-and-process-lessons.md`: the implementation.md/
  CLAUDE.md documentation-currency gap recurring a third time on this plan, as a process signal.
- Added `.claude/agent-memory/dod/
  project_rc3_doc_currency_gap_recurring_at_reviewer_not_structural.md` — this DoD role's own
  pattern memory for the same recurrence, naming the escalation condition (a fourth occurrence
  should go to the user as a structural-fix question, not another required-fix line) and flagging
  the next RC-3 stage (the eraser) for an explicit DoD-time check of this exact gap regardless of
  what Reviewer's own pass finds.
- No other notes-harvest candidate from `implementation.md`'s "Notable Discoveries" section was
  new — the section the harvest script matched is the ruler stage's own (the only "### Notable
  Discoveries" heading in the file), already stale background from an earlier stage, not rose-
  stage output; its one open question (whether a disc hit-area would need CSS `clip-path`/
  `border-radius` DOM clipping) turned out moot once the rose used canvas-drawn, programmatically
  hit-tested geometry (`hitTestRose`) rather than a DOM-hit-tested element at all — not worth a
  separate notes entry, since it's a closed non-issue rather than a transferable lesson.

## Roadmap

- `raster-chart-viewer/ROADMAP/RC-3.md` — added a "Compass rose stage — DONE (merge pending)"
  entry (full account: what was built, review/performance/security verdicts, the recurring-gap
  note, live-acceptance results, second-order effect, checks run at this tip). RC-3 stays
  `#status/in-progress`; next is the eraser, per the user's own order.
- Root `ROADMAP.md`'s Raster Chart Viewer row updated to the fixed one-line shape, naming the
  compass rose stage and "merge pending," and carrying the unchanged `#needs-flight` items
  forward (ruler MGRS-grid scale check / tier-gating reappear check; harppi touch Shift-drags).

## Unblock-condition check

No new deferral or `#needs-flight` item was introduced by this stage — R2–R5 were all fully
live-tested and approved before this DoD pass, not deferred. The pre-existing `#needs-flight`
items on `RC-3.md` (ruler scale check, tier-gating reappear check, harppi touch Shift-drags) are
unrelated to the rose and unchanged by it; nothing on this entry names a command this stage's work
would clear, so there is no unblock condition to execute here.
