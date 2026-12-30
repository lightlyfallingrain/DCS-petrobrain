"""Road points per snail cell (WM-M15, `plans/wm-m15/plan.md`).

The Hook snaps every lattice point of a cell to the nearest road
(`land.getClosestPointOnRoads`). Snapping costs about 50 us a point, so
road requests have their own throttle (decision D1): whole leaves while
they stay within budget, else the nine parts one depth deeper.

Raw values only: each distinct snapped point that lies inside the asked
cell goes into the probe store. A lattice point whose nearest road lies in
another cell adds nothing here: that cell's own lattice points find it. A
cell is asked only once its heights are stored, and one that is water at
every lattice point is recorded void without a call (as scenery).
"""

import sqlite3
from collections.abc import Sequence
from collections.abc import Set as AbstractSet

import numpy as np

from dcs_coords.arrays import in_snail_cell_array
from dcs_coords.snail import snail_cell_utm
from probe_store.writer import replace_cell_features
from store.models import StoredFeature

from .planner import finished_by_parts

#: Probe store feature kind and cell coverage kind alike.
KIND = "road_point"


def roads_done(queried: AbstractSet[str], leaf_depth: int) -> set[str]:
    """`queried` plus every leaf whose nine parts are all queried."""
    return set(queried) | finished_by_parts(queried, leaf_depth)


def ingest_roads(
    conn: sqlite3.Connection,
    theatre: str,
    ref: str,
    expected_points: int,
    snapped: Sequence[tuple[int, int] | None],
    source_id: int | None,
) -> int | None:
    """Store the distinct snapped points of `snapped` that lie in cell
    `ref` and mark the cell covered; the count stored. `None` when the
    answer does not hold one entry per asked lattice point: nothing is
    stored and the cell is asked again later. A `None` entry is a point
    DCS found no road for."""
    if len(snapped) != expected_points:
        return None
    unique = sorted({p for p in snapped if p is not None})
    if unique:
        xs = np.array([p[0] for p in unique], dtype=np.float64)
        zs = np.array([p[1] for p in unique], dtype=np.float64)
        inside = in_snail_cell_array(theatre, snail_cell_utm(ref), xs, zs)
    else:
        inside = np.zeros(0, dtype=np.bool_)
    features = [
        StoredFeature(
            kind=KIND,
            geom_type="Point",
            geometry=[(float(x), float(z))],
            name=None,
            subtype=None,
            tags={},
            source_id=source_id,
            source_ref=ref,
            provenance={"geometry": "dcs"},
            confidence={"geometry": "high"},
            position_uncertainty_m=1.0,
        )
        for (x, z), keep in zip(unique, inside, strict=True)
        if keep
    ]
    replace_cell_features(conn, KIND, ref, features)
    return len(features)


def mark_roads_void(conn: sqlite3.Connection, ref: str) -> None:
    """A cell with nothing to snap: no lattice point, or all water."""
    replace_cell_features(conn, KIND, ref, [])
