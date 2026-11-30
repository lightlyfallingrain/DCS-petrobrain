---
name: flight-control-bounds-vs-designed-overshoot
description: flight_control.lua -- a sane-value clamp placed at the bare limit changes turns that passed (bank target rides 2-9 deg above the bank limit by design); and an open-loop law_update fixture grows a fake pedal_binding
metadata:
  type: feedback
---

When adding a "sane values" clamp to `flight_control.lua`'s law, measure what the passing
behaviour already reaches before picking the bound. Do not clamp at the nominal limit.

**Why:** in the sortie-12 A+B fix pass (2026-12-01) the bank feed-forward was first clamped at
`limits.max_turn_bank_deg` (20). Two pinned "bit-identical" turn tests broke: an ordinary 90 deg
heading change peaks at 22.8 deg, because `r_d = r_ref + k_heading_track * heading_lag` rides on
top of the rate cap. Sortie 6's breaks peaked at a 49.3 deg target against a 40 deg break limit.
The brief said "do not change turns and breaks". The bound that shipped is on `phi_d`, at
limit in force + `phi_i_bound_deg`.

**How to apply:**
- Before choosing a bound, grep the traces (`docs/acceptance/logs-*/`) and the pinned tests for
  the largest value the quantity reaches in manoeuvres the user passed.
- Run the full suite after each bound, not only the new tests. The pins caught it in one run.
- A take fixture with `bank_deg = 45` and no `measured.a_r` seeds `phi_i = 45`, so `phi_d`
  reads 90. Give a banked take its matching `a_r = g * tan(bank)`.
- Open-loop fixtures (`measured.h_m = state.h_ref`, `w_mps = state.w_ref`): the collective has no
  aircraft answering it, wanders to a stop, the collective -> pedal feed-forward drags the pedal
  to its ceiling, and `pedal_binding` then freezes `h_ref` (reference stuck 20 m off the goal).
  Set `measured.collective_enabled = false` and feed `measured.a_u = state.dbg_a_u_d`.
- Related: [[flight-control-floor-compare-after-cap-decoupling]],
  [[symmetric-fix-wider-than-evidence]].
