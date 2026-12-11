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
    exists) or the result falls outside `region`'s built extent (the
    real off-map backstop, R5)."""
    try:
        lat, lon = dcs_to_wgs84(theatre, origin_x, origin_z)
    except ValueError:
        return None
    zone_band = wgs84_to_mgrs(lat, lon).split()[0]
    zone = int(zone_band[:-1])
    north = lat >= 0.0
    easting, northing = wgs84_to_utm(lat, lon, zone=zone)
    bearing_rad = math.radians(bearing_deg)
    d_east = distance_m * math.sin(bearing_rad)
    d_north = distance_m * math.cos(bearing_rad)
    new_lat, new_lon = utm_to_wgs84(zone, north, easting + d_east, northing + d_north)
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
    in every `(zone, band)` `_THEATRE_UTM_ZONES[theatre]` covers -- the
    band is the one ownship's own current position resolves to, since
    these theatres each span well under one 8-degree MGRS band (D6's own
    finding); only the zone genuinely varies. Keep the in-bounds
    candidates (`point_in_built_region`); none in bounds -> `None`
    ("unable, not on this map"); exactly one -> it; more than one
    (D6: only reachable on Kola) -> the candidate nearest ownship.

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
    band = wgs84_to_mgrs(ownship_lat, ownship_lon).split()[0][-1]

    candidates: list[tuple[float, float]] = []
    for zone in zones:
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
