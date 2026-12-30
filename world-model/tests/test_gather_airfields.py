"""Airfields, runways and navaids from DCS without a theatre build (WM-M15,
`plans/wm-m15/plan.md`): getAirbases rows (decision D2), runway geometry
and heading, beacons.lua navaids from the collector, the readers, and the
loop asking once per theatre session."""

import math
import sqlite3
from pathlib import Path

import pytest
from fake_terrain import TerrainFilesMixin, count_kind, make_theatre_store

from dcs_coords import wgs84_to_dcs
from gather import airfields
from gather.airfields import Airbase, Runway, runway_heading_deg
from gather.client import AirbasesAnswer, GatherAnswer, Ownship
from gather.ingest import IngestOutcome
from gather.lattice import Run, run_points
from gather.planner import PlannerSettings
from gather.processing import theatre_store_path
from gather.runner import Gatherer, GatherSettings
from query.describe import describe_position
from query.search import find_place_by_name
from store.theatre import file_version

THEATRE = "Syria"
X0, Z0 = wgs84_to_dcs(THEATRE, 34.6, 36.9)

#: P1's first runway: "27", course 1.5036579 rad, 2661 m x 60 m.
_BASES = [
    Airbase("Bassel Al-Assad", 0, X0, Z0),
    Airbase("HS12", 0, X0 + 4000.0, Z0),
    Airbase("FARP London", 1, X0 + 100.0, Z0),
    Airbase("CVN-71", 2, X0 - 100.0, Z0),
]
_RUNWAYS = [Runway(0, "27", 1.5036579, 2660.8, 60.0, X0, Z0)]


def _store(tmp_path: Path) -> Path:
    make_theatre_store(tmp_path, THEATRE)
    return theatre_store_path(tmp_path, THEATRE)


def test_runway_heading_is_the_negative_course() -> None:
    assert runway_heading_deg(1.5036579) == pytest.approx(273.85, abs=0.01)
    assert runway_heading_deg(-math.pi / 2) == pytest.approx(90.0)


def test_theatre_bases_only_and_helipads_tagged() -> None:
    features, counts = airfields.airbase_features(_BASES, _RUNWAYS, None)
    fields = [(f.kind, f.name, f.subtype) for f in features]
    assert fields == [
        ("airfield", "Bassel Al-Assad", None),
        ("airfield", "HS12", "helipad"),
        ("runway", "Bassel Al-Assad", None),
    ]
    assert (counts.airfields, counts.helipads, counts.runways) == (1, 1, 1)
    assert counts.dropped == {1: 1, 2: 1}
    runway = features[2]
    (ax, az), (bx, bz) = runway.geometry
    assert math.hypot(bx - ax, bz - az) == pytest.approx(2660.8)
    assert ((ax + bx) / 2, (az + bz) / 2) == pytest.approx((X0, Z0))
    assert runway.tags["orientation_deg"] == pytest.approx(273.85, abs=0.01)
    assert runway.tags["runway_name"] == "27"


def test_stored_bases_answer_the_readers_and_replace_on_a_new_mission(
    tmp_path: Path,
) -> None:
    path = _store(tmp_path)
    airfields.store_airbases(path, _BASES, _RUNWAYS)
    airfields.store_airbases(path, _BASES, _RUNWAYS)
    base = sqlite3.connect(path)
    assert (
        base.execute("SELECT COUNT(*) FROM feature WHERE kind = 'airfield'").fetchone()[
            0
        ]
        == 2
    )
    near_pad = describe_position(base, THEATRE, X0 + 3900.0, Z0)
    assert near_pad.nearest_airfield is not None
    assert near_pad.nearest_airfield.name == "Bassel Al-Assad"
    assert near_pad.nearest_airfield.provenance == "dcs"
    runway = near_pad.nearest_runway
    assert runway is not None and runway.airfield_name == "Bassel Al-Assad"
    assert runway.orientation_deg == pytest.approx(273.85, abs=0.01)
    assert [m.name for m in find_place_by_name(base, "HS12")] == ["HS12"]
    base.close()


_BEACON_BLOCK = """\
	{
		display_name = _('LATAKIA');
		beaconId = 'airfield21_0';
		type = BEACON_TYPE_ILS_GLIDESLOPE;
		callsign = 'IBA';
		frequency = 109100000.000000;
		position = { 43058.035156, 28.401319, 5704.970703 };
		direction = -1.444000;
		positionGeo = { latitude = 35.411208, longitude = 35.948517 };
		sceneObjects = {'t:380250018'};
	};"""


def _beacons_text(n: int) -> str:
    return (
        "beaconsTableFormat = 2\nbeacons = {\n"
        + "\n".join([_BEACON_BLOCK] * n)
        + "\n}\n"
    )


def test_navaids_only_from_beacons_lua(tmp_path: Path) -> None:
    path = _store(tmp_path)
    assert count_kind(path, "navaid") == 0
    assert airfields.store_navaids(path, THEATRE, _beacons_text(2), "v1") == 2
    base = sqlite3.connect(path)
    kinds = {r[0] for r in base.execute("SELECT kind FROM feature")}
    assert kinds == {"navaid"}
    assert file_version(base, "beacons.lua") == "v1"
    base.close()
    # An updated file with another entry count replaces the navaids (WM-M17).
    assert airfields.store_navaids(path, THEATRE, _beacons_text(3), "v2") == 3
    assert count_kind(path, "navaid") == 3
    with pytest.raises(ValueError):
        airfields.store_navaids(path, THEATRE, "beacons = {\n}\n")
    assert count_kind(path, "navaid") == 3


# --- the loop -----------------------------------------------------------------------


class _FakeCollector(TerrainFilesMixin):
    def __init__(self, answers: bool = True) -> None:
        self.position = Ownship(X0, Z0, 0.0)
        self.answers = answers
        self.airbase_requests = 0
        self.beacons_asked = 0
        self.dcs_theatre: str | None = THEATRE
        self._airbases: AirbasesAnswer | None = None
        self._gather: GatherAnswer | None = None
        self.gathers: list[list[Run]] = []

    def theatre(self) -> str | None:
        return THEATRE

    def ownship(self) -> Ownship | None:
        return self.position

    def send_airbases(self, seq: int) -> None:
        self.airbase_requests += 1
        if self.answers:
            self._airbases = AirbasesAnswer(
                seq,
                self.dcs_theatre,
                "complete",
                [(b.name, b.category, round(b.x), round(b.z)) for b in _BASES],
                [(0, "27", 1.5036579, 2660.8, 60.0, round(X0), round(Z0))],
                9.0,
            )

    def latest_airbases(self) -> AirbasesAnswer | None:
        return self._airbases

    def beacons_lua(self, theatre: str) -> str | None:
        self.beacons_asked += 1
        return None

    def send_gather(self, seq: int, runs: list[Run]) -> None:
        self.gathers.append(runs)
        points = run_points(runs)
        self._gather = GatherAnswer(
            seq, THEATRE, [1.0] * len(points), [1] * len(points), 1.0
        )

    def latest_gather(self) -> GatherAnswer | None:
        return self._gather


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
            planner=PlannerSettings(radius_m=8_000.0), scenery=False, roads=False
        ),
        clock=clock,
        sleep=clock.sleep,
    )
    return gatherer, clock


def test_loop_asks_airbases_first_and_once(tmp_path: Path) -> None:
    collector = _FakeCollector()
    gatherer, _clock = _gatherer(tmp_path, collector)
    assert gatherer.step() is IngestOutcome.STORED
    assert collector.airbase_requests == 1 and collector.gathers == []
    assert collector.beacons_asked == 1
    gatherer.step()
    gatherer.step()
    gatherer.close()
    assert collector.airbase_requests == 1 and len(collector.gathers) == 2
    base = sqlite3.connect(theatre_store_path(tmp_path, THEATRE))
    assert describe_position(base, THEATRE, X0, Z0).nearest_airfield is not None
    base.close()


def test_loop_retries_airbases_after_no_answer_or_a_switched_mission(
    tmp_path: Path,
) -> None:
    collector = _FakeCollector(answers=False)
    gatherer, clock = _gatherer(tmp_path, collector)
    assert gatherer.step() is None
    assert gatherer.step() is IngestOutcome.STORED  # heights meanwhile
    assert collector.airbase_requests == 1
    clock.now += 61.0
    collector.answers = True
    collector.dcs_theatre = "Caucasus"
    assert gatherer.step() is None
    clock.now += 61.0
    collector.dcs_theatre = THEATRE
    assert gatherer.step() is IngestOutcome.STORED
    gatherer.close()
    assert collector.airbase_requests == 3
