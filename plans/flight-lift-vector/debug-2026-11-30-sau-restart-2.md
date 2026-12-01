### Debug Report

### Observed Issue

User, sortie 11 (2026-11-30), verbatim: *"SAU after mission restart/new mission - if body layer
is not restarted SAU off/on does not work."* This is the **second** attempt at this defect. The
first fix (`886efa6a`, `plans/flight-lift-vector/debug-2026-11-30-sau-restart.md`) made every
`blind_write` row independent of `read_args`, and did **not** close it -- the same symptom
reappeared in sortie 11, on a branch that already carries that fix.

`s11-aircraft_layer_debug.log` (`/Users/sg/Code/DCS-petrobrain-epochfix/docs/acceptance/
logs-2026-11-30/`), device 10 is the AUTOPILOT panel (`switch-reference.md`): cmd 3007 =
`SAU-H-OFF`, 3005 = `SAU-H-ON`, 3003 = `SAU-K-OFF`, 3001 = `SAU-K-ON`, 3011 = `SAU-T-OFF`, 3009 =
`SAU-T-ON`, 3015 = `SAU-B-OFF`.

- 21:52:06 `flight reset epoch=1796066523285 (was nil)` -- the mission just (re)started; this is
  Export.lua's own module reload, confirmed by `(was nil)`.
- 21:52:06 `device=10 cmd=3007 value=1` (`SAU-H-OFF` press) -- **before any take command**, and
  with no matching release anywhere nearby.
- 21:52:08-10 a complete `device=10 cmd=3005/3001/3009` press+release sequence -- exactly
  `controls-to-player.md`'s row set (H-ON, K-ON, T-ON) -- also before any take command.
- 21:52:19 `flight cmd kind=take seq=51 ... t=12.415` -- the player's real voice take. **Zero**
  `device=10` commands follow it.
- 21:56:56-57:03 (~290 s later) `device=10 cmd=3007 value=0` (the long-missing H-OFF release),
  then `3003`/`3011`/`3015` press+release, **twice in a row** -- `controls-to-petrovich.md`'s full
  row set, completing once and then restarting from row 1.

### Hypothesis

**Two unrelated-looking symptoms have one cause: the aircraft-layer collector serves one stale
cross-mission sample of `GET /flight_desired/latest` immediately after a mission (re)start,** and
`body.py`'s SAU mode-authority edge detection (`controls_to_player_edge`/
`controls_to_petrovich_edge`, `plans/flight-lift-vector/explore-notes.md` "SAU in mode 1") has no
guard against it -- unlike every *write* path in the same poll block
(`_apply_flight_requests`/`_apply_ai_pilot_wheel_goal`), which is already held behind
`runner.command_reset_confirmed` for exactly this reason.

Sequence:

1. `_check_for_new_mission` detects the mission (re)start and calls `_reset_mission_state`, which
   resets `crew_console.flight_authority_state` to its default (`fd_mode="off"`) **before** this
   poll's edge-check code runs.
2. The very next read of `GET /flight_desired/latest` (`advance_flight_authority`) is answered by
   the **collector's** cache -- a `FlightDesiredCache` that is a plain "latest of one" object with
   no `clear()`, never invalidated when `Export.lua` reloads. It is still holding the **previous**
   mission's last-known sample (`fd_mode="m1"`, consistent with this project's own established
   pattern that a mission commonly ends mid-flight with Petrovich flying mode 1 -- the first
   sortie-11 debug report already established this for `s6`/`s7`).
3. `prev="off"` (just reset) vs. `new="m1"` (stale, pre-reload) -> `controls_to_petrovich_edge`
   fires for a transition that never happened this mission, writing `SAU-H-OFF`'s press (row 1 of
   `controls-to-petrovich.md`) and starting a run for `EffectorTrigger.CONTROLS_TO_PETROVICH`.
4. A poll or two later, `Export.lua`'s own first genuine export tick finally overwrites the
   collector's cache with the real fresh `fd_mode="off"`. `prev="m1"` (the stale reading just
   adopted) vs. `new="off"` (now genuine) -> `controls_to_player_edge` fires for real, running
   `controls-to-player.md` to completion (the H/K/T-ON sequence observed at 21:52:08-10).
5. The player's **real** take at 21:52:19 calls `fire_trigger(..., CONTROLS_TO_PETROVICH, ...)`.
   Per `fire_trigger`'s own documented D1 semantics ("firing one that is already running marks it
   pending"), `CONTROLS_TO_PETROVICH` is still considered *running* (it is sitting mid-sequence
   from step 3, not finished) -- so the real take is swallowed as a no-op `pending` flag instead of
   starting a fresh, visible run. This is the exact reported symptom: the real take writes
   nothing.
6. The stuck run eventually resumes and drains (independently of this hypothesis's own exactness
   about *why* ~290 s specifically -- the aircraft-layer side of this fix removes the stale sample
   that started the run in the first place, which is the part that matters), and because
   `CONTROLS_TO_PETROVICH` was marked pending by the real take, it restarts from row 1 immediately
   afterward -- explaining the double full sequence seen at 21:56:56-57:03.

**A new lead from the coordinator -- `"watched-args feed unavailable -- collector older than this
body-layer?"` firing on every mission restart -- does not explain this symptom and is ruled out.**
`readback_args` (fed by `GET /watched_args/latest`) is used only by
`refresh_cockpit_switch_readback`/`sight_effector`'s continuous polled-arg readback
(`REQUIRED_POLLED_ARGS`/`polled.toml`, sight-related args 886/898/960); `body-layer/CLAUDE.md`'s
own module-map entry for `effector_engine.py` is explicit that "the engine's own one-shot reads
(`advance_effectors` -> `client.read_args`) are no longer sourced from here at all." The warning
message itself only gates a repeated *log line* (`runner.watched_args_unavailable_warned`), never
a functional path -- `readback_args` is recomputed fresh every poll regardless of whether the
warning fired. It is expected to fire once per mission restart (the new `watch_id` has not been
re-confirmed yet) and carries no connection to the SAU effector sequences or to
`flight_desired`/`flight_control`/`ai_pilot_wheel`. The `BL-B124` light-level and 30 s
mission-start-fallback lines are likewise unrelated: they gate ambient light and the
`MISSION_START`/`MISSION_START_IN_AIR` triggers, a different sequence-file pair
(`mission-start.md`/`mission-start-in-air.md`) with no SAU rows (confirmed: `grep -l "SAU-H"` over
`config/sequences/mi-24p/*.md` matches only the generated `switch-reference.md`).

### Evidence

- `aircraft-layer/src/collector/cache.py`: `FlightDesiredCache`/`FlightControlCache`/
  `AiPilotWheelCache` are plain "latest of one" objects with **no `clear()`** -- confirmed by
  reading all three class bodies. Contrast with `WatchedArgsCache`, which the module docstring
  (pre-fix) explicitly called out as "plus a `clear()` no other cache here needs."
- `aircraft-layer/src/collector/server.py`, `_handle_line`'s `"export_version" in data` branch
  (the signal Export.lua sends once per connect/reload): pre-fix, it called
  `self._watched_args_cache.clear()` and **nothing else** -- confirmed by reading the branch in
  full before editing it.
- `body-layer/src/belief/flight_authority.py`: `advance_flight_authority`'s own docstring --
  "A missing sample (nothing received yet) leaves `state` unchanged" -- is the existing, already-
  relied-on convention that makes `clear()` (making the next read return `None`) the *correct* fix
  rather than a new code path: every consumer of these three feeds already does the right thing
  with "nothing yet."
- `body-layer/src/body.py` lines ~6112-6161: `previous_flight_authority` is captured, then
  `advance_flight_authority` runs unconditionally ("refreshed every poll regardless of the reset
  gate," per the existing comment), then `controls_to_player_edge`/`controls_to_petrovich_edge`
  fire `EffectorTrigger.CONTROLS_TO_PLAYER`/`CONTROLS_TO_PETROVICH` with **no**
  `runner.command_reset_confirmed` gate -- unlike `_apply_flight_requests`
  (`if runner.command_reset_confirmed:`) and `_apply_ai_pilot_wheel_goal` (same gate) a few dozen
  lines below in the same poll block.
- `body-layer/src/belief/effector_engine.py`, `fire_trigger`'s own docstring: "Starts `trigger`
  running this poll if it is idle ...; marks it `pending` if it is already running (D1)" --
  confirms step 5's mechanism for why the real take produced zero writes once `CONTROLS_TO_PETROVICH`
  was already occupied by the spurious run.
- `aircraft-layer/config/.../switch-reference.md` device 10 table: confirmed the cmd->channel
  mapping used throughout (3007=H-OFF, 3005=H-ON, 3003=K-OFF, 3001=K-ON, 3011=T-OFF, 3009=T-ON,
  3015=B-OFF) against `controls-to-petrovich.md`/`controls-to-player.md`'s own row effectors.

### Fix Applied

`aircraft-layer/src/collector/cache.py` and `aircraft-layer/src/collector/server.py`: gave
`AiPilotWheelCache`, `FlightControlCache`, and `FlightDesiredCache` the same `clear()` method
`WatchedArgsCache` already has, and called all three from the `export_version` branch in
`_handle_line` alongside the existing `watched_args_cache.clear()` call. This is the smallest
change that removes the actual defect (a cache silently surviving across a mission boundary) at
its source, for every consumer of these three feeds, rather than adding a second, body-layer-side
guard on top of a cache that should simply not be stale in the first place -- and it follows this
exact codebase's own precedent to the letter (`WatchedArgsCache.clear()` was added for the
identical reason, `plans/effector-sequences/plan.md` Stage 4). No change to `body-layer/` was
needed: once the collector never serves a pre-restart sample as `/latest`, `advance_flight_
authority`'s own "missing sample leaves state unchanged" convention does the rest, and the mode-
authority mirror only ever sees the freshly-reset default until Export.lua's own genuine first
sample arrives.

Module/class/branch docstrings were updated in the same commit to state the new invariant and
point at this report, so a future reader does not reintroduce a fourth uncleared "latest of one"
cache for the same reason `WatchedArgsCache` already explains it once.

### Verification

- New tests (RED confirmed against the pre-fix code via `git stash` of `cache.py`/`server.py`
  alone, then restored):
  - `aircraft-layer/tests/test_flight_desired_api.py::TestFlightDesiredCache::
    test_clear_drops_the_latest_sample` and `::TestCollectorRouting::
    test_export_version_line_clears_the_cache`.
  - `aircraft-layer/tests/test_flight_control_api.py::TestCollectorRouting::
    test_export_version_line_clears_the_cache`.
  - `aircraft-layer/tests/test_ai_pilot_wheel_api.py::TestCollectorRouting::
    test_export_version_line_clears_the_cache`.
  All three mirror `test_watched_args.py::TestCollectorRouting::
  test_export_version_line_clears_the_cache` exactly. Confirmed RED: with `cache.py`/`server.py`
  stashed back to their pre-fix state, all three failed with the stale sample still present
  (`AssertionError: ... is None` against a live `FlightDesiredState`/`FlightControlState`/
  `AiPilotWheelState`); restored and reran, all three pass.
- `cd aircraft-layer && /Users/sg/Code/DCS-petrobrain/aircraft-layer/.venv/bin/ruff format --check
  src tests`: clean, 90 files.
- `.../ruff check src tests`: clean.
- `.../mypy src`: clean, 29 source files.
- `.../python -m pytest tests -q`: **1432 passed**, no regressions (the no-`.venv`-in-worktree
  situation meant using the main checkout's `aircraft-layer/.venv` per this role's own
  instructions).
- No live-DCS acceptance of this specific fix was run (no access to a live sortie from this
  session) -- the fix removes a cross-process caching defect confirmed by direct code reading
  (absence of `clear()`, the `export_version` branch's own pre-fix contents) and is covered by a
  RED/GREEN regression test mirroring an existing, already-verified-live pattern
  (`WatchedArgsCache`'s own identical fix). A re-fly to confirm the live symptom is gone is
  recommended but not performed here. No change was made to `body-layer/` or to any Lua file.
