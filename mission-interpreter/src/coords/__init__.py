"""Mission Interpreter's coordinate conversions -- DCS x/z <-> MGRS --
done in-process with the shared `dcs_coords` library, never by asking
world-model (user direction, 2026-12-11: "change existing MI code so that
it no longer uses world model for coordinate transforms, but the tool
library"). World-model is still asked for what is world *data* -- place
names, settlements -- just not for coordinate math.

`dcs_coords` is the one deliberate shared library beside the body-layer
<-> world-model seam (`dcs-coords/CLAUDE.md`); MI imports it by relative
path (`../dcs-coords/src` on `PYTHONPATH`/`mypy_path`/pytest
`pythonpath`), the same way world-model and body-layer do.

No region-bounds refusal here: a position is converted wherever the
theatre's projection puts it (user decision D1 "c", 2026-12-11, dropping
MI-9's U2 "20 km outside the built region" check along with the
world-model call that applied it).
"""

from dcs_coords import dcs_to_wgs84, wgs84_to_dcs
from dcs_coords.mgrs import mgrs_to_wgs84, wgs84_to_mgrs
from dcs_coords.snail import dcs_to_snail, mgrs_to_snail, snail_to_dcs

#: Snail depth MI shows (user, 2026-12-11: "depth to get to 100m precision
#: is ok"): depth 6 is a 137 m cell, its centre at most 69 m from any point
#: in it; depth 5 (412 m) would not meet 100 m.
SNAIL_DEPTH = 6


def position_to_mgrs(theatre: str | None, x: float, z: float) -> str | None:
    """Full 5-digit MGRS (`"37S BV 12345 67890"`) for DCS `(x, z)` on
    `theatre`, or `None` when the theatre is unknown/unregistered or the
    point has no MGRS (outside MGRS's latitude range) -- the same "no MGRS
    to show" the brief page renders as a dash."""
    if not theatre:
        return None
    try:
        lat, lon = dcs_to_wgs84(theatre, x, z)
        return wgs84_to_mgrs(lat, lon)
    except ValueError:
        return None


def position_to_snail(theatre: str | None, x: float, z: float) -> str | None:
    """Full snail reference (`"37S CU 5-8-2-9-1-4"`, `SNAIL_DEPTH` levels)
    for DCS `(x, z)`, or `None` exactly when `position_to_mgrs` would be."""
    if not theatre:
        return None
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
    return snail_to_dcs(theatre, ref)


def mgrs_to_position(theatre: str, mgrs: str) -> tuple[float, float]:
    """DCS `(x, z)` on `theatre` for a full MGRS reference (the 100 m-cell
    south-west corner, at metre precision for MI's always-5-digit input).
    Raises `ValueError` on a malformed reference or an unregistered
    theatre."""
    lat, lon = mgrs_to_wgs84(mgrs)
    return wgs84_to_dcs(theatre, lat, lon)
