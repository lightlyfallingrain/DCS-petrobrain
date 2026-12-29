# BL-21 Mode 1 for the Mi-8: implementation

Stages 2a-2f (axis mapping, trim jolt, RPM floor, per-type limits, SAU-loss handback, no-switch-
hold) are done and unchanged by this round; their own two sortie fixes (seat cross-fade,
first-write trim jolt robustness) are merged. Below: Stage 3's move-and-hold cyclic.

## Move-and-hold cyclic (plan.md point 9)

Delivered: `M.cyclic_goal`/`M.cyclic_hold_step` (`flight_law_one.lua`), Mi-8-only profile values
(`flight_profile.lua`), 15 `ONE_LAW_KEYS` entries plus a widened `perf_slow_accel_mps2` bound
(`debug_api.lua`), the toy's `opts.drift` (still-stick bank drift, `one_law_toy.lua`),
`MAX_TURN_BANK_DEG_BY_TYPE` (body-layer `flight_control.py`, Mi-24P 20 unchanged / Mi-8MT 30),
generated defaults. Settings per the task's own figures: heading gain 0.3/s, lead 1.2 s; roll
band/still/settle 2.0/2.0/3.0 deg-s, big-band x4; speed gain 0.4/s, lead 1.5 s, accel cap 2.4,
nose +-15; pitch band/still/settle 1.5/1.4/2.0; level filter 2.0 s; bank limit 30.

**Points 1-8:** the other goal paths (turn-rate, hover/slow speeds, ground slowing, climb/floor,
breaks, lift-share bank reduction) reach the stick unchanged -- cyclic-hold only replaces the
continuous law's bank/nose solve in forward flight; the `use_hold` gate falls back to it whenever
`inp.lam<1` or the commanded speed goal itself is below `lambda_forward_kmh` (U6: that flies, but
untuned, as before). Prototype-only code (`cyclic_want`, `move_max`, the 1.2 s filter) removed.
Non-finite/missing inputs: unchanged hold/hand-back (gated functions return `nil`, falling back).
Trim-pin/bias interaction: unaffected -- the cyclic plans from `inp.theta`/`phi`, not `base.l`/`s`.
`cyclic_hold` debug switch (default 1 for Mi-8, 0 = prior law); `nx.cyc` resyncs to the true stick
every step, so a switch never jumps it.

**Bench (`test_mi8_bench_lua.py`, 50 tests):** turns (10/30/90 deg x 100/150/200, plus a
0.7/1.0/1.3 response sweep) match the user's own figures (e.g. 30 deg: 7.5/8.0/9.1 s, worst 12.6
s); speed steps (+-20/+-50 km/h), height steps, combined turn+speed, 60 s drift hold (peak bank
1.3-1.4 deg, matching "within 1.4 deg"), a light disturbance, a mid-flight law switch (no stick
jump), real stillness (>=90% of steps unchanged in steady flight). Two continuous-law-only
assertions were replaced, not extended (`test_point1_settle_term...`,
`test_flat_a_r_mismatch...`): both now run with `cyclic_hold=0` since they describe that law's
own bank solve.

**Found, not caused by this work:** a 100->50 or 200->250 km/h step (the slow-flight boundary and
the Mi-8's own 250 km/h ceiling) rings in an undamped, bounded speed oscillation under *either*
law -- confirmed by running the continuous law alone. Point 9's own +40 km/h / ~240 m height-loss
finding is the same family: a sustained large pitch demand outruns the collective's own
altitude-hold response; move-and-hold's own loss (385 m, +40-from-200-style step) was not worse
than the continuous law's (412 m) in the same bench case. Deferred, not fixed, per the task's own
instruction.

**Checks:** aircraft-layer full suite (5 parts): 2512 passed, 6 skipped, 12 xfailed; one
pre-existing, unrelated failure (`test_collector_server_accept_errors`, fixed-port bind, file
untouched) persists in isolation -- an environment condition, not a regression. body-layer full
suite (9 parts): 5248 passed, 4 xfailed; one pre-existing flake under parallel load
(`test_playback_tracker`, passes alone, file untouched). Both subprojects' `ruff`/`mypy`/
generated-defaults checks pass clean.
