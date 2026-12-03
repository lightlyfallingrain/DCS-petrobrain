---
name: step-the-shaper-for-turn-timing
description: Break/turn timing claims in a plan ("last third at 30 deg", "finishes without easing") must be stepped through the heading shaper and the plan's own onset, not estimated as angle / rate; BL-B150 got both wrong
type: feedback
---

A plan figure for how long a turn takes, or what share of it is flown at a given bank, is derived
by stepping the heading shaper as built (rate ceiling from bank and speed, `t_roll` accel limit,
`break_omega_heading`, the 5 degree `heading_band_deg` that ends a break) together with the plan's
own onset time. Not by dividing the angle by a turn rate.

**Why:** BL-B150's plan (2026-12-03) told the user a 250 km/h break from 300 m "flies about its
last third at 30 degrees". With its own onset (ease at about 5 s) it is about two thirds
(14-17 s, 7.5-11 s eased). The same section said a break from 500 m "finishes without easing";
its own onset model eases it at 6-10 s. The first figure was put to the user as the cost of a
decision (U54) before the main loop caught it. Also found while stepping it: `is_break` clears
and the "break settle" write-back are the same frame, mid roll-out, with the bank reference still
at 20-25 degrees; "the break ends" is not "wings level" (about 3.5 s later).

**How to apply:** any time a plan states a duration, a share of a manoeuvre, or "X happens before
Y ends" for the flight law, write a 30-line script, step it, and put the table in the plan with
the two brackets (bank on the cap, bank as flown). State which input the logs cannot give (here:
whether the sink keeps growing or levels off) instead of picking one silently.
