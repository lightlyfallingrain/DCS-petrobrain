# BL-21 Mode 1 for the Mi-8: implementation

Stages 1-3 are done, unchanged. Below: Stage 3's review (plan.md points 9-10), then its
correction on new flight evidence.

## Continuous law only (point 9)

Removed: `M.cyclic_goal`/`M.cyclic_hold_step` (`flight_law_one.lua`), the `use_hold` branches,
the Mi-8's `cyc_*`/`band_*`/`still_*`/`settle_*`/`cyclic_big_band_mult` profile keys, their 15
`ONE_LAW_KEYS` entries and 8 trace fields. Kept: the take-time trim fit, write-bias handling,
the slip-ball sign, the Mi-8's own speed/acceleration values.

Equivalence: every removed branch was reachable only through the removed keys, so code at
`158027108` with `one_law.cyclic_hold=0` is bit-identical -- confirmed by diffing output
bit-for-bit on a mid-flight retrim and the 30/90 deg turn bench cases. No Mi-24P value changed.

Turn bank lowered 30 -> 22 (`MAX_TURN_BANK_DEG_BY_TYPE`, regenerated `defaults.toml`).

## Take guard and mid-flight mismatch (point 10, corrected after a second review)

Second review: `write_bias_fast_plausible_bound` (0.3) assumed real trims stay <=0.27; a real
0.46 roll trim (first mission) would have been wrongly handed back, while the bad take (0.80
pitch/0.48 roll) must still hand back -- magnitude alone cannot separate them. `fast_write_bias`
now returns `trustworthy`: two-point bounds its fit by `write_bias_bound` (0.5); give-up
cross-checks a write-once first sample (`xf`/`tf`, never overwritten) against the latest through
the same model (`FAST_BIAS_GIVE_UP_AGREE_TOL=0.08`) -- the old check used a *sliding* anchor
already matched to the latest sample by give-up, passing trivially. `command_for` hands back
when untrustworthy -- the bad take now hands back inside the hold window (nose 4.4, bank 3.6
deg), not 3 s/26 deg later. Did not redesign the fit: a rate-limited stick needs the true,
unmeasured rate limit to correct; guarding is simpler.

A real mid-flight trim snap (the reset key, ~0.33 roll/~0.3 s) is real, not synthetic -- a
synthetic -0.272 step once ran the bank to ~96 deg unguarded, now fixed, not merely reported.
New `fast_write_bias_mismatch` runs every unpinned frame against
`FAST_BIAS_MISMATCH_BOUND=0.25` -- above every normal-flight residual replayed off-tree (worst:
0.124 pitch, 0.171 roll), below every problem step. Steps of +-0.15/+-0.27/+-0.33/+-0.46, both
axes, level/banked: 0.27+ hands back fast, attitude barely moves; 0.15 flies through or drifts
into an unrelated guard -- bounded, never a runaway.

New tests: `TestFastWriteBiasTrim` (0/+-0.1/+-0.27/+-0.46 pass);
`test_flight_control_mi8_write_bias_closed_loop_lua.py` (0.80/0.48 hands back, nose/bank
reported); `test_flight_control_mi8_trim_reset_lua.py` (step table). Unreachable on the Mi-24P.

## Bench rewrite (`test_mi8_bench_lua.py`)

Replaced move-and-hold-tied cases with bounds measured against the acceptance document: 30/90
deg turns, a roll-response-fit case, ±50 km/h, a drift hold and a light disturbance, with and
without real trim -- all match. One disagreement, accepted not tuned: the 50 m descent
overshoots ~1.6 m vs the flown 0.4 m. Deleted `test_flight_control_mi8_cyclic_stillness_lua.py`
("still stick" no longer applies); replaced with `test_flight_control_mi8_write_bias_closed_
loop_lua.py` (shared plant, one trim-convergence test -- since extended, see point 10).

## Checks

Stage 3 review, first pass: `ruff`/`mypy src` clean; full suite green. body-layer: full suite
green; `ruff`/`mypy src` clean; `generate_defaults.py --write` clean.

Second review: `ruff`/`mypy src` clean on touched files. `test_flight_law_one_lua.py` split into
10 parallel chunks (no xdist here) -- all green; rest of aircraft-layer -- 1967 passed, 6
skipped, one pre-existing flake (`test_mission_start_receiver.py`, untouched, passes alone).
body-layer untouched, not run.
