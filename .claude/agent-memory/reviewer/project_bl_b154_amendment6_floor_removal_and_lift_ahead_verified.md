---
name: bl-b154-amendment6-floor-removal-and-lift-ahead-verified
description: BL-B154 amendment 6 (D6-1 no fixed collective floor, D6-2 height clock on height, D6-3 lift-row look-ahead) checked clean by re-deriving the floor-then-lift-ahead ordering and the module-independence claim directly in code, not from the plan check's conclusions
metadata:
  type: project
---

DCS World video game add-on. BL-B154 one flight law, amendment 6 build (2026-12-05,
`5c26165b..28032f94`), reviewed in `plans/flight-law-one-law/review-stage1-amendment6.md`.

**What made this one checkable in a single pass.** `alignment.md`'s plan-aligner had already traced
the four interactions (D6-2 vs D4-1's clock-restart fault, D6-3 vs the floor/RPM/sharing/U80's speed
cap, D6-1+D6-2+D6-3 together vs the sortie-12 lurch, card 3's off/on pair). Rather than re-trusting
that analysis, I re-derived the two highest-value pieces directly from `flight_law_one.lua`:

1. **Floor-then-lift-ahead ordering.** `step_wanted` computes `a_u`, applies the floor's `a_lo`
   override (`if a_need_binds and u2 < a_lo then u2 = a_lo end`), *then* returns `u2` as `a_u` to the
   caller. The lift row in `M.update` reads that same already-floored `a_u` when it builds
   `a_u * (1 + nx.dbg_lift_ahead)`. So the look-ahead term can never bypass the protective floor —
   it multiplies what the floor already decided. This is exactly rank order ("Sane values, always":
   aircraft limits > protective > routine) holding structurally, not by convention, and it was
   checkable in about ten lines of grep + two reads, not a re-derivation of the whole solver.
2. **Module independence by mutation, not by `grep`-absence alone.** `routine_collective_min` not
   appearing in `flight_law_one.lua` proves nothing about whether some *other* path (a profile
   default, a shared helper) still threads the value in. Test (am) sets the shared constant to a
   value the one law's own descent would otherwise cross (-0.2, with the descent going below -0.5),
   runs 1000+ steps, and asserts zero diff against the unmutated run while today's law's pinned
   digest also holds. That is the "verify by mutation" habit (this role's own 2026-10-06 retro)
   applied to a scoping claim, not a behavioural one — worth remembering that the technique
   generalizes past "does this guard matter" to "does this module actually not read that constant."

**What I did not re-derive, and why that was fine.** The full D6-1+D6-2+D6-3-vs-sortie-12-lurch
interaction (table (5)'s five-bound stack) was left to `alignment.md`'s own interaction-3 analysis,
cross-checked only by confirming each bound's test exists and passes. Re-deriving a five-way
interaction from scratch every time a plan check has already done it carefully would be wasted
effort; the two pieces above were chosen because they are the ones a plan check (working from the
design text) cannot fully settle without reading the implemented ordering of operations, which only
exists once code is written.

**One correction to carry forward.** The dispatching brief for this review stated the descent is
bounded by "the plan's 8 m/s ceiling plus the 0.4 /s pace alone" — true as a conclusion (no
unbounded demand reaches the aircraft) but it undersells the plan's own table (5), which names five
cooperating bounds (goal cap, its build-up rate, the wanted-acceleration cap, D6-2's wait, D6-3's
anticipation). Flagged as an optional note, not a finding, in the review file — a brief's summary of
a plan is not the plan (see `[[feedback_briefs_quote_the_plan]]` in auto-memory, same shape here).
