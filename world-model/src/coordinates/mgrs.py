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
import re
from functools import cache

from pyproj import CRS, Transformer

_WGS84_CRS = CRS.from_epsg(4326)

_BAND_LETTERS = "CDEFGHJKLMNPQRSTUVWX"
_COLUMN_SETS = ("ABCDEFGH", "JKLMNPQR", "STUVWXYZ")
_ROW_LETTERS = "ABCDEFGHJKLMNPQRSTUV"

#: `mgrs_to_wgs84`'s own parse -- zone/band/100km-square/easting/northing,
#: each group already resolved by the caller (`nav_edit.mgrs_input.
#: complete_mgrs` fills in an omitted zone/band/square from context
#: before this ever sees the string; this function takes no context of
#: its own, see its docstring). Digit groups may be 1-5 characters,
#: matching `wgs84_to_mgrs`'s own `digits` range.
_MGRS_RE = re.compile(
    r"^(?P<zone>\d{1,2})(?P<band>[A-Z])\s+(?P<col>[A-Z])(?P<row>[A-Z])\s+"
    r"(?P<east>\d{1,5})\s+(?P<north>\d{1,5})$"
)


@cache
def _utm_transformer(zone: int, north: bool) -> Transformer:
    epsg = (32600 if north else 32700) + zone
    return Transformer.from_crs(_WGS84_CRS, CRS.from_epsg(epsg), always_xy=False)


@cache
def _utm_to_wgs84_transformer(zone: int, north: bool) -> Transformer:
    epsg = (32600 if north else 32700) + zone
    return Transformer.from_crs(CRS.from_epsg(epsg), _WGS84_CRS, always_xy=False)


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


def mgrs_to_wgs84(mgrs: str) -> tuple[float, float]:
    """Inverse of `wgs84_to_mgrs`: parses a **full** `"<zone><band> <square>
    <easting> <northing>"` string -- zone/band/100 km square already
    resolved, this function takes no context of its own (the caller,
    `mission-interpreter`'s `nav_edit.mgrs_input.complete_mgrs`, fills in
    an omitted zone/band/square from context before ever calling this).
    Returns `(lat, lon)` via the same `pyproj` UTM transformer
    `wgs84_to_mgrs` uses, inverted. Raises `ValueError` on a malformed
    string or a zone/band/column/row outside this module's own MGRS
    alphabet, same posture as `wgs84_to_mgrs`'s own range check.

    The row letter alone repeats every 2,000 km (20 rows x 100 km); the
    band letter's own latitude range (the same fixed 8-degree bands
    `wgs84_to_mgrs` buckets into) disambiguates which 2,000 km cycle this
    square actually sits in -- never a free second input, since nothing
    about the request names which cycle was meant."""
    match = _MGRS_RE.match(mgrs.strip().upper())
    if match is None:
        raise ValueError(f"not a full MGRS string: {mgrs!r}")

    zone = int(match["zone"])
    if not 1 <= zone <= 60:
        raise ValueError(f"zone out of range 1..60: {zone!r}")

    band = match["band"]
    if band not in _BAND_LETTERS:
        raise ValueError(f"not a valid MGRS band letter: {band!r}")
    band_index = _BAND_LETTERS.index(band)
    north = band_index >= _BAND_LETTERS.index("N")

    column_set = _COLUMN_SETS[(zone - 1) % 3]
    col_letter = match["col"]
    if col_letter not in column_set:
        raise ValueError(f"column letter {col_letter!r} is not valid for zone {zone}")
    row_letter = match["row"]
    if row_letter not in _ROW_LETTERS:
        raise ValueError(f"not a valid MGRS row letter: {row_letter!r}")

    east_digits = match["east"]
    north_digits = match["north"]
    if len(east_digits) != len(north_digits):
        raise ValueError(
            f"easting/northing digit counts must match: "
            f"{east_digits!r}/{north_digits!r}"
        )
    digits = len(east_digits)
    scale = 10 ** (5 - digits)

    easting_100km = (column_set.index(col_letter) + 1) * 100_000
    easting = easting_100km + int(east_digits) * scale + scale / 2.0

    row_offset = 5 if zone % 2 == 0 else 0
    row_index = (_ROW_LETTERS.index(row_letter) - row_offset) % len(_ROW_LETTERS)
    northing_100km_base = row_index * 100_000

    # Mid-band latitude, central meridian of this zone: an approximate
    # point used only to pick which 2,000 km cycle the row letter means --
    # not part of the final result.
    approx_lat = band_index * 8.0 - 80.0 + 4.0
    central_lon = zone * 6.0 - 183.0
    _, approx_northing = _utm_transformer(zone, north).transform(
        approx_lat, central_lon
    )
    cycle = round((approx_northing - northing_100km_base) / 2_000_000.0)
    northing_100km = northing_100km_base + cycle * 2_000_000.0
    northing = northing_100km + int(north_digits) * scale + scale / 2.0

    lat, lon = _utm_to_wgs84_transformer(zone, north).transform(easting, northing)
    return lat, lon
