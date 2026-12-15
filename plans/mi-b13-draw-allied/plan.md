# MI-B13 — "Draw on map" for Allied operations: allied flights' routes and friendly ground

*Video game add-on context: Petrobrain is a hobby add-on for the DCS World flight-simulation video
game; nothing here touches real hardware.*

Architect pass, 2026-12-15, non-agentic mode (main loop, Opus 5.5). Base `main` at `914bf6d4`.
Builds directly on [[MI-B10]] (`plans/mi-b10-draw-route/`, merged `8daab112`): same viewer API,
same server-side sender, same button pattern.

## Request (user, 2026-12-15, verbatim)

> *"similar to nav plan, allied operations gets "draw on map" button:*
> *for flights*
> *- create new draft layer "allied flights"*
> *- using own coalition color (red or blue)*
> *- draw routes of the flights listed in `Allied operations`*
> *- publish layer*
> *for Friendly ground*
> *- create new draft layer "allied ground"*
> *- using own coalition color (red or blue)*
> *- draw circle at ground unit group positions (r=1km)*
> *- publish layer"*

## Alignment

Goal Aligner / Plan Aligner **skipped**: no Petrovich behaviour; the chart viewer is a crew
reference tool. Player expectations carried over from MI-B10 and the hq-chart-layers round-3 answers:
each press makes new sheets (the player bins old ones); a viewer refusal reaches the page; only
crew-available content.

**What "listed" means:** the page's Allied operations table and Friendly ground table show only
entries with `relevant == True` (`schema.pilot_brief_page._allied_flights` / `_friendly_ground`). The
drawing uses the **same filter**, so the chart shows what the page lists — no more. Both lists come
from `BriefingFacts`, built from `filter.crew_available`'s own-side groups (hidden/late-activation
already dropped), so no author-only knowledge reaches the chart.

## Data (already stored, no new reading needed)

`understanding.json` → `briefing_facts.value`:
- `friendly_flights[]` — `relevant`, `waypoints[]` each with `x`/`y` (`.miz` north/east metres).
- `friendly_ground[]` — `relevant`, `x`/`y`.
- `side` — `"blue"` / `"red"` / `"neutrals"` / `null`.

The page JSON drops the coordinates (`_allied_flights` keeps no waypoints, `_friendly_ground` keeps
MGRS only), so the server reads them from the stored reading, not from the page's request.

## Design

```mermaid
sequenceDiagram
  participant P as Brief page (Allied operations)
  participant M as MI server
  participant V as Chart viewer
  P->>M: POST /missions/{key}/draw-allied (no body)
  M->>M: load understanding → briefing_facts (relevant only, side → colour)
  M->>V: create "allied flights" → marks (one polyline per flight) → publish
  M->>V: create "allied ground" → marks (one 1 km circle per group) → publish
  M-->>P: 200 {flights: n, ground: m, sheets: [...]}
```

- **`chart_route_sender.py`** grows from one sheet to a general one:
  `publish_sheet(viewer_url, short_key, terrain, name, marks)` (today's `draw_route` body with the
  name as a parameter; `draw_route` becomes a one-line call of it, so FPL behaviour is unchanged).
  New pure builders: `allied_flight_marks(flights, color)` (one polyline per relevant flight through
  its waypoints in order) and `allied_ground_marks(grounds, color)` (one circle `r = 1000 m` per
  relevant group). Both read `x`/`y` defensively from the stored JSON and refuse non-finite values.
  Pen width 256 m, as FPL.
- **`server.py`**: `POST /missions/{key}/draw-allied`. `503` no `--chart-viewer-url`; `404` no
  reading/theatre; colour from own side (red/blue, else black, U3); then each non-empty layer is published; `502`
  with the viewer's reason on failure. Success `200 {"ok": true, "flights": n, "ground": m}`.
- **`static/index.html`**: a "Draw on map" button under the Allied operations card's tables (same
  footer pattern as the nav plan, `postNavPlan`'s busy/feedback shape, generalised once more).
- **Tests**: builders (relevant filter, order, colour, radius, single-point flight, non-finite);
  sender (name parameter; FPL unchanged); endpoint (503, black when neutral, 200 two sheets, empty
  layer skipped, 502 relay).

## Decisions

- **U1 — One button, two layers?** The request says *"gets "draw on map" button"* (one) and lists
  two layers. *Recommendation:* one button under the Allied operations card that publishes both
  layers in one press; a layer with nothing listed is not created (the viewer refuses an empty
  sheet anyway, `409 no_marks`). Alternative: two buttons, one under each table. **Answered 2026-12-15, user: "U1 - one button, with your recommendations".**
- **U2 — Flight routes: line only, or also waypoint circles / callsign labels?** The request says
  *"draw routes"*. *Recommendation:* line only, no circles, no labels now (labels belong with
  [[MI-B12]] when that is built). A flight with a single route point (no route to draw) is skipped.
  **Answered 2026-12-15, user: "U2 - agreed".**
- **U3 — Own side neutral or unknown.** There is no coalition colour then; the viewer's palette is
  red/blue/black. *Recommendation:* refuse with a clear message on the page rather than guess a
  colour ("sane values, always" — the briefing facts already degrade to `None` here). **Answered 2026-12-15, user: "U3 - use black": own side `"neutrals"` or unknown → black.**
- **U4 — Pen width.** Not in the request. Same as FPL: 256 m (user, 2026-12-15, for FPL).
  Settled by this plan; flag to overrule.
- **U5 — Repeat press** makes new layers; the player bins old ones (hq-chart-layers round 3).
  Restated, not reopened.

## Stage 1 (only stage)

Files: `chart_route_sender.py`, `server.py`, `static/index.html`, `test_chart_route_sender.py`,
`test_service_server.py`; MI-B13 entry. Checks: mission-interpreter ruff/mypy/pytest +
`node --test`. `#needs-flight`: desk check — press, see both layers in coalition colour.
