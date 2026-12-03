---
name: level-here-snaps-the-vertical-reference
description: BL-16 flight law -- a height goal equal to h_ref given mid-climb or mid-descent makes the braking-distance ceiling set w_ref to 0 in ONE law step (err_h is 0), so "the reference does not step" is true of h_ref only; from a descent the feed-forward then asks 1.8 /s of collective for a moment (flown 0.6 /s behind the raise lag)
metadata:
  type: feedback
---

Found measuring the simple break (BL-B150, 2026-12-03): its height goal is the height reference, so
called in an 8 m/s descent the reference vertical speed goes from -8 to 0 in one step. The ordinary
"level here" does exactly the same (measured side by side), so it is not a break rule. The plan's
estimate of the collective raise covered a level entry only.

**Why:** the `sqrt(2 a |err_h|)` ceiling on `w_ref` is 0 when the goal equals the reference.

**How to apply:** when a plan sizes a collective raise from the steady-state need (bank, climb),
also run the entry from a climb and from a descent in the toy plant and compare with the ordinary
command at the same point, before calling the raise "routine". Any goal computed from `h_ref`
inherits this. It replaces the removed `break_entry_h_m` capture note. See
[[feedback_reference_clamp_needs_consistent_acceleration]].
