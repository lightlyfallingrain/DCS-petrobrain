"""`body.py`'s waypoint closures over `runner.waypoints`:
`waypoint.get/count/fly_to` and the real `mark.from_waypoint`; and the
fly-to goal's arrival line naming a waypoint. DCS World video game add-on;
waypoints are in-game positions."""

from __future__ import annotations

from dataclasses import replace
from functools import partial
from pathlib import Path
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
from mission_memory.marks import mark_here, mark_point
from mission_memory.store import MissionMemory
from perception.source import OwnshipState
from rules.actions import ACTION_NAMESPACES, ActionContext
from rules.engine import RuleOutcome, RuleSet, run_rule
from rules.loader import DEFAULT_RULES_DIR
from rules.sandbox import RuleSandbox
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


def _wire_lua_rules(
    runner: ConsolePerceptionRunner,
    console: CrewConsole,
    memory: MissionMemory,
    rules_dir: Path = DEFAULT_RULES_DIR,
) -> None:
    sandbox = RuleSandbox()
    ctx = ActionContext(
        console=console,
        mark_ops=_mark_ops_fn(memory, runner, console),
        waypoint_ops=_waypoint_ops_fn(runner, console),
        fly_to_location=partial(body._fly_to_location, runner, console),
        theatre=lambda: runner.theatre,
    )
    rules = RuleSet.load(rules_dir, sandbox, ACTION_NAMESPACES, ctx)
    assert rules.failures == ()
    console.set_enabled_rule_ids(
        frozenset(rules.rules),
        {rule.id: rule.category for rule in rules.rules.values()},
    )

    def run(token: str, slots: dict[str, int | str] | None) -> tuple[list[str], bool]:
        outcome: RuleOutcome = run_rule(rules, token, slots, sandbox)
        return outcome.lines, outcome.error

    console.rule_runner = run


@pytest.mark.parametrize("kind, index", [("mark", 1), ("waypoint", 0)])
@pytest.mark.parametrize("off_map", [False, True])
def test_spoken_offset_writes_the_exact_in_bounds_point(
    monkeypatch: pytest.MonkeyPatch, kind: str, index: int, off_map: bool
) -> None:
    x, z = 5000.25, 8000.75
    extent = 500.0 if off_map else 15000.0
    region = Region(
        name="test",
        theatre="Syria",
        centre_x=x,
        centre_z=z,
        half_extent_x_m=extent,
        half_extent_z_m=extent,
        built_at="2026-12-13",
    )
    monkeypatch.setattr(body, "load_only_region", lambda _conn: region)
    runner = _runner()
    runner.world_model_conn = cast(Any, object())
    runner.waypoints.set_all([Waypoint(index=0, x=x, z=z, label="Start")])
    memory = MissionMemory()
    source = mark_point(memory, x, z, 0.0, theatre="Syria")
    assert source.pos is not None and source.pos.y is None
    console = CrewConsole(store=ContactStore())
    _wire_lua_rules(runner, console, memory)

    lines = console.handle_command(
        "set_mark_from",
        now_sim=0.0,
        slots={
            "origin_kind": kind,
            "origin_index": index,
            "bearing_deg": 90,
            "distance": 2000,
        },
    )
    if off_map:
        assert lines == ["Unable, not on this map."]
        assert list(memory.entries) == [source]
        assert len(runner._mark_heights_incoming) == 0
        return

    assert lines == ["mark 2."]
    assert len(memory.entries) == 2
    entry = memory.entries[-1]
    expected = offset_from_mark(x, z, 90.0, 2000.0, "Syria", region)
    assert expected is not None
    assert isinstance(entry.payload, MarkPayload) and entry.payload.anchor == "offset"
    assert entry.pos is not None and entry.pos.y is None
    assert (entry.pos.x, entry.pos.z) == pytest.approx(expected, abs=1e-8, rel=0)
    assert len(runner._mark_heights_incoming) == 1


@pytest.mark.parametrize("mode", ["m1", "m2", "off"])
def test_spoken_waypoint_flight_keeps_the_coordinate_and_label(mode: str) -> None:
    runner = _with_enrichment(_runner())
    runner.waypoints.set_all([Waypoint(index=0, x=0.0, z=8000.25, label="Start")])
    console = CrewConsole(store=ContactStore())
    console.flight_authority_state = replace(
        console.flight_authority_state, fd_mode=mode
    )
    _wire_lua_rules(runner, console, MissionMemory())

    lines = console.handle_command("fly_to_waypoint", now_sim=0.0, slots={"index": 0})
    if mode == "off":
        assert lines == ["Unable, not flying."]
        assert console.mark_flight_goal is None
        return

    assert lines == ["turning to waypoint 0, heading 9 0."]
    transition = (
        console.flight_control_goal_transition
        if mode == "m1"
        else console.ai_pilot_goal_transition
    )
    assert transition is not None and transition.heading_deg == pytest.approx(90.0)
    runner.waypoints.set_all([Waypoint(index=0, x=-1.0, z=-1.0, label=None)])
    goal = console.mark_flight_goal
    assert goal is not None and goal.world_center == (0.0, 8000.25)
    assert goal.arrival_label == "waypoint 0"
    console.enrichment = EnrichmentContext(
        conn=None, theatre="Syria", ownship=_ownship(0.0, 7000.0)
    )
    assert console.drain_mark_flight(10.0) == []
    assert console.mark_flight_goal is not None
    assert console.mark_flight_goal.arrival_label == "waypoint 0"
    console.enrichment = replace(console.enrichment, ownship=_ownship(0.0, 8000.25))
    assert console.drain_mark_flight(11.0) == ["Over waypoint 0."]
    assert console.drain_mark_flight(12.0) == []


def test_spoken_mark_flight_accepts_a_coordinate_beyond_the_scan_limit() -> None:
    x, z = 2_000_100.0, 0.0
    runner = _runner()
    runner.enrichment = EnrichmentContext(
        conn=None, theatre="Syria", ownship=_ownship(x + 400.0, z)
    )
    console = CrewConsole(store=ContactStore())
    console.flight_authority_state = replace(
        console.flight_authority_state, fd_mode="m2"
    )
    memory = MissionMemory()
    mark_here(memory, x, z, 0.0, theatre=runner.theatre)
    _wire_lua_rules(runner, console, memory)

    assert console.handle_command("fly_to_mark", now_sim=1.0, slots={"index": 1}) == [
        "turning to mark 1, heading 1 8 0."
    ]
    goal = console.mark_flight_goal
    assert goal is not None and goal.world_center == (x, z)
    transition = console.ai_pilot_goal_transition
    assert transition is not None and transition.heading_deg == pytest.approx(180.0)


def test_flight_accepts_a_standalone_coordinate(tmp_path: Path) -> None:
    (tmp_path / "probe.lua").write_text(
        'when.speech("probe", "fly probe", "flight_control", function()\n'
        "  flight.fly_to(coord.dcs(0, 8000.25))\n"
        "end)\n",
        encoding="utf-8",
    )
    runner = _with_enrichment(_runner())
    console = CrewConsole(store=ContactStore())
    console.flight_authority_state = replace(
        console.flight_authority_state, fd_mode="m2"
    )
    _wire_lua_rules(runner, console, MissionMemory(), tmp_path)

    assert console.handle_command("probe", now_sim=0.0) == []
    goal = console.mark_flight_goal
    assert goal is not None and goal.world_center == (0.0, 8000.25)
    assert goal.arrival_label == "point"
