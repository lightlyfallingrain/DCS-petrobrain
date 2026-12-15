# MI-B12 — Text labels on the drawn sheets: own WP numbers, allied callsigns, ground "what"

*Video game add-on context: Petrobrain is a hobby add-on for the DCS World flight-simulation video
game; nothing here touches real hardware.*

Architect pass, 2026-12-15, non-agentic mode (main loop, Opus 5.5). Base `main` at `955e3a3a`.
Extends [[MI-B10]] (FPL) and [[MI-B13]] (allied sheets); [[MI-B12]] was filed for the FPL half and
is widened to cover the allied labels.

## Request (user, 2026-12-15, verbatim)

> *"next, drawing text labels*
> *- own flight waypoints: WP0, WP1, ...*
> *- no WP labels for allied flights*
> *- allied flights get callsign text at their staring location*
> *- allied ground get `what` text beside the circle"*

Alignment roles skipped: no Petrovich behaviour (crew reference tool).

## How the viewer draws text (measured from code)

`raster-chart-viewer/static/drawing.js`: a `text` mark is drawn **left-aligned, vertically centred
on its anchor** (`textBaseline = "middle"`, default `textAlign`), height `size_m` converted to chart
px and scaled with zoom like every mark. Bounds: `size_m` 50–10 000 m, text 1–40 characters, no
control characters. An anchor off the chart's fit refuses the **whole batch** (`422 off_chart`) —
the same as any circle or line point today.

## Placement

DCS `.miz` `y` is east, so "beside" = east of the mark, text running east:

```
  FPL / ground:     ( ○ )  WP3          anchor = (x, y + r + gap)
  allied flight:    •—— Dodge11 ———     anchor = first route point + gap east
```

| label | text | anchor | size |
|---|---|---|---|
| own waypoint | `WP<i>` (row index, WP0 = start, the nav table's numbering) | east of the 600 m circle | U1 |
| allied flight | callsign (U3) | first route point, offset east | U1 |
| allied ground | main categories, e.g. `armor INF` (U2) | east of the 1 km circle | U1 |

`gap` = 200 m, a first cut. Text truncated to the viewer's 40 characters.

## Design

- `chart_route_sender.py`: a `_label(text, x, y, color)` helper; `rows_to_marks` adds a `WP<i>`
  text per row; `allied_flight_marks` adds one callsign text per drawn flight (none on its
  waypoints); `allied_ground_marks` adds one text per circle. Same colour as the sheet.
- No server or page change: the marks go out in the same batches.
- Tests: labels' text, anchor offsets, colour; allied flights carry no `WP` labels; callsign
  fallback (U3); 40-character truncation.

**Mark budget:** FPL becomes 2 marks per waypoint + 1 line (viewer cap 500 per sheet → 249
waypoints); allied flights 2 per flight, ground 2 per group. Real missions sit far below.

## Decisions

- **U1 — Label size.** **Answered 2026-12-15, user: "use waypoint circle diameter"** → `size_m`
  1200 m (2 × the 600 m WP radius) for all three kinds; ~38 px tall at full zoom.
- **U2 — Ground text.** User, 2026-12-15, in three steps: *"\"group\" is not very usefull, it's
  kinda the default. Just type(s)."* → *"not everything, just pick the "main" unit type. Even better,
  use "MBT"/"APC"/"IFV"/"AAA"/"SAM"/"INF" to describe the "main" type(s) present. Max 3 types."* →
  *"just use "armor" for now"* (no table splits tanks/IFVs/APCs anywhere in the repo; body-layer
  lumps them on purpose). Built as: each unit's type → MI's existing `filter.type_prior` op_class
  table (no new table) → `armor` (OP_ARMORED), `AAA` (OP_ZU23, OP_SPAAG), `SAM` (OP_SRSAM, OP_MRSAM),
  `INF` (OP_INFANTRY); trucks/unmapped contribute nothing. Up to 3 categories, most units first,
  ties in that fixed order, joined `" "`. A group with no category gets its first unit's raw type.
  The stored facts kept only the first unit's type, so `FriendlyGround` gains an additive
  `unit_types: tuple[str, ...] = ()` (one per unit); a reading stored before this falls back to
  `unit_type` until the mission is read again. The page's What column is unchanged.
- **U3 — Flight with no callsign** → its aircraft type; no label if both missing. **Answered
  2026-12-15, user: "yes".**

## Risk

A label or tag anchored off the chart's fit refuses its whole sheet (`422 off_chart`). Updated
2026-12-16 for the tags (amendments 1–4): a tag's box sits `TAG_DISTANCE_M` 4 km from its route
start or ground circle and extends up to ~8 km further for a 40-character line, so a flight or
group within roughly 4–12 km of the fitted chart's edge can now refuse its layer. Loud (page error
bar names `off_chart`), not silent. Accepted, not mitigated; a mitigation would be dropping just the
off-chart tag, which needs the viewer's fit on MI's side or a per-mark refusal mode in the viewer.

## Stage 1 (only stage)

`chart_route_sender.py`, `test_chart_route_sender.py`, endpoint tests' mark-count assertions if
they break, MI-B12 entry. Checks: mission-interpreter ruff/mypy/pytest + node.
