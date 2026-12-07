### Performance Review

Batch: give-up-clock restart + MI progress logging + stale-schema-warning dedup + MI name-search
removal + MGRS (`describe_position`, legend question) + weapon-name table + radio numbering ·
`0da822ea`..`80b34c60`

### Findings

#### `describe_position` gains an unconditional MGRS computation
- **Location:** `world-model/src/query/describe.py::describe_position` calls
  `_mgrs_or_none` -> `coordinates.mgrs.wgs84_to_mgrs` on every call, including from
  `body-layer/src/perception/geometry.py::elevation_at` and the per-poll contact-enrichment path
  (`body-layer/src/belief/enrichment.py`, already documented there as costing "the full 42 ms" per
  call and cached only on a 50 m position grid, so a moving contact misses the cache most ticks).
- **Risk:** `describe_position` is the project's own flagged hot-path cost centre in body-layer
  (comments at `enrichment.py:688`, `forest.py:28`, `callouts.py:1174` already treat it as
  expensive and route around it where possible). Adding unconditional work to it on every call,
  for a result (MGRS) that only one caller needs (MI's legend question and `_with_mgrs`), would be
  exactly the kind of per-request cost growth this role exists to catch.
- **Measured:** `wgs84_to_mgrs` alone — cold (builds+caches the per-zone `pyproj.Transformer`)
  0.58 ms; warm (cached transformer, repeat calls at the same point) 0.0019 ms. Against a real
  store (`~/dcs-petrobrain-world-models/syria-full.sqlite`, 30-call average, `describe_position`
  with vs. without the MGRS line via monkeypatch): 38.4 ms with MGRS vs. 38.9 ms without — the
  difference is inside run-to-run noise, not a measurable increase. MGRS costs roughly 0.005% of
  the call it was added to.
- **Action:** MONITOR. The addition is real but the cost is immaterial at every call site that
  exists today. `elevation_at` currently has no caller in `body-layer/src` (grepped; none found),
  so it is not yet a live hot path — if a future terrain-avoidance caller starts calling it per
  tick, that caller inherits `describe_position`'s existing ~38 ms cost (MGRS or not) and needs its
  own caching, same as `enrichment.py`'s contact path already does. Nothing to mitigate now.

#### MI name-search removal (group names)
- **Location:** `mission-interpreter/src/world_enrich/enrich.py::_enrich_group` — dropped the
  `find_place_by_name` call on `Group.name` (callsigns/labels, never place names), keeping it only
  for `TriggerZone` names.
- **Risk:** none remaining — this *removes* the dominant cost in the batch. Confirmed by the
  review doc's own measurement: ~0.8 s/name-search call, ~350 calls in a real mission ≈ 286 s of
  dead time before the model step even started. This is the kind of whole-subproject scaling error
  this role's own memory warns about (a reasoned "0.8 s × candidates" estimate, here actually
  measured rather than assumed) — the fix is correctly scoped to the one call site that was
  actually wasteful.
- **Action:** none (approved as a straightforward fix, already measured).

#### MI progress logging (`_stage` in `main.py`, `service/runs.py`)
- **Location:** `player_intent/main.py::_stage` context manager; one `logger.info` pair per pipeline
  stage (file read, world-model lookups, briefing facts, model synthesis, questions).
- **Risk:** none. This runs 5–6 times per MI run (minutes, offline, before the model step), not
  per-request or per-poll. Two log lines per stage is immaterial next to a multi-minute run.
- **Action:** none.

#### Stale-schema warning, once per key
- **Location:** `mission-interpreter/src/service/store.py::ReadingStore._stale_warned` (a `set[str]`
  on the store instance).
- **Risk:** theoretical only — unbounded growth would require one entry per distinct mission key
  ever polled with a stale reading, for the lifetime of one `ReadingStore`/service process. Mission
  keys are few (one per active run), not per-tick, so this is bounded in practice. The fix itself
  (dedup a warning that was previously flooding the console at 1 line/s) is the right cheap
  solution — a `set` lookup, not a rate limiter or a bigger structure.
- **Action:** none.

#### Legend-question MGRS lookup (`_with_mgrs`, one `describe_position` call per legend colour)
- **Location:** `player_intent/main.py::interpret` — one extra world-model round-trip per
  `LegendColourCandidate` before the console runs.
- **Risk:** negligible. A mission's legend has at most a handful of fill colours (observed scale:
  single digits), and this runs once per MI run alongside the other offline stages already costing
  minutes.
- **Action:** none.

#### Weapon-name table (`weapon_names.py`) and radio numbering
- **Location:** `mission-interpreter/src/miz/weapon_names.py::weapon_name` (generated static
  `dict[str, str]`, O(1) lookup, built offline by `tools/generate_weapon_names.py`); briefing_text
  radio-numbering changes are string formatting over an already-bounded preset list.
- **Risk:** none — precomputed lookup table and bounded formatting, no hot path involved.
- **Action:** none.

### Verdict
APPROVED — MONITOR (the `describe_position`/MGRS item only: harmless today, worth a second look
only if a caller starts invoking `elevation_at` or `describe_position` per tick without the
50 m-grid-style caching `enrichment.py` already uses).
