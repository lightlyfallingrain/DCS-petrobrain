# BL-21 Mode 1 for the Mi-8: implementation

Stages 1-3 (through the move-and-hold cyclic) are done, unchanged. Below: Stage 3's review,
after four 2026-12-30 debug flights (plan.md points 9-10).

## Continuous law only (point 9)

Removed: `M.cyclic_goal`/`M.cyclic_hold_step` (`flight_law_one.lua`), the `use_hold` branches in
`M.update`, the Mi-8's `cyc_*`/`band_*`/`still_*`/`settle_*`/`cyclic_big_band_mult` profile keys,
their 15 `ONE_LAW_KEYS` entries and 8 trace fields. `M.solve`'s pin-fix comment now cites the
collective's own travel-stop clamp as the only remaining pinner. Kept: the take-time trim fit,
write-bias handling, the slip-ball sign, the Mi-8's own speed/acceleration values.

Equivalence: every removed branch was reachable only through the removed keys, so code at
`158027108` with `one_law.cyclic_hold=0` is bit-identical -- confirmed by reverting the 4
production files to that commit and diffing output bit-for-bit on a mid-flight retrim and the
30/90 deg turn bench cases. No Mi-24P file's values changed.

Turn bank lowered 30 -> 22 (`MAX_TURN_BANK_DEG_BY_TYPE`, bench pin and regenerated
`defaults.toml`).

## Take guard (point 10)

`command_for` (`flight_control.lua`) hands back (`handback_trim`, added to
`flight_desired.lua`'s `HANDBACK_REASONS`) the frame a pinned fast axis's write-bias fit resolves
past `write_bias_fast_plausible_bound` (0.3, new Mi-8 profile key); the value is never committed
and the pin never unlocks, so the write that frame (and every one since the take) is still
exactly the take-time capture: jolt-free by construction, proven by a test measuring the write's
own total drift before hand-back (<=0.002) under a rate-limited stick reproducing the third
mission's defect (same mechanism as the real -0.356). Unreachable on the Mi-24P (no
`write_bias_fast_axes`).

New tests (`test_flight_control_lua.py`): plausible real trims on both axes (0, ±0.1, ±0.27)
never trip the guard; a large re-trim after the pin releases never trips it (guard lives only
inside `pinned`); the rate-limited-stick case hands back before it commits (checked to fail
without the fix via source-patching).

**Finding, reported not fixed:** under the continuous law, an unrealistic instantaneous
mid-flight retrim (-0.272 roll, synthetic) runs away to ~96 deg bank while the bias learner
stays frozen near zero -- pre-existing (bit-identical to `158027108` with `cyclic_hold=0` on the
same case), not a regression; move-and-hold recovered the same case. Out of scope per the brief
("report it, don't tune the law").

## Bench rewrite (`test_mi8_bench_lua.py`)

Replaced move-and-hold-tied cases (`make_tracker`, stick-move counts) with bounds measured
against the acceptance document: 30/90 deg turns at 100/150/200 km/h (peak bank <=25 deg, ~8 s
settle, <2 deg overshoot -- matches); a roll-response-fit case wiring `p'=1633*stick-49.7*p-
15.4*bank` into the toy (bank_max=24.3 deg, past=0.29 deg -- matches); ±50 km/h, a drift hold
and a light disturbance, with and without real trim. One disagreement reported, not tuned: the
50 m descent overshoots ~1.6 m vs the flown 0.4 m (climb matches within noise). Deleted
`test_flight_control_mi8_cyclic_stillness_lua.py` (its "still stick between discrete
corrections" premise no longer applies); replaced with
`test_flight_control_mi8_write_bias_closed_loop_lua.py`, keeping the shared plant
(`test_flight_control_mi8_slip_lua.py`'s import) and one trim-convergence test.

## Checks

aircraft-layer: `ruff`/`mypy src` clean; full suite green (four `ol_*`-trace-offset tests,
broken only by the removed fields' shift, fixed -- not behaviour regressions). body-layer: full
suite green; `ruff`/`mypy src` clean; `generate_defaults.py --write` clean (only the Mi-8
turn-bank value+comment changed).
