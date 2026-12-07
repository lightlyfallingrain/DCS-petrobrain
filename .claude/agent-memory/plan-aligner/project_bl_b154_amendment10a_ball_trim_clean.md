---
name: bl-b154-amendment10a-ball-trim-clean
description: BL-B154 amendment 10a (D10-8, the sideslip-at-rest trim learns from the ball's offset in degrees) traced ALIGNED on both passes; a leftover documentation block was the only finding
metadata:
  type: project
---

DCS World video game add-on. BL-B154 (one flight law for mode 1), amendment 10a (2026-12-07, design only,
architect pass at `98b108cc`). D10-8 fixes a regression amendment 10 itself disclosed as a Risk: once D10-5
took the pedals off the ball (closing on the sideslip off rest in degrees instead), D10-7's own stated purpose
("the ball still teaches the sideslip at rest, in level flight") had no mechanism left — its dead zone
("ball within `beta_rest_ball` of centre") only opened when the trim was already wrong *and* the ball
happened to centre by coincidence, so nothing was ever learnt (five strict xfails pinned it). D10-8 removes
that dead zone from the learner (keeps it only for the take, D8-3/U87, unchanged), converts the ball's offset
to a sideslip-at-rest offset via a measured function of speed (`g = 5.8e-7 × V²`, ball per degree), and gates
learning on a new "ball live within 0.6 s" check instead. Verdict both passes: ALIGNED.

**Confirmed design-only by grep, not by trusting the plan's own label.** `flight_law_one.lua` has zero hits for
`ball_per_deg`, `ball_seen`, `ball_age`, `beta_rest_rate_deg_s`, `beta_rest_ball_live_s`; `M.beta_at_rest`
(line 1137) still carries the pre-10a ball-centred dead zone the plan's own (8a) names as the bug. Worth
checking even when a plan says "design only, no law code is changed" — it is cheap to verify and this project's
dominant failure mode is trusting an account of state over the state itself.

**The one thing worth flagging for calibration: a narrow "don't learn from a frozen signal" check is not the
same shape as the project's parked "fly through a frozen cockpit" decision, even though both read the same
staleness.** U94 was parked twice (2026-12-07, same day) as "probably a Windows thing that Player needs to
handle, not Petrovich" — D10-6 (controls from last command, collective capped, ball not read while stale) was
explicitly not built because of it. D10-8 reads the ball again and withholds *learning* when it has not
changed for 0.6 s, which looks on first glance like reopening the same ground. It does not: D10-8 never flies
the controls differently, never reads rotor RPM, never caps the collective — it only refuses to teach a trim
from a provably dead input (measured: a live ball never read the same value for >0.47 s in 12 534 s of real
flight, so the check can only trip on a genuinely frozen signal). The plan states this distinction itself
("This is not D10-6... two stored numbers for one reader") and it holds up under inspection. **How to apply:**
when a later mechanism re-reads a signal a parked decision was about, check what the new mechanism *does* with
staleness (withhold one computation vs. substitute flight-control behaviour) before treating it as reopening
the parked question.

**The one Finding: a Co-moving Fields subsection, not touched by 10a, still describes the parked D10-6 as live
state transitions (`stale_s`, `cockpit_stale_s`, `stale_collective_max`, "the collective's ceiling... computed
from the stale bound") immediately beside the one row 10a correctly updated (`beta_trim`'s transition, "never
learnt from a ball that stood still").** This is amendment 10's own leftover from the same-day U94 parking,
not something 10a introduced, and it is pure documentation staleness — `flight_law_one.lua` has no such state,
matching the "Affected Modules" section's own correct "As built (D10-6 parked)" note elsewhere in the same
file. Non-blocking; a one-line housekeeping fix (mark those rows superseded) would finish what the rest of the
amendment-10 sections already did.

**Whole-plan check (amendments 5, 8, 10, 10a — the pedals and the sideslip at rest): clean.** D5-3's turn/bank
gate and D10-7's vertical-speed/collective-steadiness gate are both explicitly carried "unchanged" into D10-8's
own condition list, and only the ball-related condition is swapped (dead zone removed, live-check added).
Grepped D10-8's full text for `a_need`/`left_i`/`a_lo`: zero hits — a routine learner with no path into any
protective branch, the same conclusion every prior amendment on this plan reached.

Related: [[project_bl_b154_amendment8_sideslip_function_of_speed]] (the sibling amendment this one's dead-zone
bug was found in), [[project_bl_b154_whole_plan_self_audited]] (why this plan's running self-audit habit makes
most tracing confirmatory), [[project_bl_b154_amendment10_schedule_vs_decisions]] (the prior amendment's two
findings, same day, same backpropagation-gap shape — not repeated here because 10a's own sections were
internally consistent except for the one leftover block noted above).
