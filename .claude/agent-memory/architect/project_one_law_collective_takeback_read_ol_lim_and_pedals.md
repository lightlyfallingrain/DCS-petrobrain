---
name: one-law-collective-takeback-read-ol-lim-and-pedals
description: BL-B154 card 9c (DCS video game add-on, 2026-12-08) - a deep collective take-back blamed on the rotor RPM line was the control-left line, after the pedals sat on their stop and yaw was lost; the one law at speed has no pedal term in control left. Read ol_lim and out_pedals before accepting which protection acted.
type: project
---

The brief for BL-B154 amendment 12 (plan 1.22) said the rotor RPM line took the collective "down to about a
third" in three break-offs at 100 km/h, and the user had already answered with a stepped rule on that premise.
The trace said otherwise: summing the collective's lowering by `ol_lim` gave the rotor line 0, 9 % and 11 % of
the travel and the control-left line 41 % to 45 %. Cause: written pedal 1.00 for 13 s with the rotor at 88 %,
nose 47 to 57 deg off, sideslip up to 70 deg, bank at the limit, roll stick running out. `control_left_all` is
`min(left_pitch, left_roll)`; the plan's `left_yaw` was scheduled for Stage 7 (hover) and never built.

**Why:** the main loop's one-line reading of a trace became the premise of a user decision and of the brief.
The design asked for would not have fixed the fault it was written for.

**How to apply:**
- For any "protection X took the collective away" claim, integrate the lowering per `ol_lim` value over the
  window before designing (`plans/flight-law-one-law/bench/rotor_steps.py` does it). One number per line.
- In any one-law upset under 150 km/h, print `out_pedals`, `aoss`, `psi`, `vgr` first. A speed reading that
  rises with the nose up can be a sideways slide.
- With the collective at its top the rotor sits at 88.4 to 89.6 % at every speed flown, a hair over the 88 %
  line. A trigger on level alone fires on a steady rotor; add "and falling".
- A timed check on rotor RPM needs a rule for a reading that does not move (card 8's frozen cockpit readings),
  or it walks the control to its stop.
- When the premise of a user's answer turns out wrong, design what they asked for and the real fix, say which is
  which up front, and ask whether the first is still wanted (U98 there).
- Give a stepped rule a closed-loop stand-in before writing it down: the first draft here stepped a rising rotor
  and a recovered one, both found in ten minutes of bench.
