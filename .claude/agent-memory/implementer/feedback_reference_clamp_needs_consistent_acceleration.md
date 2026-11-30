---
name: reference-clamp-needs-consistent-acceleration
description: BL-16 flight law -- clamping w_ref (a reference RATE) without also correcting the shaper's acceleration a_ref_final leaves a_u_goal_s pushing +-2 m/s^2 against a reference held still; any new clamp on w_ref/dv_ref must update the acceleration feed-forward the same step
metadata:
  type: feedback
---

`law_update` feeds the vertical shaper's acceleration (`a_ref_final` -> `a_u_goal_s`) straight
into `a_u_d` as a feed-forward, alongside `w_ref`/`h_ref` feedback. Clamping `next_state.w_ref`
after the shaper (as the sortie-12 routine band does) without touching `a_ref_final` leaves the
feed-forward asking for the full cap while the reference is pinned: in the toy plant a 100 m climb
held `a_u_d` at +2.0 m/s^2 for 6 s with `w_ref` stuck at 8, i.e. it drives the aircraft past the
band it is supposed to respect.

**Fix used:** when the clamp changes `w_ref`, set `a_ref_final = (w_clamped - state.w_ref) / dt`.

**How to apply:** any new clamp on a shaper's reference rate (`w_ref`, `dv_ref`) -- check whether
the same step's acceleration term is consumed downstream as a feed-forward, and keep the two
consistent. Pre-existing clamps (the braking ceiling, the VRS cap, the protective w cap) have the
same shape and were left alone in that batch; flag rather than fix them unless asked. The speed
channel has the mirror issue: the sortie-12 nose-up jerk limits `a_f_goal_s` but not `dv_ref`, so
the speed-error term makes up the difference and the nose target still peaks high (finding 4 of
that plan names the rule: scale both).

Related: [[bl16-shaper-vs-plant-overshoot]].
