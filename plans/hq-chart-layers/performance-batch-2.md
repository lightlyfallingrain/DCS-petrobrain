### Performance Review

Batch: RC-4 Stages 2.4-2.6 (per-cell Coons/`PolyPiece` fit, navaid gate, U20
graticule-reader rebuild, resume + review fixes) · `4b31edd5..c27900032e4b4d0c5aa9a88f95cb5cbf65a49f31`

Video game add-on context: this reviews the offline chart-fit tool and viewer server for DCS
World's own RasterCharts picture (Syria 32m); nothing here touches real hardware.

Target: single-user, LAN-only, desk-time calibration tool. No hard real-time budget (that starts
with Petrobrain Runtime). Flag only what the user would feel: click latency, multi-second stalls,
a sheet that takes visibly long to appear.

**Measured, not assumed** — against the real candidate fit (136 `PolyPiece` pieces, degree 3/4
forward, degree 3/4/5 inverse; `/home/sg/Code/rc4-calibration-hold-2026-12-12/graticule-reader-2026-12-14/final2/candidate.json`,
loaded with `chartfit.load_fit`), with a fitvenv `python`, `PYTHONPATH=src:tools:../dcs-coords/src`,
in `raster-chart-viewer/`. A can-fail probe (a synthetic 1-piece fit must time measurably cheaper
than the real 136-piece one for the same call) passed before any of the numbers below were taken —
1-piece `xz_to_px` 0.54 us vs 136-piece 17.5 us (32.6x), so the harness is sensitive to piece count,
not a fixed cost that would hide a real difference.

### Findings

#### `ChartFit.split_segment` / `_piece_for_xz`'s linear scan, now over 136 pieces
- **Location:** `src/raster_chart_viewer/chartfit.py` `ChartFit._piece_for_xz` (called by
  `xz_to_px`, `px_to_xz`, `metres_to_px`, and, repeatedly, `split_segment`); consumed by
  `sheets.py` `_parse_mark`'s polyline branch, once per request on `POST /api/v1/sheets/<id>/marks`.
- **Risk:** `_piece_for_xz` is an unindexed linear scan over every one of the fit's pieces (136
  today, one per 1x1 cell/cell-part). `split_segment` calls it up to `_SPLIT_SEGMENT_STEPS + 1`
  = 65 times for its coarse sample, then up to `_SPLIT_SEGMENT_BISECTIONS` = 20 more times per
  seam crossing found — and `_parse_mark` calls `split_segment` once per consecutive point pair in
  a polyline, which the API allows up to `POLYLINE_POINTS_MAX` = 1000 points (999 segments), and
  `SheetStore.add_marks` holds the store's lock for the whole batch.
- **Measured** (real 136-piece fit, on-chart points sampled from inside the fit's own piece
  boxes): `split_segment` costs **2.1-3.2 ms per call** — 2135-3160 us/segment across 2-, 50- and
  200-point test routes. A full 1000-point polyline (the per-mark cap; a sheet
  may hold several, up to `POINTS_PER_SHEET_MAX` = 5000 points total) costs **2.32 s** of pure
  Python time for the `split_segment` + `xz_to_px` work alone, all of it inside `add_marks`'
  lock. `xz_to_px` itself is cheap in isolation (14.5 us/call) — the cost is `split_segment`'s
  repeated `_piece_for_xz` scans, not the polynomial evaluation.
- **Why this is a real scenario, not a contrived one:** the plan's own sizing of these bounds
  (`plan.md`, "Redraw cost", [[RC-B4]]) explicitly says "5000 points is in the same range as a
  busy hand drawing" — i.e. the bound was set to *allow* this scale, not as a defensive ceiling
  nobody expects to reach. A single busy sheet, or a flown-track/snail-trail polyline rather than
  a short waypoint list, credibly reaches hundreds to a thousand points.
- **Felt as:** the HTTP response to that one `POST` taking seconds, **and** — because
  `add_marks` holds `SheetStore`'s single per-terrain lock for the whole parse — any concurrent
  `GET /api/v1/terrains/<terrain>/sheets` poll from the open viewer page (every page polling that
  terrain, `hq-sheets.js`) stalling behind it for the same seconds. On a single-user LAN desk tool
  this reads as "the chart froze for a couple of seconds while a sheet was being sent."
- **Action:** NOW. Worth fixing before this scale is actually exercised (today's desk checks use
  short test routes, so it has not been felt yet, but the API's own bounds invite it).
- **Mitigation:** replace the O(n_pieces) linear scan in `_piece_for_xz` with a spatial index —
  pieces are built one per 1x1 lat/lon cell, so a dict keyed by the cell's own integer lat/lon (or
  a coarse x/z grid bucket, to cover the "rotated near the west edge" case the `PolyPiece`
  docstring already calls out) turns the common case into O(1) candidates instead of 136 checks,
  with the existing bbox/polygon test kept as the exact tie-breaker among the handful of
  candidates a bucket can hold. That alone would cut the 1000-point-polyline cost by roughly two
  orders of magnitude (136x fewer `contains_xz` calls is the dominant term in both
  `split_segment`'s sampling and its bisections). A smaller, narrower alternative if a spatial
  index is judged too big a change for this stage: cache the piece found for the *previous* sample
  in `split_segment`'s own loop and check it first before scanning from the top — cheap to add,
  does not fix `xz_to_px`'s own per-call cost, but removes most of the redundant re-scanning
  `split_segment` does across adjacent samples that stay in the same piece.

#### `fit_chart.py calibrate --watch` re-reads the whole picture on every click
- **Location:** `tools/fit_chart.py` `_calibrate_watch_loop`, calling `graticule.cell_fits` (→
  `graticule.read_cells`) on every iteration where `clicks_revision` changed — i.e. every user
  click (seam toggle, anchor, check) during an interactive `calibrate --watch` session.
- **Risk:** `read_cells` reads every one of the fit's 136 cell-parts straight off the raw chart
  tiles — corners, side walks, cut-following, minute ticks — independently of which cell(s) the
  triggering click actually concerns. The module's own docstring and `CLAUDE.md`'s "How the fit is
  read" both already name this cost: **~20 s for Syria 32m**, confirmed by reading `read_cells`
  (`for cell in sorted(rough): ... reader.corners(cell) ... reader.walk(...)` — one full picture
  read per cell, no caching between calls). This is distinct from `chartlines.survey_graticule`
  (the *other* graticule pass), which the previous performance pass already confirmed is cached
  per chart/seed/version fingerprint (`project_rc4_calibration_overlay_cost_shape` memory) — that
  caching does not cover `graticule.cell_fits`, which is new in this batch and sits downstream of
  it, keyed off the current overrides/clicks rather than the chart alone.
- **Felt as:** every calibration click (a seam toggle, an anchor placed, a correction) costs the
  user a ~20 s wait before the updated verdict/overlay comes back, in a tool whose whole workflow
  is "click, look at the result, click again." The plan's own stated session ceiling ("if
  calibration needs more than 60 clicks, the automation is failing — stop asking",
  `perf-stage2-1-3.md`) bounds the worst case at **up to ~20 minutes of pure waiting in one
  session**, not a one-off cost.
- **Is a cheap memo worth it — yes.** `read_cells`/`cell_fits` is already structured per-cell
  (`for cell in sorted(rough): ...`, producing one independent `CellPart` each from that cell's
  own `rough[cell]` model and the `states` of that cell's own four edges). A single click's
  `overrides`/`clicks` delta (`paper_sheets.overrides_from_clicks`) changes the edge-state keys
  for only the edges that click actually touches — most of the 136 cells' own `(model, edge
  states)` inputs are unchanged between one iteration of the watch loop and the next. A memo
  keyed per cell on `(id(rough[cell]) or an equality-comparable model tuple, the tuple of that
  cell's 4 edge states)`, carried across `_calibrate_watch_loop`'s iterations and only re-reading
  cells whose own key changed, would turn most clicks into a near-instant response instead of a
  fresh ~20 s full read — the picture itself never changes mid-session, only the override/click
  state does.
- **Action:** NOW, as something worth doing — but flagging the shape of it rather than prescribing
  the memo's exact key: this is the offline tool's own interactive loop, not a correctness-
  critical runtime path, so a local, reversible memo is in scope for the Implementer directly (no
  Architect escalation needed) — the one judgment call is picking a `(model, edge-states)` key
  precise enough that a real change is never missed; that is worth one careful pass, not a design
  review.

#### `ChartFit.px_to_xz` — the forward-checked inverse, not currently called anywhere
- **Location:** `chartfit.py` `ChartFit.px_to_xz`.
- **Risk assessed:** for *every* piece (not short-circuited by a cheap pre-check), it computes
  the full polynomial inverse, then — only if that inverse lands inside the piece's own region —
  a full forward re-evaluation to confirm the round trip. This is visibly costlier per piece than
  `xz_to_px`'s single-direction evaluation.
- **Measured:** 359.8 us/call mean against the real 136-piece fit, ~25x `xz_to_px`'s 14.5 us.
- **Checked, not assumed:** grepped `px_to_xz` across `src/`, `tools/` and `static/` — it is
  called nowhere in the runtime server, `sheets.py`, `fit_chart.py`, or any JS file today. It is
  public API surface (tested directly in `tests/test_chartfit.py`) with no live caller yet.
- **Action:** MONITOR. Not a credible risk at zero call sites. If a later stage wires this to a
  per-click "what DCS point is under my cursor" feature on the viewer page, re-measure against
  that call frequency before shipping it — 360 us is fine for a click, not for a per-frame hover.

#### `calibration.js redraw()` — per-cell verdict-tint quad added to the per-frame draw
- **Location:** `static/calibration.js` `redraw()`, new `state.data.cells.forEach(...)` loop
  (Stage 2.4b/U20: the verdict tint moved from the paper sheet to each 1x1 cell).
- **Risk assessed:** another per-point `toScreen()` allocation site in the already-reviewed
  redraw shape (`project_rc2_drawing_redraw_cost_shape`, `project_rc4_calibration_overlay_cost_shape`).
- **Measured against the established ceiling:** 136 cells x 4 corners = 544 points added per
  frame — on top of the ~3,383-point worst case the prior batch measured (segments + crossings +
  sheet labels), bringing the worst case to roughly 3,927 points, still under 7% of the
  60,000-point stress ceiling already carried as MONITOR for this file and its siblings
  (`drawing.js`, `chart-tools.js`). The `crossingLookup` map the loop's own `cellQuad` depends on
  is built once per `redraw()` call, not once per cell — no new O(n^2) shape here.
- **Action:** MONITOR. Same shape, same verdict, trivial addition to an already-accepted ceiling.

#### `server.py PUT /api/v1/fits/<terrain>/<tier>` — new route, one-shot admin write
- **Location:** `server.py` `_handle_put_fit`.
- **Risk assessed:** re-validates a whole 136-piece fit document (`parse_fit`) and writes it
  atomically on every call.
- **Assessed:** called only by the offline tool's own `build-fit`/`navaid-gate --report` steps,
  once per fit candidate, never polled and never in a per-request or per-frame path. `parse_fit`
  over 136 pieces is a one-shot, sub-millisecond-class validation (the same validator `load_fit`
  already runs at server startup for every fit file). No action.

### Verdict
NEEDS MITIGATION

The two NOW items (`split_segment`'s unindexed piece scan; `calibrate --watch`'s full re-read per
click) are both things the user would concretely feel — a multi-second sheet-publish stall and an
up-to-20-minutes-per-session wait respectively — at a scale the project's own stated bounds
already invite, not a hypothetical. Both fixes are local and reversible (an index/cache added
alongside existing logic, no API or data-format change); per the change-request rule, each goes
through Implementer -> Reviewer (of the fix) before Definition of Done, rather than being
improvised here.
