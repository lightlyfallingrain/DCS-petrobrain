"""Scenery objects per snail cell (WM-M14, `plans/wm-m14/plan.md`).

A leaf is searched as one sphere around its lattice points. The Hook stops
at its object cap and says "truncated"; the leaf is then asked as its nine
parts one depth deeper, and a part likewise, down to `FLOOR_DEPTH`, where a
truncated answer is stored as it came. A cell is done when it is covered or
all nine of its parts are.

The sphere is sized from the cell's gathered heights: DCS's sphere is 3D,
so in steep ground a radius covering the cell's footprint alone would miss
objects well above or below its centre. A cell is therefore searched only
once its heights are stored, and a cell that is water at every lattice
point is recorded void without a search.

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

from dcs_coords.arrays import in_snail_cell_array
from dcs_coords.snail import parse_snail, snail_cell_utm
from probe_store.reader import load_grid_window
from probe_store.schema import PROBE_SPACING_M
from probe_store.writer import replace_cell_features
from store.models import StoredFeature

from .lattice import cell_index_bounds, cell_mask
from .planner import finished_by_parts, leaf_parts

#: Probe store feature kind and cell coverage kind alike.
KIND = "scenery"
#: A depth-6 cell is 137 m across; the Hook's 500-object cap does not
#: truncate one in any area P1 measured (438 objects in an 873 m radius).
FLOOR_DEPTH = 6
#: `land.SurfaceType` SHALLOW_WATER and WATER.
_WATER_CODES = (2.0, 3.0)
#: Half the lattice diagonal: a cell's area reaches this far past its
#: outermost lattice point.
_LATTICE_REACH_M = PROBE_SPACING_M * math.sqrt(2.0) / 2.0
#: Terrain between lattice points rises or dips past the sampled heights.
_VERTICAL_MARGIN_M = 20.0
#: Bounds of `aircraft-layer/src/schema/scenery.py`.
RADIUS_MAX_M = 3000
_Y_MIN, _Y_MAX = -1000, 10000


@dataclass(frozen=True)
class Sphere:
    x: int
    y: int
    z: int
    r: int


class CellState:
    """Why a cell gets no sphere."""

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


def cell_sphere(conn: sqlite3.Connection, theatre: str, ref: str) -> Sphere | str:
    """The sphere to search for cell `ref`, or a `CellState` saying why
    there is none."""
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
    rows, cols = np.nonzero(inside)
    xs = (rows + ix_min) * PROBE_SPACING_M
    zs = (cols + iz_min) * PROBE_SPACING_M
    cx, cz = float(xs.mean()), float(zs.mean())
    horizontal = float(np.hypot(xs - cx, zs - cz).max()) + _LATTICE_REACH_M
    low, high = float(heights.min()), float(heights.max())
    vertical = (high - low) / 2.0 + _VERTICAL_MARGIN_M
    radius = math.ceil(math.hypot(horizontal, vertical))
    return Sphere(
        x=round(cx),
        y=min(max(round((low + high) / 2.0), _Y_MIN), _Y_MAX),
        z=round(cz),
        r=min(radius, RADIUS_MAX_M),
    )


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
