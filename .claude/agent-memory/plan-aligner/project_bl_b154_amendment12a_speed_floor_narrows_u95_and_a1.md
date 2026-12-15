---
name: bl-b154-amendment12a-speed-floor-narrows-u95-and-a1
description: BL-B154 amendment 12a (135 km/h best-climb speed) traced CONCERNS on the whole-plan check — D12-11's speed-gated climb cap silently narrows the settled U95/U97 "no performance top for ground need," and parking D12-1 removes A1's own rank-1 mechanism from exactly the case A1 was written for
metadata:
  type: project
---

BL-B154 (one flight law for mode 1), amendment 12a, checked 2026-12-08 against
`plans/flight-law-one-law/alignment.md`. Verdict: CONCERNS, both per-amendment and whole-plan. This is the
first time this plan's whole-plan check (run at every amendment boundary, per `[[project_bl_b154_whole_plan_self_audited]]`)
found a genuine cross-amendment interaction the per-amendment trace alone would have missed, rather than
confirming what the plan already disclosed about itself.

**The shape, matching the task's own worked example (BL-16's two sound-alone amendments combining into an
upset):** amendment 10 answered U95/U97 — ground avoidance (the height plan's climb for ground, D10-1) "may
use whatever climb the aircraft can deliver," no performance top, because "the collective's own lines (rotor
RPM, engine RPM, control left) ... bound it" was assumed sufficient. Amendment 12a's own trace then showed
that assumption was wrong at 100 km/h: those rank-1 lines did not catch the problem until the nose was already
45-57 degrees off, because the actual proactive rank-1 check for this case (D12-1, a pedal-exhaustion line on
the collective) was never built. Amendment 12a's fix (D12-11) gates D10-1's uncapped-by-ground upper rate by
current speed (`open`, 0 at 100 km/h, 1 at 135 km/h) — a real, well-grounded correction, but it is a narrowing
of U95/U97's "no performance top," and nowhere does the plan say so. A reader checking only the Decisions
block would still believe ground avoidance has no performance top at any speed.

**The second interaction:** A1 (settled 2026-12-04, the goal check's own finding) is "the collective comes
down when the rate of change exceeds what cyclic and pedals can compensate" — this is D12-1's own job, and
OL14 ("protection only adds a demand; order: controllable, then ground, then rest") depends on it as the
rank-1 check that sits above the floor's protective need. Amendment 12a parks D12-1 (user-accepted: "proposal
1 and 2 accepted," "then maybe neither protection law is needed"), leaving the floor's need (D9-5, rank 2,
explicitly *not* bounded by `open` by design) as the only path that can still drive the collective to its top
under 135 km/h, caught only reactively by the existing control-left line (pitch/roll, not yaw) — the same late
chain amendment 12's own measurement showed. Disclosed as Risk (13) item 1, tested cautiously (card 10 row 2,
hand near controls), but its deferral target is "a later card" with no number, and the one named stage
(Stage 7's `left_yaw`) is scoped to slow flight/hover — nothing confirms it will cover the at-speed case this
risk lives in.

**Why this was CONCERNS, not MISALIGNED:** both gaps are disclosed as Risks, user-accepted for the measured
case, and tested with a safety net. The purpose stated in the Decisions block ("avoid the rotor RPM drop") is
delivered for the case that was actually measured (a commanded full climb at 100 km/h, now capped by D12-11)
and left open, on the user's own acceptance, for the unmeasured one. What's missing is naming the two
decisions it touches (U95/U97, A1) as touched, not a wrong design choice.

**How to apply next time:** when a later amendment caps or re-scopes a mechanism that an earlier `U<n>` made
*unconditional* ("whatever it can deliver," "no performance top," "the collective comes down when..."), check
whether the new condition (here: a speed threshold) is named anywhere against that `U<n>`'s own number, not
just described as new behaviour. Grep the `U<n>` number and its key phrase across the amendment that might be
touching it, same as `[[project_bl16_mode1_recut_u6_reopens_settled_e9]]` for a different plan. This is the
general case of what root CLAUDE.md's "Sane values, always" worked example (BL-16's two upsets) and this task's
own briefing describe — not every such interaction is a defect, but every one needs to be said out loud.

Related: `[[project_bl_b154_whole_plan_self_audited]]` (earlier amendments where the architect's own self-audit
did the whole-plan check's job already), `[[project_bl_b154_amendment9_u90u91_not_backpropagated]]` and
`[[project_bl_b154_amendment10_schedule_vs_decisions]]` (the same plan's two prior CONCERNS, both about a
number or reframing not reaching every section — this one is about a *mechanism's scope*, not a number).
