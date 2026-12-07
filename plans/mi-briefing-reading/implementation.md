### Implementation Summary

Implemented Stages 1–4 of `plans/mi-briefing-reading/plan.md` (MI-7) in mission-interpreter, one
commit per stage, each stage independently buildable and tested (format/lint/mypy --strict/pytest
all green at every stage boundary before committing the next):

- `753f1cdc` Stage 1 — delete `filter/threat_signals.py` and every downstream threat-signal path
  (`world_enrich.enrich_threat_signals`/`EnrichedThreatSignal`, `schema.understanding.Threat`/
  `known_threats`, `runtime.compact.expected_threats`/`compile._reconcile_threats`,
  `synth.prompts`/`synth.synthesize`'s threat handling, `player_intent.questions`' "is that a real
  threat?" question). `SCHEMA_VERSION` → 2.
- `9b1543cf` Stage 2 — `filter.crew_available.filter_crew_available` becomes side-aware
  (`schema.build.find_ownship_side`, reusing `find_ownship`): an own-side
  hidden/hiddenOnPlanner/hiddenOnMFD group is now "known" (not `late_activation`); any other
  side's group is excluded regardless of its flags.
- `7e929265` Stage 3 — new `filter/type_prior.py`: `derive_type_priors` walks every group on every
  side past every author-only marker, emitting a per-coalition `CoalitionTypePrior` (body-layer's
  own `op_class` vocabulary, copied not imported).
- `a9a44ba7` Stage 4 — `miz.tree`/`miz.reader` gain `Coalition.bullseye`, `Unit.callsign`,
  `Group.task`/`.frequency`/`.modulation`; new `schema/briefing_facts.py`:
  `build_briefing_facts` (date/time, weather conversions, nav table, loadout/radio presets,
  departure field/bullseye names via world-model, `friendly_flights`).

### Files Changed

See each commit for its own file list; the four stages are listed above with their shas.

### How the four commits were made independently buildable/testable

I built and fully verified the end state first (faster to get the design right once), then
reconstructed each stage's intermediate commit by rolling back the files a later stage alone had
touched (`filter/crew_available.py`, `runtime/route_read.py`, `schema/build.py`,
`player_intent/main.py`, `schema/understanding.py`, and the four test files `test_filter.py`/
`test_enrich.py`/`test_schema_understanding.py`/`test_synth_live_ollama.py` are each touched by
more than one stage) and re-running the full check sequence at each rollback point before
committing forward. Every one of the four commits above passes `ruff format --check`,
`ruff check`, `mypy --strict`, and the full `pytest` suite on its own — not just the final state.

### Tests Added

- `tests/test_filter_type_prior.py` — Flaming Aleppo's own type-overlap table reproduced row-by-row
  against `OP_*` values; hidden/late-activation groups still contribute their type (the one
  deliberate exception); unmapped type → `DEFAULT_OP_CLASS`, never dropped; one prior per
  coalition present, even with no groups; no `ThreatSignal`-shaped leak (re-homed from the deleted
  `test_filter_threat_signals.py`); a pinning test against the literal `op_class` values checked
  directly against body-layer's `perception.object_model.profile_for`, 2026-12-07.
- `tests/test_schema_briefing_facts.py` — date/time ISO conversion; weather unit conversions (QNH
  hPa/mmHg/inHg, wind from-bearing, turbulence) against Rescue Angels' own worked numbers; nav-table
  true bearings (never reconciled against author prose); loadout/radio fields present and typed;
  `task` round-trips through `Group`; bullseye resolves when set, resolves to `None` when the
  mission never set a real one (`{0,0}`); `friendly_flights` present with correct counts/callsigns,
  both real `Unit.callsign` shapes (bare int, `{1,2,3,name}` mapping); ownship excluded from its
  own friendly-flights list; a fully degraded (`own_side=None`) run never guesses a value.
- Stage 1/2 regression updates across `test_runtime_compact.py`, `test_runtime_compile.py`,
  `test_player_intent_questions.py`, `test_synth_synthesize.py`, `test_enrich.py`, `test_filter.py`,
  `test_schema_understanding.py`, `test_synth_live_ollama.py` for the removed/changed fields and
  signatures.

### Checks

(mission-interpreter/ — world-model/ and aircraft-layer/ untouched)

- ruff format --check: pass
- ruff check: pass
- mypy --strict (`cd mission-interpreter && .venv/bin/mypy src`): pass, no issues in 40 source files
- pytest (full suite): 170 passed, 3 skipped (the 3 skips are the pre-existing
  `REAL_SAMPLE_MIZ_PATH`/live-Ollama-guarded tests, unaffected by this change)
- `.claude/scripts/fast-tests.sh mission-interpreter`: 146 passed, 3 skipped

### Deviations from the plan, with reasons

1. **`CoalitionTypePrior.categories` is `tuple[str, ...]` (sorted), not `frozenset[str]` as the
   plan's own type sketch (Stage 3 Implementation Plan text) names.** A `frozenset` is not
   JSON-serializable, and `Tagged`'s own convention (`schema/tags.py`'s docstring) is that every
   `MissionUnderstanding` field round-trips through `dataclasses.asdict()` → `json.dumps` with no
   custom `to_dict`. Caught by `test_service_server.py`'s two full-pipeline tests failing with
   `TypeError: Object of type frozenset is not JSON serializable` the first time the real
   `/readings/.../full` path tried to persist a reading carrying a `type_prior` value. Sorted for
   determinism (the set-valued comparison this field represents shouldn't also depend on
   insertion order).
2. **`schema.briefing_facts.build_briefing_facts`'s actual signature takes the already-resolved
   ownship (`ownship_group: EnrichedGroup | None`, `ownship_unit_type: str | None`) and a
   `world_model_client: WorldModelClient` parameter**, rather than the plan's own abbreviated
   `build_briefing_facts(raw, enriched_ownship_route, own_side)` sketch. Two reasons: (a) the
   bullseye needs a *new* world-model lookup (it is not part of the MI-2 route-point enrichment
   `departure_field_name` reuses), so the function needs a client; (b) `schema.briefing_facts`
   cannot import `schema.build` to resolve ownship itself (`schema.build` imports
   `schema.understanding`, which now declares a `BriefingFacts` field — a circular import). The
   caller (`player_intent.main.interpret`) resolves ownship once via the public `find_ownship`
   (the same resolver `runtime.route_read` already calls independently, per that function's own
   docstring) and passes the result in as plain values. Documented in `briefing_facts.py`'s own
   module docstring.
3. **The friendly-flights test expectation "each count == 1" (Stage 4's own Implementation Plan
   text) does not hold on the real Rescue Angels mission.** Checked directly: groups `241`/`242`/
   `124` are each a single-unit group (count 1), but the "ground attack aircraft near Aleppo
   region, callsigns 225, 226" line is **one** group (`"225"`) carrying **two** units (callsigns
   225 and 226), not two separate groups. The research note's own second-pass text already
   flagged this as a real possibility ("generally 1, but the field is still needed since nothing
   guarantees every mission keeps this convention") — this is that case actually occurring, not a
   contradiction the research got wrong. `test_schema_briefing_facts.py`'s
   `test_friendly_flights_present_with_correct_counts_and_callsigns` asserts the real counts
   (241→1, 242→1, 124→1, 225→2) rather than the plan's "each count==1" simplification.
4. **The nav-table true-bearing test uses the Rescue Angels route, not Flaming Aleppo's**, since
   building a synthetic fixture for Flaming Aleppo's own route wasn't needed to prove the point
   the plan's test names (the formula is never reconciled against the author's prose heading,
   whichever mission it runs on) — the Rescue Angels fixture was already built for the other
   worked numbers.
5. **Step 1b check**: grepped the test suite for every test touching `filter/crew_available.py`,
   `schema/build.py`, `schema/understanding.py`, `runtime/compact.py`, `runtime/compile.py`,
   `synth/prompts.py`, `synth/synthesize.py`, `player_intent/questions.py`, `player_intent/main.py`
   before starting. One file the plan's own Affected Modules list does not name was found to need
   updating: `runtime/route_read.py` (BL-15's model-free route read) calls
   `filter.crew_available.filter_crew_available(raw)` directly and needed the same `own_side`
   threading Stage 2 added everywhere else. Its own tests (`test_runtime_route_read.py`) needed no
   changes — they exercise `read_route` as a black box and never call `filter_crew_available`
   themselves.

### Notable Discoveries

- Real-bytes-confirmed (both sample missions, 2026-12-07) raw field names used by Stage 4:
  `mission.date` (`Year`/`Month`/`Day`), `mission.start_time` (seconds), `mission.weather.season.
  temperature`, `.qnh` (mmHg), `.clouds.base`, `.wind.{atGround,at2000,at8000}.{speed,dir}`,
  `.groundTurbulence`; `coalition.<side>.bullseye` (`{x,y}`, present on every side including
  `{0,0}` when never set); `unit.payload.{fuel,pylons}`, `unit.Radio`, `unit.callsign`
  (`int | {1,2,3,name} mapping`); `group.task`, `group.frequency`/`.modulation`.
- body-layer's `perception.object_model.profile_for` has **no distinct `op_class` row for any
  aircraft type** today (Mi-24P/Mi-24V/Mi-8MT/MiG-21Bis/L-39ZA/Su-24MR/Su-25/UAZ-469 all resolve to
  `DEFAULT_OP_CLASS`/`OP_GROUPSOMETHING`) — checked directly by running `profile_for` against every
  unit type in both real sample missions. This means `type_prior`'s own-side/enemy-side "only"
  rows for aircraft (the explore notes' "only own: ... MiG-21, L-39, Mi-24P, Mi-8" row) carry no
  real identification signal yet; flagged here since the plan's own Risks section already names
  the copied table as "deliberately incomplete," but this specific gap (every aircraft type, not
  just an unmapped one) is worth a future body-layer table addition if `type_prior` is ever
  consumed.
- `Group.task`/`.frequency`/`.modulation` and `Unit.callsign` were given field defaults
  (`task: str = ""`, `frequency: float | None = None`, etc.) rather than required positional
  fields, specifically so every existing hand-built `Group`/`Unit(...)` construction across the
  test suite (there are many, across `test_filter.py`, `test_schema_understanding.py`,
  `test_runtime_route_read.py`, `test_filter_type_prior.py`) needed no changes at all for Stage 4's
  `miz.tree` amendment.
- **Optional refinement, reconciled**: the plan's "Effort against value" section describes
  "changes the schema twice (`SCHEMA_VERSION` bump)"; the actual cadence is one bump (→2, Stage 1)
  with Stages 3/4's new fields added under that same version — sound per `service/store.py`'s
  existing "any version mismatch is simply not current" handling (a version-keyed cache miss, not
  a per-field migration), just not what the plan's own wording described. Noted here rather than
  edited into the plan, per the review's optional item.

### Review fixes (`plans/mi-briefing-reading/review-stages1-4.md`)

**Required fix 1 — `type_prior.py`'s pinning test pinned against a copy of itself.**
`test_pinning_copied_rows_match_body_layer_object_model` asserted `type_prior._TYPE_TO_OP_CLASS`
against a hand-typed `expected` dict living in the same test file — both "sides" of that
comparison were maintained by the same hand, so a real drift in either table could never fail it.
Fixed by following `test_miz_mission_key.py`'s own precedent exactly (one externally-fixed value
both sides' tests assert against independently): a single `_PINNED_TYPE_TO_OP_CLASS` tuple,
computed once by running body-layer's real `profile_for` against every row (checked 2026-12-07),
copied verbatim into **both** `mission-interpreter/tests/test_filter_type_prior.py` and the new
`body-layer/tests/test_object_model_type_prior_pin.py`. Neither subproject imports the other —
mission-interpreter's test asserts `type_prior.py`'s own table against the anchor; body-layer's
new test asserts `profile_for`'s real result against the same anchor. A drift on either side now
fails that side's own test.

**Required fix 2 — non-finite float parses in Stage 4's new fields.** `miz/reader.py`'s
`_parse_coalition` (`Coalition.bullseye`) and `_parse_group` (`Group.frequency`) both did a bare
`float()` on untrusted `.miz` content with no finiteness check. Added `_finite_float` (mirrors
`runtime/route_read.py`'s own `math.isfinite` precedent) and routed both parses through it —
non-finite degrades to `None`, the same outcome a *missing* field already gets, rather than
propagating a NaN/Inf into `schema.briefing_facts._bullseye_name`'s world-model call or
`BriefingFacts.friendly_flights[].frequency_mhz`. `schema/briefing_facts.py::_build_weather`'s own
`qnh`/`temperature`/`cloud_base`/`groundTurbulence`/per-level wind conversions got the same
treatment via a local `_finite_or_none` helper: any of the four scalar fields non-finite degrades
the whole `Weather` to `None` (same posture as a missing required field); a non-finite `speed`/
`dir` on one wind level drops only that level, same as a missing one already does. Tests: 6 new in
`test_reader.py` (`_finite_float` directly, plus `_parse_coalition`/`_parse_group` with a
NaN/Inf-carrying hand-built node, each paired with a finite-value control case) and 5 new in
`test_schema_briefing_facts.py` (`_build_weather` called directly with each scalar field in turn
set to NaN/Inf, plus the per-level wind skip).

**Optional refinements addressed**: `player_intent/main.py::interpret`'s docstring no longer says
"known_threats" (removed by Stage 1); the `SCHEMA_VERSION` cadence note above.
