### Performance Review

Batch: RC-4 Stages 2.1, 2.2, 2.3 (2.1 folded in, no prior pass) · `9ef68ac6^..4b31edd5`

Video game add-on context: this reviews the offline chart-fit tool and viewer server for DCS
World's own RasterCharts picture (Syria 32m); nothing here touches real hardware.

Target: single-user, LAN-only, desk-time calibration tool. No hard real-time budget (that starts
with Petrobrain Runtime). Flag only what the user would feel: frame drops while panning, click
latency, multi-second stalls.

**Measured, not assumed** (live server `http://127.0.0.1:18740`, GET-only, cross-checked against
the scratch state dir): 224 segments / 3,273 total trace points, 8 paper sheets / 858 outline
points, 102 predicted crossings, 53 stored clicks (`clicks_revision` 137 on the live server, i.e.
further sessions since the snapshot — still nowhere near `CLICKS_MAX` 500). Results body 143,699
bytes live (cap is 2 MiB). An unchanged poll (`?since=<current revision>`) returned 189 bytes in
~1 ms; the changed poll returned the full body in ~6 ms, both server-side `time_total` from curl.

### Findings

#### calibration.js `redraw()` on every pan/zoom frame
- **Location:** `static/calibration.js` `redraw()`, wired to `update-viewport`/`resize` only
  (checked: no `animation` handler is also registered, so the RC-2/RC-3 double-fire bug
  (`project_rc2_drawing_redraw_cost_shape` memory) is not reintroduced here).
- **Risk:** every segment trace point and crossing goes through `toScreen()`, which allocates a
  fresh `OpenSeadragon.Point` and a fresh `[x, y]` array per point, per frame while panning or
  zooming — the same shape already reviewed and carried as MONITOR for `drawing.js`'s stroke
  redraw and `chart-tools.js`'s tool redraw (`project_rc2_drawing_redraw_cost_shape`, stress
  ceiling 200 strokes x 300 points = 60,000 points, "plausibly several ms, close to a 16 ms frame
  budget" on that ceiling).
- **Measured against that ceiling:** `segmentStyle(...).visible` already gates the projection,
  not just the draw — with "lines" off (the default), only the 21 seam + 9 unsure segments
  project their traces (the other 194 `not_seam` segments cost nothing until "lines" is toggled
  on), so the default-view cost is roughly 480 trace points + 102 crossings + 8 sheet labels,
  about 590 points. Worst case today (lines on, no sheet fills yet since Stage 2.4 hasn't written
  verdicts) is 3,273 + 102 + 8 ≈ 3,383 points — under 6% of the 60,000-point ceiling already
  judged MONITOR, not NOW, for the sibling redraw paths.
- **Action:** MONITOR. Same shape, same verdict, at a fraction of the already-accepted scale.
  Once Stage 2.4 adds sheet-outline fills (`style.fill` truthy), outline points (858 measured, 8
  sheets; the plan's own estimate is ~20-25 sheets, so outline cost could reach several thousand
  points) join the per-frame projection — still well inside the 60,000-point ceiling at the
  plan's own sheet-count estimate, so no escalation expected, but worth re-checking once Stage
  2.4 actually ships verdicts.
- **Mitigation (not needed now):** the one already on record for the sibling files — bake
  non-changing geometry (here: segment traces, which only change on a results `PUT`, not per
  frame) into an offscreen canvas/path, blit it, and project only what changed. Same shape as
  `project_rc2_drawing_redraw_cost_shape`'s mitigation; apply to all three files together if it's
  ever triggered, not to this one in isolation.

#### `crossingVisual`/`crossingClickFor`: O(crossings x clicks) scan per redraw frame
- **Location:** `static/calibration.js` `crossingClickFor()`, called once per crossing inside
  `redraw()`'s crossing-drawing loop (new in this batch — the sibling files have no analogous
  per-point lookup against a growing list).
- **Risk:** for every crossing, a full linear scan of `state.data.clicks` (never short-circuits
  on a match, since it wants the *latest* one) to find whether that crossing has a placed
  correction. This is the one new "O(a x b), recomputed every frame" shape in this batch, and
  `clicks` is explicitly a growing list across a session.
- **Measured:** 102 crossings x 53 real clicks = 5,406 simple property comparisons per redraw
  frame today; at the hard cap, 102 x 500 = 51,000. Both are trivial for V8 (simple
  number-equality checks, no allocation) — order of microseconds, not milliseconds. The plan's
  own hard stop ("if calibration needs more than 60 clicks, the automation is failing... Stop
  asking") keeps realistic sessions far below even the measured figure, let alone the cap.
- **Action:** MONITOR. Not a credible risk at this scale or the plan's own stated ceiling. If
  `CLICKS_MAX` is ever raised for a reason unrelated to this feature, revisit; a `Map` keyed by
  `lat,lon` built once per poll (not per crossing) would remove the repeated scan cheaply if it
  ever becomes worth doing.

#### `GET /api/v1/calibration/<terrain>/<tier>` — results body up to 2 MiB
- **Location:** `src/raster_chart_viewer/calibration.py` `CalibrationStore.get()`;
  `server.py` `_handle_get_calibration`; polled every 3 s by `calibration.js`, every 2 s by
  `fit_chart.py calibrate --watch`.
- **Risk assessed:** a full 2 MiB (or even the live 144 KB) payload serialized and sent on every
  poll tick regardless of change would be a real multi-second-feel risk on repeat.
- **Measured live:** this does not happen. `since=<current revision>` returns 189 bytes in ~1 ms;
  only a poll whose `since` is stale (or absent, i.e. first load) gets the full body (~6 ms
  server-side to build and serialize 144 KB live). The revision-gated "small body unless changed"
  shape (same pattern as `hq-sheets.js`'s 5 s poll) is already correctly implemented — `get()`
  returns the unmodified `self._results` reference (no re-serialization inside the lock) and only
  `json.dumps`s it once, in `_respond_json`, when something actually changed.
- **Action:** none. Verified correct, not a finding to act on — recorded so a future reviewer
  does not re-derive this from first principles.

#### `CalibrationStore` lock + atomic persist per click
- **Location:** `calibration.py` `add_click`/`delete_click`/`_persist_clicks`, `put_results`.
- **Risk assessed:** holding the store's lock across a synchronous disk write on every click
  could serialize concurrent requests behind disk I/O.
- **Measured/estimated:** the clicks file is small (10,456 bytes at 53 clicks); the results file
  (written only by the tool, only when the click revision it's building from changed, i.e. at
  most once per 2 s tick) is the one that can reach 2 MiB, but `--watch` never resurveys on a
  write — it only rebuilds `build_results` from the already-loaded survey, which is O(edges),
  confirmed cheap (sub-second) by the implementation log. A single-user LAN desk session will not
  see concurrent writers contending for this lock in practice.
- **Action:** none. Within the stated single-user, LAN, no-hard-deadline scope.

#### `fit_chart.py calibrate --watch` — 2 s poll
- **Location:** `tools/fit_chart.py` `_calibrate_watch_loop`.
- **Risk assessed:** re-running the line localiser (the ~23 s Pillow-only pass over 3,257
  segments, per the implementation log's own measurement) on every 2 s tick would make a click
  take tens of seconds to answer.
- **Confirmed by reading the loop:** it surveys once at startup (or loads the on-disk cache keyed
  by chart fingerprint + seed hash + `SURVEY_VERSION`), then every tick does a cheap `GET`, skips
  entirely if `clicks_revision` is unchanged, and otherwise only re-derives seam overrides and
  calls `build_results` against the one in-memory survey — no re-localisation. This is already
  the precompute-once/cache-and-reuse shape the role looks for; nothing to add.
- **Action:** none.

#### `chartlines` localiser and survey cache load
- **Location:** `tools/chartlines.py` `survey_graticule`; `fit_chart.py` `load_or_survey`.
- **Risk assessed:** the ~23 s full-mosaic Pillow pass could be mistaken for a hot path.
- **Assessed:** it is explicitly offline-tool, run-once-per-fingerprint work, cached to disk and
  keyed so a chart/seed/version match skips it entirely on every subsequent `--once`/`--watch`
  invocation. This is correct use of precomputation for a pipeline stage with no per-request
  budget (Milestone-5/7-style batch cost, not a Runtime-style poll). No action; U13's choice to
  stay Pillow-only (no numpy) cost about 23 s for the one full pass measured — acceptable at this
  frequency, and not this review's call to revisit (an architecture/dependency choice, not a
  correctness-of-caching one).

#### "Reset dots" — one `DELETE` per anchor click, no bulk route
- **Location:** `static/calibration.js` `resetDots()`.
- **Risk:** item-by-item work where a bulk operation would apply — N individual HTTP round
  trips (fired concurrently via `Promise.all`, not serially) each taking the store lock and
  rewriting the small clicks file, instead of one bulk delete and one write.
- **Assessed:** bounded by the plan's own hard stop (calibration sessions stop asking for clicks
  past 60 total; the live session saw single-digit to dozens of anchor clicks between resets).
  Concurrent (not serial) dispatch means the user doesn't wait N round trips in sequence; each
  round trip is a small (~10 KB) file rewrite on a local LAN server. Not felt as a stall at this
  scale.
- **Action:** LATER. If a future stage raises the realistic click count materially (the plan
  explicitly does not want this), a bulk `DELETE .../clicks?kind=anchor` would be the cheap fix.
  Not worth building against a count the plan itself caps.

### Verdict
APPROVED — MONITOR
