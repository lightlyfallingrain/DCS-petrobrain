---
name: one-law-lift-lost-to-vertical-speed
description: BL-B154 card 2 (2026-12-05) - the lift row's 0.74 to 0.78 delivery was the simulated Mi-24P losing 0.50 m/s² per m/s of vertical speed, which the toy lacked; a "wait" clock on a rate can stop for good; and three reading traps (overrun is made in the brake, "learnt in flight" was already dropped, an earlier "tried, does not fit" was wrong).
type: project
---

In DCS the Mi-24P at 200 km/h loses about 0.50 m/s² of upward acceleration per m/s of vertical speed (fits on
three height changes: 0.50, 0.50, 0.54; a held 7.9 m/s climb stands 0.72 of collective above level). The one
law's lift row moves the collective from its cockpit reading by half the present error, so it finds that loss
only after it shows: it delivers about 0.8 of any asked vertical acceleration. The toy plant had no such term,
which is why it read 0.97 and passed height changes the aircraft failed twice. Plan amendment 6
(`plans/flight-law-one-law/plan.md`, 1.16) adds the term to the toy and a look-ahead to the lift row.

**Why:** amendment 5 recorded "a climb-rate loss was tried and does not fit" and left the cause open. The
attempt was a height replay against an assumed loop, not kept on file. Fitting acceleration directly against
collective and vertical speed, then flying the unchanged law on the toy with that one term, reproduced the
flight (0.81 against 0.78; 3.0 m against 3.7 m past).

**How to apply:**
- When a bench plant passes what the aircraft fails, look for a missing physical term in the plant before
  designing a remedy in the law. Fit the term from the trace (measured acceleration against the controls and
  the states), add it to the plant alone, and require the unchanged law to reproduce the flight first.
- Do not trust an earlier "tried X, does not fit" unless the script is on file. Redo it a second way.
- An overshoot at the end of an S-curve is made while the plan brakes. Print, at brake start, how far behind
  the aircraft is and its rate against the plan's; then the mean rate excess over the brake. With a delivery
  G and a rate correction k, the standing rate error is a × (1/G − 1) / k.
- A reference's wait clock must read the value the plan moves (height, heading, speed), never that value's
  rate. On the rate it stops for good once the aircraft cannot give the planned rate: a stopped plan keeps its
  rate, the aircraft levels off toward the frozen plan, and the rate gap never closes (bench: 39 m to 57 m
  short after 90 s). Check for this shape wherever a clock or a gate reads a derivative.
- A clock can only help while the plan is in front. It cannot cure an overrun where the aircraft is in front
  of a braking plan; slowing the plan there widens the gap.
- Scaling the rate correction by the clock (so nothing "chases" while waiting) made the change 4.5 s to 7 s
  slower on the bench for no gain. The unscaled correction is what keeps a waiting plan from being lazy.
- The user dropped learning in flight on 2026-12-04 (*"drop the idea about learing during flight and the
  aircraft memory"*). A later main-loop proposal worded as "learnt in flight" and answered "yes" was about
  re-timing dynamically. Check a brief's wording against earlier user decisions in the roadmap entry before
  designing a learner.
- Bench harness facts: an isolated worktree refuses heredocs and compound git commands; write scratch scripts
  with the Write tool. numpy is only in `body-layer/.venv` and `world-model/.venv`. The one-law test file runs
  from a scratch copy of `tests/` plus `dcs-export/Petrobrain/` with the main checkout's
  `aircraft-layer/.venv/bin/python -m pytest`, which is how a candidate was run against all 318 cases.
- The toy's level collective at 200 km/h should be 0.0 (as flown), not 0.4; with the loss term an 8 m/s climb
  needs about 0.7 more than level.
