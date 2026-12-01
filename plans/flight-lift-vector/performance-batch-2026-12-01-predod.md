### Performance Review

Video game add-on context: Petrobrain is a hobby add-on for the DCS World flight-simulation video
game (Mi-24P/Petrovich); nothing reviewed here touches real hardware.

Batch reviewed: `19c8b7a7..ae7272d2` (aircraft-layer + body-layer only) — sortie-12 safety fixes,
the mode-1 full-law review and its fix round, U42–U44, the BL-B147 `law_update` split, the s12
design batch (items 1–7), the s14 diagnosis/fix round (fixes 1, 2, 3a/3b), U46/U47, the s14 design
pass (`law_terrain_rise_rate`/`w_tf`, a 4 s look-ahead over the bounded terrain grid every law
step), BL-B148/B149/B150/B151 roadmap entries, and the Q-b finite-read fix on
`read_estimator_raw`. Hot path unchanged from prior passes: `flight_control.lua`'s `run_flight_control`
(every DCS frame, ~140 Hz) and `law_update` (gated to `law_hz` ≈ 30 Hz), inside DCS's Export
environment — "no hard real-time budget in this phase" (root `CLAUDE.md`; that constraint starts
once Petrobrain Runtime work begins). Prior passes and their baselines: `performance-batch-
2026-11-30-flp.md` (format/local-count baseline; left a NOW escalation open) and
`performance-bl16-full.md` (cumulative Export.lua cost measurement, ~130 µs/s, not a risk).

### Findings

#### `law_update` local-count ceiling — the prior NOW escalation, now resolved by BL-B147's split

- **Location:** `law_update` (`flight_control.lua:2894-4055`), Lua 5.1's 200-local-per-function
  compile-time ceiling.
- **Check:** the prior pass (2026-11-30-flp) measured `law_update` at 171-176/200 (85.5-88%) and
  flagged it **NOW** — "split is due before the next addition, not merely worth monitoring" —
  recommending exactly the extraction `law_terrain_w_floor`/`law_turn_rate_at_bank` already used.
  `0e16dcb4`/`bf59e456` ("BL-B147: split `law_update` into four helpers") did that extraction
  before this batch's s12/s14 design passes landed on top. Measured here with `luac5.1 -p -l`
  (real Lua 5.1 bytecode disassembly, not a source grep — the compiler's own local-slot count, so
  this is not an estimate):
  - `law_update`: 5 params + 145 locals = **150/200 (75%)**.
  - `law_altitude_shaper` (absorbed most of the s12/s14 altitude logic, including the new
    `law_terrain_rise_rate`/`w_tf` call): 13 params + 73 locals = **86/200 (43%)**.
  - `law_speed_shaper`: 14 params + 24 locals = 38/200 (19%).
  - Main chunk (module-level locals, `GETGLOBAL`/upvalue table): 0 params + 169 locals =
    **169/200 (84.5%)**, matching the Q-b commit's own stated count exactly (independently
    verified, not just trusted from the commit message).
  - `luac5.1 -p flight_control.lua` compiles clean — confirms no function in the file is over the
    ceiling, not only the four checked above.
- **Risk:** the escalation is resolved, not merely improved. `law_update` dropped from 85.5-88% to
  75% even after absorbing the s14 design pass's new terrain-rise-rate term, because that term
  landed in `law_altitude_shaper` (which still has headroom to 43%) rather than back into
  `law_update`. The main chunk's 169/200 (84.5%) is the figure now closest to its own ceiling and
  is flagged as the one to watch (`[[BL-B151]]` already tracks grouping the `fc_*` module locals,
  which is exactly this count) — but it has not grown this batch (same 169 the Q-b commit states)
  and nothing here is near 90%.
- **Action:** MONITOR (downgraded from the prior pass's NOW — the fix is in and verified). Re-check
  `law_update` and the main chunk with the same `luac5.1 -p -l` method after the next BL-16 law
  amendment; if either crosses ~85% again, re-escalate to Architect for a further split (the three
  remaining per-axis shapers already show the extraction pattern works without changing behaviour).

#### `law_terrain_rise_rate` — new 4 s look-ahead, bounded and gated, not a new risk class

- **Location:** `law_terrain_rise_rate` (`flight_control.lua:1455-1490`), called once per
  `law_altitude_shaper` invocation (`flight_control.lua:2084`), itself called once per `law_update`
  step (`law_hz` ≈ 30 Hz).
- **Check:** iterates `measured.terrain`, the same grid `law_terrain_w_floor` already walks,
  bounded at `MAX_TERRAIN_POINTS = 32` on both ends of the pipe — `body-layer/src/belief/
  terrain_ahead.py:93` and `petrobrain-line-of-sight-hook.lua:423`/`1039` (`if n >
  MAX_TERRAIN_POINTS then n = MAX_TERRAIN_POINTS end`) — so this is a ≤32-iteration loop of scalar
  comparisons, no table/closure allocation inside the loop, called once per law step, not once per
  grid point from any outer loop. The grid itself (`measured.terrain`, built in `read_measured`)
  is still gated on the same `law_due` test `run_active_frame`'s own `law_update` call uses
  (confirmed at `flight_control.lua:5981`, `law_due(t, fc_law_last_update_t, flight_profile.ACTIVE)`
  immediately before the projection loop) — the `performance-m3.md`/`performance-bl16-full.md`
  fix this review verified before is still in place; the s14 design pass only added a third tuple
  element (`lateral` offset) per point, not a new allocation site or a new frequency.
- **Risk:** none credible. Same cost class as the already-accepted `law_terrain_w_floor` call
  (bounded array walk, gated to ~30 Hz) — this is a second bounded walk of the same already-bounded
  structure, not an additional full-dataset scan.
- **Action:** none.

#### Q-b finite-read guards on `read_estimator_raw` — scalar check swap, same cadence

- **Location:** `read_estimator_raw` (`flight_control.lua:5052-5146`), called from
  `run_flight_control` only when `est_due(fc_est, t, flight_profile_active)` is true.
- **Check:** replaces several `type(v) == "number"` checks with `law_is_finite(v)` (a 4-comparison
  function: `type`, self-equality, two `math.huge` comparisons) across position, heading, pitch,
  bank, angular-rate and vector-velocity reads. `est_due` still gates the whole function to the
  estimator's own ~30 Hz-class cadence (confirmed by the existing comment at
  `flight_control.lua:6210-6216`: an off-due frame "costs only the two comparisons inside
  `est_due`"), not DCS's ~140 Hz frame rate — the function this touches was already off the
  per-frame path before this commit.
- **Risk:** none credible. A few extra scalar comparisons per field, at ~30 Hz, no new allocation.
- **Action:** none.

#### `write_outputs`'s U44 hold-duration counters — fixed-size table, no new allocation

- **Location:** `write_outputs` (`flight_control.lua:4370` onward), `fc_output_hold_s` module
  local.
- **Check:** `fc_output_hold_s` is declared once at module scope (`flight_control.lua:4147`) and
  only ever re-pointed to a fresh `{}` at take/release boundaries (event-driven: `request_take`,
  `request_release`, mode snapshots — confirmed by grepping every `fc_output_hold_s = {}`
  assignment site, all inside take/release/reset handlers, none inside the per-frame loop). The
  per-frame write is `fc_output_hold_s[axis] = (fc_output_hold_s[axis] or 0.0) + dt`, a scalar
  update into an existing 4-key table (`FC_AXES_ENABLED`'s fixed axis set), not a table
  allocation.
- **Risk:** none. Bounded (4 axes, never grows), no per-frame allocation.
- **Action:** none.

#### Trace-line and cache-clear additions — unchanged conclusions from prior passes

- **Check:** the batch's `string.format`/`..` growth is again confined to `format_trace_line`
  (new `w_tf=%s` field) behind the same `FLIGHT_TRACE_ENABLED` gate the last two passes verified
  never runs in normal flight; the new `clear()` methods on `AiPilotWheelCache`/
  `FlightControlCache`/`FlightDesiredCache` (`aircraft-layer/src/collector/cache.py`,
  `server.py`) fire only on an `export_version` line (a new `Export.lua` session, i.e. a mission
  restart) — an event, not a per-poll or per-frame cost.
- **Action:** none.

### Verdict
APPROVED — MONITOR. The one NOW item open after the last pass (`law_update`'s local-count ceiling)
is resolved and independently re-measured with `luac5.1`'s own bytecode disassembly: 150/200
(75%), down from 171-176/200, with every checked function compiling clean and well under the
200-local hard ceiling. Everything new in this batch (the terrain rise-rate look-ahead, the Q-b
finite-read guards, the U44 hold counters, the cache-clear additions) is bounded, gated to its
established cadence, and adds no new per-frame allocation or full-dataset scan. The only item
carried forward to watch is the main chunk's 169/200 (84.5%), unchanged this batch and already
tracked by `[[BL-B151]]`.
