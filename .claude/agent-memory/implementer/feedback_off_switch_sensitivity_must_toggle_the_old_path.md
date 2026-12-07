---
name: feedback-off-switch-sensitivity-must-toggle-the-old-path
description: BL-16 flight law off-switch digests -- "the new switch ON changes the digest" does not prove the OLD mechanism ran; also disable the old mechanism and require that to change the digest too (U46: the first scenario never put the collective on its stop, so the relay never fired, yet base == new and soft-on != base; again BL-B154 10a: a no-sideslip digest scenario cannot pin a ball learner's off value)
metadata:
  type: feedback
---

Building U46 (sortie 14 fix 2, 2026-12-01), the "off value restores the relay bit for bit"
digest test first used a level acceleration with `P.k_up = 7` on the hand profile. Base-law
digest == new-law digest, and turning the soft start on changed it -- every check in
[[off-switch-bit-identity-via-recorded-digest]] passed. But the base law with
`routine_accel_min_share = 1.0` (relay disabled) gave the SAME digest: the collective never
reached 0.999, so the relay -- the thing the off value claims to preserve -- never ran. The soft
start changed the digest only because it acts below the stop.

**Why:** a new mechanism that acts over a wider range than the old one (here from collective 0.8
instead of 0.999) passes the "switch on changes it" check in a scenario that never reaches the
old one. The equality then proves only that both laws agree where neither does anything.

**How to apply:** in an off-switch digest test, add a sensitivity case that disables the OLD
mechanism (here `routine_accel_min_share = 1.0`) and assert it changes the digest too; then weaken
the scenario until it does (`k_up` 7 -> 4 here). Check it before recording the digest, with a
quick "max u_c / min share" print of the scenario (cheap, one scratch run).

**Again, BL-B154 amendment 10a (2026-12-07):** the plan said to pin `ball_per_deg_k` 0 "beside
`slip_pedals` 0", and the file's existing digest scenario (`_DIGEST9`) is the obvious place. It
has no sideslip (the toy without a pedal-moved nose), so the learner never runs: shipped,
`ball_per_deg_k` 0 and the pre-amendment law all gave the same digest. First check: does the
shipped value differ from the off value on that scenario? If not, write a second scenario that
exercises the mechanism (`_DIGEST10A`: the yaw toy, a wrong trim, a turn) and pin both there.
