---
name: flight-control-floor-compare-after-cap-decoupling
description: flight_control.lua -- a lower-bound ("floor") branch that triggers on capped-vs-capped comparison turns into a pull-down the moment the two sides stop sharing one cap (U31 decoupling, sortie 12 loss of control); also 1/(g+a_u_d) amplifies both tilt feed-forwards
metadata:
  type: project
---

In `law_update`, the protective terrain branch triggers on
`clamp((w_floor - w_ref)/dt, ±alt_accel_cap) > a_ref_final` and then installs the UNCAPPED demand
toward `w_floor`. Over ordinary ground `w_floor` is hugely negative (-200 m/s seen), so the
capped side is `-alt_accel_cap`. That was harmless only while the routine shaper's own clamp was
the same number. U31 (2026-11-30) gave the routine shaper `alt_accel_cap_routine` (up to 2.0) and
left the trigger on 1.0, so every descent demand above 150 km/h fired the branch and drove
`w_ref` down at 5 m/s2 to -12 m/s (`plans/flight-lift-vector/debug-2026-11-30-s12.md`).

**Why:** a plan-check resolution said "decouple the caps so protection fires no later". Nobody
re-read the comparisons that had silently relied on the two sides being equal.

**How to apply:**
- When a constant shared by a trigger and by the thing it is compared against gets split in two,
  grep every comparison that reads either half. A floor/ceiling branch must be written so it can
  only move the demand in its own direction (`max` for a floor), never relying on equal caps.
- Signature in a trace when `terrain_binding` is not logged: `h_ref` snaps to measured, `vff_gate`
  false, `w_ref` pinned at exactly `protective_w_cap_mps` (12.000), `terrain_return` true on
  release, while `floor_binding`/`terrain_routine`/`pedal_binding` are all false.
- A large negative `a_u_d` from ANY source multiplies `theta_ff` and `phi_ff` by
  `g/(g + a_u_d)`; `phi_d` has no clamp. Check `a_u_d` first when pitch and bank targets jump
  together.
- Related: [[flight-control-rate-vs-value-bias]], [[terrain-routine-overrides-braking]].
