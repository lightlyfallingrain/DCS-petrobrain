# BL-B12 — implementation (first batch: Stages 1, 2, 4, 5, 6)

DCS World video game add-on (Mi-24P), single-player; nothing here touches real hardware.

Performed by the main loop under `/non-agentic-workflow` (session model Opus). Plan:
`plans/bl-b12-iff/plan.md` (Amendments 1–2, U13 correction). Not built in this batch: Stage 3
(free-text box read by the model), Stage 7 (hostile), Stage 8 (voice override), Stage 9 (looks) —
U9's second batch.

### Implementation Summary

- **MI (Stage 1)** — the pilot gives the front and areas on the brief page: a full-width
  "Questions for Petrovich" card above the brief, five typed boxes in the entry syntax (U11),
  one row per drawn colour (enemy area / known enemy / friendly / neutral / ignore) and per drawn
  line (frontline?), a friendly-side choice when the route cannot decide, a free-text box (stored,
  read later), **Send**. Send `PUT`s `/missions/{key}/edits/areas`; MI compiles it against the
  mission (WP0's MGRS as shorthand context; friendly side from WP0, WP1, last landing WP) and
  stores input + picture + per-entry refusals in the existing revisioned edit-doc store (third
  doc beside `brief`/`nav`). Refused with `409` once `POST /missions/{key}/airborne` (or the old
  `finish-without-answers`) arrives, until the mission starts again.
- **MI console retired** (round 8): `player_intent/console.py`, `questions.py` and their tests
  deleted; `interpret()` takes no console; runs never pause at `awaiting_answers`;
  `--no-questions` removed from the service, CLI, run script; launcher comment updated.
  `colour_name` moved to `schema.territory`. `MissionUnderstanding.player_intent` left in the
  schema, always empty, so stored readings keep their shape.
- **MI (Stage 2)** — `POST /missions/{key}/draw-areas` → an "areas" HQ sheet from the **last sent**
  picture: frontline black with "friendly" written on its friendly side, areas closed in the own
  coalition's colour (enemy/known enemy the other's, neutral black), one kind word per entry. Only
  the button draws (U13 correction); Send never does.
- **body-layer (Stage 4)** — ground starts (cold **or hot**, U12) request the full MI run
  (`BriefingState.cold` renamed `ground_start`). With the reading in and on the ground, the areas
  are polled every 3 s (revision-keyed, `?since=`), parsed and checked (`belief.area_picture`)
  into `MissionReading.area_picture`; at lift-off MI is told "airborne" and the areas are fetched
  one last time. Questions line (`MISSION_QUESTIONS_LINE`) and finish-without-answers removed.
- **body-layer (Stage 5)** — `belief/area_picture.py` (leaf): parse, `area_at` (area beats line;
  known enemy beats enemy area; other overlaps → none; no side past a line's ends),
  `border_distance_m` (only edges where the side changes), `area_to_speak`. `belief/iff.py`:
  `iff_context` from the compact artifact (own side, per-side classes, briefed friendly ground)
  and `evaluate_iff` — cue order per the plan's diagram; groups judged as one.
- **body-layer (Stage 6)** — the runner refreshes `enrichment.iff_facts`/`area_picture` each poll;
  `_add_enrichment_facts` adds `facts["iff"]`/`facts["area"]`; `_contact_report_text`,
  `render_group_report` and `render_group_disclosure` speak the verdict lead and the area word;
  `CalloutScheduler` tells a changed verdict once: *"Update, <what> <where> is <IFF>."*

### Files Changed

mission-interpreter
- `src/schema/area_picture.py` (new) — entry syntax parser, friendly side, wire shape.
- `src/coords/__init__.py` — `snail_cell_outline` (snail square corners via MGRS).
- `src/service/areas.py` (new) — `drawn_rows`, `compile_areas` (Send).
- `src/service/server.py` — `edits/areas` doc, `/airborne`, `/draw-areas`, page JSON
  `area_questions`/`airborne`; finish-without-answers marks airborne.
- `src/service/store.py` — `EditDoc` gains `"areas"`.
- `src/service/chart_route_sender.py` — `areas_marks`, `AREAS_SHEET_NAME`.
- `src/service/runs.py`, `__main__.py`, `player_intent/main.py`, `player_intent/__init__.py`,
  `schema/understanding.py`, `schema/territory.py` — console retirement.
- `static/index.html` — the questions box and its Draw on map button.
- deleted: `player_intent/console.py`, `player_intent/questions.py`.

body-layer
- `src/belief/area_picture.py`, `src/belief/iff.py` (new).
- `src/belief/briefing.py` — `ground_start`, areas polling/airborne, `AreasResultInput`,
  `MissionReading.area_picture`.
- `src/mission_reading_client.py` — `fetch_areas`, `mark_airborne`; finish removed.
- `src/belief/enrichment.py`, `src/belief/tools.py` — `iff_facts`/`area_picture`, facts.
- `src/belief/speech.py` — `_iff_lead`, `_area_clause`, `_with_group_iff`, `render_iff_update`.
- `src/belief/callouts.py` — `_told_iff`, `_iff_update`, `_iff_key`.
- `src/belief/crew_console.py`, `src/body.py` — questions line gone; `_refresh_iff`; dispatch.
- `config/defaults.toml` — regenerated (5 new constants, rendered first sentences read).

other: `run-scripts/run-mission-interpreter.sh`, `launcher/src/launcher/services.py` (comment),
`body-layer/ROADMAP/BL-B163.md`, `BL-B164.md`, backlog index.

### Tests Added
- MI: `test_schema_area_picture.py` (17), `test_coords_snail_outline.py` (5),
  `test_service_areas.py` (11: compile, zone context, refusals, malformed docs, HTTP Send/GET
  since/409 airborne/reopen, draw-areas 503), `test_chart_route_sender.py` (+2 areas marks,
  non-finite refused), `test_service_server.py` (page JSON area questions + airborne).
- body-layer: `test_area_picture.py` (16), `test_iff.py` (13), `test_iff_speech.py` (10, incl. the
  scheduler update end to end), `test_briefing.py` (hot start, airborne, areas polling, stale and
  carried-over areas), `test_mission_reading_client.py` (fetch/refuse/airborne order).
- Rewritten for the retired behaviour (plan-scoped, user direction round 8): the console/
  questions tests (deleted), `test_player_intent_main.py` (no `--no-questions`; interpret end to
  end with no answers), `test_service_runs.py`, `test_service_server.py` console titles,
  `test_briefing.py` rows 4/7/10, `test_crew_console.py` briefing-line tests,
  `test_mission_reading_client.py` finish test.

### Checks
- mission-interpreter: ruff format/check pass; mypy strict pass (55 files); pytest 590 passed,
  5 skipped; node `tests/js` pass; page script `node --check` pass.
- body-layer: ruff format/check pass; mypy strict pass (108 files); fast-tests 3768 passed,
  4 xfailed.
- launcher: comment only; its venv is not in the main checkout, not run.

### Accepted decisions ledger
U1 (player defines front/areas) — Stages 1, 2 · U2 (no briefing-text reading) — Stage 4 dropped ·
U3 (WP0/WP1/landing) — `service.areas._friendly_points` · U4 (1 km) — `IFF_BRIEFED_POSITION_MATCH_M`
· U5 (area word with a verdict) — `_contact_report_text` · U6 (update wording) — `render_iff_update`
· U7 (readback) — Stage 8, second batch · U8 (suspected friendly) — `belief.iff._evaluate_one` ·
U9 (batching) — this batch · U10 (neutral always) — `area_to_speak` · U11 (syntax) —
`schema.area_picture.parse_box` · U12 (hot runs MI, air unchanged) — `briefing._apply_route_result`
· U13 (page only; map by button) — `/draw-areas` only · U14 (point = 1 km circle) —
`KNOWN_ENEMY_POINT_RADIUS_M` · U15 (overlaps) — `area_picture.area_at`.

### Notable Discoveries
- **A short snail/MGRS takes WP0's zone and 100 km square** — a reference in another zone must be
  typed in full (e.g. WP0 in 36S, target square in 37S). Correct, but the page hint should say so
  if it bites in use.
- **A known-enemy square deep in enemy ground is not a border** — the first `border_distance_m`
  counted every edge, which made a far tank "near the front". Now only edges where the side
  changes count; test pinned.
- **No ground-truth coalition exists in body-layer** — the plan's truth-log scoring is deferred to
  `[[BL-B164]]`.
- **`test_request_full_polls_until_done_and_deposits_each_state` is timing-flaky** (10 ms poll vs
  drain): failed once in a parallel run, 5/5 alone; pre-existing, not touched beyond renaming its
  stale `awaiting_answers` fixture state.
- **The verdict is deliberately outside the group `content_signature`** — a change is told by the
  update line, not by re-disclosing the group.
- The questions box does not poll other devices for areas sent elsewhere (brief/nav edits do);
  one device is the expected use. Noted, not built.
- MI-B7's "Done when" is met (Petrovich uses the drawn-area legend, now as page rows) — close it
  at DoD.
- Behaviour constant outside body-layer: MI's `KNOWN_ENEMY_POINT_RADIUS_M` (1000 m) would want
  the tuning mechanism if MI grows one.

---

## Second batch — Stages 3, 7, 8, 9 (2026-12-16)

Performed by the main loop under `/non-agentic-workflow`, on `feature/bl-b12-iff` fast-forwarded to
`main` `de443593`. Built in the order 7, 9, 8, 3 (smallest and body-layer-only first).

### Files Changed
- **Stage 7 — hostile.** `body-layer/src/belief/iff.py`: `IffBelief.hostile`; `_cue_in_reach`
  (ownship inside `threat.envelope_for` range and minimum height, no hysteresis or LOS — a word in a
  report, not a tracked state), `_cue_hostile` (in reach, `firing_targets_ownship`,
  `firing_visible`); applied only to an `enemy` verdict; one hostile member makes its group
  hostile. `evaluate_iff(..., ownship)`. `body.py` passes `enrichment.ownship`, adds `hostile` to
  the facts. `speech._iff_lead`: "Hostile"/"Suspected hostile" in place of "Enemy". The update
  key stays `(verdict, strength)`, so enemy↔hostile is never announced (Q4).
- **Stage 9 — looks.** `optic_policy.LookTarget.believed_enemy`; `_glass_can_improve`'s
  exact-location clause is `(watched or believed_enemy) and gain ≥ EXACT_LOCATION_MIN_GAIN_M`;
  ordering unchanged (exact location stays last). `look_target_for(..., believed_enemy)`;
  `body._look_targets(store, ownship, iff_facts)`.
- **Stage 8 — voice override.**
  - audio-adapter: token `set_identification` (`vocabulary.TOKENS`, three bias phrasings),
    `IDENTIFICATION_WORDS`/`IDENTIFICATION_NOUNS`, `parse_identification` (exactly one verdict
    word, else none); `command_matcher._parse_identification_slots` (needs an identification noun;
    slots `identification`/`descriptor`/`clock`/`referent`), branch ahead of `select target`
    (both take "set").
  - body-layer: `ContactStore.pilot_iff` (mission-scoped via `__init__`); `merge_contact` keeps an
    agreed or one-sided side and drops a disputed one (plan's Co-moving row).
    `IffBelief.pilot_set`, `.contradicted_by`; `evaluate_iff(..., pilot_set)` — the pilot's side
    stands whatever the cues or group say; hostile still applies to a pilot enemy.
    `CrewConsole._handle_set_identification` (target via `_resolve_referent_target` or
    `_resolve_follow_target`, called not extended; side set on every group member; readback
    `render_iff_readback` "Copy, <what> <clock> <IFF>." U7). `CalloutScheduler`: a pilot-set change
    updates `_told_iff` silently; `_iff_contradiction` says *"Check identification, <what> <clock>
    looks <IFF>."* once per (group, pilot side, contrary cue). `_nearest_member_facts` and `_spoke`
    factored out of `_iff_update`; `speech._what_where` shared by update/readback/contradiction.
- **Stage 3 — free text.** `mission-interpreter/src/synth/free_text_areas.py` (new): the model
  rewrites the note into entry lines per box (JSON schema, one list per box); code keeps an entry
  only if every grid reference in it is written in the note (spaces/case aside, whole-reference:
  "CU 5" is not in "CU 5-2"), bounded 20 entries × 400 chars per box. `service.areas`:
  `FreeTextRead`, `validate_areas`, `compile_areas(..., free_text)` runs those entries through the
  same `parse_box`, tags them "from your text: …", returns `free_text_read` (status, reason,
  accepted entries, refusals, and the model's checked answer for reuse). `RunManager.read_free_text`
  (same model/URL as the reading; any `OllamaClientError` → `"not_read"` with a plain reason).
  `server._write_areas` reads before compiling; `_prior_free_text` reuses the stored reading when
  the text is unchanged. Page: "✓ read as …" / "✕ … — reason" / "✕ not read: …" under the box;
  Send says "Sending… (reading your text)".

### Tests Added
- `body-layer/tests/test_iff.py` (+5): hostile in/out of reach, no ownship/no envelope, firing
  (at us, seen), firing seen on a no-verdict or friendly contact is not hostile, group hostile.
- `body-layer/tests/test_iff_speech.py` (+2): hostile wording (lone, suspected, group); enemy↔hostile
  transition not announced through the real scheduler (**red shown**: `_iff_key` including
  `hostile` fails it; restored by checksum).
- `body-layer/tests/test_iff_looks.py` (new, 3): believed enemy admitted at/above the gain floor
  only; exact location still last; `_look_targets` carries the verdict from facts.
- `body-layer/tests/test_iff_override.py` (new, 15): pilot side wins with `contradicted_by`; no
  contradiction without a contrary cue; pilot enemy can be hostile; pilot member keeps its side in
  a disagreeing group; unknown pilot word ignored; merge ×4; reset; command sets side + readback;
  say-again without side/target; "no contact"; wording; scheduler — no update after the pilot's
  side, contradiction told once (**red shown**: removing the `pilot_set` skip yields "Update,
  truck … is friendly.").
- `audio-adapter/tests/test_set_identification.py` (new, 8).
- `mission-interpreter/tests/test_synth_free_text_areas.py` (new, 4);
  `tests/test_service_areas.py` (+4, one renamed).

**Changed existing tests (own, batch 1):** `test_iff.py::test_firing_at_us_is_enemy` now expects
`hostile=True` (the plan: firing at us is enemy·hostile); `test_service_areas.py::
test_free_text_is_stored_not_read_yet` renamed `test_compile_alone_does_not_read_the_free_text`
(+ status assertion).

### Checks
- body-layer: ruff format/check pass; mypy pass; `fast-tests.sh body-layer` 4038 passed, 4 xfailed.
- audio-adapter: ruff pass; mypy pass; full suite 650 passed, 2 skipped.
- mission-interpreter: ruff pass; mypy pass; `fast-tests.sh mission-interpreter` 380 passed,
  4 skipped; node `tests/js` 22 passed.

### Notable Discoveries
- **The first reference check glued words together** (squashing all spaces out of the note made
  "RUNS CU…" one token, so the boundary test rejected real references). Caught by the first test;
  now the reference is matched with optional spaces between its characters against the note.
- `parse_descriptor` has no plural "trucks" (pre-existing): "set identification trucks …" hears no
  descriptor and resolves by clock alone.
- The contradiction line's wording is a main-loop first cut (*"Check identification, … looks
  enemy."*) — the user gave the command's wording and the readback, not this line.
- Stage 3 waits for the model inside Send (ThreadingHTTPServer: only that request waits; body-layer
  polls are unaffected). A slow model shows as a slow Send, with the button saying why.
- The voice-command map (`/command-map`) is now one command behind.

## Amendment 3 — Stages 10, 11, 12 + plan check fixes + two MI items (2026-12-16)

Main loop as Implementer (`/non-agentic-workflow`, session model Opus; role file names sonnet).
Base tip `31eed444`.

### Implementation Summary
Every IFF verdict is now judged when Petrovich has a new percept of the contact and held until the
next one (`judge_seen`); hostile is set only by perceived firing and sticks; "hostile" is never
said and a change to a hostile verdict gives no "Update" line; a lost contact's entry carries the
side the pilot heard (hostile kept under a pilot side), and a hostile contact is always written.
The two MI items from the second-batch security pass are fixed.

### Files Changed
- `body-layer/src/belief/iff.py` — `_cue_in_reach`/`_cue_hostile`/`_evaluate_one` removed;
  `_judge` (one look: firing at us → enemy·hostile; held hostile kept; seen firing → hostile on an
  enemy believed by its cues, its held verdict, or its group); `judge_seen` (judges only contacts
  whose `last_seen_sim` is newer than their last judgement, and that have a percept);
  `_with_pilot`; `evaluate_iff(context, contacts, groups, pilot_set=None, held=None)` — the
  `ownship` parameter is gone; `held=None` judges everything now (tests). Group mates no longer
  inherit `pilot_set`/`contradicted_by`; hostile propagates only to an enemy group. Module
  docstring: the "Hostile" paragraph rewritten for Amendment 3.
- `body-layer/src/belief/contacts.py` — `ContactStore.held_iff` and `iff_judged_at` (mission-scoped,
  cleared by `reset_for_new_mission` through `__init__`); `merge_contact` merges the held judgement
  (hostile from either side kept; one side carried; disagreement → `None`). `IffBelief` imported
  under `TYPE_CHECKING` only (`belief.iff` imports this module).
- `body-layer/src/body.py` — `_refresh_iff` runs `judge_seen` then `evaluate_iff` over the held map;
  `believed_enemy` comes from the previous poll's `iff_facts`.
- `body-layer/src/belief/speech.py` — `_HOSTILE_WORDS` removed; `_iff_lead` says "Enemy" for a
  hostile contact.
- `body-layer/src/belief/callouts.py` — `_iff_update` moves `_told_iff` silently when the contact is
  hostile (the firing report was the announcement).
- `body-layer/src/mission_memory/entries.py`, `store.py`, `admission.py` — `IffInfo` fills the
  **existing reserved `Entry.iff` field** (its comment: *"Present so the schema never changes when
  IFF modelling lands"*) instead of the plan's "new optional payload field"; `SCHEMA_VERSION`
  2 → 3 as planned. `MissionMemory.append(iff=…)`; `_iff_info` reads `EnrichmentContext.iff_facts`
  (the combined belief) plus the held hostile; `_write_lost_entry` writes a hostile contact past
  the first-entry floor.
- `mission-interpreter/src/service/areas.py` — a model box over `MAX_BOX_CHARS` lists nothing as
  read (it was all listed as "read as" while `parse_box` refused the whole box).
- `mission-interpreter/src/service/runs.py` — `_timed_out`; a model timeout reads *"the model took
  too long (it may be busy with the reading)"*, not "the model is not running".

### Tests Added
- `test_iff.py` — firing at us whatever the cues; seen firing only on a believed enemy; never
  perceived → not judged; unseen keeps its verdict (moved into a known-enemy circle, new type
  prior), seen again → re-judged; hostile sticks through a friendly-cue look; seen firing on a
  group-made enemy (`firing_seen`); one hostile member makes the group hostile.
  **Removed** (plan: in-reach cue removed): `test_enemy_air_defence_in_reach_is_hostile_out_of_
  reach_is_not`, `test_no_ownship_or_no_envelope_is_not_hostile`; the two firing tests rewritten
  without `ownship`.
- `test_iff_override.py` — pilot enemy still hostile (by firing now, not reach); pilot friendly
  over hostile → contradicted (U16/U17); a mate takes the side, not the mark; held merge (5 cases);
  reset clears the held map.
- `test_iff_speech.py` — hostile said "Enemy" (replaces `test_hostile_replaces_the_enemy_word`);
  scheduler: a no-verdict truck turning enemy·hostile gets no "Update" and no "hostile", then or later.
- `test_mission_memory_admission.py` — hostile below the floor always written, stays hostile; no
  verdict → no side; combined side and hostile-under-pilot via `_iff_info`.
- `test_mission_memory_entries.py` — `IffInfo` round trip; schema-2 entry decodes `iff=None`.
- `mission-interpreter/tests/test_service_areas.py` — over-long model box lists nothing as read;
  timeout on read and on connect vs refused.

Counterfactuals run (mechanism broken, test red, file restored by `shasum`): unseen-keeps,
hostile-sticks, firing-change-silent, hostile-always-written, mate-without-mark, never-perceived,
hostile-said-enemy, over-long box, timeout reason — 9 of 9 red.

### Checks
- body-layer: ruff format/check pass; mypy src pass (108 files); fast-tests 4117 passed, 4 xfailed.
- mission-interpreter: ruff format/check pass; mypy src pass (56 files); fast-tests 383 passed,
  4 skipped.

### Notable Discoveries
- **Judgement lags one poll**: `_refresh_iff` runs before this poll's ingest, so a percept is judged
  on the next poll (~1 s). The firing report is not affected (it comes from the event), only the
  held verdict.
- `judge_seen` keys on `last_seen_sim` advancing, not on "seen this poll", so `mark_lost_now`'s
  rewind never triggers a look, and a merge that folds newer percepts into a contact re-judges it.
- `held_iff` entries are not pruned when a contact leaves the store (as `pilot_iff` today) —
  mission-scoped, small.
- A no-IFF contact report starts lowercase (*"truck, 2 o'clock, …"*) — pre-existing, asserted in
  `test_speech.py`; not changed.

## Performance change request — group verdict once per group (2026-12-16)

Main loop as Implementer (`/non-agentic-workflow`); user chose **B** at the segment 3 boundary
("fix the group check first, then DoD"). Source: `performance.md`, "Group border-straddle check".

### Implementation Summary
`evaluate_iff` worked out a group's shared verdict — including its border test, one `area_at` per
member — once **per member**, so k² point-in-shape tests per group per poll. The group verdict
does not depend on which member asks (pilot-set members leave the loop before it), so it is now
computed once per group (`_group_verdict`) and reused, keyed on the group object. Behaviour unchanged. No comments pruned.

### Files Changed
- `body-layer/src/belief/iff.py` — `_group_verdict` (moved from the loop body, unchanged logic);
  `evaluate_iff` caches it per group object (`id(group)`), not `Group.id` — the tests' `_group`
  helper names every group "G1" (review round 9).
- `body-layer/tests/test_iff.py` — one test.

### Tests Added
- `test_a_groups_border_test_runs_once_per_member_not_per_member_pair` — three members, three
  `area_at` calls. Counterfactual run: against the previous `iff.py` it fails `assert 9 == 3`;
  restored by `shasum`.
- `test_two_groups_sharing_an_id_keep_their_own_verdicts` — counterfactual: keyed on `Group.id`
  it fails (B and C take A's enemy); restored by `shasum`.

### Checks
- body-layer: ruff format/check pass; mypy src pass (108 files); fast-tests 4119 passed, 4 xfailed (after round 9).

### Measured (`bench_iff3.py`, same scenario as `performance.md`)
Nobody seen: 5.1 / 15.3 / 58.1 → **1.0 / 3.2 / 12.4 ms** at n = 50 / 150 / 565. Every contact
seen: 10.6 / 39.5 / 164.5 → 6.6 / 27.3 / 120.5 ms. Verdict counts identical (40 / 140 / 540).
