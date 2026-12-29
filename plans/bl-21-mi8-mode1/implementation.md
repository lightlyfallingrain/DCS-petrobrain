# BL-21 Mode 1 for the Mi-8: implementation (stages 2a-2f, corrected)

Stage 3 (`flight_mode1` in either equipment list) is **not done** -- out of scope here, by design.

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
