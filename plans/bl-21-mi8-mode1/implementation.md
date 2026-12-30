# BL-21 Mode 1 for the Mi-8: implementation

Stages 1-3 done, unchanged. Below: Stage 3's review (points 9-10), point 10 now a direct trim
estimate.

## Continuous law only (point 9)

Removed: `M.cyclic_goal`/`M.cyclic_hold_step`, the `use_hold` branches, the Mi-8's `cyc_*`/
`band_*`/`still_*`/`settle_*`/`cyclic_big_band_mult` keys, their `ONE_LAW_KEYS` entries and
trace fields. Bit-identical to code at `158027108` with `one_law.cyclic_hold=0` (diffed
bit-for-bit, retrim and 30/90 deg turn bench cases). Turn bank lowered 30 -> 22
(`MAX_TURN_BANK_DEG_BY_TYPE`).

## Take guard: a direct trim estimate (point 10, third correction, implemented unreviewed)

Deleted: the two-point fit, `trustworthy`, the mismatch guard, the release allowance and their
constants/profile keys, `learn_write_bias`'s fast branches -- one continuous estimator replaces
all of it. `fast_write_bias` keeps `samples.lag`, a lag (`FAST_BIAS_TAU_S=0.1s`, both flights'
fit) of `fc_last_command`, seeded at the take from the pin. Since the real argument answers to
the identical `written` history, `lag - measured = trim * (1 - exp(-elapsed/tau))` always,
whatever bias this fed back into `written` earlier -- dividing the (smoothed) gap by that factor
recovers the trim without self-corruption (bench: `test_a_live_committed_bias_does_not_corrupt_
its_own_estimate`). The factor runs `FAST_BIAS_FACTOR_LEAD_S=0.02s` ahead and floors at
`FAST_BIAS_FACTOR_FLOOR=0.15` -- both traces' first reading is already part-settled, so an
underestimated elapsed is not inverted into a wild one. The pin (`write_bias_fast_hold_s=0.3s`,
a fixed hold) holds the write regardless of estimate quality; `command_for` hands back
(`handback_trim`) the first frame the estimate exceeds `write_bias_bound` (0.5) -- the only
condition now -- else commits it: a later re-trim is absorbed, not caught separately.

Verified against both real traces (private, adapted `guard_replay.py`, uncommitted): within 0.05
of settled at release, 0.03 from 1 s on, for every good take but trim-flight 1's roll (-0.461,
largest flown: 0.04-0.065 off at release under take-time uncertainty, 0.006 by 1 s, reported not
hidden); bad take refused within 0.37 s; no good take hands back. A stick rate-limited over a
long, non-trim distance now commits briefly before handing back (0.5 s, jolt up to 0.227 --
accepted for dropping the settle-rate guard; closed-loop bench confirms the excursion stays
bounded). Robustness (synthetic): plant lag 0.07/0.15 s, irregular 5-50 ms frames, a reading
stale 2-8 frames -- all resolve. Tests: `TestFastWriteBiasTrim`, `..._closed_loop_lua.py`,
`..._trim_reset_lua.py` (steps absorbed over 20 s, except one past the bound). Identical output
at `b90c1d883` and HEAD.

## Decisions U1-U7 (plan.md)

U1 weight: mission loadout, no code; 13 t deferred Stage 4. U2 SAU pitch/roll on: existing law.
U3 forward flight first; slow/hover deferred Stage 4. U4 sink by horizontal speed: point 5/VRS,
Stage 2c. U5 RPM floor 88%, no collective cap: point 4, `rpm_zero_pct=90`, Stage 2f. U6 slow
flight/hover, no refusal: deferred Stage 4. U7 SAU loss hands back, callout: point 6, Stage 2d.

## Bench rewrite (`test_mi8_bench_lua.py`)

Bounds against the acceptance document: turns, a roll-response fit, ±50 km/h, ±50 m, a drift
hold, a light disturbance, with/without real trim -- all match except the 50 m descent, accepted
not tuned (overshoots ~1.6 m vs flown 0.4 m).

## Checks

`ruff`/`ruff format`/`mypy` clean. Full suite, 10 parallel chunks: green (2603 passed, 6 skipped,
12 xfailed). body-layer untouched.
