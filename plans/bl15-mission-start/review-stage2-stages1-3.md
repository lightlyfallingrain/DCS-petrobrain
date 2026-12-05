# BL-15 Stage 2 — Review of Stages 1, 2, 3

Context: Petrobrain is a hobby add-on for the DCS World flight-simulation video game; the Mission
Interpreter and Petrovich simulate crew cognition for the simulated Mi-24P. Nothing here controls
real hardware.

Reviewed: commits `ea286184`, `b488eb86`, `f10e4074`, `ad7cdaa8` (`git diff 64c655ee ad7cdaa8`),
against `plans/bl15-mission-start/plan-stage2.md` (as amended 2026-12-04) and
`plans/bl15-mission-start/implementation-stage2.md`. `alignment-stage2.md`'s goal check and the two
plan checks (initial and probe-amendment) are both **ALIGNED**; nothing in this review reopens them.

## Required Fixes

1. **`route_read.read_route` never validates that a route point's `x`/`y` is finite before it
   leaves the MI service** — `mission-interpreter/src/runtime/route_read.py:82-85` builds every
   `CompactRoutePoint` straight from `point.x`/`point.y` (themselves parsed with a bare `float(...)`
   in the pre-existing `miz/reader.py`, lines ~221/237-238, with no isfinite check anywhere between
   the Lua parse and the HTTP response). This is a **plan requirement for this exact stage**, not an
   enhancement: the plan's "Boundary values" section states *"MI parsing route points from the .miz:
   a non-finite x/y makes that mission's route empty and the route read fails `bad_mission_file`
   (never a plausible-looking point)"* — and root `CLAUDE.md`'s standing rule (2026-11-25,
   implementer.md "Code Rules") requires `math.isfinite()` at the parse for every new float crossing
   a boundary from outside the process. A `.miz` is exactly such a boundary (community-authored,
   third-party content, per `mission-interpreter/CLAUDE.md`'s own `.miz`-format caveats). As built, a
   NaN/Infinity coordinate in a mission's route points flows unchecked through `route_read.py` into
   `service/store.py`'s `save_route` (`json.dumps` emits the literal, non-standard `NaN`/`Infinity`
   tokens) and out through `GET /readings/{key}`'s `route` field with no validation anywhere in this
   diff. The plan's own design treats this as two independent layers of defense — MI rejects at the
   parse (this stage) *and* body-layer re-checks on the way in (Stage 5, not yet built) — so this is
   not already covered by a later stage; it is this stage's own unmet requirement. `test_runtime_
   route_read.py` has no case for a non-finite coordinate either.
   This is this project's ninth recorded instance of the same category (`project_recurring_
   unguarded_nonfinite_float_before_conversion.md`, agent memory) — a new float parsed from outside
   the process with no `isfinite`/`nan`-`inf` test at the parse site.
   **Fix**: in `read_route` (or `_classify_start`'s sibling path), check `math.isfinite(point.x) and
   math.isfinite(point.y)` for every point before building the compact route; on any failure, treat
   the whole route as empty and surface it the way the plan specifies (`bad_mission_file`, logged,
   never a partial or substituted value). Add a test exercising it on the synthetic fixture (a point
   with `x=float("nan")` or `float("inf")`).

## Optional Refinements

- `mission-interpreter/tests/test_service_server.py`'s module docstring (lines 3-6) still lists
  "key/bytes mismatch" among what the file covers. Since the 2026-12-04 amendment, there is no such
  check — the one test in that area (`test_put_accepts_a_key_that_does_not_match_the_uploaded_
  bytes_hash`) asserts the opposite: a mismatched key is *accepted*. The docstring line is a leftover
  from before the amendment and reads as if a rejection path still exists. Cheap one-line fix
  ("key trusted as given, not re-derived" or similar), not a functional issue — the test itself is
  correct and well-named. (optional)

## What was checked and held up

- **One pipeline, no second copy**: `player_intent/main.py`'s `interpret()` is the sole entry point
  for both the CLI and `service/runs.py`'s `RunManager._run_one` — confirmed by reading both call
  sites; no duplicated MI-1..MI-5 sequence exists anywhere.
- **One ownship resolver**: `schema/build.py`'s `find_ownship` is public, typed over plain
  `miz.tree.Group`, and is the single resolver `runtime/route_read.py` imports and calls; `_build_
  ownship` in the same file calls it too and maps the match back to its `EnrichedGroup` by object
  identity (confirmed correct by reading `world_enrich/enrich.py`'s `EnrichedGroup(group=group,
  ...)`, which wraps by reference, not copy).
- **Console stop signal never records an empty FACT**: `player_intent/console.py`'s `_read_line`
  distinguishes true EOF (`None`) from a blank typed line (`""`) exactly as the module docstring
  claims; `_ask` returns `None` on either true EOF or `stop_event`, and `run` breaks out without
  appending an answer — `test_player_intent_console.py`'s new cases exercise true EOF (first
  question and mid-session) and confirm no `FACT` is recorded. Verified by reading the code, not
  only the docstring's claim.
- **Readings store and run queue — one run per key**: `ReadingStore`'s key-format gate
  (`_key_dir`, 64 lowercase hex, checked before any path is built) and atomic writes
  (`tempfile.mkstemp` + `os.replace`, same directory) are sound. `RunManager.request_full` checks
  `has_reading` and the in-memory record under a lock before ever queuing — idempotent by
  construction, and `test_service_server.py`'s dedupe test exercises the actual race path (two
  `POST .../full` calls), not just the code's stated intent.
- **World-model multi-theatre mode runs the same two guards body-layer runs, and opens read-only**:
  `_TheatreConnectionCache.resolve` checks `theatre in THEATRE_PROJECTIONS` *before* building any
  path or SQLite URI string, then the built-region-matches-requested-theatre check, then opens with
  `file:...?mode=ro`. `test_api_multi_theatre.py` proves the registry check happens before any path
  touches disk (directory listing unchanged after a path-shaped and a `?mode=rwc`-injection-shaped
  `theatre` value), and separately proves the built-region mismatch is caught even when the filename
  alone looks right (a Syria store filed under `kola-full.sqlite`). This is exactly the "verify by
  mutation, per entry" standard this role's memory calls for, not a reading-only check.
- **LAN-facing HTTP surfaces**: MI's `PUT /missions/{key}` validates `Content-Length` before
  touching `rfile` and rejects over `MAX_MIZ_BODY_BYTES` without reading the body
  (`test_put_oversized_content_length_is_400_without_reading_the_body` — a real test of the
  "without reading" claim, via a short body with an oversized header, not an assertion on the
  code's own comment). Every key reaching a filesystem path goes through `is_valid_key`/`_key_dir`
  first, in both MI and world-model's connection cache. The one deliberate trust boundary — `PUT`
  accepting a key that doesn't match the uploaded bytes' hash — is correctly justified by the
  12-04 probe finding (temp-copy re-serialisation) and is the collector's documented responsibility,
  not a gap introduced here.
- **Deviations against the plan and `CLAUDE.md`**: all three implementer deviations (`--theatre`
  removed from the CLI since `interpret()` now derives it from the mission file; `find_place_by_name`
  gaining a required `theatre` in multi-theatre mode, sent unconditionally by the client; the
  `route_ready` state added to `GET /readings/{key}`) are each small, local, reversible, and
  consistent with the plan's own stated intent ("theatre taken from the .miz") rather than a
  silent expansion of scope — each is called out explicitly in `implementation-stage2.md` as the
  plan requires.
- **Tuning / behaviour-as-actions-and-params**: nothing in these three stages changes what
  Petrovich does (no spoken line, no cockpit action yet — that's Stage 6), so the tuning mechanism
  doesn't apply here; `MAX_MIZ_BODY_BYTES` is correctly left as a per-subproject literal (module
  independence, no tuning loader outside body-layer) with its sourcing noted ("6x the one measured
  sample, a first cut").
- **Module independence**: `mission_key.py` exists in both subprojects by design (collector mirrors
  it in kind, Stage 4, not yet built) rather than an import; MI imports nothing from body-layer or
  world-model beyond the existing HTTP client; body-layer imports nothing from MI.

## Checks run

**mission-interpreter** (venv resolved from the main checkout, `mission-interpreter/.venv`, symlinked
into this worktree):
- `ruff format --check src tests` — pass (57 files)
- `ruff check src tests` — pass
- `cd mission-interpreter && .venv/bin/mypy src` — pass, 38 source files
- `.claude/scripts/fast-tests.sh mission-interpreter` — pass, 129 passed, 2 skipped (smoke + 15
  targeted files)

**world-model** (venv resolved the same way):
- `ruff format --check src tests` — pass (121 files)
- `ruff check src tests` — pass
- `cd world-model && .venv/bin/mypy src` — pass, 73 source files
- `.claude/scripts/fast-tests.sh world-model` — pass, 29 passed (smoke + 4 targeted files)

**launcher** (no venv existed in this worktree or the main checkout; created fresh per
`launcher/CLAUDE.md`'s reinstall recipe, `ruff==0.16.6`/`mypy==2.3.1`/`pytest==9.1.1`):
- `ruff format --check src tests` — pass (11 files)
- `ruff check src tests` — pass
- `cd launcher && .venv/bin/mypy src` — pass, 7 source files
- `pytest tests -q` — pass, 9 passed (includes the run-script-forwarding test covering the two new
  scripts)

## Verdict

**NEEDS REVISION** — one required fix (the missing `isfinite` boundary check on route points in
`route_read.py`), which is a plan requirement for this exact stage and this project's standing rule,
not a new ask. Everything else reviewed — module boundaries, the one-pipeline/one-resolver
invariants, the console stop-signal fix, the run queue's idempotency, the multi-theatre guards, and
every LAN-facing input path — held up under direct reading and, where the finding category calls
for it, mutation-style testing of the guard rather than reading alone. Once the fix lands (small,
local to `route_read.py` plus one new test), this is ready to proceed.

## Review Confidence

Full read of every file touched in `ea286184`..`ad7cdaa8` (mission-interpreter: `schema/build.py`,
`runtime/route_read.py`, `miz/mission_key.py`, `service/server.py`, `service/runs.py`,
`service/store.py`, `player_intent/console.py`, `player_intent/main.py`; world-model:
`api/server.py`; launcher: `services.py`; both subprojects' new test files read in full). Format/
lint/type/test checks run directly in all three touched subprojects, not taken from the
implementer's report.

## Re-review of the fix

Reviewed `cd5d1ea1` (`BL-15 Stage 2 review fix: reject non-finite route point x/y in
route_read`) against this file's single required finding, per `plans/bl15-mission-start/
implementation-stage2.md`'s "Review fixes" account. Full read of the diff, not the implementer's
account alone.

- **Boundary values sentence met.** `runtime/route_read.py`'s `read_route` now checks
  `math.isfinite(point.x) and math.isfinite(point.y)` for every route point before building its
  `CompactRoutePoint`, logs a warning, and raises `MizParseError` on the first non-finite value —
  before any point from that route is appended, so no partial or plausible-looking route is ever
  returned. `service/server.py`'s `PUT /missions/{key}` handler already catches `MizParseError` via
  `BAD_MISSION_FILE_EXCEPTIONS` (confirmed by reading the handler, not the docstring's claim), so
  the response is the same `400 bad_mission_file` as any other unparseable `.miz`, and nothing is
  stored — matches the plan's "Boundary values" sentence verbatim, including "never a
  plausible-looking point."
- **`allow_nan=False` backstop in `service/store.py` cannot break an existing write path.** Read
  every caller of `_atomic_write_json` (`save_miz`'s `meta` dict: key/path/int size/`time.time()`
  wall clock/int schema version, all always-finite; `save_route`'s `dataclasses.asdict(route)`,
  now guarded upstream by this fix; `save_reading`'s `compact`/`full`/`meta` dicts) and grepped
  `schema/understanding.py` and `runtime/compact.py` for any NaN/inf sentinel use — none exists, so
  no legitimate value flowing through this function today is non-finite. The backstop is inert
  under current callers and fails loud (not silently) the day it isn't.
- **Tests would fail without the fix — verified by mutation, not by reading.** Reverted
  `route_read.py` to its pre-fix state (`cd5d1ea1~1`) and re-ran
  `test_runtime_route_read.py::test_non_finite_route_point_fails_bad_mission_file`: all four
  parametrized cases fail with `Failed: DID NOT RAISE MizParseError`, confirming the test is red
  without the fix. Restored the fix afterward; working tree returned to clean.
- **Docstring refinement correct.** `test_service_server.py`'s module docstring no longer claims a
  key/bytes-mismatch *check* exists; it now says the key is "trusted as given (not re-derived from
  the uploaded bytes' hash)", which matches `test_put_accepts_a_key_that_does_not_match_the_
  uploaded_bytes_hash` and the server's actual, documented trust-boundary behavior.
- **New docstring addition on `read_route`** (the `Raises MizParseError` paragraph) is accurate and
  cites the plan's own sentence verbatim rather than paraphrasing it — no durable comment content
  was lost in this change; nothing was pruned here.

**Checks run** (mission-interpreter, venv resolved from the main checkout and symlinked into this
worktree for the run, not committed):
- `ruff format --check .` — pass (80 files)
- `ruff check .` — pass
- `cd mission-interpreter && .venv/bin/mypy src` — pass, 38 source files
- `.claude/scripts/fast-tests.sh mission-interpreter` — pass, 134 passed, 2 skipped (smoke + 15
  targeted files, parallel)

### Final Verdict (Stages 1–3)

**APPROVED.** The one required finding is fixed, verified by mutation to be load-bearing (not just
present), and does not disturb any other write path. No new findings from this fix itself. Ready
for Security's deep analysis / DoD per the batch cadence (`CLAUDE.md` "Agents").
