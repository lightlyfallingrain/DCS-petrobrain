---
name: bl-b154-amendment6-height-clock-self-fixed
description: BL-B154 amendment 6 (height overshoot, no fixed collective floor) traced ALIGNED on both passes — found the architect's own pass had quietly left height's wait-clock lead on the rate, not the value, through two amendments after a note claimed it was fixed, and fixed it in the same pass
metadata:
  type: project
---

DCS World video game add-on. BL-B154 (one flight law for mode 1), amendment 6 (2026-12-05, card 2's height
overshoot: D6-1 removes the fixed collective floor, D6-2 moves the height clock from waiting on climb rate to
waiting on height itself, D6-3 has the lift row anticipate the lift the vertical speed is about to cost, D6-4
gives the toy the same loss). Both per-amendment and whole-plan checks: ALIGNED, no blocking findings.

**The real whole-plan catch, and why it needed the whole-plan check rather than the per-amendment one.** The
amendment-4 whole-plan check (2026-12-05) carried forward an open question — "does D4-1 (every reference waits
by its own clock, not copying the aircraft's rate) apply to height and speed too, or only heading?" — and a later
note in the same file ("Note: the D4-1 sibling-mechanism question is closed... D4-1 was built for speed and
height as well as heading") reported it answered. Amendment 6's own account shows the note was true only in
part: height's clock *did* stop copying the aircraft's rate (the D4-1 defect proper), but its **lead quantity**
stayed the climb rate (`lead_height_rate_mps`), not the height itself — unlike heading (5° lead) and speed (3 m/s
lead), which already waited on their own planned *value*. This is a narrower, easy-to-miss gap: "D4-1 applied"
and "waits on the right quantity" are two different claims, and the amendment-4 note's wording ("built for... as
well as heading") reads as settling both. The bench then found the consequence: a clock built on the rate can
**stop for good** — once the plan's vertical speed is far enough ahead, the clock halts, the aircraft flies to a
plan that no longer moves, closes the gap in rate but never in height, and the clock never restarts. Card 2 was
0.24 m/s from the start of exactly that (1.36 against a 1.6 m/s stop point) — i.e., this was not a theoretical
gap, it nearly fired in the very flight that found the overshoot it was checked against.

**How to apply:** when a later amendment's own diagnosis touches a mechanism an earlier whole-plan check marked
"closed" via a user quote or a build note, re-read what the note actually claims fixed, not just that something
was fixed. "Built for X too" can be true of the headline defect (copying the aircraft's rate) while a narrower
property of the same mechanism (which quantity the lead is measured in) stays unfixed — the two are easy to
conflate because they live in the same sentence and the same commit. This amendment caught and fixed its own gap
in the same pass (self-audited, like the amendment-5 `speed_accel_cap_mps2` scoping gap in
[[project_bl_b154_amendment5_u80_not_wired]]), so no Finding was raised — but it is the kind of thing worth
re-checking explicitly on every "is the earlier note still true" pass rather than trusting the note's own words.

**What also traced cleanly (for calibration), verified in code rather than the plan's prose alone:** `a_need`/
`a_lo` (the floor's protective line, `flight_law_one.lua:1212-1217`) is computed independently of `wait.h` and
never multiplied by it — only the routine plan's own acceleration (`nx.ref_h.a`, line 1198) is scaled by the
clock. So the new height-clock mechanism cannot be read by ground avoidance or the floor, the opposite of the
BL-16 retro's warning shape (a protective branch fed by a routine goal). D6-1 (removing the fixed collective
floor for descent) was checked against "what stops the sortie-12 lurch from coming back": not one replacement
bound but a stack (the plan's own 8 m/s descent cap, its build-up rate, the collective's pace, D6-2's wait,
D6-3's anticipation), each named with its own source, and the plan's own bench table shows the worst case (a take
already sinking 12 m/s) arrested without the collective pinning on its stop — the lurch's actual cause (an
unbounded demand with no goal-level cap) is what is gone, not the aircraft's ability to reach a low collective
when the plan genuinely asks for one.

Related: [[project_bl_b154_amendment5_u80_not_wired]] (the sibling case of a plan catching its own earlier gap on
a shared/scoped constant), [[project_bl_b154_whole_plan_self_audited]] (why this plan's self-audit habit makes
most per-amendment tracing confirmatory rather than discovery).
