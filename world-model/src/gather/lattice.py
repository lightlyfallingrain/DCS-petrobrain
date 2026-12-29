"""A snail cell's points on the probe store's 100 m lattice, as request runs.

Lattice point `(ix, iz)` sits at DCS `(ix * 100, iz * 100)`, which is grid
`(row, col)` in the probe store (`probe_store.writer.upsert_grid_samples`).
A point belongs to the cell `dcs_coords.arrays.in_snail_cell_array` puts it
in, so cells of one depth never share or miss a point.
"""

import math

import numpy as np
import numpy.typing as npt

from dcs_coords import wgs84_to_dcs
from dcs_coords.arrays import in_snail_cell_array
from dcs_coords.mgrs import utm_to_wgs84
from dcs_coords.snail import snail_cell_utm
from probe_store.schema import PROBE_SPACING_M

#: `(ix, iz0, n)`: `n` lattice points at `ix`, from `iz0` upwards.
Run = tuple[int, int, int]


def cell_corners(theatre: str, ref: str) -> tuple[list[float], list[float]]:
    """DCS `(xs, zs)` of cell `ref`'s four corners. Its edges are not
    straight lines in DCS x/z, only nearly so at these sizes."""
    cell = snail_cell_utm(ref)
    xs: list[float] = []
    zs: list[float] = []
    for east in (cell.east_min, cell.east_max):
        for north in (cell.north_min, cell.north_max):
            lat, lon = utm_to_wgs84(cell.zone, cell.north, east, north)
            x, z = wgs84_to_dcs(theatre, lat, lon)
            xs.append(x)
            zs.append(z)
    return xs, zs


def cell_index_bounds(
    theatre: str, ref: str, step_m: float = PROBE_SPACING_M
) -> tuple[int, int, int, int]:
    """`(ix_min, ix_max, iz_min, iz_max)`: lattice indices enclosing cell
    `ref`, one step of slack each side for its slightly curved edges."""
    xs, zs = cell_corners(theatre, ref)
    return (
        math.floor(min(xs) / step_m) - 1,
        math.ceil(max(xs) / step_m) + 1,
        math.floor(min(zs) / step_m) - 1,
        math.ceil(max(zs) / step_m) + 1,
    )


def cell_mask(
    theatre: str,
    ref: str,
    ix0: int,
    iz0: int,
    n_rows: int,
    n_cols: int,
    step_m: float = PROBE_SPACING_M,
) -> npt.NDArray[np.bool_]:
    """Which points of the lattice window starting at `(ix0, iz0)` belong
    to cell `ref`; row = ix, column = iz."""
    ixs = np.arange(ix0, ix0 + n_rows, dtype=np.float64)
    izs = np.arange(iz0, iz0 + n_cols, dtype=np.float64)
    grid_ix, grid_iz = np.meshgrid(ixs, izs, indexing="ij")
    return in_snail_cell_array(
        theatre, snail_cell_utm(ref), grid_ix * step_m, grid_iz * step_m
    )


def cell_runs(theatre: str, ref: str, step_m: float = PROBE_SPACING_M) -> list[Run]:
    """The lattice points of cell `ref`, as runs ordered by `ix` then `iz0`.
    Empty when the cell holds no point (a cell past a UTM zone edge)."""
    ix_min, ix_max, iz_min, iz_max = cell_index_bounds(theatre, ref, step_m)
    ixs = np.arange(ix_min, ix_max + 1)
    izs = np.arange(iz_min, iz_max + 1)
    inside = cell_mask(theatre, ref, ix_min, iz_min, len(ixs), len(izs), step_m)
    runs: list[Run] = []
    for row, ix in enumerate(ixs):
        members = izs[inside[row]]
        if members.size == 0:
            continue
        start = int(members[0])
        previous = start
        for iz in members[1:]:
            value = int(iz)
            if value != previous + 1:
                runs.append((int(ix), start, previous - start + 1))
                start = value
            previous = value
        runs.append((int(ix), start, previous - start + 1))
    return runs


def run_points(runs: list[Run]) -> list[tuple[int, int]]:
    """Lattice indices in request order, the order the answer comes back in."""
    return [(ix, iz0 + k) for ix, iz0, n in runs for k in range(n)]
