# Waypoints (BL-B143): high-level plan

DCS World video game add-on (Mi-24P), single-player. Waypoints are in-game map positions; nothing
here touches real hardware. Branch `feature/waypoints`. Written by the main loop at the user's
request (2026-12-13: *"Create high level plan for BL-B143 ... Do the plan yourself, do not use
agents."*), so no Architect pass and no Plan Aligner pass; the goal check is
`plans/waypoints/alignment.md`, and its expectations E1–E10 are traced at the end.

Inputs: `body-layer/ROADMAP/BL-B143.md` (user answers 2026-12-13, verbatim),
`plans/waypoints/alignment.md`, `mission-interpreter/ROADMAP/MI-9.md` Stage 2 outline.

## Amendment 1 — 2026-12-13, user review of the first draft

User, verbatim:

> *"Version numbers: no.*
> *- MI can delete the whole waypoint set and batch send new set. That is all. No versioning, no
> backups.*
>
> *No automatic pulling from MI. MI sends waypoint data.*
>
> *1 - alt, speed - leave empty*
>   *- MI does not get read endpoints.*
>   *- MI sends WP data to body layer.*
>   *- do not modify brief page*
>
> *2 - waypoint terrain elevation from DCS. No handling of off-map WPs*
>
> *3 - ok"*

What changed from the first draft:

- **Direction reversed: MI pushes, body-layer receives.** body-layer gets two endpoints
  (delete-all, set-batch); MI calls them. No waypoint poll in body-layer, no waypoint read endpoint
  on MI.
- **No run id, no revision, no stored copy in MI.** body-layer holds whatever was last set.
- **Altitude and speed stay empty**, like time on target, notes and action. The route read is not
  extended.
- **Brief page unchanged.** No Send button and no new columns in this item, so the pilot-edited
  route reaching Petrovich is **not** in this item (see open question Q1).
- **No off-map handling.** The first draft's U3 is withdrawn.
- Stage 3 (using waypoints) stands as drafted.

## Amendment 2 — 2026-12-13, open questions answered

User, verbatim, to the main loop's Q1–Q5:

> *"Q1 - yes, stage 2 / Q2 - nothing / Q3 - clear at restart / Q4 - as recommended / Q5 - bind to
> LAN"*

| | question | answer, as applied |
|---|---|---|
| Q1 | the pilot-edited route never reaches Petrovich in this item | intended; it stays **MI-9 Stage 2**, not absorbed here |
| Q2 | acknowledgement after a send | **nothing**: no spoken line, no `route_updated` event, no `when.event`, in this item |
| Q3 | stale list if MI is slow or down at a restart | body-layer **clears its list on its own mission-start event**, before the PUT |
| Q4 | how MI finds body-layer | new `petrobrain.env` variable (body-layer host:port); a new small HTTP listener in body-layer, not the debug API |
| Q5 | listener bind address | **LAN**, not localhost |

## What the pilot gets

- From mission start, Petrovich knows the mission's route as **WP0..WPn** (WP0 = start location).
- He can use any waypoint the way he uses a mark: **"set mark from waypoint N, bearing B, D"**,
  **"scan waypoint N [radius R]"**, **"fly to waypoint N"** (heading only).
- No spoken way to set, edit or delete a waypoint. He never tracks which waypoint is next.
- After a DCS mission restart he is back on the mission file's route.

## Design overview (diagrams)

### Who owns what

```mermaid
flowchart LR
  subgraph MI["mission-interpreter (only writer)"]
    RR[".miz route read<br/>WP0..n, x/z, place name"]
    SEND["waypoint sender"]
    RR --> SEND
  end
  subgraph BL["body-layer (holds the list)"]
    API["HTTP: DELETE /waypoints<br/>POST /waypoints (batch)"]
    WL["WaypointList (belief state)<br/>points + DCS ground height"]
    TER["terrain relay<br/>(same as mark heights)"]
    LUA["Lua rules (read-only)<br/>waypoint.get/count/fly_to<br/>mark.from_waypoint"]
  end
  SEND -->|"delete all, then set batch"| API --> WL
  WL <-->|"land.getHeight per point"| TER
  WL --> LUA
```

MI is the only writer (user: *"MI can delete / set flight waypoints ... user has no direct access"*).
This is an HTTP/JSON call across the subproject boundary, the project's default seam; it is the
first time MI calls body-layer (today body-layer only calls MI), so MI needs body-layer's address
from `run-scripts/petrobrain.env`. Mission-phase anchoring (`belief.mission_phase`,
`MissionReading.route`) is **not touched** (BL-B143).

### What happens when

```mermaid
sequenceDiagram
  participant DCS
  participant BL as body-layer
  participant MI
  DCS->>BL: mission start (BL-15)
  BL->>MI: PUT /missions/{key} (existing)
  MI->>MI: read .miz route
  MI->>BL: DELETE /waypoints
  MI->>BL: POST /waypoints [WP0..n]
  BL->>BL: replace list, ask DCS ground heights
  Note over BL: pilot: "scan waypoint 2" → looks at ground at WP2
  DCS->>BL: mission restart
  BL->>BL: clear waypoint list (Q3)
  BL->>MI: PUT /missions/{key}
  MI->>BL: DELETE + POST (mission route again)
```

### Waypoint record (mark structure + extra fields)

| field | set from | notes |
|---|---|---|
| `index` | batch order, 0..n | WP0 = first route point (start location); 0-based everywhere |
| `x`, `z` | MI | DCS-native, like a mark |
| `ground_y` | **body-layer**, DCS `land.getHeight` | as a mark's; `None` until DCS answers |
| `label` | MI `place_name` | same role as a mark's label |
| `altitude_m`, `altitude_ref` | empty | field exists, not filled (user: *"leave empty"*) |
| `speed_mps` | empty | field exists, not filled |
| `tot` | empty | user: *"not used yet, leave empty"* |
| `notes` | empty | user: *"start empty, for me to write"* |
| `action` | empty | user: *"empty by default, my wording"* |

### Co-moving fields

| state | delete-all | set batch | height answer |
|---|---|---|---|
| `points` | emptied | replaced | — |
| `ground_y` per point | gone | all `None`, all asked | filled |
| pending height requests | dropped (generation +1) | new generation queued | removed |
| a running scan / fly-to on a waypoint | keeps its own point (E9) | keeps its own point | — |

A set batch on a non-empty list is treated as delete-then-set, so one call is enough if MI skips
the delete.

## Stages

### Stage 1 — body-layer receives and holds the list (body-layer)

- `belief/waypoints.py`: `WaypointList`: immutable points, `clear()`, `set_all(points)`,
  `get(n)`, `count()`, a generation number. State, not mission memory (mission memory is
  append-only observation history; a waypoint list is a replaced plan).
- A small HTTP listener in body-layer, bound to the **LAN** address/port from `petrobrain.env`
  (Q4, Q5), separate from the debug API: `DELETE /waypoints`, `POST /waypoints` (JSON list; finite
  numbers, point cap, body cap, text fields length-capped). Malformed input → `400`, list unchanged.
- On body-layer's own mission-start event (BL-15), clear the list before the PUT to MI (Q3), so a
  slow or absent MI never leaves the previous mission's waypoints in place.
- No acknowledgement and no event on a set (Q2).
- Ground heights: generalise the mark elevation relay (`PendingMarkHeight`) to carry waypoint
  points too; a new generation drops the old requests.
- Log each delete and set (count, first/last point) the way mission-start is logged.
- Checks: unit tests for the endpoints, set/clear, generation and heights.

### Stage 2 — MI sends the mission route (mission-interpreter)

- After a `PUT /missions/{key}` has read the route, MI sends delete-all then the batch (x/z,
  place name; extra fields empty) to body-layer's address. Fire-and-forget with a short timeout;
  a failure is logged, never fails the PUT.
- body-layer address from `petrobrain.env` (new variable); no address → nothing sent, logged once.
- Checks: MI unit tests with a fake body-layer endpoint.

Stages 1 and 2 can be built in parallel once Stage 1's JSON shape is fixed.

### Stage 3 — using waypoints (body-layer rules and actions)

- Lua API, read-only: `waypoint.get(n)` (same keys as `mark.get` plus the extra fields),
  `waypoint.count()`, `waypoint.fly_to(n)`. No write functions (E8).
- `mark.from_waypoint(n, bearing, distance)` replaces the D10 stub: bounds `lo=0`, offset from the
  waypoint's `x`/`z` with the existing `mark_geometry` code, written as a new mark.
- `config/rules/waypoints.lua`: "scan waypoint N [radius R]" (ground height only; refused until
  known, as `scan_mark`), "fly to waypoint N" (reuses the fly-to-mark goal, heading only, no
  auto-advance; holds the point it started with even if the list changes, E9).
- `marks.lua`: the from-waypoint branch speaks "unable, no waypoint N" / "mark N".
- Speech reasons: "unable, no waypoint N", "unable, waypoint N height not known yet". Retire
  "no waypoints yet".
- Check that the speech slot hears **"waypoint zero"** (audio-adapter quantity parsing).
- Command map redraw (`/command-map`).
- Checks: rule tests with a fake list, WP0 throughout.

## Risks

- "Waypoint zero" recognition is unproven until Stage 3 checks it.
- DCS ground height for ~10–20 points at once goes through the terrain channel that marks share;
  a burst at mission start must not starve the flight law's own terrain points.
- MI → body-layer is a new direction: body-layer gets its first non-debug inbound HTTP listener.

## Goal-check trace (`alignment.md`)

| | how |
|---|---|
| E1 | Stage 2 sends the `.miz` route, WP0 first point |
| E2 | **deferred to MI-9 Stage 2** (Q1) |
| E3 | **deferred to MI-9 Stage 2**; this item says nothing on a set (Q2) |
| E4 | Stage 3 `lo=0`, "unable, no waypoint N" |
| E5 | Stage 1 ground height; Stage 3 scan uses `ground_y` only |
| E6 | Stage 3 fly-to reuses the mark goal, no auto-advance |
| E7 | Stage 1 clears on mission start (Q3); Stage 2 resends the `.miz` route on every PUT |
| E8 | Stage 3 read-only Lua API; endpoints are MI's only |
| E9 | Stage 3 fly-to and scan hold their start point |
| E10 | Fields exist, empty, readable via `waypoint.get` |
