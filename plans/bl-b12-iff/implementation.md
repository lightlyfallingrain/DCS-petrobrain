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
