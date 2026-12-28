"""Snail grid references on the MGRS 100 km squares.

A variant of the Soviet "snail" (по улитке) target designation, adapted
to the grids DCS's charts actually print: the base
square is the MGRS 100 km square (named by its letters, `CU`), split into
3 x 3 parts numbered in a clockwise spiral from the top left, with 9 in
the centre --

    1 2 3
    8 9 4
    7 6 5

-- and each part split the same way again, as deep as wanted. A
reference is the square plus one digit per level: `"37S CU 5-8-2"`, or
short `"CU 5-8-2"`. The origin is always the 100 km square's own
south-west corner, so a part-square at a UTM zone edge still numbers
from a known point. A reference names the *centre* of its cell.

Cell size by depth: 33.3 km, 11.1 km, 3.7 km, 1.23 km, 412 m, 137 m,
46 m ... (100 km / 3^depth).

DCS positions go through MGRS (`dcs_coords.mgrs`) at 1 m precision, so
`dcs_to_snail`/`snail_to_dcs` agree with the MGRS the same position
shows to within that metre.
"""

import re
from dataclasses import dataclass

from . import dcs_to_wgs84, wgs84_to_dcs
from .mgrs import band_letter, mgrs_to_wgs84, wgs84_to_mgrs, wgs84_to_utm

SQUARE_M = 100_000
#: Deepest reference accepted: 100 km / 3^10 = 1.7 m, past any use.
MAX_DEPTH = 10

#: Snail digit -> (column, row) within its 3 x 3 parent, column 0 = west,
#: row 0 = south.
_CELL_OF_DIGIT: dict[int, tuple[int, int]] = {
    1: (0, 2),
    2: (1, 2),
    3: (2, 2),
    8: (0, 1),
    9: (1, 1),
    4: (2, 1),
    7: (0, 0),
    6: (1, 0),
    5: (2, 0),
}
_DIGIT_OF_CELL: dict[tuple[int, int], int] = {
    cell: digit for digit, cell in _CELL_OF_DIGIT.items()
}

_SNAIL_RE = re.compile(r"^(\d{1,2}[A-Za-z])\s+([A-Za-z]{2})\s+([1-9](?:-[1-9])*)$")


def snail_digits(east_m: float, north_m: float, depth: int) -> list[int]:
    """The snail digits, `depth` of them, for an offset in metres from
    its 100 km square's south-west corner. Offsets are clamped into the
    square, so a point on the far edge numbers into the edge cell."""
    _check_depth(depth)
    east = min(max(east_m, 0.0), SQUARE_M - 1e-6)
    north = min(max(north_m, 0.0), SQUARE_M - 1e-6)
    digits: list[int] = []
    size = float(SQUARE_M)
    for _ in range(depth):
        size /= 3.0
        col = min(int(east // size), 2)
        row = min(int(north // size), 2)
        digits.append(_DIGIT_OF_CELL[(col, row)])
        east -= col * size
        north -= row * size
    return digits


def snail_centre_offset(digits: list[int]) -> tuple[float, float]:
    """Offset in metres, from the square's south-west corner, of the
    centre of the cell `digits` names."""
    _check_depth(len(digits))
    east = north = 0.0
    size = float(SQUARE_M)
    for digit in digits:
        if digit not in _CELL_OF_DIGIT:
            raise ValueError(f"snail digit must be 1-9, got {digit!r}")
        size /= 3.0
        col, row = _CELL_OF_DIGIT[digit]
        east += col * size
        north += row * size
    return east + size / 2.0, north + size / 2.0


def mgrs_to_snail(mgrs: str, depth: int) -> str:
    """`"37S CU 72728 21106"` -> `"37S CU 5-8-2"` (depth 3). The MGRS
    reference's own cell centre is what is numbered. Raises `ValueError`
    on a malformed reference."""
    tokens = mgrs.split()
    if len(tokens) != 4:
        raise ValueError(f"malformed MGRS reference (expected 4 tokens): {mgrs!r}")
    zone_band, square, east_str, north_str = tokens
    if (
        not east_str.isdigit()
        or not north_str.isdigit()
        or len(east_str) != len(north_str)
        or not 1 <= len(east_str) <= 5
    ):
        raise ValueError(f"malformed easting/northing in {mgrs!r}")
    scale = 10 ** (5 - len(east_str))
    east = int(east_str) * scale + scale / 2.0
    north = int(north_str) * scale + scale / 2.0
    digits = snail_digits(east, north, depth)
    return f"{zone_band.upper()} {square.upper()} " + "-".join(map(str, digits))


def snail_to_mgrs(ref: str) -> str:
    """`"37S CU 5-8-2"` -> the 5-digit MGRS of that cell's centre. Raises
    `ValueError` on a malformed reference (the zone/band and square letters
    themselves are checked when the MGRS is converted)."""
    zone_band, square, digits = parse_snail(ref)
    east, north = snail_centre_offset(digits)
    return f"{zone_band} {square} {int(east):05d} {int(north):05d}"


def dcs_to_snail(theatre: str, x: float, z: float, depth: int) -> str:
    """DCS `(x, z)` on `theatre` -> full snail reference. Raises
    `ValueError` for an unregistered theatre or a point with no MGRS."""
    lat, lon = dcs_to_wgs84(theatre, x, z)
    return mgrs_to_snail(wgs84_to_mgrs(lat, lon), depth)


def snail_to_dcs(theatre: str, ref: str) -> tuple[float, float]:
    """Full snail reference -> DCS `(x, z)` on `theatre` of its cell's
    centre. Raises `ValueError` on a malformed reference or an
    unregistered theatre."""
    lat, lon = mgrs_to_wgs84(snail_to_mgrs(ref))
    return wgs84_to_dcs(theatre, lat, lon)


@dataclass(frozen=True)
class SnailCellUtm:
    """A snail cell as the UTM square it is: `[east_min, east_max) x
    [north_min, north_max)` in `zone`'s grid."""

    zone: int
    north: bool
    east_min: float
    east_max: float
    north_min: float
    north_max: float


def parse_snail(ref: str) -> tuple[str, str, list[int]]:
    """`"37S CU 5-8-2"` -> `("37S", "CU", [5, 8, 2])`. Raises `ValueError`
    on a malformed reference."""
    match = _SNAIL_RE.match(ref.strip())
    if match is None:
        raise ValueError(f"malformed snail reference: {ref!r}")
    zone_band, square, digit_str = match.groups()
    digits = [int(d) for d in digit_str.split("-")]
    _check_depth(len(digits))
    return zone_band.upper(), square.upper(), digits


def snail_cell_utm(ref: str) -> SnailCellUtm:
    """The UTM square of the cell `ref` names. The 100 km square's
    south-west corner is the MGRS reference `<square> 00000 00000`,
    snapped to the 100 km grid it lies on by construction."""
    zone_band, square, digits = parse_snail(ref)
    zone = int(zone_band[:-1])
    lat, lon = mgrs_to_wgs84(f"{zone_band} {square} 00000 00000")
    east0, north0 = wgs84_to_utm(lat, lon, zone)
    east0 = round(east0 / SQUARE_M) * SQUARE_M
    north0 = round(north0 / SQUARE_M) * SQUARE_M
    size = SQUARE_M / 3.0 ** len(digits)
    centre_east, centre_north = snail_centre_offset(digits)
    east_min = east0 + centre_east - size / 2.0
    north_min = north0 + centre_north - size / 2.0
    return SnailCellUtm(
        zone=zone,
        north=lat >= 0.0,
        east_min=east_min,
        east_max=east_min + size,
        north_min=north_min,
        north_max=north_min + size,
    )


def canonical_snail_ref(ref: str) -> str:
    """`ref` with its band letter taken from the cell centre's latitude.

    A 100 km square can straddle a latitude band edge, so one cell can be
    written with either band; this picks one, so a cell has one key. The
    zone is kept, even where the centre lies past the zone edge."""
    zone_band, square, digits = parse_snail(ref)
    lat, _lon = mgrs_to_wgs84(snail_to_mgrs(ref))
    band = band_letter(lat)
    return f"{zone_band[:-1]}{band} {square} " + "-".join(map(str, digits))


def snail_children(ref: str) -> list[str]:
    """The nine cells one level below `ref`, in digit order 1-9, each in
    canonical form (`canonical_snail_ref`)."""
    zone_band, square, digits = parse_snail(ref)
    _check_depth(len(digits) + 1)
    prefix = f"{zone_band} {square} " + "-".join(map(str, digits))
    return [canonical_snail_ref(f"{prefix}-{d}") for d in range(1, 10)]


def _check_depth(depth: int) -> None:
    if not 1 <= depth <= MAX_DEPTH:
        raise ValueError(f"snail depth must be 1-{MAX_DEPTH}, got {depth!r}")
