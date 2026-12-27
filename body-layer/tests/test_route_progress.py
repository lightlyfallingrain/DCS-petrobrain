"""BL-W19 (DCS World video game add-on): mission phase and last-reached
waypoint for Lua rules -- the gated `scan_reached`, the route tracker's
carry-over when phases arrive after the route-only reading, the held-list
tracker, the trigger edges and the two `param.*` reads."""

from __future__ import annotations

from typing import cast

from aircraft_client import AircraftLayerClient
from belief.briefing import (
    MissionReading,
    mission_reading_from_full_reading,
    mission_reading_from_route_result,
)
from belief.contacts import ContactStore
from belief.crew_console import CrewConsole
from belief.effector_sequences import EffectorTrigger
from belief.mission_phase import (
    WAYPOINT_CAPTURE_RADIUS_M,
    CompactRoutePoint,
    HeldWaypointReachedTracker,
    MissionPhaseInfo,
    MissionPhaseTracker,
    MissionUnderstandingData,
    scan_reached,
    value_arrived_edge,
)
from belief.waypoints import Waypoint
from body import (
    ConsolePerceptionRunner,
    _fire_route_progress_triggers,
    _mission_phase_name,
    _rebuild_mission_phase_tracker,
)
from perception.geometry import GeoPosition
from rules.actions import PARAMS, ActionContext

_FAR = 4 * WAYPOINT_CAPTURE_RADIUS_M


def _at(x: float) -> GeoPosition:
    return GeoPosition(x=x, z=0.0, alt_m=0.0)


# Same-base route: WP0 takeoff and WP2 landing at the base (x=0), WP1 away.
_SAME_BASE = ((0, 0.0, 0.0), (1, _FAR, 0.0), (2, 0.0, 0.0))


def _route(
    points: tuple[tuple[int, float, float], ...],
) -> tuple[CompactRoutePoint, ...]:
    return tuple(
        CompactRoutePoint(
            index=i, x=x, y=y, place_name=None, epistemic_status="FACT", basis=()
        )
        for i, x, y in points
    )


def _phase(name: str, index: int) -> MissionPhaseInfo:
    return MissionPhaseInfo(
        name=name, waypoint_index=index, epistemic_status="FACT", basis=()
    )


_PHASES = (_phase("DEPARTURE", 0), _phase("RETURN", 2))


def _tagged(value: dict[str, object]) -> dict[str, object]:
    return {"value": value, "epistemic_status": "FACT", "basis": ["mi"]}


def _full_reading(points: tuple[tuple[int, float, float], ...]) -> MissionReading:
    raw = {
        "phases": [
            _tagged({"name": p.name, "waypoint_index": p.waypoint_index})
            for p in _PHASES
        ],
        "route": [
            _tagged({"index": i, "x": x, "y": y, "place_name": "Base"})
            for i, x, y in points
        ],
        "theatre": {"value": "Syria", "epistemic_status": "FACT", "basis": []},
    }
    reading = mission_reading_from_full_reading("k", None, raw)
    assert reading is not None
    return reading


def _runner() -> ConsolePerceptionRunner:
    return ConsolePerceptionRunner(aircraft_client=cast(AircraftLayerClient, object()))


# --- scan_reached -------------------------------------------------------------


def test_coincident_later_point_is_blocked_until_departed() -> None:
    reached, departed = scan_reached(_SAME_BASE, _at(0.0), -1, False, 0, 3000.0)
    assert (reached, departed) == (0, False)


def test_departing_unblocks_and_poll_gap_still_skips() -> None:
    reached, departed = scan_reached(_SAME_BASE, _at(0.0), -1, False, 0, 3000.0)
    reached, departed = scan_reached(
        _SAME_BASE, _at(_FAR), reached, departed, 0, 3000.0
    )
    assert (reached, departed) == (1, True)
    straight = ((0, 0.0, 0.0), (1, 5000.0, 0.0), (2, 10000.0, 0.0))
    assert scan_reached(straight, _at(10000.0), -1, False, 0, 3000.0) == (2, True)


def test_no_gate_point_means_already_departed() -> None:
    assert scan_reached(_SAME_BASE, _at(0.0), -1, False, None, 3000.0) == (2, True)


# --- MissionPhaseTracker ------------------------------------------------------


def test_same_base_route_reads_departure_then_return() -> None:
    tracker = MissionPhaseTracker(
        data=MissionUnderstandingData(phases=_PHASES, route=_route(_SAME_BASE))
    )
    tracker.update(_at(0.0))
    phase = tracker.current_phase()
    assert phase is not None and phase.name == "DEPARTURE"
    tracker.update(_at(_FAR))
    tracker.update(_at(0.0))
    phase = tracker.current_phase()
    assert phase is not None and phase.name == "RETURN"


def test_route_only_then_full_reading_on_the_ramp_reads_departure() -> None:
    """P1: the real ground-start sequence on a same-base route."""
    runner = _runner()
    _rebuild_mission_phase_tracker(
        runner, mission_reading_from_route_result("k", "Syria", _SAME_BASE)
    )
    assert runner.mission_phase_tracker is not None
    runner.mission_phase_tracker.update(_at(0.0))
    _rebuild_mission_phase_tracker(runner, _full_reading(_SAME_BASE))
    runner.mission_phase_tracker.update(_at(0.0))
    assert _mission_phase_name(runner) == "departure"


def test_phases_arriving_keep_progress_made_on_the_route() -> None:
    """F4: phases after the route-only reading keep the reached index."""
    runner = _runner()
    _rebuild_mission_phase_tracker(
        runner, mission_reading_from_route_result("k", "Syria", _SAME_BASE)
    )
    assert runner.mission_phase_tracker is not None
    runner.mission_phase_tracker.update(_at(0.0))
    runner.mission_phase_tracker.update(_at(_FAR))
    _rebuild_mission_phase_tracker(runner, _full_reading(_SAME_BASE))
    assert runner.mission_phase_tracker.last_reached_waypoint_index == 1
    assert runner.mission_phase_tracker.has_departed


def test_a_different_route_starts_fresh() -> None:
    runner = _runner()
    _rebuild_mission_phase_tracker(
        runner, mission_reading_from_route_result("k", "Syria", _SAME_BASE)
    )
    assert runner.mission_phase_tracker is not None
    runner.mission_phase_tracker.update(_at(0.0))
    other = ((0, 1.0, 0.0), (1, _FAR, 0.0), (2, 0.0, 0.0))
    _rebuild_mission_phase_tracker(runner, _full_reading(other))
    assert runner.mission_phase_tracker.last_reached_waypoint_index == -1


# --- HeldWaypointReachedTracker -----------------------------------------------


def _held(points: tuple[tuple[int, float, float], ...]) -> tuple[Waypoint, ...]:
    return tuple(Waypoint(index=i, x=x, z=z, label=None) for i, x, z in points)


def test_held_list_registers_wp0_not_the_coincident_last_point() -> None:
    tracker = HeldWaypointReachedTracker()
    tracker.update(1, _held(_SAME_BASE), _at(0.0))
    assert tracker.reached() == 0
    tracker.update(1, _held(_SAME_BASE), _at(_FAR))
    tracker.update(1, _held(_SAME_BASE), _at(0.0))
    assert tracker.reached() == 2


def test_held_list_send_resets_index_and_gate() -> None:
    tracker = HeldWaypointReachedTracker()
    tracker.update(1, _held(_SAME_BASE), _at(0.0))
    tracker.update(1, _held(_SAME_BASE), _at(_FAR))
    assert tracker.reached() == 1 and tracker.departed
    # A Send while sitting on the new list's WP0, whose last point coincides.
    sent = ((0, _FAR, 0.0), (1, 0.0, 0.0), (2, _FAR, 0.0))
    tracker.update(2, _held(sent), _at(_FAR))
    assert tracker.reached() == 0 and not tracker.departed


def test_empty_held_list_reads_nil() -> None:
    tracker = HeldWaypointReachedTracker()
    tracker.update(0, (), _at(0.0))
    assert tracker.reached() is None


# --- trigger edges --------------------------------------------------------------


def test_value_arrived_edge() -> None:
    assert value_arrived_edge(None, "departure")
    assert not value_arrived_edge("departure", "departure")
    assert value_arrived_edge("departure", "return")
    assert not value_arrived_edge("return", None)
    assert value_arrived_edge(None, 0)


def test_triggers_fire_once_per_new_value_and_not_on_reset() -> None:
    runner = _runner()
    runner.last_t_sim = 1.0
    _rebuild_mission_phase_tracker(runner, _full_reading(_SAME_BASE))
    runner.waypoints.set_all(_held(_SAME_BASE))
    for _ in range(2):
        assert runner.mission_phase_tracker is not None
        runner.mission_phase_tracker.update(_at(0.0))
        generation, points = runner.waypoints.snapshot()
        runner.held_waypoint_tracker.update(generation, points, _at(0.0))
        _fire_route_progress_triggers(runner)
    assert runner.effector_state.fired == (
        EffectorTrigger.MISSION_PHASE_CHANGE,
        EffectorTrigger.WAYPOINT_REACHED,
    )
    runner.waypoints.clear()
    generation, points = runner.waypoints.snapshot()
    runner.held_waypoint_tracker.update(generation, points, _at(0.0))
    _fire_route_progress_triggers(runner)
    assert len(runner.effector_state.fired) == 2
    assert runner.trigger_seen_waypoint_reached is None


# --- param.* --------------------------------------------------------------------


def test_params_read_the_closures_and_nil_on_a_bare_context() -> None:
    bare = ActionContext(console=CrewConsole(store=ContactStore()))
    assert PARAMS["mission_phase"](bare) is None
    assert PARAMS["waypoint_reached"](bare) is None
    live = ActionContext(
        console=bare.console,
        mission_phase=lambda: "return",
        waypoint_reached=lambda: 3,
    )
    assert PARAMS["mission_phase"](live) == "return"
    assert PARAMS["waypoint_reached"](live) == 3
