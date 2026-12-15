PASSED

# Definition of Done — RC-4 (HQ chart layers, Syria 32m chart alignment)

DCS World video game add-on context: `raster-chart-viewer` is a LAN-only browser viewer of the
game's own RasterCharts pictures; nothing checked here touches real hardware.

**Scope checked:** `feature/hq-chart-layers` against `origin/main` (`22fe38b7`). Tip tested:
**`03b747f1db027dbbf7f47288f01277a55a272be6`** — this verdict is scoped to that commit; if the
branch moves, re-run. (My own worktree had been left on an unrelated, already-merged branch at
session start — `git rev-parse HEAD` returned `22fe38b7`, not the expected tip. `22fe38b7` is a
strict ancestor of `03b747f1...` with a clean tree, so per the dispatch instructions I fast-forwarded:
`git merge --ff-only 03b747f1db027dbbf7f47288f01277a55a272be6`.)

Subprojects the diff touches (by `git diff --name-only origin/main...HEAD`, not from memory):
**raster-chart-viewer** (full code change), **world-model** (one new `tools/` probe script +
research note — `tools/` is explicitly "not part of the pipeline" per `world-model/CLAUDE.md`, so
no src/tests change), **mission-interpreter** (docs/roadmap only — `MI-B10.md`, correctly deferred).
`dcs-coords/` is **not** in this diff — it and world-model's migration onto it already shipped in
an earlier merge to `main` (`git log origin/main -- dcs-coords` shows those commits already there).

## Code Quality

| Check | Command | Result |
|---|---|---|
| raster-chart-viewer format | `ruff format --check src tests tools` | 40 files already formatted |
| raster-chart-viewer lint | `ruff check src tests tools` | All checks passed |
| raster-chart-viewer types | `cd raster-chart-viewer && .venv/bin/mypy src` | Success, 14 source files |
| raster-chart-viewer tools types | `MYPYPATH=src:tools:../dcs-coords/src` fitvenv `mypy --strict tools/graticule.py tools/chartlines.py tools/fit_chart.py tests/test_graticule.py` | Success, 4 source files |
| raster-chart-viewer full tests | `raster-chart-viewer/.venv/bin/python -m pytest tests -q` | **395 passed, 2 skipped** |
| raster-chart-viewer JS tests | `node --test tests/js/*.test.mjs` | **325 passed, 0 failed** |
| raster-chart-viewer JS syntax | `node --check static/{drawing,hq-sheets,calibration}.js` | clean |
| world-model format | `ruff format --check src tests` | 122 files already formatted |
| world-model lint | `ruff check src tests` | All checks passed |
| world-model types | `cd world-model && .venv/bin/mypy src` | Success, 72 source files |
| world-model full tests | `world-model/.venv/bin/python -m pytest tests -q` | **623 passed, 3 skipped** |
| mission-interpreter | docs/roadmap only, no `.py` touched | code checks skipped per the commit-gate's own docs-only rule |

**Environment notes, not failures:**
- `raster-chart-viewer/.venv` and `world-model/.venv` both lack `pytest-xdist` — ran the full
  suites serially instead of parallel; this is an environment gap, not a code defect.
- The canonical `raster-chart-viewer/.venv` lacks the optional `fit` extra (`pyproj`); 2 tests
  (`test_fit_chart_watch.py`, part of `test_projection_fit.py`) skip by documented design
  (`pytest.importorskip`) when it's absent — this is the subproject's own stated convention
  (runtime venv has no reason to carry the offline tool's dependency), not a gap. Confirmed these
  2 tests actually pass when the extra is present: ran them against the scratch `fitvenv` (which
  has `pyproj`) with `dcs-coords/src` on `PYTHONPATH` — **13 passed**. (A first attempt ran the
  *whole* suite under `fitvenv` and got 3 unrelated failures from that venv's own pytest 9.2.0
  being stricter about nested `pytest.approx()` than the pinned pytest 9.1.1 the subproject
  actually uses — an environment-version artifact of the ad hoc scratch venv, not a code defect;
  the canonical pinned-venv run above is the one that counts, and it's clean.)
- `pip install` into the shared main-checkout venvs was blocked by the sandbox's destructive-action
  classifier; worked around by using the pre-existing scratch `fitvenv` for the pyproj-dependent
  spot-check above instead of installing the extra in place.

No unhandled errors/panics in data paths: scanned the diff's `except` clauses in `src/` — every
one names specific exception types (`OSError`, `ValueError`, `json.JSONDecodeError`,
`CalibrationError`, `SheetError`, etc.), no bare `except:` or blanket `except Exception: pass`.
Two `.catch(function(){})` fire-and-forget network calls in `hq-sheets.js` are documented,
intentional best-effort degradation for a LAN-only desk tool (each has an inline comment: "a LAN
hiccup, try again / the click is lost, tap again"), not silent error suppression.

No debug output in production code paths: the only `print()` calls added are in CLI tools
(`tools/fit_chart.py`, `tools/graticule.py`, `tools/send_test_sheet.py`,
`world-model/tools/export_chart_control_features.py`) — these scripts' whole job is to report to
stdout; `src/`, `static/`'s non-CLI code, and the server have none. No TODO/FIXME/XXX introduced
by this diff in `src`/`static`/`tools`.

## Scope & Correctness

- Matches `plans/hq-chart-layers/plan.md` — the plan's own stages (1-5) and every decision
  U1-U23 trace to committed code or an explicit, user-accepted deferral (ledger detail below).
  U1-U9 (dcs-coords Stage 1) already shipped to `main` in an earlier merge, outside this diff —
  confirmed `world-model/src/coordinates/` is gone and `dcs_coords.mgrs.mgrs_to_wgs84` +
  world-model's `/mgrs_to_position` route (the thing `handoff.md`'s stale port-MI-9-forward item
  flagged) both exist and are tested.
- No unplanned scope: Reviewer's own `review-batch-2-fixes.md` and `review-graticule-reader-2.md`
  passes already confirmed scope against the diffs they covered; this pass's own public-repo scan
  (below) found nothing outside what the plan/roadmap entries describe.
- Invariants: "Sane values, always" — not aircraft-control code (a desk chart tool), but the
  general invariant holds and this batch *strengthens* it: `ChartFit.px_to_xz` now refuses a
  polynomial-inverse result that doesn't map forward to where it came from (U20 correction 6's own
  fix for a ~1-in-200 "lands 1000 km away" fault), and every numeric field at every API boundary
  rejects NaN/Infinity (confirmed by Security's deep analysis, `security-batch-2.md`). Module
  independence: the runtime (`server.py`/`sheets.py`/`chartfit.py`/`__main__.py`) still imports
  nothing from another subproject; only the offline `tools/fit_chart.py` imports `dcs_coords`, as
  the plan's U5/architecture states.
- All new files staged: `git status --porcelain` clean at the tip tested; this report's own new
  files staged below.
- **Public-repo data check** (this branch's own explicit requirement): scanned the full diff for
  binary/image files (none — `git diff --numstat` shows no binary markers), IP-address/secret/
  token/password patterns (none, beyond the review docs' own prose and one test fixture string
  "secret draft"), and raw lat/lon coordinate dumps in the new `research/` notes (none — both
  `2026-12-10-chart-fit-recon.md` and `2026-12-14-syria-32m-chart-fit.md` carry only aggregate
  statistics — medians, counts, p90s — consistent with `raster-chart-viewer/CLAUDE.md`'s "never
  commit chart images" rule and Security's own clean finding on this exact point
  (`security-batch-2.md`: "no secret, personal data, LAN address, chart image, or other DCS-derived
  binary data anywhere in the range or the whole branch diff against main"). `fits/`, `state/`,
  `cache/` are gitignored (U12).

## Testing

Core logic is tested: `chartfit_solve.gate_verdict`/`sheet_shifts` (U6/U21 bars), `paper_sheets.fit_cells`/
`EdgeCurve`/`CellModel` (the per-cell Coons-patch fit), `chartlines.py`'s survey/tick/crossing
reading, `sheets.SheetStore`'s full lifecycle (atomic marks, drafts/publish/bin, NaN/Infinity
rejection, oversized body, persistence across restart — `test_server.py`), `hq-sheets.js`'s
merge/parse logic (Node tests) — all exercised by the full suites above, not just unit stubs.
Tests are meaningful: Reviewer's two passes (`review-batch-2-fixes.md`, `review-graticule-reader-2.md`)
confirmed correctness by *direct mutation* (breaking a fix and watching the relevant test go red),
not by reading alone — I did not repeat that exercise here (would be redundant with their report)
but did independently re-run every check they list and got the same results. No existing tests
were broken: full suites pass clean at this tip.

## Documentation

**Reviewer findings addressed**: `review-stage1.md` through `review-stage3-4.md`,
`review-graticule-reader.md`/`-2.md`, `review-batch-2-fixes.md` — every one APPROVED, zero open
Required Fixes at this tip. The Security→Implementer→Reviewer re-entry loop
(`security-batch-2.md` NEEDS FIXES → `[[RC-B11]]` fixed → `review-batch-2-fixes.md` APPROVED) and
the Performance→Implementer→Reviewer loop (`performance-batch-2.md` NEEDS MITIGATION on two NOW
items → both fixed in the same batch → `review-batch-2-fixes.md` APPROVED) both completed per
`AGENTS.md`'s re-entry rule, not shortcut.

**Accepted-items ledger** (`.claude/scripts/accepted-items-ledger.sh plans/hq-chart-layers`,
mechanical floor — it only sees `**U<n>` bullets inside "Decisions Requiring User Input", so it
found U1-U18 and missed U19-U23, which are written as `#### U<n>` sub-headings later in the same
section; checked those by hand below too):

| id | mechanical hit? | built or deferred |
|---|---|---|
| U1 | yes | built — implementation.md's own anticipated-outcome framing |
| U2 | yes | built — `mergeSheets` inserts at layer-stack index 0, `hqSeen` dedupe |
| U3 | **gap flagged** | **built.** "metres only, chart-anchored" = this codebase's existing "chart px" convention (an image-pixel unit that pans/zooms with the chart, contrasted with "screen px" used only for tap-tolerance thresholds) — confirmed `radius_px`/`width_px` are chart-px fields throughout `hq-sheets.js`/`sheets.py`, never CSS/screen pixels |
| U4 | yes | built — bin stops delivery only, per-tab `hqSeen` is never retracted |
| U5 | **gap flagged** | **built**, but outside this diff — `dcs-coords/` exists at repo root with no `ROADMAP/`, shipped in an earlier merge (`git log origin/main -- dcs-coords`) |
| U6 | yes | built then **superseded by U21** for the navaid check specifically (U21's own text: "This replaces U6's 100 m / 200 m for navaids") — U6's shape (median/max/min-points/min-sheets gate) survives as the mechanism, `gate_verdict`, just re-parameterised |
| U12 | yes | built — fits never committed, `<state-dir>/fits/` default, gitignored |
| U13 | yes | built — numpy allowed in the `fit` extra only, confirmed server stays Pillow-only |
| U14 | **gap flagged** | **superseded, not built as stated.** U14's per-*sheet* "good" bar (leave-one-line-out median ≤40 m/max ≤100 m) was overtaken by U20's move from per-sheet affine to per-cell fit (plan's own words: "This replaces Stage 2.4's per-sheet affine as the fitted model") before it was ever gated on. The per-*cell* bar that actually ships (`CELL_GOOD_HELDOUT_MEDIAN_M`/`_P95_M` = 50 m / 150 m, later the max loosened to 95th-percentile under U20 correction 6) is a different, later-accepted number, not U14's |
| U15 | yes | built — navaid gate taps with the prediction hidden, confirmed in `fit_chart.py navaid-gate --push` |
| U16 | **gap flagged** | **built** — `tools/fit_chart.py calibrate --watch` runs exactly the decided WSL-watch-next-to-Windows-server shape |
| U17 | yes | built — fit swap is restart-only, no hot-swap path exists |
| U18 | yes | built — gate accepts ≥10 navaids on ≥4 sheets as the fallback (superseded in practice once U21 lowered the bar enough that the real run cleared 12+ anyway: 19 navaids on 8 sheets) |
| U19 | no (outside mechanical section scan range for this id) | built — `chartfit_solve.sheet_shifts`'s own docstring: *"U19: per sheet, whether its points all miss the same way"*; constants `SHIFT_MIN_POINTS=3`, `SHIFT_MIN_M=500.0`, `SHIFT_MIN_RATIO=0.7` match U19/U21's stated bar exactly |
| U20 (+ corrections 4-6) | no | built — per-cell Coons-patch fit (`paper_sheets.py`), from-the-picture graticule reader (`tools/graticule.py`), the forward-check runtime safety fix, the 95th-percentile `good` bar (`GOOD_MEDIAN_M`/`GOOD_P95_M`, `tools/graticule.py:1060`) |
| U21 | no | built — `GATE_MEDIAN_THRESHOLD_M=1000.0`, `GATE_MAX_THRESHOLD_M=2000.0`, `GATE_MIN_POINTS=12`, `GATE_MIN_SHEETS=4` in `chartfit_solve.py`, byte-for-byte matching the decided bar; `raster-chart-viewer/CLAUDE.md` restates it in prose |
| U22 | no | built — `plans/hq-chart-layers/plan.md`/`RC-4.md` record the desk-only acceptance decision; `grep -n needs-flight raster-chart-viewer/ROADMAP/RC-4.md` finds nothing — no `#needs-flight` tag on this entry (other entries in the directory, e.g. RC-1/RC-3, do carry the tag for their own outstanding live checks; that's unrelated to RC-4) |
| U23 | no | built — `RC-4.md`'s "Desk check passed 2026-12-14" entry quotes the user directly; 33N's known ~1 km miss and the roads are recorded as accepted, not silently dropped |

The two genuine gaps worth a reader's attention are **U6→U21** (the navaid bar was *replaced*, not
just extended — `gate_verdict`'s mechanism is reused but its numbers for navaids are U21's, not
U6's) and **U14→U20** (U14's whole approach, per-sheet statistics, was abandoned before it was ever
actually gated on; the per-cell bar that ships is a new, later, separately-accepted number). Both
are explicit, user-visible decisions in `plan.md`, not silent drift.

**"Execute the unblock condition" check**: RC-B5/B6/B7 (Caucasus/Afghanistan/Kola) are gated on
"starts when RC-4 is merged" — not a command to run now, a merge-trigger the main loop itself
executes next. RC-B10 ("worth doing only if marks turn out to sit visibly wrong in use") and RC-B12
(declined by the user) carry no stated command/probe either — both are judgment-triggered or
declined, not clearable by running something. Nothing here to execute.

**Non-obvious behaviour explained**: `raster-chart-viewer/CLAUDE.md`'s "Chart fit (RC-4, Stage 2)"
section (already part of this diff) documents the full 5-step fit procedure, the U21 gate bar, and
the U20-correction-6 reading method with its own accuracy numbers — this is the `notes/`-equivalent
documentation for a desk tool's calibration workflow, appropriately placed in the subproject's own
CLAUDE.md rather than a project-wide `notes/` topic file, since it's operational procedure for this
one subproject, not a transferable insight.

## Security

`plans/hq-chart-layers/security-batch-2.md` — initial NEEDS FIXES (one blocker, `[[RC-B11]]`, CPU
exhaustion via unindexed piece scan) → fixed same batch → re-reviewed and APPROVED in
`review-batch-2-fixes.md` (the Security-requested fix went through Implementer → Reviewer per
`AGENTS.md`'s re-entry rule, confirmed, not shortcut to DoD directly). No open security findings
at this tip.

## Knowledge harvest

Ran `/notes-harvest hq-chart-layers`. Most candidates were either from unrelated earlier-session
test-environment noise (body-layer `lupa`/`.venv` quirks — not this feature's own finding) or
already captured as `.claude/agent-memory/` entries from this batch's own Architect/Implementer/
Reviewer passes (the `dcs-coords` numpy split, already shipped in an earlier merge outside this
diff). Added **3 new bullets** to `notes/raster-charts-and-registration.md` — genuinely reusable
for RC-B5/B6/B7 (Caucasus, Afghanistan, Kola), which face the identical chart-registration problem:
(1) a single per-sheet affine cannot reach sub-200 m accuracy on these paper charts, a per-cell
model is needed; (2) reading a corner by chord-extrapolation from sparse samples is unreliable,
read the picture directly, seeded from the local fit; (3) navaid/airfield printed positions are not
ground truth for a fit's accuracy claim, DCS places them off their real-world positions by design —
the chart's own graticule is. None were duplicates of existing bullets in that file or elsewhere.

**Recurring-fix pattern check** (`python3 .claude/scripts/memory-search.py <terms>` across roles):
searched for "unbounded collection / missing cap / CPU exhaustion via unindexed scan" and
"chord extrapolation / corner reading" — no prior matches in any role's memory. This looks like
this batch's own first occurrence of both patterns, not (yet) a recurring category worth a
standing process memory. Not flagging a process signal this time.

## Milestone question

**Does finishing RC-4 change what RC-B5 (Caucasus) should do, or an assumption it relies on?**
Yes, and the roadmap entries already carry the answer forward correctly: RC-B5/B6/B7 (filed
2026-12-10, before most of RC-4's own course corrections) each explicitly say *"The acceptance is
Syria's final one, not the one first written here"* — so the per-sheet-affine dead end, the
desk-only acceptance, and the navaid-as-coarse-check standard are already the stated plan for the
next three terrains, not something this report needs to correct. One thing RC-B5/B6/B7 inherit for
free: the `ChartFit.px_to_xz` forward-check safety fix (U20 correction 6) lives in the shared
runtime module, so every future terrain's fit gets that protection automatically, no extra work
needed per terrain.

## Acceptance

**User acceptance already happened** (U22/U23, 2026-12-14) — the desk check is this milestone's
acceptance by the user's own explicit decision (*"I have no real way to test where the circles are
in DCS vs map in flight"*), and it passed (*"latitude 33N has several circles that are about 1km
too far north. All others seem to align well. We can live with that, use as it is."*). Not asking
for it again; no `#needs-flight` tag exists or is owed.

**Acceptance boundary, stated explicitly**: every automated test in this suite runs against
*synthetic* `ChartFit`s, synthetic DDS tiles, and a fake terrain tree — by design
(`raster-chart-viewer/CLAUDE.md` "Testing": "No live DCS, no network, no real `rasterCharts.zip`
anywhere in the test suite"). No fixture here can ever catch a defect that depends on what the real
installed Syria chart picture actually prints — only a human eye comparing the real chart was able
to find the 33N ~1 km drift and the roads' ~350 m offset, and only the user's own desk check did
that. This is precisely why U22/U23 exist as a separate, human step rather than a 396th pytest case,
and it is the reason this report treats the already-completed desk check as the acceptance, not a
substitute for it (not another entry in the 397-case pytest suite above).

## Commit

Tree at this tip was already clean; this DoD pass adds: `plans/hq-chart-layers/dod.md` (this file)
and 3 new bullets in `notes/raster-charts-and-registration.md`. RC-4's roadmap entry
(`raster-chart-viewer/ROADMAP/RC-4.md`) is left `#status/open` / `- [ ]` — not marked done here, per
this role's own instruction; the main loop does that at merge.
