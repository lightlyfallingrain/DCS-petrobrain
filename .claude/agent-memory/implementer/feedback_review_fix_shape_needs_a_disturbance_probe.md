---
name: feedback-review-fix-shape-needs-a-disturbance-probe
description: BL-16 flight law -- a reviewer's "fix shape" for a protective trigger (floor threshold) passed every existing test yet lost the aircraft in the toy plant; probe a real disturbance (P.extra_w) and a long hold before committing any protective-trigger change
metadata:
  type: feedback
---

A protective-branch fix that only narrows *when* protection fires can pass the whole suite and
still make protection fail at the one job it has. 2026-12-01, review finding 6 ("require a 0.5
m/s established sink before `floor_binding` at/below the floor, and `max` the demand"): the full
aircraft-layer suite was green apart from one digest, but in the S12 toy plant

- as specified, the trigger chattered exactly at 0.5 m/s and a 10-min "altitude 50" hold flew
  into the ground (-280 m);
- with an entry-only hysteresis it held perfectly (0 toggles) **but** a -3 m/s, 5 s sink at the
  goal took him to 27.9 m before recovering (the old law: 46.5 m).

Root cause was a third mechanism the finding never named: while the floor binds, `h_ref` follows
measured but `w_ref` integrates the floor demand untied to the aircraft, then the routine
shaper brakes it on hand-back and the vff follower's drop lands in `u_c_i` (its rise did not:
the gate was closed). A longer floor episode = more wind-up.

**Why:** the existing floor tests are all *entries* into protection (descents, break floors);
none holds at the floor and then disturbs it, so a change to the trigger's at-the-floor case is
untested by construction.

**How to apply:** before committing any change to a protective trigger or a hand-back in
`flight_control.lua`, run three toy-plant probes in scratch: (1) a long hold in the affected
regime counting binding toggles, (2) an `P.extra_w` disturbance of a few m/s for ~5 s at that
point, (3) the same with the branch's previous law (`git show <base>:... > scratch`, point
`law._FLIGHT_CONTROL_LUA` at it). If (2) regresses, stop and report with the table -- the brief
for this repo expects that rather than a tuned threshold. Related: [[off-switch-bit-identity-via-recorded-digest]], [[feedback-scratch-variant-of-the-law-not-the-working-file]].
