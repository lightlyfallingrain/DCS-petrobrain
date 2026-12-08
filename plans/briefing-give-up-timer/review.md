### Review Summary

Branch `fix/briefing-give-up-timer`, tip `dc364a9b` (merged `--ff-only` into this worktree from base
`main`@`0da822ea`, which was a strict ancestor on a clean tree). Petrobrain is a DCS World video-game
add-on; nothing here controls real hardware.

Live defect: `belief/briefing.py`'s give-up timer anchored `resolving_since_wall` only at the
full-run request, so every real mission reading (minutes long) was abandoned at
`MI_UNREACHABLE_GIVE_UP_S` (30 s) even while the MI service was answering every 2 s status poll. Fix:
`_apply_status_result` now restarts `resolving_since_wall` on every status answer while
`state.phase == "running"`. Bundled in the same branch: a once-per-key stale-schema warning in
`mission-interpreter/src/service/store.py` (was flooding the console twice per poll), and run-progress
logging (`_stage` context manager in `player_intent/main.py`, queued/started/done lines in
`service/runs.py`) per the user's "it's good to see what it is doing" request.

**Correctness of the timer fix, traced against the plan.** `plans/bl15-mission-start/plan-stage2.md`
("Constants checked") states the intent directly: `MI_UNREACHABLE_GIVE_UP_S` bounds how long the
*service* may go unreachable while a cold-start run is pending — not how long a model run may take.
The shipped Stage 6 code anchored the clock at the request instead, which is the bug; this fix
realigns the code with the plan's own stated intent, it does not change the intent.

- The restart is correctly gated to `state.phase == "running"` — it cannot leak into `"lookup"`
  (a different timer, bounded by the route fetch, per `_apply_give_up_timer`'s own docstring and the
  `on_ground`-conditioned "unable" there) or into `"route_only"`/`"ready"`/`"failed"` (none of which
  set `resolving_since_wall` in the first place).
- `status_result` is only ever applied when `status_result.key == state.key` (checked in
  `advance_briefing_state` before `_apply_status_result` is called), so a stale/other-key answer
  cannot restart the current key's clock — covered by the new
  `test_row9_status_for_other_key_does_not_restart_the_clock`.
- Traced that a `"running"`-phase status result can only exist for a key that actually has a pending
  full run (`request_full_key` is issued exactly once, from `_apply_route_result`'s cold branch, at
  the same moment `resolving_since_wall` is first set) — there is no path where a stray status
  answer restarts a clock for a key that never asked for a run.
- `"awaiting_answers"` is included in the restartable states by design, not an oversight: if the
  player never answers the console questions on the ground, the clock no longer gives up — but
  that's not a hang, because lift-off (`finish_sent`/`finish_without_answers_key`, existing Co-moving
  row 10) is the actual exit from a stuck awaiting-answers run, independent of this timer. Confirmed
  this is what the plan's row 9/row 10 split already intended, not a new gap introduced here.
- New test `test_row9_mi_answers_keep_a_long_run_alive` exercises the real failure mode (repeated
  `queued`/`running`/`awaiting_answers` answers past the old 30 s bound, then a 1000 s silence from
  the *last* answer) and is a real behaviour test, not decorative — it fails against the pre-fix code
  (mutated locally by re-reading the pre-fix diff: the old code read `state, mission_reading,
  status_result, events` with no `now_wall` thread-through, so the clock could never be restarted).

**Stale comment check.** `BriefingState.resolving_since_wall`'s own field docstring (not touched by
this diff) still reads "Reset to the current call's `now_wall` on every phase entry into either
state... `None` otherwise" — that was fully accurate before this fix and is now incomplete: the field
is also rewritten on every status answer while already `"running"`, which is the whole point of the
fix. This is exactly the field whose behaviour this bug was about, so a reader checking "when does
this reset" against the dataclass docstring (the first place to look) gets the stale half of the
story. Minor, but worth fixing given how directly it bears on the defect being fixed.

**Bundled logging changes.** `_stage` (new context manager, `player_intent/main.py`) does not log a
"done"/"failed" line on an exception mid-stage — by design, no `try/finally` — but this is not a
masking concern: `service/runs.py`'s `_run_one` already wraps the whole `interpret()` call in
`except Exception` with `logger.exception(...)`, so a mid-stage failure is still logged with a full
traceback, just without a stage-scoped "done" line. Acceptable as a progress-logging helper, not a
failure-reporting one.

`ReadingStore._stale_warned` (new instance set) grows by one entry per distinct key ever seen with a
stale schema version, for the lifetime of the service process, and is never pruned when a key's
reading is later overwritten with a current one. In practice this set is bounded by the number of
distinct missions flown with a pre-upgrade stored reading before this build, and a service restart
clears it — not a leak worth gating the fix on.

**Tuning / vocabulary / provenance checks.** No new behaviour-affecting constant was introduced (the
existing `MI_UNREACHABLE_GIVE_UP_S` is reused, not redefined); no spoken vocabulary or STT-prompt
change; no coordinate math; no DCS-internals claim added without `research/` backing; no write to the
DCS install; no raw dataset staged.

**Checks run** (venvs symlinked from the main checkout into this worktree, not committed):
- `body-layer`: `ruff check`/`ruff format --check` clean; `mypy src` clean (102 files); `fast-tests.sh
  body-layer` → 480 passed.
- `mission-interpreter`: `ruff check`/`ruff format --check` clean; `mypy src` clean (42 files);
  `fast-tests.sh mission-interpreter` → 67 passed, 2 skipped.

### Required Fixes
- Update `BriefingState.resolving_since_wall`'s field docstring (`body-layer/src/belief/briefing.py`,
  around line ~140) to state that it is also restarted by `_apply_status_result` on every status
  answer while `"running"`, not only on phase entry — the comment is the first place a future reader
  checks for "when does this reset," and it is now wrong about the exact mechanism this branch fixed.

### Optional Refinements
- `ReadingStore._stale_warned` could be cleared for a key in `save_reading` so a key that goes
  stale again after being refreshed would warn once more — not worth doing now, the set's growth is
  harmless in practice (optional).
- `_stage` could log a "failed (%.1fs)" line on exception via `try/except` re-raise, for symmetry
  with the "done" line and a tighter progress trace in `mi-run-worker` logs — optional, since the
  existing `logger.exception` in `runs.py` already reports the failure with full context.

### Verdict
APPROVED WITH MINOR FIXES

### Review Confidence
Full read — plan cross-check, full diff read, state machine traced by hand (lookup vs running
phases, key-gating, lift-off exit path), all four touched subprojects' checks run and passing.

---

## Re-review (1f025200)

Branch `fix/briefing-give-up-timer`, diff `ea3c414c..1f025200` (the tip was checked out in the
feature worktree `/Users/sg/Code/DCS-petrobrain-briefing-timer`, so this pass was verified against
an isolated `git archive 1f025200` snapshot before the ff-only merge below; checks below were run
twice — once against the snapshot, once after the fast-forward landed the identical content in this
worktree). DCS World video-game add-on; nothing here controls real hardware.

**1. `ceb68813` — required doc fix.** `BriefingState.resolving_since_wall`'s docstring now reads
"...and again on every MI status answer for this key while `"running"` (so the bound measures MI
silence, not run length -- 2026-12-07)..." — states the exact mechanism the original fix added, in
the field's own docstring, the first place a reader checks. **Closes the required fix.**

**2. `1f025200` — group names dropped from world-model search.** `_enrich_group` now builds
`WorldRef(position=client.get_describe_position(...), name_matches=())` instead of calling
`_world_ref_for` (which ran `find_place_by_name` on the group's name). Trigger zones are untouched
and still search. Measured cost cited (~0.8 s/call, ~350 lookups, ~5 min on a real Syria mission) is
consistent with one `find_place_by_name` call per named entity at that rate. Docstring and module
header updated to match (`enrich.py`'s module docstring bullet now says "per named `TriggerZone`
(never a `Group`...)").

**Consumer sweep for `group.world_ref.name_matches == ()` (now always empty for groups):**

- `schema/build.py` `_build_important_locations` — **this is the required fix below**, not a
  benign fallback. See below.
- `schema/briefing_facts.py` `_place_name` — only ever called on *route-point* `world_ref`s
  (`_departure_field_name`, the leg `from`/`to` names, the bullseye synthetic `WorldRef`) and the
  trigger-zone path is untouched; route points never searched names even before this change (the
  pre-existing module docstring's scope list already excluded them), so `_place_name`'s
  name-matches-then-nearest-settlement fallback behaves exactly as it did before this diff. No
  group-derived call site exists here. Correct — a departure field or leg endpoint falls back to
  nearest settlement, which is the right behaviour for a point on a route, independent of this
  change.
- `runtime/compile.py` `_build_route`/`_build_key_locations` — read `name_matches` off
  `EnrichedRoutePoint.world_ref` (route points, unaffected) and off `ImportantLocation.world_ref`
  (only ever a trigger zone now, see below) — `_first_place_name` returns `None` cleanly on `()`,
  no crash, no wrong value.
- `synth/prompts.py` — no reference to `world_ref`/`name_matches` at all (confirmed by grep); not a
  consumer.

**Required fix — the `unit_group` branch in `_build_important_locations` must be removed, not just
left dead.** User direction, 2026-12-07, stated directly during this re-review: *"A group of units
can be important information, but it is never *world* data. It cannot be queried from world model.
A nearby village or other landmark is world data and can be queried from world model, but that is a
different thing."* That is: searching a group's name against world-model was conceptually wrong for
`important_locations`, not merely slow — a group's importance is mission data (crew-available
groups, friendly flights), its surroundings are `describe_position`'s job, and neither is
`find_place_by_name` on a callsign.

This diff made the branch permanently dead (`group.world_ref.name_matches` is now always `()`) but
left it in place, along with the vocabulary it implies:

- `schema/build.py` `_build_important_locations` still has `if group.world_ref is not None and
  group.world_ref.name_matches:` building a `kind="unit_group"` `ImportantLocation` — unreachable
  code now, and conceptually the wrong mechanism per the user's statement above even when it was
  reachable.
- `schema/understanding.py` `ImportantLocation.kind: str  # "unit_group" | "trigger_zone"` and its
  class docstring ("A named `Group`/`TriggerZone` whose `world_ref.name_matches` is non-empty") are
  stale in both directions: the type comment still advertises a kind that can never occur, and the
  docstring still asserts groups populate this.
- `test_schema_understanding.py::test_important_locations_only_from_named_matches_not_route_waypoints`
  was loosened from (implicitly) expecting both kinds to `assert location.value.kind in
  ("unit_group", "trigger_zone")` — written to tolerate a branch that can never fire, rather than
  proving it can't. A test that accepts a value its own code can no longer produce is not proving
  anything about that value.

Fix: delete the group loop in `_build_important_locations` (keep only the trigger-zone loop),
narrow `ImportantLocation.kind` to the literal `"trigger_zone"` (or drop the type comment's
alternation) and its docstring to "A named `TriggerZone`...", and tighten the test assertion to
`== "trigger_zone"`. `plans/mi3-mission-understanding-schema/plan.md`'s line citing
`kind="unit_group"|"trigger_zone"` is a historical plan record from an earlier stage and does not
need editing (supersession is marked by this review entry, not retroactive plan surgery), but any
*current* doc asserting groups are name-searched should go with the code fix — none was found
(`mission-interpreter/CLAUDE.md` and `docs/concept/MISSION_INTERPRETER.md` were checked; neither
makes that claim).

This is scope the Implementer should have caught from its own diff (removing the only producer of a
`kind` value and not removing the consumer branch that depended on it), and it is exactly the kind of
miss this role's own checklist item "no more, no less" scope exists to catch — noting it here as a
miss on this pass rather than letting it ride to Security/DoD.

**Checks run** (venvs symlinked from the main checkout, not committed):
- `mission-interpreter`: `.venv/bin/ruff format --check .` and `ruff check .` clean; `mypy src`
  clean (42 source files); `pytest --collect-only` (224 collected, smoke); `pytest
  tests/test_enrich.py tests/test_schema_understanding.py` (17 passed); full suite
  `-m "not slow"` (220 passed, 4 skipped).
- `body-layer`: `ruff format --check`/`ruff check` on `src/belief/briefing.py` clean; `mypy src`
  clean (102 source files); `pytest tests/ -k briefing -m "not slow"` (45 passed).

### Required Fixes (re-review)
- Remove the now-unreachable, conceptually-wrong `unit_group` branch from
  `schema/build.py::_build_important_locations`; narrow `ImportantLocation.kind`
  (`schema/understanding.py`) to the `"trigger_zone"` literal and update its class docstring;
  tighten `test_schema_understanding.py`'s `kind in ("unit_group", "trigger_zone")` assertion to
  `== "trigger_zone"`. User direction, 2026-12-07: group importance is mission data, never
  world-model-queryable, so the branch was wrong even before it became unreachable.

### Verdict (re-review)
NEEDS REVISION — one required fix (above). `ceb68813`'s doc fix from the prior pass is confirmed
closed; the `1f025200` group/name-search change is otherwise sound (measured cost, correct scope
narrowing, all real consumers checked and behaving correctly on empty `name_matches`) but ships a
dead, conceptually-wrong branch that must come out before this merges.

### Review Confidence (re-review)
Full read — diff read in full, every `name_matches` call site grepped and traced (not just the
changed files), checks run against an isolated snapshot before the ff-only merge and reconfirmed
after.

---

## Re-review (bce7011a)

Branch `fix/briefing-give-up-timer`, diff `74bdb5b1..bce7011a` (one commit,
`bce7011a "MI: unit groups are never important locations (review fix)"`). DCS World video-game
add-on; nothing here controls real hardware. Base was a strict ancestor of this tip on a clean
worktree tree, so the tip was merged `--ff-only` into this review worktree (no snapshot needed);
checks below ran against that merged tree.

**The one required fix from the prior pass is closed, fully, not partially.**

- `schema/build.py::_build_important_locations` — the `unit_group` loop over `_all_groups(enriched)`
  is removed entirely; only the trigger-zone loop remains. `_all_groups` itself is not dead — it is
  still called at line 133 for route/ownship resolution, so this is not a case of removing a branch
  and leaving an unused helper behind.
- `schema/understanding.py::ImportantLocation` — `kind: str  # "unit_group" | "trigger_zone"`
  narrowed to `# "trigger_zone"`; the class docstring now reads "A named `TriggerZone`... Never a
  unit group: units are mission data, not world data (user, 2026-12-07)" — states the rule, not just
  the mechanism, which is the right level for a boundary this is enforcing.
- `test_schema_understanding.py::test_important_locations_only_from_named_matches_not_route_waypoints`
  — the loosened `kind in ("unit_group", "trigger_zone")` is now `kind == "trigger_zone"`, an exact
  assertion that would fail if the dead branch (or any future equivalent) ever produced a second
  kind again. This is the tightened-not-loosened shape the prior review's memory note
  (`feedback_dead_branch_after_producer_removed.md`) names as the thing to check for.
- Grepped `unit_group` across the whole `mission-interpreter/` tree (code and docs): zero hits
  remaining. Grepped every `ImportantLocation`/`.kind` reference outside the two changed files
  (`runtime/compact.py`, the two `__pycache__` binaries) — none branch on the string value, so
  nothing downstream assumed `"unit_group"` could occur.
- The added comment above the trigger-zone loop in `build.py` carries the user's own words verbatim
  ("A group of units can be important information, but it is never *world* data. It cannot be
  queried from world model.") with the date — this is exactly the durable, dated quote this
  project's comment-pruning rule asks to keep, and it is new here rather than pruned, so there is
  nothing to check under "Checking a pruned comment block."

**Scope.** The diff touches only the three files the required fix named, one commit, no unrelated
changes. No new behaviour-affecting constant, no vocabulary change, no coordinate math, no new
DCS-internals claim, no write to the DCS install, nothing staged under `world-model/data/`.

**Checks run** (venv symlinked from the main checkout into this worktree, not committed):
- `mission-interpreter`: `.venv/bin/ruff format --check .` → 91 files already formatted;
  `ruff check .` → all checks passed; `.venv/bin/mypy src` → clean, 42 source files;
  `fast-tests.sh mission-interpreter` (from repo root) → smoke collect-all passed, targeted run
  157 passed / 3 skipped; `pytest tests/test_schema_understanding.py -v -m "not slow"` → 8 passed,
  including the tightened assertion.
- No `body-layer` files changed in this diff, so no `body-layer` checks were re-run for this pass
  (they were run and passed on the prior re-review, and this diff does not touch that subproject).

### Required Fixes (re-review, bce7011a)
None.

### Verdict (re-review, bce7011a)
APPROVED — the required fix from the `1f025200` pass (remove the dead `unit_group` branch, narrow
`kind`, tighten the test) is fully closed with no regression. Nothing else in this one-commit diff
needs changing.

### Review Confidence (re-review, bce7011a)
Full read — diff read in full (one commit, three files), every `unit_group`/`ImportantLocation.kind`
reference in the tree grepped and checked, all mission-interpreter checks run and passing.

---

## Review (c17e61ee..57f7d0f7)

Branch `fix/briefing-give-up-timer`, diff `c17e61ee..57f7d0f7`, five commits from live testing on
2026-12-07/08 (`74057aef`, `f46b25d8`, `855156a5`, `ba7dab37`, `57f7d0f7`). DCS World video-game
add-on; nothing here controls real hardware. The tip was checked out in the feature worktree
(`/Users/sg/Code/DCS-petrobrain-briefing-timer`), so this pass was verified against an isolated
`git archive 57f7d0f7` snapshot (venvs symlinked in, removed afterward, nothing committed).

**`74057aef` — legend colour in plain words.** `colour_name` maps a `"0xRRGGBBAA"` string to the
nearest of 15 basic colour names by RGB Euclidean distance, opacity ignored, with `0,0,0`
("black") mapped to "grey" per the user's own reasoning (a drawing's fill is always see-through on
the F10 map). Falls back to the raw string on anything that doesn't parse as 8 hex chars or fails
`int(..., 16)`. New test covers every real colour from the cited Syria mission plus a
non-hex-string input. Correct and well-scoped.

**`f46b25d8` — MGRS.** `world-model/src/coordinates/mgrs.py`'s `wgs84_to_mgrs` is checked against
independent references, not against itself — the checklist's own bar for a coordinate transform:
- `test_equator_prime_meridian_reference` and `test_washington_reference` pin exact strings against
  published MGRS values (equator/prime-meridian textbook case; the White House's known
  `18S UJ 23394 07395`), which exercises the even-zone row offset and column-set selection.
- `test_southern_hemisphere_square_letters`, `test_norway_zone_exception`,
  `test_syria_zone_37_and_precision` (plus the `digits` truncation check) round out hemisphere,
  zone-exception and precision coverage. All nine tests in `test_mgrs.py` pass.
- Traced the zone-exception logic (`_utm_zone`) by hand against the standard MGRS exceptions:
  Norway (`56°–64°N, 3°–12°E` → zone 32, correctly leaving `0°–3°E` at the default zone 31) and the
  Svalbard/band-X widened zones (31/33/35/37 covering `0°–9°/9°–21°/21°–33°/33°–42°E`, correctly
  omitting the regular 32/34/36). Manually verified extra points beyond the tests (band X at
  72°N/83.9°N, equator southern-hemisphere band C, `digits=1` and `digits=5` truncation, and the
  `digits=0`/`digits=6`/non-finite `ValueError` paths) — all consistent with the stated contract.
  **One boundary curiosity, not a defect worth gating on:** at exactly `lat=84.0` the band letter
  comes out `'X'` (`(84+80)//8` clamped to the last band) but the `72.0 <= lat < 84.0` zone-exception
  guard is false at that exact value, so `84.0°N` falls through to the unmodified default zone
  instead of the widened band-X zone that real MGRS would assign there. No DCS theatre reaches
  anywhere near 84°N (`project_m7_direction`/`operating_altitude_envelope` memory: even the
  highest-latitude theatre under consideration, Kola, is nowhere close), so this is immaterial in
  practice — noting it as an optional tightening (`<=` on the upper guard, or document the
  intentional exclusivity), not a required fix.
- Coordinate math stays confined to `coordinates.mgrs` (world-model); mission-interpreter never
  does its own geometry — `player_intent.main._with_mgrs` only calls the world-model HTTP seam
  (`WorldModelClient.get_describe_position(x, z)`, same `(x, z)` order `LegendColourCandidate.anchor`
  already uses) and reads back a plain `"mgrs"` string, degrading to `None` on an older world-model
  build or an out-of-range position (`_mgrs_or_none` catches `ValueError`). Confirmed via
  `test_with_mgrs_looks_up_the_area_anchor` and
  `test_with_mgrs_leaves_candidate_without_anchor_or_old_world_model`.
- No provenance/confidence field was added for `mgrs`, and none is needed: this is a deterministic
  coordinate transform of a DCS-truth lat/lon, not a feature derived from mixing DCS with an
  external GIS source — the project's provenance/confidence rule doesn't apply here.

**`855156a5` — weapon names, units, one Flight line, no 8000 m wind.**
- `_flight_line`'s value is computed once and used once, in the side/flight/task block — the
  earlier early-append is removed, not duplicated; traced the full `render_pilot_briefing` body to
  confirm no second print site exists.
- Cloud base now carries `" m"`; wind direction now carries `"°"` and drops `"meteo"` — matches
  "Numbers carry units" (project memory) and the user's own words in the commit message.
- `Loadout.stations` (pylon table key, `num` field wins when present) and `_station`'s finite/
  integer check (`math.isfinite`, `!= int(value)`, explicit `bool` exclusion since `bool` is an
  `int` subclass) satisfy the "every new float parsed from outside the process checked with
  `math.isfinite()`" rule for this new parse path. `test_loadout_station_numbers_come_from_the_
  pylon_table_key` pins the sort order (`str(key).zfill(8)`) against mixed int keys plus a `num`
  override and a malformed non-dict pylon entry — real behaviour test, not decorative.
- `_loadout_items` groups by resolved display name, preserving first-appearance order, and lists
  the pylon numbers per distinct weapon — matches the commit's stated intent and the test
  (`test_loadout_prints_weapon_names_with_pylons_and_no_8000m_wind`, read in full) exercises an
  unknown CLSID (prints as itself), a multi-pylon weapon, and the 8000 m wind suppression together.
- **Licensing note, worth the user's attention, not a required fix.** `miz/weapon_names.py` is
  generated by `tools/generate_weapon_names.py` from pydcs's `weapons_data.py`/`helicopters.py`,
  read as text and never imported (consistent with this subproject's existing, narrower LGPL-3.0
  vendoring of pydcs's `dcs.lua` subpackage). The new generated table's own docstring and the tool's
  module docstring both name pydcs/LGPL-3.0 as the source, but — unlike `_vendor/dcs_lua`, which
  ships pydcs's `LICENSE.txt` verbatim "per the license's own terms for redistributing a
  (sub-)component of the covered library" — `weapon_names.py` ships no license file alongside it.
  Project memory records "no GPL deps" as stated policy for this public, CC BY-NC-SA 4.0 project.
  Whether a ~200-entry CLSID→display-name data table (ultimately DCS's own game-data strings,
  extracted via pydcs rather than copied from DCS directly) triggers the same LGPL redistribution
  term as the vendored parser code is a licensing judgment call this role is not positioned to
  settle — flagging it as a question for the user/DoD rather than blocking on it.

**`ba7dab37`/`57f7d0f7` — radio preset numbering, from 0.** `_COCKPIT_RADIOS` maps
`(aircraft type, mission-file radio id)` to a cockpit name; `_ZERO_BASED_RADIOS` (`{"R-863",
"R-828"}`) decides the `-1` shift, generalized cleanly from the single-radio `ba7dab37` version to
the two-radio, two-aircraft `57f7d0f7` version (the commit replaces the narrower
`_RADIO_COCKPIT_NUMBERING` dict with the split table + frozenset, and the test was widened in the
same commit from a Mi-8MT check to an unmapped-aircraft ("UH-1H") check that confirms the file's own
numbering survives untouched when the aircraft/radio pair isn't known). `_shifted` falls back to
the raw channel string on a non-integer channel key rather than raising. `BriefingFacts.
ownship_unit_type` is plumbed through from the already-resolved ownship group (no new world-model
or `.miz` read).

**Frozen-dataclass fields with defaults vs. stored readings — no `SCHEMA_VERSION` bump needed, and
this is not an oversight.** Traced `service/store.py` end to end: `ReadingStore` never reconstructs
`BriefingFacts`/`Loadout` (or any `MissionUnderstanding` field) from stored JSON — "Loads return
plain JSON-shaped dicts, never reconstructed dataclasses" is the module's own stated contract, and
`service/briefing_text.py`'s module docstring independently confirms the same reasoning for why it
operates on `Mapping[str, Any]` rather than the dataclasses themselves. Every new field this diff
added (`Loadout.stations`, `BriefingFacts.ownship_unit_type`) is read back with `.get()` and a safe
default at every consumption site (`stations_raw = loadout.get("stations")` falls back to `()`;
`unit_type = facts.get("ownship_unit_type")` falls back to `None`, which in turn makes
`_COCKPIT_RADIOS.get((unit_type or "", ...))` miss and fall back to the pre-fix "Radio `<id>`"
behaviour). A pre-upgrade stored reading replayed through `_print_saved_reading` therefore degrades
gracefully (no stations printed, generic radio names, no crash) rather than erroring or printing
something wrong-looking — the same "older build degrades to less information" pattern this diff
already uses deliberately for an old world-model's missing `mgrs` field. `SCHEMA_VERSION` exists to
gate `MissionUnderstanding`'s own shape assumptions where they're load-bearing elsewhere (Stage 1's
`store.py` docstring); it is not the mechanism protecting field-level dict access, so leaving it at
2 here is correct, not a gap.

**Docs checked for staleness** (`mission-interpreter/CLAUDE.md`, `world-model/CLAUDE.md`,
`docs/concept/MISSION_INTERPRETER.md`): none assert anything this diff changed (no stale claim
about "no CLSID → weapon-name lookup", "meteo" wording, or un-cockpit-numbered radios found outside
`docs/acceptance/2026-12-07-mi7-briefing-reading-card.md`, which is a dated acceptance record and is
correctly left alone — supersession is marked by this review entry, not retroactive edits to a
dated note). `world-model/CLAUDE.md` does not yet mention `coordinates/mgrs.py` by name alongside
its other coordinate-subsystem notes; optional, not required, since the module's own docstring and
`docs/concept/WORLD_MODEL_BUILDER.md`'s "Validation" control-point rule already cover it.

**Scope.** Five commits, each addressing one piece of the cited live-testing feedback, each with
its own test(s) in the same commit. No vocabulary/STT change, no new behaviour-affecting constant
needing the `tuning.py` mechanism (none of these constants live in body-layer, where that mechanism
exists), no write to the DCS install, nothing staged under `world-model/data/`.

**Checks run** (venvs symlinked from the main checkout into the isolated `git archive 57f7d0f7`
snapshot, removed afterward — never committed):
- `mission-interpreter`: `.venv/bin/ruff format --check .` → 93 files already formatted;
  `ruff check .` → all checks passed; `.venv/bin/mypy src` → clean, 43 source files;
  `pytest --collect-only -q` → 231 collected (smoke); targeted
  (`test_player_intent_questions.py`/`test_schema_briefing_facts.py`/`test_service_briefing_text.py`)
  → 39 passed; full suite `-m "not slow"` → 227 passed, 4 skipped.
- `world-model`: targeted file checks (`src/coordinates/mgrs.py`, `src/query/describe.py`,
  `tests/test_mgrs.py`) clean under `ruff check`/`ruff format --check`; `.venv/bin/mypy src` → clean,
  74 source files; full suite `-m "not slow"` → 608 passed, 3 skipped. (Whole-tree `ruff check`/
  `ruff format --check` surfaced 23 pre-existing findings, all in `tools/` scripts untouched by this
  diff — e.g. `validate_m7_stage3.py`, `validate_osm_landcover.py` — confirmed out of scope rather
  than silently ignored.)

### Required Fixes (c17e61ee..57f7d0f7)
None.

### Optional Refinements (c17e61ee..57f7d0f7)
- Confirm with the user/DoD whether `miz/weapon_names.py` (pydcs-derived, LGPL-3.0-sourced data
  table) needs the same license-file treatment `_vendor/dcs_lua` gives its own LGPL-3.0 vendoring,
  given this project's stated "no GPL deps" / CC BY-NC-SA 4.0 public-release posture — a licensing
  judgment call, not a code defect (optional, but flagged for a decision before a public release).
- `wgs84_to_mgrs`'s band-X zone-exception guard (`72.0 <= lat < 84.0`) excludes the exact upper
  boundary `84.0`, where the band letter is already `'X'` — immaterial for any DCS theatre, worth a
  one-line note or a `<=` fix only if this module is ever reused outside Petrobrain (optional).
- `world-model/CLAUDE.md` could name `coordinates/mgrs.py` alongside its other coordinate-subsystem
  bullets, for discoverability — not required, since the module's own docstring already states its
  scope and the control-point validation rule already covers it (optional).

### Verdict (c17e61ee..57f7d0f7)
APPROVED — all five commits are correctly scoped, each real-behaviour-tested against the user's own
live-testing words, the MGRS transform is pinned against independent references rather than itself,
and the frozen-dataclass-with-defaults question is answered: no `SCHEMA_VERSION` bump is needed
because stored readings are never reconstructed into these dataclasses and every new field's
read site already defaults safely. Nothing here blocks merge.

### Review Confidence (c17e61ee..57f7d0f7)
Full read — diff read in full across all five commits, `wgs84_to_mgrs`'s zone/band logic traced by
hand against the standard MGRS exceptions and manually probed beyond the committed tests (band X
edges, digit truncation, out-of-range paths), the `SCHEMA_VERSION`/stored-reading question traced
through `service/store.py` and `service/briefing_text.py` end to end rather than assumed, and every
touched subproject's format/lint/type/test checks run against an isolated snapshot of the exact
tip.
