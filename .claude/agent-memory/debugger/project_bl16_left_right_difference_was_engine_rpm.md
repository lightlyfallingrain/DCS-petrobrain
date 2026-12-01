---
name: bl16-left-right-difference-was-engine-rpm
description: BL-16 mode 1 -- before blaming turn direction (torque, pedal) for a left/right break difference, compare engine RPM and dbg_shortfall_src at each floor_binding onset; a tiny engine-schedule shortfall silently zeroes w_ref through the governor, and a clamp that moves a reference must also move the acceleration fed forward from it.
metadata:
  type: project
---

Sortie 14 (2026-12-01, `plans/flight-lift-vector/debug-2026-12-01-s14.md`): "right break wobbles,
left is calm" had been carried since BL-B146 as a suspected torque/rotor-direction effect, and the
full-law review's N5 inferred a pedal ease. Neither was it. Both breaks had the same three
`floor_binding` episodes. On the left the engines were at 89.7 % (< `spooled_rpm_pct` 93), the
engine schedule trimmed the collective rate, `dbg_shortfall` was 0.005, and the non-routine
governor (`collective_was_capped`) cut a wound-up `w_ref` to 0. On the right the engines were at
93.5 %, no shortfall, and floor protection inherited `w_ref` = +6..9 m/s while sinking 9 m/s.

**Why:** two side routes (engine schedule -> shortfall -> governor) couple an unrelated sensor to
the vertical reference. A direction-based hypothesis fits the symptom and is wrong.

**How to apply:**
- For any left/right or run-to-run difference in a break, tabulate at each bind onset: sink,
  `eng40 * 110`, `shortfall`, `shortfall_src`, `w_ref`, `a_u_d`. Do this before reading pedal terms.
- `eng40`/`rot42` in the trace are raw; percent is x110 ([[rotor-rpm-pct-is-raw-times-110]]).
- A second pattern from the same pass: `w_ref` is clamped in several places in
  `law_altitude_shaper` (braking ceiling, rate band, VRS, governor). Only the rate band also
  rewrites `a_ref_final`. Any clamp that moves the reference without rewriting it leaves
  `a_u_goal_s` (feed-forward) pointing the old way. Compare `d(w_ref)/dt` with `a_u_goal_s` in the
  trace as a first check on any vertical overshoot.
- The sortie-12 toy plant has no engine droop and no bank lift loss. `measured.engine_rpm_pct = 89`
  and `P.extra_w = -6` stand in for them and reproduce the bind flicker.
