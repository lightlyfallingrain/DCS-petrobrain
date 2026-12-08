### Performance Review

Batch: Stages 0–6 plus the comms/NDB-verbatim required fix · `a4b98dab..12a6c162`
(branch `feature/mi-brief-prose`)

Context: Petrobrain is a hobby add-on for the DCS World flight-simulation video game; this review
concerns an offline, pre-mission desk tool (the pilot-brief LAN page) and a simulated mission file,
not real hardware.

Budget for this subproject (no per-poll path exists anywhere in mission-interpreter — carried
forward from `project_mission_interpreter_offline_performance.md`): wall-clock the pilot waits
through at the desk, not a hot-path tick budget. World-model's `describe_position` is the one
expensive primitive this stage calls into, measured elsewhere at **136.8 ms mean / 497.7 ms p95**
against the real syria-full store (`world-model/research/2026-10-05-performance-review.md` finding
2, cited not re-derived).

### Measurements (real CSAR mission, this pass)

Zipped `win-mac-sync/from-windows/mission-files/mi-24-syria-csar/` into a temporary `.miz` and ran
`miz.reader.read_miz` against it directly (read-only, nothing committed):

| quantity | measured |
|---|---|
| own-side (`red`) vehicle/ship groups (→ 1 `describe_position` call each, unconditional, `_build_friendly_ground`) | **5** |
| own-side non-ground/ship groups (→ 1 `FriendlyFlight` candidate each, no `describe_position` unless an `AttackGroup`/`EngageTargets` target resolves to `category == "static"`) | **459** (helicopter 5, plane 3, **static 451**) |
| ownship's own route length (→ nav-table legs, 1 `describe_position` call each via `_mgrs_for`) | 2 waypoints → **1 leg** |

### Findings

#### `_mgrs_for` re-fetches a coordinate MI-2 already enriched

- **Location:** `schema/briefing_facts.py::_build_nav_table` (per nav leg) and
  `::_build_friendly_ground` (per own-side vehicle/ship group), both via `_mgrs_for(world_client,
  x, y)` → `world_client.get_describe_position(x, y)`.
- **Risk:** This is a genuine redundant query, not a hypothetical one. Traced both call sites
  against `world_enrich/enrich.py`:
  - `_build_nav_table` calls `_mgrs_for(world_client, end.x, end.y)` where `end =
    points[index+1].point` — but `points[index+1]` is an `EnrichedRoutePoint` whose
    `.world_ref.position` is **already** the raw `GET /describe_position` JSON for that exact
    `(x, y)` (`enrich.py:121-123`, built from the identical coordinate). The `mgrs` field this code
    wants is already sitting in `points[index+1].world_ref.position.get("mgrs")`.
  - `_build_friendly_ground` calls `_mgrs_for(world_client, unit.x, unit.y)` where `unit =
    raw_group.units[0]` — but `EnrichedGroup.world_ref` for that same group was built from
    `first_unit.x, first_unit.y` (`enrich.py:104`), i.e. the same unit's same coordinate, during
    MI-2's own enrichment pass.
  - No caching exists in `WorldModelClient.get_describe_position` (plain `urllib.request` call,
    checked directly) to absorb this for free.
  - On the real CSAR mission this costs **6 avoidable `describe_position` calls** (1 nav leg + 5
    ground groups) ≈ 820 ms of the pilot's desk wait at the measured mean, on top of calls this
    pass's siblings need anyway. That is not alarming on *this* mission (a 2-waypoint ownship route,
    5 ground groups) — but both counts are mission-specific, not bounded by this code: a longer
    transit (common for a CSAR/strike profile — a 10-20-leg route is unremarkable) or a denser
    ground-forces mission (more than 5 vehicle/ship groups) scales this linearly and for free, since
    the fix touches already-fetched data, not a query that has to run at all.
- **Action:** NOW — the fix is strictly cheaper than the code already written (read a field off an
  object already in hand vs. construct and parse an HTTP request), so there is no tradeoff to weigh.
- **Mitigation:** `_build_nav_table`: replace `_mgrs_for(world_client, end.x, end.y)` with reading
  `points[index + 1].world_ref.position.get("mgrs")` directly (same `isinstance`/non-empty guard
  `_mgrs_for` already applies, just without the network round trip). `_build_friendly_ground`:
  same substitution against `group.world_ref.position.get("mgrs")` (the `EnrichedGroup` already in
  the loop, not `raw_group`). `_mgrs_for` itself can likely be deleted once both call sites stop
  constructing a fresh lookup — worth checking for a third caller before removing it outright.

#### 451 static-category groups become `FriendlyFlight` candidates on every own-side scan

- **Location:** `schema/briefing_facts.py::_build_friendly_flights` — the `members` build-up loop
  has no category filter at all (`if ownship_group... continue` / `if not group.group.units:
  continue` are the only skips), so every own-side group with at least one unit — including DCS
  `category == "static"` scenery objects, which can never fly a route or carry an order — becomes a
  `(Group, waypoints)` member, flows through `_follow_leads`, and gets a full `FriendlyFlight`
  dataclass built and stored on `understanding.json`.
- **Risk:** Not a hot-path or per-poll concern (this runs once, pre-mission), and the per-item cost
  is trivial — a static group's `route` is `None`, so `_build_waypoints` returns `()` immediately and
  `is_relevant_flight` short-circuits on `len(flight_waypoints) < 2` without touching any geometry.
  Measured: 451 of the CSAR mission's 459 candidate "flights" are static scenery, 5 helicopter + 3
  plane are the only ones a pilot would recognise as a flight at all. The real cost is **data
  volume**, not CPU: 451 near-empty `FriendlyFlight` records get serialized into `understanding.json`
  and held in memory for the lifetime of the reading, scaling with however many static objects a
  mission's author placed on the own side (Syria missions commonly place dozens to low hundreds for
  scenery/city dressing) — linear in group count, consistent with the project's "scale roughly
  linearly" constraint, but it is linear in the *wrong* count: a quantity that has nothing to do
  with how many flights exist to show the pilot.
- **Action:** MONITOR, not NOW. It costs microseconds of CPU and a few hundred KB of JSON on this
  mission, well inside "process in minutes" — this is not a budget violation today, and the plan's
  own posture ("code owns facts; the page filters, the data doesn't") deliberately keeps every
  known own-side entity in the stored data regardless of relevance. Flagging it here rather than
  fixing it myself because the shape of a fix (a category filter in `_build_friendly_flights`, or an
  earlier filter in `filter/crew_available.py`) is a scope/correctness call for the Reviewer/
  Architect, not a performance one — "a static object is not a flight" is a modelling question I
  should surface, not silently resolve as a perf patch. Worth a look if a much denser mission (or
  the whole-theatre successor to this pipeline) is ever exercised and `understanding.json` size
  becomes a concern in its own right.

#### `GET /brief/<key>/images/<n>.png` reopens the `.miz` zip per request

- **Location:** `service/server.py::_handle_get_brief_image` — `with zipfile.ZipFile(miz_path) as
  archive: data = archive.read(member)`, opened fresh on every request.
- **Risk:** Low. This is a human loading a page once (no `setInterval`/poll in `static/index.html` —
  confirmed by reading the file: the one `fetch("/brief/current")` call runs once on load, with no
  re-fetch loop), requesting at most a handful of images (the CSAR mission's own 5 red-side
  filenames; `pictureFileNameB` was empty). Re-opening a small zip to stream one already-small-sized
  member (plan: "a few hundred KB") a handful of times per page view is not a budget risk under any
  of this project's stated constraints — there is no poll loop here to amplify it, and it is not
  called from any per-tick path.
- **Action:** MONITOR. Not worth the complexity of a server-side zip handle cache or image cache for
  a single-user LAN page loaded once per mission; would become worth revisiting only if a future
  change adds a refresh/poll loop to the page or the briefing images grow to counts/sizes well past
  "a few hundred KB."

#### Serialized `world_model_client` enrichment calls (carried forward, unchanged by this batch)

- **Location:** `world_enrich/enrich.py::enrich_mission` and friends — already identified in
  `project_mission_interpreter_offline_performance.md` (2026-10-16 pass): fully serialized, no
  thread pool, no batch endpoint on world-model's server side.
- **Risk:** Unchanged by this batch — this plan adds callers (`_bullseye_name`, the two redundant
  `_mgrs_for` sites above, `_target_place_name`) on top of the existing enrichment walk, but does
  not change its serialized nature, and the new calls this pass adds beyond the two redundant ones
  are small in count (1 bullseye + conditional target lookups).
- **Action:** MONITOR (unchanged verdict from the prior pass) — still no measured real-mission
  enrichable-item count large enough to justify the thread-pool fan-out that pass already named as
  the cheap fix if ever picked up.

#### Relevance geometry (`filter/relevance.py`) and friendly-ground nearest-waypoint scan

- **Location:** `is_relevant_flight`/`is_point_relevant_to_route` (point-to-polyline over own route
  legs, called once per candidate flight/ground group) and `_nearest_own_waypoint_index` (plain
  linear scan over own route per ground group).
- **Risk:** None credible. Pure in-memory `math.hypot`/`math.atan2` arithmetic, no I/O, bounded by
  `own_route` length (2 waypoints on CSAR, unlikely to exceed a few dozen on any realistic mission)
  times candidate count (459 flights + 5 ground groups here) — worst case low tens of thousands of
  floating-point operations, sub-millisecond total. No per-request allocation pattern beyond small,
  one-time tuples; no batching concern since there is nothing to batch.
- **Action:** none needed.

#### body-layer

- No source change in this batch (`git diff a4b98dab..12a6c162 -- body-layer` is test-only:
  `test_relevance_radius_pin.py`, a pinning test with no runtime path). Confirms the task's own
  framing — nothing per-poll was touched.

### Verdict

**NEEDS MITIGATION** — one required fix (the redundant `_mgrs_for` double-fetch in
`_build_nav_table`/`_build_friendly_ground`, "Findings" above): small, clearly bounded, and the
mitigation is strictly cheaper than the code already written, but it is a real, measured redundant
query against an expensive primitive (136.8 ms mean/call), not a hypothetical one, so it does not
clear as MONITOR. Per root `CLAUDE.md`'s "A change request from Security or Performance Reviewer
re-enters the loop": this re-enters as Implementer → Reviewer (review of the fix) → DoD, not a
direct main-loop patch. Everything else in this batch is APPROVED or APPROVED — MONITOR as noted
per finding above; none of the MONITOR items block this fix from landing on its own.
