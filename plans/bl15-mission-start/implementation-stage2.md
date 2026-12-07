### Implementation Summary

Implemented `plans/bl15-mission-start/plan-stage2.md`'s Stages 1, 2 and 3 only (Stages 0, 4, 5, 6, 7
are out of scope for this pass). Branch `feature/bl15-stage2-mi-autostart` -- the worktree started on
a different branch and HEAD was fast-forwarded (`git merge --ff-only`) onto the feature branch's tip
(`32a3454b`, which already carried the Stage 0 probe-flight commits) before any implementation work.

**Mid-task plan amendment, applied.** After Stages 1-3 were drafted and initially committed, the main
loop relayed a same-day plan amendment (commit `887fd228`, "BL-15 Stage 2 plan: fold in Stage 0 probe
results"), read in full via `git show 887fd228:plans/bl15-mission-start/plan-stage2.md` -- the plan's
own "Amended 2026-12-04, later the same day" header and the Stage 2 PUT bullet (around that commit's
line 433). Finding 3 from the probe: the temp copy DCS actually flies from is **not** byte-identical
to the original (DCS re-serialises every table on load), so `PUT /missions/{key}`'s bytes (always the
temp copy) and `key` (a hash over the *original* file's tables, computed by the collector, Stage 4)
legitimately differ even for an unchanged mission. The plan's original Stage 2 description ("checks
the key against the bytes' own hash") could not survive this -- I removed that check from
`service/server.py`'s `_handle_put_mission` entirely, trusting the key named in the URL, and replaced
`test_put_key_bytes_mismatch_is_400` with `test_put_accepts_a_key_that_does_not_match_the_uploaded_
bytes_hash` (asserting the *opposite*: a key unrelated to the bytes is accepted and stored under it --
the expected shape of every normal upload now). `miz/mission_key.py` stays in this subproject with no
runtime caller -- only `tests/test_miz_mission_key.py`'s collector-parity hash test uses it; both
`mission_key.py`'s and the test file's docstrings were corrected to say so (they previously claimed
`server.py` called it, which stopped being true). Stages 1 and 3 were unaffected, exactly as the
amendment said.

### Files Changed

**Stage 1** (commit `16568807`)
- `mission-interpreter/src/schema/build.py` — lifted `_build_ownship`'s player-skill-match logic into
  a public `find_ownship(groups: Iterable[Group]) -> tuple[OwnshipMatch | None, int]`, typed over
  plain `miz.tree.Group` (not `EnrichedGroup`), so `runtime.route_read` reuses the exact resolver
  rather than a second one. `_build_ownship` now calls it and maps the result back to the matching
  `EnrichedGroup` by object identity (the enriched tree wraps the same raw `Group` object by
  reference, confirmed by reading `world_enrich/enrich.py`'s `EnrichedGroup(group=group, ...)`).
- `mission-interpreter/src/runtime/route_read.py` (new) — model-free route read: parse →
  `filter_crew_available` → `find_ownship` → compact route (`runtime.compact.CompactRoutePoint`,
  `place_name=None`, reusing MI-6's existing type rather than declaring a new one) → start kind (U2).
  Unknown first-point types are logged and treated as `"air"` (never cold).
- `mission-interpreter/src/miz/mission_key.py` (new) — the U1 reuse key. See the amendment note above
  for why it ended up with no runtime caller in this subproject.
- `mission-interpreter/src/service/store.py` (new), `service/__init__.py` (new) — `ReadingStore`: one
  directory per 64-hex-char mission key under a caller-given root, atomic writes (temp file +
  `os.replace`), key format validated before any path is built. Loads return plain JSON-shaped dicts
  (not reconstructed dataclasses) — nothing downstream needs more than what was written and can
  forward verbatim. A stored `reading.json` whose `schema_version` differs from this build's
  `schema.understanding.SCHEMA_VERSION` is treated as absent.
- `mission-interpreter/tests/fixtures/synthetic_mission.py` — `write_synthetic_miz` gained an optional
  `first_point_type` parameter (default unchanged) so Stage 1/2 tests can exercise every start-kind
  branch from the one fixture.
- New tests: `test_runtime_route_read.py`, `test_miz_mission_key.py`, `test_service_store.py`.

**Stage 2** (commit `670400f2`, PUT fix in `745c9ef8`'s predecessor amendment commit — see git log)
- `mission-interpreter/src/player_intent/main.py` — the MI-1..MI-5 pipeline body factored into
  `interpret()`, called by both this CLI and the new service (no second pipeline). `theatre` is now
  read from the parsed mission file (`RawMission.theatre`) rather than a `--theatre` CLI flag, per the
  plan's "theatre taken from the .miz and passed to the world-model API (validated there)" — this
  removes `--theatre` from the CLI entirely; `RUN.md`'s worked example was updated in the same commit
  since it would otherwise have gone stale immediately. Added `--ollama-url`/`DEFAULT_OLLAMA_URL` (the
  pre-existing CLI never exposed this at all; needed so the service, and tests, can point `interpret()`
  at a non-default Ollama daemon).
- `mission-interpreter/src/player_intent/console.py` — fixed a real bug found while adding the stop
  signal: `_read_line` could not distinguish true EOF (`readline()`'s raw return is `""`, zero bytes)
  from a blank interactively-typed line (raw `"\n"`, which also strips to `""`), so a `free_text`
  question at true EOF was accepted immediately as a valid empty answer and recorded as a confirmed
  `FACT`. `_read_line` now returns `None` specifically for true EOF; `_ask`/`run` treat that exactly
  like an externally-supplied `stop_event` firing — the question in progress and every later one are
  left unanswered (absent from `player_intent`, never recorded with any value). Added
  `on_question_count` (called once, before the first question, with the real pending count) so the MI
  service can tell "has questions" from "doesn't" without a second `detect_questions` call or a second
  console implementation.
- `mission-interpreter/src/service/runs.py` (new) — `RunManager`: one worker thread, FIFO, one run per
  key, idempotent (`has_reading`/in-memory record checked before queuing). `cancel`/
  `finish_without_answers` set the run's `threading.Event`, honoured at the next stage boundary (the
  in-flight Ollama/world-model call still completes; `_run_one` checks `cancel_requested` again right
  before publishing, mirroring `brain-layer/src/server.py`'s `JobSlot.is_current` check). Failure
  reasons are the plan's closed set (`ollama_unavailable`, `model_not_pulled`,
  `world_model_unavailable`, `bad_mission_file`, `internal_error`); `_reason_for` is the one mapping
  site. `state_of` combines the store (ground truth for `done`, survives a restart) with this
  process's own in-memory record, falling back to `"route_ready"` when the store has a route but no
  run is tracked (covers "runs in flight at a service restart are lost").
- `mission-interpreter/src/service/server.py` (new) — `MissionInterpreterServer`, port 7802 (re-grepped
  for `DEFAULT_PORT =` across every subproject: 7790–7799 taken by aircraft-layer's collector
  receivers, 7791 its API, 7792 world-model, 7795 audio-adapter, 7796 brain-layer, 7801 raster-chart-
  viewer, 7803/7804 body-layer's debug-API/direct-mode tools — 7802 confirmed free). `PUT /missions/
  {key}` **does not** verify the key against the uploaded bytes' hash (amendment, see above). `POST
  /readings/{key}/full` is 400 if no route is stored yet (`RunManager.request_full`'s own
  `ValueError`). A `PUT` whose bytes hash-open as a zip but don't carry the required `.miz` members is
  caught (`BAD_MISSION_FILE_EXCEPTIONS`, now a public name in `runs.py` so `server.py` can reuse it)
  and turned into a `400`, not a crashed request handler.
- `mission-interpreter/src/service/__main__.py` (new) — `python -m service`.
- `mission-interpreter/tests/conftest.py` — `fake_world_model_server`/`fake_ollama_server` fixtures
  (real loopback `http.server` doubles, same convention `test_world_model_client.py`/
  `test_synth_ollama_client.py` already use), shared by the two new service test files.
- New/changed tests: `test_player_intent_console.py` (EOF/stop-signal/`on_question_count` cases),
  `test_service_server.py` (new).

**Stage 3** (commit `745c9ef8`)
- `world-model/src/api/server.py` — `WorldModelAPIServer` gains a `world_model_dir=...` constructor
  mode (mutually exclusive with `conn`/`theatre`). `_TheatreConnectionCache.resolve` opens
  `<dir>/<theatre.lower()>-full.sqlite` lazily, read-only (`file:...?mode=ro`, `check_same_thread=False`
  since the connection is opened by whichever thread serves the first request for that theatre, which
  need not be the thread that later calls `close()`), after the theatre-known-to-`THEATRE_PROJECTIONS`
  guard (checked **before** any path or SQLite URI is built — the exact injection class the security
  memory `project_mission_theatre_field_unsanitized_into_path_and_sqlite_uri` found) and the
  built-region-matches-requested-theatre guard. `/find_place_by_name` requires `theatre` in this mode
  only (the single-theatre mode's route never needed it, since there's nothing to swap). Factored the
  three query bodies into shared module-level functions (`_describe_position_response`,
  `_find_place_by_name_response`, `_line_of_sight_response`) so both handler factories call one
  implementation each.
- `world-model/src/api/__main__.py` — `--world-model-dir`, mutually exclusive with `--db`/`--theatre`.
- `mission-interpreter/src/world_enrich/world_model_client.py` — `get_find_place_by_name` now always
  sends `theatre` (harmless/ignored against a single-theatre server) so this client works unchanged
  against either world-model API mode — found while implementing Stage 3: the plan's "the request's
  theatre (already required on every route)" is true for `/describe_position`/`/line_of_sight` but
  **not** for `/find_place_by_name`, which had no `theatre` param at all before this change.
- `run-scripts/run-world-model-api.sh`, `run-mission-interpreter.sh` (new).
  `launcher/src/launcher/services.py` — `world-model` added to `_MAC`, before `body-layer`; the MI
  service is deliberately **not** added (U3: its own Mac terminal tab, started by hand, typed into
  directly — the launcher's services get a stdin pipe that is never written).
- New test: `world-model/tests/test_api_multi_theatre.py`.

### Local, reversible choices made (not spelled out by the plan)

- `interpret()` derives `theatre` from the parsed mission file rather than taking it as a parameter,
  removing `--theatre` from the CLI. The plan's own words ("the theatre taken from the .miz and passed
  to the world-model API") pointed this way; flagging it since it changes the CLI's observable
  interface, in case the user wants `--theatre` kept as an override/sanity-check instead.
- `GET /readings/{key}`'s `state` values add `"route_ready"` (plan's state diagram names it for the
  "MI run (per key)" sub-state machine but the Implementation Plan prose doesn't list it alongside the
  five closed failure reasons) — used when a route is stored but no full run has been requested or is
  tracked.
- `on_question_count`/`stop_event` added to `PlayerIntentConsole.run`/`interpret()` as explicit
  parameters rather than a mutable field or a second console implementation — needed so the service can
  tell "run is awaiting answers" from "run has nothing to ask" without duplicating `detect_questions`.

### Tests Added

- `test_runtime_route_read.py` — WP0 = first point, running numbers; every start-kind branch
  (parametrized); unrecognized type logs and is treated as air; no-unique-ownship → empty route + air.
- `test_miz_mission_key.py` — 64-hex-char shape; stable across a re-zip with different member order/
  compression; changes when the `mission` entry changes; ignores other zip members; absent
  `mapResource` doesn't change the hash; accepts an open binary stream; one pinned expected hex value
  for the collector's own Stage 4 test to copy.
- `test_service_store.py` — bad key rejected before naming a directory; `.miz`/route/reading round
  trips; reading requires a stored route first; a stale `schema_version` reading is "not current";
  keys don't collide; no `.tmp` file left behind after a write.
- `test_player_intent_console.py` (added cases) — true EOF yields no answer, not an empty FACT; true
  EOF mid-session stops asking further questions; `stop_event` set before/mid-session;
  `on_question_count` reports 0 when nothing is ambiguous and the real count otherwise.
- `test_service_server.py` — health; unknown/invalid key on GET; PUT route-read happy path;
  PUT idempotent (doesn't re-touch the stored file); PUT accepts a key unrelated to the uploaded
  bytes (the amendment); PUT bad-mission-file is 400 not a crash; oversized `Content-Length` rejected
  without reading the body; full-run happy path with "none" questions; full run without a stored
  route is 400; dedupe (second `/full` on a done key reports "done", no second run); cancel before the
  worker picks it up; finish-without-answers on an unknown key is still 200; each of the three testable
  failure reasons (`world_model_unavailable`, `ollama_unavailable`, `model_not_pulled`).
- `test_api_multi_theatre.py` — two fixture regions, swap per request on all three routes;
  `/find_place_by_name` requires `theatre` in this mode; unknown theatre is 400; a registered-but-
  unbuilt theatre is 400; a built-region mismatch is 400; a path-shaped theatre string and a
  SQLite-URI-injection-shaped one are both rejected before any path/URI is built (asserted via an
  unchanged directory listing); a cached connection survives the underlying file being deleted.

### Checks

**mission-interpreter/** (venv created fresh this session: `python3 -m venv .venv` +
`ruff==0.16.5`/`mypy==2.3.1`/`pytest==9.1.1`/`pytest-xdist==3.8.0`)
- `ruff format --check src tests`: pass
- `ruff check src tests`: pass
- `cd mission-interpreter && .venv/bin/mypy src`: pass, 38 source files
- `pytest tests -q`: 156 passed, 3 skipped (pre-existing skips: real-sample-mission-gated and live-Ollama-gated tests)

**world-model/** (venv created fresh this session, plus runtime deps: `pyproj`/`pillow`/`osmium`/
`numpy`/`scipy`, pinned per `pyproject.toml`)
- `ruff format --check src tests`: pass
- `ruff check src tests`: pass
- `cd world-model && .venv/bin/mypy src`: pass, 73 source files
- `pytest tests -q`: 599 passed, 3 skipped

**launcher/** (venv created fresh this session)
- `ruff format --check src tests`: pass
- `ruff check src tests`: pass
- `cd launcher && .venv/bin/mypy src`: pass, 7 source files
- `pytest tests -q`: 9 passed (includes `test_every_listed_script_exists_and_forwards_args`, which
  covers the two new run scripts)

`.claude/scripts/fast-tests.sh` run for all three touched subprojects (mission-interpreter,
world-model, launcher) after the final commit: all pass.

### Notable Discoveries

- **The plan's claim that every world-model route already required `theatre` was wrong for
  `/find_place_by_name`** (it had no such param at all) — caught before it became a live bug only
  because Stage 3 needed every route to resolve a connection somehow; fixed by requiring `theatre`
  there in the new mode and having `WorldModelClient.get_find_place_by_name` send it unconditionally.
- **`EnrichedGroup.group` holds the same raw `Group` object by reference**, not a copy — confirmed by
  reading `world_enrich/enrich.py` before relying on `is` identity to map a `find_ownship` match (over
  raw groups) back to its enriched wrapper in `schema/build.py`'s `_build_ownship`. Worth knowing for
  any future code that needs to cross between the two trees.
- **`io.BytesIO` works as a drop-in argument to `zipfile.ZipFile`**, so `miz.mission_key.mission_key`
  needed no special-casing to accept either a path or an in-memory buffer — useful if a runtime caller
  for it ever reappears (e.g. if a future stage needs to hash something already in memory).
- The mid-task plan amendment (887fd228) was exactly the kind of finding `docs/PROCESS.md` describes:
  a probe result (the temp copy isn't byte-identical to the original) that invalidated a plan section
  written before the probe flew. Nothing in Stages 1/3 needed to change — the amendment's own claim
  that only Stage 2's `PUT` was affected held up under implementation.

### Review fixes (`plans/bl15-mission-start/review-stage2-stages1-3.md`)

**Required fix** — `runtime/route_read.py`'s `read_route` now checks `math.isfinite(point.x) and
math.isfinite(point.y)` for every route point before building its `CompactRoutePoint`; the first
non-finite coordinate logs a warning and raises `MizParseError` (reusing the existing exception type,
already in `service.runs.BAD_MISSION_FILE_EXCEPTIONS`), so `service/server.py`'s `PUT /missions/{key}`
handler's existing `except BAD_MISSION_FILE_EXCEPTIONS` block turns it into the same `400 bad mission
file` response as any other unparseable `.miz` — no code change needed there, the exception type
alone was enough. No partial route and no plausible-looking point is ever built or stored (plan's
"Boundary values" section, verbatim). Also added `allow_nan=False` to `service/store.py`'s
`_atomic_write_json` as a backstop beyond the review's required fix — not the primary guard (the
`read_route` check already prevents a non-finite value from ever reaching this function), but a
second line of defense against the non-standard `NaN`/`Infinity` JSON tokens if some future caller
ever writes a non-finite float through this function another way. Counterfactual run: removed the
`isfinite` guard, re-ran the five new tests — all five failed, four (`test_runtime_route_read.py`) on
the missing `MizParseError`, the fifth (`test_service_server.py`, end to end through the real HTTP
`PUT`) on the `allow_nan=False` backstop itself (`ValueError: Out of range float values are not JSON
compliant: inf` inside `_handle_put_mission` → `save_route`) — confirming both guards are load-bearing
for the reason claimed, not tautological. Restored by checksum (`shasum` before/after matched) before
re-confirming green.

Tests added: `test_runtime_route_read.py::test_non_finite_route_point_fails_bad_mission_file`
(parametrized over `nan`/`inf`/`-inf` on both `x` and `y`, 4 cases — built via a hand-constructed
`RawMission`/`RoutePoint`/etc., not the Lua-text fixture, since the vendored Lua tokenizer's `number()`
has no spellable NaN literal) and `test_service_server.py::
test_put_non_finite_route_point_is_400_bad_mission_file` (a real `.miz` through the actual HTTP `PUT`,
using the Lua literal `1e400` — a well-formed number token that Python's `float()` parses as `inf` —
to prove the fix end to end through the service path, including that a subsequent `GET
/readings/{key}` 404s rather than reporting a stored state).

**Optional refinement, applied** — `test_service_server.py`'s module docstring no longer lists
"key/bytes mismatch" (no such check exists since the 2026-12-04 amendment); reworded to "key trusted
as given (not re-derived from the uploaded bytes' hash)" plus a mention of the new non-finite-route-
point coverage.

Checks (mission-interpreter only; this fix touched no other subproject):
- `ruff format --check src tests`: pass (57 files)
- `ruff check src tests`: pass (one lint finding along the way — an unused `get_body` unpacked
  variable in the new service test — fixed by prefixing with `_`)
- `cd mission-interpreter && .venv/bin/mypy src`: pass, 38 source files
- `.claude/scripts/fast-tests.sh mission-interpreter`: pass, 134 passed, 2 skipped (smoke + 15
  targeted files; was 129 passed before this fix, +5 for the new tests)

### Stage 4

Implemented `plans/bl15-mission-start/plan-stage2.md`'s Stage 4 only (aircraft-layer: the Hook's two
path fields, the collector's mission file read/validate/key logic, and `GET /mission_start/miz`).
Commit `438cdc5f`. Stages 1–3 (above) were not touched; Stages 0, 5, 6, 7 remain out of scope for
this pass.

**Files Changed**

- `aircraft-layer/dcs-export/petrobrain-mission-start-hook.lua` — `resolveMissionPath()`
  (`DCS.getMissionFilename()`, made absolute via `lfs.currentdir()` when it is returned relative —
  the Stage 0 probe's own confirmation that this is always the case in practice; a drive-letter-
  prefixed result is passed through unchanged, for the one case the probe's own evidence left open)
  and `resolveTempMissionPath()` (`lfs.tempdir() .. "tempMission.miz"`, the exact value the probe
  pinned), both `pcall`'d and `nil`-on-failure exactly like `resolveQnh()`. `sendMissionStart` and
  `onSimulationStart` gained the two new parameters/fields; the wire payload now carries
  `mission_path`/`temp_mission_path` alongside the existing fields.
- `aircraft-layer/src/schema/mission_start.py` — `MissionStartEvent` gained `mission_path`,
  `temp_mission_path` (parsed from the wire by `from_dict`, same lenient string-or-null handling as
  `theatre`) and `mission_key`, `mission_size_bytes`, `mission_file_error` (collector-computed —
  `from_dict` never sets them from the wire, even if a payload names them; only
  `MissionStartReceiver`'s own `dataclasses.replace` call is allowed to). `to_dict()` serialises all
  five.
- `aircraft-layer/src/collector/mission_file.py` (new) — `compute_mission_file_result(mission_path,
  temp_mission_path)`, never raises, returns a frozen `MissionFileResult(key, size_bytes, data,
  error)`. Reads and validates the **temp copy** first (`.miz` suffix, regular file, size ≤
  `MAX_MISSION_FILE_SIZE_BYTES` = 100 MB, a valid zip carrying a `mission` entry) — this is the
  "content" every later consumer wants and the bytes `GET /mission_start/miz` serves. The key is then
  computed from the **original**'s three entries (`mission_key_from_bytes`, an independent
  implementation of `mission-interpreter`'s `miz.mission_key.mission_key` algorithm — module
  independence, root `CLAUDE.md`), falling back to the already-validated temp copy's own entries only
  when the original's path is missing, unreadable, or not a valid zip. `MissionFileCache` is the
  "latest of one" cache `GET /mission_start/miz` reads from, fed by the receiver on every event
  (including a failed one, so a stale file is never served after a newer event fails).
- `aircraft-layer/src/collector/mission_start_receiver.py` — after a datagram parses, calls
  `compute_mission_file_result` on the two Hook-reported paths, pushes the result into a
  `MissionFileCache` (new constructor parameter `file_cache`, defaulting to a fresh instance — same
  "optional, self-contained" posture as every other cache in this codebase), and folds
  `mission_key`/`mission_size_bytes`/`mission_file_error` into the event via `dataclasses.replace`
  before pushing it to `MissionStartCache`. This read happens synchronously on the receive-loop
  thread, deliberately — the plan's "read it promptly" (Stage 4 bullet): the temp copy is overwritten
  at the *next* mission start, so the bytes served later must be the ones read at this event, not a
  re-open at request time.
- `aircraft-layer/src/api/server.py` — `GET /mission_start/miz?key=<key>`: `400` if `key` is
  missing/empty (the plan specifies the `404`/`409` split but says nothing about an absent query
  param; this is a local, reversible call, not specified against); `404` if nothing is cached yet or
  the current event's own file failed to validate; `409` if `key` does not match the current event's
  key (a newer event has replaced the cache); `200` with `application/zip` and the cached bytes
  otherwise. New `_respond_bytes` helper (the one endpoint on this server that isn't JSON).
  `TelemetryAPIServer` gained a `mission_file_cache` constructor parameter, wired through
  `_make_handler`, same optional-with-fresh-default posture as `mission_start_cache`.
- `aircraft-layer/src/collector/__main__.py` — `mission_start_receiver.file_cache` is handed to
  `TelemetryAPIServer` as `mission_file_cache` — the two halves of the pipeline share one
  `MissionFileCache` instance, same wiring pattern as `watched_args_cache`/`arg_read_broker`.
- `aircraft-layer/WORKFLOW.md`, `aircraft-layer/CLAUDE.md` — Hook redeploy note (new fields, no new
  `autoexec.cfg` entry); channel inventory line describing the new path fields and
  `GET /mission_start/miz`.

**Tests Added**

- `tests/test_mission_file.py` (new) — `mission_key_from_bytes` parity with the pinned
  `_SYNTHETIC_FIXTURE_KEY` mission-interpreter's own `test_miz_mission_key.py` pins (the fixture's
  `_MISSION_LUA`/`_DICTIONARY_LUA` Lua text is copied **verbatim** from
  `mission-interpreter/tests/fixtures/synthetic_mission.py`, per module independence — see below);
  ignores-other-members, changes-on-mission-edit, missing-member-tolerance, bad-zip-raises for the
  hash function itself; `compute_mission_file_result`: content from temp/key from original, key
  stable across a temp-copy-rewriting restart, key changes when the original is edited, key falls
  back to the temp copy when the original is missing/not-a-zip/a-directory or `mission_path is None`,
  a missing `mission` entry in the original does *not* trigger the fallback (tolerated, not an
  error), and the parametrized bad-temp-copy set (oversized/non-zip/missing-entry/non-`.miz`-suffix/
  directory) → `mission_file_error` with `key`/`data`/`size_bytes` all `None`.
- `tests/test_mission_start_schema.py` (added cases) — `mission_path`/`temp_mission_path` parse from
  the wire and round-trip through `to_dict()`; absent/`null` default to `None`; non-string raises;
  the three collector-computed fields are never set by `from_dict` even if a crafted payload names
  them.
- `tests/test_mission_start_api.py` — `test_pushed_event_is_returned`'s exact-dict assertion updated
  to include the five new fields (required by the schema change itself, not an unrelated edit).
- `tests/test_mission_start_miz_api.py` (new) — `GET /mission_start/miz` HTTP surface only (the
  file-read logic is `test_mission_file.py`'s job): missing/empty `key` → `400`; nothing cached →
  `404`; a cached error result → `404`; mismatched key → `409`; matching key → `200` +
  `application/zip` + the exact cached bytes; unconfigured cache → `404` (never crashes).
- `tests/test_mission_start_receiver.py` (added cases) — old Hook with no path fields still parses
  (`mission_file_error` set, no crash); end-to-end with real files on disk (`mission_key` matches
  hashing the original directly, `mission_size_bytes` matches the temp copy's length, `file_cache`
  holds the same key + the temp copy's bytes); a bad `temp_mission_path` yields
  `mission_file_error`, not a crash; an injected shared `MissionFileCache` is the same instance the
  receiver's `file_cache` property returns (confirms the collector's real wiring pattern).

**Checks**

- `ruff format --check aircraft-layer/src aircraft-layer/tests`: pass
- `ruff check aircraft-layer/src aircraft-layer/tests`: pass
- `cd aircraft-layer && .venv/bin/mypy src`: pass, 32 source files
- `pytest aircraft-layer/tests -q` (full suite, this worktree had no `.venv` so the main checkout's
  was used via `/Users/sg/Code/DCS-petrobrain/aircraft-layer/.venv/bin/python`, cwd inside this
  worktree's `aircraft-layer/`): 1868 passed, 2 xfailed
- `.claude/scripts/fast-tests.sh aircraft-layer` (via a temporary `.venv` symlink to the main
  checkout's venv, removed afterward — this worktree carries no venv of its own): smoke + 34
  targeted test files, 1230 passed
- `luac5.1 -p` on every `dcs-export/*.lua` file: clean
- `luac5.1 -l -p` `GETGLOBAL` check on the mission-start Hook specifically (and the full
  `test_dcs_export_lua_local_order.py`/`test_dcs_export_lua_syntax.py` parametrized suites, which
  glob every Hook file and ran clean as part of the full test run above): no leaked locals, every
  global read is a genuine Lua stdlib/DCS API name (`lfs`, `log`, `net`, `pcall`, `require`,
  `tostring`, `type`, `package`, `loadfile`)

**Deviations from the plan, with reasons**

- **`GET /mission_start/miz` with a missing/empty `key` query parameter answers `400`.** The plan
  specifies only the `404`/`409` outcomes; a client with no key to ask for has nothing useful to
  request, so this is a local, reversible addition rather than a plan departure that changes any
  named behaviour.
- **`MissionFileCache` lives in `collector/mission_file.py`, not `collector/cache.py`.** The plan
  offered both locations ("`mission_start_receiver.py` (or a new `collector/mission_file.py` it
  calls)"); keeping the cache next to the `MissionFileResult` type it holds (rather than splitting
  them across two files) seemed the more local, self-contained choice. `cache.py`'s own module
  docstring is otherwise unchanged.
- **The Stage 4 test-list phrase "oversized, non-zip, missing entry, non-`.miz`, directory →
  mission_file_error, key null (checked against whichever file was being read, original first)" was
  read as describing the temp-copy (content) validation path, not the original.** Per the plan's own
  prose two paragraphs earlier, the original's key-fallback only triggers on "missing, unreadable, or
  not a valid zip" — three conditions, not five, and explicitly tolerant of a missing `mission` entry
  (the key hash already skips absent members by design, so a missing entry in the original degrades
  the key, it does not invalidate it). Applying the full five-condition list to the original would
  mean a merely-odd original (e.g. missing one of the three hashed members) produces `mission_file_
  error`/`key: null` even though the temp copy — the file actually being served — is perfectly valid,
  which contradicts "a readable temp copy always yields a key" (the shape `MissionFileResult` itself
  assumes: `key`/`data`/`error` are never independently `None`). I therefore applied the five-
  condition list to the temp copy (where it is unambiguous: an invalid temp copy really does mean
  "nothing to serve, no key either") and tested the three fallback-trigger conditions
  (missing/not-a-zip/directory, which `os.stat`/`zipfile.ZipFile` already distinguish) against the
  original separately, plus an explicit test that a missing `mission` entry in the *original* does
  **not** trigger the fallback. Flagging this interpretation rather than silently picking one, per
  the escalation rules on ambiguous plan wording ("pick one and proceed... state which approach was
  chosen and why").

**Notable Discoveries**

- The probe hook (`petrobrain-mission-file-probe-hook.lua`) already demonstrates `lfs` is a plain
  Hook-state global, no `require` needed — confirmed the mission-start Hook's own
  `resolveMissionPath`/`resolveTempMissionPath` could use `lfs.currentdir()`/`lfs.tempdir()` directly,
  matching the existing script's style (`socket`/`DCS` are the only two `require`d modules in this
  file).
- `MissionFileResult`'s invariant ("`key`/`data`/`size_bytes` are all `None` together whenever `error`
  is set") falls out naturally from the two-step design (validate temp copy fully before ever
  attempting a key) rather than needing to be asserted or guarded separately — worth keeping this
  shape if the fallback logic is ever extended.

### Stage 4 review fixes (`plans/bl15-mission-start/review-stage2-stage4.md`)

Addressed the review's one required fix plus its cheap optional item. `aircraft-layer` only
(another implementer is building body-layer in parallel on a different worktree).

**Required fix — `compute_mission_file_result` could raise, uncaught, killing the mission-start
receiver thread permanently.** `_validate_as_mission_zip` only calls `archive.namelist()`, which
never decompresses anything, so a `.miz` whose `mission` entry has an unsupported compression
method (or is password-protected) passes that check cleanly; the failure only surfaces once
something actually reads the entry's content, as `NotImplementedError`/`RuntimeError` (also guarded
against now: `EOFError`, `zlib.error`) out of `archive.read(member)` inside `mission_key_from_bytes`.
Two of the three call sites into that function had no `try` around them at all; the third's `except`
only caught `(MissionFileError, zipfile.BadZipFile)`.

- Added `_DECOMPRESSION_ERRORS` (`mission_file.py`) — the full exception-type audit the review called
  for: `zipfile.BadZipFile` (open/list-time), plus `NotImplementedError`, `RuntimeError`, `EOFError`,
  `zlib.error` (decompress-time) — and `_mission_key_from_bytes_safe`, which wraps
  `mission_key_from_bytes` and turns any of those into `None` rather than letting them propagate.
  Every call site that hashes a zip's content (`_key_from_original_or_fallback`'s three branches) now
  goes through the safe wrapper, not `mission_key_from_bytes` directly.
- `_key_from_original_or_fallback` now returns `str | None`: an unreadable/undecodable **original**
  still falls back to the temp copy's own key (plan wording, unchanged — just now also covering the
  decompression-time case, not only missing/unreadable/not-a-valid-zip); an unreadable/undecodable
  **temp copy** (no further fallback available) returns `None`, and `compute_mission_file_result`
  turns that into a `MissionFileResult.error` outcome with `key`/`data`/`size_bytes` all `None`,
  keeping the dataclass's own invariant.
- Belt and braces (the review's optional defense-in-depth item, done because it's cheap and this
  project already has the pattern): `MissionStartReceiver.serve_forever`'s per-datagram call is now
  wrapped in its own `try`/`except Exception`, logged and continued — mirrors
  `audio_sender.AudioPlaybackSender._run`'s worker-loop guard verbatim (same shape, same reasoning).
  This guards the thread against any *other* future unguarded path, independent of the narrower fix
  above.

**Optional item done** — a dedicated test for the original's own "oversized" case
(`test_oversized_original_falls_back_to_temp_key`), previously covered only by inference from the
shared `_read_file_bytes_capped` code path.

**Counterfactuals run** (all restored by `shasum` match before re-running green, not by eye):
- Reproduced the review's own crafted zip (compression-method byte patched to 99 on the `mission`
  entry's local *and* central-directory headers — both needed, since `zipfile.ZipFile(...).read()`
  re-reads the method from the central directory) directly against the pre-fix module: both the
  no-original case and the bad-original/good-temp fallback case raised `NotImplementedError`
  uncaught, confirmed live.
- `git checkout -- src/collector/mission_file.py` (reverting to the pre-fix, still-committed state)
  + running the two new `*_not_a_crash` tests: both failed with the exact uncaught
  `NotImplementedError`, for the stated reason. Re-applied the fix as a patch and confirmed
  `shasum` matched the fixed file exactly before re-running — all green.
- Temporarily removed the `try`/`except` around `_handle_datagram` in `serve_forever`, ran
  `test_handle_datagram_exception_does_not_kill_receive_loop`: failed (`calls["count"] == 1`, not
  `2`) with the injected `RuntimeError` visible in the thread-exception warning, confirming the loop
  really does die without the guard. Restored the guard and confirmed `shasum` matched the pre-removal
  file exactly before re-running — green.

**Tests added** (`aircraft-layer/tests/test_mission_file.py`,
`aircraft-layer/tests/test_mission_start_receiver.py`):
- `test_unreadable_temp_entry_is_mission_file_error_not_a_crash` — the review's own reproduction
  against the temp copy, no original: `MissionFileResult.error`, not a raise.
- `test_unreadable_original_entry_falls_back_to_temp_key_not_a_crash` — same reproduction against the
  original, good temp copy: falls back to the temp copy's key, no error.
- `test_oversized_original_falls_back_to_temp_key` — the review's optional item.
- `test_handle_datagram_exception_does_not_kill_receive_loop` — the receiver-loop guard: a handler
  that raises on the first datagram does not stop the second from being processed.

**Checks**: `ruff format --check` / `ruff check` on `src`+`tests` (one file needed reformatting,
fixed); `cd aircraft-layer && .venv/bin/mypy src` — clean, 32 source files; full
`pytest aircraft-layer/tests -q` and `.claude/scripts/fast-tests.sh aircraft-layer` — both clean (see
commit for exact counts). No worktree `.venv` (gitignored, per prior implementer-memory note) — ran
`ruff`/`mypy`/`pytest` by absolute path against the main checkout's venv; `fast-tests.sh` specifically
needed a temporary `.venv` symlink, removed immediately after, `git status --porcelain` confirmed
clean before any `git add`.

## Stage 5 — body-layer: the route path

Implemented alongside Stage 6 in the same pass (built as one state machine, see "Deviations"
below for why); the two are split by **commit**, not by file, except `config/rules/briefing.lua`
and its test fix, which stand alone and landed in the Stage 6 commit. Branch
`worktree-agent-abf307680760c9f70`, fast-forwarded from `feature/bl15-stage2-mi-autostart` at
`c4959cf2` (Stages 0–4, Stage 4 built in parallel by another implementer) before any work here.
Commit `28852b0a` (Stage 5 label).

### Files Changed

- `body-layer/src/belief/briefing.py` (new) — `BriefingState`/`BriefingEvents`/`MissionReading`
  (frozen dataclasses), `advance_briefing_state` (the single pure state-transition function,
  called twice per poll from two different `body.py` call sites — see below), plus
  `RouteResultInput`/`StatusResultInput` (the client's drained results, narrowed so this module
  stays import-free of `mission_reading_client`). `MI_UNREACHABLE_GIVE_UP_S` is the plan's one new
  tunable, through `tuning.real(...)`. **Construction-site discipline**: no bare `BriefingState(`
  call anywhere in this file — every transition builds via `dataclasses.replace(previous, ...)`;
  `test_briefing.py`'s own grep test enforces this (the `ParkedFlightState` precedent, adapted
  because the natural shape here is "always replace from `previous`," not "one bare call plus
  `replace` everywhere else").
- `body-layer/src/mission_reading_client.py` (new) — `MissionInterpreterClient`, mirroring
  `belief.brain_client.BrainLayerClient`'s background-worker shape with **two** independent
  single-slot workers (not one): `ensure_route`/`request_full` each start a worker only if one
  isn't already running for that exact key; a different key abandons the old worker's generation.
  `_parse_plain_route` is this client's own `math.isfinite` boundary check on the untagged
  `{"index","x","y","place_name"}` route shape (root `CLAUDE.md`'s "Sane values, always" — the
  reviewer's own memory note from the Stage 1-3 pass flagged this exact gap generically; this is
  the ninth-plus-one instance, caught before review this time).
- `body-layer/src/aircraft_client.py` — `get_mission_file(key)`: `GET /mission_start/miz?key=`,
  streamed with its own size cap (independent of `Content-Length`, same posture as `read_args`'s
  re-validation), raising `MissionFileNotFound`/`MissionFileStale` (both `AircraftLayerError`
  subclasses) on 404/409.
- `body-layer/src/belief/mission_phase.py` — `load_mission_understanding_data(raw: object)` beside
  the existing path-based `load_mission_understanding` (both now funnel through the same
  `_parse_route_point`, which gained the `math.isfinite` check this stage's "Boundary values"
  section requires — this closes the gap for the *file*-based loader too, not just the new
  HTTP-received one, since both share the one parser).
- `body-layer/src/body.py` — `ConsolePerceptionRunner.briefing_state`/`mission_reading` fields (not
  in the reset preserved-list — reset to their declared defaults on every mission (re)start, like
  `mission_phase_tracker`); `--mission-interpreter-url` (new, optional, true no-op when omitted);
  `_maybe_start_mission_briefing`/`_dispatch_briefing_events`/`_advance_mission_briefing` (new
  helpers, placed beside `_maybe_switch_theatre`/`_maybe_start_altimeter_qnh_sync`); two call sites
  inside `_check_for_new_mission` (the first-event-adopted branch and the genuine-reset branch,
  mirroring the QNH-sync call sites exactly) handle the **reset** half of the state machine
  (`advance_briefing_state(reset=True, ...)`); one call site in the poll loop, right after the
  existing `TAKEOFF` ground→air edge check, handles the **quiet-poll** half (route/status drains,
  lift-off, the give-up timer) and rebuilds `mission_phase_tracker` from whatever `mission_reading`
  now holds.
- `body-layer/tests/test_aircraft_client.py`, `test_mission_phase.py`, `test_briefing.py` (new),
  `test_mission_reading_client.py` (new) — see Tests below.

### Why `pre_reset_briefing_state` is captured before `_reset_mission_state`

`_reset_mission_state` wipes `runner.briefing_state` back to its declared default via
`reset_for_new_mission`'s `__init__` re-run, same as every other per-mission field. By the time
`_check_for_new_mission`'s genuine-reset branch could read `runner.briefing_state` afterward,
whatever key/phase was active a moment ago is already gone — and that value is exactly what
decides whether an in-flight MI run under the *old* key needs cancelling (Co-moving row 11). So
`_check_for_new_mission` captures `pre_reset_briefing_state = runner.briefing_state` right next to
its pre-existing `pre_reset_t_sim` capture, before calling `_reset_mission_state`, and passes that
captured value (never the post-reset field) into `_maybe_start_mission_briefing`.

### Tests Added

- `test_briefing.py` — one test (or a parametrized small group) per Co-moving row 1–12, named
  `test_row<N>_...`; the construction-site grep test.
- `test_mission_reading_client.py` — `ensure_route` using a stored route vs. fetching+PUTting a
  fresh `.miz`; malformed `start_kind`; a non-finite route coordinate (the isfinite boundary
  check); a `.miz`-fetch failure; `request_full` polling through `awaiting_answers` → `done`,
  depositing each state change; `request_full` idempotent while already in flight for the same
  key; `finish_without_answers` sent once, polling continues; `cancel` posts even with no local
  worker tracking the key (MI's own no-op-on-unknown-key posture); `request_full` for a different
  key abandoning the old generation.
- `test_mission_phase.py` (added cases) — `load_mission_understanding_data` parses the same
  fixture the path loader does; raises on a non-dict root / missing theatre; the isfinite check
  rejects `nan`/`inf`/`-inf` on `x` and `y` (parametrized ×2×3 = 6 cases), reached through *both*
  loaders (the file-based one gained the check for free, since both share `_parse_route_point`).
- `test_aircraft_client.py` (added cases) — `get_mission_file` happy path, `404`→
  `MissionFileNotFound`, `409`→`MissionFileStale`, unreachable host, and that both exceptions are
  still catchable as plain `AircraftLayerError`.

### Checks

- `ruff format --check src tests`: pass (247 files)
- `ruff check src tests`: pass
- `cd body-layer && .venv/bin/mypy src`: pass, 101 source files
- Full suite (`PYTHONPATH=src:../world-model/src .venv/bin/pytest tests -q -m "not slow" -n auto`):
  4018 passed, 4 xfailed (this worktree had no `body-layer/.venv`; ran against the main checkout's
  venv with the worktree as `cwd`, per the task's own fallback instruction)
- `pytest tests -q -m slow -n auto`: 27 passed (every scenario test; nothing in this stage touches
  behaviour a scenario test exercises, confirmed rather than assumed)

## Stage 6 — body-layer: the full run and the four lines

Built in the same pass as Stage 5 (one state machine — see Stage 5's intro); this section covers
what Stage 6 specifically adds on top. Commit `497f26bc` for the one piece that stands alone
(`config/rules/briefing.lua` + its test fix); everything else below landed in Stage 5's commit
`28852b0a`.

### Files Changed

- `body-layer/src/belief/briefing.py` — the full-run half of `advance_briefing_state`: a cold
  route result's `request_full_key` event, `awaiting_answers`/`done`/`failed`/`cancelled` status
  handling (`_apply_status_result`), the theatre-mismatch guard against the full reading's own
  `theatre` (`mission_phase.load_mission_understanding_data`'s `Tagged[str]`, checked against
  `state.theatre` — DCS-authoritative, captured at the mission-start event), the lift-off→
  `finish_without_answers_key` edge, and `_apply_give_up_timer` (`MI_UNREACHABLE_GIVE_UP_S`).
- `body-layer/src/belief/crew_console.py` — `briefing_ready_pending`/`briefing_questions_pending`/
  `briefing_unable_pending` (one-shot flags, **not** in the mission-restart preserved-field list —
  each describes *this mission's* attempt); `BRIEFING_READY_LINE`/`MISSION_QUESTIONS_LINE`/
  `UNABLE_BRIEFING_LINE` (`Final[str]` constants, beside `CONFIG_ERROR_LINE`'s own); `_drain_
  briefing_line` (the shared gating helper) and the three public `drain_briefing_*` methods —
  **the one respect in which these differ from `drain_config_error`'s shape**: a channel-clear
  check (`now_sim < self.scheduler.busy_until_sim`) on top of the intercom/silenced gates, per the
  plan's "when nothing else is being said."
- `body-layer/src/belief/speech.py` — `_UNABLE_TEMPLATES["NO_BRIEFING_YET"]` = `"Unable, no
  briefing yet."` (the `briefing` rule's own fixed reply, U6 — distinct from the proactive
  `UNABLE_BRIEFING_LINE`).
- `body-layer/config/rules/briefing.lua` (new) — `"briefing"`/`"[do] [ready for] briefing"` →
  `say(unable("NO_BRIEFING_YET"))`, category `"always"`.
- `body-layer/src/body.py` — the lift-off edge (reusing the exact `was_on_ground and not
  crew_console.on_ground` comparison `EffectorTrigger.TAKEOFF` already computes, same
  `mission_start_resolving` suppression) feeds `_advance_mission_briefing`'s `lifted_off` param;
  the three `drain_briefing_*` calls added alongside `drain_config_error`/`drain_altimeter_qnh_
  failed`, sharing that same `GET /spu8/state` fetch for `intercom_open`.
- `body-layer/tests/test_crew_console.py` — `TestDrainBriefingLines` (new class).
- `body-layer/tests/test_rules_flight_actions.py` — `test_shipped_rule_files_load_with_zero_
  failures`'s expected rule-id set gained `"briefing"` (`DEFAULT_RULES_DIR` loads every file in
  the directory, not just `flight.lua`).
- `body-layer/config/defaults.toml` — regenerated (`tools/generate_defaults.py --write`) for the
  new `[belief.briefing]` section.

### Co-moving Fields — row by row, with its test

| Row | Test |
|---|---|
| 1 (reset → clean slate) | `test_row1_reset_with_no_prior_state_goes_to_lookup` |
| 2 (reset, key known) | `test_row2_reset_with_known_key_sets_key_and_lookup_phase` |
| 3 (reset, key null) | `test_row3_reset_with_null_key_on_ground_says_unable`, `..._in_air_stays_silent` |
| 4 (route result, key current) | `test_row4_cold_route_result_...`, `..._hot_route_result_...`, `..._air_route_result_...` |
| 5 (route result, key stale) | `test_row5_route_result_for_stale_key_is_dropped` |
| 6 (full reading, theatre mismatch) | `test_row6_full_reading_theatre_mismatch_...` (×2, cold/not-cold) |
| 7 (`awaiting_answers` edge) | `test_row7_awaiting_answers_edge_says_questions_once` |
| 8 (`done`, key current) | `test_row8_done_full_reading_replaces_route_only_...`, `..._on_hot_start_never_says_ready`, `..._fires_say_ready_only_on_the_edge...` |
| 9 (failed/cancelled/give-up) | `test_row9_mi_reports_failed_...`, `..._cancelled_does_not_say_unable_twice`, `..._give_up_timer_fires_unable_from_lookup...`, `..._from_running`, `..._does_not_fire_before_the_bound`, `..._never_fires_from_route_only_or_ready` |
| 10 (lift-off while running) | `test_row10_liftoff_while_running_sends_finish_once`, `..._outside_running_sends_nothing` |
| 11 (reset, different key, running) | `test_row11_reset_with_different_key_while_running_cancels_old_run`, `..._not_running_does_not_cancel` |
| 12 (reset, same key, running) | `test_row12_reset_with_same_key_while_running_does_not_cancel` |
| pending lines spoken once, held while gated | `TestDrainBriefingLines` (held-while-intercom-closed/silenced/channel-busy; not-preserved-across-restart) |

### Deviations (reported, as the brief required)

1. **`--mission-understanding` (U4) was not removed.** The plan's Stage 5 paragraph names this
   ("`--mission-understanding` per U4"), and U4's own recommendation is "remove." Not done: the
   flag's own CLI tests (`test_main_rejects_neither_theatre_pair_nor_mission_understanding`,
   `test_main_rejects_mission_understanding_without_world_model_dir`,
   `test_main_rejects_unregistered_theatre_from_mission_understanding`, and two more in
   `test_body.py`) directly exercise its removal-affected behaviour, and rewriting five tests to
   reflect a flag's removal is a materially larger, separable task than this pass's mandate
   (route path + full run + lines). The two mechanisms now coexist: `--mission-understanding`
   still builds one `MissionPhaseTracker` at startup; `_advance_mission_briefing` rebuilds a
   *second* one from `mission_reading` whenever that changes — whichever ran most recently is the
   live one, which is sane (the per-mission one is strictly richer and arrives on every mission
   start, so in practice it always wins once a mission has started with `--mission-interpreter-url`
   configured). Flagged for the user/Stage 7's docs-cleanup pass to decide whether to still remove
   it.
2. **`--mission-interpreter-url` is optional, not required.** The plan's own module-list bullet
   just names the flag with no required/optional call; `--audio-adapter-url` is required
   (`parser.error` if omitted) per `BL-B96`'s "no mode flag" precedent, which could argue for the
   same here. Chosen optional instead: a required flag would break every existing invocation/test/
   run-script that predates this milestone and doesn't yet run the MI service, for a capability
   this stage's own plan text frames as still maturing (U3: "the MI service runs in its own Mac
   terminal tab started by hand... for now"). Local, reversible — tightening to required is a
   one-line change whenever the user wants it.
3. **The two stages share one module (`belief.briefing`) rather than splitting cleanly in two.**
   The plan's own Co-moving Fields table interleaves Stage 5's rows (1–6) and Stage 6's rows
   (7–13) as one state machine with one `advance_briefing_state` function; building them as two
   separate functions would have meant either duplicating the `previous`/`route_result`/
   `status_result` plumbing or introducing an artificial seam the design doesn't actually have.
   The two stages are therefore split by **git commit** (`28852b0a`/`497f26bc`) rather than by
   file — the second commit is deliberately the one piece (`briefing.lua` + its test fix) that
   genuinely stands alone.
4. **`_advance_mission_briefing` (the quiet-poll half) runs inside the existing `if runner.
   last_ownship_state is not None:` guard**, the same nesting `EffectorTrigger.TAKEOFF`'s own edge
   check already has. This means the give-up timer and route/status draining pause while no
   ownship telemetry has arrived yet (e.g. before DCS connects). Accepted rather than hoisted out
   of that guard: the lift-off edge this call also needs is only meaningful with a live telemetry
   feed, and a cockpit feature with no telemetry has no crew interaction happening anyway.

### Checks

Same run as Stage 5's (one pass covered both, since they are one state machine) — see Stage 5's
Checks section above. `tools/check_rules.py` (`body-layer/.venv/bin/python`, run manually since
the git pre-commit hook's own venv probe found none in this worktree): `ok: 2 rule file(s)
checked` (one warning: audio-adapter's own venv is absent in this worktree, so the wording/
collision cross-check was skipped — not a finding, the same warning the probe always gives when
that venv is missing).

## Stages 5-6 review fixes

Applied `plans/bl15-mission-start/review-stage2-stages5-6.md`'s three Required Fixes and its one
lower-severity item, against the `NEEDS REVISION` verdict on `3696183b`/`28dda91d`/`471175ae`.

**Fix 1 — an adopted mid-mission event no longer requests a full MI run.**
`belief.briefing.BriefingState` gets a new field, `adopted: bool = False`, set only at
`_advance_on_reset` from a new `adopted` keyword `advance_briefing_state` now carries (default
`False`), and explicitly overridden — never inherited via `replace` — in both of that function's
return branches, so a genuine reset can never leak a previous key's `adopted=True` forward.
`_apply_route_result`'s cold branch now computes `run_full = cold and not state.adopted`, using
`run_full` everywhere the old code used bare `cold` for the phase/timer/`request_full_key`
decision; `cold` itself is still recorded on the new state (provenance), it just stops driving
the run decision when the mission was adopted. `body.py`'s two `_maybe_start_mission_briefing`
call sites each now pass an explicit `adopted=` keyword (`True` at the first-event-adopted site,
`:4934`-ish; `False` at the genuine-reset site) straight through to `advance_briefing_state`.
Tests: `test_briefing.py` gets four new unit tests (row 2's adopted-propagates / defaults-false /
never-inherited-via-replace, and row 4's adopted-cold-suppresses-request-full plus an
adopted-hot-unchanged sanity check) and `test_mission_start_reset.py` gets one wiring-level test,
`test_adopted_first_event_cold_start_never_requests_a_full_run`, that drives the real
`_check_for_new_mission` → `_advance_mission_briefing` path end to end with a fake
`MissionInterpreterClient`-shaped recorder and asserts `request_full_calls == []` after a
cold-classified route result arrives for the adopted key.

**Fix 2 — the three proactive briefing lines now hold while `crew_console.refused`.**
`_drain_briefing_line` gets one more guard, `if self.refused: return False`, placed with the
other three gates (not pending / intercom closed / silenced) and before the channel-busy check.
`drain_config_error` is deliberately left unchanged, matching the Reviewer's own finding that the
plan's prose adds this as a fourth gate specific to these three lines, not a general inconsistency
to fix elsewhere. Test: `TestDrainBriefingLines.test_held_while_refused`, mirroring the existing
`test_held_while_silenced` shape (set `refused`, confirm silence, clear it, confirm the held line
speaks).

**Fix 3 — U4 (`remove --mission-understanding`) done, not re-opened.** The user's own answered
decision stands; this pass does not re-raise or re-decide it. Removed: the `--mission-
understanding` `argparse` argument itself; `body.py`'s `mission_data` loading
(`load_mission_understanding(args.mission_understanding)`) and its own `elif mission_data is not
None:` theatre-derivation branch (including that branch's own `THEATRE_PROJECTIONS` registry
check, now redundant with `_maybe_switch_theatre`'s identical check on the one theatre-resolution
path DCS ever drives — this closes the narrow bypass window Fix 3's own plan text named); the
startup-time `MissionPhaseTracker(data=mission_data)` build. `MissionUnderstandingData` and
`load_mission_understanding`/`load_mission_understanding_data` (the parsing functions, as
opposed to the removed CLI path that called the former) are unchanged and still exported —
`load_mission_understanding_data` is what the per-mission reading path
(`mission_reading_from_full_reading`) already depends on, and `load_mission_understanding` is a
general file-loading wrapper over it, independently tested in `test_mission_phase.py`, not
specific to the removed flag. Doc updates: `body-layer/RUN.md`'s argument table (row dropped),
`body-layer/CLAUDE.md` (two prose mentions rewritten to describe the per-mission path instead),
and every docstring/comment in `body.py` that named the flag (module docstring, two
`ConsolePerceptionRunner` field comments, `_advance_mission_briefing`'s and
`_maybe_switch_theatre`'s own docstrings, the first-event-adopted comment, the `--world-model-dir`
help text). `grep -rn "mission-understanding|mission_understanding"` run repo-wide (not just
body-layer) after the edits: every remaining hit is either a historical `ROADMAP/BL-15.md`/
`BL-W19.md` entry (left untouched — a done milestone's own record, not current documentation) or a
reference to `load_mission_understanding`/`load_mission_understanding_data` themselves, which stay.

Five tests in `test_body.py` named the flag; each was judged on whether it tested the flag's own
removed code path or other behaviour that happens to have exercised it:
- `test_main_rejects_neither_theatre_pair_nor_mission_understanding` → **kept, renamed** to
  `test_main_rejects_neither_theatre_pair_nor_world_model_dir`. Its own body never passed
  `--mission-understanding` in `argv` — it tests the final `else: parser.error(...)` branch (give
  none of the three forms) — so the mechanism survives the flag's removal unchanged; only the name
  and docstring, which referenced the flag, needed fixing.
- `test_main_rejects_mission_understanding_without_world_model_dir` → **deleted**. Tested only the
  (now-removed) `--mission-understanding`-requires-`--world-model-dir` dependency.
- `_write_mission_understanding_with_theatre` (helper) → **deleted**, once both its callers below
  were gone.
- `test_main_rejects_unregistered_theatre_from_mission_understanding` (parametrized, 4 cases:
  unknown-theatre/absolute-path/unc-path/query-string-injection) → **deleted**. Tested the
  registry check inside the removed `elif mission_data is not None:` branch specifically. The
  *mechanism* (reject an unregistered/injection-shaped theatre before any path is built) still
  exists and is still tested, just on the one surviving theatre-resolution path:
  `test_mission_start_reset.py::test_maybe_switch_theatre_enters_refusal_mode_for_unknown_theatre`
  already covers `_maybe_switch_theatre`'s identical `THEATRE_PROJECTIONS` check with an unknown
  theatre string ("Narnia"); it does not additionally cover the three exploit-shaped strings
  (absolute-path/UNC/query-string). Noted here rather than silently dropped: adding those three
  cases to that test would restore the exact coverage this deletion gives up, and is a small,
  separate, non-risky addition the user may want — not done in this pass, since it was not asked
  for and the removed mechanism it protected is gone.
- `test_main_gives_clean_error_for_unbuilt_theatre_store` → **kept, rewritten**. Its own mechanism
  (the `try/except (sqlite3.Error, OSError)`-wrapped mismatch guard giving a clean `parser.error`
  rather than a raw traceback when the resolved store does not exist on disk) is reachable from
  either surviving CLI form that sets `world_model_db`, so it was switched from
  `--mission-understanding`/`--world-model-dir` to `--theatre Syria --world-model-db
  <nonexistent-path>` directly — same assertions (`"world model"` and the expected path string in
  stderr), same guard exercised, no loss of coverage.

`test_console_runner_updates_mission_phase_tracker_on_the_poll_thread` (line ~436, BL-7) was left
functionally unchanged — it constructs `ConsolePerceptionRunner(mission_phase_tracker=tracker)`
directly and never touches the CLI flag — only its docstring, which opened with
`` `--mission-understanding` (BL-7): ``, was corrected to note the tracker's current sole origin
(the per-mission route/reading path) without implying the test depends on it.

Removed as dead code once its one call site was gone: the `load_mission_understanding` import
from `body.py` (the function itself, and its re-export, are untouched — `belief/mission_phase.py`
still defines and exports it). `NoReturn` became an unused import in `test_body.py` once the
parametrized test that was its only user was deleted; removed from the `typing` import.

**Fix 4 (lower severity) — the route-result-error branch is now tested and documented.**
`_apply_route_result`'s `route_result.error is not None` branch gets a comment citing Q3's "early"
rule (mirroring `_apply_give_up_timer`'s own `"lookup"`-branch comment) explaining why
`say_unable=True` is unconditional here, unlike `_apply_status_result`'s two failure branches
(`bool(state.cold)`): the start kind is never known at this point, since the route fetch itself is
what would have supplied it. No behaviour change — the prior code already set `say_unable=True`
unconditionally, by coincidence rather than by a documented decision. Test:
`test_route_result_error_says_unable_regardless_of_cold_unknown`, the first test anywhere in
`test_briefing.py` to construct a `RouteResultInput` with `error` set.

**Counterfactuals run for every new test** (edit → run → confirm red → restore exact text via
`shasum` before/after, never by eye):
- Fix 1: `run_full = cold and not state.adopted` → `run_full = cold` made
  `test_row4_adopted_cold_route_result_never_requests_a_full_run` (`test_briefing.py`) and
  `test_adopted_first_event_cold_start_never_requests_a_full_run`
  (`test_mission_start_reset.py`) both fail with `request_full_key`/`request_full_calls` showing
  the key that should have been suppressed. `briefing.py`'s sha256 confirmed identical
  before/after.
- Fix 2: removing the `if self.refused: return False` line from `_drain_briefing_line` made
  `TestDrainBriefingLines.test_held_while_refused` fail (`"Briefing ready.\n" == ""` assertion,
  i.e. the line spoke when it should have been held). `crew_console.py`'s sha256 confirmed
  identical before/after.
- Fix 4: `say_unable=True` → `say_unable=bool(state.cold)` made
  `test_route_result_error_says_unable_regardless_of_cold_unknown` fail (`state.cold` is `None` at
  that point, so `bool(None)` is `False`, and the assertion `events.say_unable is True` failed).
  `briefing.py`'s sha256 confirmed identical before/after (same file both counterfactuals touched,
  checked after each restore).

### Checks (review-fix pass)

- `ruff format --check src tests`: pass (247 files)
- `ruff check src tests`: pass
- `cd body-layer && mypy src` (main checkout's venv, worktree as CWD): pass, 101 source files
- `pytest tests/test_briefing.py tests/test_crew_console.py tests/test_body.py
  tests/test_mission_start_reset.py tests/test_mission_phase.py tests/test_aircraft_client.py
  tests/test_rules_flight_actions.py -q -m "not slow"`: 797 passed
- `pytest tests -q --collect-only`: 4052 collected, no errors
- `pytest tests -q -m "not slow" -n auto` (full fast suite): 4021 passed, 4 xfailed
- `python tools/check_rules.py`: `ok: 2 rule file(s) checked` (same pre-existing audio-adapter-venv
  warning as Stage 5/6's own run, unrelated to this change)

### Deviations (optional items from the review)

- **Row 12 note.** The review flagged that `test_row12_reset_with_same_key_while_running_does_not_
  cancel`'s own docstring (the questions line "may legitimately fire again" on a same-key restart)
  reads in tension with Stage 6's separate "same-key restart... asks no second set of questions"
  Implementation Plan bullet, and asked for a one-line cross-reference. Recorded here rather than
  editing that test's docstring (not part of the required fixes, and the test itself is correct
  per the Co-moving Fields table's own row-12 annotation, which is the more detailed, later-written
  source): the Implementation Plan bullet is the stale, less-detailed statement; the table and the
  test both already have it right.
- **Construction-site grep re-run.** `grep -n "MissionReading(" src/` → 2 sites, both inside
  `belief/briefing.py`'s own `mission_reading_from_route_result`/`mission_reading_from_full_
  reading` constructor functions. `grep -n "MissionPhaseTracker(" src/` → 1 site now (`body.py`'s
  `_advance_mission_briefing`), not 2 — the second, startup-time site the review found
  (`body.py:8469`, the `--mission-understanding` one) no longer exists, removed by Fix 3 above.
  `grep -n "BriefingState(" src/belief/briefing.py` → 0 matches outside `dataclasses.replace`
  calls in that file (grep-enforced by
  `test_briefing_py_never_constructs_briefingstate_directly`, which greps `briefing.py` only).
  `grep -rn "BriefingState" src/body.py` → the import, the one type annotation
  (`previous_briefing_state: BriefingState`), and `body.py`'s own runner-field default
  (`field(default_factory=BriefingState)`, line 605) — a reference to the class passed as the
  factory callable, not a call with parentheses, exactly as the module docstring already
  describes; this is the only other place `BriefingState` appears anywhere in `src/`.

### Option A fix (2026-12-05)

Resolves the `review-stage2-stages5-6.md` "Fix 4 (lower severity..." conflict (E5's "announces
nothing" for a hot/air start vs Q3's "early rule, say it regardless") per the user's own decision,
2026-12-05, verbatim: *"BL-15 - option A"*. Before the start kind is known, "unable briefing" now
fires only when the aircraft is on the ground; in the air the failure is logged, not said. On the
ground he cannot tell hot from cold either, so a hot ramp start whose route fetch fails also hears
it (accepted, per the decision).

**Files changed**

- `body-layer/src/belief/briefing.py` — `_apply_route_result`'s error branch now takes
  `on_ground: bool` and uses `say_unable=on_ground` instead of the unconditional `True`; its
  comment now cites the 2026-12-05 option A decision instead of "Q3's early rule," and explains
  why `on_ground` rather than `bool(state.cold)` (the start kind is not known yet). `_apply_give_
  up_timer` now takes `on_ground: bool` too: `say_unable` is `on_ground` when firing from
  `"lookup"` (start kind unknown) and unconditionally `True` when firing from `"running"` (reached
  only once `cold is True`, so the start kind is already known and `on_ground` plays no part).
  `advance_briefing_state` forwards its own `on_ground` parameter — already present on the
  function's signature, previously read only by `_advance_on_reset` — into both calls.
- `body-layer/src/body.py` — `_advance_mission_briefing` (the per-poll, non-reset call site that
  reaches both changed branches) was passing `on_ground=False` as a literal, unconditionally; it
  now reads `crew_console.on_ground if crew_console is not None else False`, the same expression
  `_maybe_start_mission_briefing`'s reset call site already uses. This was the actual defect: the
  `on_ground` parameter already existed and was already correct in `_advance_on_reset`, but the
  per-poll call site that `_apply_route_result`/`_apply_give_up_timer` live on was never given the
  real telemetry value, so threading `on_ground` through those two branches would otherwise have
  been silently inert (always `False`, i.e. always silent, never "unable" on the ground either).
- `body-layer/tests/test_briefing.py` — replaced
  `test_route_result_error_says_unable_regardless_of_cold_unknown` with
  `test_route_result_error_on_ground_says_unable` and `test_route_result_error_in_air_stays_
  silent`. Renamed `test_row9_give_up_timer_fires_unable_from_lookup_regardless_of_cold` to
  `test_row9_give_up_timer_fires_unable_from_lookup_on_ground` (now passes `on_ground=True`
  explicitly instead of relying on the helper's `False` default) and added its air sibling,
  `test_row9_give_up_timer_in_lookup_in_air_stays_silent` — this existing test's own behaviour
  changed under the fix (the `_advance` helper's `on_ground` default is `False`, so it would have
  started asserting `say_unable is True` against code that now returns `False`), so it could not
  be left as "unrelated."

**Tests added**

- `test_route_result_error_on_ground_says_unable` — route-fetch error, on the ground → "unable"
  said once.
- `test_route_result_error_in_air_stays_silent` — same error, in the air → nothing said, logged
  only.
- `test_row9_give_up_timer_fires_unable_from_lookup_on_ground` (renamed) — give-up timer firing
  from `"lookup"`, on the ground → said.
- `test_row9_give_up_timer_in_lookup_in_air_stays_silent` — same firing, in the air → not said.

Existing cold/hot coverage left unchanged and still passing: `test_row3_reset_with_null_key_on_
ground_says_unable`/`..._in_air_stays_silent` (the no-key branch, already correct before this
fix), `test_row9_give_up_timer_fires_unable_from_running` (known-cold, unconditional), and every
`_apply_status_result` test (`row6`/`row8`/`row9`'s `failed`/`cancelled` branches — untouched;
`bool(state.cold)` there, never `on_ground`, because the start kind is always known by the time a
status result exists).

**Checks**

- `ruff format src tests`: pass (247 files unchanged)
- `ruff check src tests`: pass (all checks passed)
- `cd body-layer && .venv/bin/mypy src` (main checkout's venv, worktree as CWD, no venv in this
  worktree): pass, 101 source files
- `pytest tests/test_briefing.py tests/test_crew_console.py tests/test_body.py
  tests/test_mission_start_reset.py tests/test_mission_phase.py tests/test_aircraft_client.py
  tests/test_rules_flight_actions.py -q -m "not slow"`: 799 passed (797 + 2 net new, confirmed by
  name in an unfiltered `-v` run, including every renamed/added test above)
- `pytest tests -q --collect-only`: 4054 collected, no errors (smoke)
- `python tools/check_rules.py`: `ok: 2 rule file(s) checked` (same pre-existing
  audio-adapter-venv warning as every prior run on this plan, unrelated)

**Notable discoveries**

- The `on_ground` parameter on `advance_briefing_state` already existed, type-correct, before this
  fix — it was never a missing plumbing surface, only a mis-wired one at a single call site
  (`body.py`'s `_advance_mission_briefing`). A grep for `on_ground=False` or `on_ground=True` as a
  literal (rather than a variable) in a production call site is a cheap check worth repeating
  whenever a "the mechanism is there but nothing feeds it" finding comes up again.
