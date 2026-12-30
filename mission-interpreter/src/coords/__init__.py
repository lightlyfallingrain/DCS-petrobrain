"""Mission Interpreter's coordinate conversions -- DCS x/z <-> MGRS --
done in-process with the shared `dcs_coords` library, never by asking
world-model (user direction). World-model is still asked for what is world *data* -- place
names, settlements -- just not for coordinate math.

`dcs_coords` is the one deliberate shared library beside the body-layer
<-> world-model seam (`dcs-coords/CLAUDE.md`); MI imports it by relative
path (`../dcs-coords/src` on `PYTHONPATH`/`mypy_path`/pytest
`pythonpath`), the same way world-model and body-layer do.

No region-bounds refusal here: a position is converted wherever the
theatre's projection puts it (user decision; no "outside the built
region" check).

A terrain absent from `dcs_coords`'s registry (WM-M17) is made convertible
from world-model's `/projection` once, through the source the entry point
sets (`set_projection_source`); its parameters are world data, the math
stays here. A failed fetch is retried after `_PROJECTION_RETRY_S`, so an
unreachable world-model does not stall every conversion.
"""

import logging
import time
from collections.abc import Callable

from dcs_coords import dcs_to_wgs84, has_projection, register_projection, wgs84_to_dcs
from dcs_coords.mgrs import mgrs_to_wgs84, wgs84_to_mgrs
from dcs_coords.projections import TmercParams
from dcs_coords.snail import SQUARE_M as SNAIL_SQUARE_M
from dcs_coords.snail import (
    dcs_to_snail,
    mgrs_to_snail,
    snail_centre_offset,
    snail_to_dcs,
)

#: Snail depth MI shows -- about the finest level the pilot can reference
#: on a map (user's choice): depth 4 is a 1.23 km cell. Positions stay DCS x/z internally; a typed reference may be
#: deeper and places the waypoint at its own depth -- only display stops at
#: 4 (`static/index.html` cuts a deeper typed reference to 4 for display).
SNAIL_DEPTH = 4

logger = logging.getLogger(__name__)

_PROJECTION_RETRY_S = 60.0
_projection_source: Callable[[str], TmercParams] | None = None
_projection_failed_at: dict[str, float] = {}


def set_projection_source(source: Callable[[str], TmercParams] | None) -> None:
    """Where an unregistered terrain's projection comes from (world-model's
    `/projection`); `None` for none."""
    global _projection_source
    _projection_source = source
    _projection_failed_at.clear()


def ensure_projection(theatre: str | None) -> None:
    """Register `theatre`'s projection from the source unless it is
    convertible already; a failure is logged and leaves it unconvertible."""
    if not theatre or has_projection(theatre) or _projection_source is None:
        return
    failed_at = _projection_failed_at.get(theatre)
    if failed_at is not None and time.monotonic() - failed_at < _PROJECTION_RETRY_S:
        return
    try:
        register_projection(theatre, _projection_source(theatre))
    except (RuntimeError, ValueError, OSError) as exc:
        logger.warning("no projection for theatre %r: %s", theatre[:64], exc)
        _projection_failed_at[theatre] = time.monotonic()


def position_to_mgrs(theatre: str | None, x: float, z: float) -> str | None:
    """Full 5-digit MGRS (`"37S BV 12345 67890"`) for DCS `(x, z)` on
    `theatre`, or `None` when the theatre is unknown/unregistered or the
    point has no MGRS (outside MGRS's latitude range) -- the same "no MGRS
    to show" the brief page renders as a dash."""
    if not theatre:
        return None
    ensure_projection(theatre)
    try:
        lat, lon = dcs_to_wgs84(theatre, x, z)
        return wgs84_to_mgrs(lat, lon)
    except ValueError:
        return None


def position_to_snail(theatre: str | None, x: float, z: float) -> str | None:
    """Full snail reference (`"37S CU 5-8-2-9"`, `SNAIL_DEPTH` levels)
    for DCS `(x, z)`, or `None` exactly when `position_to_mgrs` would be."""
    if not theatre:
        return None
    ensure_projection(theatre)
    try:
        return dcs_to_snail(theatre, x, z, SNAIL_DEPTH)
    except ValueError:
        return None


def mgrs_text_to_snail(mgrs: str | None) -> str | None:
    """A stored MGRS string's snail reference, for display of readings
    that carry only the MGRS (`None` in, or unreadable, gives `None`)."""
    if not mgrs:
        return None
    try:
        return mgrs_to_snail(mgrs, SNAIL_DEPTH)
    except ValueError:
        return None


def snail_to_position(theatre: str, ref: str) -> tuple[float, float]:
    """DCS `(x, z)` of a full snail reference's cell centre. Raises
    `ValueError` on a malformed reference or an unregistered theatre."""
    ensure_projection(theatre)
    return snail_to_dcs(theatre, ref)


def snail_cell_outline(theatre: str, ref: str) -> tuple[tuple[float, float], ...]:
    """DCS `(x, z)` of a full snail reference's cell corners, in order
    (south-west, south-east, north-east, north-west) -- a snail square as
    an area. Each corner is
    converted on its own, so the outline follows the grid as printed. A
    corner on the 100 km square's far edge is taken 1 m inside it (the
    5-digit MGRS of the square stops at 99999). Raises `ValueError` on a
    malformed reference or an unregistered theatre."""
    tokens = ref.strip().upper().split()
    if len(tokens) != 3:
        raise ValueError(f"malformed snail reference: {ref!r}")
    zone_band, square, digit_text = tokens
    try:
        digits = [int(d) for d in digit_text.split("-")]
    except ValueError as exc:
        raise ValueError(f"malformed snail reference: {ref!r}") from exc
    east, north = snail_centre_offset(digits)
    half = SNAIL_SQUARE_M / 3 ** len(digits) / 2.0
    corners: list[tuple[float, float]] = []
    for de, dn in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
        ce = min(max(east + de * half, 0.0), SNAIL_SQUARE_M - 1)
        cn = min(max(north + dn * half, 0.0), SNAIL_SQUARE_M - 1)
        corners.append(
            mgrs_to_position(
                theatre, f"{zone_band} {square} {int(ce):05d} {int(cn):05d}"
            )
        )
    return tuple(corners)


def mgrs_to_position(theatre: str, mgrs: str) -> tuple[float, float]:
    """DCS `(x, z)` on `theatre` for a full MGRS reference (the 100 m-cell
    south-west corner, at metre precision for MI's always-5-digit input).
    Raises `ValueError` on a malformed reference or an unregistered
    theatre."""
    ensure_projection(theatre)
    lat, lon = mgrs_to_wgs84(mgrs)
    return wgs84_to_dcs(theatre, lat, lon)
