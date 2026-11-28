---
name: feedback_toy_plant_static_measured_hides_floor_crossing
description: a toy-plant test whose "measured" table is a fixed Lua literal, never advanced by the loop, proves nothing about real-aircraft safety even when it asserts against a named safety floor -- check whether measured.h_m/w_mps actually integrate before trusting a floor/altitude assertion
metadata:
  type: feedback
---

On BL-16's LV-2 rework (`plans/flight-lift-vector/review-lv2-rework.md`, 2026-11-28), the
pre-existing `TestBreakHeightFloor`/`TestLV2BreakFloorIsBreakOnly` tests assert `state.h_ref`
("the shaper's own reference") never drops far below the break floor -- but their driver builds
`measured` once and the 3000-step loop only calls `law_update`, never writing `measured.h_m`/
`w_mps` back from the law's own output. So the assertion is entirely about the internal shaper
reference, not about whether the real aircraft (`measured.h_m`) would actually cross the floor --
despite reading, on a skim, like a floor-safety test.

**Why this matters generally:** a toy-plant test file in this codebase mixes two different kinds
of scenario under similar-looking names -- some integrate `measured.h_m`/`w_mps`/`bank_deg` from
the law's own `law_outputs` each step (a real closed-loop plant, e.g.
`TestLV2ReworkReleaseCollectiveOffset`, `TestClimbTakeoverStoppingHeight`), others leave `measured`
as a hand-set fixture and only watch `state.*` fields evolve. The second kind is legitimate for
testing the law's *internal* dynamics (a shaper reference, a release fraction) but says nothing
about the real aircraft, and nothing in the test name or class docstring reliably flags which kind
it is.

**How to apply:** whenever a test's own docstring or name invokes a safety property stated in
plain terms ("never below the floor," "never hits the ground," "never saturates") -- read the
driver's loop body before trusting the assertion. Check specifically whether `measured.h_m`/`w_mps`/
`bank_deg` are written back from `law_outputs`/`law_update` each iteration, or whether `measured`
is a static table the loop never touches. A plan section that explicitly specifies a scenario (e.g.
"a long released break, ≥ 30 s, toy plant sinking steadily... the floor is never crossed") is
asking for the first kind; an implementer substituting a single-frame or static-`measured` test
that merely reads the right internal signal is not the same test, even if it is in the same test
class and passes.

Also worth carrying forward: the one genuinely-integrated plant technique this file has
(`w_dot = gain * (collective - trim)`, no aerodynamic damping on `w_mps`) is numerically unstable
once collective sits away from trim for tens of seconds (confirmed by probing it myself past the
point a break settles — `w_mps` grew into the hundreds of m/s). It is fine for short, bounded
scenarios but cannot be extended naively to a "long break" test without either a damping term or a
scenario shaped to stay inside its stable window. See [[feedback_do_not_reinvent_the_wheel]] for
why: reusing the existing toy-plant technique is right, but reusing it unmodified for a
longer-duration scenario than it was built for would just produce a flaky/misleading test, not a
faithful one.
