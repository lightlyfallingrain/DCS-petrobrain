---
name: bl16-design-batch-avoids-cause-a-shape
description: BL-16 sortie-12 design batch deliberately uses mutually-exclusive routine/protective flags instead of one shared formula, to avoid repeating the Cause A upset shape; check the cross-reference is stated, not just inferable.
metadata:
  type: project
---

The 2026-12-01 "Sortie 12 design batch" amendment to `plans/flight-lift-vector/plan.md` added
several new routine-rank vertical/speed mechanisms (rate band, sink wall, collective floor, power
balance) on top of a protective branch that had just been fixed (debugger's A+B pass, same day)
for exactly this failure shape: Cause A was one formula/branch serving both a protective and a
routine purpose, which let an ordinary altitude-goal step read as a ground-avoidance emergency.

**Why:** the new batch's own `routine_vertical` flag is explicitly defined as the *negation* of
every protective flag (`no floor_binding, no terrain_binding, no pedal_binding, no break`), so the
new routine mechanisms and the protective branches are mutually exclusive by construction, not by
magnitude bound alone. That is the right shape — the opposite of the pre-U21 terrain branch's
single formula.

**How to apply:** when a plan adds a new "routine-rank" mechanism that shares a channel with an
existing protective one (vertical reference, speed reference, collective, pitch), check whether
the plan *states* the mutual-exclusivity cross-reference in one place, not just leaves it
inferable from two separately-defined flags written in different sections. Flagged as Finding 2
in `plans/flight-lift-vector/alignment.md`, "Plan check — 2026-12-01": the balance (`accel_scale`)
and the controllability-first pedal-capped speed-up both reach for the speed channel, and the plan
never cross-references `pedal_binding`'s role in `routine_vertical` against the balance's own
gating in one place, even though the two flag definitions, read together, do prevent the
conflict. Ask for an explicit test pinning it, not just the inference.

Also: when a protective branch's own *trigger* (not just its magnitude) gains a tolerance for the
first time (here, U38's `floor_relief_deadband_frac` on the ground-avoidance look-ahead, ≤ 50 m),
check Risks & Unknowns for a line of its own — the plan's sibling risk (HOLD mode's 10 % AGL
drift) got one, this did not, even though both derive from the same user quote ("10% also for the
floor, temporarily"). See [[project_bl16_p3p4_snapshot_and_midflight_direction]] and
[[project_bl16_mode1_recut_u6_reopens_settled_e9]] for the general pattern of a disclosed
exception needing to show up in every place a reviewer would scan, not just the section that
introduced it.
