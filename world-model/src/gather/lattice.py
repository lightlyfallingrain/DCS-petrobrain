"""A snail cell's points on the probe store's 100 m lattice, as request runs.

Lattice point `(ix, iz)` sits at DCS `(ix * 100, iz * 100)`, which is grid
`(row, col)` in the probe store (`probe_store.writer.upsert_grid_samples`).
A point belongs to the cell `dcs_coords.arrays.in_snail_cell_array` puts it
in, so cells of one depth never share or miss a point.
"""

import math

import numpy as np

from dcs_coords import wgs84_to_dcs
from dcs_coords.arrays import in_snail_cell_array
from dcs_coords.mgrs import utm_to_wgs84
from dcs_coords.snail import snail_cell_utm
from probe_store.schema import PROBE_SPACING_M

#: `(ix, iz0, n)`: `n` lattice points at `ix`, from `iz0` upwards.
Run = tuple[int, int, int]


def cell_runs(theatre: str, ref: str, step_m: float = PROBE_SPACING_M) -> list[Run]:
    """The lattice points of cell `ref`, as runs ordered by `ix` then `iz0`.
    Empty when the cell holds no point (a cell past a UTM zone edge)."""
    cell = snail_cell_utm(ref)
    xs: list[float] = []
    zs: list[float] = []
    for east in (cell.east_min, cell.east_max):
        for north in (cell.north_min, cell.north_max):
            lat, lon = utm_to_wgs84(cell.zone, cell.north, east, north)
            x, z = wgs84_to_dcs(theatre, lat, lon)
            xs.append(x)
            zs.append(z)
    # One step of slack each side: the cell's edges are not straight lines in
    # DCS x/z, only nearly so at this size.
    ix_min = math.floor(min(xs) / step_m) - 1
    ix_max = math.ceil(max(xs) / step_m) + 1
    iz_min = math.floor(min(zs) / step_m) - 1
    iz_max = math.ceil(max(zs) / step_m) + 1
    ixs = np.arange(ix_min, ix_max + 1)
    izs = np.arange(iz_min, iz_max + 1)
    grid_ix, grid_iz = np.meshgrid(ixs, izs, indexing="ij")
    inside = in_snail_cell_array(
        theatre,
        cell,
        grid_ix.astype(np.float64) * step_m,
        grid_iz.astype(np.float64) * step_m,
    )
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
