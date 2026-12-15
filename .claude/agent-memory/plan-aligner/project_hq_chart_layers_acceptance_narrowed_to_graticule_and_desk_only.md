---
name: project_hq_chart_layers_acceptance_narrowed_to_graticule_and_desk_only
description: hq-chart-layers U20 corrections 4-6 + U21 + U22 — two individually-reasonable amendments (navaid/airfield distrust, no-flight-test) together dropped every check of E1's own named ground truth (junction/bridge), and the ~100m claim quietly became a median with a ~210-280m tail
metadata:
  type: project
---

RC-4's per-cell graticule rewrite (U20 corrections 4-6) landed accuracy numbers (55 m typical,
210 m at 90% of minute ticks, 280 m at 90% of untested half-degree lines) that the plan and
`raster-chart-viewer/CLAUDE.md` state plainly — but the ROADMAP's own headline bullet ("good to
~100 m") was never updated to say the bound is a median, not a ceiling, for about one point in
ten. Grep caught it by comparing the stated headline against the plan's own dated correction
numbers, not by trusting either alone.

**The sharper finding was a whole-plan interaction, not a single amendment.** U21 (navaid/airfield
positions are known-wrong in DCS, so the accuracy claim moves onto the graticule) and U22 (no
flight test is possible, so acceptance becomes a desk-only graticule check) are each a reasonable,
user-approved response to a real problem. Read together, they removed every single acceptance step
that ever touched a road junction or a bridge — exactly what E1's own wording names as what the
pilot will judge by in the cockpit ("a road junction, a bridge, an airfield"). `fit_chart.py
cmd_fit_points` (the function the repaired Stage 5 desk check actually reads) writes only
`graticule`/`navaid` records; `world-model/tools/export_chart_control_features.py`'s
`road_junction` path and `runway_end` path (explicitly `"not implemented"` in its own code) are
reachable from nowhere in the final pipeline — confirmed by grepping the whole repo for the
script's own name, which turned up only the superseded Stage 2 gate-run record. Nobody decided to
drop junctions; it fell out of two separately-justified narrowings.

**How to apply:** when U21-shaped reasoning ("the obvious ground truth turned out to be
unreliable, so move the check onto something else") and U22-shaped reasoning ("no live check is
possible, so accept the desk check") land in the same plan, check what ground truth, if any, is
still being tested after both are applied — not just whether each one's own stated reason holds up
on its own. A `grep` for the function the *final* acceptance step actually calls (not the one the
plan originally described) is what surfaces a tool that still exists in the repo but is wired to
nothing.

See [[project_hq_chart_layers_cap_overflow_vs_e7]] and
[[project_hq_chart_layers_u18_homer_review_not_threaded]] for this plan's two earlier gaps (a
same-plan pattern: individually-sound amendments or recommendations whose combined effect on a
named expectation nobody re-checked). General enough for `docs/BEHAVIOUR_ALIGNMENT.md`'s
calibration cases: two amendments each solving a real problem by narrowing scope can jointly
remove all remaining coverage of the original expectation's own named ground truth.
