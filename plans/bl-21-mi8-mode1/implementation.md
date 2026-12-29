# BL-21 Mode 1 for the Mi-8: implementation

Stages 2a-2f (axis mapping, trim jolt, RPM floor, per-type limits, SAU-loss handback, no-switch-
hold) are done, merged, unchanged. Below: Stage 3's move-and-hold cyclic.

## Move-and-hold cyclic (plan.md point 9)

Delivered: `M.cyclic_goal`/`M.cyclic_hold_step` (`flight_law_one.lua`), Mi-8-only profile,
`MAX_TURN_BANK_DEG_BY_TYPE` (Mi-24P 20 / Mi-8MT 30), generated defaults; falls back to the
continuous law below `lambda_forward_kmh` (U6, untuned). Bench (`test_mi8_bench_lua.py`, 62
tests, matches the user's own figures) covers the LAW's own decision-stillness -- not the real
written stick (fix 4).

## Independent review, four fixes

1. **`M.solve` pinning**: a pinned control (`lo[u]==hi[u]`) is now fixed before the first
solve pass, not left for a later bound check -- no longer misleads a same-pass collective bound
to the wrong end of its window (3 new tests).

2. **Speed ceiling above the stall line**: a goal at/above the 230 km/h stall line rang the
speed loop into an undamped, never-settling drift under either law. Mi-8MT `max_ias_kmh_by_type`
is now 220 km/h (generated defaults), 10 km/h clear; bench covers 200/210/220/"240 clamped" and a
235 km/h take recovering without a lasting descent -- supersedes the prior 385 m vs 412 m
framing (that goal is now unreachable).

3. **`FLIGHT_WOBBLE`** (+-0.001/frame): kept, not changed. Justified only by analogy to
`sight.lua`'s `SERVO_WOBBLE`, probe-confirmed (run 11) for the 9K113 servo specifically; no
equivalent probe exists for the cyclic axis, and shrinking it risks DCS silently dropping
`LoSetCommand` there. Proposed, not done: a cyclic-axis run-11 analogue.

4. **Write-bias stillness** (outranks 2-3): `command_for` applied the learner's per-frame
nudges to every write, so the stick never held still and the lag fed it a false,
self-amplifying offset. Pitch/roll now commit the bias only when the law's raw output moves or
the learnt bias has drifted enough to be its own movement (a); trust a reading only once write
AND argument have held steady, so a bare cockpit learns no false offset while a real re-trim is
still found (b); `cyclic_hold`'s `base.s`/`base.l` use the law's held command, not the lagging
argument (c). Mi-24P unchanged bit-for-bit.
New `test_flight_control_mi8_cyclic_stillness_lua.py` (14 cases, full output stage): steady
flight bit-still (no trim); a turn/disturbance drop from the review's 65-66 moves/60 s and a
non-decaying wander to 4-15 moves settling by 51-81 s, bank within 1.5 deg 40 s in; a bare
cockpit's learnt bias stays within 0.015 of 0 (review found a false -0.03); a real and a
mid-flight re-trim are both found within 0.015 (numbers: session report). Point (d) ("~2
corrections then still"): the review's own plant never updated the argument it read
back, overstating the oscillation as production rather than harness; corrected, a small bounded
roll ripple remains, not escalating -- a gain/lead sweep and an earlier-relearn gate were tried,
found non-robust/regression-causing, reverted; reported, not tuned further.

**Checks:** aircraft-layer: 2537 passed, 6 skipped, 12 xfailed, 2 failed -- both pre-existing
and unrelated, confirmed by isolated rerun: `test_collector_server_accept_errors`'s fixed-port
bind conflict and `test_mission_start_receiver`'s UDP-timing race (3/4 standalone passes).
body-layer: 5249 passed, 4 xfailed, no failures. Both: `ruff`/`mypy src` clean, no defaults
drift.
