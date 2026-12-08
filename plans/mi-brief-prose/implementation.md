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

---

## MI-8 Stages 4–6 (this pass, 2026-12-08, `feature/mi-brief-prose`)

Implements `plans/mi-brief-prose/plan.md` Implementation Plan items 4–6 on top of the already-
reviewed (APPROVED) Stages 0–3. Worktree started a strict ancestor of the tip (`5d652688`),
fast-forwarded cleanly — no conflict, no workaround needed.

### Files Changed

- `mission-interpreter/src/miz/tree.py` — `find_group_by_id(mission, group_id)`: scans every
  coalition/country/category of the **unfiltered** `RawMission` (never `CrewAvailableMission`/
  `EnrichedMission`) for one group by id — the one way to resolve an attack-task's target group
  even when it is on a side `filter.crew_available` has already dropped entirely.
- `mission-interpreter/src/filter/relevance.py` — `is_point_relevant_to_route(x, y, own_route)`:
  the bare proximity-to-polyline test `_shares_destination`/`_operates_in_area` already compute
  internally, exposed (not duplicated) for Stage 4's friendly-ground relevance test.
- `mission-interpreter/src/schema/briefing_facts.py` (Stage 4) — `NavLeg.to_mgrs` (Stage 6, carried
  here since `_build_nav_table` needed `world_client` anyway); `FriendlyFlight.mission_label`/
  `target_place_name`; new `FriendlyGround` dataclass + `BriefingFacts.friendly_ground`;
  `_build_friendly_flights` now folds a `Follow`-linked own-side group into the group it follows
  (`_follow_leads`, one hop, cycle-guarded) before building `FriendlyFlight`s, and resolves each
  flight's attack-task target's place name only when `find_group_by_id(raw, ...).category ==
  "static"` (`_target_place_name`); new `_build_friendly_ground` (every own-side `vehicle`/`ship`
  group `filter.crew_available` already keeps, `relevant` via `is_point_relevant_to_route`,
  `nearest_waypoint_index` via a plain nearest-point scan).
- `mission-interpreter/src/miz/weapon_short_names.py` (new, Stage 5) — `short_weapon_name`: a
  documented regex parse over `miz.weapon_names.WEAPON_NAMES`'s long names (rocket pod, single-
  round launcher, missile pod, cluster-dispenser shapes; a small GUV-pod override table). **Not
  appended to `weapon_names.py` itself** — `tools/generate_weapon_names.py` overwrites that whole
  file on regeneration (confirmed by reading its own `main()`), so anything added there would be
  silently destroyed the next time someone regenerates the table. A one-line note was added to that
  tool's own docstring pointing at this module, per the plan's own Risks section ("worth a note in
  `generate_weapon_names.py`").
- `mission-interpreter/src/service/briefing_text.py` — `_loadout_items` now calls
  `short_weapon_name` instead of `weapon_name` (Stage 5) — the console printout's loadout lines are
  now short names too, same renderer both paths (console + page) share.
- `mission-interpreter/src/schema/briefing_narrative.py`, `src/synth/prompts.py`,
  `src/synth/synthesize.py` — `BriefingNarrative.comms`/`.ndbs`, two more free-text sections, same
  shape as `support`/`friendly_operations`, **optional** (default `()`, not in the JSON schema's
  `required` list, parsed with a defaulting helper rather than raising on absence). See Deviations.
- `mission-interpreter/src/schema/pilot_brief_page.py` (new, Stage 6) — `build_pilot_brief_json`:
  the one function turning a stored `understanding.json` into the page's JSON — filters
  `friendly_flights`/`friendly_ground` to `relevant == True` (the data keeps every known one),
  reconstructs `CoalitionTypePrior` instances from the stored `type_prior` list to call
  `schema.threat_line.build_threat_line`, a small local `_loadout_items` (duplicated rather than
  imported from `service.briefing_text` — a `schema` module importing `service` would run against
  this project's own layering, `service` being the outer HTTP layer).
- `mission-interpreter/src/runtime/route_read.py` — `read_briefing_images(miz_path)`: the own
  side's briefing-image filenames, reusing the exact same `find_ownship_side`/
  `filter_crew_available` resolution `read_route` already does.
- `mission-interpreter/src/service/store.py` — `images.json` (`save_images`/`load_images`), written
  once per key at `PUT /missions/{key}` time, same posture as `route.json`; images are never added
  to `BriefingFacts`/`understanding.json` (not FACT data the model touches).
- `mission-interpreter/src/service/runs.py` — `RunManager.current_key()`, updated by
  `announce_mission_start` — "always show the current active mission" (explore notes), in-memory,
  lost on restart (same posture the rest of `RunManager`'s own in-flight state already accepts).
- `mission-interpreter/src/service/server.py` — `GET /brief/current` (the current key's page JSON,
  plus `key`/`images` filled in from `images.json`), `GET /brief/<key>/images/<n>.png` (streams the
  `l10n/DEFAULT` zip member on demand, never re-parsing the whole `.miz`), static file serving for
  `static/index.html` — mirrors `raster_chart_viewer/server.py`'s `_serve_static`/
  `_guess_static_content_type` exactly (same traversal-safety check, same content-type table).
  `DEFAULT_STATIC_DIR`/`--static-dir` added the same way `raster-chart-viewer`'s own `__main__.py`
  resolves its default.
- `mission-interpreter/static/index.html` (new) — the page: plain JS (`fetch('/brief/current')`),
  no build step, no third-party framework; two-column (brief left, images right), the explore
  notes' own accepted section order. Syntax-checked with `node --check` on the extracted inline
  script.
- `mission-interpreter/tests/fixtures/synthetic_mission.py` — `include_briefing_images=True` now
  also writes the actual `l10n/DEFAULT/<filename>` zip member (a fake PNG byte string), not only the
  `mapResource` mapping — needed to exercise `GET /brief/<key>/images/<n>.png` against a real zip
  member; additive, no existing assertion checked for that member's absence.

### Deviations from the plan (flagged, not silently resolved)

1. **`comms`/`ndbs` have no producer anywhere in the plan's own Affected Modules list.** Stage 6's
   own JSON sketch names `comms` and `ndbs ("from author text, own block")` as page fields, but
   nothing in Stages 0–6 builds them — there is no structured `.miz` field for either (confirmed:
   `grep -n "ndb\|comms" src/` before this pass returned nothing but a comment and a field name).
   The explore notes are explicit that both belong, "from the author's text," which is squarely
   MI-4's existing "model reformats already-given prose into fixed sections" job (`synth/prompts.py`/
   `synth/synthesize.py`, already producing `mission_summary`/`threat`/`support`/
   `friendly_operations` the same way) — extending that mechanism by two more optional sections was
   the smallest fit, not a second mechanism. Made **optional** (not in the JSON schema's `required`
   list, defaults to `()` on absence) specifically so this doesn't touch the live-Ollama-model
   prompt contract's required shape or any existing stored reading/fixture. **Not confirmed live**
   against the installed Ollama daemon (same caveat `ollama_client.py`'s own docstring already
   carries for the rest of this prompt) — worth checking once a real mission is run through MI-4
   with this build.
2. **`FriendlyGround.unit_type`/"display name where the shared type table has one" (plan Stage 4,
   E10) resolves to the raw `Unit.type` string, with no separate lookup table** — no such table
   exists anywhere in this subproject (DCS type strings like `"BTR-82A"` already read as display
   names), and building one for this alone would duplicate `filter.type_prior`'s own category table
   for a case the real CSAR mission doesn't exercise differently. Flagged rather than guessed at;
   matches the real mission's own worked example verbatim (`"PAN"` → `"BTR-82A"`).
3. **The Follow-grouping fold (Stage 4) resolves relevance/target from the *lead* group's own route
   only**, not a union of every folded group's waypoints — the plan's one worked example (732/733)
   needs only this; a flight where the *follower* alone carries the attack/order task would be
   missed. Not exercised by either sample mission; named rather than guessed at.
4. **`_FOLLOW_TASK_ID` (Stage 4 fold) is narrower than `filter.relevance._ORDER_TASK_IDS`
   (`Follow`/`Escort`)** — deliberately: an `Escort` order relates two genuinely separate flights
   (the plan's own order-test wording), while only `Follow` on a known own-side group is the
   "this is really the same flight" signal the plan's 21+252 worked example describes. Stated as a
   design choice, not re-derived from the plan's prose (which doesn't name the distinction).

### Verified against the real CSAR mission (this pass, not committed)

Zipped `win-mac-sync/from-windows/mission-files/mi-24-syria-csar/` into a temporary `.miz` and ran
the full Stage 4–6 pipeline against it directly (read-only, nothing from the mission committed):

- `0MI-8MTV2-21`/`-252` (group 732) fold into one `FriendlyFlight`: `count=2`,
  `mission_label="Transport"`, `relevant=True` — matches the explore notes' own worked example.
- `SU-25-30`'s `AttackGroup` target (group 725, `category="vehicle"`) → `target_place_name is None`
  (mobile) — matches E9/the plan's own worked expectation.
- Friendly ground `"PAN"` (`BTR-82A`) → `relevant=True`, nearest waypoint 1; `"SAA"` (`BTR-80`) →
  `relevant=False` — matches the explore notes' own worked example exactly.
- Loadout: `{2x9M120_Ataka_V}`/`_with_adapter` → `"2 x 9M120 Ataka"`; `B_8V20A_OFP2` → `"20 x
  S-8OFP2"` — matches the explore notes' confirmed short names verbatim.
- `threat_line` → `"infantry with MANPADS; light AAA; armor; technicals"` (missing "self-propelled
  AAA" for the real mission's `ZSU-57-2` — that unit-type string isn't in `filter.type_prior`'s own
  hand-maintained table, a pre-existing Stage 2 gap, not introduced by this pass).
- `nav_table[0].to_mgrs` resolved for the real WP0→WP1 leg.
- The Su-33 CAP pair and the Su-25 pair's own `relevant` outcomes reproduce Stage 3's own already-
  documented measured discrepancies with the plan's table (`relevance.py`'s module docstring) —
  unchanged by this pass, not a new regression.

### Tests Added

- `mission-interpreter/tests/test_schema_briefing_facts.py` — `test_follow_linked_group_folds_
  into_one_friendly_flight`, `test_attack_task_names_a_static_target_but_not_a_mobile_one`,
  `test_friendly_ground_relevant_near_route_not_relevant_far`, `test_nav_leg_carries_destination_
  mgrs` (plus a `_FakeWorldModelClientWithMgrs` double and a `_with_extra_red_groups` helper).
- `mission-interpreter/tests/test_miz_weapon_short_names.py` (new) — every confirmed worked example
  from the explore notes (rocket pod, smoke-colour rocket, dispenser, single-round launcher, ATGM
  pod, GUV override) plus the documented verbatim-fallback behaviour.
- `mission-interpreter/tests/test_service_briefing_text.py` — updated the one existing loadout test
  to the new short-name output (plan-mandated behaviour change, flagged per the "existing tests
  rewritten rather than extended" escalation rule — the plan itself is the explicit instruction).
- `mission-interpreter/tests/test_synth_synthesize.py` — `test_comms_and_ndbs_populate_when_the_
  model_provides_them`; `test_happy_path_populates_narrative` extended to assert the optional fields
  default to `()`.
- `mission-interpreter/tests/test_schema_pilot_brief_page.py` (new) — relevant-only filtering for
  allied flights/friendly ground, threat-line reconstruction from stored `type_prior`, short-name
  loadout, comms/ndbs passthrough, nav-table MGRS, and the no-`briefing_facts`-at-all degrade path.
- `mission-interpreter/tests/test_service_server.py` — `/brief/current` before any mission (404),
  before a reading exists (404), after a full run (200, page JSON); `/brief/<key>/images/<n>.png`
  serving real PNG bytes, out-of-range index (404), unknown key (404); static `index.html` served
  at `/`; path-traversal forbidden (403).

### Checks

**mission-interpreter/:**
- `ruff format --check`: pass
- `ruff check`: pass
- `mypy src` (strict): pass, 47 source files
- `pytest -q`: 296 passed, 5 skipped (skips are the pre-existing gitignored-real-sample-mission
  guards, same as every prior pass in this worktree)
- `.claude/scripts/fast-tests.sh mission-interpreter`: 285 passed, 5 skipped

**body-layer/:** not touched this pass (Stage 3's `test_relevance_radius_pin.py` re-run clean,
1 passed) — no new changes to commit there.

All new tests confirmed passing **by name** in unfiltered `-v` output (not via `-k`), per the
project's "a counterfactual is evidence only if you ran it" rule.

### Run the MI service and open the page

```sh
bash run-scripts/run-mission-interpreter.sh
```

(binds `0.0.0.0:7802`; `MISSION_INTERPRETER_IP` in `run-scripts/petrobrain.env` is the Mac's own
LAN address). From another machine on the LAN, once a mission has started and a full reading
exists for it:

```
http://$MISSION_INTERPRETER_IP:7802/
```

### Notable Discoveries

- The real CSAR mission's own measured geometry/data reproduces every one of this pass's own worked
  expectations exactly (see "Verified against the real CSAR mission" above) — no new discrepancy
  found beyond the two already documented in Stage 3's own implementation log/module docstring.
- `filter.type_prior`'s hand-maintained category table is missing `"ZSU-57-2"` (falls to
  `DEFAULT_OP_CLASS`, silently dropping "self-propelled AAA" from the real mission's own threat
  line) — a pre-existing Stage 2 gap (that table's own documented risk class), not introduced here;
  worth a follow-up entry if the threat line's accuracy on this exact mission matters later.
  **Correction (this pass, see below): the real result is `profile_for("ZSU-57-2") ==
  OP_ARMORED`, not `OP_SPAAG` — the table's gap is real but silently produces armor, not nothing;
  `review-stages4-6.md` traced this against `body-layer/src/perception/object_model.py` directly.**

## Required fix (post-merge, `review-stages4-6.md`): comms/NDBs verbatim numbers + file-wins channels

Upgraded from that review's one Optional Refinement to a required fix (main-loop decision, citing
the user's "file over prose. Files are what DCS reads for layout and everything else." and
alignment E5 "every number is read from the file by code or copied verbatim from the author's
text, never produced by the model").

### Files Changed

- `mission-interpreter/src/synth/synthesize.py` — after parsing, every `comms`/`ndbs` line is
  checked against the exact user-message text (`build_messages(...)`'s own `messages[1]["content"]`
  — literally "the source briefing text the model was given," not a second reconstruction of it):
  every number in the line (`_NUMBER_RE`, integer or decimal) must appear, by float value, in that
  text's own numbers (`_numbers_in`). A line with no numbers always passes (nothing to verify). A
  line failing the check is dropped with `logger.warning` naming the item — never "corrected" to a
  guessed value. Normalises only by float equality (`"119.7"` == `"119.700"`), never a unit
  conversion, per the task's own instruction.
- `mission-interpreter/src/miz/radio_presets.py` (new) — the cockpit radio-numbering table
  (`COCKPIT_RADIOS`/`ZERO_BASED_RADIOS`, moved verbatim with their dated provenance comments) plus
  `cockpit_radio_name`/`shifted_channel` (the two small lookups) and `channels_for_frequency`
  (every `(radio name, cockpit channel)` pair in `BriefingFacts.radio_presets` matching a given
  frequency). Lives in `miz`, not `service` or `schema`, specifically so both
  `service.briefing_text` and `schema.pilot_brief_page` can import the one table without crossing
  this project's layering direction (`schema` must not import `service`).
- `mission-interpreter/src/service/briefing_text.py` — `_COCKPIT_RADIOS`/`_ZERO_BASED_RADIOS`/
  `_shifted` removed; `_radio_preset_lines` now calls `miz.radio_presets.cockpit_radio_name`/
  `shifted_channel`. No behaviour change (confirmed by the existing
  `test_r863_and_r828_presets_use_cockpit_numbering_from_zero` passing unmodified).
- `mission-interpreter/src/schema/pilot_brief_page.py` — `comms` changed from `list[str]` to
  `list[{"text": str, "radio_channels": list[str]}]`: `_comms` extracts every decimal-shaped token
  from each (already verbatim-checked) line via `_FREQUENCY_RE` (`\d+\.\d+` — decimal-only, so a
  bare "channel 9" in the prose is never mistaken for a frequency), resolves it against
  `facts["radio_presets"]`/`facts["ownship_unit_type"]` via `channels_for_frequency`, and attaches
  every matching `"<radio name> ch<n>"` label. The channel shown is always code's; any channel
  number in the model's own prose is never read for this purpose. `ndbs` is unchanged (`list[str]`
  — NDB kHz values aren't radio presets, nothing to resolve).
- `mission-interpreter/static/index.html` — new `renderComms` (Comms section only; `ndbs` still
  uses the existing `renderList`) renders `item.text` plus `[radio, ch]` labels when
  `radio_channels` is non-empty. `node --check` on the extracted inline script: clean.

### Deviation: comms item structure

The task's own hint ("comms item = who + frequency string, channel resolved by code at page
build") was taken at the **page-JSON boundary only** — `BriefingNarrative.comms` on the stored
`MissionUnderstanding` stays `tuple[str, ...]` (the model's own prose line, now verbatim-checked),
and `schema.pilot_brief_page`'s page dict is the one place a comms line becomes a `{text,
radio_channels}` object. Reasoning: frequency extraction is regex-over-prose either way (the model
cannot reliably split "who" from "frequency" across every real author's phrasing, and the plan's
own worked examples are free sentences, not a fixed template), so structuring `BriefingNarrative`
itself would not remove that regex step, only move it earlier and add a schema-version concern to
a stored, synced-reading JSON shape for no benefit. The review's own suggested mechanism ("extract
numeric/frequency-shaped tokens from each line") is exactly what both the verbatim check and the
channel resolution do.

### Deviation: show both matching channels, not one

The real CSAR mission's own R-863 holds 119.7 MHz on both file channel 1 (cockpit ch0) and file
channel 10 (cockpit ch9) — nothing in the mission file itself says which one the author's "CHANNEL
9" prose meant; channel 1 could just as easily be an incidental default every mission's radio
starts on. Picking one would be a guess this code has no evidence for ("sane values, always" —
root `CLAUDE.md`), so `channels_for_frequency` returns every match and the page shows both
(`"R-863 ch0", "R-863 ch9"`) rather than silently preferring the one that happens to agree with the
worked example. Flagging this in case the user wants a tie-break rule added later (e.g. "prefer the
higher channel number") once more real missions are seen — no evidence yet that one exists.

### Tests Added

- `mission-interpreter/tests/test_synth_synthesize.py` — `_COMMS_BRIEFING` (a new fixture carrying
  the real CSAR mission's own worked numbers, distinct from `_BOTH_SIDES_BRIEFING` since other
  tests check that fixture's exact text for presence/absence). `test_comms_and_ndbs_populate_when_
  the_model_provides_them` (existing test, **retargeted** to `_COMMS_BRIEFING` — its previous
  fixture never contained "119.700"/"414" at all, so it was passing only because no verification
  existed yet; this is the plan-mandated behaviour change itself, not a silent rewrite).
  `test_comms_line_with_invented_number_is_dropped` / `test_ndbs_line_with_invented_number_is_
  dropped` — a frequency/kHz value absent from the source text is dropped. `test_comms_line_with_
  no_number_always_survives` — a line with nothing to verify is never dropped. `test_only_the_
  invented_comms_line_is_dropped_others_survive` — one bad line among several does not take the
  rest down with it.
- `mission-interpreter/tests/test_miz_radio_presets.py` (new) — `cockpit_radio_name`/
  `shifted_channel`/`channels_for_frequency` tested directly once, including the real CSAR
  double-match case and the "no presets"/"no match" degrade paths.
- `mission-interpreter/tests/test_schema_pilot_brief_page.py` — `test_comms_and_ndbs_come_from_
  narrative` (existing, **updated** to the new `{text, radio_channels}` shape — the plan-mandated
  structural change). `test_comms_channel_resolved_from_ownship_radio_presets` — the worked CSAR
  example end to end, including a comms line whose own prose deliberately claims a *different*
  channel ("CHANNEL 9" as plain text, verified as the channel label too) than only one of the two
  real matches, proving the resolved channels come from the file regardless.
  `test_comms_channel_not_resolved_when_frequency_matches_no_preset` — no match degrades to `[]`,
  not a guess.

### Checks (this pass, from the worktree root, `.venv` symlinked and removed before finishing)

- `cd mission-interpreter && .venv/bin/ruff format src tests` — 2 files reformatted (the new
  `_comms` line-continuation and one test dict literal), 74 unchanged; `.venv/bin/ruff check src
  tests` — clean.
- `.venv/bin/mypy src` — clean, 48 source files (47 + the new `miz/radio_presets.py`).
- `.claude/scripts/fast-tests.sh mission-interpreter` — 299 passed, 5 skipped (unchanged skip
  count — the real-sample-mission guards).
- Full suite, `.venv/bin/python3 -m pytest tests -q` — 310 passed, 5 skipped (11 new tests over the
  prior pass's 299; confirmed by name in unfiltered output, not `-k`).
- `node --check` on the extracted inline `<script>` from `mission-interpreter/static/index.html` —
  clean, both before and after the `renderComms` addition.
- `body-layer/` — not touched this pass; no re-run needed.

### Notable Discoveries

- `messages[1]["content"]` (the exact text `build_messages` sends to Ollama) is a strictly better
  "source text" to verify against than a second reconstruction of the briefing/task prose would
  be: it is *provably* what the model was given, including the established-facts preamble
  (theatre/ownship/route-count lines), which costs nothing extra since those lines' own numbers are
  unlikely to appear verbatim inside a `comms`/`ndbs` line anyway.
- The frequency-vs-channel-number ambiguity (previous entry: `profile_for("ZSU-57-2")`) pattern
  repeats here in a different shape — a value that is structurally present in the file does not
  mean the file is unambiguous about *which* instance of it the author meant. Worth keeping in
  mind for any future "resolve from file" mechanism: showing all matches beats guessing one.

## Performance change request, `plans/mi-brief-prose/performance.md` (NEEDS MITIGATION)

Two items from the performance review's required fix + its one MONITOR item the main loop decided
to act on now rather than carry forward.

### 1. `_mgrs_for` redundant `describe_position` calls (required fix)

`schema/briefing_facts.py`'s `_build_nav_table` and `_build_friendly_ground` each called a fresh
`world_client.get_describe_position(x, y)` through a `_mgrs_for` helper, for a coordinate MI-2's
own enrichment pass (`world_enrich/enrich.py`) had already resolved onto a `WorldRef` sitting in
the caller's own loop — `points[index + 1].world_ref` (route points, `enrich.py`'s route-point
walk) and `group.world_ref` (`EnrichedGroup`, built from the group's first unit, `enrich.py:104`,
the exact same coordinate `_build_friendly_ground` reads `unit.x, unit.y` from). Both call sites
genuinely needed `mgrs`, and the field is genuinely present on the already-enriched `WorldRef.
position` JSON (confirmed: `WorldRef.position` is the raw `describe_position` JSON verbatim, per
its own docstring) — so this was call 2, not "can't need it."

Fix: replaced `_mgrs_for(world_client, x, y)` (deleted the lookup-performing helper entirely — it
had exactly these two callers, confirmed by `grep`) with `_mgrs_from_world_ref(world_ref)`, which
reads `world_ref.position.get("mgrs")` off the object already in hand, same `isinstance`/non-empty
guard as before, no network call. `_build_nav_table` and `_build_friendly_ground` both dropped
their now-unused `world_client` parameter; their two call sites in `build_briefing_facts` updated
to match. `build_briefing_facts` itself keeps `world_client` — `_bullseye_name`,
`_build_friendly_flights`/`_target_place_name` still need it for lookups that have no prior
enrichment to read from.

### 2. Static own-side groups counted as `FriendlyFlight` candidates (main-loop decision on the
   MONITOR item)

`_build_friendly_flights`'s membership loop had no category filter at all, so every own-side
group with units — including DCS `category == "static"` scenery objects — became a `FriendlyFlight`
candidate (measured: 451 of 459 candidates on the real CSAR mission). Added a
`_FLIGHT_CATEGORIES = frozenset({"helicopter", "plane"})` constant (mirroring the existing
`_GROUND_CATEGORIES` convention one screen above it) and one `continue` in the membership loop.

Checked for downstream reliance before changing it, per the task's own instruction:
`friendly_flights`/`FriendlyFlight` is referenced only inside `mission-interpreter` —
`schema/understanding.py` (field declaration + comment), `schema/pilot_brief_page.py`,
`schema/briefing_facts.py` itself, `filter/relevance.py` (the type, not a reader), and their own
tests. `runtime/compile.py` (MI-6/MI-7's compaction, the thing BL-7/body-layer would eventually
read) never reads `friendly_flights` — confirmed by `grep -n "FriendlyFlight\|friendly_flights"
src/runtime/compile.py src/runtime/compact.py`, no hits; `tests/test_runtime_compile.py`'s one hit
is a test fixture building an unrelated `BriefingFacts(friendly_flights=())` for a different field
it's asserting on. `body-layer/` has zero references at all. Also checked MI-3's identification
data (`filter/type_prior.py`, the module backing `CoalitionTypePrior`) — it walks `RawMission`
directly, with its own "every group read regardless of hidden/lateActivation" rule, and has no
import of or dependency on `briefing_facts.py`'s friendly-flights machinery at all. So nothing
downstream relied on static objects appearing as flights; safe to exclude.

### Verification against the real CSAR mission

Zipped `win-mac-sync/from-windows/mission-files/mi-24-syria-csar/` into a scratch `.miz` (read-only
source, nothing committed) and ran a small counting-client script (scratchpad only, not committed)
through `read_miz` → `filter_crew_available` → `enrich_mission` → `build_briefing_facts`, swapping
`briefing_facts.py` between the pre-fix (`git show HEAD:...`) and post-fix version and restoring
by `shasum` after (`2f2458e782757ac4c1aa4650cd80b0db2b63de47`, confirmed unchanged post-swap):

| quantity | before fix | after fix |
|---|---|---|
| extra `describe_position` calls inside `build_briefing_facts` (beyond MI-2 enrichment) | **7** (1 bullseye + 6 redundant: 1 nav leg + 5 friendly-ground groups) | **1** (bullseye only) |
| `friendly_flights` count | **461** | **5** |
| `friendly_ground` count (unaffected by either fix) | 5 | 5 |
| `nav_table` legs (unaffected) | 1 | 1 |

The 6-call drop matches the review's own traced count exactly (1 nav leg + 5 ground groups). The
`friendly_flights` drop from 461 is larger than the review's bare "451 static of 459 candidates"
figure because `_follow_leads` consolidation also folds some of the remaining 8 real
helicopter/plane groups (5 + 3) into shared flights by `Follow` task — both counts are internally
consistent (8 real candidates collapsing to 5 flights via existing grouping logic, unchanged by
this fix) and the qualitative result — static scenery no longer floods `friendly_flights` — holds.

### Checks (this pass)

- `.venv/bin/ruff format src tests` / `.venv/bin/ruff check src tests` — clean, no reformatting
  needed.
- `.venv/bin/mypy src` — clean, 48 source files (unchanged count; no new files this pass).
- `.claude/scripts/fast-tests.sh mission-interpreter` — 301 passed, 5 skipped (2 new tests over the
  prior 299, confirmed by name in unfiltered `-v` output, not `-k`).
- `body-layer/` — no source change this pass (performance review's own diff check already
  confirmed this batch touched only a test-only pin there); not re-run.

### Tests added

- `test_nav_table_and_friendly_ground_mgrs_make_no_extra_describe_position_call` — a counting fake
  `WorldModelClient` wrapping the existing `_FakeWorldModelClientWithMgrs`; proves
  `build_briefing_facts` makes exactly one further `describe_position` call (the bullseye's own,
  unrelated lookup) beyond what MI-2's enrichment pass already made, while `to_mgrs`/`mgrs` are
  still populated — covers both call sites named in the performance review in one assertion over
  the whole pipeline, not just the two named functions.
- `test_static_own_side_group_is_not_a_friendly_flight` — an own-side `category == "static"` group
  added on top of the Rescue Angels fixture; asserts it never appears in `facts.friendly_flights`
  by callsign or `group_id`.

### Deviations from the request

None. `_mgrs_for` was deleted outright rather than left as dead code, per the performance review's
own "worth checking for a third caller before removing it outright" — confirmed (by `grep`) there
wasn't one.
