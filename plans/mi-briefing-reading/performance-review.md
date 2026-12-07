### Performance Review

Batch: MI-7 Stages 1-7 (mission-interpreter + one body-layer test file) · main..feature/mi-briefing-reading
(`6c7b8d6f..af25629e`)

Context: this change runs once per DCS mission start, offline relative to the cockpit, on the Mac,
as part of the MI service (`service/`). The model call (Ollama) already dominates wall time; MI-B3
(`mission-interpreter/ROADMAP/MI-B3.md`) already tracks world-model's per-item HTTP enrichment cost
as a separate, monitored item. This pass only looks at what MI-7 itself adds on top of that.

Measured directly against both real sample missions (`mission-interpreter/.venv`, read-only,
nothing committed from them):

| mission | groups | units | drawing objects | `read_miz` | `filter_crew_available` | `derive_type_priors` | territory extraction (3 sides) |
|---|---|---|---|---|---|---|---|
| Flaming Aleppo M04 (37 MB) | 398 | 522 | 34 | 495 ms | 0.03 ms | 0.05 ms | 4.1 ms |
| Mi-8 Rescue Angels (3.9 MB) | 60 | 129 | 0 | 340 ms | 0.07 ms | 0.02 ms | 0.2 ms |

RSS delta while parsing Flaming Aleppo was ~12 MB over baseline, not a multiple of the 37 MB file —
no blow-up, no leak visible in a single-pass measurement.

### Findings

#### `filter.type_prior.derive_type_priors` — full walk of every unit on every side
- **Location:** `mission-interpreter/src/filter/type_prior.py:128` (`derive_type_priors`), called
  once per run from `player_intent.main.interpret`.
- **Risk:** walks every `Group`/`Unit` across every coalition, deliberately bypassing the
  `hidden`/`lateActivation` filter (the one sanctioned exception in this subproject, per the
  module's own docstring). At realistic scale (522 units, Flaming Aleppo) this measured 0.05 ms —
  a `dict` lookup per unit, no I/O, no allocation beyond one `set`/`tuple` per coalition. Even an
  order of magnitude more units would stay well under a millisecond.
- **Action:** MONITOR (no action needed now; re-check only if a future mission's unit count is an
  order of magnitude larger than Flaming Aleppo's).

#### `schema.territory` — drawing-object geometry and legend-colour candidate search
- **Location:** `mission-interpreter/src/schema/territory.py` (`objects_in_scope`,
  `extract_territory`, `candidate_legend_colours`), called once per side per run.
- **Risk:** `candidate_legend_colours` has an O(colours × text-objects) nested loop
  (`_nearest_label`) inside an O(objects) outer walk. At the real scale this stage targets (34
  drawing objects total, Flaming Aleppo — the only sample mission with any), this measured 4.1 ms
  for all three sides combined. The nested loop only matters if a mission ever has dozens of
  distinct fill colours and dozens of text boxes at once, which no sample or realistic DCS
  mission-editor drawing layer approaches (drawn by hand, in an editor, by a mission author).
- **Action:** MONITOR. Not worth bounding pre-emptively; the shape that would make this expensive
  (hundreds of drawing objects) does not occur in hand-authored `.miz` drawing layers.

#### `schema.briefing_facts._bullseye_name` — one new world-model HTTP call per run
- **Location:** `mission-interpreter/src/schema/briefing_facts.py:331` (`_bullseye_name`), calling
  `world_client.get_describe_position` directly (not reusing an already-enriched `WorldRef`).
- **Risk:** this is a *new* call against world-model's `describe_position` (136.8 ms mean / 497.7 ms
  p95 per MI-B3's own cited measurement) that MI-2's existing `enrich_mission` walk does not
  already cover — bullseye was never an enriched field before this plan. It is exactly one call per
  run, not per-item, so at realistic scale it adds at most ~0.5 s p95 to a run that is already
  dominated by the model call and MI-B3's existing per-item enrichment pass. Everything else new in
  `briefing_facts.py`/`territory.py` that looks up a place name (`_place_name`, friendly-flight
  waypoints, nav-table legs) reuses the `WorldRef` each route point/group already carries from
  MI-2's enrichment — confirmed by reading `world_enrich/enrich.py`, unchanged by this diff — so
  this is the only new call site in the whole batch.
- **Action:** MONITOR, not NOW. One additional call is not worth batching or caching on its own;
  flag it to whoever eventually acts on MI-B3 so the bullseye call is counted alongside the
  per-waypoint/per-group calls already tracked there, rather than being a second, separately-
  forgotten item.

#### `service.store.ReadingStore.has_reading` — now parses JSON instead of a bare `exists()`
- **Location:** `mission-interpreter/src/service/store.py:100` (`has_reading`, review fix in this
  batch, `af25629e`), read by `RunManager.state_of`/`request_full`/`announce_mission_start`, which
  body-layer's `MissionInterpreterClient` polls from a dedicated background thread at
  `status_poll_interval_s` (default 2.0 s, `body-layer/src/mission_reading_client.py:67`) — not the
  per-frame poll loop.
- **Risk:** the fix (needed for correctness — a stale pre-bump reading must not report "done"
  forever) changed a `Path.exists()` stat into a full read + `json.loads` of `reading.json` on
  every poll. `reading.json` is `RuntimeMissionUnderstanding`, now slightly larger than before this
  plan (it carries `territory`'s filled areas/lines and `type_prior`'s category tuples alongside
  the prior fields) but still a small, bounded-size JSON document — tens of KB at the outside for a
  450-unit mission, not something that scales with unit count beyond the handful of drawing
  objects/coalitions it actually stores. At a 2 s poll interval this is microseconds of disk I/O
  and JSON parsing, nowhere near a cost that matters against the multi-second model/world-model
  calls the same run is doing.
- **Action:** MONITOR. Correctly prioritised correctness over cost here — the fix is right. Not
  worth reverting to a cheaper check; the real exposure would only appear if the poll interval
  shrank by orders of magnitude or moved onto body-layer's per-frame hot path, neither of which is
  true today.

#### `.miz` parsing (`miz.reader.read_miz`) — pre-existing, not changed by this batch
- **Location:** `mission-interpreter/src/miz/reader.py`.
- **Risk:** measured at ~495 ms for Flaming Aleppo's 37 MB file — the single largest cost in the
  pipeline outside the model/world-model calls. This diff only adds a handful of O(1) per-
  unit/per-group/per-coalition field reads (`callsign`, `task`, `frequency`, `modulation`,
  `bullseye`) to the existing parse walk; it does not change the parse's own algorithmic shape.
  Noted here for completeness since the task asked about memory on large `.miz` files, but this is
  not something this batch introduced or worsened.
- **Action:** MONITOR (out of scope for this batch; would be its own item if ever acted on).

### Verdict
APPROVED
