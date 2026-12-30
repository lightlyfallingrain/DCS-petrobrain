"""Mark geometry: the origin-mark bearing/distance offset and the
snail-reference resolution.

**Import direction**: this module imports `store.models.Region` (world-
model's own built-region shape) directly -- the same in-process world-
model seam `belief.enrichment`/`belief.tools` already use, not a second
exception. The package rule (`mission_memory` imports `belief`, never the
reverse) says nothing about the world-model seam, which is
sanctioned project-wide (root `CLAUDE.md`, "Subprojects").

Both public functions below take an already-loaded `Region` (`body.py`'s
own `load_only_region` call, the same one `_maybe_switch_theatre` already
makes at mission-start/theatre-switch) rather than re-deriving theatre
extent from scratch -- `point_in_built_region` is the one bounds check
both share (one helper, not two hand-rolled bbox comparisons)."""

from __future__ import annotations

import functools
import math

from dcs_coords import dcs_to_wgs84, wgs84_to_dcs
from dcs_coords.mgrs import utm_to_wgs84, wgs84_to_mgrs, wgs84_to_utm
from dcs_coords.snail import snail_to_dcs
from store.models import Region

#: Spacing of the points walked along a region's edges to find the UTM
#: zones and MGRS bands it spans: far below any zone's width.
_EDGE_STEP_M = 2_000.0


@functools.lru_cache(maxsize=8)
def region_zones_and_bands(
    theatre: str, region: Region
) -> tuple[tuple[int, ...], tuple[str, ...]]:
    """The UTM zones and MGRS band letters `region` spans on `theatre`'s
    projection, derived, not tabled (WM-M17: any terrain). Zones are
    meridian strips and bands latitude stripes, so each one meeting the
    rectangle crosses its edges or holds its centre: the edges are walked
    every `_EDGE_STEP_M`, plus the centre. Empty when `theatre` has no
    projection."""
    cx, cz = region.centre_x, region.centre_z
    hx, hz = region.half_extent_x_m, region.half_extent_z_m
    steps_x = max(1, math.ceil(2 * hx / _EDGE_STEP_M))
    steps_z = max(1, math.ceil(2 * hz / _EDGE_STEP_M))
    points = [(cx, cz)]
    for i in range(steps_x + 1):
        x = cx - hx + 2 * hx * i / steps_x
        points += [(x, cz - hz), (x, cz + hz)]
    for j in range(steps_z + 1):
        z = cz - hz + 2 * hz * j / steps_z
        points += [(cx - hx, z), (cx + hx, z)]
    zones: set[int] = set()
    bands: set[str] = set()
    for x, z in points:
        try:
            lat, lon = dcs_to_wgs84(theatre, x, z)
            zone_band = wgs84_to_mgrs(lat, lon).split()[0]
        except ValueError:
            continue
        zones.add(int(zone_band[:-1]))
        bands.add(zone_band[-1])
    return tuple(sorted(zones)), tuple(sorted(bands))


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
    """Grid north of the origin mark's own natural UTM zone -- the
    origin's `dcs_to_wgs84` position's own zone pick (`wgs84_to_mgrs`'s
    zone, never a theatre-wide or universal one), add the bearing/
    distance offset in UTM metres, convert back. `None` if the origin
    does not resolve on `theatre`'s own projection (defensive -- every
    real caller already has a registered theatre by the time a mark
    exists), the UTM round-trip produces a non-finite intermediate
    (`utm_to_wgs84` degrades to `(inf, inf)` rather than
    raising for an extreme-enough offset, confirmed empirically against a
    real `pyproj` install; checked explicitly here rather than relying on
    `point_in_built_region`'s `<=` comparisons happening to reject NaN/Inf
    too), or the result falls outside `region`'s built extent (the real
    off-map backstop)."""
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
    """Try the two-letter square's reference in every `(zone, band)` pair
    the region spans (`region_zones_and_bands`) -- band cannot be fixed
    to ownship's own current band: Afghanistan and
    Syria genuinely span two MGRS bands
    (R/S, split around 32 degrees N), so a pilot naming a square on the
    far side of that boundary from ownship would otherwise never see it
    tried. Keep the in-bounds candidates (`point_in_built_region`); none
    in bounds -> `None` ("unable, not on this map"); exactly one -> it;
    more than one (zone duplicates reachable on Kola; a band the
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

    `None` also when the region spans no zone, or ownship's own position
    does not resolve on `theatre`'s projection (both defensive -- every
    real caller already has a convertible theatre and a live ownship
    sample)."""
    zones, region_bands = region_zones_and_bands(theatre, region)
    if not zones:
        return None
    try:
        ownship_lat, ownship_lon = dcs_to_wgs84(theatre, ownship_x, ownship_z)
    except ValueError:
        return None
    ownship_band = wgs84_to_mgrs(ownship_lat, ownship_lon).split()[0][-1]
    # Ownship's own current band is always tried, unioned with every band
    # the built region spans -- the band-crossing case.
    bands = {ownship_band} | set(region_bands)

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
