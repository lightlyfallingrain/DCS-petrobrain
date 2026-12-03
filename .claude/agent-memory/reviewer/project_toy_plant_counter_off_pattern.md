---
name: toy_plant_counter_off_pattern
description: aircraft-layer's law-level tests switch a new mechanism off (not the mechanism's own bound) when the toy plant lacks the real-world coupling that mechanism exists to counter -- verify by mutation, don't accept on the comment's word alone.
metadata:
  type: project
---

BL-B150 Stage 1 ("the lever is countered with stick, in all flight") disabled its new stick
counter inside several pre-existing vertical-loop tests (`_S12_COUNTER_OFF_LUA`:
`test_power_limited_climb_shares_the_power`, `test_vrs_caps_still_rule_at_low_speed`, two gust
tests, the late-ridge test, the ridge-on-roll-out test via a shared helper) and loosened one bound
(`test_a_break_near_the_floor_over_flat_ground_ends_inside_u52`, 85 m -> 95 m).

**Why this is legitimate here, and how to tell:** `aircraft-layer/tests/test_flight_control_law.py`'s
toy plant (`_S12_PLANT_LUA`) ships with `stick_per_uc = 0.0` by default -- zero direct
collective-to-pitch coupling. A mechanism that adds forward stick *in response to* collective
movement (the point of the counter) has nothing physically correct to counter in that plant: its
own stick output still moves the nose (via `out.pitch`, independent of `stick_per_uc`), so turning
it on in the uncoupled plant only adds an unmotivated disturbance exactly where the vertical tests
measure dip/height. This is a toy-plant artifact, not evidence the mechanism is unsafe.

**How I verified it rather than trusting the test comments:** stripped the `_S12_COUNTER_OFF_LUA`
prefix (or the helper it widens) from each altered test, one at a time, re-ran, and confirmed the
printed figures matched the implementer's claimed numbers to the stated precision (six separate
cases, all exact to 2-3 significant figures). A coupled-plant counterpart test already existed
(`test_the_lag_does_not_ring_the_vertical_loop`, `stick_per_uc = -0.25`) and passed with the
counter at its shipped value -- that's the test that actually answers "does this still work when
there's something real to counter."

**Lesson for future stages of this plan (Stage 2/3 will likely do the same thing again):** when a
test disables a new behaviour-affecting mechanism via a profile override rather than asserting
against it, don't just read the comment claiming "this plant has nothing for it to cancel" --
confirm the plant's own default for the relevant coupling constant (here `stick_per_uc`), and
mutate at least one of the altered tests to reproduce the counter-on failure number. A loosened
bound (the U52 85->95 m case) should be checked the same way: reproduce both the new off-value
figure (within the new bound) and the on-value figure that motivated the move, so the loosening is
tied to a measured number rather than an arbitrary allowance.

See also the same branch's `u_c_lag` lifecycle (`law_lever_follow`), which is unusually
well-covered by direct unit tests (`test_the_lag_neither_makes_up_nor_loses_lever_travel`,
`test_the_rpm_ease_is_neither_delayed_nor_bounded`, `test_blade_stall_stops_a_raise_still_owed`) --
a good model for how to pin down a stateful bookkeeping mechanism's edge cases (rank-1 drop,
no-loss-on-reversal, travel-stop clamp, lag-off bit-exactness) independently of the closed-loop
plant tests.
