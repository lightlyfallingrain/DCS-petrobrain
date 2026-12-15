# Raster Chart Viewer — Roadmap

A standalone LAN service on the Windows DCS machine. It serves every installed terrain's
`RasterCharts` as a pan/zoom map in a browser, making tiles on demand from the zips without
extracting them. It is the crew's paper chart, on a tablet or a second screen. No Petrovich
behaviour depends on it. It imports nothing from any other subproject, and nothing imports from it.

**It became a subproject in its own right on 2026-11-16** (user: *"Let's treat it as a proper sub
module of Petrobrain."*). Before that it was the mission-interpreter backlog item [[MI-B4]],
filed there only to avoid creating a roadmap folder. That entry moved here as [[RC-1]].

**ID prefix: `RC-`**, for milestones; `RC-B<n>` is for backlog items and `RC-W<n>` for work items,
as in every sibling. Numbers are never reused. Mint them with `.claude/scripts/mint-id.sh`.

This is the pointer's index. See `docs/DOC_CONVENTIONS.md` for the directory layout, ID scheme
and link form it follows. The index carries links and titles only; status lives on each entry.

Plan: `plans/raster-chart-viewer/plan.md`. Facts: `raster-chart-viewer/research/`.

## Milestones

- [[RC-1]] — Raster chart viewer: DCS RasterCharts as a pan/zoom map on the LAN (first cut, all
  installed terrains) — **DONE** 2026-11-16
- [[RC-2]] — Chart tools, stage 1: freehand marker drawing on the 32m chart — **DONE** 2026-12-08
- [[RC-3]] — Chart tools, stage 2: distance and bearing on the 32m chart
- [[RC-4]] — HQ chart layers: a drawing API for sheets HQ lays on the 32m chart (Syria fit,
  shared `dcs-coords` library) — **DONE** 2026-12-14
- [[RC-5]] — Kneeboard sync: mission layers and drawings shared across devices (Stages 1-4) —
  **DONE** 2026-12-15, Stage 6 (two-device acceptance) `#needs-flight`; brief page side still
  open, [[MI-10]]

## Backlog

- [[RC-B1]] — Unbounded `level`/`vx`/`vy` digit length crashes a single request with an uncaught
  exception (Security deep analysis, 2026-11-16; low-risk, not a blocker)
- [[RC-B2]] — Drawing and measuring tools on the 64m tier (deferred)
- [[RC-B3]] — Hand-held instrument feel for the chart tools (deferred)
- [[RC-B4]] — Drawing overlay redraw cost: double redraw per frame, no cache of finished strokes (monitor)
- [[RC-B5]] — Chart fit for Caucasus (HQ chart layers; next after RC-4) — **DONE** 2026-12-15 (32m, DCS terrain area only)
- [[RC-B6]] — Chart fit for Afghanistan (HQ chart layers; next after RC-4) — **DONE** 2026-12-15 (32m, DCS terrain area only)
- [[RC-B7]] — Chart fit for Kola (HQ chart layers; next after RC-4) — **DONE** 2026-12-16 (32m, DCS terrain area only)
- [[RC-B8]] — `_read_json_body`'s exception handling misses `RecursionError` on deeply nested
  JSON, any POST/PUT JSON route (Security deep analysis, 2026-12-11; low-risk, not a blocker)
- [[RC-B9]] — No read timeout on the HTTP request/body socket; a lying `Content-Length` wedges a
  thread (Security deep analysis, 2026-12-11; low-medium risk, not a blocker)
- [[RC-B10]] — Use the minute ticks to take the paper's uneven stretch out of the chart fit
- [[RC-B11]] — Seam-splitting's unindexed piece scan lets one small POST tie up the server for
  seconds (Security deep analysis, 2026-12-14; medium risk, fixed the same day)
- [[RC-B12]] — The paper's roads do not sit on its own grid: slide each sheet to DCS's roads
  (deferred: the user declined it)
- [[RC-B13]] — No cap on the number of distinct mission keys a store/file gets created for
  (Security deep analysis, 2026-12-15; low-medium risk, not a blocker)
- [[RC-B14]] — `apply_ops` deep-copies the whole mission document on every write, reachable within
  the document's own stated bounds (Security deep analysis, 2026-12-15; Required Fix) — **FIXED**
  2026-12-15
- [[RC-B15]] — A fit-upload test assumes a case-sensitive filesystem; fails on macOS (filed
  2026-12-16 from [[MI-B12]]) — **FIXED** 2026-12-16
