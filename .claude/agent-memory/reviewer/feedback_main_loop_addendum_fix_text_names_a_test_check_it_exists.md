---
name: main_loop_addendum_fix_text_names_a_test_check_it_exists
description: a main-loop plan-check-resolution addendum can name a fix AND its own proof test in one paragraph; the code fix landing does not mean the named test landed too -- grep for it by name, same discipline as the sibling-channel-call-site check
metadata:
  type: feedback
---

BL-16 "Fly it like the pilot" (2026-11-30), reviewed `b0afed44..c882a828`.
`plans/flight-lift-vector/plan.md`'s "Plan-check resolution (main loop, 2026-11-30)" answered
`alignment.md`'s Finding 1 (U31's routine-comfort `alt_accel_cap_fast_mps2` was also moving
`floor_binding`/`terrain_binding`'s own protective trigger thresholds) with two things in one
paragraph: a code-level decoupling (`alt_accel_cap_routine` feeds only the routine shaper/braking
ceiling; the protective triggers keep reading the unscheduled `alt_accel_cap`), AND a named test
("a sustained descent toward the floor at ~250 km/h with U31 active engages `floor_binding` at the
same height as with U31 off").

The code fix landed correctly (confirmed by reading the four call sites directly:
`flight_control.lua` L1334-1360, L1711, L1788, L1846, L1978). **The named test did not land** --
no `TestFlyLikeThePilot*` class and no `alt_accel_cap_fast` reference in the test file exercises
this specific claim. `test_cap_at_speed_bit_identical_when_off` checks a different thing (the
*reference* is unaffected when the fast cap equals the ordinary one) -- it reads as covering this
on a skim, the way `review-precise-position-belief.md`'s file-list skim read as covering the
hybrid-channel perturbation call site before someone grepped for the actual mechanism name.

**Why this is easy to miss:** the plan's own text, read end to end, sounds done -- a named defect,
a named mechanism fix, a named test, a named card block, all in one paragraph. The implementer's
own notes correctly describe the code fix in detail and never claim the test was added (it just
isn't mentioned as missing either). Nothing in the diff announces the gap; only grepping for the
test's own described scenario (speed, descent, "same height", `alt_accel_cap_fast`) surfaces it.

**How to apply:** whenever a plan-check-resolution/addendum paragraph bundles "here is the fix" and
"here is the test that proves it" in the same breath, grep the test file for the test's own
described scenario by name/parameters before crediting PE/BE items as "met" -- do not infer the
test exists because the fix does, and do not infer it exists because the paragraph reads as a
closed loop. This is the same discipline as reviewer.md's "grep for the new mechanism's own call
site, not the file list" check, one level up: here the file list (the test file touched at all) and
even the class list (`TestFlyLikeThePilot*` exists and is large) both look complete; only the
specific scenario's absence tells you.
