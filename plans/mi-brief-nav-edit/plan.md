# MI brief page — editing the Navigation plan: plan

DCS World video game add-on (Mi-24P), single-player. Branch `feature/mi-brief-nav-edit`.
Inputs: `plans/mi-brief-nav-edit/explore-notes.md`, `plans/mi-brief-nav-edit/alignment.md`
(verdict CONCERNS, both open-assumption findings resolved below).

### Goal

Let the pilot edit his own navigation plan (add/delete/move waypoints, retype a position or
place name) on the MI brief page, with course/distance recomputed the same way the read-only
table already computes them, so his kneeboard and — once Stage 2 sends it — Petrovich's own
knowledge of the route, agree on the plan actually being flown rather than the mission author's.

### Already on file (not re-derived here)

- `renderNavTable` (`mission-interpreter/static/index.html:264`) and `_nav_table`
  (`mission-interpreter/src/schema/pilot_brief_page.py:879`) already key the table by waypoint
  (`index/place_name/true_bearing_deg/distance_m/mgrs`), one row per waypoint WP0..N, course/
  distance being the *arriving* leg. Stage 1's edit-mode table reuses this exact row shape.
- `NavLeg`/`_build_nav_table` (`mission-interpreter/src/schema/briefing_facts.py:105,582`): true
  bearing is a planar `atan2(dy, dx) % 360` over DCS's own `x`/`y` route-point fields (no geodesy,
  no MGRS math) — this is the formula Stage 1's recompute must call unchanged, not reimplement,
  for E3 (no drift on Edit→Done with no change).
- `_route_point_name`/`_mgrs_from_world_ref` (same file, `:482`, `:565`): the "append a place
  name within 400 m" rule and the "MGRS already on `world_ref.position`" rule the edit's own
  blank-Place lookup and MGRS-for-display reuse verbatim.
- World-model already has `wgs84_to_mgrs` (`world-model/src/coordinates/mgrs.py`) and
  `wgs84_to_dcs`/`dcs_to_wgs84` (`world-model/src/coordinates/__init__.py`) — **the inverse,
  MGRS-string → lat/lon, does not exist yet.** This is the one real gap Stage 1 has to fill, see
  Affected Modules.
- `RunManager.announce_mission_start` (`mission-interpreter/src/service/runs.py:226`) already
  fires on **every** `PUT /missions/{key}`, "reused or new, hot or cold" — this is the event that
  means "a new MI run," even for an unchanged `.miz` (same mission key). There is currently no
  field that changes across two such calls for the same key; Stage 1 adds one (see Decision U1).
- `MissionReading.route` (`body-layer/src/belief/briefing.py:113`, `CompactRoutePoint`:
  `index/x/y/place_name`) is the route body-layer already holds from MI — the home Stage 2's
  "his knowledge of the waypoints" belongs in (alignment.md Finding 3, open assumption 3). Not
  touched this stage.

### Affected Modules / Files

**World-model** (new capability: MGRS string → DCS position, the missing inverse):

- `world-model/src/coordinates/mgrs.py` — add `mgrs_to_wgs84(mgrs: str) -> tuple[float, float]`,
  the inverse of `wgs84_to_mgrs`: parses a **full** `"<zone><band> <square> <easting5>
  <northing5>"` string (zone/band/square already resolved — this function takes no context,
  that is the caller's job, see below) via the same `pyproj` UTM transformer, band/column/row
  letters inverted back to a zone/hemisphere. Raises `ValueError` on a malformed string or a
  zone/band outside the UTM range, same posture as `wgs84_to_mgrs`'s own range check. New test:
  round-trip `wgs84_to_mgrs` → `mgrs_to_wgs84` against the module's existing control points,
  inverts within a metre.
- `world-model/src/api/server.py` — new route `GET /mgrs_to_position?mgrs=<full-mgrs>&theatre=
  <theatre>`: `mgrs_to_wgs84` then the already-existing `coordinates.wgs84_to_dcs(theatre, lat,
  lon)` → `{"x": ..., "z": ...}`. **Out-of-theatre refusal reuses existing machinery, not a new
  bound**: `store.reader.feature_layer_bbox(conn, kinds=None)` (already used for "the overall
  bbox spanning every feature of one of `kinds`") gives the built region's own bbox; a resolved
  `(x, z)` outside it by more than a fixed margin (a first cut, e.g. 20 km — the pilot broadcasts
  from inside the built region, never from off its edge) is a `400` with a clear reason, same
  shape `_require_float`'s callers already return. Wired into both the single-theatre and
  `world_model_dir` handler factories, mirroring `/line_of_sight`'s existing dual registration.
- `mission-interpreter/src/world_enrich/world_model_client.py` — `WorldModelClient.
  get_mgrs_to_position(mgrs: str) -> tuple[float, float]`, same `WorldModelClientError`-raises-
  on-any-failure posture as every other method here (a parse/out-of-region failure is a real
  caller error, never a degraded `None`).

**Mission-interpreter** (the stateless recompute endpoint and its own MGRS-text handling):

- `mission-interpreter/src/schema/briefing_facts.py` — factor `_build_nav_table`'s leg math out
  into a small pure function (`_leg_bearing_distance_m(start_x, start_y, end_x, end_y) -> tuple[
  float, float]`) that both `_build_nav_table` and the new recompute endpoint call — the one
  change that actually guarantees "lookup-only, nothing drifts," per the explore notes' own
  framing.
- `mission-interpreter/src/nav_edit/mgrs_input.py` (new) — `complete_mgrs(raw: str,
  context_mgrs: str | None) -> str | None`. Accepts exactly the three forms named in the explore
  notes (`"37S BV 51234 33456"`, `"BV 51234 33456"`, `"51234 33456"` — **5+5 digits always**,
  zone/band and/or 100 km square optionally omitted and filled from `context_mgrs`, itself
  already a complete, previously-resolved MGRS string). Any other shape (4/6/8-digit, no spaces,
  garbage) returns `None` — refused, never guessed-at ("sane values, always"; this also answers
  the vignette's own worry in alignment.md: a short form is refused, never silently reinterpreted
  as 10-digit).
- `mission-interpreter/src/service/nav_edit.py` (new) — `recompute_nav_table(waypoints, wp0,
  world_client) -> list[NavEditRow]`. `waypoints` is the ordered, client-submitted list of
  non-WP0 rows (`place_name: str | None`, `mgrs: str | None`); `wp0` is the stored route's own
  first point (`store.load_route(key)`, read-only, never itself editable). Walks the list once:
  for each row, `complete_mgrs` against the **nearest preceding row that resolved successfully**
  (not strictly the adjacent row — a bad row must not cascade shorthand-completion failures to
  every row after it; falls back to `wp0`'s own MGRS for the first row), then `world_client.
  get_mgrs_to_position`. A row that fails either step gets `error: str`, no `x`/`z`; the two legs
  touching it render `"—"` (same empty-state convention `static/index.html` already uses for
  `None`/non-finite), everything else in the table still computes. Blank `place_name` on a
  resolved row calls `world_client.get_describe_position` once and reuses `briefing_facts.
  _route_point_name` verbatim (not reimplemented) for the same within-400 m rule the read-only
  table already applies.
- `mission-interpreter/src/service/server.py` — new route `POST /missions/{key}/nav-recompute`:
  reads the body (the client's current edited array), calls `recompute_nav_table`, returns the
  same row shape `_nav_table` already produces (`index/place_name/true_bearing_deg/distance_m/
  mgrs`) plus `error: str | None` per row. **Stateless and lookup-only** — writes nothing to
  `route.json`/`understanding.json`; called on every edit, purely for display.
- `mission-interpreter/src/service/runs.py` — `RunManager` gains `_run_seq: int` (same lock as
  `_records_lock`), incremented in `announce_mission_start` on every call; `current_run_seq() ->
  int`. This is the "a new MI run of the same `.miz` also wipes the edits" signal (Decision U1).
- `mission-interpreter/src/service/server.py`'s `_handle_get_brief_current` — adds `page["run_
  id"] = manager.current_run_seq()` beside the existing `page["key"]`.
- `mission-interpreter/static/index.html` — the edit-mode UI itself:
  - Edit/Done toggle, top-right of the Navigation plan card only (not global).
  - Edit-mode table: Place/MGRS become `<input>`s; a trash button at each row's right edge
    (absent on WP0); a thin separator line between every pair of rows **and after the last row**
    carries a "+" that inserts a blank row there — never the line above WP0.
  - Local edit-state array, one entry per non-WP0 waypoint: `{place_name: string | null, mgrs:
    string | null, edited: bool}` — **distinct from the server-sent `nav_table`**, per MI-8's own
    "an edited value distinct from what was read from the file" requirement (serves Stage 2's
    "data shape must already serve it" instruction).
  - On every change (debounced ~400 ms, or on blur/structural edit) → `POST /missions/{key}/
    nav-recompute` with the whole current array (not just the touched row — an insert/delete
    shifts every later index, and E2 requires both touching legs to update) → re-render course/
    distance/MGRS from the response. The browser never computes a bearing or converts an MGRS
    itself.
  - Edited/added rows carry the `edited` flag as a subtle visual marker (small left-border accent
    — E7 / goal-check answer 5).
  - Toggling Edit → Done with nothing typed never calls `nav-recompute` at all (nothing changed
    in the local array) and the table stays exactly the server-sent `nav_table` — E3 holds
    structurally, not by a separate "did anything change" check.
  - **Persistence**: `localStorage["nav-edit:" + page.key + ":" + page.run_id]`. See Decision U1.

### Design Overview (diagrams)

```mermaid
flowchart LR
  subgraph Browser["Pilot's browser — static/index.html"]
    EditState["edit-state array\n{place_name, mgrs, edited} per WP>0"]
    LS[("localStorage\nkey = mission_key : run_id")]
  end
  subgraph MI["Mission Interpreter service :7802"]
    Current["GET /brief/current\n(+key, +run_id)"]
    Recompute["POST /missions/key/nav-recompute\nstateless, lookup-only"]
    RouteJSON[("route.json\nunchanged by Stage 1\n(WP0's x/y, read-only)")]
  end
  subgraph WM["World-model API"]
    MgrsToPos["GET /mgrs_to_position\n(new)"]
    DescribePos["GET /describe_position\n(existing)"]
  end

  Current -- "key, run_id, as-read nav_table" --> Browser
  Browser -- "load/save" --> LS
  Browser -- "edited waypoints" --> Recompute
  RouteJSON -. "WP0 position (context only)" .-> Recompute
  Recompute -- "full/partial MGRS" --> MgrsToPos
  Recompute -- "x,z for blank Place" --> DescribePos
  MgrsToPos -- "x,z or 400 refused" --> Recompute
  DescribePos -- "place/within 400m" --> Recompute
  Recompute -- "recomputed rows + per-row error" --> Browser
```

```mermaid
stateDiagram-v2
  [*] --> AsRead: GET /brief/current (key, run_id)
  AsRead --> Restored: localStorage has key:run_id
  AsRead --> Clean: nothing stored for key:run_id
  Restored --> Editing: Edit
  Clean --> Editing: Edit
  Editing --> Editing: row add/delete/MGRS or Place change\n(debounced nav-recompute)
  Editing --> Saved: Done (writes localStorage)
  Saved --> Editing: Edit
  Saved --> Clean: new PUT /missions/key\n(run_id increments, old entry orphaned)
```

### Implementation Plan

1. **World-model**: `mgrs_to_wgs84` + round-trip tests against existing control points; `GET
   /mgrs_to_position` wired into both handler factories, with the bbox-margin refusal; `mypy
   --strict`/`ruff`/`pytest` for world-model.
2. **Mission-interpreter plumbing**: `_leg_bearing_distance_m` factored out and reused by
   `_build_nav_table` (regression-test that the read-only table's numbers are byte-identical
   before/after the factor); `mgrs_input.complete_mgrs` with a table-driven test over the three
   accepted forms plus the refused shapes; `WorldModelClient.get_mgrs_to_position`.
3. **`nav_edit.recompute_nav_table` + `POST /missions/{key}/nav-recompute`**: unit tests over a
   synthetic route — a clean edit, a bad-row-doesn't-cascade case, a blank-Place lookup, an
   out-of-theatre refusal. `RunManager.current_run_seq()` + `run_id` on `GET /brief/current`.
4. **Static page** (*main-loop amendment 2026-12-10, from the plan check's Finding 1, E6*: a row
   whose `error` is set renders that error text on the row and a distinct field state, so a
   refused MGRS never looks like a row merely not yet recomputed): edit-mode rendering, local edit-state array, debounced recompute call,
   trash/`+`/toggle wiring, `localStorage` load/save keyed by `key:run_id`. No server test covers
   this — manual/live check against a real mission (see Risks).
5. **Validate correctness**: a live flight check against a real mission — insert a waypoint,
   delete one, retype an MGRS in each of the three forms, refresh the browser, re-`PUT` the same
   `.miz` and confirm the edit is gone.
6. **Refine**: Reviewer pass, then Security/Performance per the batch cadence (page rendering +
   a bounded lookup call, same posture MI-8/mi-brief-comms-format already took — likely no
   dedicated performance pass needed, confirm at that point).

### Risks & Unknowns

- **The bbox-margin out-of-theatre check (world-model) is a first cut (20 km), not measured** —
  flag in the commit/plan, same posture as every other "first cut, not independently re-measured"
  constant this subproject already carries.
- **No automated test exercises `static/index.html`'s own JS** (this project has no browser test
  harness) — Stage 1's edit-mode UI is correctness-tested live, same posture MI-8's own
  `renderComms`/`renderNavTable` additions already took.
- **A `localStorage` entry outlives its run and is never actively pruned** — accepted as
  Stage-1-proportionate dead storage, not a leak that matters at this scale (one pilot, one
  browser, a handful of keys per sortie).
- **4/6/8-digit MGRS forms are refused, not degraded to a wider box** — if the pilot genuinely
  wants to type a coarse grid off a zoomed-out F10 map, Stage 1 does not support it; flagged, not
  built, since only 5+5-digit forms were named in the explore notes.

### Second-order effect

Stage 1 adds no new fact anywhere outside the browser — `route.json`, `understanding.json`, and
`mission_reading.route` are all untouched, so nothing downstream (`BL-7`'s phase anchoring,
`BL-B143`) is affected yet. It does **narrow** Stage 2's own design space usefully: the edit-state
shape (`edited` flag, ordered waypoint list distinct from "as read") is now a real, working data
shape Stage 2 can send as-is, rather than something Stage 2 would have had to invent from
scratch.

### Decisions Requiring User Input

**Settled 2026-12-10 (user, verbatim, after the diagram review artifact):** *"U1 - approved / U2 -
approved / U3 - approved / diagrams ok"*. All three are built as recommended below.

- **U1: Edit persistence — `localStorage` keyed by `(mission_key, run_id)`, not server-side
  storage, and not mission-key-alone.** Recommend: as designed above. Why: alignment.md's
  Finding 1 — keying by mission key alone means re-running MI on an unchanged `.miz` brings old
  edits back, which the user's own answer ("New run of MI - no") rules out; `run_id` (a new
  counter bumped on every `PUT /missions/{key}`, "reused or new, hot or cold") is what makes
  "same file, new run" distinguishable at all, since the mission key itself does not change.
  Server-side storage was considered and rejected for Stage 1: it would need a new store, a
  cleanup story, and a reconciliation question the user has explicitly said to defer to Stage 2
  ("ask again when send is implemented") — `localStorage` needs none of that and matches "changes
  only affect html view."
- **U2: Out-of-theatre refusal reuses `store.reader.feature_layer_bbox` with a margin, rather
  than a central-meridian/zone sanity check.** Recommend: the bbox reuse. Why: it is existing,
  already-tested machinery ("do not reinvent the wheel"); a zone-based check would need its own
  new per-theatre table and would not catch a point that resolves to a plausible zone but lands
  far outside the actually-built region (e.g. the wrong 100 km square typed by mistake, still
  inside Syria's UTM zone).
- **U3: 4/6/8-digit MGRS forms (zoomed-out F10 map precision) are out of Stage 1's scope,
  refused rather than widened.** Recommend: as designed. Why: alignment.md's own reading of the
  explore answer ("Only 5+5-digit precision was named") — flagging in case the pilot's actual F10
  usage makes this a real gap worth a quick follow-up rather than "later."

Stage 2 is outline-level only; its own decisions (route-write transport between MI and
body-layer, the ack-phrase file, the named-event mechanism) are listed in Risks/Open Questions
below rather than numbered `U`s, since nothing here commits to building them yet.

### Stage 2 — outline, not to be built

- **Send**: the page POSTs the final edited-and-resolved waypoint list somewhere; Petrovich's own
  knowledge is `MissionReading.route` (`body-layer/src/belief/briefing.py`), which MI cannot write
  into directly (module independence: MI has no channel to body-layer; body-layer only ever
  *pulls* from MI via `MissionInterpreterClient`). Two shapes were visible, neither chosen here:
  (a) the page sends to MI, MI stores it as the key's new current route, and body-layer's next
  poll notices a changed route (needs a new "changed" signal — `GET /readings/{key}` has none
  today); (b) the page sends straight to body-layer (a new, small HTTP route on `body.py`,
  bypassing MI for this one write). **Open question for Stage 2's own plan**, not resolved here.
- **Acknowledgement text** ("Commander, updated briefing received") in a rule/config file the
  user can edit. BL-17's Lua rule engine is parked; recommend (when Stage 2 is actually planned)
  a small dedicated file under `body-layer/config/` (mirrors `config/defaults.toml`'s own
  generated-but-editable posture) over either waiting on BL-17 or overloading the effector-
  sequence `petrovich-says` grammar, which is about switch rows, not free-standing speech.
- **Named event**: a new trigger (`route-updated` or similar), logged the same way `mission-
  start`/`attack-run-start` already are, for a future BL-17/BL-B95 rule to `listen()` to — no
  rule exists yet, nothing behavioural beyond the log + the spoken ack.
- **Mission-phase waypoint-index shift** (alignment.md's own open assumption, carried forward
  unresolved): `belief.mission_phase`'s `waypoint_index` anchoring will need to re-anchor by
  place rather than raw index once a route can be edited mid-mission — today this only affects a
  `get_situation` ranking tie-breaker, so low-urgency, but real.
- **Mission-restart reconciliation** (alignment.md Finding 2): deliberately deferred — "ask again
  when send is implemented" (user). Whether Petrovich keeps the sent route, reverts to the
  mission's own on a DCS restart, or the page tells the pilot he needs to send again, is an open
  question for that stage, not a default to pick now.
- **Once Stage 2 is actually architected**: `BriefingState`/`MissionReading` is exactly the kind
  of multi-field state this project's own process flags for a Co-moving Fields table (`phase`,
  `cold`, `resolving_since_wall`, the new route field all moving together across a Send/restart
  transition) — build that table before writing Stage 2's own plan, not after.
