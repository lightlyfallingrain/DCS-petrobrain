"""Roads from gathered road points (WM-M15, `plans/wm-m15/plan.md`): road
point ingest, chaining into lines, the road pass into the theatre store,
`nearest_road` answering from it, and the loop against a fake collector."""

import sqlite3
from pathlib import Path

import numpy as np
from fake_terrain import TerrainFilesMixin, make_theatre_store

from dcs_coords import wgs84_to_dcs
from dcs_coords.snail import canonical_snail_ref, dcs_to_snail
from gather import roads
from gather.client import GatherAnswer, Ownship, RoadsAnswer
from gather.ingest import IngestOutcome
from gather.lattice import Run, cell_runs, run_points
from gather.planner import PlannerSettings, leaf_parts
from gather.processing import theatre_store_path
from gather.road_network import RoadNetworkProcessor, RoadSettings, road_lines
from gather.runner import Gatherer, GatherSettings, theatre_probe_path
from gather.throttle import ThrottleSettings
from probe_store.reader import queried_cells
from probe_store.writer import open_probe_store
from query.describe import describe_position
from store.schema import SCHEMA_VERSION as BASE_SCHEMA_VERSION

THEATRE = "Syria"
X0, Z0 = wgs84_to_dcs(THEATRE, 34.6, 36.9)
SETTINGS = PlannerSettings(radius_m=8_000.0)


def _leaf(x: float, z: float, depth: int = 4) -> str:
    return canonical_snail_ref(dcs_to_snail(THEATRE, x, z, depth))


def _probe(tmp_path: Path) -> sqlite3.Connection:
    make_theatre_store(tmp_path, THEATRE)
    return open_probe_store(
        theatre_probe_path(tmp_path, THEATRE), THEATRE, BASE_SCHEMA_VERSION
    )


def _road_rows(conn: sqlite3.Connection, ref: str) -> list[tuple[float, float]]:
    return [
        (r[0], r[1])
        for r in conn.execute(
            "SELECT b.min_x, b.min_z FROM feature f JOIN feature_bbox b ON b.id = f.id "
            "WHERE f.kind = ? AND f.source_ref = ?",
            (roads.KIND, ref),
        )
    ]


# --- ingest ---------------------------------------------------------------------


def test_ingest_keeps_distinct_points_inside_the_cell(tmp_path: Path) -> None:
    conn = _probe(tmp_path)
    ref = _leaf(X0, Z0)
    x, z = round(X0), round(Z0)
    far = (x + 50_000, z)
    snapped = [(x, z), (x, z), None, far, (x + 30, z + 10)]
    assert roads.ingest_roads(conn, THEATRE, ref, 5, snapped, None) == 2
    assert sorted(_road_rows(conn, ref)) == [(x, z), (x + 30, z + 10)]
    assert ref in queried_cells(conn, roads.KIND)
    # Asked again: replaced, not added.
    assert roads.ingest_roads(conn, THEATRE, ref, 1, [(x, z)], None) == 1
    assert _road_rows(conn, ref) == [(x, z)]


def test_a_short_answer_stores_nothing(tmp_path: Path) -> None:
    conn = _probe(tmp_path)
    ref = _leaf(X0, Z0)
    assert roads.ingest_roads(conn, THEATRE, ref, 3, [None, None], None) is None
    assert queried_cells(conn, roads.KIND) == set()


def test_a_cell_without_roads_is_void(tmp_path: Path) -> None:
    conn = _probe(tmp_path)
    ref = _leaf(X0, Z0)
    assert roads.ingest_roads(conn, THEATRE, ref, 2, [None, None], None) == 0
    assert ref in queried_cells(conn, roads.KIND)


def test_a_leaf_is_done_once_its_nine_parts_are() -> None:
    leaf = _leaf(X0, Z0)
    parts = set(leaf_parts(leaf))
    assert leaf in roads.roads_done(parts, 4)
    assert leaf not in roads.roads_done(parts - {next(iter(parts))}, 4)


# --- chaining ---------------------------------------------------------------------


def _chains(
    points: list[tuple[float, float]], link_m: float = 150.0
) -> list[list[int]]:
    return road_lines(np.array(points, dtype=np.float64).reshape(-1, 2), link_m)


def test_a_straight_road_is_one_line() -> None:
    chains = _chains([(0.0, 100.0 * i) for i in (3, 0, 2, 1, 4)])
    assert len(chains) == 1
    assert sorted(chains[0]) == [0, 1, 2, 3, 4]
    assert {chains[0][0], chains[0][-1]} == {1, 4}


def test_a_junction_splits_lines_and_far_points_stay_apart() -> None:
    tee = [(0.0, -200.0), (0.0, -100.0), (0.0, 0.0), (0.0, 100.0), (0.0, 200.0)]
    tee += [(100.0, 0.0), (200.0, 0.0)]
    lonely = [(5_000.0, 5_000.0)]
    chains = _chains(tee + lonely)
    lines = [c for c in chains if len(c) > 1]
    assert len(lines) == 3
    assert all(2 in (c[0], c[-1]) for c in lines)
    assert [7] in chains


def test_no_points_no_lines() -> None:
    assert _chains([]) == []


# --- the road pass --------------------------------------------------------------------


def _processor(tmp_path: Path, conn: sqlite3.Connection) -> RoadNetworkProcessor:
    return RoadNetworkProcessor(THEATRE, conn, tmp_path, RoadSettings(), 4)


def test_pass_writes_lines_provisional_until_their_ends_are_gathered(
    tmp_path: Path,
) -> None:
    conn = _probe(tmp_path)
    leaf = _leaf(X0, Z0)
    x, z = round(X0), round(Z0)
    road = [(x - 100 * i, z) for i in range(3)]
    roads.ingest_roads(conn, THEATRE, leaf, len(road), road, None)
    processor = _processor(tmp_path, conn)
    assert processor.dirty
    processor.process()
    base = sqlite3.connect(theatre_store_path(tmp_path, THEATRE))
    rows = base.execute(
        "SELECT geom_json, tags_json, provenance_json FROM feature WHERE kind = 'road'"
    ).fetchall()
    assert len(rows) == 1
    assert '"provisional": true' in rows[0][1]
    assert '"dcs_derived"' in rows[0][2]
    nearest = describe_position(base, THEATRE, X0 + 300.0, Z0).nearest_road
    assert nearest is not None
    assert abs(nearest.distance_m - 300.0) < 1.0
    assert nearest.provenance == "dcs_derived"
    # Every neighbouring leaf void: the line is final, and replaced, not doubled.
    for dx in range(-1800, 1801, 300):
        for dz in range(-1800, 1801, 300):
            other = _leaf(X0 + dx, Z0 + dz)
            if other != leaf:
                roads.mark_roads_void(conn, other)
    processor.process()
    rows = base.execute("SELECT tags_json FROM feature WHERE kind = 'road'").fetchall()
    assert len(rows) == 1 and '"provisional": false' in rows[0][0]


# --- the loop -----------------------------------------------------------------------------


class _FakeCollector(TerrainFilesMixin):
    """Heights on a gentle slope; one north-south road through the player's
    position, snapped as the Hook would."""

    def __init__(self, ms_per_road_point: float = 0.001, water: bool = False) -> None:
        self.position = Ownship(X0, Z0, 0.0)
        self.ms_per_road_point = ms_per_road_point
        self.water = water
        self.gathers: list[list[Run]] = []
        self.road_requests: list[list[Run]] = []
        self._gather: GatherAnswer | None = None
        self._roads: RoadsAnswer | None = None
        self.road_z = round(Z0)

    def theatre(self) -> str | None:
        return THEATRE

    def ownship(self) -> Ownship | None:
        return self.position

    def send_gather(self, seq: int, runs: list[Run]) -> None:
        self.gathers.append(runs)
        points = run_points(runs)
        self._gather = GatherAnswer(
            seq,
            THEATRE,
            [50.0 + ix * 0.01 for ix, _ in points],
            [3 if self.water else 1] * len(points),
            1.0,
        )

    def latest_gather(self) -> GatherAnswer | None:
        return self._gather

    def send_roads(self, seq: int, runs: list[Run]) -> None:
        self.road_requests.append(runs)
        points = run_points(runs)
        self._roads = RoadsAnswer(
            seq,
            THEATRE,
            [(ix * 100, self.road_z) for ix, _iz in points],
            self.ms_per_road_point * len(points),
        )

    def latest_roads(self) -> RoadsAnswer | None:
        return self._roads


class _Clock:
    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.now += seconds


def _gatherer(tmp_path: Path, collector: _FakeCollector) -> tuple[Gatherer, _Clock]:
    clock = _Clock()
    make_theatre_store(tmp_path, THEATRE)
    gatherer = Gatherer(
        collector,  # type: ignore[arg-type]
        tmp_path,
        GatherSettings(
            planner=SETTINGS,
            scenery=False,
            airfields=False,
            road_throttle=ThrottleSettings(slow_answers=1),
        ),
        clock=clock,
        sleep=clock.sleep,
    )
    return gatherer, clock


def _road_cells(tmp_path: Path) -> set[str]:
    conn = open_probe_store(
        theatre_probe_path(tmp_path, THEATRE), THEATRE, BASE_SCHEMA_VERSION
    )
    try:
        return queried_cells(conn, roads.KIND)
    finally:
        conn.close()


def test_loop_snaps_a_leaf_once_its_heights_are_in_and_builds_the_road(
    tmp_path: Path,
) -> None:
    collector = _FakeCollector()
    gatherer, clock = _gatherer(tmp_path, collector)
    leaf = _leaf(X0, Z0)
    assert gatherer.step() is IngestOutcome.STORED  # heights of the own leaf
    assert collector.road_requests == []
    assert gatherer.step() is IngestOutcome.STORED  # its roads, whole
    assert collector.road_requests[0] == cell_runs(THEATRE, leaf)
    gatherer.step()
    assert len(collector.gathers) == 2
    clock.now += 31.0
    gatherer.step()
    gatherer.close()
    assert leaf in _road_cells(tmp_path)
    base = sqlite3.connect(theatre_store_path(tmp_path, THEATRE))
    nearest = describe_position(base, THEATRE, X0, Z0 + 200.0).nearest_road
    assert nearest is not None and nearest.distance_m < 210.0


def test_loop_asks_road_parts_when_snapping_is_slow(tmp_path: Path) -> None:
    collector = _FakeCollector(ms_per_road_point=0.05)
    gatherer, _clock = _gatherer(tmp_path, collector)
    leaf = _leaf(X0, Z0)
    gatherer.step()
    gatherer.step()  # whole leaf, ~7 ms: the road throttle goes deep
    for _ in range(4):
        gatherer.step()
    gatherer.close()
    sizes = [len(run_points(r)) for r in collector.road_requests]
    assert sizes[0] == len(run_points(cell_runs(THEATRE, leaf)))
    assert all(size < sizes[0] / 4 for size in sizes[1:]) and len(sizes) > 1


def test_loop_marks_water_void_without_a_call(tmp_path: Path) -> None:
    collector = _FakeCollector(water=True)
    gatherer, _clock = _gatherer(tmp_path, collector)
    gatherer.step()
    assert gatherer.step() is IngestOutcome.EMPTY_CELL
    gatherer.close()
    assert collector.road_requests == []
    assert _leaf(X0, Z0) in _road_cells(tmp_path)


def test_a_lonely_road_point_still_answers_near_a_road(tmp_path: Path) -> None:
    conn = _probe(tmp_path)
    x, z = round(X0), round(Z0)
    roads.ingest_roads(conn, THEATRE, _leaf(X0, Z0), 1, [(x, z)], None)
    _processor(tmp_path, conn).process()
    base = sqlite3.connect(theatre_store_path(tmp_path, THEATRE))
    nearest = describe_position(base, THEATRE, x + 400.0, z).nearest_road
    assert nearest is not None
    assert abs(nearest.distance_m - 400.0) < 1.0
    assert nearest.orientation_deg is None
    assert nearest.bearing_deg is not None and abs(nearest.bearing_deg) < 1.0
