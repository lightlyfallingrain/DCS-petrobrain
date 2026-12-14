# BL-B154 Stage 5 (breaks): explore, 2026-12-14

DCS World video game add-on; the simulated Mi-24P. Nothing here touches real hardware.

Asked by the main loop after card 12 closed Stage 7. Already settled and not re-asked: OL16 (a break is a turn
with 40° of bank, level, at the break pace, 100 to 280 km/h, left and right equally calm), the scope of
2026-11-30 (no wobble; a bank overshoot is acceptable), about 100 m of height loss accepted (2026-12-01), a firm
100 m ground clearance and a gentle height-lost limit, full collective if the cyclic and pedals counter it (explore
2026-12-03, `plans/flight-lift-vector/explore-notes.md`, "BL-B150 explore").

## Questions and answers (user, verbatim)

1. **Power runs out mid-break** (collective at the top, rotor RPM sagging): what gives first, bank, speed or height?
   The simple break of 2026-12-04 gave bank first, and acceleration before bank in a slow shortage, marked to
   re-examine here.

   > *"1 - altitude gives first, if there is altitude to spare. Bank second."*

2. **A break called below 200 km/h**: accelerate to 200 km/h first, or turn at the speed he has?

   > *"2 - always accelerate to 200 km/h, if below it. If faster, keep current speed."*

3. **A low break**: on the bench a break at 60 m dips 0.2 m under the ordinary floor line (47.31 m against 47.5 m,
   the strict xfail on `main`). Is the 100 m clearance the only rule, or does the ordinary floor line hold too?

   > *"3 - both"*

4. **Roll-out**: after the break, climb back to the old height and speed, or hold what he has?

   > *"4 - hold the state at end of break"*

## Reading (main loop)

- **Order when power runs short:** height first, and only "if there is altitude to spare". The spare is bounded by
  answer 3 (the 100 m clearance and the ordinary floor line) and by the accepted 100 m loss. Bank gives second.
  Speed is not named, so it is not a give in a break. This replaces the 2026-12-04 simple-break order (bank first).
- **Below 200 km/h** the break accelerates to 200 km/h. From 200 km/h up the speed is held at what it was when the
  break was called. "Always" applies at any entry speed, including from the hover. How the acceleration and the
  turn share the time is the Architect's design, and plan-aligner checks it against this answer.
- **Both floors hold in a break.** The xfail at 60 m (47.31 m against 47.5 m) is therefore a real miss, to be fixed
  by the one law's break, not accepted.
- **Roll-out holds the end state:** the heading reached, the height and the speed at the end of the break (U51 as
  built). No climb back.
