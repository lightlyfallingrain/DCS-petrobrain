# BL-21 Mode 1 for the Mi-8: implementation (stages 2a-2f, corrected)

Stage 3 (`flight_mode1` in either equipment list) is **not done** -- out of scope here, by design.

## Stage 3 sortie (2026-12-29): two defects fixed

First Mode 1 flight found two bugs (`docs/acceptance/2026-12-29-sortie-feedback.md`); flying
technique and tuning stay out of scope.

- **Seat/cross-fade:** Mi-8 `seat_args` are byte-identical pilot/operator, so both magnitudes
  were always equal and `update_live_seat_tracking` read it as a permanent cross-fade --
  `active_read_seat()` always `nil`, measured control fell back to the law's last write, write-
  bias learner never ran. Fixed with `SAME_SEAT_ARGS` (`configure`), read only by `update_live_
  seat_tracking`; no-op on the Mi-24P (distinct args). `resolve_capture_values` needed no change
  -- its tie-break fallback already resolves once `fc_last_steady_values` is populated.
  **Decision: Mode 1's flight axes need no player seat** (identical args make it moot);
  `ai_pilot_wheel.player_seat()` stays unused. **Out of scope, found:** the slip-ball read is
  genuinely per-seat but hardcoded to `.pilot`, feeding `beta_rest`/`k_ball_pedal` -- pre-existing,
  shared with the Mi-24P, not a Mi-8 regression.
- **Trim jolt:** DCS adds the player's trim to every write (pitch -0.097, roll -0.272, settling
  first order, k approx 0.69/~0.037 s). The law anchors its output on the *measured* stick
  (`base.l = inp.l`), so waiting for a steady write never engages while the bias is wrong.
  Write pinned at the take's capture (`fc_write_bias_fast_pin`) while the fit runs; bounded by
  `write_bias_fast_hold_max_s` (0.3 s).
  - The fit (`fast_bias_landed`) inverts the exponential settle per sample, from that sample's
    own elapsed time since the take (`tau=0.1 s`, the flight's own `k`) -- correct under uneven
    polling and a skipped argument update alike, neither assumed equally spaced.
  - A real flight's argument flickers by about 1e-4 at rest. A separate, coarser threshold
    (`FAST_BIAS_TRUST_EPS=0.002`) decides "is this a real step", so flicker cannot seed or
    confirm the fit; the finer `FAST_BIAS_DEDUP_EPS=1e-6` only screens true non-updates. Two
    trust-cleared, mutually distinct readings (`x1`, then a second `FAST_BIAS_TRUST_EPS` past
    `x1`) that independently invert to the same landed value (`FAST_BIAS_AGREE_TOL=0.03`)
    resolve the fit; a disagreement promotes the later reading to `x1` and keeps trying, up to
    the hold ceiling, rather than giving up outright. At the ceiling with no clean fit, the last
    reading stands in directly (`hold_max` approx 3x tau, so it is close to landed by
    construction). An offset too small to clear `FAST_BIAS_TRUST_EPS` (under about 0.005) rides
    this same path to a bias near zero, in effect the slow learner's job.

## Stage 3 sortie: tests / checks

`test_flight_control_lua.py`: 2 new classes (seat/cross-fade; trim jolt on the real Mi-8
profile, offsets 0/+-0.05/+-0.1/+-0.27 plus a re-trim) plus `TestFastWriteBiasTrim` rewritten
against a discrete first-order plant (the flight's own evidence), plus a replay test against
the trace's own shape (1e-4 flicker before and during the settle, a repeated reading, one
skipped update, same offsets) confirming the bias within 0.01 of true for the large offsets.
All fail pre-fix, pass after. Full suite (5 parallel groups): 2476 passed, 6 skipped, 12
xfailed, 0 failed. `ruff`/`mypy` green.

Jolt, while the fit is pending (write pinned, so the exposure is the argument's own growing
self-trim, not the write): `departure(n) = offset * (1 - 0.69^n)` for `n` real argument updates
(~37 ms apart) since the take -- at the flown 0.27 roll offset, 150 km/h: `n`=2/3/4 ->
departure 0.14/0.18/0.21. The fit typically resolves at `n=2` (the earliest two mutually
distinct, trust-cleared readings), later only on disagreement or a skip. Carrying that
departure through the bench's own 150-km/h roll gain (269 deg/s^2 full stick, the flat `a_r`
model) as a step held for each update period and integrating gives a rough peak roll rate of
2.2/4.0/6.1 deg/s and peak bank of 0.1/0.3/0.5 deg for `n`=2/3/4 -- an order-of-magnitude
estimate (no SAU attitude-hold response modelled), same shape and ballpark as the flight's own
worse-case estimate (bank under 2 deg). Letting the fit run to the full 0.3 s hold ceiling
unresolved would expose nearly the whole offset (`1-0.69^8` approx 93%).

## Commits (this round)

Seat/cross-fade `4584970af`; trim-jolt handover `def0d6cc5`; the fit-robustness correction
above (flicker/uneven-timing/give-up-ceiling, the replay test, the jolt recalculation) in the
roadmap-tagged commit after this file's own change.

## U-ID coverage

- **U1 (weight):** not weight-validated; today's values are first-cut at the instant-action
  loadout's own implied weight. Stage 4's own scope.
- **U2 (SAU always on):** the law carries no settle mechanism; bench compares it against the
  toy's own stand-in for the measured settle-to-attitude (third flight's `d`,`h` by speed) at
  100/150/200 -- both converge, no hand-back; the settle term moves peak bank 0.28/1.09/1.32 deg.
- **U3/U6 (slow flight untuned but unrefused):** no speed-based refusal; below-100 km/h values
  stay carried. Stage 4.
- **U4 (sink limit):** `handback_vrs_sink_mps=4.5` (a margin before the ~6 m/s runaway onset,
  not at it). A hover descent from 100 km/h (real hover, speed 0) and a tailwind case (high
  ground speed, near-zero airspeed) check sink against the law's full ceiling formula every
  step: worst excess 0.72/0.06 m/s (the ceiling falls as speed bleeds off, faster than the
  shaper's sink follows) -- reported, not hidden behind a bigger allowance. Found and fixed a
  toy-only bug along the way: `T.slow_level` divided by the Mi-8's `alpha_level_table`'s first
  breakpoint (0 km/h) once the air ran backward decelerating, giving nan and a false
  `handback_nose`; Mi-24P (table starts at 50) was unaffected.
- **U5 (rotor >=88%, no collective cap):** `rpm_zero_pct=90`. Both flight RPM curves, a
  hover-climb and a 200-km/h pull-out all demand a real collective (>=0.85, asserted, not just a
  low-power pass) and hold the rotor >=88 % under the real 1 s lag.
- **U7 (SAU loss handback):** fixed -- `sau_lost` was missing from `flight_desired.lua`'s
  `HANDBACK_REASONS`, collapsing to the silent `release`. Added; the take-refusal path was
  confirmed already spoken.

## Deviations / limitations

- **a_r is a flat model**, no roll-side `k_v`. A bench flies the plant on the measured
  per-speed totals (149/269/281 deg/s^2) while the law plans against the flat model: peak bank
  stays within 0.5 deg of the matched case at every speed (closed-loop feedback absorbs the raw
  gain error) -- a first-flight-tolerable finding, not a pass/fail verdict; Stage 4 candidate.
- **Seat args:** one measured position reused for both seats, not bench-verified per seat.
- Every `one_law` cell not called out in the Mi-8's own profile comments (`rho_s_table`,
  `rho_d_table`, `ball_centre`, `k_rpm`, `t_rpm_s`, `eng_ref_pct`, `eng_span_pct`, `f_max`,
  `k_turn_table`, `k_dv_table`, `retreating_blade_stall_margin_kmh`, `b_p`, `b_r`, the
  `beta_rest` rate/tau/ball constants) is carried from the Mi-24P, unmeasured.

## Tests / checks

- `test_mi8_bench_lua.py`: 13 tests (point 1 x3, flat-`a_r` mismatch x3, both RPM curves,
  hover descent, tailwind, hover climb, pull-out, a limits-pin test), all pass, under 3 s. Its
  `MI8_LIMITS` are read from body-layer's generated `config/defaults.toml` (a pinned assertion
  checks today's 250/250/3.0/1.5), not a second hand-typed copy, so the two cannot drift apart.
- `test_flight_profile_lua.py` unchanged; both full `--verify`s green at the revision below.

## Commits

2a `b7a11b3ea`, 2b `97312e683`, 2c `a3e52d466`, 2d `91507d5a4`, 2e `1b531ad96`,
2f `d5404fa0d` (original), corrections: `89b3cea8c`, `acdf47d96`, `ea589e83f`, `be557fc2c`, and
this round's second pass (see the roadmap-tagged commit after it).
