"""Mark geometry -- `plans/set-mark/plan.md` Stage 4: the origin-mark
bearing/distance offset (D4) and the snail-reference resolution (D7,
REVISED by Amendment 1).

**Import direction**: this module imports `store.models.Region` (world-
model's own built-region shape) directly -- the same in-process world-
model seam `belief.enrichment`/`belief.tools` already use, not a second
exception. Decision 1's own rule (`mission_memory` imports `belief`,
never the reverse) says nothing about the world-model seam, which is
sanctioned project-wide (root `CLAUDE.md`, "Subprojects").

Both public functions below take an already-loaded `Region` (`body.py`'s
own `load_only_region` call, the same one `_maybe_switch_theatre` already
makes at mission-start/theatre-switch) rather than re-deriving theatre
extent from scratch -- `point_in_built_region` is the one bounds check
both share (Stage 4's own instruction: "one helper, not two hand-rolled
bbox comparisons")."""

from __future__ import annotations

import math

from dcs_coords import dcs_to_wgs84, wgs84_to_dcs
from dcs_coords.mgrs import utm_to_wgs84, wgs84_to_mgrs, wgs84_to_utm
from dcs_coords.snail import snail_to_dcs
from store.models import Region

#: D6's own computed table (`plans/set-mark/plan.md` Decision 6) -- the
#: real UTM zones each theatre's built region spans, computed directly
#: from each theatre's own already-published WGS84 bounding box
#: (`world-model/research/2026-10-04-multi-theatre-afghanistan-caucasus-
#: recon.md`, `2026-09-05-m7-syria-theatre-extent.md`,
#: `2026-10-05-kola-caucasus-theatre-recon.md`). Deliberately **not**
#: derived from `dcs_coords.projections.THEATRE_PROJECTIONS` -- that
#: registry carries each theatre's own Transverse Mercator fit (what
#: `dcs_to_wgs84`/`wgs84_to_dcs` use), a different thing from the real
#: UTM zone(s) the theatre's geography happens to span; D4's "origin
#: mark's own natural UTM zone" and this table's "every zone the theatre
#: spans" are two deliberately separate registries.
_THEATRE_UTM_ZONES: dict[str, tuple[int, ...]] = {
    "Syria": (36, 37),
    "Afghanistan": (41, 42, 43),
    "Caucasus": (37, 38),
    "Kola": (32, 33, 34, 35, 36, 37, 38),
}

#: The MGRS band letter(s) each theatre's built region spans -- latitude-
#: only (an 8-degree stripe; band is a pure function of latitude, not
#: longitude), computed directly from each theatre's own already-
#: published WGS84 bounding box, the same sources `_THEATRE_UTM_ZONES`
#: above cites. **Review fix (`plans/set-mark/review.md` Required Fix
#: 1)**: `resolve_snail` used to fix band to ownship's own current
#: position on the false premise that every theatre sits well inside one
#: band; checked directly via `dcs_coords.mgrs.wgs84_to_mgrs` against each
#: theatre's bound, both Afghanistan (lat 29.7358-38.4958) and Syria (lat
#: 31.194762-37.999037) straddle the band boundary at 32 degrees N (band
#: R, 24-32N, meets band S, 32-40N); Caucasus (lat 40.8298-45.7123) and
#: Kola (lat 64.1203-71.0246) each sit entirely inside one band (T and W
#: respectively).
_THEATRE_MGRS_BANDS: dict[str, tuple[str, ...]] = {
    "Syria": ("R", "S"),
    "Afghanistan": ("R", "S"),
    "Caucasus": ("T",),
    "Kola": ("W",),
}


def point_in_built_region(x: float, z: float, region: Region) -> bool:
    """Whether `(x, z)` falls inside `region`'s own built extent."""
    return (
        abs(x - region.centre_x) <= region.half_extent_x_m
        and abs(z - region.centre_z) <= region.half_extent_z_m
    )


def offset_from_mark(
    origin_x: float,
    origin_z: float,
    bearing_deg: float,
    distance_m: float,
    theatre: str,
    region: Region,
) -> tuple[float, float] | None:
    """D4: grid north of the origin mark's own natural UTM zone -- the
    origin's `dcs_to_wgs84` position's own zone pick (`wgs84_to_mgrs`'s
    zone, never a theatre-wide or universal one), add the bearing/
    distance offset in UTM metres, convert back. `None` if the origin
    does not resolve on `theatre`'s own projection (defensive -- every
    real caller already has a registered theatre by the time a mark
    exists), the UTM round-trip produces a non-finite intermediate (
    `[[BL-B156]]` -- `utm_to_wgs84` degrades to `(inf, inf)` rather than
    raising for an extreme-enough offset, confirmed empirically against a
    real `pyproj` install; checked explicitly here rather than relying on
    `point_in_built_region`'s `<=` comparisons happening to reject NaN/Inf
    too), or the result falls outside `region`'s built extent (the real
    off-map backstop, R5)."""
    try:
        lat, lon = dcs_to_wgs84(theatre, origin_x, origin_z)
    except ValueError:
        return None
    try:
        zone_band = wgs84_to_mgrs(lat, lon).split()[0]
    except ValueError:
        return None
    zone = int(zone_band[:-1])
    north = lat >= 0.0
    easting, northing = wgs84_to_utm(lat, lon, zone=zone)
    bearing_rad = math.radians(bearing_deg)
    d_east = distance_m * math.sin(bearing_rad)
    d_north = distance_m * math.cos(bearing_rad)
    new_easting = easting + d_east
    new_northing = northing + d_north
    if not (math.isfinite(new_easting) and math.isfinite(new_northing)):
        return None
    new_lat, new_lon = utm_to_wgs84(zone, north, new_easting, new_northing)
    if not (math.isfinite(new_lat) and math.isfinite(new_lon)):
        return None
    try:
        new_x, new_z = wgs84_to_dcs(theatre, new_lat, new_lon)
    except ValueError:
        return None
    if not point_in_built_region(new_x, new_z, region):
        return None
    return new_x, new_z


def resolve_snail(
    theatre: str,
    letter1: str,
    letter2: str,
    digits: str,
    ownship_x: float,
    ownship_z: float,
    region: Region,
) -> tuple[float, float] | None:
    """D7 (REVISED, Amendment 1): try the two-letter square's reference
    in every `(zone, band)` pair `_THEATRE_UTM_ZONES[theatre]` x
    `_THEATRE_MGRS_BANDS[theatre]` covers -- band cannot be fixed to
    ownship's own current band (review fix, `plans/set-mark/review.md`
    Required Fix 1): Afghanistan and Syria genuinely span two MGRS bands
    (R/S, split around 32 degrees N), so a pilot naming a square on the
    far side of that boundary from ownship would otherwise never see it
    tried. Keep the in-bounds candidates (`point_in_built_region`); none
    in bounds -> `None` ("unable, not on this map"); exactly one -> it;
    more than one (D6: zone duplicates reachable on Kola; a band the
    square letters do not actually belong to can resolve to the same
    cell as the real band, via `mgrs_to_wgs84`'s own nearest-cycle
    fallback -- confirmed by direct computation, not assumed) -> the
    candidate nearest ownship.

    `letter1`/`letter2` are expected already resolved to single letters
    (the Lua grammar's own phonetic-alphabet word is mapped onto a
    letter by the caller, `body.py`'s `MarkActionOps.snail` closure --
    this function knows nothing about phonetic spelling). `digits` is
    the dash-joined snail depth string exactly as `rule_patterns.
    _consume_snail_digits` returns it (e.g. `"5-1-6"`).

    `None` also when `theatre` has no entry in `_THEATRE_UTM_ZONES`, or
    ownship's own position does not resolve on `theatre`'s projection
    (both defensive -- every real caller already has a registered
    theatre and a live ownship sample)."""
    zones = _THEATRE_UTM_ZONES.get(theatre)
    if zones is None:
        return None
    try:
        ownship_lat, ownship_lon = dcs_to_wgs84(theatre, ownship_x, ownship_z)
    except ValueError:
        return None
    ownship_band = wgs84_to_mgrs(ownship_lat, ownship_lon).split()[0][-1]
    # Ownship's own current band is always tried (it covers every theatre
    # that sits inside one band, and any test/synthetic geometry whose
    # band does not match this table), unioned with every band this
    # theatre's built region is actually known to span -- the fix for the
    # band-crossing case this function used to miss.
    bands = {ownship_band} | set(_THEATRE_MGRS_BANDS.get(theatre, ()))

    candidates: list[tuple[float, float]] = []
    for zone in zones:
        for band in bands:
            ref = f"{zone}{band} {letter1.upper()}{letter2.upper()} {digits}"
            try:
                x, z = snail_to_dcs(theatre, ref)
            except ValueError:
                continue
            if point_in_built_region(x, z, region):
                candidates.append((x, z))

    if not candidates:
        return None
    if len(candidates) == 1:
        return candidates[0]
    return min(
        candidates,
        key=lambda candidate: (
            (candidate[0] - ownship_x) ** 2 + (candidate[1] - ownship_z) ** 2
        ),
    )
