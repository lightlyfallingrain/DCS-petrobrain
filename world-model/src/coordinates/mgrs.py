"""WGS84 lat/lon -> MGRS grid reference, the form the DCS F10 map shows.

User, 2026-12-07: a place name alone does not say where a map area is;
"Add lat,lon (or even better MGRS) location". UTM easting/northing comes
from pyproj (already this subproject's coordinate dependency), the
100 km square letters from the standard MGRS lettering scheme (AA scheme,
WGS84). No new dependency.

Scope: the UTM latitude range (80°S to 84°N), which every DCS theatre is
in; outside it (polar UPS) this raises `ValueError` rather than inventing
a reference.
"""

import math
from functools import cache

from pyproj import CRS, Transformer

_WGS84_CRS = CRS.from_epsg(4326)

_BAND_LETTERS = "CDEFGHJKLMNPQRSTUVWX"
_COLUMN_SETS = ("ABCDEFGH", "JKLMNPQR", "STUVWXYZ")
_ROW_LETTERS = "ABCDEFGHJKLMNPQRSTUV"


@cache
def _utm_transformer(zone: int, north: bool) -> Transformer:
    epsg = (32600 if north else 32700) + zone
    return Transformer.from_crs(_WGS84_CRS, CRS.from_epsg(epsg), always_xy=False)


def _utm_zone(lat: float, lon: float) -> int:
    zone = int((lon + 180.0) // 6.0) + 1
    zone = min(zone, 60)
    # Norway and Svalbard exceptions, part of the standard grid.
    if 56.0 <= lat < 64.0 and 3.0 <= lon < 12.0:
        return 32
    if 72.0 <= lat < 84.0 and lon >= 0.0:
        if lon < 9.0:
            return 31
        if lon < 21.0:
            return 33
        if lon < 33.0:
            return 35
        if lon < 42.0:
            return 37
    return zone


def wgs84_to_mgrs(lat: float, lon: float, digits: int = 5) -> str:
    """`"37S BV 12345 67890"` for `digits=5` (1 m), the F10 map's own
    precision. Raises `ValueError` on a non-finite or out-of-range input."""
    if not (math.isfinite(lat) and math.isfinite(lon)):
        raise ValueError(f"non-finite position: lat={lat!r} lon={lon!r}")
    if not (-80.0 <= lat <= 84.0) or not (-180.0 <= lon <= 180.0):
        raise ValueError(f"outside the MGRS/UTM range: lat={lat!r} lon={lon!r}")
    if not 1 <= digits <= 5:
        raise ValueError(f"digits must be 1..5, got {digits!r}")

    zone = _utm_zone(lat, lon)
    band = _BAND_LETTERS[min(int((lat + 80.0) // 8.0), len(_BAND_LETTERS) - 1)]
    easting, northing = _utm_transformer(zone, lat >= 0.0).transform(lat, lon)

    column_set = _COLUMN_SETS[(zone - 1) % 3]
    column = column_set[int(easting // 100_000) - 1]
    row_offset = 5 if zone % 2 == 0 else 0
    row = _ROW_LETTERS[(int(northing // 100_000) + row_offset) % len(_ROW_LETTERS)]

    scale = 10 ** (5 - digits)
    east = int(easting % 100_000) // scale
    north = int(northing % 100_000) // scale
    return f"{zone}{band} {column}{row} {east:0{digits}d} {north:0{digits}d}"
