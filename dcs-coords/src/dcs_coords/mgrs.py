"""WGS84 lat/lon <-> MGRS grid reference, the form the DCS F10 map shows,
plus the UTM pair the chart-fit tool needs.

UTM easting/northing comes from pyproj, the 100 km square letters from the
standard MGRS lettering scheme (AA scheme, WGS84).

Scope: the UTM latitude range (80°S to 84°N), which every DCS theatre is
in; outside it (polar UPS) this raises `ValueError` rather than inventing
a reference.

`mgrs_to_wgs84`, `wgs84_to_utm` and `utm_to_wgs84` serve the chart-fit
tool's reverse direction: `fit_chart.py`'s `predict` reads a printed graticule/UTM crossing's
label and needs the DCS x/z it corresponds to. `wgs84_to_utm`/`utm_to_wgs84`
take an explicit `zone`, because Syria's 32m chart prints both zone 36 and
zone 37 grids near the boundary -- the natural zone `_utm_zone` would pick
from `lon` alone is not always the one printed.
"""

import math
import re
from functools import cache

from pyproj import CRS, Transformer

_WGS84_CRS = CRS.from_epsg(4326)

_BAND_LETTERS = "CDEFGHJKLMNPQRSTUVWX"
_COLUMN_SETS = ("ABCDEFGH", "JKLMNPQR", "STUVWXYZ")
_ROW_LETTERS = "ABCDEFGHJKLMNPQRSTUV"

_MGRS_ZONE_BAND_RE = re.compile(r"^(\d{1,2})([A-Za-z])$")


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


def band_letter(lat: float) -> str:
    """The MGRS latitude band letter for `lat` (C..X, 8° bands, X 12°)."""
    return _BAND_LETTERS[min(int((lat + 80.0) // 8.0), len(_BAND_LETTERS) - 1)]


def utm_zone(lat: float, lon: float) -> int:
    """The natural UTM zone for `(lat, lon)`, Norway/Svalbard exceptions
    included -- the zone `wgs84_to_mgrs` labels that position with."""
    return _utm_zone(lat, lon)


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
    band = band_letter(lat)
    easting, northing = _utm_transformer(zone, lat >= 0.0).transform(lat, lon)

    column_set = _COLUMN_SETS[(zone - 1) % 3]
    column = column_set[int(easting // 100_000) - 1]
    row_offset = 5 if zone % 2 == 0 else 0
    row = _ROW_LETTERS[(int(northing // 100_000) + row_offset) % len(_ROW_LETTERS)]

    scale = 10 ** (5 - digits)
    east = int(easting % 100_000) // scale
    north = int(northing % 100_000) // scale
    return f"{zone}{band} {column}{row} {east:0{digits}d} {north:0{digits}d}"


def wgs84_to_utm(
    lat: float, lon: float, zone: int | None = None
) -> tuple[float, float]:
    """`(lat, lon)` -> `(easting, northing)`. `zone` defaults to the natural
    UTM zone for `lon` (`_utm_zone`, Norway/Svalbard exceptions included);
    pass it explicitly to force a neighbouring zone's grid, which a printed
    chart may show near a zone boundary. Raises `ValueError` on a
    non-finite/out-of-range `lat`/`lon`, or a `zone` outside 1..60."""
    if not (math.isfinite(lat) and math.isfinite(lon)):
        raise ValueError(f"non-finite position: lat={lat!r} lon={lon!r}")
    if not (-80.0 <= lat <= 84.0) or not (-180.0 <= lon <= 180.0):
        raise ValueError(f"outside the MGRS/UTM range: lat={lat!r} lon={lon!r}")
    if zone is None:
        zone = _utm_zone(lat, lon)
    elif not 1 <= zone <= 60:
        raise ValueError(f"zone must be 1..60, got {zone!r}")

    easting, northing = _utm_transformer(zone, lat >= 0.0).transform(lat, lon)
    return easting, northing


def utm_to_wgs84(
    zone: int, north: bool, easting: float, northing: float
) -> tuple[float, float]:
    """`(zone, north, easting, northing)` -> `(lat, lon)`. Raises
    `ValueError` for a `zone` outside 1..60 or a non-finite
    `easting`/`northing`."""
    if not 1 <= zone <= 60:
        raise ValueError(f"zone must be 1..60, got {zone!r}")
    if not (math.isfinite(easting) and math.isfinite(northing)):
        raise ValueError(
            f"non-finite UTM position: easting={easting!r} northing={northing!r}"
        )

    lat, lon = _utm_to_wgs84_transformer(zone, north).transform(easting, northing)
    return lat, lon


def mgrs_to_wgs84(ref: str) -> tuple[float, float]:
    """Inverse of `wgs84_to_mgrs`: `"37S BV 12345 67890"` -> `(lat, lon)`.

    The northing's 2,000 km ambiguity (the 20-letter row-letter cycle
    repeats every 2,000 km) is resolved from the zone/band pair: the band
    gives an approximate latitude, which fixes which cycle the parsed
    northing's 100 km digit belongs to. Raises `ValueError` on a malformed
    reference, an unknown zone/band/column/row, or mismatched easting/
    northing digit counts.
    """
    tokens = ref.split()
    if len(tokens) != 4:
        raise ValueError(f"malformed MGRS reference (expected 4 tokens): {ref!r}")
    zone_band, col_row, east_str, north_str = tokens

    match = _MGRS_ZONE_BAND_RE.match(zone_band)
    if match is None:
        raise ValueError(f"malformed zone/band {zone_band!r} in {ref!r}")
    zone = int(match.group(1))
    if not 1 <= zone <= 60:
        raise ValueError(f"zone must be 1..60, got {zone!r} in {ref!r}")
    band = match.group(2).upper()
    if band not in _BAND_LETTERS:
        raise ValueError(f"unknown MGRS band {band!r} in {ref!r}")

    if len(col_row) != 2 or not col_row.isalpha():
        raise ValueError(f"malformed 100km grid square {col_row!r} in {ref!r}")
    column, row = col_row[0].upper(), col_row[1].upper()
    column_set = _COLUMN_SETS[(zone - 1) % 3]
    if column not in column_set:
        raise ValueError(f"column {column!r} is not valid for zone {zone} in {ref!r}")
    if row not in _ROW_LETTERS:
        raise ValueError(f"unknown MGRS row {row!r} in {ref!r}")

    if (
        not east_str.isdigit()
        or not north_str.isdigit()
        or len(east_str) != len(north_str)
        or not 1 <= len(east_str) <= 5
    ):
        raise ValueError(
            f"malformed easting/northing {east_str!r} {north_str!r} in {ref!r}"
        )
    digits = len(east_str)
    scale = 10 ** (5 - digits)
    partial_easting = int(east_str) * scale
    partial_northing = int(north_str) * scale

    col_index = column_set.index(column)
    easting = (col_index + 1) * 100_000 + partial_easting

    band_index = _BAND_LETTERS.index(band)
    lat_low = band_index * 8 - 80.0
    approx_lat = lat_low + 4.0
    north_hemisphere = approx_lat >= 0.0
    approx_lon = (zone - 1) * 6.0 - 180.0 + 3.0
    _, approx_northing = wgs84_to_utm(approx_lat, approx_lon, zone=zone)

    row_offset = 5 if zone % 2 == 0 else 0
    target_row_index = _ROW_LETTERS.index(row)
    cycle_m = len(_ROW_LETTERS) * 100_000  # 2,000,000 m
    approx_row_count = round(approx_northing / 100_000)
    best_row_count = None
    best_delta = math.inf
    # One full 2,000 km cycle either side of the band's approximate
    # northing is always enough -- the band resolves which cycle, this
    # only guards against rounding at a cycle edge.
    for k in range(-1, 2):
        base = approx_row_count + k * len(_ROW_LETTERS)
        # The row count closest to `base` whose (count + offset) % 20
        # matches the parsed row letter.
        remainder = (target_row_index - row_offset - base) % len(_ROW_LETTERS)
        candidate = base + remainder
        delta = abs(candidate * 100_000 - approx_northing)
        if delta < best_delta:
            best_delta = delta
            best_row_count = candidate
    assert best_row_count is not None
    if best_delta > cycle_m / 2:
        raise ValueError(f"could not resolve northing cycle for {ref!r}")
    northing = best_row_count * 100_000 + partial_northing

    return utm_to_wgs84(zone, north_hemisphere, easting, northing)
