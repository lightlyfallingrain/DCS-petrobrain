---
name: project_dcs_coords_mgrs_boundary_already_hardened
description: dcs-coords' mgrs.py / mission-interpreter's nav-recompute boundary already applies the project's known NaN/Inf/malformed-input lesson correctly -- checked on refactor/dcs-coords (2026-12-11), not a repeat finding.
metadata:
  type: project
---

`refactor/dcs-coords` (merged to main 2026-12-11) moved MGRS/UTM math into `dcs-coords/src/
dcs_coords/mgrs.py` and gave mission-interpreter its own in-process `coords/__init__.py` wrapper,
replacing a world-model HTTP round trip for `POST /missions/{key}/nav-recompute`. Checked this
boundary specifically for the recurring class this project's memory already flags
(`project_nan_infinity_int_conversion_at_lan_boundary.md`: `isinstance(x, int|float)` passing
NaN/Infinity through to an unguarded `int()`) and it is **not present here**:

- `dcs_coords/mgrs.py`'s every public function (`wgs84_to_mgrs`, `mgrs_to_wgs84`, `wgs84_to_utm`,
  `utm_to_wgs84`) checks `math.isfinite` on every float input before using it, and raises
  `ValueError` on any malformed/out-of-range component (zone 1-60, band in `_BAND_LETTERS`,
  column/row in their respective sets, digit groups 1-5 chars). No `int()` call anywhere converts
  an unchecked float.
- `mission-interpreter/src/service/server.py`'s `_optional_number` (parses `course_deg`/
  `distance_km` from the `nav-recompute` JSON body) converts with `float()`, never `int()` — so
  even though `json.loads` lets NaN/Infinity through, they survive as `float('nan')`/`inf` and are
  caught one call later by `nav_edit.py`'s explicit `math.isfinite(course)` /
  `math.isfinite(distance_km)` checks before any arithmetic uses them.
- Every call into `coords.mgrs_to_position` is wrapped `try/except ValueError` at its one call site
  (`nav_edit.py:_resolve_waypoint`), and `ValueError` is confirmed (by reading `dcs_coords/mgrs.py`
  and `dcs_coords/__init__.py` in full) to be the *only* exception type either module ever raises —
  so the catch is complete, not partial.
- Verified empirically (not assumed) that `wgs84_to_dcs`/`dcs_to_wgs84` stay finite even at the
  worst-case magnitude this one endpoint can produce: 500 chained `leg`-defined waypoints at
  `MAX_LEG_KM=1000` each (500,000 km total drift) still returns a finite result against `Syria`'s
  registered Transverse Mercator projection. This is the ceiling to re-check if `MAX_LEG_KM` or
  `_MAX_NAV_EDIT_WAYPOINTS` (`mission-interpreter/src/service/server.py`) ever changes.

**Why this is worth recording rather than re-deriving next time**: this boundary was named in the
dispatching task as the specific risk to check (user-flagged pattern, same shape as the BL-B104
finding), and it came back clean on full read, not a cursory one. A future review of the same
`dcs_coords`/`coords`/`nav_edit.py` trio can cite this rather than re-reading all four files, unless
the code there has changed since 2026-12-11.

See also [[project_nan_infinity_int_conversion_at_lan_boundary]] for the pattern this checks
against, and `plans/dcs-coords-refactor/security.md` for the full Mode 2 report.
