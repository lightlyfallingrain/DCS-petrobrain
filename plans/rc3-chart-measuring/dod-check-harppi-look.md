## DoD: feature/rc3-harppi-look

Verdict scoped to tip `51a5f200`, base `main` `32369444`. Checked out `--detach 51a5f200` in the
DoD worktree; `git diff 32369444...51a5f200` assessed. Context: `raster-chart-viewer` is a
LAN-only browser viewer over DCS World's own RasterCharts (video game add-on), used to measure on
a chart; nothing here touches real hardware, and no Petrovich behaviour depends on it.

### Scope

H17 (compass look), H18 (bow-on-top + red reading index), H19 (no handle circles), H20
(whole-part grab targets, grab-relative drags), H21 (Shift-drag solves spread+bearing so the
grabbed spot stays under the cursor), H22 (pen repaints on colour change), H23 (metal scale
band), H24 (band is grabbable, move-only), and U33 (pen colour keys from `tools-config.json`, the
`<select>`-focus fix, the Vimium finding, the reverted focus-on-press change). One follow-up
commit (`51a5f200`) landed Reviewer's optional refinement (module-overview comments updated to
name H20/H21 instead of the superseded H15). Matches `plans/rc3-chart-measuring/harppi-spec.md`
H17-H24 and `plan.md` U33 exactly — no unplanned scope found in the diff.

### Code Quality — PASS

Diff touches only `raster-chart-viewer/` (static JS, `tools-config.json`, JS tests, plan/review
docs, two `.claude/agent-memory/` files). No Python source or test file in the diff
(`git diff --name-only 32369444...51a5f200 -- 'raster-chart-viewer/src/*' 'raster-chart-viewer/tests/*.py'`
is empty) — Python checks below run anyway, to confirm no regression, per this role's full-suite
rule.

Run from the DoD worktree; this worktree has no `raster-chart-viewer/.venv` (expected — worktrees
don't carry subproject venvs), so the main checkout's venv was used by absolute path, as the task
brief directed:

- `ruff format --check raster-chart-viewer/src raster-chart-viewer/tests` → **19 files already
  formatted**.
- `ruff check raster-chart-viewer/src raster-chart-viewer/tests` → **All checks passed!**
- `cd raster-chart-viewer && .venv/bin/mypy src` (main checkout's venv, run from inside the
  subproject per the CWD-only config-discovery rule) → **Success: no issues found in 9 source
  files**.
- `PYTHONPATH=src pytest tests -q` → **55 passed**. `pytest-xdist` is not installed in this
  venv (`ModuleNotFoundError: No module named 'xdist'`), so this ran serially rather than
  parallel; this subproject has **no `pytest.mark.slow`-marked test**
  (`grep -rc "pytest.mark.slow" tests/*.py` all zero), so this run already *is* the full suite —
  there is no separate `--full` superset to additionally run.
- `node --test raster-chart-viewer/tests/js/*.test.mjs` (glob form, per the subproject's own
  `CLAUDE.md` note that the bare-directory form misses files on this Node version) →
  **196/196 pass**.
- `node --check` on every touched `.js` file (`chart-tools.js`, `drawing.js`, `harppi.js`) and on
  `index.html`'s extracted inline script → all clean.

No debug output: the diff's only new `console.*` call is `console.warn` on an invalid
`tools-config.json` `keys` entry, falling back to the default — the same established
validated-config-with-logged-fallback pattern as every other `tools-config.json` field (Security
confirmed this reading), not leftover debug output. No TODO/FIXME/XXX/`debugger` statement
introduced (`grep` over the diff's added lines, none found). `git status` in the worktree is
clean; `git clean -ndx` shows only cache directories (`.ruff_cache`, `.mypy_cache`,
`.pytest_cache`, `__pycache__`), nothing untracked that should be staged. No chart image or
DCS-decoded data committed — confirmed by diff stat (no image/binary extension) and by the plan's
own statement that the user's reference photo of a school compass was deliberately never
committed; this DoD pass found no trace of it in the diff or the worktree.

### Scope & Correctness — PASS

Matches plan: H17-H24 and U33 traced against the diff and `harppi-spec.md`/`plan.md` directly
(see table below). `accepted-items-ledger.sh plans/rc3-chart-measuring` returns nothing — this
plan has no `U<n>` ledger section under the script's expected heading, a gap Reviewer already
recorded (`.claude/agent-memory/reviewer/project_rc3-chart-measuring-no-ledger-section.md`,
present in this diff) rather than a new one. U33 is read by hand against the diff instead:

| Item | Built as |
|---|---|
| H17 | `drawCompassBody`/`taperedQuad`/`fillMetalBar` (tapered arms, needle point, pen clamp, hinge block, grip) |
| H18 | bow drawn after the arms in `draw()`; red reading-index line on the pen arm's centre line |
| H19 | no circle-drawing code remains in `draw()` |
| H20 | `hitTestHarppiParts`/`handleDrag`/`handleDragStart(zone, mods, point)`, grab-relative via `takeGrab`/`swingFromGrab` |
| H21 | `armSpotLocal`/`armSpotOf`/`solveArmSpotDrag` (coarse scan + bisection), tested both arms |
| H22 | `onModeChange` wired to `chartTools.redraw()` in `index.html` |
| H23 | `bowBandExtent` + radial-gradient band, ticks halved |
| H24 | band zone refuses Shift in `shiftDragStart`; moves the harppi only |
| U33 | `colorKeysFromConfig`/`onKeyDown`/`terrainSelect.blur()`; Vimium note in the config comment; no leftover `hasFocus()` probe |

H20 supersedes H15/H16 — `hitTestHarppi`, `hingeDragSpreadPx`, `snapSpreadKm`, `freeMarkerDrag`,
`freeNeedleDrag`, `swingAngleDeg` are all gone; `grep -n` over `harppi.js` for each found no
remaining definition or caller, confirming Reviewer's own grep finding rather than re-deriving it
independently from scratch.

No CLAUDE.md invariant violated. The "Sane values, always" rule (aircraft-control/Petrovich
action) does not apply — this is a chart-measuring UI tool with no Petrovich behaviour dependency
(`raster-chart-viewer/CLAUDE.md`'s own "What this is": *"No Petrovich behaviour depends on
this"*). All files in the diff are already committed (clean tree); nothing left unstaged.

### Testing — PASS

Core logic (compass-body geometry, hit-test zone priority, `solveArmSpotDrag`'s numeric solve,
colour-key config parsing) is covered: `drawing.test.mjs` (+29 lines) and `harppi.test.mjs`
(rewritten, 264 lines changed) exercise both arms' Shift-drag solve by reconstructing world
position from the solved spread/bearing and checking it lands on the cursor (per Reviewer's own
hand-trace, not merely "a value came back"). 196/196 Node tests pass; no existing test broken (the
rewrite replaced tests for removed functions, not a deletion of coverage — Reviewer's full read
of `harppi.js` confirms no remaining caller of the removed functions). No regression in the 55
Python tests (unaffected by this diff, run anyway).

### Documentation — PASS

Reviewer (`review-harppi-look.md`, APPROVED, no required fixes) — its one optional refinement
(stale pre-H20 module-overview comment in `harppi.js`, and a stale "H15" reference in
`chart-tools.js`) landed in the follow-up commit `51a5f200` before this DoD pass; confirmed by
reading that commit's diff directly (both comments now say H20/H21). Security
(`security-review-harppi-look.md`, APPROVED, no findings). Performance
(`performance-review-harppi-look.md`, APPROVED — MONITOR, no NOW items). Ledger: see Scope &
Correctness above — no `U<n>` section exists to check against; H17-H24/U33 accounted for by hand.
Non-obvious behaviour is explained via `harppi-spec.md`'s own prose (H17-H24, U33 including the
live-debugging trail for the Vimium finding) and the now-corrected module-overview comment in
`harppi.js` itself.

### Security — PASS

`plans/rc3-chart-measuring/security-review-harppi-look.md` exists, verdict APPROVED, no required
fixes, no findings filed.

### Acceptance boundary — what this feature's fixtures structurally cannot reach

Every automated check here is a Node unit test over pure geometry/config-parsing functions, or a
static-analysis pass. None of them render a canvas, receive a real pointer event, or run inside an
actual browser with actual extensions installed. Two classes of defect are therefore outside what
any fixture in this suite could have caught, and both were real in this feature: (1) whether the
compass actually *looks* like the reference photo and *feels* right to grab and drag at real
screen scale — a fixture can assert the geometry is internally consistent, never that it reads
well to a human eye; (2) the Vimium interaction itself — a browser extension intercepting a
keydown before the page's listener runs is invisible to `node --test`, which never loads an
extension, a `<select>` element, or a real `KeyboardEvent` dispatch path. Both were only found by
the user live-testing in an actual browser.

### Live acceptance — ALREADY DONE, not pending

Unlike most DoD passes on this project, live acceptance for this stage happened **before** this
DoD run, not after: the user live-tested `feature/rc3-harppi-look` in the browser (the U33
Vimium/`<select>`-focus debugging trail is itself a live-test transcript) and approved it,
recorded verbatim in `harppi-spec.md` ("Approval of the compass look and click redesign"):

> *"quick review, then merge. Next compass rose. After that eraser."*

Per the "quick review, then merge" instruction, no new acceptance-testing card is published for
this stage — there is nothing further for the user to test that this DoD pass's own live-tested
basis does not already cover, the same reasoning the snap-to-ruler-edge stage's own DoD pass used
(`dod-check-snap.md`: *"The DoD test card ... is therefore not needed for the snap stage."*).

**Outstanding `#needs-flight` items, re-checked this pass (per this role's "run the unblock
condition" rule):**
- The prior harppi stage carried `#needs-flight`: *"the post-approval harppi Shift-release fix
  (`1ed3f9e1`), still untried in the browser"* and *"touch-gesture variants of H15/H16... TBD."*
  Checked directly: `grep -n "freeMarkerDrag\|freeNeedleDrag\|hingeDragSpreadPx\|hitTestHarppi\b"
  raster-chart-viewer/static/harppi.js` returns nothing — the code path that fix and that
  touch-TBD question were about no longer exists (superseded by H20/H21's click redesign). This
  does **not** mean the old item was flown and passed; it means the question is moot. The
  roadmap entry says so explicitly rather than silently dropping the item.
- The new equivalent question carries forward: touch versions of the H20/H21 Shift-drags are
  still TBD by the user — stated directly in `harppi.js`'s own updated module comment ("on touch
  the arms move and swing the harppi but cannot change its spread yet").
- The ruler's two outstanding items (MGRS-grid scale check across ≥100 km of printed grid; the
  32m↔64m tier-gating reappear check) are unrelated to this stage and remain untried, unchanged.

All three are carried as `#needs-flight` on `raster-chart-viewer/ROADMAP/RC-3.md`, batched for
whichever sortie/browser session covers RC-3 next. Branch to fly: `main`, after this merge.

### Milestone-completion question

Does this stage's completion change the next milestone or invalidate a downstream assumption?
**No structural change.** The compass rose and the newly-added eraser (user's own next order)
were already expected to reuse `chart-tools.js`'s generalised `handleDrag(zone, point, mods)`
contract, which this stage did not alter. The one thing worth carrying forward deliberately: the
whole-part/grab-relative click model (H20/H21) just proved out here is the model the compass rose
should reuse, rather than reinventing a handle-circle design for it.

### Knowledge harvest

- `notes/browser-input-quirks.md` created (new topic, added to `notes/notes-index.md`): the
  Vimium-intercepts-digit-keys finding, generalized to "check installed keyboard-extension
  behaviour before re-diagnosing the page's own focus/guard logic" — genuinely non-obvious
  (indistinguishable from inside the page, invisible to any fixture) and plausibly recurring,
  since the compass rose and eraser may add further keyboard shortcuts to this same page.
- No recurring-fix pattern to record: Reviewer's pass had **no required fixes** this batch
  (`review-harppi-look.md`: *"None. No correctness bug or invariant break found."*) — nothing to
  search prior memory against or flag as process debt.
- `review-harppi-look.md`'s own optional refinement (stale module comment) is not a "required
  fix" and was already addressed before this DoD pass; not a pattern, a one-off tidy-up.

### Roadmap

`raster-chart-viewer/ROADMAP/RC-3.md`: added "Harppi look and click redesign stage — DONE (merge
pending)" section (RC-3 stays `#status/in-progress`; not closed — compass rose and eraser
follow). Root `ROADMAP.md`'s Raster Chart Viewer row updated: last-done column, `#needs-flight`
list, and "next" column (compass rose, then an eraser — user's own order, 2026-12-09).

### Verdict: PASSED

Scoped to tip `51a5f200`. If the branch moves past this commit before merge, this verdict no
longer applies and DoD should be re-run.
