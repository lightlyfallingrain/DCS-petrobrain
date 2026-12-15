---
name: one-law-bench-read-the-goal-not-only-the-attitude
description: BL-B154 bench lessons (2026-12-05) - a max(wish, protective need) with a need that is never negative forbids every descent; bench gates that read only nose and control left cannot see it; a named one-number remedy can be the wrong number (delay x rate gain was the margin, not stick bound or W)
metadata:
  type: feedback
---

Three things a design pass on a control law (the simulated Mi-24P's mode 1 in the DCS World video game) must
check before it writes gates or names remedies. All three were this role's own plan, found on the bench a day
later (`plans/flight-law-one-law/bench-stage1-remedies.md`).

1. **A protective input written as `max(wish, need)` needs a need that can say "nothing".** Plan section 3 had
   `a_u* = max(a_u*, a_need)` with `a_need >= 0` always. So the law could never ask for a downward acceleration:
   a climb never levelled off, a descent never started. The form that works bounds from below by a line that is
   the existing downward limit at zero need and the need itself once it is as large as a routine level-off.
2. **Every bench gate read attitude and control left; none read the thing the law is for.** A 100 m climb that
   ends 457 m up passed all of them. For each goal the law flies (height, speed, heading), one bench case must
   read that goal reached and held.
3. **A "one-number remedy" named in Risks is a guess until the loop's delay is in the reasoning.** The plan named
   the stick's bound and `W`; the binding quantity was rate gain x loop delay (4.0 /s x 0.24 s, gain margin about
   1.6). In an incremental (measured-acceleration) law, `W` under 1 is not a gain reduction: it adds lag inside
   the delayed loop and made things worse.

**Why:** each cost a stage stop or would have cost a flight; (1) would have flown card 1 with a law that cannot
descend.

**How to apply:** when a plan adds a protective term, write its value in the no-need state and check the routine
demand survives it. When a plan writes bench gates, list the goals and give each a gate. When a plan names a
remedy for a stability risk, state the loop delay and the gain it multiplies first; a square-root braking profile
likewise needs the generator's own jerk and lag in it, or it brakes with authority it does not have.
