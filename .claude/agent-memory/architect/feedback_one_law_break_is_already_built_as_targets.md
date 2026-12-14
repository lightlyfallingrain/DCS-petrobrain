---
name: one-law-break-is-already-built-as-targets
description: BL-B154 Stage 5 (breaks) -- the one law already flies the simple break as shared-code targets; "order of giving" is the slack row plus a floor line, and "hold the end state" contradicted the built U62 (goals stand); read the built break before designing one
metadata:
  type: feedback
---

Before designing a break (or any manoeuvre "stage") for the one flight law, read what the law already does
with it. DCS World video game add-on; the simulated Mi-24P.

At `937f55ef` the stage table still said Stage 5's build was "the break pace and 40 deg", but both were
already in `flight_law_one.lua` (bank limit, heading row, slack row, marker cleared in band) because
`law_break_goal`/`law_apply_goal` are shared with today's law. The amendment (1.27) was four target and
slack-row changes, not a mechanism.

Three things found only by reading the code, not the brief:

- The brief's reading said roll-out "holds the end state (U51 as built)". As built it was U62: the entry
  height stays the goal, so a break that spends height would climb back. "As built" in a brief is a claim.
- An ordering ("height first, bank second") needs no rule in a proportional sharing table: set the kept
  item's slack to `1 - spare` and the given item's to `spare`, with `spare` one 0-to-1 function, and let the
  existing floor input take over at the line. The upward correction is the only part of height that can
  "give"; the sink itself comes from the collective standing at its lines with the bank kept.
- "Always accelerate to 200" and "hold the state at the end" collide when the heading arrives before the
  speed. Resolved by letting the speed goal stand through the end, and asked back (U109).

**Why:** the plan's stage row and the brief both described work that was already done, and one of the four
user answers silently contradicted a built decision.

**How to apply:** for each later stage of a long plan, grep the marker field's readers and writers first
(`rate_override_deg_s` here) and list what is already built before writing "what is built". Measure a
height budget by stopping (`w^2 / 2a`), per [[gentle-limit-onset-is-stopping-distance-arithmetic]].
Related: [[feedback_step_the_shaper_for_turn_timing]] (the times in 1.27 are reckoned and the bench table
replaces them first).
