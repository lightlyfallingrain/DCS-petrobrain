# BL-22 stage 3: review, stage 1 (mechanism)

DCS World video game add-on; no real hardware. **Role:** reviewer. **Revision:** `939f42b3d`.
**Verdict: NEEDS REVISION** (R1 to R4, and the agreed stuck-PA hand-back). Lines are
`flight_control.lua` unless named.

## Required

- **R1, medium. Goals accepted during the PA wait are lost** (`flight_desired.lua:519,807`).
  `fd_mode` now shows "taking" for up to 0.5 s: a `set` is accepted, then `reseed_from_measured`
  overwrites it. Reproduced, argument 31 lagging 0.3 s: take, heading 90, speed 150, all
  acknowledged; he flies heading 0. With one `set` he flies 90, the status says 0. Voice sends one
  per poll; two need the debug tools. *Outcome:* refuse or keep them.
- **R2, low. "taking" has no link check** (3889, 3911). PA switched off, a control argument unreadable,
  link lost: stays "taking", PA off, no restore (reproduced). *Outcome:* link loss ends it.
- **R3, low. One long frame refuses the take** (475). Write at 0.02 s, next frame at 0.62 s: refused
  before the switch could move (reproduced). *Outcome:* also require a few frames.
- **R4, low. Acknowledgement margin.** Window 1.5 + wait 0.5 + margin 1.2 exceeds
  `HANDOVER_ACK_TIMEOUT_S` 3.0: he can say "Unable, not ready", then take the controls (calculated).
  *Outcome:* the inequality test includes the wait.

## Hand-back at 0.5 s: sound, with conditions

- **Time:** from the episode's first "on" reading, over several running frames (R3 is worse in flight).
- **Slow switch:** takes with PA on already refuse it; after a take with PA off, the first accidental
  press would hand back. Measure argument 31's delay on the ground first.
- **Restore:** write PA on even if it was off at the take and reads on: the off write may still land.
  Today a stale "on" counts as done (3661); watch the whole 3 s. Not behind U8.
- **Cause:** add it to `HANDBACK_REASONS`, or it is the silent "release".

## For stage 2

- **The gauge margin is 1 %, not 10 %.** The test's model cycles from 1 % low: torque 93.1 to 95.0 %,
  every 2.2 s; not at 0.5 %. Check the table near 94 % or lower `tq_zero_pct`.

## Optional

Untested: unpark with a missing reading or a running restore; law and bias restart after a PA
pause; a second take after a refusal; the 0.5 threshold; `engine.right`.

## Holds

- **Identity:** recorder rerun, 1119 shared tests, 1,243,464 writes, 0 differing; an added read is
  caught. Blind to `LoGet*` reads and status lines; 396 tests record nothing. Diff and suite cover those.
- **PA:** one start decision with cause; window from the first write; none if off at the take.
- **Torque:** sign, units, rotor line, lift available, dead gauge, latch.
- **Types:** maps equal; a test demands limits once the Gazelle has Mode 1.
- 181 of 200 Lua locals. Comments, scope: clean.

## Evidence

28 deliberate faults: 17 caught; 11 not, those under Optional and four without real effect.
aircraft-layer full: 2799 passed. body-layer: related tests only.
