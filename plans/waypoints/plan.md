# Waypoints (BL-B143, absorbing MI-9 Stage 2): high-level plan

DCS World video game add-on (Mi-24P), single-player. Waypoints are in-game map positions; nothing
here touches real hardware. Branch `feature/waypoints`. Written by the main loop at the user's
request (2026-12-13: *"Create high level plan for BL-B143 ... Do the plan yourself, do not use
agents."*), so no Architect pass and no Plan Aligner pass; the goal check is
`plans/waypoints/alignment.md`, and its expectations E1–E10 are traced at the end.

Inputs: `body-layer/ROADMAP/BL-B143.md` (user answers 2026-12-13, verbatim),
`plans/waypoints/alignment.md`, `mission-interpreter/ROADMAP/MI-9.md` Stage 2 outline,
`plans/mi-brief-nav-edit/plan.md` "Stage 2 — outline".

## What the pilot gets

- From mission start, Petrovich knows the mission's route as **WP0..WPn** (WP0 = start location).
- After **Send** on the brief page, he knows exactly the page's list, says *"Commander, updated
  briefing received"* once, and a `route_updated` event fires.
- He can use any waypoint the way he uses a mark: **"set mark from waypoint N, bearing B, D"**,
  **"scan waypoint N [radius R]"**, **"fly to waypoint N"** (heading only).
- No spoken way to set, edit or delete a waypoint. He never tracks which waypoint is next.
- After a DCS mission restart he is back on the mission file's route, silently.

## Design overview (diagrams)

### Who owns what

```mermaid
flowchart LR
  subgraph MI["mission-interpreter (owns the list)"]
    RR[".miz route read<br/>WP0..n + alt/alt_type/speed"]
    WS["Waypoint set per mission key<br/>{run_id, revision, source, points}"]
    PAGE["Brief page<br/>edit mode + Send"]
    RR -->|"revision 0, source=mission<br/>(new run = reset)"| WS
    PAGE -->|"POST /missions/{key}/waypoints<br/>replace all"| WS
  end
  subgraph BL["body-layer (holds a copy, read-only)"]
    CL["MissionInterpreterClient<br/>waypoint poll"]
    WL["WaypointList (belief state)<br/>points + DCS ground height"]
    LUA["Lua rules<br/>waypoint.get/count/fly_to<br/>mark.from_waypoint"]
    EV["route_updated event<br/>-> ack rule"]
    TER["terrain relay<br/>(same as mark heights)"]
  end
  WS -->|"GET /missions/{key}/waypoints"| CL --> WL
  WL --> LUA
  WL -->|"revision > 0 changed"| EV
  WL <-->|"land.getHeight per point"| TER
```

MI is the only writer (user: *"MI can delete / set flight waypoints ... user has no direct access"*).
body-layer pulls, as it already does for the reading; MI never pushes to body-layer (module
independence, MI-9 transport shape (a)). Mission-phase anchoring (`belief.mission_phase`,
`MissionReading.route`) is **not touched** (BL-B143).

### What happens when

```mermaid
sequenceDiagram
  participant DCS
  participant BL as body-layer
  participant MI
  participant Page as Brief page
  DCS->>BL: mission start (BL-15)
  BL->>MI: PUT /missions/{key} (existing)
  MI->>MI: new run: waypoint set = .miz route, revision 0
  BL->>MI: GET waypoints
  MI-->>BL: run r, rev 0, WP0..n
  BL->>BL: replace list, ask DCS ground heights — silent
  Page->>MI: Send (edited list)
  MI->>MI: same run, revision 1, source=sent
  BL->>MI: GET waypoints (poll)
  MI-->>BL: run r, rev 1
  BL->>BL: replace list, heights, fire route_updated
  BL-->>Page: (pilot hears) "Commander, updated briefing received"
  DCS->>BL: mission restart
  BL->>MI: PUT /missions/{key}
  MI->>MI: new run r+1: back to .miz route, rev 0
  BL->>MI: GET waypoints
  MI-->>BL: run r+1, rev 0 — replace, silent
```

### Waypoint record (mark structure + extra fields)

| field | from `.miz` (rev 0) | from Send | notes |
|---|---|---|---|
| `index` | 0..n, WP0 = first route point | page row order | 0-based everywhere |
| `x`, `z` | route point | resolved by page/MI | DCS-native, like a mark |
| `ground_y` | — | — | **body-layer** asks DCS `land.getHeight`, like a mark; `None` until answered |
| `label` | `place_name` | page Place | same role as a mark's label |
| `altitude_m`, `altitude_ref` | `alt`, `alt_type` (BARO/RADIO) | page | plan field only; never a look height (Finding 1) |
| `speed_mps` | `speed` | page (shown km/h) | plan field only |
| `tot` | empty | page, may stay empty | user: *"not used yet, leave empty"* |
| `notes` | empty | page free text | user: *"start empty, for me to write"* |
| `action` | empty | page free text | user: *"empty by default, my wording"* |
| `off_map` | computed in body-layer | computed in body-layer | outside the built region: held, but refused on use |

### Co-moving fields (MI-9's standing request)

| state | moves on mission start (new run) | moves on Send | moves on height answer |
|---|---|---|---|
| MI `run_id` | +1 | — | — |
| MI `revision`, `source` | 0, mission | +1, sent | — |
| MI `points` | `.miz` route | page list | — |
| body `applied (run_id, revision)` | new run, 0 | same run, new rev | — |
| body `points` | replaced | replaced | — |
| body `ground_y` per point | all cleared, re-asked | all cleared, re-asked | filled |
| pending height requests | old generation dropped | old generation dropped | removed |
| `route_updated` + ack | **no** | **yes**, once | no |

body-layer applies a set only when `(run_id, revision)` differs from what it last applied, and only
for the current mission key. A Send made before a restart belongs to the old run and is never
replayed (E7).

## Stages

### Stage 1 — MI owns the waypoint set (mission-interpreter)

- Route read carries `alt`, `alt_type`, `speed` per point (the parser already has them on
  `miz.tree.RoutePoint`).
- Per-key waypoint set in the service: `{run_id, revision, source, points}`; set to the `.miz` route
  at revision 0 on every `PUT /missions/{key}` (the existing run bump).
- `GET /missions/{key}/waypoints` and `POST /missions/{key}/waypoints` (replace-all, row cap and
  body cap reused from `nav-recompute`; finite-number checks; text fields length-capped).
- Brief page: **Send** button in the Navigation plan; edit mode gains Altitude (+BARO/RADIO), Speed
  (km/h), TOT, Notes, Action columns, all optional; a small "sent / not sent" marker.
- Checks: MI unit tests for the store, endpoints and the run reset; page by live test only.

### Stage 2 — body-layer holds the list (body-layer)

- `belief/waypoints.py`: `WaypointList` — immutable points, `replace(run_id, revision, points)`,
  `get(n)`, `count()`, a generation number. State, not mission memory (mission memory is
  append-only observation history; a waypoint list is a replaced plan).
- `MissionInterpreterClient`: a background waypoint poll for the current key (same worker shape as
  the route fetch; the interval is bookkeeping, not a behaviour tunable).
- Ground heights: generalise the mark elevation relay (`PendingMarkHeight`) to carry a waypoint
  point too; a new generation drops the old requests.
- Off-map flag from the built region (same check as `mark.add`).
- `route_updated` event: logged like `mission-start`; fired only for a changed `revision > 0`.
- Acknowledgement in a rule file (see U2).
- Checks: unit tests for replace/apply rules (same run newer rev, new run, stale run, wrong key),
  heights generation, the event firing only on Send.

### Stage 3 — using waypoints (body-layer rules and actions)

- Lua API, read-only: `waypoint.get(n)` (same keys as `mark.get` plus the extra fields),
  `waypoint.count()`, `waypoint.fly_to(n)`. No write functions (E8).
- `mark.from_waypoint(n, bearing, distance)` replaces the D10 stub: bounds `lo=0`, offset from the
  waypoint's `x`/`z` with the existing `mark_geometry` code, written as a new mark.
- `config/rules/waypoints.lua`: "scan waypoint N [radius R]" (ground height only; refused until
  known, as `scan_mark`), "fly to waypoint N" (reuses the fly-to-mark goal, heading only, no
  auto-advance; holds the point it started with even if the list changes, E9).
- `marks.lua`: the from-waypoint branch speaks "unable, no waypoint N" / "mark N".
- Speech reasons: "unable, no waypoint N", "unable, waypoint N off map", "unable, waypoint N
  height not known yet". Retire "no waypoints yet".
- Check that the speech slot hears **"waypoint zero"** (audio-adapter quantity parsing).
- Command map redraw (`/command-map`).
- Checks: rule tests with a fake list, WP0 throughout.

Stages 1 and 2 can be built in parallel once the endpoint JSON is fixed in Stage 1; Stage 3 needs
Stage 2.

## Decisions for the user

- **U1 — Do page edits survive a DCS restart?** Today a new MI run wipes the page's edit state
  (MI-9 U1). With that, after a restart both Petrovich *and* the page are back on the mission route,
  so "MI will resend if user so chooses" means re-editing. **Recommendation:** keep the page's edits
  across a restart of the **same** `.miz` (same key), so one press of Send restores them; Petrovich
  still reverts until Send. This changes MI-9's U1.
- **U2 — Where the acknowledgement line lives.** The rule engine has only `when.speech`.
  **Recommendation:** add a narrow `when.event("route_updated", handler)` with a closed set of one
  event name, and put the ack in `config/rules/briefing.lua`. It is the first slice of `[[BL-B95]]`'s
  triggers; the alternative is a plain text file under `body-layer/config/`, which is simpler but is
  not "rule file" as you put it.
- **U3 — Off-map waypoint after Send.** **Recommendation:** accept the list, ack as usual, refuse
  per use ("unable, waypoint 4 off map"). The alternative is to refuse the whole Send on the page.

## Risks

- Brief page JavaScript has no test harness; Send, the new columns and the restart behaviour are
  live-test only.
- "Waypoint zero" recognition is unproven until Stage 3 checks it.
- DCS ground height for ~10–20 points at once goes through the terrain channel that marks share;
  a burst at mission start must not starve the flight law's own terrain points.

## Goal-check trace (`alignment.md`)

| | how |
|---|---|
| E1 | Stage 1 rev 0 = `.miz` route, WP0 first point; Stage 2 load |
| E2 | Stage 1 replace-all POST; Stage 2 whole-list replace |
| E3 | Stage 2: event + ack only for `revision > 0`; mission-start load silent (Finding 2) |
| E4 | Stage 3 `lo=0`, "unable, no waypoint N" (Finding 3) |
| E5 | Stage 2 ground height; Stage 3 scan uses `ground_y` only (Finding 1) |
| E6 | Stage 3 fly-to reuses the mark goal, no auto-advance |
| E7 | Co-moving table: new run resets, old Send never replayed; U1 for the page side |
| E8 | Stage 3 read-only Lua API |
| E9 | Stage 3 fly-to holds its start point |
| E10 | Fields held and readable via `waypoint.get`; no behaviour uses them |
| Finding 4 (action) | settled: free text, empty by default |
