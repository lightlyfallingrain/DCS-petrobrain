"""`plans/waypoints/plan.md` Stage 3 (`[[BL-B143]]`) -- `body.py`'s
waypoint closures over `runner.waypoints`: `waypoint.get/count/fly_to` and
the real `mark.from_waypoint`; and the fly-to goal's arrival line naming a
waypoint. DCS World video game add-on; waypoints are in-game positions."""

from __future__ import annotations

from typing import Any, cast

import pytest

import body
from aircraft_client import AircraftLayerClient
from belief.contacts import ContactStore
from belief.crew_console import CrewConsole
from belief.enrichment import EnrichmentContext
from belief.mark_flight import (
    MARK_FLIGHT_CPA_THRESHOLD_M,
    MarkFlightGoal,
    decide_mark_flight,
)
from belief.waypoints import Waypoint
from body import ConsolePerceptionRunner, _mark_ops_fn, _waypoint_ops_fn
from mission_memory.entries import MarkPayload
from mission_memory.mark_geometry import offset_from_mark
from mission_memory.store import MissionMemory
from perception.source import OwnshipState
from store.models import Region


def _ownship(x: float = 0.0, z: float = 0.0) -> OwnshipState:
    return OwnshipState(t_sim=0.0, x=x, z=z, alt_m=100.0, heading_true_deg=0.0)


def _runner() -> ConsolePerceptionRunner:
    runner = ConsolePerceptionRunner(
        aircraft_client=cast(AircraftLayerClient, object()), theatre="Syria"
    )
    runner.last_t_sim = 0.0
    runner.waypoints.set_all(
        [
            Waypoint(index=0, x=5000.0, z=8000.0, label="FARP", notes="start"),
            Waypoint(index=1, x=15000.0, z=8000.0, label="Hama"),
        ]
    )
    return runner


def _with_enrichment(runner: ConsolePerceptionRunner) -> ConsolePerceptionRunner:
    runner.enrichment = EnrichmentContext(
        conn=cast(Any, None), theatre="Syria", ownship=_ownship()
    )
    return runner


def test_get_returns_ground_height_as_altitude_and_plan_fields_apart() -> None:
    runner = _runner()
    generation, _ = runner.waypoints.snapshot()
    runner.waypoints.set_ground_height(generation, 0, 212.0)
    ops = _waypoint_ops_fn(runner, CrewConsole(store=ContactStore()))
    got = ops.get(0)
    assert got["found"] is True
    assert (got["index"], got["x"], got["z"], got["altitude"]) == (
        0,
        5000.0,
        8000.0,
        212.0,
    )
    assert got["label"] == "FARP" and got["notes"] == "start"
    assert got["planned_altitude_m"] is None


def test_get_missing_and_count() -> None:
    ops = _waypoint_ops_fn(_runner(), CrewConsole(store=ContactStore()))
    assert ops.get(7) == {"ok": True, "found": False}
    assert ops.count() == {"ok": True, "count": 2}


def test_fly_to_waypoint_starts_a_waypoint_goal() -> None:
    console = CrewConsole(store=ContactStore())
    ops = _waypoint_ops_fn(_with_enrichment(_runner()), console)
    result = ops.fly_to(1)
    assert result["ok"] is True and result["already_there"] is False
    goal = console.mark_flight_goal
    assert goal is not None
    assert (goal.kind, goal.mark_index, goal.world_center) == (
        "waypoint",
        1,
        (15000.0, 8000.0),
    )


def test_fly_to_missing_waypoint() -> None:
    ops = _waypoint_ops_fn(
        _with_enrichment(_runner()), CrewConsole(store=ContactStore())
    )
    assert ops.fly_to(9) == {"ok": False, "reason": "NO_SUCH_WAYPOINT"}


def test_fly_to_goal_keeps_its_point_when_the_list_changes() -> None:
    console = CrewConsole(store=ContactStore())
    runner = _with_enrichment(_runner())
    _waypoint_ops_fn(runner, console).fly_to(1)
    runner.waypoints.set_all([Waypoint(index=0, x=-1.0, z=-1.0, label=None)])
    assert console.mark_flight_goal is not None
    assert console.mark_flight_goal.world_center == (15000.0, 8000.0)


def test_arrival_line_names_a_waypoint() -> None:
    goal = MarkFlightGoal(
        mark_index=3, world_center=(0.0, 0.0), min_range_m=200.0, kind="waypoint"
    )
    ownship = _ownship(0.0, MARK_FLIGHT_CPA_THRESHOLD_M - 1.0)
    new_goal, _heading, says = decide_mark_flight(ownship, goal, 10.0)
    assert new_goal is None
    assert says == "Over waypoint 3."


def test_kind_survives_a_steering_poll() -> None:
    goal = MarkFlightGoal(mark_index=3, world_center=(10_000.0, 0.0), kind="waypoint")
    new_goal, _heading, _says = decide_mark_flight(_ownship(), goal, 0.0)
    assert new_goal is not None and new_goal.kind == "waypoint"


def test_mark_from_missing_waypoint() -> None:
    ops = _mark_ops_fn(MissionMemory(), _runner(), CrewConsole(store=ContactStore()))
    assert ops.from_waypoint(9, 90, 2000) == {"ok": False, "reason": "NO_SUCH_WAYPOINT"}


def test_mark_from_waypoint_zero_offsets_from_its_position(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    region = Region(
        name="test",
        theatre="Syria",
        centre_x=5000.0,
        centre_z=8000.0,
        half_extent_x_m=2_000_000.0,
        half_extent_z_m=2_000_000.0,
        built_at="2026-12-13",
    )
    monkeypatch.setattr(body, "load_only_region", lambda _conn: region)
    runner = _runner()
    runner.world_model_conn = cast(Any, object())
    memory = MissionMemory()
    ops = _mark_ops_fn(memory, runner, CrewConsole(store=ContactStore()))

    result = ops.from_waypoint(0, 90, 2000)

    assert result == {"ok": True, "index": 1}
    expected = offset_from_mark(5000.0, 8000.0, 90.0, 2000.0, "Syria", region)
    assert expected is not None
    entry = memory.entries[-1]
    assert isinstance(entry.payload, MarkPayload) and entry.pos is not None
    assert (entry.pos.x, entry.pos.z) == pytest.approx(expected)
    assert len(runner._mark_heights_incoming) == 1
