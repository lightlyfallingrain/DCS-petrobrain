"""Optional OpenStreetMap import into the theatre store (WM-M16).

The theatre store fills from gathering alone. OSM adds what no DCS call
sees: forest and other landcover, water, coastline and more place names.
OSM settlements are dropped: gathered building outlines own settlements.

Classification and its cache are the theatre build's own
(`build.pipeline.ingest_osm_pbf`); the cache lives beside the theatre
store. Batches stream into the store under a new source row, so memory
stays bounded at theatre scale; once all are in, the previous import's rows
and source go. A failed import removes its own rows and keeps the previous
one. Gathered rows are never touched. The store's other writer is the
gather process, so import while it is not running.
"""

import datetime
import sqlite3
from collections import Counter
from pathlib import Path

from build.pipeline import ingest_osm_pbf
from build.region import RegionDefinition
from store.models import Source, StoredFeature
from store.reader import load_only_region
from store.schema import check_schema_version
from store.theatre import register_store_projection
from store.writer import insert_features, insert_source

from .processing import theatre_store_path

KINDS = frozenset({"landcover", "water", "coastline", "named_place"})
SOURCE_NAME = "OpenStreetMap (Geofabrik .osm.pbf, imported)"


def import_osm(world_model_dir: Path, theatre: str, osm_pbf_path: Path) -> Counter[str]:
    """Import `osm_pbf_path` into `theatre`'s store, clipped to the store's
    region; the rows written by kind. The store must exist: the gatherer
    creates it from DCS's files (WM-M17). `ValueError` when it has no
    region or projection, `FileNotFoundError` when the file or the store is
    missing."""
    if not osm_pbf_path.is_file():
        raise FileNotFoundError(osm_pbf_path)
    store_path = theatre_store_path(world_model_dir, theatre)
    if not store_path.is_file():
        raise FileNotFoundError(f"{store_path} (run the gatherer once first)")
    imported_at = datetime.datetime.now(datetime.UTC).isoformat()
    counts: Counter[str] = Counter()

    store = sqlite3.connect(f"file:{store_path}?mode=rw", uri=True)
    try:
        check_schema_version(store)
        stored = load_only_region(store)
        if stored is None or not register_store_projection(store, theatre):
            raise ValueError(f"{store_path} has no region or projection")
        region = RegionDefinition(
            theatre=theatre,
            name=stored.name,
            centre_x=stored.centre_x,
            centre_z=stored.centre_z,
            half_extent_x_m=stored.half_extent_x_m,
            half_extent_z_m=stored.half_extent_z_m,
        )
        previous = _import_source_ids(store)
        source_id = insert_source(
            store,
            Source(
                name=SOURCE_NAME,
                fetched_at=imported_at,
                raw_path=str(osm_pbf_path),
                attribution="(c) OpenStreetMap contributors, ODbL",
                notes="Optional import (WM-M16): landcover, water, coastline, "
                "named places; see world-model/RUN.md.",
            ),
        )

        def _insert(features: list[StoredFeature]) -> None:
            kept = [f for f in features if f.kind in KINDS]
            insert_features(store, kept)
            counts.update(f.kind for f in kept)

        try:
            ingest_osm_pbf(
                region, osm_pbf_path, store_path, imported_at, source_id, _insert
            )
        except BaseException:
            store.rollback()
            _delete_sources(store, [source_id])
            raise
        _delete_sources(store, previous)
    finally:
        store.close()
    return counts


def _import_source_ids(store: sqlite3.Connection) -> list[int]:
    return [
        int(row[0])
        for row in store.execute("SELECT id FROM source WHERE name = ?", (SOURCE_NAME,))
    ]


def _delete_sources(store: sqlite3.Connection, source_ids: list[int]) -> None:
    """Delete the sources and their rows in one transaction."""
    for source_id in source_ids:
        store.execute(
            "DELETE FROM feature_bbox WHERE id IN "
            "(SELECT id FROM feature WHERE source_id = ?)",
            (source_id,),
        )
        store.execute("DELETE FROM feature WHERE source_id = ?", (source_id,))
        store.execute("DELETE FROM source WHERE id = ?", (source_id,))
    store.commit()
