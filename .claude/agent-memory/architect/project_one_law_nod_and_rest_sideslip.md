---
name: one-law-nod-and-rest-sideslip
description: BL-B154 card 4 (2026-12-06, DCS video game add-on) - a "new" fault at 150 km/h was the same 2.1 deg nose nod flown on every earlier speed-up, hidden by a count threshold; it is a correction chasing the plan's head start plus an acceleration older than the nose it is added to; and the rest sideslip's fault was its fixed bound, not its learning gate.
type: project
---

Two findings from card 4, both designed in plan amendment 7 (`plans/flight-law-one-law/plan.md`, 1.17).

**The speed-up's early nod was never new.** Cards 2 and 3 flew the same 2.1° nod on 200 → 250 km/h and their
reader printed "one reversal", because U79 counts turns over 2° and the short acceleration left the nose only
1.4° to go on. At 150 → 250 km/h the level nose moves 4° with speed, so the same nod read as three turns. It is
made of: the speed correction (0.3 /s) chasing the 2.6 km/h the plan gets ahead while the nose comes down
(1.2°); the forward acceleration being 0.15 s older than the nose the wanted change is added to (0.45°); and
the pitch loop's own overshoot (0.4°).

**The rest sideslip stood on its ±3° bound.** The simulated Mi-24P rests at 7.3° of sideslip at 150 km/h,
1.7° at 200 and 0° at 250. The brief suspected the learning gate (ball 0.03 against a 0.01 window); the ball's
centre is 0.03 (`ball_centre`), so the gate was open all along.

**Why:** both briefs' leading suspects were wrong in a way one print of the trace settled, and the "it did not
happen before" premise was an artefact of a threshold count.

**How to apply:**
- When a card says a fault is new at one condition, measure the same quantity (not the pass/fail count) on the
  earlier cards' traces first. A count over a threshold hides a constant fault that sits just under it.
- Before believing a gate never opens, find the constant the gated signal is compared with (`ball_centre`
  here), not zero.
- A "delta on telemetry" (wanted = present value + change for the missing rate) needs the present value and
  the telemetry to be of the same age; otherwise the wanted value is carried past by rate × age difference.
- A plan that starts faster than the aircraft can leaves an expected trail of acceleration × response time.
  Reading the plan ahead did not cure the nod on the bench, and a gentler start only at the cost of time.
  Taking the expected trail off the correction's error did, and made the change 2.7 s quicker.
- Split a fault into parts on the toy by switching each suspect off alone (correction gain 0, age matched)
  before designing; here the two parts added up on the toy and in the flight's own arithmetic.
- The toy showed two thirds of the flown nod. The aircraft gives 0.138 m/s² per degree of nose speeding up
  and 0.087 slowing down, the toy g (0.171); the toy has no such loss.
- Harness: an isolated worktree refuses any compound command that names git or mixes `cd` with heredocs;
  write scripts with the Write tool into the scratchpad and run them with one plain command. An unquoted
  heredoc eats backticks in the text it writes. Edit needs a Read of the file's region first.
- Running the one-law bench on a candidate: copy `tests`, `dcs-export`, `tools`, `src`, `pyproject.toml` to a
  scratch tree, patch there, and run the main checkout's `aircraft-layer/.venv/bin/python -m pytest
  tests/test_flight_law_one_lua.py -n 6 -p no:cacheprovider` (5 s for 347 cases).
