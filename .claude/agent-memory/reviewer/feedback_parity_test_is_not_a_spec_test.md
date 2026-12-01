---
name: parity-test-is-not-a-spec-test
description: When an implementer reports "the plan's expectation could not be met, asserted against the old law instead", the test now proves parity, not the user's rule; measure the rule yourself and check whether the flight that "passed" it predates the change that broke it.
metadata:
  type: feedback
---

A test rewritten from "meets the user's number" to "same as before / same as with the switch
off" no longer defends the specification. Treat every such rewrite in an implementation log as
an open finding until the user's number has been measured directly.

**Why:** BL-16 sortie-12 batch, reviewed 2026-12-01. The plan said "30 m rise at altitude 100:
AGL never below 90" (the user's 10 % rule). The implementer could not meet it, found the old law
dipped to 72 m too, and asserted parity with the rule off. Measured in this review: 73–79 m on a
5–10 % slope, 89 m even on 2.5 %. Root cause was a one-line gate (`a_ref_h >= 0.0` on the routine
look-ahead) added by an earlier overshoot fix, which closes after one step of climb in level
flight. The user's "M3 - PASS" was recorded 14 minutes **before** that gate was committed
(`git log -S"M3 - PASS"` against the fix's commit time), so the behaviour that passed in flight
was no longer in the law.

**How to apply:**
- In an implementation log, search for "could not be met", "pre-existing", "asserted against".
  Each one gets a direct probe of the user's number, not a read of the replacement assertion.
- "Pre-existing" is not "accepted". Check when the user last flew it and whether a later commit
  changed the mechanism: `git log -S"<the PASS line>"` gives the time the pass was recorded.
- A fix that adds a gate to a look-ahead or protective branch should be probed in the steady
  state too (level cruise), not only in the manoeuvre the fix was written for.
- Related: [[learner-gate-needs-the-negative-case]].
