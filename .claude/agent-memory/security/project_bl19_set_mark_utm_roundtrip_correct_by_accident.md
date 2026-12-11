---
name: project_bl19_set_mark_utm_roundtrip_correct_by_accident
description: BL-19 Set Mark's offset_from_mark is safe against huge/NaN-producing distance_m only because point_in_built_region's <= comparisons reject NaN/Inf by IEEE 754 accident, not an explicit isfinite check -- verified empirically against a real pyproj install, filed BL-B156, not blocking.
metadata:
  type: project
---

Mode 2 deep analysis of `feature/bl19-set-mark`. `rules.actions.MARK_ACTIONS`'s `from_mark` bounds
`distance_m` to `0..100_000_000` (deliberately generous — the audio-adapter grammar's own
`MARK_MAX_DISTANCE_M = 1_000_000` is the real reachable ceiling, `rule_patterns.py`'s own comment
says so: "the real ceiling is the audio-adapter grammar's own MARK_MAX_DISTANCE_M; the off-map
bounds check inside mark.from_mark's own closure is the actual backstop").

**Checked that claim empirically rather than taking the comment's word for it** — installed a real
`pyproj` in a scratch venv and swept every bearing at both 1,000,000 m and 100,000,000 m against a
representative point in each shipped theatre, running `mark_geometry.offset_from_mark`'s own three
calls by hand (`dcs_coords.mgrs.wgs84_to_utm`/`utm_to_wgs84`, `dcs_coords.wgs84_to_dcs`). Result:
**nothing raises, at either distance.** At the extreme end `utm_to_wgs84` just returns `(inf, inf)`
for some bearings — `pyproj`'s inverse Transverse Mercator degrades silently for sufficiently
out-of-domain input rather than erroring — and `wgs84_to_dcs` passes `inf`/`nan` straight through
(neither function checks its *output* for finiteness, only `utm_to_wgs84`'s own *input*).

**Why it still comes out correct**: `point_in_built_region`'s two `abs(x - centre) <= half_extent`
comparisons are both `False` for `nan` (every comparison against NaN is false, IEEE 754) and for
`inf` (no finite half-extent is `>= inf`). So the function falls through to `return None` → the
action answers `OFF_MAP` → "unable, off the map" — the right outcome, reached by a comparison that
happens to have the right shape, not by an explicit `math.isfinite` guard anywhere in the path.
This is the *safe* direction of the pattern `[[project_nan_infinity_comparison_not_just_int_conversion]]`
and `[[project_law_clamp_does_not_reject_nan]]` warn about — here the comparison's own `<=` shape
is what rejects NaN, by luck of which operator was used, not a `!=`/`==`-based clamp that would
pass it through.

**Not filed as a required fix** — nothing in the full swept range (including the action's own
stated bound, wider than anything the grammar can ever hand it) actually crashes or admits a wrong
mark. Filed as `[[BL-B156]]` (body-layer backlog) because the correctness rests on an unrelated
comparison's accidental shape with no test pinning the NaN/Inf case specifically — a future
refactor of `point_in_built_region` (e.g. to a squared-distance check, which also happens to reject
NaN but is a different enough shape to deserve its own re-check) could silently reopen this.

**Method note for next time a numeric slot feeds coordinate-transform arithmetic**: don't stop at
"does the stated ActionParam bound look too wide" — install the real transform library in a scratch
venv and sweep the actual function across the full stated range, bearings included. Reasoning from
the code's own comments ("the real ceiling is X") is not the same as running it; this is the one
place in this feature where the comment was right, but it was right by a different mechanism than
the comment implied.

See also [[project_dcs_coords_mgrs_boundary_already_hardened]] and
[[project_snail_grid_boundary_follows_mgrs_pattern]] for the sibling coordinate-boundary checks this
compares against, and [[project_nan_infinity_int_conversion_at_lua_action_boundary]] for the
separate (already-fixed) NaN/Inf-at-Lua-action-argument gap this feature's new `mark.*` namespace
was checked against and found clean.
