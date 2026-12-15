---
name: bl-b154-amendment5-u80-wired-and-tested
description: BL-B154 amendment 5 build closed plan-aligner's Finding 1 (U80 answered but unwired) in code, with a dedicated test naming the exact claim -- confirms [[feedback_main_loop_addendum_fix_text_names_a_test_check_it_exists]]'s discipline on a clean case
metadata:
  type: project
---

DCS World video game add-on. BL-B154 one flight law, amendment 5 build (2026-12-05,
`2a053b87..398bb2fc`), reviewed in `plans/flight-law-one-law/review-stage1-amendment5.md`.
`alignment.md`'s plan-aligner pass had flagged Finding 1: U80 ("a routine speed change puts the
nose at most 10 deg below the horizon") was answered "as recommended" but the constant change it
implied was never wired into any build step, Files Changed entry, or go-criterion — the exact
"answered Decision, not backfilled" shape this project has been burned by before.

**Checked, not assumed, that the fix actually landed in code and that a test exercises the named
claim specifically** (the discipline in
`[[feedback_main_loop_addendum_fix_text_names_a_test_check_it_exists]]`): grepped
`speed_accel_cap_mps2` across all four files that could read it. `flight_law_one.lua`'s
`speed_row` reads `profile.one_law.speed_accel_cap_mps2` (now 0.8); `flight_control.lua` (today's
law) still reads the module-top shared `profile.speed_accel_cap_mps2` (unchanged 1.4) — confirmed
by line number, not inferred from the commit message. `debug_api.lua`'s `ONE_LAW_KEYS` bounds the
new key at `{0.5, 1.4}`, so the debug aid cannot push the one law's cap above what today's law
uses even via the settable channel. `test_u80_a_speed_up_to_250_never_puts_the_nose_more_than_10_
deg_down` asserts the shipped cap keeps the nose above -10°, that the 1.4 case (card 1's actual
flown value) would fail that bound, and that today's shared value is untouched — the test would
fail without the fix, and specifically targets the claim the Decision made, not an adjacent one.

**What made this case clean where the `alt_accel_cap_fast` precedent (BL-16) was not:** the plan
itself was amended in place — 1.15 (7) is marked "main-loop addition, 2026-12-05, after the plan
check found it unwired; not the architect's text" — so the build steps, Files Changed list and the
implementation note's "what card 1 showed" section all point at the same named constant, and the
implementer's own checklist (`implementation-stage1.md` point 7) names the test by its role ("1.15
(7), U80"), not just by file. **How to apply:** when a plan-aligner finding is closed by amending
the plan itself (not just a side conversation), check that the amendment's own build-step numbering
threads through to the implementation note and a test with a name that states the Decision's own
number/claim — that thread is what let one grep (`speed_accel_cap_mps2`) settle the whole finding,
instead of needing to read the whole diff for a scenario the plan never named precisely.
