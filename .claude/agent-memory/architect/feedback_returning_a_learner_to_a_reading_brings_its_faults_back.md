---
name: returning-a-learner-to-a-reading-brings-its-faults-back
description: BL-B154 amendment 10a (one flight law, DCS video game add-on) -- when a design lets an estimator read a signal the control loop was just taken off (the ball), replay that signal's known faults (frozen reading) and its own gates (a "near zero" gate is a dead zone) through the new reader; and a scratch copy of the test file pointed at a candidate runs the whole pytest bench without touching the repo's law
type: feedback
---

Designing how the sideslip-at-rest trim learns from the ball's offset in degrees (plan
`plans/flight-law-one-law/plan.md` 1.20 (8), D10-8, 2026-12-07), three things were not in the brief and each
would have shipped a fault:

1. **The reading's known fault comes back through the new reader.** Amendment 10 took the pedals off the ball
   because the ball froze for 9.5 to 77 s (cockpit not drawn), and parked the general stale detection (U94).
   The trim reading the ball's offset re-opens exactly that: a frozen offset with the pedals holding the
   sideslip at rest integrates without end (toy: 13.5 deg in 27 s; 26.6 deg without a rate bound). A local
   live check on that one reading (value changed within 0.6 s; measured longest live stand-still 0.47 s in
   12 534 s) costs two fields and does not reopen the parked decision.
2. **A gate of the form "reading within X of its null" is a dead zone for a learner that must act when the
   reading is far from null.** My first candidate kept a wider ball window as a sanity bound and reproduced
   the original bug at a higher gain (toy ball per degree x3: offset 0.17 over a 0.15 window, never learnt).
   Bound the output (clamp, rate), not the admission.
3. **When the estimate's fixed point is "the raw reading is null", a conversion gain only sets the rate.**
   Ball per degree was only known within a factor of two at 150 km/h; a toy sweep x0.31 to x5 showed the same
   end value, 11 to 48 s. That let a one-number physical form (k x V^2) be chosen over an exact three-point
   fit, and kept the gain off the in-flight list.

**Why:** all three were found by running a counterfactual, none by reading the mechanism.

**How to apply:**
- For any estimator that starts reading a signal: list that signal's recorded faults (search memory for
  "stand still", "stale", "frozen") and run each through a one-step loop with the control loop's effect
  written in by hand (here: sideslip = the law's own rest each step).
- Sweep the conversion gain on the toy across the measured uncertainty before fitting it carefully.
- The whole pytest bench can be run on a candidate from an isolated worktree: write a scratch copy of the test
  file with `_LAW_LUA` / `_PROFILE_LUA` / `_TESTS_DIR` replaced by absolute paths (law and profile copies in
  the scratchpad, patched by a small Python script), and run it with the subproject's venv
  (`-p no:cacheprovider -n 8`). This updates [[replay-the-rule-over-flown-traces-before-adding-mechanism]],
  which said the pytest bench could not be run on a candidate. Run it three ways (new term, new term without
  each safeguard) so each failing test is attributed to one cause; constant-input one-step tests read as a
  "frozen" signal once a live check exists.
- numpy is not in the system python; `world-model/.venv/bin/python` has it. Flight logs are only in the main
  checkout's `docs/acceptance/logs-*`, read them there by absolute path, with separate plain commands (a
  compound command that leaves the worktree is refused).
- Related: [[moving-a-loop-off-a-reading-starves-its-learner]] (implementer),
  [[cockpit-readings-stand-still-and-ball-moves-with-collective]].
