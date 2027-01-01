# BL-22 stage 3: implementation, stage 1 (mechanism)

DCS World video game add-on; no real hardware. **Role:** implementer. **Base:** `e5a32c77c`; fix
round for `review.md` on `edb6ae224`.

## Coverage

| ID | State |
|---|---|
| U2 PA off at the take, on at handback | Built |
| U3 torque to the lamp | Line built; values stage 2 |
| U6 one model for three variants | Key map both layers; "no fallback" test covers every `flight_mode1` type |
| U8 | Open. `ap_restore_may_start(cause, t)` is the only condition on the start; never asked for `handback_pa` |
| U1, U4, U5, U7 | Not stage 1 |
| R1 | A goal accepted in "taking" is flown and shown: heading, turn, break, height, speed |
| R2 | Link loss ends "taking" and restores the PA |
| R3 | 0.5 s and 5 frames that advanced, at the take and in flight |
| R4 | A take ends 0.25 s after its request's `until` at the latest; a body-layer test pins 1.5 + 0.25 + 1.2 under 3.0. No body-layer constant changed |
| Stuck PA | Hand-back `handback_pa` after R3's wait, existing urgent line; PA on at once, watched 3 s |

Optional review gaps: all tested.

## Type lookups

- By key (`SA342`): Lua profile, config directory, `aircraft.toml`, known types, five `*_BY_TYPE`
  tables, rule option `aircraft` (a rule names `SA342`).
- DCS's own name: mid-mission type change, delayed triggers, cockpit masks (Gazelle unmasked),
  `wingman.lua` radio default, `wingbrain.py` sight types, `schema/radio.py`.

## Decisions

- A take arriving near its deadline gets less than 0.5 s, at least 0.25 s.
- `reset(epoch)` restores; a mission stop does not. An unpark with the PA on is refused.
- **Mi-24P, Mi-8:** R1 and R2 also act there, only while a control is unreadable at the take;
  otherwise their take lasts one frame.

## Checks

- **Identity** (`lua_recorder.py`) against the base: 1119 shared tests, 1,243,464 writes, 1,396,058
  law outputs, 4,967,631 reads, **0 differing**.
- Flight control set (`test_flight_*`, `test_mi8_bench_lua`, `test_debug_api_lua`): 1317 passed.
  body-layer: affected files only. ruff, mypy, `luac5.1 -p`: clean.
- aircraft-layer full, run before the rule changed: 2825 passed. **Full suites are outstanding
  by user decision** until the flight model is finished.
- 23 deliberate faults, each caught. No expected value changed.

## Limits

- PA write, argument 31's delay and the restore are unflown. A switch slower than 0.5 s refuses
  every take with PA on, and hands back at a press in flight: measure it on the ground first.
- 180 of 200 locals in `flight_control.lua`.

## For stage 2

- Fields under `mode1_axes`: `engine_rpm_args.left`, `rotor_rpm_table`, `engine_rpm_table`,
  `torque_arg`, `torque_table`, `torque_lamp_arg` (tables: `{argument, percent}`, rising);
  `ap_master = { device, command, argument }`.
- `type` is `"SA342"` in `sa342.lua` and `aircraft.toml`. All of `tq_zero_pct`, `k_tq`,
  `tq_lamp_hold_s`, `tq_lamp_rate` are needed: a missing one switches the line or lamp off silently.
- `replay_one_law.py` must feed `tq_hat` and `tq_lit` to the law, or every replay allows no raise.
