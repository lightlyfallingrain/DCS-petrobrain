"""Coordinate transform subsystem.

This is the single place DCS x/z <-> WGS84 lat/lon coordinate math lives
for every Petrobrain subproject -- per the project invariant, coordinate
math must never be scattered inline elsewhere. All theatre-specific
behavior is confined to the theatre projections: the static
`projections.THEATRE_PROJECTIONS` registry, and projections fitted for an
unregistered terrain (`fit.fit_projection`) that a consumer registers with
`register_projection` (WM-M17). The transform functions below are
theatre-agnostic.

A standalone library so that `raster-chart-viewer`'s offline chart-fit
tool uses the same transforms and theatre registry without importing
world-model -- a deliberate, narrow exception to per-subproject
independence (pure coordinate math, no I/O; its one piece of state is the
process's registered projections). `body-layer`/`world-model` import
it in-process by relative path (see this package's own README/CLAUDE.md);
the numpy-dependent array helper lives in `arrays.py` so this module's own
dependency stays `pyproj` alone.
"""

from functools import cache

from pyproj import CRS, Transformer

from .projections import THEATRE_PROJECTIONS, TmercParams

_WGS84_CRS = CRS.from_epsg(4326)

#: Projections fitted for terrains absent from `THEATRE_PROJECTIONS`, as
#: this process's consumers registered them (from their world-model store).
_REGISTERED: dict[str, TmercParams] = {}


def projection_for(theatre: str) -> TmercParams | None:
    """`theatre`'s projection: the static registry's entry, else a
    registered fitted one, else `None`."""
    static = THEATRE_PROJECTIONS.get(theatre)
    return static if static is not None else _REGISTERED.get(theatre)


def has_projection(theatre: str) -> bool:
    """Whether `dcs_to_wgs84`/`wgs84_to_dcs` can convert on `theatre`."""
    return projection_for(theatre) is not None


def register_projection(theatre: str, params: TmercParams) -> None:
    """Make a fitted projection usable for `theatre` in this process.

    A theatre in `THEATRE_PROJECTIONS` keeps its known-good entry: the
    registration is ignored (WM-M17 U2). Registering different params for
    the same theatre replaces them and drops the cached transformers."""
    if theatre in THEATRE_PROJECTIONS or _REGISTERED.get(theatre) == params:
        return
    _REGISTERED[theatre] = params
    _dcs_to_wgs84_transformer.cache_clear()
    _wgs84_to_dcs_transformer.cache_clear()


def _theatre_crs(theatre: str) -> CRS:
    params = projection_for(theatre)
    if params is None:
        raise ValueError(
            f"Unknown theatre {theatre!r}; no projection registered in "
            "dcs_coords.projections.THEATRE_PROJECTIONS or by register_projection"
        )
    return CRS.from_proj4(params.to_proj4())


# `Transformer.from_crs` does non-trivial CRS/pipeline setup on every call;
# a theatre's projection is fixed, so the transformer is built once per
# (theatre, direction) and reused: uncached, it dominates a region build that
# passes every OSM way vertex through `wgs84_to_dcs`. Cache keys are the
# theatre name; an unregistered theatre raises `ValueError` before anything
# is cached.
@cache
def _dcs_to_wgs84_transformer(theatre: str) -> Transformer:
    return Transformer.from_crs(_theatre_crs(theatre), _WGS84_CRS, always_xy=False)


@cache
def _wgs84_to_dcs_transformer(theatre: str) -> Transformer:
    return Transformer.from_crs(_WGS84_CRS, _theatre_crs(theatre), always_xy=False)


def dcs_to_wgs84(theatre: str, x: float, z: float) -> tuple[float, float]:
    """Convert DCS-native theatre-local (x, z) to (lat, lon) in WGS84.

    Raises ValueError if `theatre` has no registered projection.
    """
    lat, lon = _dcs_to_wgs84_transformer(theatre).transform(x, z)
    return lat, lon


def wgs84_to_dcs(theatre: str, lat: float, lon: float) -> tuple[float, float]:
    """Convert (lat, lon) in WGS84 to DCS-native theatre-local (x, z).

    Raises ValueError if `theatre` has no registered projection.
    """
    x, z = _wgs84_to_dcs_transformer(theatre).transform(lat, lon)
    return x, z
