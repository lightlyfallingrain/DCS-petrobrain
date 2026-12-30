"""In-flight gathering (WM-M12, `plans/wm-m12/plan.md`): lattice runs, the
queue rules the user set (decision M2), storing answers, and the loop
against a fake collector."""

import json
import math
import sqlite3
from pathlib import Path

import pytest
from fake_terrain import TerrainFilesMixin, make_theatre_store

from dcs_coords import wgs84_to_dcs
from dcs_coords.snail import canonical_snail_ref, dcs_to_snail
from gather.client import GatherAnswer, Ownship
from gather.ingest import IngestOutcome, ingest_cell
from gather.lattice import Run, cell_runs, run_points
from gather.planner import (
    LeafIndex,
    PlannerSettings,
    finished_by_parts,
    leaf_parts,
    plan_queue,
)
from gather.runner import Gatherer, GatherSettings, theatre_probe_path
from gather.throttle import Throttle, ThrottleSettings
from gather.trace import GatherTrace
from probe_store.models import ChunkStatus
from probe_store.reader import queried_cells, sample_probe_grid
from probe_store.schema import PROBE_SCHEMA_VERSION
from probe_store.writer import open_probe_store
from store.schema import SCHEMA_VERSION as BASE_SCHEMA_VERSION

THEATRE = "Syria"
#: Somewhere over land in zone 37, away from any zone or band edge.
X0, Z0 = wgs84_to_dcs(THEATRE, 34.6, 36.9)
NORTH = 0.0
SOUTH = math.pi
#: 250 km/h, cruise.
CRUISE_MPS = 70.0


def _leaf(x: float, z: float) -> str:
    return canonical_snail_ref(dcs_to_snail(THEATRE, x, z, 4))


# --- lattice ----------------------------------------------------------------


def test_cell_runs_hold_exactly_the_cells_points() -> None:
    ref = _leaf(X0, Z0)
    runs = cell_runs(THEATRE, ref)
    points = run_points(runs)
    assert 130 <= len(points) <= 175  # (1,234.6 m / 100 m)^2 is about 152
    assert len(runs) <= 32
    assert len(set(points)) == len(points)
    for ix, iz in points:
        assert _leaf(ix * 100.0, iz * 100.0) == ref
    # Each point just outside a run's ends belongs to another cell.
    for ix, iz0, n in runs:
        assert _leaf(ix * 100.0, (iz0 - 1) * 100.0) != ref
        assert _leaf(ix * 100.0, (iz0 + n) * 100.0) != ref


# --- planner: the user's queue rules -------------------------------------------


@pytest.fixture(scope="module")
def index() -> LeafIndex:
    return LeafIndex(THEATRE, 4)


SETTINGS = PlannerSettings(radius_m=8_000.0)


def _centre(index: LeafIndex, ref: str) -> tuple[float, float]:
    for top in {_top(ref)}:
        for leaf in index.leaves(top):
            if leaf.ref == ref:
                return leaf.x, leaf.z
    raise AssertionError(ref)


def _top(ref: str) -> str:
    head, digits = ref.rsplit(" ", 1)
    return canonical_snail_ref(f"{head} {digits.split('-')[0]}")


def _lead(heading: float) -> tuple[float, float]:
    return (
        X0 + CRUISE_MPS * SETTINGS.lead_time_s * math.cos(heading),
        Z0 + CRUISE_MPS * SETTINGS.lead_time_s * math.sin(heading),
    )


def test_queue_starts_at_the_lead_point_ahead(index: LeafIndex) -> None:
    for heading in (NORTH, SOUTH):
        queue = plan_queue(index, X0, Z0, heading, CRUISE_MPS, set(), SETTINGS)
        assert queue[0] == _leaf(*_lead(heading)), heading


def test_cold_start_begins_with_the_players_own_cell(index: LeafIndex) -> None:
    # Decision M3: parked at zero speed, own cell first, then nearest
    # whatever the parked heading.
    for heading in (NORTH, SOUTH):
        queue = plan_queue(index, X0, Z0, heading, 0.0, set(), SETTINGS)
        assert queue[0] == _leaf(X0, Z0), heading
        assert queue == plan_queue(index, X0, Z0, NORTH, 0.0, set(), SETTINGS)
    queue = plan_queue(index, X0, Z0, NORTH, 0.0, {_leaf(X0, Z0)}, SETTINGS)
    for ref in queue[:3]:
        x, z = _centre(index, ref)
        assert math.hypot(x - X0, z - Z0) < 2_500.0


def test_cells_ahead_come_first(index: LeafIndex) -> None:
    for heading in (NORTH, SOUTH):
        queue = plan_queue(index, X0, Z0, heading, CRUISE_MPS, set(), SETTINGS)
        ahead = []
        for ref in queue[:9]:  # the lead point's own 3.7 km cell
            x, z = _centre(index, ref)
            ahead.append(
                (x - X0) * math.cos(heading) + (z - Z0) * math.sin(heading) > 0
            )
        assert all(ahead), heading
        x, z = _centre(index, queue[-1])
        assert (x - X0) * math.cos(heading) + (z - Z0) * math.sin(heading) < 0


def test_queried_cells_are_never_queued(index: LeafIndex) -> None:
    first = plan_queue(index, X0, Z0, NORTH, CRUISE_MPS, set(), SETTINGS)
    queried = set(first[:10])
    second = plan_queue(index, X0, Z0, NORTH, CRUISE_MPS, queried, SETTINGS)
    assert not queried & set(second)
    assert len(second) == len(first) - 10


def test_a_leaf_is_done_once_all_nine_parts_are(index: LeafIndex) -> None:
    own = _leaf(X0, Z0)
    parts = leaf_parts(own)
    almost = set(parts[:-1])
    assert own in plan_queue(index, X0, Z0, NORTH, 0.0, almost, SETTINGS)
    assert own not in plan_queue(index, X0, Z0, NORTH, 0.0, set(parts), SETTINGS)


def test_far_cells_drop_out_and_come_back_when_near(index: LeafIndex) -> None:
    ref = _leaf(X0, Z0)
    far_x = X0 + 3 * SETTINGS.radius_m
    assert ref not in plan_queue(index, far_x, Z0, NORTH, CRUISE_MPS, set(), SETTINGS)
    assert ref in plan_queue(
        index, X0 + 1_000.0, Z0, NORTH, CRUISE_MPS, set(), SETTINGS
    )


def test_every_queued_cell_is_within_the_radius(index: LeafIndex) -> None:
    for ref in plan_queue(index, X0, Z0, NORTH, CRUISE_MPS, set(), SETTINGS):
        x, z = _centre(index, ref)
        assert math.hypot(x - X0, z - Z0) <= SETTINGS.radius_m


# --- ingest -----------------------------------------------------------------


def _store(tmp_path: Path) -> sqlite3.Connection:
    return open_probe_store(
        tmp_path / "syria-full-probe.sqlite", THEATRE, BASE_SCHEMA_VERSION
    )


def test_answer_is_stored_on_the_lattice(tmp_path: Path) -> None:
    conn = _store(tmp_path)
    runs: list[Run] = [(10, 20, 2), (11, 20, 1)]
    outcome = ingest_cell(
        conn, "37S BU 1-1-1-1", runs, [5.0, 6.0, 7.5], [1, 3, 1], None
    )
    assert outcome is IngestOutcome.STORED
    assert sample_probe_grid(conn, "elevation", 1_100.0, 2_000.0) == 7.5
    assert sample_probe_grid(conn, "surface_type", 1_000.0, 2_100.0) == 3.0
    assert queried_cells(conn, "elevation") == {"37S BU 1-1-1-1"}


def test_incomplete_answer_marks_nothing(tmp_path: Path) -> None:
    conn = _store(tmp_path)
    runs: list[Run] = [(10, 20, 2)]
    assert ingest_cell(conn, "c", runs, [5.0, None], [1, 1], None) is (
        IngestOutcome.INCOMPLETE
    )
    assert ingest_cell(conn, "c", runs, [5.0], [1], None) is IngestOutcome.INCOMPLETE
    assert queried_cells(conn, "elevation") == set()
    assert sample_probe_grid(conn, "elevation", 1_000.0, 2_000.0) is None


def test_version_one_store_gains_cell_coverage(tmp_path: Path) -> None:
    path = tmp_path / "old-probe.sqlite"
    conn = open_probe_store(path, THEATRE, BASE_SCHEMA_VERSION)
    conn.execute("DROP TABLE cell_coverage")
    conn.execute("UPDATE meta SET value = '1' WHERE key = 'schema_version'")
    conn.commit()
    conn.close()
    conn = open_probe_store(path, THEATRE, BASE_SCHEMA_VERSION)
    version = conn.execute("SELECT value FROM meta WHERE key = 'schema_version'")
    assert version.fetchone()[0] == str(PROBE_SCHEMA_VERSION)
    assert queried_cells(conn, "elevation") == set()


# --- the loop against a fake collector -----------------------------------------


class _FakeCollector(TerrainFilesMixin):
    """Answers each gather request with heights from a simple slope, as
    the Hook would, once the request has been 'served'."""

    def __init__(
        self,
        theatre: str | None = THEATRE,
        answers: bool = True,
        ms_per_point: float | None = None,
    ) -> None:
        self.theatre_name = theatre
        #: The theatre DCS is running when it serves a request.
        self.dcs_theatre: str | None = theatre
        self.answers = answers
        #: DCS cost per point; `None` answers a flat 1 ms, within budget.
        self.ms_per_point = ms_per_point
        self.position = Ownship(X0, Z0, NORTH)
        self.requests: list[tuple[int, list[Run]]] = []
        self._latest: GatherAnswer | None = None

    def theatre(self) -> str | None:
        return self.theatre_name

    def ownship(self) -> Ownship | None:
        return self.position

    def send_gather(self, seq: int, runs: list[Run]) -> None:
        self.requests.append((seq, runs))
        if self.answers:
            points = run_points(runs)
            self._latest = GatherAnswer(
                seq=seq,
                theatre=self.dcs_theatre,
                heights_m=[ix * 0.1 + iz * 0.01 for ix, iz in points],
                surface_types=[1] * len(points),
                bridge_call_ms=1.0
                if self.ms_per_point is None
                else self.ms_per_point * len(points),
            )

    def latest_gather(self) -> GatherAnswer | None:
        return self._latest


class _Clock:
    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.now += seconds


def _gatherer(
    tmp_path: Path,
    collector: _FakeCollector,
    trace: GatherTrace | None = None,
    store: bool = True,
) -> Gatherer:
    clock = _Clock()
    if store:
        make_theatre_store(tmp_path, "Syria")
    return Gatherer(
        collector,  # type: ignore[arg-type]
        tmp_path,
        GatherSettings(planner=SETTINGS, scenery=False, roads=False, airfields=False),
        clock=clock,
        sleep=clock.sleep,
        trace=trace,
    )


def _records(path: Path) -> list[dict[str, object]]:
    return [json.loads(line) for line in path.read_text().splitlines()]


def test_trace_records_a_served_cell(tmp_path: Path) -> None:
    log = tmp_path / "logs" / "gather.jsonl"
    trace = GatherTrace(log)
    collector = _FakeCollector()
    gatherer = _gatherer(tmp_path / "store", collector, trace)
    gatherer.step()
    gatherer.close()
    trace.close()
    records = _records(log)
    assert [r["event"] for r in records] == [
        "terrains",
        "session",
        "towns",
        "beacons",
        "plan",
        "request",
        "answer",
    ]
    plan, request, answer = records[4:]
    assert plan["speed_mps"] == 0.0 and plan["lead_m"] == 0.0
    assert plan["head"][0] == _leaf(X0, Z0)  # type: ignore[index]
    assert request["cell"] == answer["cell"] == _leaf(X0, Z0)
    assert answer["outcome"] == "stored"
    assert answer["points_asked"] == answer["points_answered"] == request["points"]
    assert answer["failed_heights"] == 0
    assert isinstance(answer["bridge_call_ms"], float)


def test_trace_records_timeouts_and_collapses_repeated_idles(tmp_path: Path) -> None:
    log = tmp_path / "gather.jsonl"
    trace = GatherTrace(log)
    waiting = _gatherer(tmp_path / "a", _FakeCollector(theatre=None), trace)
    for _ in range(3):
        waiting.step()
    silent = _gatherer(tmp_path / "b", _FakeCollector(answers=False), trace)
    silent.step()
    silent.close()
    trace.close()
    events = [r["event"] for r in _records(log)]
    assert events == [
        "terrains",
        "idle",
        "terrains",
        "session",
        "towns",
        "beacons",
        "plan",
        "request",
        "timeout",
    ]
    timeout = _records(log)[-1]
    assert timeout["latest_seq"] is None and timeout["wait_s"] >= 3.0  # type: ignore[operator]


def test_no_trace_writes_nothing(tmp_path: Path) -> None:
    gatherer = _gatherer(tmp_path, _FakeCollector())
    gatherer.step()
    gatherer.close()
    assert sorted(p.name for p in tmp_path.iterdir()) == [
        "syria-full-probe.sqlite",
        "syria-full.sqlite",
    ]


def test_loop_on_a_cold_start_gathers_the_players_cell_first(tmp_path: Path) -> None:
    collector = _FakeCollector()
    gatherer = _gatherer(tmp_path, collector)
    assert gatherer.step() is IngestOutcome.STORED
    assert gatherer.step() is IngestOutcome.STORED
    gatherer.close()
    first, second = (run_points(runs) for _seq, runs in collector.requests)
    assert not set(first) & set(second)
    conn = sqlite3.connect(theatre_probe_path(tmp_path, THEATRE))
    covered = {row[0] for row in conn.execute("SELECT cell FROM cell_coverage")}
    assert _leaf(X0, Z0) in covered
    assert len(covered) == 2
    ix, iz = first[0]
    height = conn.execute(
        "SELECT value FROM grid_sample WHERE row = ? AND col = ?", (ix, iz)
    )
    assert height.fetchone()[0] == pytest.approx(ix * 0.1 + iz * 0.01)


@pytest.mark.parametrize("dcs_theatre", ["Caucasus", None])
def test_loop_stores_nothing_from_a_switched_mission(
    tmp_path: Path, dcs_theatre: str | None
) -> None:
    # The collector still reports Syria (the request was planned there);
    # DCS has switched (or its theatre is unreadable) by the time it serves.
    collector = _FakeCollector()
    collector.dcs_theatre = dcs_theatre
    log = tmp_path / "gather.jsonl"
    trace = GatherTrace(log)
    gatherer = _gatherer(tmp_path / "store", collector, trace)
    assert gatherer.step() is None
    assert len(collector.requests) == 1
    gatherer.close()
    trace.close()
    conn = open_probe_store(
        theatre_probe_path(tmp_path / "store", THEATRE), THEATRE, BASE_SCHEMA_VERSION
    )
    assert queried_cells(conn, "elevation") == set()
    assert queried_cells(conn, "surface_type") == set()
    for ix, iz in run_points(collector.requests[0][1]):
        assert sample_probe_grid(conn, "elevation", ix * 100.0, iz * 100.0) is None
        assert sample_probe_grid(conn, "surface_type", ix * 100.0, iz * 100.0) is None
    conn.close()
    discard = _records(log)[-1]
    assert discard["event"] == "discard"
    assert discard["reason"] == "theatre_mismatch"
    assert discard["answer_theatre"] == dcs_theatre


def test_loop_stores_nothing_without_an_answer(tmp_path: Path) -> None:
    collector = _FakeCollector(answers=False)
    gatherer = _gatherer(tmp_path, collector)
    assert gatherer.step() is None
    assert gatherer.step() is None
    gatherer.close()
    # The unanswered cell is asked for again, not skipped.
    assert collector.requests[0][1] == collector.requests[1][1]
    conn = sqlite3.connect(theatre_probe_path(tmp_path, THEATRE))
    assert conn.execute("SELECT COUNT(*) FROM cell_coverage").fetchone()[0] == 0


def test_loop_moves_on_from_a_cell_with_a_failed_point(tmp_path: Path) -> None:
    collector = _FakeCollector()
    original = collector.send_gather

    def send_with_one_failure(seq: int, runs: list[Run]) -> None:
        original(seq, runs)
        latest = collector._latest
        assert latest is not None
        latest.heights_m[0] = None

    collector.send_gather = send_with_one_failure  # type: ignore[method-assign]
    gatherer = _gatherer(tmp_path, collector)
    assert gatherer.step() is IngestOutcome.INCOMPLETE
    assert gatherer.step() is IngestOutcome.INCOMPLETE
    gatherer.close()
    assert collector.requests[0][1] != collector.requests[1][1]


def test_loop_waits_for_a_known_theatre(tmp_path: Path) -> None:
    """No theatre, a name no store path may be built from, and a terrain
    whose files the collector does not serve (no store can be made)."""
    for theatre in (None, "../../etc", "NotATheatre"):
        collector = _FakeCollector(theatre=theatre)
        gatherer = _gatherer(tmp_path, collector, store=False)
        assert gatherer.step() is None
        assert collector.requests == []
    assert list(tmp_path.iterdir()) == []


# --- throttle (decision M4) ---------------------------------------------------------


def test_throttle_goes_deeper_after_two_slow_answers_in_a_row() -> None:
    throttle = Throttle(ThrottleSettings(budget_ms=2.0))
    assert throttle.observe(3.0, 150, 150) is None
    assert throttle.observe(1.0, 150, 150) is None  # not in a row
    assert throttle.observe(3.0, 150, 150) is None
    change = throttle.observe(3.0, 150, 150)
    assert change is not None and change.deep and throttle.deep


def test_throttle_comes_back_once_whole_leaves_fit_again() -> None:
    throttle = Throttle(ThrottleSettings(budget_ms=2.0))
    throttle.observe(3.0, 150, 150)
    throttle.observe(3.0, 150, 150)
    # 17 points at 0.02 ms: a whole 150-point leaf would be 3 ms.
    for _ in range(5):
        assert throttle.observe(0.34, 17, 150) is None
    # At 0.009 ms a leaf would be 1.35 ms; three in a row within 1.5 ms.
    assert throttle.observe(0.153, 17, 150) is None
    assert throttle.observe(0.153, 17, 150) is None
    change = throttle.observe(0.153, 17, 150)
    assert change is not None and not change.deep and not throttle.deep
    assert change.leaf_projection_ms == pytest.approx(1.35)


def test_throttle_near_the_budget_stays_deep() -> None:
    throttle = Throttle(ThrottleSettings(budget_ms=2.0))
    throttle.observe(3.0, 150, 150)
    throttle.observe(3.0, 150, 150)
    # A leaf would be 1.8 ms: within budget, not within 75 % of it.
    for _ in range(10):
        assert throttle.observe(0.204, 17, 150) is None
    assert throttle.deep


def test_loop_asks_for_leaf_parts_when_calls_are_slow(tmp_path: Path) -> None:
    # 0.03 ms a point: a whole leaf of ~152 points costs ~4.6 ms.
    collector = _FakeCollector(ms_per_point=0.03)
    gatherer = _gatherer(tmp_path, collector)
    for _ in range(2 + 9):
        assert gatherer.step() is IngestOutcome.STORED
    sizes = [len(run_points(runs)) for _seq, runs in collector.requests]
    assert all(n >= 130 for n in sizes[:2])
    assert all(n <= 30 for n in sizes[2:])
    gatherer.close()
    conn = open_probe_store(
        theatre_probe_path(tmp_path, THEATRE), THEATRE, BASE_SCHEMA_VERSION
    )
    finished = finished_by_parts(queried_cells(conn, "elevation"), 4)
    conn.close()
    assert len(finished) == 1
    (leaf,) = finished
    # The finished leaf is not asked for again, whole or in parts.
    gatherer = _gatherer(tmp_path, collector)
    gatherer.step()
    _seq, runs = collector.requests[-1]
    assert leaf not in {_leaf(ix * 100.0, iz * 100.0) for ix, iz in run_points(runs)}


def test_loop_finishes_a_split_leaf_in_parts_then_asks_whole_leaves(
    tmp_path: Path,
) -> None:
    collector = _FakeCollector(ms_per_point=0.03)
    gatherer = _gatherer(tmp_path, collector)
    for _ in range(2 + 4):  # two whole leaves, then four parts of the third
        gatherer.step()
    collector.ms_per_point = 0.002  # a leaf ~0.3 ms
    for _ in range(5 + 1):  # the remaining five parts, then one whole leaf
        gatherer.step()
    sizes = [len(run_points(runs)) for _seq, runs in collector.requests]
    assert all(n <= 30 for n in sizes[2:11])
    assert sizes[11] >= 130


def test_coverage_status_values_are_the_shared_ones() -> None:
    assert ChunkStatus.QUERIED_WITH_DATA.value == "queried_with_data"
