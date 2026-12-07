---
name: bl-b154-amendment10a-ball-trim-verified
description: BL-B154 amendment 10a (D10-8, ball-offset-in-degrees trim learner) reviewed APPROVED; how the dead-zone-removal was checked at all four beta_at_rest call sites
metadata:
  type: project
---

Amendment 10a fixed a disclosed regression from amendment 10: with `slip_pedals` on, the
sideslip-at-rest learner (`step_steered`) only opened its gate when the ball happened to already be
centred, which a wrong trim prevents by construction — so once D10-5 stopped the pedals from ever
driving the ball to centre, the learner could never run. D10-8's fix: convert the ball's offset to
degrees of sideslip (`ball_deg = (ball - ball_centre) / g`, `g = ball_per_deg_k × V²`) and chase the
sideslip at which the ball *would* centre, instead of waiting for it to already be there.

**The mechanism to check on any future amendment to `M.beta_at_rest`**: it takes an `any_ball`
parameter that drops the ball-centred dead zone from the gate. There are exactly four call sites —
`init_at_take` (no arg → keeps the dead zone, the take still needs a centred ball per D8-3/U87),
the `slip_pedals == 0` `elseif` branch (no arg → keeps it, matching "the law before amendment 9"),
and the new D10-8 block (`true` → drops it). Grepping `beta_at_rest(` and reading all four call
sites, not just the new one, is what confirms a dead-zone removal landed only where the plan says
it should and nowhere else — a one-sided read of just the new branch would have missed whether the
old behaviour was actually preserved at the other three.

**Mutation that is cheap and worth repeating**: setting the new `live` condition to `local live =
true` and re-running `test_bo_a_ball_standing_still_teaches_nothing` turns it red exactly as the
implementation record's own counterfactual claims (-13.5° vs the asserted -0.31 to -0.25° band).
This is the right one-line mutation for any "a frozen reading teaches nothing" claim in this
codebase: the gate is one boolean `or`-chain, and deleting one clause is a 30-second check.

See `plans/flight-law-one-law/review-stage1-amendment10a.md` for the full review (APPROVED, no
required fixes).
