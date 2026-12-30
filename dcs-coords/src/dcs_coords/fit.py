"""Fit a theatre's Transverse Mercator projection from DCS's own pairs of
theatre-local `(x, z)` and lat/lon (WM-M17), for a terrain absent from
`projections.THEATRE_PROJECTIONS`.

Every registered theatre shares one form -- `+proj=tmerc`, `k_0=0.9996`,
`lat_0=0`, an integer central meridian, false easting/northing that round
to the metre -- so only the central meridian is searched. For a given
meridian the false easting/northing are the mean offsets between the pairs'
DCS position and their unshifted projection (closed form, no optimiser). A
wrong meridian rotates and scales the grid, leaving residuals of kilometres
over a theatre; the right one leaves DCS's own rounding (beacons.lua's six
decimals: about 0.1 m).

Pairs come from DCS (`beacons.lua` `position`/`positionGeo`): the fit only
recovers the transform DCS itself uses. It is no independent check of that
transform -- the control points remain that.
"""

import math
from collections.abc import Sequence
from dataclasses import dataclass

from pyproj import CRS, Transformer

from .projections import TmercParams

_SCALE_FACTOR = 0.9996
_LAT_0 = 0.0
#: Central meridians searched either side of the pairs' mean longitude:
#: DCS's Caucasus uses 33 for a map centred near 41.
_MERIDIAN_SEARCH_DEG = 15
#: A false easting/northing this close to a whole metre is that metre;
#: every live-confirmed theatre uses round values.
_ROUND_WITHIN_M = 0.1
MIN_PAIRS = 8
MAX_RESIDUAL_M = 1.0

_WGS84_CRS = CRS.from_epsg(4326)


@dataclass(frozen=True)
class GeoPair:
    """One point DCS gives both ways: theatre-local `(x, z)` (x north,
    z east) and WGS84 `(lat, lon)`."""

    x: float
    z: float
    lat: float
    lon: float


@dataclass(frozen=True)
class FitResult:
    params: TmercParams
    pairs: int
    max_residual_m: float


class FitRefused(ValueError):
    """The pairs do not determine a projection of the expected form."""


def fit_projection(pairs: Sequence[GeoPair], source: str) -> FitResult:
    """The projection mapping every pair's lat/lon onto its `(x, z)`.

    Pairs at lat/lon 0, 0 are dropped: DCS reports an unplaced object there.
    `FitRefused` with fewer than `MIN_PAIRS` usable pairs, a non-finite or
    out-of-range value, or no meridian fitting within `MAX_RESIDUAL_M`."""
    usable = [p for p in pairs if not (p.lat == 0.0 and p.lon == 0.0)]
    if len(usable) < MIN_PAIRS:
        raise FitRefused(f"{len(usable)} usable pairs, need {MIN_PAIRS}")
    for p in usable:
        if not all(math.isfinite(v) for v in (p.x, p.z, p.lat, p.lon)):
            raise FitRefused(f"non-finite pair {p}")
        if not (-90.0 <= p.lat <= 90.0 and -180.0 <= p.lon <= 180.0):
            raise FitRefused(f"lat/lon out of range in {p}")
    mean_lon = math.degrees(
        math.atan2(
            sum(math.sin(math.radians(p.lon)) for p in usable),
            sum(math.cos(math.radians(p.lon)) for p in usable),
        )
    )
    best: tuple[float, int, float, float] | None = None
    centre = round(mean_lon)
    for offset in range(-_MERIDIAN_SEARCH_DEG, _MERIDIAN_SEARCH_DEG + 1):
        meridian = (centre + offset + 180) % 360 - 180
        fe, fn, residual = _fit_offsets(usable, meridian)
        if best is None or residual < best[0]:
            best = (residual, meridian, fe, fn)
    assert best is not None
    _, meridian, fe, fn = best
    fe, fn = _rounded(fe), _rounded(fn)
    residual = _residual(usable, _project(usable, meridian), fe, fn)
    if residual > MAX_RESIDUAL_M:
        raise FitRefused(
            f"best fit (central meridian {meridian}) leaves {residual:.1f} m, "
            f"limit {MAX_RESIDUAL_M} m"
        )
    return FitResult(
        params=TmercParams(
            central_meridian=meridian,
            false_easting=fe,
            false_northing=fn,
            scale_factor=_SCALE_FACTOR,
            lat_0=_LAT_0,
            source=(
                f"fitted from {len(usable)} {source} pairs, "
                f"max residual {residual:.3f} m"
            ),
            confidence="fitted",
        ),
        pairs=len(usable),
        max_residual_m=residual,
    )


def _project(pairs: Sequence[GeoPair], meridian: int) -> list[tuple[float, float]]:
    """Each pair's (northing, easting) with no false easting/northing."""
    unshifted = TmercParams(meridian, 0.0, 0.0, _SCALE_FACTOR, _LAT_0, "", "fitted")
    transformer = Transformer.from_crs(
        _WGS84_CRS, CRS.from_proj4(unshifted.to_proj4()), always_xy=False
    )
    north, east = transformer.transform([p.lat for p in pairs], [p.lon for p in pairs])
    return list(zip(north, east, strict=True))


def _fit_offsets(pairs: Sequence[GeoPair], meridian: int) -> tuple[float, float, float]:
    projected = _project(pairs, meridian)
    fn = sum(p.x - n for p, (n, _) in zip(pairs, projected, strict=True)) / len(pairs)
    fe = sum(p.z - e for p, (_, e) in zip(pairs, projected, strict=True)) / len(pairs)
    return fe, fn, _residual(pairs, projected, fe, fn)


def _residual(
    pairs: Sequence[GeoPair],
    projected: Sequence[tuple[float, float]],
    fe: float,
    fn: float,
) -> float:
    worst = 0.0
    for p, (n, e) in zip(pairs, projected, strict=True):
        d = math.hypot(p.x - n - fn, p.z - e - fe)
        if not math.isfinite(d):
            return math.inf
        worst = max(worst, d)
    return worst


def _rounded(value: float) -> float:
    whole = float(round(value))
    return whole if abs(value - whole) <= _ROUND_WITHIN_M else value
