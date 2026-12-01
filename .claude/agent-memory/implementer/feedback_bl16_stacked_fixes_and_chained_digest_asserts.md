---
name: feedback_bl16_stacked_fixes_and_chained_digest_asserts
description: BL-16 flight law -- a diagnosis that confirms each fix's demo test on its own fix alone can be wrong once fixes stack (s14 3a changed the state 3b's test bound assumed); and a test asserting several off-switch digests in sequence hides every digest after the first that changes -- compute each digest directly
metadata:
  type: feedback
---

Two lessons from building sortie-14 fixes 1/3a/3b on `feature/bl16-lift-vector-law` (2026-12-01).

**1. Measure the fixes stacked, not one at a time.** The debug note confirmed each `xfail` demo
test "turns green with its own fix shape, and only that one". Fix 3b's test (`w_ref` at a floor
bind ≤ 0.5) passed with 3b alone (0.03) but read 1.21 with 3a also in: 3a's slower collective
drop left the aircraft nearly level at a later re-bind, where the governor form's deliberate
2 m/s lead legitimately starts `w_ref` above level. Not a code defect -- a threshold that assumed
every bind came from a deep sink.

**Why:** a fix changes the state the next mechanism starts from; per-fix confirmation cannot see
that. **How to apply:** after each commit run every remaining demo test against the cumulative
law; when one fails for a reason inside the spec's own shape, do not edit its assertion -- leave it
`xfail(strict)` with the measured reason, add a narrower test that pins the spec's real intent
(red on the previous commit, green now), and surface threshold-vs-shape as a decision.

**2. Chained digest asserts short-circuit.** `TestS12TerrainFollowTenPercentRule::
test_off_values_restore_the_earlier_law` asserts `_S12_ITEM_6_OFF_DIGEST` then
`_S12_U38_OFF_DIGEST`; the note said U38's would not change because its scratch run stopped at
item 6's failure. It did change. **How to apply:** compute every digest named in the file
(`_s12_off_switch_digest(...)`, `_s12_u38_off_digest()`) against the new law and the base law
before saying which ones change.

Scratch-copy technique for both: [[feedback_scratch_variant_of_the_law_not_the_working_file]].
