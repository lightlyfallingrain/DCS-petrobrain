"""Settlements from gathered buildings (WM-M14, `plans/wm-m14/plan.md`):
scenery cell targets and boxes, scenery ingest, building words,
clusters and outlines, naming, the settlement pass into the theatre store,
`towns.lua` from the collector, and the loop against a fake collector."""

import sqlite3
from pathlib import Path

import numpy as np
import pytest

from dcs_coords import dcs_to_wgs84, wgs84_to_dcs
from dcs_coords.arrays import in_snail_cell_array
from dcs_coords.snail import canonical_snail_ref, dcs_to_snail, snail_cell_utm
from gather import scenery
from gather.client import GatherAnswer, Ownship, SceneryAnswer
from gather.ingest import IngestOutcome, ingest_cell
from gather.lattice import Run, cell_runs, run_points
from gather.planner import PlannerSettings, leaf_parts
from gather.processing import ensure_theatre_store, theatre_store_path
from gather.runner import Gatherer, GatherSettings, theatre_probe_path
from gather.settlements import (
    Outline,
    SettlementProcessor,
    SettlementSettings,
    Town,
    clusters,
    is_building,
    name_outlines,
    outline_rings,
)
from gather.towns import has_named_places, store_towns
from geometry import point_in_polygon
from probe_store.reader import queried_cells
from probe_store.writer import open_probe_store
from query.describe import describe_position
from query.search import find_place_by_name
from store.schema import SCHEMA_VERSION as BASE_SCHEMA_VERSION

THEATRE = "Syria"
X0, Z0 = wgs84_to_dcs(THEATRE, 34.6, 36.9)
SETTINGS = PlannerSettings(radius_m=8_000.0)


def _leaf(x: float, z: float, depth: int = 4) -> str:
    return canonical_snail_ref(dcs_to_snail(THEATRE, x, z, depth))


def _probe(tmp_path: Path) -> sqlite3.Connection:
    ensure_theatre_store(tmp_path, THEATRE)
    return open_probe_store(
        theatre_probe_path(tmp_path, THEATRE), THEATRE, BASE_SCHEMA_VERSION
    )


def _heights(
    conn: sqlite3.Connection, ref: str, surface: int = 1, slope: float = 0.0
) -> list[tuple[int, int]]:
    runs = cell_runs(THEATRE, ref)
    points = run_points(runs)
    ix0 = min(ix for ix, _iz in points)
    ingest_cell(
        conn,
        ref,
        runs,
        [100.0 + slope * (ix - ix0) for ix, _iz in points],
        [surface] * len(points),
        None,
    )
    return points


# --- scenery cells ------------------------------------------------------------


def test_a_leaf_is_asked_whole_then_in_parts_once_split() -> None:
    leaf = _leaf(X0, Z0)
    assert scenery.scenery_target(leaf, set(), set()) == leaf
    first = leaf_parts(leaf)[0]
    assert scenery.scenery_target(leaf, set(), {leaf}) == first
    # A stored part means the leaf is in parts, also in a later session.
    assert scenery.scenery_target(leaf, {first}, set()) == leaf_parts(leaf)[1]
    deep = leaf_parts(first)[0]
    assert scenery.scenery_target(leaf, set(), {leaf, first}) == deep
    assert (
        scenery.scenery_target(leaf, set(leaf_parts(first)), {leaf})
        == (leaf_parts(leaf)[1])
    )
    # The floor is asked as itself, never split further.
    floor = leaf_parts(deep)[0]
    assert scenery.scenery_target(floor, set(), {floor}) == floor


def test_a_leaf_is_done_when_all_its_parts_are() -> None:
    leaf = _leaf(X0, Z0)
    parts = set(leaf_parts(leaf))
    assert leaf in scenery.scenery_done(parts, 4)
    first = leaf_parts(leaf)[0]
    deep_only = (parts - {first}) | set(leaf_parts(first))
    assert leaf in scenery.scenery_done(deep_only, 4)
    assert leaf not in scenery.scenery_done(parts - {first}, 4)
    assert scenery.scenery_target(leaf, scenery.scenery_done(parts, 4), set()) is None


def test_box_waits_for_heights_and_skips_water(tmp_path: Path) -> None:
    conn = _probe(tmp_path)
    leaf = _leaf(X0, Z0)
    assert scenery.cell_box(conn, THEATRE, leaf) == scenery.CellState.WAIT
    _heights(conn, leaf, surface=3)
    assert scenery.cell_box(conn, THEATRE, leaf) == scenery.CellState.WATER


def test_box_spans_the_cells_heights_in_steep_ground(tmp_path: Path) -> None:
    conn = _probe(tmp_path)
    leaf = _leaf(X0, Z0)
    points = _heights(conn, leaf, slope=20.0)  # 200 m per 1 km
    box = scenery.cell_box(conn, THEATRE, leaf)
    assert isinstance(box, scenery.Box)
    ix0 = min(ix for ix, _iz in points)
    heights = [100.0 + 20.0 * (ix - ix0) for ix, _iz in points]
    assert box.y0 < min(heights) and box.y1 > max(heights)
    assert box.y1 - box.y0 < max(heights) - min(heights) + 50


@pytest.mark.parametrize("depth", [4, 5, 6])
@pytest.mark.parametrize(
    ("dx", "dz"), [(0.0, 0.0), (37_000.0, -81_000.0), (-123_456.0, 54_321.0)]
)
def test_box_holds_the_whole_cell(
    tmp_path: Path, depth: int, dx: float, dz: float
) -> None:
    """Review F6: every point of the cell lies in its box, corners included."""
    conn = _probe(tmp_path)
    ref = _leaf(X0 + dx, Z0 + dz, depth)
    _heights(conn, ref)
    box = scenery.cell_box(conn, THEATRE, ref)
    assert isinstance(box, scenery.Box)
    xs = np.arange(box.x0 - 300.0, box.x1 + 300.0, 5.0)
    zs = np.arange(box.z0 - 300.0, box.z1 + 300.0, 5.0)
    gx, gz = (a.ravel() for a in np.meshgrid(xs, zs, indexing="ij"))
    inside = in_snail_cell_array(THEATRE, snail_cell_utm(ref), gx, gz)
    assert inside.any()
    px, pz = gx[inside], gz[inside]
    assert px.min() >= box.x0 and px.max() <= box.x1
    assert pz.min() >= box.z0 and pz.max() <= box.z1
    # Tight: the box is the cell plus little slack.
    size = 100_000 / 3**depth
    assert box.x1 - box.x0 < size * 1.1 + 20 and box.z1 - box.z0 < size * 1.1 + 20


def test_scenery_ingest_keeps_only_the_cells_objects(tmp_path: Path) -> None:
    conn = _probe(tmp_path)
    leaf = _leaf(X0, Z0)
    cx, cz = (round(v) for v in (X0, Z0))
    ix, iz = run_points(cell_runs(THEATRE, leaf))[0]
    inside = (ix * 100, iz * 100, "HOUSE_1")
    far = (cx + 5000, cz + 5000, "HOUSE_2")
    assert scenery.ingest_scenery(conn, THEATRE, leaf, [inside, far], None) == 1
    assert scenery.ingest_scenery(conn, THEATRE, leaf, [inside, far], None) == 1
    rows = conn.execute(
        "SELECT subtype, source_ref FROM feature WHERE kind = 'scenery'"
    ).fetchall()
    assert rows == [("HOUSE_1", leaf)]
    assert queried_cells(conn, scenery.KIND) == {leaf}


# --- buildings, clusters, outlines, names ---------------------------------------


@pytest.mark.parametrize(
    ("name", "building"),
    [
        ("SYRIA_CITY_HOUSE_05", True),
        ("HOUSE_VILLAGE_11", True),
        ("SYRIA_BLOCK_BUILDING_06", True),
        ("BENGAL_COMERCIAL_BUILDING_03", True),
        ("BAGRAM_INDUSTRIAL_01", True),
        ("AIRBASE_WAREHOUSE_01", True),
        ("TRASH_CAN", False),
        ("TRAFFIC_LIGHT_EU_01", False),
        ("WOODEN_SUPPORT", False),
        ("GREENHOUSE1_OPEN", False),
        ("CAR_BRIDGE_4LINE", False),
        ("", False),
        (None, False),
    ],
)
def test_building_words(name: str | None, building: bool) -> None:
    assert is_building(name) is building


def _village(
    cx: float, cz: float, n: int = 5, spacing: float = 40.0
) -> list[tuple[float, float]]:
    return [(cx + spacing * (k % 3), cz + spacing * (k // 3)) for k in range(n)]


def test_villages_apart_are_separate_clusters() -> None:
    points = np.array(_village(0.0, 0.0) + _village(1000.0, 0.0) + [(5000.0, 0.0)])
    groups = sorted(sorted(int(i) for i in g) for g in clusters(points, 150.0))
    assert groups == [[0, 1, 2, 3, 4], [5, 6, 7, 8, 9], [10]]


def test_outline_holds_its_buildings_with_a_margin() -> None:
    settings = SettlementSettings()
    # An L-shaped village along two streets, 60 m between houses.
    houses = [(60.0 * k, 0.0) for k in range(10)] + [
        (0.0, 60.0 * k) for k in range(1, 10)
    ]
    rings = outline_rings(np.array(houses), settings)
    assert len(rings) == 1
    ring = rings[0]
    for house in houses:
        assert point_in_polygon(house, ring)
    # Not the hull: the corner opposite the streets stays outside.
    assert not point_in_polygon((400.0, 400.0), ring)
    assert not point_in_polygon((-settings.margin_m - 60.0, 0.0), ring)


def _outline(ring_centre: tuple[float, float], half: float = 300.0) -> Outline:
    cx, cz = ring_centre
    ring = [
        (cx - half, cz - half),
        (cx + half, cz - half),
        (cx + half, cz + half),
        (cx - half, cz + half),
        (cx - half, cz - half),
    ]
    return Outline(ring, (2 * half) ** 2, 10, ring_centre, False)


def test_names_inside_nearest_and_one_place_per_outline() -> None:
    city, village, far = (
        _outline((0.0, 0.0)),
        _outline((3000.0, 0.0)),
        _outline((9000.0, 0.0)),
    )
    towns = [
        Town("Old Quarter", 250.0, 250.0),
        Town("Centre", 20.0, 0.0),
        Town("Hamlet", 3000.0, 700.0),  # 400 m outside the village
        Town("Nowhere", 9000.0, 2000.0),  # 1.7 km outside
    ]
    assert name_outlines([city, village, far], towns, 500.0) == [
        "Centre",
        "Hamlet",
        None,
    ]


# --- the settlement pass ----------------------------------------------------------


def _store_village(
    conn: sqlite3.Connection,
    leaf: str,
    extra_type: str = "TRASH_CAN",
    at_edge: bool = False,
) -> list[tuple[float, float]]:
    points = run_points(cell_runs(THEATRE, leaf))
    if at_edge:
        ix, iz = points[len(points) // 2]  # a run's first point: the cell's edge
    else:
        ix = sum(p[0] for p in points) / len(points)
        iz = sum(p[1] for p in points) / len(points)
    houses = _village(ix * 100.0, iz * 100.0, n=8)
    objects = [(round(x), round(z), "VILLAGE_HOUSE_02") for x, z in houses]
    objects.append((round(houses[0][0]) + 5, round(houses[0][1]), extra_type))
    scenery.ingest_scenery(conn, THEATRE, leaf, objects, None)
    return houses


def test_pass_stores_a_named_outline_body_layer_can_read(tmp_path: Path) -> None:
    conn = _probe(tmp_path)
    leaf = _leaf(X0, Z0)
    houses = _store_village(conn, leaf)
    lat, lon = dcs_to_wgs84(THEATRE, *houses[4])
    store_path = theatre_store_path(tmp_path, THEATRE)
    store_towns(store_path, THEATRE, _towns_text([("Qaryat", lat, lon)]))
    processor = SettlementProcessor(THEATRE, conn, tmp_path, SettlementSettings(), 4)
    processor.process()
    base = sqlite3.connect(f"file:{store_path}?mode=ro", uri=True)
    inside = describe_position(base, THEATRE, *houses[4]).inside_settlement
    assert inside is not None and inside.name == "Qaryat"
    assert inside.subtype == "built_up" and inside.area_m2 is not None
    row = base.execute(
        "SELECT tags_json FROM feature WHERE kind = 'settlement'"
    ).fetchone()
    # The village and 150 m around it lie in the one gathered leaf.
    assert '"provisional": false' in row[0]
    assert '"building_count": 8' in row[0]
    near = describe_position(base, THEATRE, houses[4][0] + 600.0, houses[4][1])
    assert near.nearest_settlement is not None
    assert near.nearest_settlement.name == "Qaryat"
    # The outline, not the place point inside it.
    assert near.nearest_settlement.subtype == "built_up"
    assert [m.name for m in find_place_by_name(base, "qaryat")].count("Qaryat") == 2
    base.close()


def test_pass_marks_an_outline_final_once_its_surroundings_are_in(
    tmp_path: Path,
) -> None:
    conn = _probe(tmp_path)
    leaf = _leaf(X0, Z0)
    houses = _store_village(conn, leaf, at_edge=True)
    processor = SettlementProcessor(THEATRE, conn, tmp_path, SettlementSettings(), 4)
    processor.process()
    base = sqlite3.connect(theatre_store_path(tmp_path, THEATRE))
    (tags,) = base.execute(
        "SELECT tags_json FROM feature WHERE kind = 'settlement'"
    ).fetchone()
    # A neighbouring leaf is not gathered yet: provisional (decision D2).
    assert '"provisional": true' in tags
    for dx in (-900.0, 0.0, 900.0):
        for dz in (-900.0, 0.0, 900.0):
            other = _leaf(houses[0][0] + dx, houses[0][1] + dz)
            if other != leaf:
                scenery.mark_scenery_void(conn, other)
    processor.process()
    (tags,) = base.execute(
        "SELECT tags_json FROM feature WHERE kind = 'settlement'"
    ).fetchone()
    assert '"provisional": false' in tags


def test_pass_replaces_its_rows_and_ignores_clutter_and_few_houses(
    tmp_path: Path,
) -> None:
    conn = _probe(tmp_path)
    leaf = _leaf(X0, Z0)
    _store_village(conn, leaf)
    processor = SettlementProcessor(THEATRE, conn, tmp_path, SettlementSettings(), 4)
    processor.process()
    processor.process()
    base = sqlite3.connect(theatre_store_path(tmp_path, THEATRE))
    assert base.execute(
        "SELECT COUNT(*) FROM feature WHERE kind = 'settlement'"
    ).fetchone() == (1,)
    # Four houses and a field of trash cans make no settlement.
    other = _leaf(X0 + 6000.0, Z0)
    ix, iz = run_points(cell_runs(THEATRE, other))[40]
    objects = [(ix * 100 + 30 * k, iz * 100, "HOUSE_1") for k in range(4)]
    objects += [(ix * 100 + 10 * k, iz * 100 + 50, "TRASH_CAN") for k in range(30)]
    scenery.ingest_scenery(conn, THEATRE, other, objects, None)
    processor.process()
    assert base.execute(
        "SELECT COUNT(*) FROM feature WHERE kind = 'settlement'"
    ).fetchone() == (1,)


# --- towns.lua ------------------------------------------------------------------------


def _towns_text(named: list[tuple[str, float, float]]) -> str:
    """A Syria-sized `towns.lua` (the parser checks the count), `named`
    first, the rest far in the south-east."""
    lines = ["towns = {"]
    entries = list(named) + [
        (f"Filler {k}", 32.0 + k * 0.001, 38.0) for k in range(1182 - len(named))
    ]
    for name, lat, lon in entries:
        lines.append(
            f'["{name}"] = {{ latitude = {lat:.6f}, longitude = {lon:.6f}, '
            f'display_name = _("{name}")}},'
        )
    lines.append("}")
    return "\n".join(lines) + "\n"


def test_towns_are_stored_once_as_named_places(tmp_path: Path) -> None:
    ensure_theatre_store(tmp_path, THEATRE)
    path = theatre_store_path(tmp_path, THEATRE)
    assert not has_named_places(path)
    count = store_towns(path, THEATRE, _towns_text([("Aleppo", 36.2195, 37.1421)]))
    assert count > 1
    assert has_named_places(path)
    assert (
        store_towns(path, THEATRE, _towns_text([("Aleppo", 36.2195, 37.1421)])) == count
    )
    base = sqlite3.connect(path)
    assert [m.name for m in find_place_by_name(base, "aleppo")] == ["Aleppo"]


def test_a_place_without_an_outline_is_the_nearest_settlement(
    tmp_path: Path,
) -> None:
    ensure_theatre_store(tmp_path, THEATRE)
    path = theatre_store_path(tmp_path, THEATRE)
    store_towns(path, THEATRE, _towns_text([("Aleppo", 36.2195, 37.1421)]))
    base = sqlite3.connect(path)
    ax, az = wgs84_to_dcs(THEATRE, 36.2195, 37.1421)
    near = describe_position(base, THEATRE, ax + 2000.0, az).nearest_settlement
    assert near is not None and near.name == "Aleppo"
    assert near.subtype is None and near.area_m2 is None
    assert near.distance_m == pytest.approx(2000.0)
    assert describe_position(base, THEATRE, ax, az).inside_settlement is None


def test_a_foreign_towns_file_is_refused(tmp_path: Path) -> None:
    ensure_theatre_store(tmp_path, THEATRE)
    path = theatre_store_path(tmp_path, THEATRE)
    with pytest.raises(ValueError):
        store_towns(path, THEATRE, "towns = {\n}\n")
    assert not has_named_places(path)


# --- the loop ------------------------------------------------------------------------


class _FakeCollector:
    """Heights on a gentle slope; scenery: one house every 40 m around a
    fixed centre, answered as the Hook would, truncated over `cap`."""

    def __init__(self, cap: int = 500, towns: str | None = None) -> None:
        self.position = Ownship(X0, Z0, 0.0)
        self.cap = cap
        self.towns_text = towns
        self.towns_asked = 0
        self.dcs_theatre: str | None = THEATRE
        self.fail_search = False
        self.gathers: list[list[Run]] = []
        self.boxes: list[tuple[int, int, int, int, int, int]] = []
        self._gather: GatherAnswer | None = None
        self._scenery: SceneryAnswer | None = None
        houses = []
        for i in range(-12, 13):
            for j in range(-12, 13):
                houses.append((round(X0) + 40 * i, round(Z0) + 40 * j, "HOUSE_1"))
        self.houses = houses

    def theatre(self) -> str | None:
        return THEATRE

    def ownship(self) -> Ownship | None:
        return self.position

    def send_gather(self, seq: int, runs: list[Run]) -> None:
        self.gathers.append(runs)
        points = run_points(runs)
        self._gather = GatherAnswer(
            seq,
            self.dcs_theatre,
            [50.0 + ix * 0.01 for ix, _ in points],
            [1] * len(points),
            1.0,
        )

    def latest_gather(self) -> GatherAnswer | None:
        return self._gather

    def send_scenery(
        self, seq: int, x0: int, y0: int, z0: int, x1: int, y1: int, z1: int
    ) -> None:
        self.boxes.append((x0, y0, z0, x1, y1, z1))
        if self.fail_search:
            self._scenery = SceneryAnswer(seq, self.dcs_theatre, "failed", [], 1.0)
            return
        found = [h for h in self.houses if x0 <= h[0] <= x1 and z0 <= h[1] <= z1]
        status = "truncated" if len(found) > self.cap else "complete"
        self._scenery = SceneryAnswer(
            seq, self.dcs_theatre, status, found[: self.cap], 2.0
        )

    def latest_scenery(self) -> SceneryAnswer | None:
        return self._scenery

    def towns_lua(self, theatre: str) -> str | None:
        self.towns_asked += 1
        return self.towns_text


class _Clock:
    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.now += seconds


def _gatherer(tmp_path: Path, collector: _FakeCollector) -> tuple[Gatherer, _Clock]:
    clock = _Clock()
    gatherer = Gatherer(
        collector,  # type: ignore[arg-type]
        tmp_path,
        GatherSettings(planner=SETTINGS, roads=False, airfields=False),
        clock=clock,
        sleep=clock.sleep,
    )
    return gatherer, clock


def _scenery_cells(tmp_path: Path) -> set[str]:
    conn = open_probe_store(
        theatre_probe_path(tmp_path, THEATRE), THEATRE, BASE_SCHEMA_VERSION
    )
    try:
        return queried_cells(conn, scenery.KIND)
    finally:
        conn.close()


def test_loop_takes_turns_and_searches_a_leaf_once_its_heights_are_in(
    tmp_path: Path,
) -> None:
    collector = _FakeCollector()
    gatherer, _clock = _gatherer(tmp_path, collector)
    assert gatherer.step() is IngestOutcome.STORED  # heights of the own leaf
    assert collector.boxes == []
    assert gatherer.step() is IngestOutcome.STORED  # its scenery
    assert len(collector.boxes) == 1 and len(collector.gathers) == 1
    gatherer.step()
    assert len(collector.gathers) == 2
    gatherer.close()
    assert _scenery_cells(tmp_path) == {_leaf(X0, Z0)}


def test_loop_splits_a_truncated_leaf_and_stores_a_capped_floor(tmp_path: Path) -> None:
    collector = _FakeCollector(cap=8)
    gatherer, _clock = _gatherer(tmp_path, collector)
    leaf = _leaf(X0, Z0)
    gatherer.step()
    assert gatherer.step() is IngestOutcome.SPLIT
    gatherer.step()  # heights of the next leaf
    assert gatherer.step() in (IngestOutcome.SPLIT, IngestOutcome.STORED)
    widths = [x1 - x0 for x0, _y0, _z0, x1, _y1, _z1 in collector.boxes]
    assert widths[1] < widths[0]
    for _ in range(40):
        gatherer.step()
    gatherer.close()
    stored = _scenery_cells(tmp_path)
    assert any(len(c.split("-")) == 6 for c in stored)
    conn = sqlite3.connect(theatre_probe_path(tmp_path, THEATRE))
    capped = conn.execute(
        "SELECT COUNT(*) FROM feature WHERE kind = 'scenery' AND tags_json LIKE '%capped%'"
    ).fetchone()[0]
    assert capped > 0
    assert leaf not in stored


def test_loop_skips_a_failed_search_and_a_switched_mission(tmp_path: Path) -> None:
    collector = _FakeCollector()
    gatherer, _clock = _gatherer(tmp_path, collector)
    gatherer.step()
    collector.fail_search = True
    assert gatherer.step() is IngestOutcome.INCOMPLETE
    collector.fail_search = False
    collector.dcs_theatre = "Caucasus"
    gatherer.step()  # heights, discarded
    assert gatherer.step() is None
    gatherer.close()
    assert _scenery_cells(tmp_path) == set()


def test_loop_fetches_towns_once_and_retries_while_unavailable(tmp_path: Path) -> None:
    collector = _FakeCollector()
    gatherer, clock = _gatherer(tmp_path, collector)
    gatherer.step()
    gatherer.step()
    assert collector.towns_asked == 1
    clock.now += 61.0
    collector.towns_text = _towns_text([("Qaryat", 34.6, 36.9)])
    gatherer.step()
    assert collector.towns_asked == 2
    clock.now += 61.0
    gatherer.step()
    assert collector.towns_asked == 2
    gatherer.close()
    assert has_named_places(theatre_store_path(tmp_path, THEATRE))


def test_loop_builds_the_settlement_around_the_player(tmp_path: Path) -> None:
    collector = _FakeCollector(
        towns=_towns_text([("Qaryat", *dcs_to_wgs84(THEATRE, X0, Z0))])
    )
    gatherer, clock = _gatherer(tmp_path, collector)
    for _ in range(4):
        gatherer.step()
    clock.now += 31.0
    gatherer.step()
    gatherer.close()
    base = sqlite3.connect(theatre_store_path(tmp_path, THEATRE))
    inside = describe_position(base, THEATRE, X0, Z0).inside_settlement
    assert inside is not None and inside.name == "Qaryat"
