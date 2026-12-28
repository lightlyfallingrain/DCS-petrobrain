"""Vectorised coordinate transform -- the one numpy-dependent module in this
library.

Kept separate from `dcs_coords/__init__.py` so that the core transform
(`dcs_to_wgs84`/`wgs84_to_dcs`, used by both `world-model` and `body-layer`)
needs only `pyproj`; only world-model's terrain/geomorphons code, which
already depends on numpy, imports this module.
"""

import numpy as np
import numpy.typing as npt

from dcs_coords import _dcs_to_wgs84_transformer
from dcs_coords.mgrs import _utm_transformer, utm_zone
from dcs_coords.snail import SnailCellUtm


def dcs_to_wgs84_array(
    theatre: str, x: npt.NDArray[np.float64], z: npt.NDArray[np.float64]
) -> tuple[npt.NDArray[np.float64], npt.NDArray[np.float64]]:
    """Vectorised counterpart to `dcs_coords.dcs_to_wgs84` -- `x`/`z` are
    numpy arrays of equal shape (DCS-native theatre-local), returns
    `(lat, lon)` arrays of that same shape.

    Exists so a whole lattice's worth of points converts in one call
    rather than a per-point Python loop (`landform-geomorphons` plan,
    design decision 1: `pyproj.Transformer.transform` accepts array input
    natively -- confirmed, not assumed). This is the one place coordinate
    math is allowed to operate on arrays rather than scalars; it still
    goes through the same cached per-theatre `Transformer` as the scalar
    form, so behavior (and the registered-theatre check) is identical.

    Raises ValueError if `theatre` has no registered projection.
    """
    lat, lon = _dcs_to_wgs84_transformer(theatre).transform(x, z)
    return np.asarray(lat, dtype=np.float64), np.asarray(lon, dtype=np.float64)


def in_snail_cell_array(
    theatre: str,
    cell: SnailCellUtm,
    x: npt.NDArray[np.float64],
    z: npt.NDArray[np.float64],
) -> npt.NDArray[np.bool_]:
    """Which DCS `(x, z)` points lie in `cell`.

    A point is in a cell when its own natural UTM zone and hemisphere are
    the cell's and its UTM position lies in the cell's half-open square.
    That is how MGRS itself labels a point (`dcs_to_snail`), so cells of
    one depth partition the points exactly, UTM zone edges included."""
    lat, lon = dcs_to_wgs84_array(theatre, x, z)
    zones = np.fromiter(
        (utm_zone(float(a), float(o)) for a, o in zip(lat.ravel(), lon.ravel())),
        dtype=np.int64,
        count=lat.size,
    ).reshape(lat.shape)
    east, north = _utm_transformer(cell.zone, cell.north).transform(lat, lon)
    east = np.asarray(east, dtype=np.float64)
    north = np.asarray(north, dtype=np.float64)
    result: npt.NDArray[np.bool_] = (
        (zones == cell.zone)
        & ((lat >= 0.0) == cell.north)
        & (east >= cell.east_min)
        & (east < cell.east_max)
        & (north >= cell.north_min)
        & (north < cell.north_max)
    )
    return result
