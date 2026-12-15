---
name: one-law-heading-nose-vs-speed-vector
description: BL-B154 first flight of the one law (2026-12-05) - turn overshoots were a lead bound copying the aircraft's rate into the reference plus a heading loop closed on a nose that trails the speed vector; and four traps met reading that trace and brief.
type: project
---

In the Mi-24P in DCS the nose does not sit on the speed vector in a turn: 4° to 10° of sideslip at 3 to 6 °/s,
the nose answering the bank 2 to 3 s late, then 4° to 7.5° on the far side after the roll-out. A heading loop
closed through the bank on the nose's heading overshoots and hunts (±3°, 15 s period). Plan amendment 4
(`plans/flight-law-one-law/plan.md`, 1.14) steers the speed vector's heading (nose heading + exported sideslip,
less the sideslip at rest) and leaves the nose to the pedals. In calm air nose heading + `aoss` equals the ground
track within 3°; in wind it is unverified.

The other half was a "the reference waits" clamp built as "move the reference to measured ± lead **and set its
rate to the measured rate**". That steps the wanted value whenever it engages and lets an overshooting aircraft
carry the reference past its goal. A reference should wait by slowing its own clock, one-sidedly, and take
nothing from the aircraft after the take.

**Why:** the brief's own reading of fault (b) was "the bank came off slowly (roll-out lag)" and suggested the roll
gain. The trace showed the bank 0.4 s behind a smoothly moving wanted bank; the 7° was a 25° step in the wanted
bank. Planning around the brief's mechanism would have retuned a loop that was fine.

**How to apply:**
- Check a brief's proposed mechanism against the trace before designing; print the wanted value next to the
  measured one at 0.3 s steps around the fault and look for steps in the wanted value first.
- A signature test for a clamp that copies a rate: wanted rate minus measured rate sits at exactly gain × lead
  (here 0.3 /s × 5° = 1.5 °/s).
- The user's `body-layer/config/tuning.toml` (git-ignored, in the root only) can override a default the plan
  assumes: `MAX_TURN_BANK_DEG` was 45°, not 20°. Read it before reasoning about what a flight was allowed to do.
- `out_collective` in the trace is minus the law's lift term (−1.0 is full up); rotor RPM falling confirms it.
- The toy plant has no yaw and its pitch loop was quiet at a gain where the aircraft circled at 1.3 Hz: a bench
  pass on the toy is necessary, not sufficient. A stand-in fitted to the flight (a lagged nose) reproduced the
  kind of the heading fault, not its size.
- A reference's own value was not in the trace (`ol_*` had the wanted rate only), which made the diagnosis
  indirect. Ask for the references in the trace whenever a generator is added.
