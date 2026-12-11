---
name: project_rc4_calibration_overlay_cost_shape
description: RC-4 calibration.js (Stage 2.2/2.3) redraw/hit-test cost, measured live against Syria 32m -- MONITOR, well under the already-accepted 60,000-point ceiling; the revision-gated GET poll (3s page / 2s tool) is confirmed correct, not a finding.
metadata:
  type: project
---

Performance pass, `plans/hq-chart-layers/perf-stage2-1-3.md`, batch 2.1-2.3,
`9ef68ac6^..4b31edd5`. Verdict: APPROVED -- MONITOR.

**Real measured scale** (live server `http://127.0.0.1:18740`, cross-checked against the scratch
state dir, Syria 32m): 224 segments / 3,273 trace points, 8 paper sheets / 858 outline points,
102 predicted crossings, 53 stored clicks (`clicks_revision` 137 live -- further sessions since
the snapshot, still far under `CLICKS_MAX` 500). Results body 143,699 bytes (cap 2 MiB).

**`redraw()` (wired to `update-viewport`/`resize` only -- no `animation` double-fire, checked
against [[project_rc2_drawing_redraw_cost_shape]]).** Same per-point `toScreen()` allocation shape
as `drawing.js`/`chart-tools.js`'s own redraw, already carried as MONITOR there at a 60,000-point
stress ceiling. Here: `segmentStyle(...).visible` gates the *projection*, not just the draw, so
with "lines" off (default) only the 21 seam + 9 unsure of 224 segments project their traces
(~480 points); worst case today (lines on, no Stage-2.4 sheet fills yet) is ~3,383 points -- under
6% of that ceiling. Carry this number forward once Stage 2.4 ships sheet-outline fills (adds up to
~858 points now, more at the plan's own ~20-25-sheet estimate) -- re-check then, no escalation
expected.

**New shape not present in the sibling files: `crossingClickFor` scans the full `clicks` array once
per crossing, every redraw frame** (O(crossings x clicks), never short-circuits since it wants the
latest match). Measured 102 x 53 = 5,406 comparisons/frame today, 102 x 500 = 51,000 at the cap --
both trivial in V8 (no allocation, simple equality). The plan's own hard stop ("more than 60
clicks and the automation is failing") keeps real sessions far below even the measured figure.
MONITOR; a `Map` keyed by `lat,lon` built once per poll (not per crossing) is the cheap fix if
`CLICKS_MAX` is ever raised for an unrelated reason.

**Verified correct, recorded so it isn't re-derived**: the `GET /api/v1/calibration/<t>/<tier>`
revision-gated poll (same shape as `hq-sheets.js`'s 5s poll) does NOT send the full (up to 2 MiB)
results body on every tick. Live-measured: `since=<current revision>` -> 189 bytes, ~1 ms;
`since` stale/absent -> full body, ~6 ms to build+serialize 144 KB. `CalibrationStore.get()`
returns `self._results` by reference inside the lock (no re-serialize there); `_respond_json` does
the one `json.dumps` only when something changed.

**`fit_chart.py calibrate --watch`** (2s poll) confirmed to never resurvey on a click -- it skips
entirely when `clicks_revision` is unchanged, otherwise only re-derives overrides and calls
`build_results` against the one survey loaded at startup (O(edges), sub-second). The ~23s
Pillow-only full-mosaic localiser pass is offline, cached to disk keyed by chart fingerprint +
seed hash + `SURVEY_VERSION`, run once per cache miss -- not a hot path, already the
precompute-and-cache shape this role looks for.

**Minor, LATER, not NOW**: "Reset dots" fires one `DELETE .../clicks/<id>` per anchor click via
`Promise.all` (concurrent, not serial) rather than a bulk route -- bounded by the plan's own
60-click session cap, not felt as a stall at that scale. A bulk `DELETE .../clicks?kind=anchor`
would be the fix if that cap is ever raised.

**Lesson for later raster-chart-viewer canvas-overlay reviews**: when a new overlay file's redraw
cost looks superficially like the already-reviewed `drawing.js`/`chart-tools.js` shape, measure
its *actual* point count against the ceiling already established in
[[project_rc2_drawing_redraw_cost_shape]] before re-deriving the whole argument -- the per-point
`toScreen()` allocation shape is now a known, already-judged pattern in this subproject, and the
useful new question is "where does this file's count sit relative to that ceiling", not whether
the pattern itself is a problem.
