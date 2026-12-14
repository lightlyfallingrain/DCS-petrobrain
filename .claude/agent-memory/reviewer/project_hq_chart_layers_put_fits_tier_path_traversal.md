---
name: project_hq_chart_layers_put_fits_tier_path_traversal
description: RC-4 Stages 2.4-2.6 review outcome (plans/hq-chart-layers/review-stage2-4-6.md) -- one required fix (PUT /api/v1/fits tier path traversal), everything else in scope (Coons-patch math, split_segment, navaid identity, sheet_shifts, docs, fits-dir/gitignore) verified clean by direct reading and mutation testing, not just the implementation log.
metadata:
  type: project
---

Reviewed `2ec24f92^..a3c46848` on `feature/hq-chart-layers` (full review:
`plans/hq-chart-layers/review-stage2-4-6.md`). Verdict: APPROVED WITH MINOR FIXES.

**The one required fix**: `server.py`'s new `PUT /api/v1/fits/<terrain>/<tier>` route (Stage 2.5)
validates `terrain` against the known set but never validates `tier`, unlike every sibling route
in the same file (`_handle_tier_info`, `_calibration_store`). See
[[feedback_new_route_must_match_sibling_routes_terrain_tier_validation]] for the general lesson.
Not caught by the Stage 2.1-2.3 security pass because the route didn't exist yet; no security pass
has run on [2.4, 2.5] as of this review (implementation.md's own "still owed" list).

**What held up well, confirmed by reading the source and by mutation testing, not the
implementation log's claims alone**: the Stage 2.4b "481 m held-out error" stop-and-report, and
its correction (the offset field carried TM-vs-chart projection curvature, not paper distortion;
the redesign moved the fit to pixel space with no `base_model` term) -- this is a real example of
"a derived field needs validating against a direct measurement before being trusted as ground
truth," worth citing generally. The seam-crossing anchor-per-side fix and `_cell_corners`'
line-intersection approach are both correct and test-defended (confirmed by forcing
`_line_intersection` to always return `None` and watching the right tests go red). Point-in-polygon
ownership at a shared cell edge is made deterministic by a sorted build order, not incidental dict
ordering. `split_segment`'s gap guard, the `navaid_gate`-survives-a-`--watch`-rebuild fix
(`_carry_navaid_gate`), and `chartfit_solve.sheet_shifts` (U21's sheet-coherence check) are all
real and mutation-tested, not decorative.

**Process note**: this review used three parallel forks of the Reviewer role, each owning a
disjoint file set (Coons/curve-model math; server API/round-trip/navaid-identity/fits-dir;
calibration.js/docs/general scan), running in the *same* (non-isolated) worktree -- each restored
its own mutations cleanly and none collided with another's in-progress edit, but this was
observed, not guaranteed by the tooling; a future multi-fork review on overlapping files should
watch for this more carefully. I independently re-ran the full format/lint/mypy --strict/pytest/
node-test suite myself rather than trusting any fork's or the implementation log's reported
numbers, and they matched exactly (349 passed/2 skipped Python, 323 passed JS, mypy --strict
clean on src and every touched test/tool file).

See also [[hq-chart-layers-stage2-3-clicks-review]], [[project_hq_chart_layers_stage1_dcs_coords_approved]].
