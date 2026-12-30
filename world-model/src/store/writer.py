"""Write-side primitives for the world-model store.

`insert_features` populates the `feature_bbox` R*Tree in the same
transaction as the `feature` row insert, by explicit SQL rather than a
database trigger -- one place to read this logic, one place to debug it.
Bbox bounds come from `geometry.bbox_of`, the same module `store/reader.py`
uses for its own geometry math, so build-time and query-time bboxes can
never silently disagree. It also computes `feature.name_ascii` from
`feature.name` via `text_fold.fold_name` -- derived,
100% deterministic from `name`, so it lives here rather than as a new
`StoredFeature` field every producer would need to set.
"""

import json
import os
import sqlite3
from pathlib import Path

from dcs_coords.projections import TmercParams
from geometry import bbox_of
from text_fold import fold_name

from .models import ElevationGrid, Region, Source, StoredFeature, SurfaceGrid
from .schema import create_schema
from .theatre import write_projection


def open_for_build(db_path: Path) -> sqlite3.Connection:
    """Open a fresh `.sqlite` file at `db_path` for a rebuild.

    Deletes any existing file first -- the store is always rebuilt from
    `data/raw/`, never patched in place (see the concept doc's "keep raw
    separate from derived so the database can be rebuilt"). Creates parent
    directories as needed.
    """
    db_path.parent.mkdir(parents=True, exist_ok=True)
    if db_path.exists():
        db_path.unlink()
    conn = sqlite3.connect(db_path)
    create_schema(conn)
    return conn


def insert_source(conn: sqlite3.Connection, source: Source) -> int:
    """Insert a `Source` row and return its assigned id."""
    cursor = conn.execute(
        "INSERT INTO source (name, fetched_at, raw_path, attribution, notes) "
        "VALUES (?, ?, ?, ?, ?)",
        (
            source.name,
            source.fetched_at,
            source.raw_path,
            source.attribution,
            source.notes,
        ),
    )
    conn.commit()
    row_id = cursor.lastrowid
    assert row_id is not None
    return row_id


def insert_region(conn: sqlite3.Connection, region: Region) -> None:
    """Insert (or replace) a `Region` row."""
    conn.execute(
        "INSERT OR REPLACE INTO region "
        "(name, theatre, centre_x, centre_z, half_extent_x_m, half_extent_z_m, built_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        (
            region.name,
            region.theatre,
            region.centre_x,
            region.centre_z,
            region.half_extent_x_m,
            region.half_extent_z_m,
            region.built_at,
        ),
    )
    conn.commit()


def insert_features(conn: sqlite3.Connection, features: list[StoredFeature]) -> None:
    """Insert `features` and their `feature_bbox` R*Tree rows in one
    transaction. Raises `ValueError` if a feature's `geometry` is empty
    (bbox is undefined), or if a `LineString`/`Polygon` feature's geometry
    has fewer than two points -- `store/models.py`'s own `StoredFeature`
    docstring documents "two or more pairs" as the convention for those two
    geom types, and this is the one place every producer's geometry passes
    through before reaching the database, so it is the right place to
    enforce it for all of them rather than trusting each producer not to
    emit a malformed line/ring -- a generic backstop, not a substitute for
    each producer guarding itself)."""
    for feature in features:
        if not feature.geometry:
            raise ValueError(
                f"Cannot insert feature (kind={feature.kind!r}, "
                f"name={feature.name!r}) with empty geometry"
            )
        if feature.geom_type in ("LineString", "Polygon") and len(feature.geometry) < 2:
            raise ValueError(
                f"Cannot insert {feature.geom_type} feature (kind="
                f"{feature.kind!r}, name={feature.name!r}) with only "
                f"{len(feature.geometry)} point(s) -- {feature.geom_type} "
                "requires two or more"
            )
        name_ascii = fold_name(feature.name) if feature.name is not None else None
        cursor = conn.execute(
            "INSERT INTO feature "
            "(kind, geom_type, geom_json, name, name_ascii, subtype, tags_json, "
            " source_id, source_ref, provenance_json, confidence_json, "
            " position_uncertainty_m) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                feature.kind,
                feature.geom_type,
                json.dumps([list(p) for p in feature.geometry]),
                feature.name,
                name_ascii,
                feature.subtype,
                json.dumps(feature.tags),
                feature.source_id,
                feature.source_ref,
                json.dumps(feature.provenance),
                json.dumps(feature.confidence),
                feature.position_uncertainty_m,
            ),
        )
        feature_id = cursor.lastrowid
        assert feature_id is not None

        min_x, max_x, min_z, max_z = bbox_of(feature.geometry)
        conn.execute(
            "INSERT INTO feature_bbox (id, min_x, max_x, min_z, max_z) "
            "VALUES (?, ?, ?, ?, ?)",
            (feature_id, min_x, max_x, min_z, max_z),
        )
    conn.commit()


def insert_grid(conn: sqlite3.Connection, grid: ElevationGrid | SurfaceGrid) -> int:
    """Insert a grid's metadata row and its `grid_sample` cells in one
    transaction. Returns the assigned `grid.id`. `kind` is derived from the
    dataclass type (`'elevation'` for `ElevationGrid`, `'surface_type'` for
    `SurfaceGrid`) so the caller cannot desync the two."""
    kind = "elevation" if isinstance(grid, ElevationGrid) else "surface_type"
    cursor = conn.execute(
        "INSERT INTO grid "
        "(kind, origin_x, origin_z, spacing_m, n_rows, n_cols, source_id, "
        " provenance, stats_json) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            kind,
            grid.origin_x,
            grid.origin_z,
            grid.spacing_m,
            grid.n_rows,
            grid.n_cols,
            grid.source_id,
            grid.provenance,
            json.dumps(grid.stats),
        ),
    )
    grid_id = cursor.lastrowid
    assert grid_id is not None

    for row in range(grid.n_rows):
        for col in range(grid.n_cols):
            value = grid.samples[row][col] if row < len(grid.samples) else None
            if value is None:
                continue
            conn.execute(
                "INSERT INTO grid_sample (grid_id, row, col, value) VALUES (?, ?, ?, ?)",
                (grid_id, row, col, float(value)),
            )
    conn.commit()
    return grid_id


def create_store_if_missing(
    db_path: Path, region: Region, projection: TmercParams | None = None
) -> bool:
    """Create an empty store with `region` (and a fitted `projection`, for
    a terrain outside `THEATRE_PROJECTIONS`) at `db_path` unless a file is
    there; True when created. A store built incrementally from gathered
    data starts this way. Written to a temporary file and renamed, so a
    reader never sees a store without its region row or projection."""
    if db_path.exists():
        return False
    db_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = db_path.with_name(db_path.name + ".creating")
    tmp_path.unlink(missing_ok=True)
    conn = sqlite3.connect(tmp_path)
    try:
        create_schema(conn)
        insert_region(conn, region)
        if projection is not None:
            write_projection(conn, projection)
    finally:
        conn.close()
    try:
        # `os.link` fails if another process created the store meanwhile;
        # its store is kept.
        os.link(tmp_path, db_path)
    except FileExistsError:
        return False
    finally:
        tmp_path.unlink(missing_ok=True)
    return True


def delete_features_of_source(
    conn: sqlite3.Connection, source_name: str, kind: str | None = None
) -> int:
    """Delete the features of every source named `source_name` (of `kind`
    only, when given), uncommitted; the count deleted."""
    query = (
        "SELECT feature.id FROM feature JOIN source ON source.id = feature.source_id "
        "WHERE source.name = ?"
    )
    params: tuple[str, ...] = (source_name,)
    if kind is not None:
        query += " AND feature.kind = ?"
        params += (kind,)
    stale = [(row[0],) for row in conn.execute(query, params)]
    conn.executemany("DELETE FROM feature_bbox WHERE id = ?", stale)
    conn.executemany("DELETE FROM feature WHERE id = ?", stale)
    return len(stale)


def replace_features_by_ref_prefix(
    conn: sqlite3.Connection,
    source_id: int,
    ref_prefix: str,
    features: list[StoredFeature],
) -> None:
    """Delete `source_id`'s features whose `source_ref` starts with
    `ref_prefix`, then insert `features`, in one transaction. A derived
    area's rows are replaced whole, so a line that changed or vanished
    leaves nothing behind."""
    stale = [
        row[0]
        for row in conn.execute(
            "SELECT id FROM feature WHERE source_id = ? "
            "AND substr(source_ref, 1, ?) = ?",
            (source_id, len(ref_prefix), ref_prefix),
        )
    ]
    conn.executemany("DELETE FROM feature_bbox WHERE id = ?", [(i,) for i in stale])
    conn.executemany("DELETE FROM feature WHERE id = ?", [(i,) for i in stale])
    if features:
        insert_features(conn, features)
    else:
        conn.commit()
