---
name: bl16-direction-flags-set-unconditionally
description: flight_control.lua's "set unconditionally, X never produces a positive accel" comments are a recurring bug source -- verify the claim per-term, not per-sign, in a critically-damped shaper.
metadata:
  type: project
---

`aircraft-layer/dcs-export/Petrobrain/flight_control.lua`'s vertical-channel comments have twice
asserted "a [lower/unchanged] goal never produces a positive `a_ref_h`, so setting this flag
unconditionally is harmless" (`climb_commanded`, debug-2026-11-29-s3, then found wrong on sortie
8, `debug-2026-11-30-vertical.md`). It's false in general: `a_ref_h = omega^2*err - 2*zeta*omega*
w_ref` is a **sum of two terms with independent signs** -- the proportional (error) term tracks
goal direction, but the derivative/braking term (`-2*zeta*omega*w_ref`) goes positive during an
ORDINARY descent too, exactly to arrest the sink before a lower goal arrives. Any future flag
gated on "a_ref_h's sign implies goal direction" needs to check against the braking phase
specifically, not just the step's own sign.

**Why it bit hard here**: `climb_commanded` gates `h_ref = measured.h_m` (a position-error-erasing
snap) inside an AND with `pedal_capped_low_speed` -- an unrelated, frequently-true condition this
sortie hit because of a separate slow-yaw/large-sideslip defect. The two wrongs combined into a
"first-order creep" descent that looked like a totally different mechanism (a speed-scheduled cap,
a VRS cap, a moving goal) until the single-frame `h_ref` jump in the trace (incompatible with
`h_ref += w_ref*dt`) pointed at a snap-to-measured branch, which per-flag elimination (`pedal_
binding`/`terrain_return`/`floor_binding` all logged false) left exactly one candidate.

**Diagnostic technique worth repeating**: when a reference variable's value changes in one frame
by more than its own stated integration formula (`w_ref*dt`) can produce, suspect a `= measured.*`
snap branch before anything else -- check every OTHER flag that can trigger it is false in the
trace first (cheap), then the one unlogged remaining candidate is the answer even without its own
trace column.

See also [[project_rotor_rpm_pct_is_raw_times_110_not_100]].
