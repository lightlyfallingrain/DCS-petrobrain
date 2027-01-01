# BL-22 stage 3: implementation, stage 1 (mechanism)

DCS World video game add-on; no real hardware. **Role:** implementer.
**Base:** `e5a32c77c`. **Commits:** `e7eb29d0e`, `00550633a`, `055372032`, `e0ac0daaf` (points 1 to 4).

## Coverage

| ID | State |
|---|---|
| U2 PA off at the take, on at handback | Built; silent in flight |
| U3 torque to the lamp | Line built; values stage 2 |
| U6 one model for three variants | Key map both layers; "no fallback" test covers every `flight_mode1` type |
| U1, U4, U5, U7 | Not stage 1 |
| U8 | Open. `ap_restore_may_start(cause, t)` is the only start decision, always yes; 3 s count from the first write |

## Type lookups found

- Now by key (`SA342`): Lua profile file and `type` check, `PROFILES`, config directory, `aircraft.toml`
  type check, known types, five `*_BY_TYPE` tables, rule option `aircraft` (`rules/engine.py` `serves`).
- A rule names `SA342`; `SA342M` there is a load error.
- Left on DCS's own name: mid-mission type change, delayed triggers,
  cockpit masks (Gazelle unmasked), `wingman.lua` radio default, `wingbrain.py` sight types,
  `schema/radio.py`.

## Decisions within the plan

- **PA on in flight:** he writes no axis until it reads off; the law pauses, ownship and SAU-lamp
  checks continue. A PA stuck on therefore keeps the take with nobody steering: no bank hand-back then.
- A new take before a restore shows inherits the restore. `reset(epoch)` restores; a mission stop does not.
- An unpark with the PA on is refused: it takes in one frame.
- A torque needle over 0.01 below its dial's zero mark reads as missing, not as 0 %.
- Trace, only with the fields: `tq tq_lamp tq_hat tq_lit ol_line_tq ap_master`.
- The debug-key test sets the two torque keys apart (no profile has them yet); its 44 stands.

## Identity

`lua_recorder.py` (here; usage in its header) logs every axis write, law output and cockpit read per test. Base against `00550633a`, `055372032`, `e0ac0daaf`, for
`test_flight_*`, `test_mi8_bench_lua`, `test_debug_api_lua`: 1119 shared tests, 1,243,464 writes,
1,396,058 law outputs, 4,967,631 reads, **0 differing**. A 1e-13 wobble change is caught. `e7eb29d0e` changes no flight code path.

## Checks

- aircraft-layer full: 2798 passed, 6 skipped, 12 xfailed (one test added after, passes).
- body-layer full: 5440 passed, 1 skipped, 4 xfailed.
- ruff, mypy, `luac5.1 -p`, generated defaults: clean.

## Limits

- PA write, argument 31's delay and the restore are unflown; the mock follows in 0.05 s.
- With the gauge reading 10 % low, the lamp alone cycles the collective about every 1.5 s.

## For stage 2

- Profile fields, all under `mode1_axes`: `engine_rpm_args.left`, `rotor_rpm_table`, `engine_rpm_table`,
  `torque_arg`, `torque_table`, `torque_lamp_arg` (tables: `{argument, percent}`, rising);
  `ap_master = { device, command, argument }`.
- `type` is `"SA342"` in `sa342.lua` and `aircraft.toml`. All four of `tq_zero_pct`, `k_tq`,
  `tq_lamp_hold_s`, `tq_lamp_rate` are needed: missing ones switch the line or lamp off silently.
- `replay_one_law.py` must feed `tq_hat` and `tq_lit` to the law, or every replay allows no raise.
