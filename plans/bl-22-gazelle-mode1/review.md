# BL-22 stage 3: review, stage 1 (mechanism)

DCS World video game add-on; no real hardware. **Role:** reviewer. **Revision:** `8d561f3cf`.
**Verdict: APPROVED.** R1 to R4, the stuck-PA hand-back and the record are resolved. Nothing here
blocks stage 2.

- F1 (release and take within one frame): ignored by user decision.

## Decision: Mi-24P and Mi-8

- **R1 and R2 may stay shared.** They act there only while a control is unreadable at the take, where
  an acknowledged goal was lost and a lost link never ended the take. No normal take changes.

## Holds

- **Goals in the wait:** own reproduction flies and shows heading 90 and speed 150; parts not given
  are measured; a second take keeps them, a refused take clears them.
- **Link loss** ends "taking" and restores the PA. **Long frame:** each counts at most 0.1 s of the
  0.5 s, at the take and in flight; a stutter after a press no longer hands back (rerun).
- **`late`:** the margin is real. Last accept 1.75 s after sending, pushed by 1.95 s; body-layer
  reads the status after its clock in each poll, so a poll at 3.0 s has it. With a 0.45 s switch,
  requests up to 1.2 s old are taken: a prompt one is safe.
- **`handback_pa`:** urgent "You have controls!"; PA written on whatever it was at the take, watched
  3 s, not held by `ap_restore_may_start`.
- **Test harness:** with the old one only new Gazelle tests fail (37), no older test.

## Optional

- A player who switches the PA off within 3 s of `handback_pa` gets it switched on again.

## For stage 2

- **The gauge margin is 1 %, not 10 %.** The test's model cycles from 1 % low: torque 93.1 to 95.0 %,
  every 2.2 s; not at 0.5 %. Check the table near 94 % or lower `tq_zero_pct`.
- Measure argument 31's delay on the ground first: slower than 0.5 s refuses takes and hands back.

## Evidence

Flight control set: 1320 passed. Identity at `e0ab30328`: 1119 shared tests, 1,243,464 writes, 0 differing;
the change since runs only with `ap_master`. body-layer at `e0ab30328`: affected files, 174 passed.
Deliberate faults in the last change (no cap, no reset, deadline not extended): all caught. Full
suites wait for the finished flight model (user).
