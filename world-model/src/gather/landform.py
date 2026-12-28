"""Ridge and valley lines from gathered heights, one snail cell at a time.

The cell (depth 2, 11.1 km) is processed in a window of gathered heights:
the cell plus a classify margin (geomorphons lookup plus closing/thinning
reach) plus a trace pad. A point is *valid* when every height within the
margin of it was gathered; its class and skeleton then equal what unlimited
context gives (WM-B21 P0). The cell is processed once all its own points are
valid.

Lines are traced over the window's valid skeleton and judged whole (length,
relief), then cut to the cell: a ridge crossing the cell edge keeps the
relief of its full length instead of being dropped as a short piece. A line
touching a valid point next to a gap in the gathered heights may continue
into the gap, so it is stored *provisional*; the cell is reprocessed while
gaps remain in its window, and is *final* once the window is complete.
"""

import math
from dataclasses import dataclass, replace

import numpy as np
import numpy.typing as npt

from build.ingest_terrain import DEFAULT_MARGIN_CELLS, split_core_segments
from store.models import StoredFeature
from terrain.features import (
    DEFAULT_MIN_RELIEF_M,
    TerrainComponent,
    component_from_trace,
    filter_by_relief,
    to_stored_features,
)
from terrain.geomorphons import RIDGE_KINDS, VALLEY_KINDS, geomorphons
from terrain.skeleton import (
    DEFAULT_MIN_LINE_LENGTH_CELLS,
    close_and_thin,
    family_mask,
    trace,
)

#: Bump when a change here changes the lines for the same heights; cells
#: recorded final under another version are processed again.
LANDFORM_VERSION = 1


@dataclass(frozen=True)
class LandformSettings:
    #: Snail depth of the processing cell (11.1 km).
    cell_depth: int = 2
    #: Heights needed around a point for an exact class and skeleton, in
    #: lattice steps (2 km at 100 m; P0 measured 1.8 km exact).
    margin_cells: int = DEFAULT_MARGIN_CELLS
    #: Window beyond the cell, past the margin, over which lines are traced
    #: and judged before being cut to the cell.
    pad_m: float = 5000.0
    #: Least time between two processing passes, so processing never
    #: crowds out gathering.
    pass_interval_s: float = 5.0
    min_relief_m: float = DEFAULT_MIN_RELIEF_M
    min_line_length_cells: int = DEFAULT_MIN_LINE_LENGTH_CELLS


@dataclass(frozen=True)
class CellLines:
    features: list[StoredFeature]
    #: The window had no gaps: gathering more cannot change these lines.
    final: bool


def _box_all(mask: npt.NDArray[np.bool_], radius: int) -> npt.NDArray[np.bool_]:
    """True where every point within `radius` steps (a square) is True;
    points past the array edge count as False."""
    padded = np.pad(mask.astype(np.int64), radius, constant_values=0)
    integral = np.pad(padded.cumsum(axis=0).cumsum(axis=1), ((1, 0), (1, 0)))
    side = 2 * radius + 1
    n_rows, n_cols = mask.shape
    total = (
        integral[side : side + n_rows, side : side + n_cols]
        - integral[0:n_rows, side : side + n_cols]
        - integral[side : side + n_rows, 0:n_cols]
        + integral[0:n_rows, 0:n_cols]
    )
    return np.asarray(total == side * side)


def _box_any(mask: npt.NDArray[np.bool_], radius: int) -> npt.NDArray[np.bool_]:
    return ~_box_all(~mask, radius) if mask.any() else np.zeros_like(mask)


def window_lines(
    dem: npt.NDArray[np.float64],
    core: npt.NDArray[np.bool_],
    origin_x: float,
    origin_z: float,
    spacing_m: float,
    settings: LandformSettings,
) -> CellLines | None:
    """Ridge/valley features for the `core` points of a height window
    (`NaN` = not gathered), or `None` while a core point is not yet valid.
    Features carry `provisional` in their tags; `source_ref` is
    `<kind>_<n>` and `source_id` is unset, for the caller to fill."""
    if not core.any():
        return CellLines(features=[], final=True)
    margin = settings.margin_cells
    have = ~np.isnan(dem)
    valid = _box_all(have, margin)
    if not valid[core].all():
        return None
    # A point past the window edge is never gathered here, so only gaps
    # inside the window make a line provisional.
    border = ~_box_all(np.ones_like(have), margin)
    frontier = valid & _box_any(~valid & ~border, 1)

    classes = geomorphons(dem, spacing_m)
    whole: list[TerrainComponent] = []
    for kind, kinds in (("ridge", RIDGE_KINDS), ("valley", VALLEY_KINDS)):
        skeleton = close_and_thin(family_mask(classes, kinds)) & valid
        for cells in trace(skeleton, min_cells=settings.min_line_length_cells):
            whole.append(
                component_from_trace(kind, cells, dem, origin_x, origin_z, spacing_m)
            )

    pieces: list[tuple[TerrainComponent, bool]] = []
    for line in filter_by_relief(whole, min_relief_m=settings.min_relief_m):
        provisional = bool(any(frontier[row, col] for row, col in line.cells))
        for segment in split_core_segments(
            line.cells, core, settings.min_line_length_cells
        ):
            pieces.append(
                (
                    component_from_trace(
                        line.kind, segment, dem, origin_x, origin_z, spacing_m
                    ),
                    provisional,
                )
            )

    stored = to_stored_features(
        [piece for piece, _ in pieces], source_id=None, position_uncertainty_m=spacing_m
    )
    features = [
        replace(feature, tags={**feature.tags, "provisional": provisional})
        for feature, (_, provisional) in zip(stored, pieces, strict=True)
    ]
    return CellLines(features=features, final=bool(have.all()))


def window_extent(
    ix_min: int,
    ix_max: int,
    iz_min: int,
    iz_max: int,
    spacing_m: float,
    settings: LandformSettings,
) -> tuple[int, int, int, int]:
    """`(ix0, iz0, n_rows, n_cols)`: the lattice window around a cell's
    index bounds, margin and pad added on every side."""
    reach = settings.margin_cells + math.ceil(settings.pad_m / spacing_m)
    ix0 = ix_min - reach
    iz0 = iz_min - reach
    return ix0, iz0, ix_max + reach - ix0 + 1, iz_max + reach - iz0 + 1
