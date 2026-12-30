"""Stores for any DCS terrain, and terrain files re-read when they change
(WM-M17).

An unregistered terrain is played by a theatre name absent from
`THEATRE_PROJECTIONS` whose files carry Syria's geometry: its fit must give
Syria's projection back."""

import json
import sqlite3
from collections.abc import Iterator
from pathlib import Path

import pytest
from fake_terrain import TerrainFilesMixin, count_kind
from test_gather import _FakeCollector as _GatherCollector
from test_gather import _gatherer
from test_gather_settlements import _FakeCollector as _TownsCollector
from test_gather_settlements import _gatherer as _towns_gatherer
from test_gather_settlements import _towns_text

import dcs_coords
from dcs_coords import has_projection, wgs84_to_dcs
from dcs_coords.projections import THEATRE_PROJECTIONS
from gather import airfields, towns
from gather.processing import theatre_store_path
from gather.runner import Gatherer, GatherSettings
from gather.theatre_store import REGION_PAD_M, create_theatre_store
from store.models import Source
from store.reader import load_only_region
from store.theatre import (
    PROJECTION_KEY,
    file_version,
    load_projection,
    register_store_projection,
)
from store.writer import insert_source

NEW = "Elsewhere"
_POINTS = [
    (32.5 + 0.9 * i, 35.8 + 1.1 * j + 0.07 * i) for i in range(4) for j in range(3)
]


@pytest.fixture(autouse=True)
def _empty_registry(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.setattr(dcs_coords, "_REGISTERED", {})
    dcs_coords._dcs_to_wgs84_transformer.cache_clear()
    dcs_coords._wgs84_to_dcs_transformer.cache_clear()
    yield
    dcs_coords._dcs_to_wgs84_transformer.cache_clear()
    dcs_coords._wgs84_to_dcs_transformer.cache_clear()


def _beacons_text(points: list[tuple[float, float]]) -> str:
    """A `beacons.lua` with a VOR at each point, positioned by Syria's own
    projection as DCS writes it (six decimals)."""
    blocks = []
    for k, (lat, lon) in enumerate(points):
        x, z = wgs84_to_dcs("Syria", lat, lon)
        blocks.append(
            "\t{\n"
            f"\t\tdisplay_name = _('VOR {k}');\n"
            f"\t\tbeaconId = 'world_{k}';\n"
            "\t\ttype = BEACON_TYPE_VOR;\n"
            f"\t\tcallsign = 'V{k:02d}';\n"
            "\t\tfrequency = 114000000.000000;\n"
            f"\t\tposition = {{ {x:.6f}, 100.000000, {z:.6f} }};\n"
            "\t\tdirection = 0.000000;\n"
            f"\t\tpositionGeo = {{ latitude = {lat:.6f}, longitude = {lon:.6f} }};\n"
            "\t\tsceneObjects = {};\n"
            "\t};"
        )
    return "beaconsTableFormat = 2\nbeacons = {\n" + "\n".join(blocks) + "\n}\n"


_TOWNS = _towns_text([("Qaryat", 34.6, 36.9), ("Farplace", 31.9, 39.4)])
_BEACONS = _beacons_text(_POINTS)


def test_an_unregistered_terrain_store_is_fitted_from_beacons(tmp_path: Path) -> None:
    assert NEW not in THEATRE_PROJECTIONS
    assert create_theatre_store(tmp_path, NEW, _TOWNS, _BEACONS)
    assert has_projection(NEW)
    store = sqlite3.connect(theatre_store_path(tmp_path, NEW))
    params = load_projection(store)
    region = load_only_region(store)
    store.close()
    syria = THEATRE_PROJECTIONS["Syria"]
    assert params is not None and params.confidence == "fitted"
    assert params.central_meridian == syria.central_meridian
    assert params.false_easting == pytest.approx(syria.false_easting, abs=1e-3)
    assert params.false_northing == pytest.approx(syria.false_northing, abs=1e-3)
    for lat, lon in [(34.6, 36.9), (31.9, 39.4), (36.0, 37.0)]:
        x, z = wgs84_to_dcs(NEW, lat, lon)
        sx, sz = wgs84_to_dcs("Syria", lat, lon)
        assert abs(x - sx) < 1.0 and abs(z - sz) < 1.0
    # The region spans every town and beacon plus the padding.
    assert region is not None and region.theatre == NEW
    for lat, lon in [*_POINTS, (31.9, 39.4)]:
        x, z = wgs84_to_dcs(NEW, lat, lon)
        assert abs(x - region.centre_x) <= region.half_extent_x_m - REGION_PAD_M + 1.0
        assert abs(z - region.centre_z) <= region.half_extent_z_m - REGION_PAD_M + 1.0


def test_the_stored_projection_registers_in_another_process(tmp_path: Path) -> None:
    create_theatre_store(tmp_path, NEW, _TOWNS, _BEACONS)
    dcs_coords._REGISTERED.clear()
    assert not has_projection(NEW)
    store = sqlite3.connect(theatre_store_path(tmp_path, NEW))
    assert register_store_projection(store, NEW)
    store.close()
    assert has_projection(NEW)


def test_a_registered_terrain_keeps_its_registry_projection(tmp_path: Path) -> None:
    assert create_theatre_store(tmp_path, "Syria", _TOWNS, None)
    store = sqlite3.connect(theatre_store_path(tmp_path, "Syria"))
    assert load_projection(store) is None
    region = load_only_region(store)
    store.close()
    assert region is not None and region.name == "syria-full"
    assert not create_theatre_store(tmp_path, "Syria", _TOWNS, _BEACONS)


@pytest.mark.parametrize(
    ("towns", "beacons"),
    [(_TOWNS, _beacons_text(_POINTS[:3])), (None, None), (_TOWNS, None)],
)
def test_no_store_without_a_fit_or_any_point(
    tmp_path: Path, towns: str | None, beacons: str | None
) -> None:
    with pytest.raises(ValueError):
        create_theatre_store(tmp_path, NEW, towns, beacons)
    assert not theatre_store_path(tmp_path, NEW).exists()
    assert not has_projection(NEW)


def test_a_malformed_stored_projection_is_refused(tmp_path: Path) -> None:
    create_theatre_store(tmp_path, NEW, _TOWNS, _BEACONS)
    dcs_coords._REGISTERED.clear()
    store = sqlite3.connect(theatre_store_path(tmp_path, NEW))
    store.execute(
        "UPDATE meta SET value = ? WHERE key = ?",
        (json.dumps({"central_meridian": "39"}), PROJECTION_KEY),
    )
    with pytest.raises(ValueError):
        register_store_projection(store, NEW)
    store.close()
    assert not has_projection(NEW)


# --- the loop ------------------------------------------------------------------------


def _serving(collector: TerrainFilesMixin) -> TerrainFilesMixin:
    collector.towns_lua = lambda theatre: _TOWNS  # type: ignore[attr-defined]
    collector.beacons_lua = lambda theatre: _BEACONS  # type: ignore[attr-defined]
    return collector


def test_the_loop_gathers_on_an_unregistered_terrain(tmp_path: Path) -> None:
    collector = _serving(_GatherCollector(theatre=NEW))
    gatherer = _gatherer(tmp_path, collector, store=False)  # type: ignore[arg-type]
    gatherer.step()
    gatherer.close()
    assert theatre_store_path(tmp_path, NEW).exists()
    assert len(collector.requests) == 1  # type: ignore[attr-defined]


def test_every_installed_terrain_gets_a_store_before_any_mission(
    tmp_path: Path,
) -> None:
    collector = _serving(_GatherCollector(theatre=None))
    collector.installed = [NEW, "Syria", "../x"]  # type: ignore[attr-defined]
    gatherer = _gatherer(tmp_path, collector, store=False)  # type: ignore[arg-type]
    assert gatherer.step() is None
    gatherer.close()
    assert sorted(p.name for p in tmp_path.iterdir()) == [
        "elsewhere-full.sqlite",
        "syria-full.sqlite",
    ]


def test_towns_are_read_again_only_when_changed(tmp_path: Path) -> None:
    collector = _TownsCollector(towns=_towns_text([("Qaryat", 34.6, 36.9)]))
    gatherer, _clock = _towns_gatherer(tmp_path, collector)
    path = theatre_store_path(tmp_path, "Syria")
    gatherer.step()
    gatherer.step()
    assert collector.towns_asked == 1
    assert count_kind(path, "named_place") == 1

    collector.sequence = 2  # type: ignore[attr-defined]
    gatherer.step()
    assert collector.towns_asked == 2  # asked, answered unchanged: not stored
    assert count_kind(path, "named_place") == 1

    # A DCS update: new version, another entry count.
    collector.sequence = 3  # type: ignore[attr-defined]
    collector.file_version = "v2"  # type: ignore[attr-defined]
    collector.towns_text = _towns_text([("Qaryat", 34.6, 36.9), ("Hama", 35.1, 36.75)])
    gatherer.step()
    gatherer.close()
    assert count_kind(path, "named_place") == 2
    store = sqlite3.connect(path)
    assert file_version(store, "towns.lua") == "v2"
    store.close()


def test_a_failed_terrain_is_tried_again_at_the_next_mission(tmp_path: Path) -> None:
    collector = _GatherCollector(theatre=NEW)
    gatherer = Gatherer(
        collector,  # type: ignore[arg-type]
        tmp_path,
        GatherSettings(scenery=False, roads=False, airfields=False),
    )
    assert gatherer.step() is None
    _serving(collector)
    assert gatherer.step() is None  # same mission: not tried again
    collector.sequence = 2  # type: ignore[attr-defined]
    gatherer.step()
    gatherer.close()
    assert theatre_store_path(tmp_path, NEW).exists()


@pytest.mark.parametrize(
    ("folder", "mission"), [("ELSEWHERE", NEW), ("Syria", "syria")]
)
def test_a_terrain_spelled_in_another_case_is_one_terrain(
    tmp_path: Path, folder: str, mission: str
) -> None:
    """The store made from the folder name serves a mission spelling the
    terrain in another case, fitted or registered (the registry ignores
    case); its region keeps the folder's spelling."""
    collector = _serving(_GatherCollector(theatre=None))
    collector.installed = [folder]  # type: ignore[attr-defined]
    gatherer = Gatherer(
        collector,  # type: ignore[arg-type]
        tmp_path,
        GatherSettings(scenery=False, roads=False, airfields=False),
    )
    gatherer.step()
    collector.theatre_name = mission  # type: ignore[attr-defined]
    gatherer.step()
    gatherer.close()
    assert len(collector.requests) == 1  # type: ignore[attr-defined]
    store = sqlite3.connect(theatre_store_path(tmp_path, mission))
    assert load_only_region(store).theatre == folder  # type: ignore[union-attr]
    store.close()
    assert has_projection(mission)


def test_terrain_files_are_checked_without_ownship_or_their_gathering(
    tmp_path: Path,
) -> None:
    collector = _serving(_GatherCollector(theatre=NEW))
    collector.position = None  # type: ignore[attr-defined]
    gatherer = Gatherer(
        collector,  # type: ignore[arg-type]
        tmp_path,
        GatherSettings(scenery=False, roads=False, airfields=False),
    )
    assert gatherer.step() is None
    gatherer.close()
    path = theatre_store_path(tmp_path, NEW)
    store = sqlite3.connect(path)
    assert file_version(store, "towns.lua") == "v1"
    assert file_version(store, "beacons.lua") == "v1"
    store.close()
    assert count_kind(path, "named_place") == 2
    assert count_kind(path, "navaid") == len(_POINTS)


def _relabel(path: Path, source_name: str, legacy: str) -> None:
    """Make the rows `source_name` wrote look like the deprecated build's."""
    store = sqlite3.connect(path)
    store.execute("UPDATE source SET name = ? WHERE name = ?", (legacy, source_name))
    store.commit()
    store.close()


def test_a_refresh_replaces_the_full_builds_rows_and_keeps_others(
    tmp_path: Path,
) -> None:
    assert create_theatre_store(tmp_path, NEW, _TOWNS, _BEACONS)
    path = theatre_store_path(tmp_path, NEW)
    assert towns.store_towns(path, NEW, _TOWNS) == 2
    assert airfields.store_navaids(path, NEW, _BEACONS) == len(_POINTS)
    _relabel(path, towns.SOURCE_NAME, towns.LEGACY_SOURCE_NAME)
    _relabel(path, airfields.BEACONS_SOURCE_NAME, airfields.LEGACY_BEACONS_SOURCE_NAME)
    store = sqlite3.connect(path)
    other = insert_source(store, Source("OpenStreetMap", "", "", "", ""))
    store.execute(
        "UPDATE feature SET source_id = ? WHERE id = "
        "(SELECT MIN(id) FROM feature WHERE kind = 'named_place')",
        (other,),
    )
    # The full build's beacons source also held airfields: they stay.
    store.execute(
        "UPDATE feature SET kind = 'airfield' WHERE id = "
        "(SELECT MIN(id) FROM feature WHERE kind = 'navaid')"
    )
    store.commit()
    store.close()

    towns.store_towns(path, NEW, _towns_text([("Qaryat", 34.6, 36.9)]))
    airfields.store_navaids(path, NEW, _beacons_text(_POINTS[:9]))
    assert count_kind(path, "named_place") == 1 + 1
    assert count_kind(path, "navaid") == 9
    assert count_kind(path, "airfield") == 1


def test_an_existing_probe_store_serves_its_terrain_in_another_case(
    tmp_path: Path,
) -> None:
    """A probe store gathered as "Syria" reopens for a mission's "syria":
    terrain files are refreshed and gathering goes on."""
    first = _serving(_GatherCollector(theatre="Syria"))
    gatherer = _gatherer(tmp_path, first, store=False)  # type: ignore[arg-type]
    gatherer.step()
    gatherer.close()
    second = _serving(_GatherCollector(theatre="syria"))
    gatherer = _gatherer(tmp_path, second, store=False)  # type: ignore[arg-type]
    gatherer.step()
    gatherer.close()
    assert len(second.requests) == 1  # type: ignore[attr-defined]
    store = sqlite3.connect(theatre_store_path(tmp_path, "Syria"))
    assert file_version(store, "towns.lua") == "v1"
    store.close()
