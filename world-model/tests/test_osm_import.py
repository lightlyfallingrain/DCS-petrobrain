"""WM-M16: a gathered-only theatre store, and the optional OSM import into it."""

import sqlite3
from collections import Counter
from pathlib import Path
from typing import Any

import osmium
import osmium.osm.mutable as osmium_mutable
import pytest
from fake_terrain import count_kind, make_theatre_store
from test_gather_settlements import _towns_text

from gather import osm_import
from gather.osm_import import SOURCE_NAME, import_osm
from gather.processing import theatre_store_path
from gather.towns import store_towns
from osm_cache.paths import osm_cache_store_path
from query.describe import describe_position
from query.search import find_place_by_name
from store.models import Source, StoredFeature
from store.writer import insert_features, insert_source

THEATRE = "Syria"
ALEPPO = (36.2195, 37.1421)
_COMMON = {
    "version": 1,
    "visible": True,
    "changeset": 1,
    "timestamp": "2020-01-01T00:00:00Z",
    "uid": 1,
}


def _square(
    writer: osmium.SimpleWriter,
    first_id: int,
    lon: float,
    lat: float,
    half_deg: float,
    tags: dict[str, str],
) -> None:
    """A closed way, an area to the classifier."""
    corners = [
        (lon - half_deg, lat - half_deg),
        (lon + half_deg, lat - half_deg),
        (lon + half_deg, lat + half_deg),
        (lon - half_deg, lat + half_deg),
    ]
    ids = [first_id + k for k in range(4)]
    for node_id, location in zip(ids, corners, strict=True):
        writer.add_node(
            osmium_mutable.Node(id=node_id, location=location, tags={}, **_COMMON)
        )
    writer.add_way(
        osmium_mutable.Way(id=first_id, nodes=[*ids, ids[0]], tags=tags, **_COMMON)
    )


def _write_pbf(path: Path, place_name: str) -> None:
    """Near Aleppo: a named town node, a river, a forest and a residential
    area (an OSM settlement, which the import drops)."""
    path.unlink(missing_ok=True)
    lat, lon = ALEPPO
    writer = osmium.SimpleWriter(str(path))
    try:
        writer.add_node(
            osmium_mutable.Node(
                id=1,
                location=(lon, lat),
                tags={"place": "town", "name": place_name},
                **_COMMON,
            )
        )
        writer.add_node(
            osmium_mutable.Node(id=2, location=(lon, lat - 0.01), tags={}, **_COMMON)
        )
        writer.add_node(
            osmium_mutable.Node(
                id=3, location=(lon + 0.01, lat - 0.01), tags={}, **_COMMON
            )
        )
        writer.add_way(
            osmium_mutable.Way(
                id=2, nodes=[2, 3], tags={"waterway": "river"}, **_COMMON
            )
        )
        _square(writer, 100, lon + 0.02, lat, 0.003, {"landuse": "forest"})
        _square(writer, 200, lon - 0.02, lat, 0.003, {"landuse": "residential"})
    finally:
        writer.close()


def _kinds_by_source(path: Path) -> Counter[tuple[str, str]]:
    store = sqlite3.connect(path)
    try:
        return Counter(
            store.execute(
                "SELECT source.name, feature.kind FROM feature "
                "JOIN source ON feature.source_id = source.id"
            ).fetchall()
        )
    finally:
        store.close()


def _add_gathered_row(path: Path) -> None:
    store = sqlite3.connect(path)
    try:
        source_id = insert_source(
            store, Source("in-flight gather (test)", "2026-12-29", "", "", "")
        )
        insert_features(
            store,
            [
                StoredFeature(
                    kind="road",
                    geom_type="LineString",
                    geometry=[(0.0, 0.0), (100.0, 0.0)],
                    name=None,
                    subtype=None,
                    tags={},
                    source_id=source_id,
                    source_ref="test",
                    provenance={},
                    confidence={},
                    position_uncertainty_m=None,
                )
            ],
        )
    finally:
        store.close()


def test_a_fresh_store_answers_without_gathered_data(tmp_path: Path) -> None:
    assert make_theatre_store(tmp_path, THEATRE)
    store = sqlite3.connect(theatre_store_path(tmp_path, THEATRE))
    try:
        description = describe_position(store, THEATRE, 0.0, 0.0)
        assert description.elevation.dcs_m is None
        assert find_place_by_name(store, "aleppo") == []
    finally:
        store.close()


def test_import_writes_four_kinds_keeps_gathered_rows_and_replaces(
    tmp_path: Path,
) -> None:
    pbf = tmp_path / "theatre.osm.pbf"
    _write_pbf(pbf, "FirstName")
    make_theatre_store(tmp_path, THEATRE)
    path = theatre_store_path(tmp_path, THEATRE)
    _add_gathered_row(path)

    counts = import_osm(tmp_path, THEATRE, pbf)

    assert counts == Counter({"named_place": 1, "water": 1, "landcover": 1})
    assert osm_cache_store_path(path).exists()
    expected = Counter(
        {
            (SOURCE_NAME, "named_place"): 1,
            (SOURCE_NAME, "water"): 1,
            (SOURCE_NAME, "landcover"): 1,
            ("in-flight gather (test)", "road"): 1,
        }
    )
    assert _kinds_by_source(path) == expected

    _write_pbf(pbf, "SecondName")
    import_osm(tmp_path, THEATRE, pbf)

    assert _kinds_by_source(path) == expected
    store = sqlite3.connect(path)
    try:
        assert [m.name for m in find_place_by_name(store, "secondname")] == [
            "SecondName"
        ]
        assert find_place_by_name(store, "firstname") == []
        sources = store.execute(
            "SELECT COUNT(*) FROM source WHERE name = ?", (SOURCE_NAME,)
        ).fetchone()
        assert sources == (1,)
    finally:
        store.close()


def test_a_failed_import_keeps_the_previous_one(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    make_theatre_store(tmp_path, THEATRE)
    pbf = tmp_path / "theatre.osm.pbf"
    _write_pbf(pbf, "FirstName")
    import_osm(tmp_path, THEATRE, pbf)
    path = theatre_store_path(tmp_path, THEATRE)
    before = _kinds_by_source(path)
    real_ingest = osm_import.ingest_osm_pbf

    def _fails_after_its_rows(*args: Any) -> None:
        real_ingest(*args)
        raise RuntimeError("interrupted")

    _write_pbf(pbf, "SecondName")
    monkeypatch.setattr(osm_import, "ingest_osm_pbf", _fails_after_its_rows)
    with pytest.raises(RuntimeError):
        import_osm(tmp_path, THEATRE, pbf)

    assert _kinds_by_source(path) == before
    store = sqlite3.connect(path)
    try:
        assert [m.name for m in find_place_by_name(store, "firstname")] == ["FirstName"]
        assert store.execute(
            "SELECT COUNT(*) FROM source WHERE name = ?", (SOURCE_NAME,)
        ).fetchone() == (1,)
        assert store.execute("SELECT COUNT(*) FROM feature_bbox").fetchone() == (
            store.execute("SELECT COUNT(*) FROM feature").fetchone()
        )
    finally:
        store.close()


def test_import_needs_the_gathered_store_and_its_file(tmp_path: Path) -> None:
    """The gatherer creates stores from DCS's files (WM-M17); the import
    does not."""
    pbf = tmp_path / "theatre.osm.pbf"
    _write_pbf(pbf, "Somewhere")
    with pytest.raises(FileNotFoundError):
        import_osm(tmp_path, THEATRE, pbf)
    assert not theatre_store_path(tmp_path, THEATRE).exists()
    make_theatre_store(tmp_path, THEATRE)
    with pytest.raises(FileNotFoundError):
        import_osm(tmp_path, THEATRE, tmp_path / "missing.osm.pbf")


def test_osm_names_do_not_stop_towns_lua_names(tmp_path: Path) -> None:
    make_theatre_store(tmp_path, THEATRE)
    pbf = tmp_path / "theatre.osm.pbf"
    _write_pbf(pbf, "Somewhere")
    import_osm(tmp_path, THEATRE, pbf)
    path = theatre_store_path(tmp_path, THEATRE)
    osm_names = count_kind(path, "named_place")
    assert store_towns(path, THEATRE, _towns_text([("Aleppo", *ALEPPO)])) == 1
    assert count_kind(path, "named_place") == osm_names + 1
