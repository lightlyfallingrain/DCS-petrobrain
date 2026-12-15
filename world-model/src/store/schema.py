"""SQL DDL for the world-model SQLite store, and schema-version discipline.

`SCHEMA_VERSION` is bumped whenever the DDL below changes in an
incompatible way. Because the database is always rebuilt from `data/raw/`
(never hand-edited), a version mismatch is not a migration problem -- it is
a signal that the `.sqlite` file on disk predates the code reading it and
must be rebuilt.

Version 3 (M7 Stage 2): `grid.provenance` records which source a grid's
cells came from (`"srtm"` vs `"dcs_probe"`) -- SRTM becomes the primary
full-theatre elevation source in M7 Stage 2, alongside the pre-existing
DCS-live-probe grid path, so a `grid` row's own `kind` ("elevation" /
"surface_type") is no longer enough to say which of the two produced it.
See `store/models.py`'s `ElevationGrid`/`SurfaceGrid` docstrings and
`build/ingest_srtm.py`/`build/ingest_probe.py`.

Version 4 (WM-M11 Stage 3): `idx_feature_kind` indexes `feature(kind, id)`.
Despite this index's original rationale, `EXPLAIN QUERY PLAN` on the real
store (`plans/wm-m11-stage3/performance.md`) shows `nearest_feature`/
`features_in_bbox`'s per-poll query leads with the R*Tree candidate id
list (`id IN (...)`), never touching this index; its confirmed
beneficiary is `all_features`/`count_features` (build-time only, e.g.
`build/ingest_junctions.py`).
`feature.name_ascii` is a derived, casefolded/diacritic-folded copy of
`name` (`text_fold.fold_name`), with its own `idx_feature_kind_name_ascii`
covering index, so `query.search.find_place_by_name` can prefilter in SQL
instead of decoding every named feature's geometry to compare a substring.
See `text_fold.py`'s own docstring for the one hazard this introduces:
changing the fold function later does not retroactively re-fold a built
store's stored `name_ascii` values, so such a change must bump this
version by hand too.
"""

import sqlite3
from pathlib import Path

SCHEMA_VERSION = 4

_DDL = """
CREATE TABLE meta (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE source (
    id INTEGER PRIMARY KEY,
    name TEXT,
    fetched_at TEXT,
    raw_path TEXT,
    attribution TEXT,
    notes TEXT
);

CREATE TABLE region (
    name TEXT PRIMARY KEY,
    theatre TEXT,
    centre_x REAL,
    centre_z REAL,
    half_extent_x_m REAL,
    half_extent_z_m REAL,
    built_at TEXT
);

CREATE TABLE feature (
    id INTEGER PRIMARY KEY,
    kind TEXT,
    geom_type TEXT,
    geom_json TEXT,
    name TEXT,
    name_ascii TEXT,
    subtype TEXT,
    tags_json TEXT,
    source_id INTEGER REFERENCES source(id),
    source_ref TEXT,
    provenance_json TEXT,
    confidence_json TEXT,
    position_uncertainty_m REAL
);

CREATE INDEX idx_feature_kind ON feature(kind, id);

CREATE INDEX idx_feature_kind_name_ascii ON feature(kind, name_ascii);

CREATE VIRTUAL TABLE feature_bbox USING rtree(
    id,
    min_x, max_x,
    min_z, max_z
);

CREATE TABLE grid (
    id INTEGER PRIMARY KEY,
    kind TEXT,
    origin_x REAL,
    origin_z REAL,
    spacing_m REAL,
    n_rows INT,
    n_cols INT,
    source_id INTEGER REFERENCES source(id),
    provenance TEXT,
    stats_json TEXT
);

CREATE TABLE grid_sample (
    grid_id INT,
    row INT,
    col INT,
    value REAL,
    PRIMARY KEY (grid_id, row, col)
) WITHOUT ROWID;
"""


def create_schema(conn: sqlite3.Connection) -> None:
    """Create all tables/indexes on an empty connection and record
    `SCHEMA_VERSION` in `meta`. Raises `sqlite3.OperationalError` if the
    schema already exists (callers building a fresh `.sqlite` should delete
    any prior file first -- see `build/pipeline.py`'s idempotent rebuild)."""
    conn.executescript(_DDL)
    conn.execute(
        "INSERT INTO meta (key, value) VALUES ('schema_version', ?)",
        (str(SCHEMA_VERSION),),
    )
    conn.commit()


def check_schema_version(conn: sqlite3.Connection) -> None:
    """Raise `ValueError` if the open database's `schema_version` does not
    match this code's `SCHEMA_VERSION`."""
    row = conn.execute("SELECT value FROM meta WHERE key = 'schema_version'").fetchone()
    if row is None:
        raise ValueError(
            "Database has no 'schema_version' meta row -- not a valid world-model store"
        )
    stored_version = int(row[0])
    if stored_version != SCHEMA_VERSION:
        raise ValueError(
            f"Database schema_version {stored_version} does not match "
            f"code's SCHEMA_VERSION {SCHEMA_VERSION} -- rebuild the database"
        )


def open_store_read_only(
    db_path: Path, *, check_same_thread: bool = True
) -> sqlite3.Connection:
    """Open an already-built world-model store read-only and refuse one
    whose `schema_version` is not this code's (WM-M11 Stage 5).

    Every runtime read path opens its store through here, so a stale store
    fails at open with `check_schema_version`'s "rebuild the database"
    message instead of being queried with the wrong column set. Read-only
    (`file:...?mode=ro`) also means a mistyped path fails here with
    `sqlite3.OperationalError` rather than silently creating an empty store.

    Raises `sqlite3.Error` if the file cannot be opened or has no `meta`
    table, and `ValueError` (from `check_schema_version`) on a missing or
    mismatched version row. The connection is closed before either
    propagates."""
    conn = sqlite3.connect(
        f"file:{db_path}?mode=ro", uri=True, check_same_thread=check_same_thread
    )
    try:
        check_schema_version(conn)
    except BaseException:
        conn.close()
        raise
    return conn
