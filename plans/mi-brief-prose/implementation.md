### Implementation Summary

MI-8 Stages 0–3 of `plans/mi-brief-prose/plan.md`, implemented on `feature/mi-brief-prose`. Stages
4–6 are out of scope for this pass (not started).

### Files Changed

- `mission-interpreter/research/2026-12-08-pilot-brief-real-bytes.md` (new, Stage 0) — verifies
  the `pictureFileName<R|B|N>`/`mapResource`, `Follow`/`AttackGroup`/`Orbit` task shapes against
  the real CSAR mission; measures own-route and six other-flight geometries directly and records
  three places where the measured outcome disagrees with the plan's own worked table.
- `mission-interpreter/src/miz/reader.py` (Stage 1) — parses the optional `l10n/DEFAULT/
  mapResource` zip member; `_resolve_briefing_images` resolves `pictureFileNameR`/`B`/`N` through
  it into `RawMission.briefing_images` (side-letter keyed, filenames only).
- `mission-interpreter/src/miz/tree.py` (Stage 1) — `RawMission.briefing_images: Mapping[str,
  tuple[str, ...]]`, new required field.
- `mission-interpreter/src/filter/crew_available.py` (Stage 1) — `CrewAvailableMission.
  briefing_images: tuple[str, ...]`, own-side's own entry only (`_SIDE_LETTERS` map); also
  corrected a docstring claim carried over from the predecessor plan ("`kneeboard_images`'s
  existing unfiltered-but-side-scoped posture") — `kneeboard_images` is genuinely unfiltered, not
  side-scoped at all; the comment now says so.
- `mission-interpreter/src/filter/type_prior.py` (Stage 2) — `CoalitionTypePrior.has_manpads:
  bool`, a small keyword set (`"stinger"`, `"manpad"`, case-insensitive substring) walked alongside
  the existing `op_class` scan.
- `mission-interpreter/src/schema/threat_line.py` (new, Stage 2) — `build_threat_line`: every
  enemy-side `CoalitionTypePrior`'s categories + `has_manpads` → one sentence; falls back to the
  author's prose only when no enemy coalition yields any phrase.
- `mission-interpreter/src/filter/relevance.py` (new, Stage 3) — `is_relevant_flight`, the four
  tests (named-in-order, shared destination, operating-in-area, low-and-in-area);
  `PLAYER_BUBBLE_RADIUS_M` (copied, pinned). See "Deviations" below.
- `mission-interpreter/src/schema/briefing_facts.py` (Stage 3) — `WaypointTask` (new); `
  FriendlyWaypoint` gains `x`/`y`/`tasks`; `FriendlyFlight` gains `group_id`/`relevant`;
  `_build_friendly_flights` computes `relevant` via `filter.relevance.is_relevant_flight` for every
  known own-side flight (own route also built via the new shared `_build_waypoints` helper).
- `body-layer/tests/test_relevance_radius_pin.py` (new) — mirrors `filter.relevance.
  PLAYER_BUBBLE_RADIUS_M`'s own pin against `perception.association.PLAYER_BUBBLE_RADIUS_M`.
- Mechanical: every existing `RawMission(...)` test fixture (5 files) gained `briefing_images={}`
  for the new required field; `tests/fixtures/synthetic_mission.py` gained an opt-in
  `include_briefing_images` parameter (default `False`, so `test_miz_mission_key.py`'s pinned hash
  — which *does* hash `mapResource` when present — is unaffected); `tests/conftest.py` gained
  `REAL_CSAR_MISSION_DIR`/`zip_real_csar_mission`.

### Deviations from the plan (flagged, not silently resolved)

Found by measuring the real CSAR mission's own bytes (Stage 0's research note), not by inspection
of the plan text alone:

1. **A ground-start/landing waypoint is excluded from the operating-in-area and low-and-in-area
   tests** (`_GROUND_WAYPOINT_ACTIONS`: `"From Ground Area"`/`"From Parking Area"`/`"Landing"`).
   Without this, *every* own-side flight based at the same field as ownship trivially reads
   relevant through its own departure waypoint alone — ownship's own route starts at that field
   too, so the point is always within the bubble and at ground altitude. Discovered because the
   real Su-25 pair's `AttackGroup` task sits 16 km from ownship's route (correctly not relevant by
   that test), but its parking waypoint alone made it read relevant under a literal reading of the
   four tests — which would also have made the "low and in area" test nearly meaningless for any
   flight sharing a home field with ownship.
2. **A flight with fewer than two waypoints is excluded from the same two tests**, as a second
   line of defence for the parked-with-no-second-waypoint case (the real Mi-26, one waypoint).
   Either fix alone resolves that specific case; both together close the broader class.
3. **Not resolved, reported instead**: the real mission's Su-33 CAP pair orbits ~3.3 km from
   ownship's own route while flying a real `Orbit` task, so the "operating in the area" test reads
   `True` under the four tests exactly as written — the plan's own worked table says `False`. No
   guard changes this; `test_real_su33_cap_reads_relevant_despite_the_plans_own_table` asserts the
   measured outcome. Separately, the plan's own amended rationale for the Su-25 pair ("~4 km from
   the pickup") measures distance from the *target group's* actual position to the pickup — a
   distance this filter cannot read without breaking no-omniscience — not from the Su-25's own task
   waypoint to ownship's route (16 km, outside the bubble); `test_real_su25_attack_task_reads_
   not_relevant_despite_the_plans_amendment` documents this too.

### Other, smaller deviations from the plan's literal sketch

- `is_relevant_flight`'s signature takes `flight_waypoints: tuple[FriendlyWaypoint, ...]` rather
  than a whole `flight: FriendlyFlight` — the geometry tests only ever need the waypoints, and
  passing a bare tuple avoids constructing a placeholder `FriendlyFlight` before the one real
  object exists in `_build_friendly_flights`.
- `own_task_place` is wired as `None` from `build_briefing_facts` for this pass — resolving the
  author's task text to a named place is Stage 4 scope (fixed-target naming), not built here; the
  shared-destination test still works via the position-proximity fallback.

### Tests Added

- `mission-interpreter/tests/test_reader.py` — `test_synthetic_fixture_with_no_map_resource_
  yields_empty_briefing_images`, `test_synthetic_fixture_with_map_resource_resolves_briefing_
  images`, `test_reads_real_csar_mission_briefing_images` (skip-guarded, real file).
- `mission-interpreter/tests/test_filter.py` — `test_briefing_images_scoped_to_own_side`.
- `mission-interpreter/tests/test_filter_type_prior.py` — three `has_manpads` tests.
- `mission-interpreter/tests/test_schema_threat_line.py` (new) — 8 tests covering the phrase
  table, MANPADS wording, own-side exclusion, fallback, and the hidden-enemy-units invariant.
- `mission-interpreter/tests/test_filter_relevance.py` (new) — 25 tests: the four tests pinned
  with boundary-exact synthetic coordinates (body-layer's own `test_association.py` convention),
  the two documented guards (including one isolating the ground-action fix from the length guard),
  the real CSAR mission's six flights (three matching the plan's table, three documenting the
  measured discrepancy), and the `PLAYER_BUBBLE_RADIUS_M` pin.
- `body-layer/tests/test_relevance_radius_pin.py` (new) — the mirrored pin.
- `mission-interpreter/tests/test_schema_briefing_facts.py` — `test_friendly_flights_carry_
  group_id`, `test_friendly_flights_with_no_route_are_never_relevant`, `test_friendly_flight_
  near_own_route_is_relevant` (end-to-end wiring).

### Checks

**mission-interpreter/:**
- `ruff format --check`: pass
- `ruff check`: pass
- `mypy src` (strict): pass, 45 source files
- `pytest -q`: 268 passed, 5 skipped (skips are the pre-existing gitignored-real-sample-mission
  guards — confirmed present but empty in this worktree, same for every other subproject test
  depending on `win-mac-sync/`)
- `.claude/scripts/fast-tests.sh mission-interpreter`: 187 passed, 5 skipped

**body-layer/:**
- `ruff format --check` / `ruff check` (new file): pass
- `mypy src` (strict): pass, 102 source files
- `.claude/scripts/fast-tests.sh body-layer`: 1 passed (the new pin test)

All new tests confirmed passing **by name** in unfiltered `-v` output (not via `-k`), per the
project's "a counterfactual is evidence only if you ran it" rule — see the `test_filter_relevance.py`
and `test_schema_briefing_facts.py` `-v` runs during this session.

### Notable Discoveries

- The real CSAR mission's own measured geometry disagrees with the plan's own worked table for
  three of its six other-side flights (parked Mi-26, Su-33 CAP, Su-25 AttackGroup pair) — see
  "Deviations" above and the Stage 0 research note. Two were fixable with a principled, narrow
  guard; one (Su-33) is reported as an open discrepancy rather than resolved with an invented fifth
  test.
- `filter/crew_available.py`'s own module docstring, inherited from the predecessor plan, claimed
  `kneeboard_images` has an "unfiltered-but-side-scoped posture" — reading the actual code shows
  it is genuinely unfiltered (no side scoping at all, by design: it's a flat zip-path list with no
  side attached in the file). Corrected the comment in this pass's own docstring addition rather
  than leaving the stale claim beside new, correct text.
- `FriendlyWaypoint`/`FriendlyFlight` had no position/task/group-id fields at all before this
  stage — `_build_friendly_flights` only ever built display-facing fields (place name, altitude,
  speed, ETA, action). Adding the geometry Stage 3 needs required a parallel `_build_waypoints`
  helper (replacing the inline waypoint-building in `_build_friendly_flights`, now shared with
  ownship's own route) and a new `_parse_waypoint_tasks` reader over each route point's raw task
  list — plumbing Stage 4's own grouping work will also need, per the plan's own note that it
  should reuse this walk rather than re-parsing.
