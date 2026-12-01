---
name: project-bl16-altitude-tolerance-rides-onto-floor-crossing
description: BL-16 "Fly it like the pilot" post-review additions — a 10% AGL tolerance stated for holds/level-offs was also used to excuse a floor-crossing toy-plant test, riding a routine rule onto a protective invariant's own "never" without a separate decision.
metadata:
  type: project
---

Checked three small plan.md additions (plan-check resolution decoupling U31 from floor/terrain
triggers; a toy-plant gate loosened to qualitative per user direction; a new "altitude tolerance,
10% of set AGL" rule) plus a required whole-plan check (`plans/flight-lift-vector/alignment.md`,
"Plan check — 2026-11-30 — plan-check resolution, toy-plant G note, altitude tolerance" and
"Whole-plan check — 2026-11-30 (second)").

**Finding:** the altitude-tolerance section's first two bullets (holds/level-offs get ±10% AGL;
break budget stays absolute, 10% only after roll-out) are clean and consistent with the earlier
goal checks (M3 E1/E7, LV-2 BE4: "never below the floor"). The third bullet ("Floor arrest:
measured against the 40 m floor, 10% is 4 m, so the −0.02 m crossing is within tolerance") applies
the same number to `floor_binding`'s own crossing margin — the exact mechanism E1/E7/BE4 name as
absolute, and that `TestLV2ReworkRealAircraftNeverCrossesTheFloor` is named for. The actual case
(2 cm) is trivial and the user already called it insignificant on its own terms (Review Flag 1) —
the risk is the generalisation on file, not this instance: nothing bounds how far "10% of AGL" could
later be read against a real floor/terrain crossing at a higher hold altitude (50 m at 500 m AGL).

**Why this is the shape to watch for:** a rule stated for a routine case (hold/level-off excursion)
sitting in the same section as, and worded broadly enough to cover, a protective trigger's own pass
criterion — the same shape as the BL-16 upset this whole-plan-check procedure exists to catch (M3's
U21 height feeding the terrain look-ahead + "needed means needed" uncapping it), just smaller in
consequence here because the measured case is 2 cm. Root `CLAUDE.md` "Sane values, always" ranks a
protective need above a routine one; a routine tolerance rule should not be the thing that defines
how far a protective trigger is allowed to miss, even when the one measured instance is harmless.

**How to apply:** when a plan states a tolerance/relaxation for one case (a hold, a routine shaper)
and then separately applies the same number to justify a result on a *protective* mechanism's own
named invariant ("never crosses", "never below"), treat that second application as a narrowing of
the protective invariant and flag it — even if the measured instance is small and already
user-blessed as insignificant. Ask whether the tolerance is meant to generalize to the protective
margin or only to the one accepted case; recommend scoping it narrowly unless the user says
otherwise.

See also [[project_bl16_mode1_recut_u6_reopens_settled_e9]] and the whole-plan-check procedure in
`docs/BEHAVIOUR_ALIGNMENT.md` / `AGENTS.md` "Behaviour alignment".
