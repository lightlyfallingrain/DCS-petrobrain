---
name: mgrs-corner-vs-centre-and-finite-but-absurd
description: dcs-coords' mgrs_to_wgs84 returns the SW corner (old world-model code returned the centre); pyproj's TM transform never produces NaN/Inf for an out-of-theatre point, it just produces large-but-finite nonsense
metadata:
  type: project
---

Two findings from reviewing `refactor/dcs-coords` (2026-12-11), useful for any future coordinate
or sane-values review:

**1. `dcs_coords.mgrs.mgrs_to_wgs84` returns the grid cell's south-west corner.** The pre-refactor
`world-model/src/coordinates/mgrs.py` added `+ scale/2.0` to both easting and northing (cell
centre); the shared library dropped that offset (SW corner). At MI's always-5-digit precision
(`scale=1`) the two conventions differ by ≤1 m, so it doesn't matter there, and `mission-
interpreter/src/coords/__init__.py`'s `mgrs_to_position` docstring says so explicitly. But
`world-model/src/api/server.py`'s `/mgrs_to_position` endpoint has no digit-count floor on its
caller — a 1-3 digit request there would see a materially larger (tens of metres) shift. Check this
again if a new caller of that endpoint appears, or if MI's regex ever accepts shorter MGRS forms.

**2. `pyproj`'s Transverse Mercator transform never raises or returns NaN/Inf for an out-of-domain
point — it returns large, finite, nonsensical coordinates instead.** Verified empirically:
`wgs84_to_dcs("Syria", lat, lon)` for points tens of thousands of km from Syria returns ordinary
finite floats (e.g. -16,504,139 m). So "no NaN/Inf reached downstream" is **not** sufficient evidence
that a coordinate-math-adjacent sane-values check is satisfied once a bounds/refusal check is
removed — the failure mode without the bound is "confident-looking wrong answer", not a crash or an
obviously-malformed value. Relevant whenever a region-bounds or distance-sanity check is proposed
for removal near coordinate math: the thing it was guarding against doesn't announce itself.
