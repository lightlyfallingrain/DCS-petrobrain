# Waypoints (BL-B143): high-level plan

DCS World video game add-on (Mi-24P), single-player. Waypoints are in-game map positions; nothing
here touches real hardware. Branch `feature/waypoints`. Written by the main loop at the user's
request (2026-12-13: *"Create high level plan for BL-B143 ... Do the plan yourself, do not use
agents."*), so no Architect pass and no Plan Aligner pass; the goal check is
`plans/waypoints/alignment.md`, and its expectations E1–E10 are traced at the end.

Inputs: `body-layer/ROADMAP/BL-B143.md` (user answers 2026-12-13, verbatim),
`plans/waypoints/alignment.md`, `mission-interpreter/ROADMAP/MI-9.md` Stage 2 outline.

**The current design is "Design" and "Stages" below.** The amendments record how it got there, in
the user's words; where an amendment and the design differ, the later amendment wins.

## Amendment 1 — 2026-12-13, user review of the first draft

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

## Amendment 2 — 2026-12-13, open questions Q1–Q5

> *"Q1 - yes, stage 2 / Q2 - nothing / Q3 - clear at restart / Q4 - as recommended / Q5 - bind to
> LAN"*

Q1 asked whether the pilot-edited route reaching Petrovich was out of this item. The main loop read
"yes, stage 2" as "stays on MI-9 Stage 2"; **the user meant this plan's Stage 2** (corrected in
amendment 3). Q2: no acknowledgement, no event. Q3: body-layer clears its list at mission start.
Q4: a `petrobrain.env` variable for body-layer's address and a new small listener in body-layer,
not the debug API. Q5: the listener binds to the LAN.

## Amendment 3 — 2026-12-13, what triggers a send

Reading the code showed that body-layer only sends the `.miz` to MI when MI has no reading for that
key, so "MI sends after the PUT" would never fire on a restart. User, verbatim:

> *"MI sends when player pushes send -button. No other logic."*

and, to the follow-up (1: the Send button is a brief-page change; 2: what Petrovich holds before
the first Send):

> *"1 - yes. I'll instruct that later. / 2 - second"*

So:

- **MI sends only on the pilot's Send.** MI gets one endpoint the page calls; MI resolves the page's
  list and pushes it to body-layer. No send at mission start, no trigger from body-layer.
- **The Send button itself is not built yet**: the user will give the page instructions later. This
  plan builds everything behind it.
- **Before the first Send, body-layer loads the `.miz` route it already holds** from today's
  briefing fetch (`MissionReading.route`), at mission start and after a restart. A Send replaces
  it. That is the "reset to DCS data" of the 2026-12-13 answers.

## Amendment 4 — 2026-12-13, the Send button and the acknowledgement

User, verbatim:

> *"Add "Send to Petrovich" button in MI briefing page.*
> *- It calls body layer*
>   *- deletes current waypoints*
>   *- sends the waypoints from the navigation plan*
>
> *When done, queue Petrovich to say "Commander, new waypoints received". (when ICS channel is
> active)"*

So:

- **Brief page:** a "Send to Petrovich" button in the Navigation plan header. It sends the plan as the
  page shows it (edited, or the mission's own if never edited) to `POST /missions/{key}/send-waypoints`.
  MI resolves it and calls body-layer: delete all, then the batch. The button shows "Sending…", then
  "Sent N waypoints"; a refusal or failure shows on the page's error line.
- **Acknowledgement (replaces amendment 2's Q2 "nothing"):** after the set, body-layer queues
  "Commander, new waypoints received." It is spoken once, when the intercom (ICS) is open and the
  channel is clear, with the same gating as "Briefing ready." The mission-start route load still
  says nothing. Nothing is queued for a delete alone, or for a Send that a mission start overtook.

## What the pilot gets

- From mission start, Petrovich knows the mission's route as **WP0..WPn** (WP0 = start location).
- After "Send to Petrovich" on the brief page, he knows exactly the page's list and says
  "Commander, new waypoints received." once the intercom is open (amendment 4).
- He can use any waypoint the way he uses a mark: **"set mark from waypoint N, bearing B, D"**,
  **"scan waypoint N [radius R]"**, **"fly to waypoint N"** (heading only).
- No spoken way to set, edit or delete a waypoint. He never tracks which waypoint is next.
- After a DCS mission restart he is back on the mission file's route.

## Design

### Who owns what

```mermaid
flowchart LR
  subgraph MI["mission-interpreter"]
    PAGE["Brief page<br/>Send button (later)"]
    SW["POST /missions/{key}/send-waypoints<br/>resolve rows (nav-edit resolver)"]
    SND["waypoint sender"]
    PAGE --> SW --> SND
  end
  subgraph BL["body-layer"]
    API["waypoint listener (LAN)<br/>DELETE /waypoints<br/>POST /waypoints"]
    WL["WaypointList (belief state)"]
    RD["MissionReading.route<br/>(existing briefing fetch)"]
    TER["terrain relay<br/>(mark heights)"]
    LUA["Lua rules (read-only)"]
  end
  SND -->|"delete all, set batch"| API --> WL
  RD -->|"mission start: load .miz route"| WL
  WL <-->|"land.getHeight per point"| TER
  WL --> LUA
```

MI → body-layer is an HTTP/JSON call across the subproject boundary, the project's default seam. It
is the first call in that direction (today body-layer only calls MI). Mission-phase anchoring
(`belief.mission_phase`) is **not touched** (BL-B143).

### What happens when

```mermaid
sequenceDiagram
  participant DCS
  participant BL as body-layer
  participant MI
  participant Page as Brief page
  DCS->>BL: mission start (BL-15)
  BL->>BL: clear waypoint list
  BL->>MI: existing route fetch (unchanged)
  MI-->>BL: route
  BL->>BL: load .miz route as WP0..n, ask DCS ground heights
  Page->>MI: Send (pilot)
  MI->>MI: resolve rows; any row unresolved → refuse, nothing sent
  MI->>BL: DELETE /waypoints
  MI->>BL: POST /waypoints [WP0..n]
  BL->>BL: replace list, ask DCS ground heights (silent)
  DCS->>BL: mission restart
  BL->>BL: clear; then .miz route again when the fetch answers
```

### Wire format (MI → body-layer)

`POST /waypoints`, body a JSON array in waypoint order; the array position is the waypoint number
(index 0 = WP0):

```json
[{"x": -281000.0, "z": 647000.0, "label": "Hama",
  "altitude_m": null, "altitude_ref": null, "speed_mps": null,
  "tot": null, "notes": null, "action": null}]
```

- `x`, `z`: DCS-native metres, required, finite. (MI's own route calls the second coordinate `y`.)
- `label`: string or null (MI's `place_name`).
- `altitude_m`, `speed_mps`: number or null. `altitude_ref`: `"BARO"`, `"RADIO"` or null.
  `tot`, `notes`, `action`: string or null. **MI sends null for all of them in this item.**
- `DELETE /waypoints`: no body. Both answer `200 {"ok": true, "count": n}`; bad input `400`, list
  unchanged.
- Caps: 100 points, 1 MB body, strings cut at 200 characters.

### Waypoint record

| field | from the `.miz` route (mission start) | from Send | notes |
|---|---|---|---|
| `index` | route point index | array position | 0-based everywhere; WP0 = start location |
| `x`, `z` | route point | MI-resolved row | DCS-native, like a mark |
| `ground_y` | DCS `land.getHeight` | DCS `land.getHeight` | as a mark's; `None` until DCS answers |
| `label` | `place_name` | row place name | same role as a mark's label |
| `altitude_m`, `altitude_ref`, `speed_mps`, `tot`, `notes`, `action` | `None` | `None` (wire carries them) | fields exist, not filled |

### Co-moving fields

| state | mission start (BL-15 reset) | `.miz` route arrives | DELETE | POST | height answer |
|---|---|---|---|---|---|
| `points` | emptied | set from route, **once per mission start** | emptied | replaced | — |
| `ground_y` | gone | all asked | gone | all asked | filled |
| generation | +1 | +1 | +1 | +1 | — |
| pending height requests | old generation dropped | queued | dropped | queued | removed |
| running scan / fly-to on a waypoint | keeps its own point (E9) | same | same | same | — |

"Once per mission start": a later reading update (the full reading arriving after the route) must
not overwrite a list the pilot has already sent.

## Stages

### Stage 1 — body-layer holds the list (body-layer)

- `belief/waypoints.py`: `Waypoint`, `WaypointList` (thread-safe: the listener thread writes, the
  poll thread reads), `parse_waypoint_batch` for the wire format.
- `waypoint_api.py`: the LAN listener (`DELETE /waypoints`, `POST /waypoints`), same shape as
  `debug_api.py`; on only with `--waypoint-api-host`, default port 7805.
- `body.py` wiring: start the listener; clear the list at the BL-15 reset; load the `.miz` route
  once per mission start; ground heights through the mark height relay, generation-checked; log
  every clear and set.
- `run-scripts/run-body-layer.sh`: `--waypoint-api-host $BODY_LAYER_IP` when set.

### Stage 2 — MI sends on the pilot's Send (mission-interpreter)

- `NavEditRow` gains `x`/`y` (resolved position, `None` on an error row), so the resolver already
  used by `nav-recompute` also yields positions.
- `service/waypoint_sender.py`: rows → wire format; `DELETE` then `POST` to body-layer, short
  timeout; returns ok / error text.
- `POST /missions/{key}/send-waypoints`: same request body as `nav-recompute` (the page's non-WP0
  rows); resolves with WP0 from the stored route; **any unresolved row → `400`, nothing sent**;
  body-layer unreachable → `502` with the reason; success → `200 {"ok": true, "count": n}`.
- `--body-layer-url`; `run-scripts/run-mission-interpreter.sh` passes
  `http://$BODY_LAYER_IP:7805` when set. No URL → the endpoint answers `503`.
- The Send button: **later, on the user's instructions.**

Stages 1 and 2 can be built in parallel: the wire format above is the contract.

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

## Decisions taken by the main loop (local, reversible)

- **A Send with any unresolved row is refused whole.** Sending a list with a hole would renumber
  every later waypoint; the page already shows the error row.
- **Port 7805, `BODY_LAYER_IP` env variable** (7803/7804 are body-layer's debug API and tools).
- **The wire's array position is the waypoint number**; no `index` field to disagree with it.

## Risks

- The page's Send button is not built; Stage 2 is testable only by `curl` until it is.
- "Waypoint zero" recognition is unproven until Stage 3 checks it.
- DCS ground height for ~10–20 points at once goes through the terrain channel that marks share;
  a burst must not starve the flight law's own terrain points.
- body-layer gets its first non-debug inbound listener, on the LAN.

## Goal-check trace (`alignment.md`)

| | how |
|---|---|
| E1 | Stage 1: `.miz` route loaded at mission start, WP0 first point |
| E2 | Stage 2: Send replaces the whole list (button later) |
| E3 | changed by the user: nothing is said on a set, at any time (Q2) |
| E4 | Stage 3 `lo=0`, "unable, no waypoint N" |
| E5 | Stage 1 ground height; Stage 3 scan uses `ground_y` only |
| E6 | Stage 3 fly-to reuses the mark goal, no auto-advance |
| E7 | Stage 1: clear at mission start, then the `.miz` route; a Send is never replayed |
| E8 | Stage 3 read-only Lua API; only MI's Send writes |
| E9 | Stage 3 fly-to and scan hold their start point |
| E10 | Fields exist, empty, readable via `waypoint.get` |
