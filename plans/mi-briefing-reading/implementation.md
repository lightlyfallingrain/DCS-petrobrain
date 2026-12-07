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

### Implementation Summary (Stages 5–7)

Implemented Stages 5–7 of `plans/mi-briefing-reading/plan.md` in mission-interpreter: Stage 5
(narrative sections from the model), Stage 6 (territory geometry + legend question, U5), and
Stage 7 (fixed-template printed brief). All checks (`ruff format --check`, `ruff check`,
`mypy --strict`, `pytest`, `.claude/scripts/fast-tests.sh mission-interpreter`) pass on the final
state.

### Files Changed

- `src/schema/briefing_narrative.py` (new, Stage 5) — `BriefingNarrative`
  (`mission_summary`/`threat`/`support`/`friendly_operations`).
- `src/schema/understanding.py` — `purpose`/`task` replaced by `narrative: Tagged[BriefingNarrative]
  | None` (Stage 5); new `territory: Tagged[Territory] | None` (Stage 6).
- `src/synth/prompts.py` — `build_messages` takes `own_side`; `RESPONSE_SCHEMA` restructured to one
  `narrative` object; system prompt rewritten; only the resolved own side's task text is read
  (`_SIDE_TASK_FIELDS`), closing alignment Finding 1.
- `src/synth/synthesize.py` — parses the `narrative` object instead of `purpose`/`task`; same
  defense-in-depth validation posture, extended to `support`/`friendly_operations` list typing.
- `src/player_intent/questions.py` — `_detect_purpose_or_task_question` replaced by
  `_detect_narrative_question` (one question, not two); new `_detect_legend_questions` (Stage 6),
  driven by `legend_candidates` (`schema.territory.candidate_legend_colours`), a new
  `detect_questions` parameter defaulting to `()`.
- `src/player_intent/console.py` — `run` gains `legend_candidates` (new, last, default `()`),
  forwarded to `detect_questions` unchanged.
- `src/schema/territory.py` (new, Stage 6) — `FilledArea`/`TerritoryLine`/`Territory`/
  `LegendColourCandidate`; `objects_in_scope`, `extract_territory`, `candidate_legend_colours`,
  `join_legend_answers`; `rect` corner rotation, `free`/`Line` relative-point translation, the
  `RRGGBBAA` alpha-byte filled-area test, `oval` exclusion — all per the plan's U5 geometry
  decision, confirmed against Flaming Aleppo's real drawing bytes directly (see Notable
  Discoveries).
- `src/player_intent/main.py` — `synthesize_mission_understanding` call threads `own_side`; new
  territory extraction/legend-candidate computation before `console.run`, and the legend-answer
  join after it, setting `understanding.territory`.
- `src/runtime/compact.py`/`compile.py` — `purpose`/`task` replaced by one `narrative`
  reconciliation (`_reconcile_narrative`, same mechanism, one question instead of two); **also
  closes a gap left open by Stages 1–4**: `type_prior`/`briefing_facts` (declared on
  `MissionUnderstanding` since Stages 3/4, but never threaded through `compile_current_mission`
  into `RuntimeMissionUnderstanding`) and the new `territory` are now carried straight through —
  without this, the plan's own "How far Petrovich's data travels" section (type_prior/territory
  "reach body-layer exactly the way every other compact field already does") would have been false
  for the actually-built pipeline. Found during the Stage 1b test-impact check (`grep` for existing
  tests touching `compact.py`/`compile.py` showed none asserting these fields).
- `src/schema/briefing_facts.py` (Stage 7 addition to the already-built Stage 4 module) —
  `NavLeg` gains `from_place_name`/`to_place_name` (reusing the already-enriched `world_ref` each
  route point carries, no new world-model lookup); `BriefingFacts` gains `own_callsign` (resolved
  via the same `_callsign_display` every other unit's callsign already uses) — both needed for
  Stage 7's rendering (the explore notes' "Flight: 1 * Mi-8 callsign 800" / "group name: 800"
  lines and the nav table's place names).
- `src/service/briefing_text.py` — `render_briefing`/`_item`/`_plain` (the generic key-value dump)
  replaced by `render_pilot_briefing` (fixed template, explore-notes' own section order) and
  `render_briefing_report` (wraps it with the run title + console-answers appendix, for
  `service/runs.py`'s two print sites). `answers_from_understanding` unchanged.
- `src/service/runs.py` — both print sites (`_run_one`, `_print_saved_reading`) now call
  `render_briefing_report`. `_print_saved_reading` reads the full `understanding.json` (not the
  compact `reading.json`) so it has `briefing_facts`/`narrative` to render from.
- `src/service/store.py` — one docstring sentence corrected: `understanding.json` is no longer
  *entirely* opaque to every reader in this service (`render_pilot_briefing` reads
  `briefing_facts`/`narrative` back as plain dicts for the reused-reading printout) — pruned per
  "when you change code, read the comment attached to it," even though this file's own code wasn't
  touched.
- Tests: `tests/test_schema_territory.py` (new); `tests/test_synth_synthesize.py`,
  `tests/test_player_intent_questions.py`, `tests/test_player_intent_console.py`,
  `tests/test_runtime_compile.py`, `tests/test_runtime_compact.py`, `tests/test_player_intent_main.py`,
  `tests/test_schema_understanding.py`, `tests/test_service_store.py`,
  `tests/test_service_briefing_text.py` (rewritten), `tests/test_schema_briefing_facts.py` (two new
  tests), `tests/test_service_server.py` (one assertion updated), `tests/conftest.py`
  (`HAPPY_OLLAMA_RESPONSE` restructured; two new real-sample path constants).

### Tests Added

- `tests/test_schema_territory.py` — `objects_in_scope` (Common + own-coalition layer, own_side
  `None`, hidden objects excluded, no-drawings case); `free`/`rect` (including a synthetic
  non-zero-`angle` rotation, since the real sample's only `rect` has `angle: 0`) outline geometry;
  `oval` never emitted; zero-alpha fill excluded; `Line` carried uncaptioned; hidden label never a
  nearest-label candidate; non-finite point drops the whole shape (Sane values, always);
  `candidate_legend_colours` dedup; `join_legend_answers` matches by colour, `None` when never
  asked; one skip-guarded real-Flaming-Aleppo test (three-plus distinct colours, the reference
  rectangle excluded, two lines).
- `tests/test_synth_synthesize.py` — only the resolved own side's task text reaches the prompt
  (two-sided-briefed fixture); no own side carries no task text; `description_text`-only mission
  (E9); happy-path narrative population; `FACT`-claiming rejection; malformed `narrative.value`
  sub-fields each rejected.
- `tests/test_player_intent_questions.py`/`test_player_intent_console.py` — narrative free_text/bool
  questions (collapsed from the two-question purpose/task mechanism); legend questions one per
  distinct candidate, nearest-label clause present/absent; `legend_candidates` forwarded through
  `console.run`.
- `tests/test_runtime_compile.py` — narrative reconciliation (never-populated/confirmed/rejected/
  untouched, mirroring the retired purpose/task tests exactly); `type_prior`/`briefing_facts`/
  `territory` passthrough.
- `tests/test_service_briefing_text.py` — the Rescue Angels worked-example numbers rendered through
  the fixed template, section order, empty-section omission, radio-presets-last; narrative-absent
  degrades gracefully; `friendly_flights` present on facts but never rendered (U3).
- `tests/test_schema_briefing_facts.py` — `own_callsign` resolution; nav-leg place names from the
  already-enriched route.

### Checks

(mission-interpreter/ — world-model/ and aircraft-layer/ untouched)

- ruff format --check: pass
- ruff check: pass
- mypy --strict (`cd mission-interpreter && .venv/bin/mypy src`): pass, 42 source files
- pytest (full suite, `.venv/bin/python -m pytest tests -q`): 217 passed, 4 skipped (the real-sample-
  guarded tests, including the new territory one — `win-mac-sync/` third-party content is not
  present inside this worktree, only in the main checkout, see Notable Discoveries)
- `.claude/scripts/fast-tests.sh mission-interpreter`: 195 passed, 4 skipped

### Deviations from the plan, with reasons

1. **`render_pilot_briefing(facts, narrative)` takes `Mapping[str, Any]` (an already-`asdict()`'d
   dict), not real `BriefingFacts`/`BriefingNarrative` dataclass instances**, as the plan's own
   signature sketch names. Reason: `service/runs.py`'s reused-reading path only has the stored
   `understanding.json`'s plain JSON dict (`service/store.py`'s own "never reconstructed
   dataclasses" convention) — reconstructing real dataclasses from it would be a second, parallel
   deserializer. A fresh run converts its real objects via `dataclasses.asdict` once, at the one
   call site, so both paths share the one renderer. Documented in `briefing_text.py`'s own module
   docstring.
2. **The nav table does not reproduce the mission author's exact prose** (explore notes'
   "Taftanaz > 325 deg, 37 km > Ryehanli area... ELT on ARK-UD channel 4, Taftanaz"). That sentence
   blends structured nav data with a free-text operational detail (the ELT channel) that is not
   itself a `BriefingFacts` field anywhere in this pipeline. Each leg instead renders as
   `<place or WPn> -> <bearing>°, <distance> km -> <place or WPn+1>`, using the newly-added
   `NavLeg.from_place_name`/`.to_place_name`.
3. **"Radio presets appended at the end" is realised as the last lines of the single final "Take
   off and departure" section, not a separate trailing section.** The plan's Implementation Plan
   text ("Take off and departure (field name, frequency, loadout)... then radio presets appended at
   the end") reads as naming two things; read against the explore notes' own worked layout (where
   the frequency list sits inside "Take off and departure," which is itself the brief's last
   section), the simpler, consistent reading is one section whose own last lines are the radio
   presets — avoiding inventing a second "ownship group frequency" field that doesn't exist on
   `BriefingFacts` (only friendly flights carry `Group.frequency`).
4. **The legend question's "(nearest label: '<label>', if any)" clause is omitted entirely when no
   label is found**, rather than always printed with "if any" literally in the text — read as
   describing the clause's conditionality, not a literal fixed suffix.
5. **`type_prior`/`briefing_facts`/`territory` passthrough added to `RuntimeMissionUnderstanding`/
   `compile_current_mission`**, not named as its own plan stage — see the Files Changed entry for
   `runtime/compact.py`/`compile.py` above. Without it the plan's own "How far Petrovich's data
   travels" section would not hold for the pipeline as actually built.
6. **Step 1b check**: grepped every test touching `compact.py`/`compile.py`/`questions.py`/
   `console.py`/`main.py`/`schema/understanding.py`/`synth/prompts.py`/`synth/synthesize.py`/
   `service/runs.py`/`service/briefing_text.py`/`service/store.py` before starting. The plan's own
   Affected Modules list was accurate for which files would change; the gap found was the one named
   in #5 above (no existing test asserted `type_prior`/`briefing_facts` ever reached
   `RuntimeMissionUnderstanding` — because nothing did).
7. **Commits: one combined commit for Stages 5–7, not three.** Unlike Stages 1–4 (each
   independently buildable/testable, per that section above), Stages 5–7 share five files whose
   changes are not independently separable without substantial rework: `schema/understanding.py`
   (narrative field added by Stage 5, territory field by Stage 6, in the same dataclass),
   `player_intent/questions.py`/`console.py`/`main.py` (Stage 5's narrative wiring and Stage 6's
   legend/territory wiring touch the same functions' bodies and signatures), and
   `runtime/compact.py`/`compile.py` (Stage 5's narrative reconciliation and the Stage
   3/4/6-closing passthrough fix share the same dataclass/function). I attempted the same
   roll-back-and-reconstruct approach Stages 1–4 used (confirmed working: reverted
   `schema/understanding.py`, `player_intent/questions.py`, `player_intent/console.py` to a
   Stage-5-only state, format/lint/mypy clean) but the test suite at that checkpoint would have
   needed `test_schema_territory.py` deleted, `test_player_intent_questions.py`/
   `test_player_intent_console.py`'s legend tests removed, and `test_runtime_compile.py`'s
   territory-passthrough test removed — then re-added for Stage 6, then Stage 7's own facts/
   rendering changes layered on top. Given the orchestrator's explicit fallback ("one commit naming
   all three stages and saying why it couldn't be split"), I took that path rather than spend
   further time on a reconstruction whose main value (an independently-bisectable history) is
   already covered by this plan's own stage boundaries being documented here and in `plan.md`.

### Notable Discoveries

- **The 2026-12-07 "third pass" research note's object counts were off by one in two places**,
  confirmed directly against Flaming Aleppo's real `mission` file: the real counts are **10** `free`
  polygons (not 9) and **18** `TextBox` objects (not 20); `rect` (1), `oval` (3), `Line` (2) were all
  correct. This does not affect the implementation (the alpha-byte/scope rules are the same
  regardless of count) but is worth a one-line correction in the research note if it is read again
  for a future stage.
- **Rendering both example missions end to end** (no live Ollama/world-model reachable from this
  worktree; see the verbatim output in the implementer's report) confirmed the whole Stage 5–7
  pipeline runs correctly against real files: Rescue Angels produces a clean brief with no
  territory (no drawings in that mission) and an empty Flaming-Aleppo-shaped `type_prior` is not
  the case — Flaming Aleppo's own run correctly extracts 10 filled areas / 2 lines / 6 distinct
  legend colours and a non-trivial `type_prior` for both sides.
- **`win-mac-sync/` is not present inside an agent worktree** (confirmed: it exists only in the main
  checkout, `/Users/sg/Code/DCS-petrobrain/win-mac-sync/`) — the new skip-guarded real-sample test in
  `test_schema_territory.py` correctly skips here and would run in the main checkout or a worktree
  that has it. Rendering the two example briefs for this report was done by invoking this
  worktree's own `.venv`/`src` against the main checkout's absolute file paths directly (not copying
  the files anywhere).

### Review fixes, Stages 5-7

Addressed the one Required Fix from `plans/mi-briefing-reading/review-stages5-7.md` (MI-7): a
stored reading from before this plan's own `SCHEMA_VERSION` 1->2 bump was reported "done" forever,
because `ReadingStore.has_reading` was a bare `Path.exists()` check with no version awareness, while
`load_reading` (the only method the module docstring's "not current" invariant actually described)
was. `RunManager.state_of`/`request_full` and `announce_mission_start` all gate on `has_reading`, so
all three inherited the gap.

**Fix**: `has_reading(key) = self.load_reading(key) is not None`, exactly the shape the review
suggested — every caller now gets the "done means current" guarantee for free, and a stale reading
is treated identically to no reading at all (triggers a fresh run via `request_full`). Also updated
`store.py`'s module docstring, which previously stated the "not current" invariant only in terms of
`load_reading`'s own caller — now says `has_reading` shares it and why a bare existence check would
have been wrong.

**body-layer caller checked, no change needed**: `mission_reading_client.py`'s `_run_full`/
`_fetch_route` only ever read the MI service's own `GET /readings/{key}` response's `state`/
`reading` fields verbatim — both already reflect the fixed, schema-aware `state_of`/`load_reading`
server-side, so a stale key now surfaces as a non-`"done"` state over HTTP (traced the call chain:
`belief.briefing`'s `request_full` -> client's background worker -> `POST .../full` ->
`RunManager.request_full`, which now actually queues a fresh run for a stale key instead of
short-circuiting). No code in `body-layer/src/mission_reading_client.py` needed to change.

**Test added**: `tests/test_service_runs.py` (new file — no existing file exercised `RunManager`
against a stored reading, per the review's own note that `test_service_store.py` tests `ReadingStore`
in isolation and `test_service_server.py` never stores anything but a current-schema reading).
`test_state_of_does_not_report_a_stale_reading_as_done` and
`test_request_full_queues_a_fresh_run_for_a_stale_reading` build a `ReadingStore` with a stored
route plus a hand-written pre-bump reading (`schema_version: 1`, none of Stage 7's required keys)
and assert directly on `RunManager.state_of`/`request_full`'s return values — no HTTP server needed,
since the bug is in the pre-run decision, not the run itself. **Counterfactual run**: reverted
`has_reading` to the bare `Path.exists()` check, confirmed both new tests fail with
`AssertionError: assert 'done' == 'queued'` (the exact defect), restored the fix and confirmed by
`shasum` that `store.py` matched its pre-revert content, re-ran green.

**Checks** (from inside this worktree, `.venv` symlinked from the main checkout and removed before
handoff): `ruff format --check src tests` pass, `ruff check src tests` pass, `mypy --strict src` (42
source files) pass, full `pytest` (219 passed, 4 skipped — two more than the prior pass's 217, both
new), `.claude/scripts/fast-tests.sh mission-interpreter` (197 passed, 4 skipped) pass.

**Comment pruning**: none beyond the one docstring line corrected above (the `has_reading` method
itself had no prior comment to prune — it was two lines with none).
