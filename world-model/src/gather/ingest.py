"""Store one gathered cell in the probe store.

Raw values only: heights in metres and `land.SurfaceType` codes, on the
existing theatre-anchored 100 m `elevation` and `surface_type` grids. A
cell is recorded as covered only when every point answered; otherwise
nothing is marked, so the cell stays in the queue and is asked again.
"""

import sqlite3
from collections.abc import Sequence
from enum import Enum

from probe_store.models import ChunkStatus
from probe_store.schema import PROBE_SPACING_M
from probe_store.writer import upsert_cell_coverage, upsert_grid_samples

from .lattice import Run, run_points

#: The probe store's `grid.provenance` for live-mission DCS answers, the
#: same tag `build.pipeline.add_probe_chunk` writes.
PROVENANCE = "dcs_probe"
KINDS = ("elevation", "surface_type")


class IngestOutcome(Enum):
    STORED = "stored"
    EMPTY_CELL = "empty_cell"
    INCOMPLETE = "incomplete"
    #: A scenery cell over the object cap: asked again in its parts.
    SPLIT = "split"


def mark_empty_cell(conn: sqlite3.Connection, ref: str) -> None:
    """A cell with no lattice point: asked, nothing to store."""
    for kind in KINDS:
        upsert_cell_coverage(conn, kind, ref, ChunkStatus.QUERIED_VOID)


def ingest_cell(
    conn: sqlite3.Connection,
    ref: str,
    runs: list[Run],
    heights_m: Sequence[float | None],
    surface_types: Sequence[int | None],
    source_id: int | None,
) -> IngestOutcome:
    """Store the answer for cell `ref`, asked for as `runs`."""
    points = run_points(runs)
    if not points:
        mark_empty_cell(conn, ref)
        return IngestOutcome.EMPTY_CELL
    if len(heights_m) != len(points) or len(surface_types) != len(points):
        return IngestOutcome.INCOMPLETE
    heights: dict[tuple[int, int], float] = {}
    surfaces: dict[tuple[int, int], float] = {}
    for point, height, surface in zip(points, heights_m, surface_types, strict=True):
        if height is None or surface is None:
            return IngestOutcome.INCOMPLETE
        heights[point] = height
        surfaces[point] = float(surface)
    upsert_grid_samples(
        conn, "elevation", PROBE_SPACING_M, heights, source_id, PROVENANCE
    )
    upsert_grid_samples(
        conn, "surface_type", PROBE_SPACING_M, surfaces, source_id, PROVENANCE
    )
    for kind in KINDS:
        upsert_cell_coverage(conn, kind, ref, ChunkStatus.QUERIED_WITH_DATA)
    return IngestOutcome.STORED
