---
name: one-law-card1-trace-reading
description: BL-B154 card 1 (2026-12-05) - four ways of reading a flight-law trace that changed the plan - a "hold" window that began during a level-off, closed-loop regression giving the wrong sign, asked-versus-achieved per axis, and a bench that must first reproduce the flight as built.
metadata:
  type: feedback
---

When a brief says axis X "hunts at speed A and holds at speed B", look at what came before each window before
looking for a speed effect. And before designing around a tracking error, check on the trace whether each row
of the law gets what it asks for.

**Why:** on BL-B154's card 1 the brief's "200 km/h hold hunts (bank sd 2.9°), 250 km/h holds tightly (0.22°)"
was a window that began 12 s after a 27 m climb against one that began 34 s after a change. Left alone for
40 s both speeds read bank sd 0.15° to 0.30°. The same pass found, by one regression nobody had asked for, that
the lift row delivered 0.74 of the upward acceleration it asked (0.23 s late), which was the whole of the
height overshoot. Related: [[one-law-heading-nose-vs-speed-vector]].

**How to apply:**
- For every "hold" reading, print the time since the last command and since the last collective movement.
  Read a hold only from about 40 s after the last change (plan 1.15 (6)).
- Asked against achieved: regress the slope of the measured value on the law's own asked value with a lag
  search (here `ol_a_u` against the slope of `v_u`). A gain well under 1 with small scatter is a finding in
  itself. Do it for each axis before explaining an overshoot by lag.
- Do not fit control effects by least squares on a trace flown by the law: pedals, turn rate and sideslip
  move together and the pedal's effect came out with the wrong sign. An open-loop replay (measured track,
  pedals and collective in, nose out, a coarse grid over four numbers) fitted the nose within 0.3° to 0.5°
  rms and held on a held-out part.
- A bench is worth reading only after it reproduces the flight **as built** in kind and about in size (here
  nose 4.6° to 9.1° past against 5.4° to 9.6° flown). Print that column first, beside the flight's.
  Where the bench disagrees with a flown experiment (a faster ball pace helped on the bench and not in
  flight), write that next to the result.
- A mechanism that does not fit is said so and not designed on: a climb-rate-loss model for the 0.74 fitted
  worse (0.75 m rms against 0.20 m) and the plan sends the build to find the cause first.
- The pedal for a turn already existed in today's law (`k_turn_coord_pedal`), and the user's U5 ("Just fly
  the slip ball") had withdrawn only a ball held off centre. Grep today's law and the earlier plan's
  U-answers before proposing a "new" term on an axis.
- In an isolated worktree a Bash call with a heredoc or a shell function is refused as "too complex": write
  scratch scripts with the Write tool and run them with one plain command. In zsh a variable holding several
  `key=value` words is passed as one argument, which silently switched a bench option off.
