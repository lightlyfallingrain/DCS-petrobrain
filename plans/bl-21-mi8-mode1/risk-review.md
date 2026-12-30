# BL-21 Mi-8 Mode 1 -- Performance & Security review

Role: Performance & Security. Revision: HEAD `5fba8d43e` with prepared, uncommitted merge of
`origin/main` `31840afd9` (MERGE_HEAD, staged, untouched by this review).

## Verdict: APPROVED (Performance: APPROVED. Security: APPROVED.)

## Performance

- `command_for`: `pairs(seeds)` (1 entry, Mi-24P) became `ipairs({"pitch","roll","pedals",
  "collective"})` -- a table allocated every call, every active frame (~140 Hz), both aircraft.
  Measured (lua5.1, 2M iters): ~93 ns/iter over a hoisted constant, 0.0013% of a 140 Hz frame
  budget (7.14 ms). Negligible.
- Mi-8 adds two extra per-frame cockpit-arg reads (pitch/roll via `fast_write_bias`), alongside
  the pedals read the existing write-bias learner already does. Mi-24P reads are unchanged (`fast_axes` empty).
- `check_sau_loss`/`read_sau_lamp_raw` run every active frame; true no-op for the Mi-24P
  (`SAU_LOSS_ARG == nil` short-circuits before any `GetDevice` call); one extra read/frame for
  the Mi-8. The brightness read in `format_trace_line` is gated behind `FLIGHT_TRACE_ENABLED`.
- `AnyJoystickPTT.is_down()` loops connected joysticks, short-circuiting on the first pressed
  button; linear in device count at 60 Hz.
- No unbounded growth: new per-take state (`fc_write_bias_fast_*`) resets at every take and at
  `on_stop`, same edges as the existing `fc_write_bias`/`fc_pedal_ceiling`.
- Full Lua-backed suite for the touched files (`test_flight_control_lua.py`, the five Mi-8 test
  files, `test_flight_law_one/profile/desired_lua.py`, `test_ai_pilot_wheel_lua.py`,
  `test_debug_api_lua.py`): measured, **1003 passed, 12 xfailed** (3m28s).

## Robustness of control values

- `write_outputs` (logic unchanged) is the single final gate before `LoSetCommand`: a non-finite
  target holds the prior (clamped, finite) value; every write is `law_clamp`'d to `[-1,1]`. All
  new paths funnel through it: a NaN `fast_write_bias` estimate passes `math.abs(x) > bound` as
  false (Lua NaN comparisons are false) and gets committed, but `write_outputs` then catches the
  resulting NaN and holds the prior value; an Infinite estimate is caught directly and triggers
  `handback_trim` instead of a write. The estimator floors its own divisor
  (`FAST_BIAS_FACTOR_FLOOR=0.15`) -- no divide-by-zero. Read-verified only, not live-tested.
- `check_unpark_preconditions`/`check_sau_loss` treat a missing/NaN lamp reading as no evidence
  either way, never a loss or refusal -- matches plan.md point 6.
- Mi-24P identity confirmed structurally (every new mechanism defaults to old behaviour absent a
  profile entry) and by the passing fixture suite.

## Security

- No new listening sockets. The new probe (`Export.probe-mi8-mode1.lua`, manual/throwaway, not
  production) only `sendto`s UDP to `127.0.0.1`.
- `debug_api.lua` changes are two `ONE_LAW_KEYS` bound widenings only; its `ENABLED` gate and
  network-facing code are untouched.
- Paths keyed by aircraft type name (`config/rules/<dir>/aircraft.toml`) go through the
  pre-existing `_TYPE_NAME_RE` identifier whitelist (`aircraft_config.py`, unchanged) before path
  construction -- no traversal.
- `AnyJoystickPTT`: local winmm polling only, no network exposure; skips a device whose button is
  already down at construction; one device failing does not stop the others.
- No personal data, device identifiers, local paths/addresses or secrets found in the diff.

## Not verified

- No live DCS flight by this review (plan.md: four Stage-3 flights flown/accepted; the
  trim-estimate correction is "implemented, unreviewed").
- No in-process DCS profiling; frame-cost figures are Lua micro-benchmarks plus code reading.
- Mi-8 profile constants (`a_p`/`a_r`/limits) not re-derived -- correctness, not this role.

## Next action

None required. Optional: hoist the `command_for` literal.
