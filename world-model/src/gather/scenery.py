"""Scenery objects per snail cell (WM-M14, `plans/wm-m14/plan.md`).

A leaf is searched as one `world.VolumeType.BOX` around its corners
(decision D5). The Hook stops at its object cap and says "truncated"; the
leaf is then asked as its nine parts one depth deeper, and a part likewise,
down to `FLOOR_DEPTH`, where a truncated answer is stored as it came. A cell is done when it is covered or
all nine of its parts are.

The box's height range comes from the cell's gathered heights: DCS's
volume is 3D, so it must reach the lowest and highest ground in the cell.
A cell is therefore searched only once its heights are stored, and a cell
that is water at every lattice point is recorded void without a search.

Raw values only: every object the search returns inside the cell, with its
DCS type name, goes into the probe store; which of them are buildings is
the settlement processor's question (`gather.settlements`).
"""

import functools
import math
import sqlite3
from collections.abc import Set as AbstractSet
from dataclasses import dataclass

import numpy as np
import numpy.typing as npt

from dcs_coords.arrays import in_snail_cell_array
from dcs_coords.snail import parse_snail, snail_cell_utm
from probe_store.reader import load_grid_window
from probe_store.writer import replace_cell_features
from store.models import StoredFeature

from .lattice import cell_corners, cell_index_bounds, cell_mask
from .planner import finished_by_parts, leaf_parts

#: Probe store feature kind and cell coverage kind alike.
KIND = "scenery"
#: A depth-6 cell is 137 m across; the Hook's 500-object cap does not
#: truncate one in any area P1 measured (438 objects in an 873 m radius).
FLOOR_DEPTH = 6
#: `land.SurfaceType` SHALLOW_WATER and WATER.
_WATER_CODES = (2.0, 3.0)
#: The box past the cell's corners: its edges bow slightly in DCS x/z.
_EDGE_MARGIN_M = 5.0
#: Terrain between lattice points rises or dips past the sampled heights.
_VERTICAL_MARGIN_M = 20.0
#: Bounds of `aircraft-layer/src/schema/scenery.py`.
SIZE_MAX_M = 6000
_Y_MIN, _Y_MAX = -1000, 10000


@dataclass(frozen=True)
class Box:
    """Low and high corners in DCS metres (`world.VolumeType.BOX`)."""

    x0: int
    y0: int
    z0: int
    x1: int
    y1: int
    z1: int


class CellState:
    """Why a cell gets no box."""

    WAIT = "wait_heights"
    WATER = "water"
    EMPTY = "empty"


def scenery_done(queried: AbstractSet[str], leaf_depth: int) -> set[str]:
    """`queried` plus every cell, down from `FLOOR_DEPTH - 1` to
    `leaf_depth`, finished by its parts."""
    done = set(queried)
    for depth in range(FLOOR_DEPTH - 1, leaf_depth - 1, -1):
        done |= finished_by_parts(done, depth)
    return done


@functools.lru_cache(maxsize=1 << 16)
def _depth(ref: str) -> int:
    return len(parse_snail(ref)[2])


def _started(ref: str, done: AbstractSet[str]) -> bool:
    """Some cell below `ref` is done: `ref` is being asked in parts."""
    if _depth(ref) >= FLOOR_DEPTH:
        return False
    return any(part in done or _started(part, done) for part in leaf_parts(ref))


def scenery_target(
    ref: str, done: AbstractSet[str], split: AbstractSet[str]
) -> str | None:
    """The next cell to search for leaf `ref`: itself, or a part (or a
    part's part) when it is split; `None` when it is done."""
    if ref in done:
        return None
    if _depth(ref) < FLOOR_DEPTH and (ref in split or _started(ref, done)):
        for part in leaf_parts(ref):
            target = scenery_target(part, done, split)
            if target is not None:
                return target
        return None
    return ref


def cell_heights(
    conn: sqlite3.Connection, theatre: str, ref: str
) -> npt.NDArray[np.float64] | str:
    """The gathered heights of cell `ref`'s lattice points, or a
    `CellState` saying why the cell needs no DCS call (yet). Road snapping
    (WM-M15) shares the check."""
    ix_min, ix_max, iz_min, iz_max = cell_index_bounds(theatre, ref)
    n_rows, n_cols = ix_max - ix_min + 1, iz_max - iz_min + 1
    inside = cell_mask(theatre, ref, ix_min, iz_min, n_rows, n_cols)
    if not inside.any():
        return CellState.EMPTY
    heights = load_grid_window(conn, "elevation", ix_min, iz_min, n_rows, n_cols)[
        inside
    ]
    surfaces = load_grid_window(conn, "surface_type", ix_min, iz_min, n_rows, n_cols)[
        inside
    ]
    if np.isnan(heights).any() or np.isnan(surfaces).any():
        return CellState.WAIT
    if np.isin(surfaces, _WATER_CODES).all():
        return CellState.WATER
    return heights


def cell_box(conn: sqlite3.Connection, theatre: str, ref: str) -> Box | str:
    """The box to search for cell `ref`, or a `CellState` saying why there
    is none. `ValueError` for a cell wider than the wire allows (a leaf
    depth below 3)."""
    heights = cell_heights(conn, theatre, ref)
    if isinstance(heights, str):
        return heights
    xs, zs = cell_corners(theatre, ref)
    box = Box(
        x0=math.floor(min(xs) - _EDGE_MARGIN_M),
        y0=_clamp_y(math.floor(float(heights.min()) - _VERTICAL_MARGIN_M)),
        z0=math.floor(min(zs) - _EDGE_MARGIN_M),
        x1=math.ceil(max(xs) + _EDGE_MARGIN_M),
        y1=_clamp_y(math.ceil(float(heights.max()) + _VERTICAL_MARGIN_M)),
        z1=math.ceil(max(zs) + _EDGE_MARGIN_M),
    )
    if box.x1 - box.x0 > SIZE_MAX_M or box.z1 - box.z0 > SIZE_MAX_M:
        raise ValueError(f"cell {ref} is wider than a scenery box may be")
    return box


def _clamp_y(y: int) -> int:
    return min(max(y, _Y_MIN), _Y_MAX)


def ingest_scenery(
    conn: sqlite3.Connection,
    theatre: str,
    ref: str,
    objects: list[tuple[int, int, str]],
    source_id: int | None,
    capped: bool = False,
) -> int:
    """Store the objects of `objects` that lie in cell `ref` and mark the
    cell covered; the count stored. `capped`: a floor cell's truncated
    answer, kept as it came."""
    if objects:
        xs = np.array([o[0] for o in objects], dtype=np.float64)
        zs = np.array([o[1] for o in objects], dtype=np.float64)
        inside = in_snail_cell_array(theatre, snail_cell_utm(ref), xs, zs)
    else:
        inside = np.zeros(0, dtype=np.bool_)
    tags = {"capped": True} if capped else {}
    features = [
        StoredFeature(
            kind=KIND,
            geom_type="Point",
            geometry=[(float(x), float(z))],
            name=None,
            subtype=type_name or None,
            tags=tags,
            source_id=source_id,
            source_ref=ref,
            provenance={"geometry": "dcs", "subtype": "dcs"},
            confidence={"geometry": "high", "subtype": "high"},
            position_uncertainty_m=1.0,
        )
        for (x, z, type_name), keep in zip(objects, inside, strict=True)
        if keep
    ]
    replace_cell_features(conn, KIND, ref, features)
    return len(features)


def mark_scenery_void(conn: sqlite3.Connection, ref: str) -> None:
    """A cell with nothing to search: no lattice point, or all water."""
    replace_cell_features(conn, KIND, ref, [])


def scenery_depth(ref: str) -> int:
    return _depth(ref)
