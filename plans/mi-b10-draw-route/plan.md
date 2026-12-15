# MI-B10 — "Draw on map": the brief page's nav plan as an HQ sheet on the chart viewer

*Video game add-on context: Petrobrain is a hobby add-on for the DCS World flight-simulation video
game; nothing here touches real hardware.*

Architect pass, 2026-12-15, non-agentic mode (main loop, Opus 5.5). Base `main` at `b18b9222`.
Backlog entry: `mission-interpreter/ROADMAP/MI-B10.md` (filed 2026-12-10, deferred until a nav
editor and a send button existed — both now do: MI-10 nav edit, `plans/waypoints/` Send).

## Request (user, 2026-12-15, verbatim)

> *"In MI brieging page, nav plan section, add button "draw on map". On press use the map viewer API
> to draw the flight plan route:*
> *- add new draft layer, "FPL"*
> *- draw waypoints as circles with r=50m*
> *- draw lines connecting waypoints*
> *- use black color*
> *- publish draft"*

## Alignment

Goal Aligner / Plan Aligner **skipped**: no Petrovich behaviour. The chart viewer is a crew reference
tool ("the paper chart on a tablet", `raster-chart-viewer/CLAUDE.md`); nothing Petrovich perceives,
believes or does changes. The player-facing expectations were already settled in
`plans/hq-chart-layers/` explore round 3 and are copied into MI-B10; this plan meets them:

| MI-B10 / hq-chart-layers expectation | how |
|---|---|
| Drawn plan is the page's plan (edited, or the mission's own when never edited) | same request body and same resolution as `send-waypoints` |
| WP 0 is the start | WP 0 is the stored route's first point, server-side, as `send-waypoints` |
| Each press makes a new sheet; nothing replaced; player bins old one | create → marks → publish every press; no bin/replace |
| Colour is MI's choice | black (user) |
| Call from MI's server process; coords `.miz` `x`/`y` | new MI endpoint; viewer has no CORS, so the browser could not call it anyway |
| A viewer refusal is shown on the page, never ignored (E8) | viewer's error body relayed as `502` → `showError` |
| Only crew-available content (E10) | the nav rows are the pilot's own plan, already crew-available |
| Numbers on chart = page's numbers (E9) | **open, U1** — today's request has no labels |

## Design

Mirror of "Send to Petrovich" (`plans/waypoints/plan.md` Stage 2), one stage:

```mermaid
sequenceDiagram
  participant P as Brief page (nav card)
  participant M as MI server
  participant W as world-model
  participant V as Chart viewer
  P->>M: POST /missions/{key}/draw-route [rows, as send-waypoints]
  M->>W: resolve rows (same as nav-recompute)
  M->>V: POST /api/v1/missions/{key[:12]}/sheets {name:"FPL", terrain}
  M->>V: POST /api/v1/sheets/{id}/marks [circles + polyline]
  M->>V: POST /api/v1/sheets/{id}/publish
  M-->>P: 200 {ok, count, sheet_id} / 4xx-5xx {error}
  V-->>V: Map tab iframe polls GET sheets, draws FPL
```

- **`mission-interpreter/src/service/chart_route_sender.py`** (new; `waypoint_sender.py`'s shape,
  stdlib `urllib`):
  - `rows_to_marks(rows) -> list[dict]` — pure. One `circle` per row (`at=[x, y]`, `radius_m`,
    `color`, `width_m`), one `polyline` through all rows in order (when ≥ 2). Any unresolved row →
    `ValueError`, nothing sent (same rule as `rows_to_wire`).
  - `draw_route(viewer_url, short_key, terrain, marks) -> sheet_id` — create draft `"FPL"`, add
    marks, publish. A failure after create → best-effort `DELETE` of the draft, then
    `ChartRouteError` carrying the viewer's own `error`/`reason` text. Timeout per exchange 3 s
    (`SEND_TIMEOUT_S` precedent; the viewer's polyline seam-split is ~ms at route sizes).
  - Constants (ordinary literals — outside body-layer, no tuning loader; would not want it either,
    no Petrovich behaviour): `SHEET_NAME="FPL"`, `COLOR="black"`, `WAYPOINT_RADIUS_M=50.0`,
    `LINE_WIDTH_M` (U2).
- **`server.py`**: `POST /missions/{key}/draw-route`. The request parsing + row resolution in
  `_handle_post_send_waypoints` is lifted into one shared helper both handlers call (no copy).
  `503` no `--chart-viewer-url`; `404` no route/theatre; `400` unresolved row; `503` world-model
  down; `502` viewer refused/unreachable (its message); `200 {"ok":true,"count":n,"sheet_id":id}`.
  Terrain = the understanding's theatre (the same string the Map tab already passes as
  `?terrain=`); short key = first 12 hex (`EditSync.chartMissionKey`'s rule).
- **`static/index.html`**: "Draw on map" button beside "Send to Petrovich" in the nav card, same
  busy/feedback pattern (`Drawing…` → `Drawn n waypoints`, error → `showError`).
- **Tests**: `test_chart_route_sender.py` (marks shape; unresolved refusal; create/marks/publish
  against a fake viewer `http.server`; draft deleted on marks refusal; error text relayed),
  `test_service_server.py` (endpoint: 503 unconfigured, 400 unresolved, 200 path, 502 relay).

Viewer side: **no change** — its API already does all of this (RC-4/RC-5).

## Decisions

- **U1 — WP number labels?** MI-B10 (from hq-chart-layers E9) said circles *labelled by number*;
  today's request lists circles + lines only. **Answered 2026-12-15, user: "U1 - later".** No labels
  in this build; MI-B10 keeps the label line open for a later pass.
- **U2 — sizes on the 32 m/px chart.** The viewer draws in chart px; one chart px = 32 m, and
  OpenSeadragon's default max zoom shows ~1.1 screen px per chart px. So **r = 50 m ≈ 1.6 chart px:
  a ring ~3 screen px across at full zoom**, smaller below it. And the line needs an explicit width:
  the API default is 512 m (16 px), which would bury the rings; the minimum is 10 m (0.3 px).
  *Recommendation:* line `width_m = 64` (2 chart px); radius as asked (50 m) if a dot is what's
  wanted, else 300 m (the viewer's own `send_test_sheet.py --route` value). **Answered 2026-12-15,
  user: "U2 - use 300 m".** `WAYPOINT_RADIUS_M = 300.0`, `LINE_WIDTH_M = 64.0` (circle and line).
- **U3 — repeat press** makes another "FPL" sheet; the player bins the old one. Settled by the user
  in hq-chart-layers explore round 3; restated, not reopened.

## Stage 1 (only stage)

Files: `chart_route_sender.py` (new), `server.py`, `static/index.html`, two test files,
`mission-interpreter/CLAUDE.md` route list if it lists endpoints (server docstring does — update it).
Checks: mission-interpreter ruff/mypy/pytest + `node --test` (edit-sync unchanged, run anyway).
`#needs-flight`: none in DCS; one desk check — press the button with the viewer up and see the FPL
sheet on the Map tab (Windows viewer must be running with a Syria/terrain fit).
