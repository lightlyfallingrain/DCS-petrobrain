### Implementation Summary

Stage 1 of `plans/mi-brief-nav-edit/plan.md` built in full: the MGRS->DCS inverse in
world-model, the mission-interpreter plumbing (factored leg math, shorthand MGRS completion,
world-model client method), the stateless recompute endpoint + `run_id`, and the pilot brief
page's edit-mode UI. Stage 2 (Send, body-layer changes) was explicitly out of scope and not
touched.

DCS World video game add-on (Mi-24P), single-player; nothing here touches real hardware.

### Files Changed

- `world-model/src/coordinates/mgrs.py` — `mgrs_to_wgs84`, the inverse of `wgs84_to_mgrs`:
  parses a full `"<zone><band> <square> <east> <north>"` string, resolves the row letter's
  2,000 km cycle ambiguity from the band's own latitude range, inverts through the same `pyproj`
  UTM transformer.
- `world-model/src/api/server.py` — new `GET /mgrs_to_position`, wired into both the
  single-theatre and `world_model_dir` handler factories; refuses (`400`) a position more than
  20 km (first cut, not measured — U2) outside the built region's own bbox via the existing
  `feature_layer_bbox` reuse.
- `world-model/tests/test_mgrs.py`, `world-model/tests/test_api.py`,
  `world-model/tests/test_api_multi_theatre.py` — round-trip tests against the module's existing
  independently-known control points, malformed-input tests, and the new route's happy/error
  paths in both server modes.
- `mission-interpreter/src/schema/briefing_facts.py` — `_build_nav_table`'s leg math factored
  into `leg_bearing_distance_m(start_x, start_y, end_x, end_y)`, shared by the read-only table and
  the new recompute endpoint. **Named without the plan's own leading underscore** (see
  Deviations).
- `mission-interpreter/src/nav_edit/mgrs_input.py` (new) — `complete_mgrs`: the three accepted
  shorthand forms (full / zone-omitted / zone-and-square-omitted, 5+5 digits always), filling an
  omitted part from a previously-resolved context string; any other shape is refused (U3).
- `mission-interpreter/src/world_enrich/world_model_client.py` — `get_mgrs_to_position`, checking
  the response is finite before returning (boundary-value rule).
- `mission-interpreter/src/service/nav_edit.py` (new) — `recompute_nav_table`: walks the pilot's
  whole edited waypoint array once, completing shorthand against the nearest preceding row that
  resolved (not strictly the row above it — a distinct tracker from the leg-math "literal previous
  row" one), looking it up through `world_client`, filling a blank Place via `_route_point_name`
  reused verbatim. A failed row gets `error` set and no position; only the two legs touching it
  go blank.
- `mission-interpreter/src/service/server.py` — `POST /missions/{key}/nav-recompute` (`404` with
  no stored route; `404` if no theatre is known yet — theatre comes from `understanding.json`,
  resolved by a full run, and this endpoint refuses to guess one); `page["run_id"]` added to
  `GET /brief/current`.
- `mission-interpreter/src/service/runs.py` — `RunManager._run_seq`, bumped on every
  `announce_mission_start`; `current_run_seq()`; a `world_model_url` property so the new handler
  can build its own `WorldModelClient` without threading a second constructor arg through
  `MissionInterpreterServer`.
- `mission-interpreter/tests/conftest.py` — the fake world-model double gained a fixed-answer
  `/mgrs_to_position` route, needed by `test_service_server.py`'s end-to-end nav-recompute tests.
- `mission-interpreter/static/index.html` — the edit-mode UI: Edit/Done toggle on the Navigation
  plan card only; `<input>` fields for Place/MGRS in edit mode; a trash button per non-WP0 row; a
  "+" separator between every pair of rows and after the last (never above WP0); a local edit-state
  array distinct from the server-sent `nav_table`; debounced (~400 ms) or immediate (structural
  edit) `POST .../nav-recompute`; `localStorage` persistence keyed `mission_key:run_id`; an
  `edited` left-border accent; **the plan-check amendment**: a row's `error` renders on its own
  line with a distinct row background, never just a dash.
- `mission-interpreter/pyproject.toml` — `nav_edit` added to ruff's isort `known-first-party` list.

### Tests Added

- `world-model/tests/test_mgrs.py`: `test_mgrs_round_trip_within_a_metre` (5 control points),
  `test_mgrs_to_wgs84_accepts_shorter_digit_counts`, `test_mgrs_to_wgs84_rejects_malformed_input`
  (5 malformed shapes).
- `world-model/tests/test_api.py` / `test_api_multi_theatre.py`: `/mgrs_to_position` happy path,
  malformed MGRS, missing param, theatre mismatch, out-of-theatre refusal, multi-theatre
  swap/require-theatre.
- `mission-interpreter/tests/test_schema_briefing_facts.py`:
  `test_nav_table_uses_the_factored_leg_formula_byte_identical` (recomputes leg0 independently and
  checks exact, not approximate, agreement — the regression test the plan asked for),
  `test_leg_bearing_distance_m_known_case`.
- `mission-interpreter/tests/test_nav_edit_mgrs_input.py`: all three accepted forms, context
  fallback, missing-context refusal, malformed-context refusal, and every refused shape (4/6/8
  digit, no space, garbage, empty).
- `mission-interpreter/tests/test_world_model_client.py`: `get_mgrs_to_position` happy path,
  non-finite response, `400` from the server.
- `mission-interpreter/tests/test_service_nav_edit.py`: clean edit + blank-Place lookup, bad row
  doesn't cascade to a later row's own shorthand completion (but its leg still renders blank),
  typed Place never overwritten, unparseable shorthand refused before any lookup, no position
  typed is its own error — against a real loopback `http.server` double, not a mocked client.
- `mission-interpreter/tests/test_service_server.py`: `run_id` bumps on every `PUT` of the same
  key; nav-recompute's three `404`/`400` paths and its happy path end to end (real `PUT` + full run
  + recompute).

### Checks

**world-model/**
- ruff format --check: pass
- ruff check: pass
- mypy --strict: pass (75 source files)
- pytest (test_mgrs.py, test_api.py, test_api_multi_theatre.py): 50 passed
- fast-tests.sh world-model: 50 passed

**mission-interpreter/**
- ruff format --check: pass
- ruff check: pass
- mypy --strict: pass (51 source files)
- pytest tests/: 427 passed, 5 skipped (full suite)
- fast-tests.sh mission-interpreter: 291 passed, 3 skipped

**static/index.html**
- No test harness exists for this project's JS. Extracted the `<script>` block and ran
  `node --check` — passes. Correctness is a live/manual check per the plan's own Risks section.

### Notable Discoveries

- **`leg_bearing_distance_m` renamed from the plan's own `_leg_bearing_distance_m`.** The plan
  names it with a leading underscore (and likewise says `nav_edit.recompute_nav_table` "reuses
  `briefing_facts._route_point_name` verbatim"). A `grep` across `mission-interpreter/src` found no
  existing precedent for importing an underscore-prefixed name across a module boundary in this
  codebase — every existing cross-module import (`runtime/`, `player_intent/`, `synth/`) imports
  only public names. Renamed `leg_bearing_distance_m` to a public name since it is now genuinely
  part of `service.nav_edit`'s own contract with `schema.briefing_facts`. `_route_point_name` was
  **left private** (imported with its underscore as-is into `service/nav_edit.py`) since it has no
  other cross-module consumer and renaming it would have touched eight existing test names in
  `test_schema_briefing_facts.py` for no behavioural reason — flagging the inconsistency here
  rather than silently picking one rule for both.
- **ruff's `TRY004` fires on a standalone `if not isinstance(x, T): raise ValueError(...)` but not
  on the same check combined with `is not None and`** (confirmed by trial: `_parse_nav_edit_waypoints`
  needed `# noqa: TRY004` on its `list`/`Mapping` checks but not on its two `str`-or-`None` checks).
  Also: **ruff's formatter collapsing a wrapped `raise ValueError(...)` onto one line silently drops
  a `# noqa` comment that was attached to the opening-paren line** rather than the final token —
  discovered because `ruff format` then `ruff check` cycled between "needs noqa" and "unused noqa"
  across two consecutive runs until the comment was placed at the very end of the single-line form.
  Saved as `feedback_ruff_noqa_placement_on_collapsed_raise.md` in agent memory.
- **`_tagged_value` exists twice already** (`schema/pilot_brief_page.py`,
  `service/runs.py`), both deliberately scoped to unwrapping a `Tagged` value that is itself a
  mapping. `theatre: Tagged[str]`'s own value is a plain string, so neither helper fits; added a
  third, `_theatre_from_understanding`, in `service/server.py` rather than widening either existing
  one's contract.
- **No existing test double answered `/mgrs_to_position`** — `tests/conftest.py`'s fake world-model
  server needed a new branch (fixed `{"x": 1000.0, "z": 2000.0}` for any input) for
  `test_service_server.py`'s end-to-end nav-recompute tests; `test_service_nav_edit.py`'s own fake
  server (a second, purpose-built double with real MGRS-string-keyed responses) covers the actual
  value-correctness cases.
- The plan's own Implementation Plan step 4 amendment (render `error` distinctly) was followed; no
  further UI gaps were found beyond what the plan check already flagged.

### Fix round (2026-12-10)

Addressed the three required findings from `performance-review.md` and `security-review.md`.

**Files Changed**
- `mission-interpreter/src/service/nav_edit.py` — `recompute_nav_table` now takes WP0's
  already-resolved MGRS string as a parameter instead of re-deriving it via `_mgrs_for` on every
  call; `_mgrs_for` renamed `resolve_wp0_mgrs` and made public (the caller needs it to build the
  cache-filling resolver).
- `mission-interpreter/src/service/runs.py` — `RunManager` gained `_wp0_mgrs_cache` (a
  `dict[str, str | None]`, same lock as `_records_lock`) and `wp0_mgrs(key, resolver)`, which
  resolves once per key and reuses the value until that key's next `announce_mission_start` (a new
  `PUT`, i.e. a new run per Decision U1) pops the entry.
- `mission-interpreter/src/service/server.py` — `_handle_post_nav_recompute` now resolves WP0's
  MGRS through `manager.wp0_mgrs(...)` instead of letting `recompute_nav_table` re-derive it; added
  `_MAX_NAV_EDIT_WAYPOINTS = 500` and a length check in `_parse_nav_edit_waypoints` that rejects an
  oversized array with `400` before any row is walked ([[MI-B9]]).
- `mission-interpreter/static/index.html` — `runNavRecompute` tags each request with a
  monotonically increasing `navRecomputeSeq`, drops a response whose sequence number is older than
  `navRecomputeLatestApplied`, and aborts the previous in-flight request via `AbortController` as a
  belt-and-braces addition (performance review item 4). `textContent`-only rendering unchanged;
  `node --check` passes on the extracted script.
- `mission-interpreter/tests/conftest.py` — the fake world-model server's `/describe_position`
  branch now counts requests (`_WorldModelHandler.describe_position_count`, reset per
  `fake_world_model_server` fixture use) so a test can assert a cached value is not re-resolved,
  without a second hand-rolled double.
- `mission-interpreter/tests/test_service_nav_edit.py` — updated every `recompute_nav_table` call
  site for the new required `wp0_mgrs` parameter (`_WP0_MGRS` constant, matching the fixture's own
  `describe_position` answer for WP0's coordinates).
- `mission-interpreter/tests/test_service_runs.py`, `mission-interpreter/tests/
  test_service_server.py` — new tests (below).
- `mission-interpreter/ROADMAP/MI-B9.md`, `mission-interpreter/ROADMAP/
  mission-interpreter-roadmap.md` — marked `[[MI-B9]]` done, sha `9bd82562`.

**Tests Added**
- `test_wp0_mgrs_resolves_once_then_reuses_the_cached_value` — a second `RunManager.wp0_mgrs` call
  for the same key does not call the resolver again.
- `test_wp0_mgrs_re_resolves_after_a_new_run_of_the_same_key` — `announce_mission_start` for the
  same key invalidates the cached value.
- `test_wp0_mgrs_cache_is_per_key` — two different keys never share a cached value.
- `test_nav_recompute_second_call_does_not_re_resolve_wp0` — end to end over the real HTTP server:
  a second `/nav-recompute` for the same key makes no additional `/describe_position` call; a new
  `PUT` of the same key does.
- `test_nav_recompute_rejects_an_oversized_waypoint_array` — a waypoint array above
  `_MAX_NAV_EDIT_WAYPOINTS` gets `400` before any per-row world-model call runs.

**Checks**
- `ruff format --check mission-interpreter/src mission-interpreter/tests`: pass
- `ruff check mission-interpreter/src mission-interpreter/tests`: pass
- `cd mission-interpreter && .venv/bin/mypy src`: pass (51 source files, no issues)
- `.claude/scripts/fast-tests.sh mission-interpreter`: 296 passed, 3 skipped

**Notable Discoveries**
- No subproject `.venv` existed in this worktree (fresh checkout) — created
  `mission-interpreter/.venv` per the subproject's own `CLAUDE.md` reinstall recipe before any
  check could run.
- Perf item 4's fix needed no change to the server side — the sequence-number guard and
  `AbortController` are entirely client-side state in `static/index.html`; the server's own
  stateless, per-call shape (no server-side session for an in-flight request) was already
  compatible with an arbitrary client-side cancellation.
