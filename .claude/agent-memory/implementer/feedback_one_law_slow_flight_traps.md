---
name: one-law-slow-flight-traps
description: BL-B154 amendment 14 (one flight law, slow flight and hover; DCS video game add-on) -- a speed change under a shut collective line is shared away unless its forward ask is kept out of the lift share; a bound on the collective's movement does not bound the sink (read the sink it is heading for); floor_need is positive on any sink; a toy tail needs an anti-torque share or the pedal never gets room back with speed
metadata:
  type: feedback
---

Met building plan 1.25 (2026-12-11), each invisible from the plan text and each found only by running the
toy, not by reading:

1. **The lift share eats a speed-up.** `share_lift` gives a speed change in progress first (`slack.f` 1). With the
   collective's line shut, `n_av` equals the load, so a speed-up asked at rest got 0 forward acceleration for
   good. Anything whose point is a speed change under a shut line needs its `a_f` kept out of the share, as D10-3
   does for ground slowing (`keep_f` in `slack_targets`).
2. **Bounding the collective's rate does not bound the sink.** The sink keeps growing for ~1/`lift_per_vs` s after
   a lowering stops: a line scaled to 0 at the sink bound still let the toy reach 2.85 m/s against 2.0. Read the
   sink the collective is heading for, `-w - a_u / lift_per_vs(IAS)` (the law's own fitted function).
3. **`floor_need` is above 0 whenever sinking**, at any height; "the floor asks" means its bound binds
   (`floor_binding`/`terrain_binding`). Using `a_need > 0` fired a trigger at 500 m.
4. **Toy:** a fin that only weathervanes never gives the pedal room back with speed; give it an anti-torque
   share (`relief`) or a speed-up "for control" cannot end the shortage it exists for.
5. Gating a take's own measurement (the sideslip trim) on a new condition changed what the take starts with and
   showed up as a roll step 3 steps later; a take rule the plan does not mention stays as built.

6. (Amendment 15, 2026-12-11) **"One value for every reader" includes `init_at_take`.** The plan listed the
   step's readers of the sideslip at rest; the take's `beta_off`/`slip_p` also read it, and the whole bench stayed
   green with the take on the old value (a 2° steered-heading step at 40 km/h). Grep the take for every field a
   "shared meaning" change touches, and mutate it to see whether anything is watching.
7. A plan's "the plan turns round within 1 s" is bounded by the plan's own jerk at that speed: the release is
   immediate, the turn-round is not. Pick the fixture's rate so the stated time holds, and record the rest.

**Why:** 1 and 2 would have shipped a speed-up that never sped up and a sink bound that was not one, both
passing every unit test of the pure functions.
**How to apply:** for any one-law mechanism that changes a goal or bounds a control, run it closed-loop on the
toy before writing assertions, and record the base-vs-build bench diff
([[feedback-bench-diff-by-recording-lua-driver-outputs]]). Related: [[one-law-toy-and-incremental-law-traps]],
[[one-law-ground-stage-traps]].
