### Implementation Summary

Fixes the pilot's brief LAN page (MI-8) per the user's first real test,
`docs/acceptance/2026-12-08-brief-page-feedback.md`, plus a mid-task
amendment on item 7 (bring the text's "what they do" phrase into the
Allied operations table rather than dropping it). Video game add-on
(DCS World). All nine spec items addressed; details and one measured
discrepancy below.

### Files Changed

- `mission-interpreter/src/filter/relevance.py` — `_named_in_order`
  renamed to public `named_in_order`; reused by `schema.briefing_facts`
  for the new own-flight fold (item 3) instead of re-walking the route.
- `mission-interpreter/src/miz/weapon_short_names.py` — new
  `total_round_count(clsid, pylon_count)` (item 2): Shturm/Ataka ATGM
  pylons are halved first (`_is_paired_atgm`, detected from the
  generated long name's own `"- ATGM,"` marker plus the family name,
  not a CLSID hand list — derives from data per the task's own
  instruction), every other counted store multiplies by the raw pylon
  count. New `loadout_display_items(pylons, stations)`: the one shared
  formatter that both `service.briefing_text` and
  `schema.pilot_brief_page` now call (previously each had its own
  near-identical loop).
- `mission-interpreter/src/schema/briefing_facts.py` —
  `BriefingFacts.mission_name` (item 1: `raw.briefing.sortie`,
  dictionary-resolved, falling back to `raw.theatre` when empty — never
  the storage key hash, which this module has no access to at all).
  `_build_friendly_flights` now returns `(flights, own_wingman_units)`:
  any own-side flight/helicopter-or-plane group linked to *ownship's
  own group* by a `Follow`/`Escort` order (either direction,
  `filter.relevance.named_in_order`) is folded into the Flight line's
  own count and removed from the table and from the ordinary
  Follow-fold clustering (item 3) — not merely hidden by the page
  filter, since it is our own flight, not an ally's.
- `mission-interpreter/src/schema/pilot_brief_page.py` — the bulk of
  the change. New `_split_comms`: splits `narrative.comms` into (a)
  frequency-bearing lines (stay in `comms`, channel resolved from the
  file as before — item 7), (b) the player's own "own flight"
  self-description (dropped, or attached to the Flight line's new
  `note` field when it says more than that), (c) text-named contacts
  matched to an Allied-operations table row by `_match_flight_line`
  (callsign token first, falling back to an unambiguous type+count
  match among unmatched *relevant* rows — amendment), whose "what they
  do" phrase (`_role_text`) overrides that row's bare editor task label
  (`_allied_flights`), and (d) everything else, returned as plain notes
  under the Allied operations table. `allied_flights` (list) replaced
  by `allied_operations: {flights, notes}` (item 4, renamed). New
  `_friendly_ground_sort_key`/updated `_friendly_ground`: sorted by
  nearest own-route waypoint number, group's own editor name/ID dropped
  from the page (item 5). `ndbs` key renamed to `navaids` (item 8,
  page-JSON only — the stored `BriefingNarrative.ndbs` field is
  unchanged). New `_radio_presets_cockpit`: reshapes the raw
  `{radio_id: {channels}}` file data into
  `{"R-863": [{channel, frequency_mhz}, ...], "R-828": [...]}`, cockpit
  name and zero-based channel numbering via the existing
  `miz.radio_presets` table (item 9) — the page's `radio_presets` field
  was previously the unshifted raw file data.
- `mission-interpreter/src/service/briefing_text.py` — `_loadout_items`
  now a thin wrapper over the shared `loadout_display_items` (item 2,
  console brief gets the same fix).
- `mission-interpreter/static/index.html` — title/subtitle now
  `page.mission_name` (item 1); Flight renders `flight.note` when
  present; `renderAlliedOperations` (renamed from `renderAlliedFlights`)
  narrows the callsign/type/count columns and centres the count column
  (item 4), renders the leftover notes as plain lines, and the
  "Friendly ground:" sub-heading + lines beneath it with no quoted name
  (item 5); Comms and Navigation plan are now separate `.card`s (item
  6); "NDBs" heading renamed "Navaids", reads `page.navaids` (item 8);
  `renderRadioPresets`/new `renderRadioTable` render R-863/R-828 side
  by side as two channel/frequency tables (item 9).
- Tests updated/added across `test_schema_briefing_facts.py`,
  `test_schema_pilot_brief_page.py`, `test_miz_weapon_short_names.py`,
  `test_service_briefing_text.py`, `test_runtime_compile.py` (new
  required `mission_name` field on the one hand-built `BriefingFacts`
  fixture there).

### Deviations / findings (flagged, not silently resolved)

1. **Item 3 (own-flight fold) does not fire on the real CSAR mission's
   own 220→218 pairing.** Measured directly against `mission.miz`
   (python `-I`, read-only): group `220`'s own route carries only an
   `EngageTargets` task and group `218`'s route carries `AttackUnit`/
   `WrappedAction`/`ControlledTask` entries — **no `Follow`/`Escort`
   task names the other group at all**, and their routes/positions
   don't coincide either. The "Mi-24P flight 220 (wingman to 218)"
   wording in `mission_summary` is the model's own reading of the
   author's free-text briefing, not a structural `.miz` fact. So for
   *this* mission the Flight line stays `"Mi-24P x1"` and `218` stays
   in the Allied operations table (now with its role unmatched, keeping
   its editor task "CAS") — the mechanism is built and tested against a
   synthetic fixture
   (`test_own_group_follow_order_folds_lead_into_the_flight_line`)
   exactly as specified, and will fire the day a mission's `.miz` does
   carry that order. Said plainly because the acceptance doc's own
   "Assumptions taken" section had written "(as 220 → 218)" as a
   resolved fact; it was an assumption, and the real file doesn't bear
   it out.
2. **Loadout total rule, confirmed against the real pylon table**: the
   player's own CLSID `{B919B0F4-7C25-455E-9A02-CEA51DB895E3}` ("2 x
   9M114 Shturm") sits on stations 1, 2, 5, 6 — four distinct pylon-
   table entries. `total_round_count` halves that to 2 physical
   hardpoints × 2 missiles = 4, matching the user's own stated total
   verbatim. The CLSID `{6A4B9E69-64FE-439a-9163-3A87FB6A4D81}` ("20 x
   S-8KOM") on stations 3, 4 gives 20 × 2 = 40. Both reproduced exactly
   by rendering the real stored mission's page JSON (below).
3. **`mission_name` is `null` for the user's already-stored reading.**
   `BriefingFacts.mission_name` is a new field; the stored
   `understanding.json` was produced before this change and carries no
   such key, so `facts.get("mission_name")` degrades to `None` rather
   than erroring (confirmed by actually rendering the stored file — see
   below) — the page falls back to the literal "Mission" subtitle, not
   the hash, satisfying "never the hash" even here. A fresh run of this
   mission (MI-4 synthesis unaffected, no re-run needed for the rest of
   the page) would populate `"Counteraction"`.
4. **Role-matching is scoped to `relevant == True` rows only**
   (`_flight_candidate`): a text-named contact that happens to match a
   *non-relevant* flight's callsign/type+count is left as a note rather
   than attaching a role nobody would see — not exercised by the real
   mission (every friendly_flight in it is relevant) but covered by
   `test_comms_text_named_contact_with_no_match_stays_as_a_note`'s
   sibling logic path.
5. **`Follow` is kept narrower than the relevance order test's
   `Follow`/`Escort` pair was already stated to be in the predecessor
   stage** (`_FOLLOW_TASK_ID` for the ordinary other-to-other fold) —
   the *own-flight* fold reuses `named_in_order`, which does check both
   `Follow` and `Escort`, deliberately wider than the ordinary fold:
   folding a flight that merely *escorts* ownship into the Flight line
   reads as "this is really us," matching the spec's own wording ("the
   player's group is linked by a Follow/Escort order to a lead group").
6. **Friendly-ground sort key is the waypoint number only**, no
   along-route distance tiebreaker — `BriefingFacts.friendly_ground`
   carries no distance-along-route field, and the page layer has no
   waypoint coordinates to derive one from (only `nav_table`'s bearings/
   distances). The feedback's own parenthetical ("sort by wp number (or
   other location param)") treats this as acceptable; flagged per the
   project's "say what you pruned/simplified" norm.

### Tests Added

- `test_schema_briefing_facts.py`: `test_mission_name_from_sortie`,
  `test_mission_name_falls_back_to_theatre_when_sortie_is_absent`,
  `test_own_group_follow_order_folds_lead_into_the_flight_line`.
- `test_schema_pilot_brief_page.py`: renamed
  `test_allied_operations_and_friendly_ground_filtered_to_relevant_only`
  (shape change), `test_friendly_ground_sorted_by_waypoint_number`,
  `test_mission_name_comes_from_briefing_facts`,
  `test_loadout_totals_atgm_pylon_pairs_and_rocket_pods`,
  `test_radio_presets_reshaped_to_cockpit_name_and_zero_based_channel`,
  `test_comms_text_named_contact_matched_by_callsign_brings_role_into_table`,
  `test_comms_text_named_contact_matched_by_type_and_count_when_callsign_disagrees`,
  `test_comms_text_named_contact_with_no_match_stays_as_a_note`,
  `test_own_flight_comms_line_dropped_when_it_says_nothing_more`,
  `test_own_flight_comms_line_attaches_extra_role_to_flight_line`;
  renamed `test_comms_and_navaids_come_from_narrative`.
- `test_miz_weapon_short_names.py`:
  `test_total_round_count_halves_paired_atgm_pylons`,
  `test_total_round_count_does_not_halve_rocket_pods`,
  `test_total_round_count_none_for_a_store_with_no_leading_count`,
  `test_total_round_count_zero_pylons_is_none_not_zero`,
  `test_loadout_display_items_prints_the_total_not_the_bare_launcher_count`.
- `test_service_briefing_text.py`/`test_runtime_compile.py`: updated
  existing fixtures/assertions for the shape change (plan-mandated
  behaviour change, not a silent rewrite).

### Checks (mission-interpreter, from the worktree root; `.venv`
symlinked to the main checkout's for the run, removed before committing)

- `ruff format src tests`: 2 passes needed reformatting on the way (4
  then 3 files); final state: all files formatted, no diff.
- `ruff check src tests`: 2 `ISC004` findings on freshly-added test
  fixtures (implicit string concatenation inside a list literal), fixed
  by parenthesizing; final: all checks passed.
- `mypy src` (strict): clean, 48 source files.
- `pytest -q` (full suite): 339 passed, 5 skipped (same 5 pre-existing
  gitignored-real-sample-mission guards as before this pass).
- `.claude/scripts/fast-tests.sh mission-interpreter`: 172 passed, 2
  skipped.
- `node --check` on the extracted inline `<script>` from
  `static/index.html`: clean, both before and after the edits.
- All new tests confirmed passing **by name** in unfiltered output
  (plain `pytest tests/<file> -q`, not `-k`).

### Rendered against the real stored mission (read-only; `python3 -I`,
mission key `97f5efc0ab25...`)

Built `schema.pilot_brief_page.build_pilot_brief_json` directly against
the user's stored `understanding.json` (no server, no mutation):

```
mission_name: null   (see Finding 3 -- old stored reading predates this field)
mission_summary: "Caucasus, Mi-24P flight 220 (wingman to 218): ..."

Flight: Mi-24P x1 · callsign 220, Side red, Task CAS   (Finding 1: no structural fold)

Loadout: 4 x 9M114 Shturm (pylons 1, 2, 5, 6)
         40 x S-8KOM (pylons 3, 4)

Threat: infantry with MANPADS; self-propelled AAA; armor

Allied operations:
  Callsign  Type     Count  Mission
  108       Mi-8MT   1      Transport
  648       Su-27    2      friendly air cover
  111       Mi-24P   2      prior-strike pair
  803       Su-25    2      coordinate/be aware of friendly CAS
  218       Mi-24P   1      CAS
  notes:
    Airborne command - 'Zarya-1' - airborne command contact.
    Infantry company commander - 'Kulon' - infantry contact.
    GALI fortified locality commander - 'Bronya' - GALI locality contact.
    Outpost on west side of river - 'Strazh-4' - outpost contact.
  Friendly ground:
    Infantry AK group beside WP0, 37T GH 11387 29098
    Infantry AK group beside WP0, 37T GH 11443 29293
    Infantry AK group beside WP0, 37T GH 11765 29410
    2S6 Tunguska group beside WP0, 37T GH 11945 29222
    2S6 Tunguska group beside WP1, 37T GH 12594 23986
    Strela-10M3 group beside WP2, 37T GH 26042 21295
    T-72B group beside WP2, 37T GH 24944 22121
    ATZ-10 group beside WP3, 37T GH 26392 21414
    BTR-80 group beside WP3, 37T GH 26304 21428
    T-80UD group beside WP3, 37T GH 28999 19359
    Strela-10M3 group beside WP3, 37T GH 32949 18313

Comms:
  FARP ACHIGVARA (callsign 'Skala') - 127.5 MHz, R-863 radio, ch 0 - FARP contact.  [R-863 ch0]

Navigation plan:
  WP1  Atshgwara -> 142° -> Gudaa      2.4 km  37T GH 12735 27319
  WP2  Gudaa     -> 130° -> Sida      14.6 km  37T GH 23130 17127
  WP3  Sida      -> 80°  -> Khiatskha  7.1 km  37T GH 30195 17891

Navaids: (none in this mission's text)

Weather: Temp +27°C, QNH 1013.25 hPa / 760 mmHg / 29.92 inHg, Cloud base 1300 m, ...
Take off and departure: AB/FARP Atshgwara, Bullseye Khiatskha

Radio presets:
  R-863                      R-828
  ch0  127.5 MHz              ch0  21.5 MHz
  ch1  135.0 MHz              ch1  25.7 MHz
  ch2  136.0 MHz              ch2  27.0 MHz
  ch3  127.0 MHz              ch3  28.0 MHz
  ch4  125.0 MHz              ch4  30.0 MHz
  ch5  121.0 MHz              ch5  32.0 MHz
  ch6  141.0 MHz              ch6  40.0 MHz
  ch7  128.0 MHz              ch7  50.0 MHz
  ch8  126.0 MHz              ch8  55.5 MHz
  ch9  133.0 MHz              ch9  59.9 MHz
  ... (16 channels total on R-863, from the real file's own 1..16)
```

No re-run of the mission was required — the page renders from the
stored `understanding.json` at request time, as before.

### Notable Discoveries

- `filter.relevance._named_in_order` had exactly one caller before this
  pass; renaming it public and reusing it for the own-flight fold cost
  nothing and avoided a second order-task parser.
- The real mission's own comms text and friendly-flight table
  disagree on callsigns for one pair (text "255" vs. editor "111") —
  already known from the Stage 4/MI-8 implementation log; this pass's
  type+count fallback is exactly what resolves it without a guess.

## Follow-up (this pass, post-Reviewer, `plans/mi-brief-page-fixes/review.md`)

Three small items from the review's Optional Refinements plus a user-flagged
duplicate. Branch unchanged; base tip `e9926ce5`.

### 1. Skala comms line showed the radio/channel fact twice

Chose **both** of the two options the task offered, not one instead of the
other: a code-side strip (works for stored readings produced before this
change, which the project's "stored readings must still render" posture
requires) **and** a minimal system-prompt tweak (so a fresh MI-4 run stops
writing it in the first place).

- `schema/pilot_brief_page.py`: new `_MODEL_RADIO_CHANNEL_RE` (built from
  `miz.radio_presets.ZERO_BASED_RADIOS` — the project's own closed radio-name
  set, not a second hand list), matching `", <radio> radio, ch <n>"` case-
  insensitively. `_comms_item` applies it to `text` **only when `channels` is
  non-empty** — i.e. only when code actually resolved a fact to replace the
  model's wording with; a line whose frequency resolves no preset is left
  untouched, since stripping it then would just delete information with
  nothing to put in its place.
- `synth/prompts.py`: `_SYSTEM_PROMPT`'s comms-section instruction now says
  "name the frequency but never the radio name or channel number, which are
  added separately" — the smallest edit that stops the model writing the
  redundant fact, without touching the JSON schema, the required-fields list,
  or any existing fixture/stored-reading shape (no prompt test exists in this
  subproject to update).
- Verified against the real Skala line directly (both as a unit test and by
  re-rendering the stored `understanding.json`, below): `"... 127.5 MHz,
  R-863 radio, ch 0 - FARP contact."` → `"... 127.5 MHz - FARP contact."`
  `radio_channels: ["R-863 ch0"]` — single occurrence, code's own fact.
  A line with no frequency match (`test_comms_keeps_models_wording_when_
  no_channel_resolves`) is left byte-for-byte unchanged, proving the strip
  only fires when there's a replacement fact in hand.

### 2. One-line comment on `total_round_count`'s ownship-only assumption

Added directly above the halving line in `miz/weapon_short_names.py`:
names the Mi-24P-specific two-pylon-per-hardpoint assumption, the concrete
counter-example (`{CHAP_8x9M120_Ataka_V}`, a different airframe's rack), and
*why* it's safe today (the one call site, `_build_loadout`, is reachable only
from ownship's own loadout, and ownship is always Mi-24P in this project) —
the reviewer's own wording, not re-derived.

### 3. `math.isfinite()` on the two radio-preset frequency reads

- `miz/radio_presets.py::channels_for_frequency` — the `is_number` guard now
  also requires `math.isfinite(freq)`, matching this module tree's sibling
  float-parses (`schema.briefing_facts._finite_or_none`, `miz.reader.
  _finite_float`, `filter.relevance._finite_point`).
- `schema/pilot_brief_page.py::_radio_presets_cockpit` — same guard on
  `frequency` before it's appended to the page's own radio-preset entries.
- **Counterfactual actually run, not assumed** (per this project's own rule):
  without the guard, `float("inf") == float("inf")` is `True` in Python, so a
  stored `inf` frequency would wrongly match a query of `inf` in
  `channels_for_frequency` — confirmed by evaluating it directly before
  writing the fix. `_radio_presets_cockpit` has no comparison to mask the gap
  at all: every numeric value, finite or not, was being appended verbatim
  before this guard, confirmed the same way. Both counterfactuals are now
  pinned by `test_channels_for_frequency_rejects_non_finite_stored_frequency`
  and `test_radio_presets_rejects_non_finite_stored_frequency`.

### Tests added (this pass)

- `test_schema_pilot_brief_page.py`:
  `test_comms_strips_models_own_radio_channel_wording_when_resolved`,
  `test_comms_keeps_models_wording_when_no_channel_resolves`,
  `test_radio_presets_rejects_non_finite_stored_frequency`.
- `test_miz_radio_presets.py`:
  `test_channels_for_frequency_rejects_non_finite_stored_frequency`.

### Checks (this pass, from the worktree root, `.venv` symlinked and removed
before each commit)

- `ruff format src tests`: 2 reformatting passes during dev (final: clean).
- `ruff check src tests`: 2 `ISC004` findings on the new test fixtures
  (implicit string concatenation inside a list literal), fixed by
  parenthesizing; final: all checks passed.
- `mypy src` (strict): clean, 48 source files.
- `pytest tests -q` (full suite): 343 passed, 5 skipped (4 new tests over
  the prior pass's 339).
- `.claude/scripts/fast-tests.sh mission-interpreter`: 197 passed, 2 skipped.
- All new tests confirmed passing **by name** in unfiltered `-v` output
  (not `-k`).

### Re-rendered Comms line (real stored mission, read-only, no re-run)

```json
[
  {
    "text": "FARP ACHIGVARA (callsign 'Skala') - 127.5 MHz - FARP contact.",
    "radio_channels": ["R-863 ch0"]
  }
]
```
