"""`towns.lua` named places into the theatre store (WM-M14, decision U4).

The collector reads the file from the DCS install; this module parses it
with the build's own parser and writes the same `named_place` rows the
theatre build writes (`build.ingest_towns`), so `find_place_by_name` and
settlement naming work before any building is gathered. Re-read when the
file changes (WM-M17); named places of other sources (an OSM import,
WM-M16) are untouched.
"""

import datetime
import sqlite3
from pathlib import Path

from build.ingest_towns import ingest_towns
from dcs_data.towns import parse_towns_text
from store.models import Source
from store.reader import load_only_region
from store.schema import check_schema_version
from store.theatre import set_file_version
from store.writer import (
    delete_features_of_source,
    insert_source,
    replace_features_by_ref_prefix,
)

SOURCE_NAME = "DCS towns.lua (via the collector)"
#: The deprecated full build's source for the same file (`build.pipeline`).
LEGACY_SOURCE_NAME = "towns.lua"
FILE_NAME = "towns.lua"


def store_towns(
    store_path: Path, theatre: str, text: str, version: str | None = None
) -> int:
    """Parse `text` and replace the store's `towns.lua` places, clipped to
    the store's region, then record the file's `version` (its
    `ETag`); the count written. `ValueError` when the text does
    not parse as `towns.lua` (`parse_towns_text`'s strict checks) or the
    store has no region. `theatre` must be convertible."""
    entries = parse_towns_text(text)
    store = sqlite3.connect(f"file:{store_path}?mode=rw", uri=True)
    try:
        check_schema_version(store)
        region = load_only_region(store)
        if region is None:
            raise ValueError(f"store {store_path} has no region")
        source_id = _source_id(store)
        features = ingest_towns(
            entries,
            theatre,
            region.centre_x,
            region.centre_z,
            region.half_extent_x_m,
            region.half_extent_z_m,
            source_id,
        )
        # A store from the deprecated full build holds the same places under
        # its own source; the refreshed file replaces them too.
        delete_features_of_source(store, LEGACY_SOURCE_NAME)
        replace_features_by_ref_prefix(store, source_id, "", features)
        set_file_version(store, FILE_NAME, version)
    finally:
        store.close()
    return len(features)


def _source_id(store: sqlite3.Connection) -> int:
    row = store.execute(
        "SELECT id FROM source WHERE name = ? ORDER BY id LIMIT 1", (SOURCE_NAME,)
    ).fetchone()
    if row is not None:
        return int(row[0])
    return insert_source(
        store,
        Source(
            name=SOURCE_NAME,
            fetched_at=datetime.datetime.now(datetime.UTC).isoformat(),
            raw_path="",
            attribution="Eagle Dynamics DCS World terrain data",
            notes="Mods/terrains/<theatre>/map/towns.lua, read-only",
        ),
    )
