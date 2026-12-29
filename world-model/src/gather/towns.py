"""`towns.lua` named places into the theatre store (WM-M14, decision U4).

The collector reads the file from the DCS install; this module parses it
with the build's own parser and writes the same `named_place` rows the
theatre build writes (`build.ingest_towns`), so `find_place_by_name` and
settlement naming work before any building is gathered. Stored once per
store; named places of other sources (an OSM import, WM-M16) do not count.
"""

import datetime
import sqlite3
from pathlib import Path

from build.ingest_towns import ingest_towns
from build.region import REGIONS
from dcs_data.towns import parse_towns_text
from store.models import Source
from store.schema import check_schema_version
from store.writer import insert_source, replace_features_by_ref_prefix

SOURCE_NAME = "DCS towns.lua (via the collector)"


def has_named_places(store_path: Path) -> bool:
    """Whether this module's `towns.lua` places are stored; names of
    another source (an OSM import) do not count."""
    store = sqlite3.connect(f"file:{store_path}?mode=ro", uri=True)
    try:
        row = store.execute(
            "SELECT 1 FROM feature JOIN source ON feature.source_id = source.id "
            "WHERE feature.kind = 'named_place' AND source.name = ? LIMIT 1",
            (SOURCE_NAME,),
        ).fetchone()
    finally:
        store.close()
    return row is not None


def store_towns(store_path: Path, theatre: str, text: str) -> int:
    """Parse `text` and write its places into the store; the count
    written. `ValueError` when the text does not parse as this theatre's
    `towns.lua` (`parse_towns_text`'s strict checks), or the theatre has
    no registered full region."""
    entries = parse_towns_text(text, theatre)
    region = REGIONS.get(f"{theatre.lower()}-full")
    if region is None or region.theatre != theatre:
        raise ValueError(f"no full region registered for {theatre!r}")
    store = sqlite3.connect(f"file:{store_path}?mode=rw", uri=True)
    try:
        check_schema_version(store)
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
        replace_features_by_ref_prefix(store, source_id, "", features)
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
