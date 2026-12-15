---
name: cockpit-readings-stand-still-and-ball-moves-with-collective
description: BL-B154 card 8 (DCS video game add-on, 2026-12-07) - every cockpit-argument reading (ball, control positions, rotor and engine RPM) froze for 10 to 77 s while flight-model readings ran on; and at 150 km/h the ball centres at a sideslip that moves 7 deg per 1.0 of collective. Check both before diagnosing any yaw or RPM fault from a trace.
type: project
---

Two facts measured on card 8's traces (`docs/acceptance/logs-2026-12-07/b154-card8*/trace.jsonl`), written into
`plans/flight-law-one-law/plan.md` 1.20 (amendment 10):

1. **Cockpit-argument readings can stand still while the aircraft flies.** The ball, `ck_*` / `a1100`..`a1103`
   (control positions), `rot42`, `eng40`/`eng41` were bit-identical for 9.5 s, 27 s, 77 s and 2 s; `psi`, `aoss`,
   `aoa`, speeds, heights and accelerations (the `LoGet*` side) kept moving. The one law's ball integral wound the
   pedals 0.17 to 0.18 and the nose went 19 deg to 22 deg; the rotor RPM line read a 27 s old value. Why they
   freeze is **inferred** (the user looking at the F10 map or an outside view, so the cockpit is not drawn), not
   verified; U94 asks the user.
2. **The ball does not centre at one sideslip.** Yaw-quiet rows at 150 km/h: ball = 0.0082 x sideslip + 0.058 x
   collective - 0.020, so it centres at 6.1 deg less 7.1 deg per 1.0 of collective (about -2.2 deg per 1.0 at
   200 km/h, nothing at 250). A pedal loop on the ball must move the nose with the collective. The sideslip at
   rest's trim was also learnt in climbs for this reason.

**Why:** the brief suggested the pedal-per-raise table, the sideslip terms, the trim and the turn pedal. Three of
those were real, but the two largest swings were the frozen ball, which no amount of reading the law would have
found. It was found by printing the ball at 1 s steps and seeing 0.125 ten times in a row.

**How to apply:**
- Before diagnosing from a mode 1 trace, run a "runs of identical value" check on `ball`, `a1100`, `eng40`
  (0.25 s or more) and mark those windows. A reading that never changes while a control moves is not a reading.
- `rot42` alone standing still proves nothing: the governed rotor reads the same float for minutes in a hold.
  Use the control positions and the ball together.
- A plan-level bench must reproduce the flown fault before it is used to compare remedies. `ground_perf.py`
  overshoots it (into the ground where the flight had 13 m) and `yaw_collective.py` undershoots it (half to two
  thirds). Say which way the bench is wrong next to every number taken from it.
- A stiff first-order stand-in plus a derivative term in the law (yaw damping) is numerically unstable at the
  law's step; the nose needs a second-order model (period about 7.5 s at 150 km/h).
- Amendment 9's bench missed that `M.share_lift` scales a wanted **deceleration** away when lift is short; the
  plan had even named the gap. When a plan says "X is the answer" to a gap in another mechanism, trace X through
  that mechanism before accepting it.
- The brief's own numbers did not all replicate (the ground line "290 m above the plan" read 151 m, 211 m to the
  goal). Recompute every number that goes into the plan.
