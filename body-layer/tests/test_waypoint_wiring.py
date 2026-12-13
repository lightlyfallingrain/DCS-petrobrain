"""`plans/waypoints/plan.md` Stage 1 wiring in `body.py` (DCS World video
game add-on): the waypoint list is cleared at mission start, loaded from the
`.miz` route once, never overwritten after MI's Send, survives the runner's
mission reset as the same object, and each waypoint's DCS ground height
rides the mark height relay."""

from __future__ import annotations

import json
import urllib.request
from collections import deque
from types import SimpleNamespace
from typing import Any, cast

from aircraft_client import AircraftLayerClient
from belief.briefing import MissionReading
from belief.mission_phase import CompactRoutePoint
from belief.waypoints import Waypoint, WaypointList
from body import (
    ConsolePerceptionRunner,
    PendingWaypointHeight,
    _apply_mark_elevations,
    _clear_waypoints_for_mission_start,
    _compose_and_relay_terrain,
    _load_route_waypoints,
    _maybe_start_mission_briefing,
    _on_waypoints_changed,
)
from mission_memory.store import MissionMemory
from waypoint_api import WaypointApiServer


class _FakeClient:
    def __init__(self) -> None:
        self.sent: list[tuple[int, tuple[tuple[int, int], ...]]] = []
        self.answer: dict[str, object] | None = None

    def post_terrain_points(self, seq: int, points: Any) -> None:
        self.sent.append((seq, tuple(points)))

    def get_line_of_sight_latest(self) -> dict[str, object] | None:
        return self.answer


def _relay_runner() -> Any:
    return SimpleNamespace(
        last_ownship_state=SimpleNamespace(x=0.0, z=0.0, heading_true_deg=0.0),
        _terrain_seq=0,
        _terrain_sent={},
        _los_cache=None,
        _mark_heights_pending=[],
        _mark_heights_incoming=deque(),
        _terrain_mark_sent={},
        _mark_heights_answered=[],
        waypoints=WaypointList(),
        waypoints_set_this_mission=False,
    )


def _real_runner() -> ConsolePerceptionRunner:
    return ConsolePerceptionRunner(aircraft_client=cast(AircraftLayerClient, object()))


def _route_point(index: int, x: float, y: float) -> CompactRoutePoint:
    return CompactRoutePoint(
        index=index,
        x=x,
        y=y,
        place_name=f"P{index}",
        epistemic_status="observed",
        basis=(),
    )


def _reading(*points: CompactRoutePoint) -> MissionReading:
    return MissionReading(key="k", theatre="Syria", source_path=None, route=points)


def test_route_loads_once_as_wp0_to_n() -> None:
    runner = _real_runner()
    _load_route_waypoints(
        runner, _reading(_route_point(0, 1.0, 2.0), _route_point(1, 3.0, 4.0))
    )
    assert runner.waypoints.count() == 2
    wp0 = runner.waypoints.get(0)
    assert wp0 is not None and (wp0.x, wp0.z, wp0.label) == (1.0, 2.0, "P0")
    assert len(runner._mark_heights_incoming) == 2

    # A later reading (the full run arriving) never reloads.
    _load_route_waypoints(runner, _reading(_route_point(0, 9.0, 9.0)))
    assert runner.waypoints.count() == 2


def test_route_never_overwrites_a_send() -> None:
    runner = _real_runner()
    runner.waypoints.set_all([Waypoint(index=0, x=5.0, z=6.0, label="sent")])
    _on_waypoints_changed(runner, "set", 1, 1)
    _load_route_waypoints(runner, _reading(_route_point(0, 1.0, 2.0)))
    wp0 = runner.waypoints.get(0)
    assert wp0 is not None and wp0.label == "sent"


def test_send_superseded_by_mission_start_does_not_block_the_route() -> None:
    runner = _real_runner()
    generation = runner.waypoints.set_all(
        [Waypoint(index=0, x=5.0, z=6.0, label="sent")]
    )
    _clear_waypoints_for_mission_start(runner)  # lands before the callback
    _on_waypoints_changed(runner, "set", generation, 1)
    assert runner.waypoints_set_this_mission is False
    _load_route_waypoints(runner, _reading(_route_point(0, 1.0, 2.0)))
    wp0 = runner.waypoints.get(0)
    assert wp0 is not None and wp0.label == "P0"


def test_empty_or_missing_reading_loads_nothing() -> None:
    runner = _real_runner()
    _load_route_waypoints(runner, None)
    _load_route_waypoints(runner, _reading())
    assert runner.waypoints.count() == 0
    assert runner.waypoints_set_this_mission is False


def test_mission_start_clears_even_without_mi_client() -> None:
    runner = _real_runner()
    runner.waypoints.set_all([Waypoint(index=0, x=1.0, z=2.0, label=None)])
    runner.waypoints_set_this_mission = True
    _maybe_start_mission_briefing(
        runner, None, runner.briefing_state, {}, None, adopted=False
    )
    assert runner.waypoints.count() == 0
    assert runner.waypoints_set_this_mission is False


def test_mission_reset_keeps_the_same_list_object() -> None:
    runner = _real_runner()
    waypoints = runner.waypoints
    runner.waypoints_set_this_mission = True
    runner.reset_for_new_mission()
    assert runner.waypoints is waypoints
    assert runner.waypoints_set_this_mission is False


def test_waypoint_height_rides_the_relay_and_lands_in_the_list() -> None:
    runner = _relay_runner()
    client = _FakeClient()
    _load_route_waypoints(runner, _reading(_route_point(0, 1234.4, -567.6)))

    _compose_and_relay_terrain(runner, client, 1.0)  # type: ignore[arg-type]
    seq, points = client.sent[-1]
    n_grid = len(runner._terrain_sent[seq].points)
    assert points[n_grid:] == ((1234, -568),)

    client.answer = {
        "terrain": {"seq": seq, "heights": [50.0] * n_grid + [321.0]},
        "received_wall_clock_s": 0.0,
    }
    _compose_and_relay_terrain(runner, client, 2.0)  # type: ignore[arg-type]
    _apply_mark_elevations(runner, MissionMemory())
    wp0 = runner.waypoints.get(0)
    assert wp0 is not None and wp0.ground_y == 321.0


def test_height_request_for_a_cleared_list_is_dropped() -> None:
    runner = _relay_runner()
    client = _FakeClient()
    _load_route_waypoints(runner, _reading(_route_point(0, 10.0, 20.0)))
    _clear_waypoints_for_mission_start(runner)

    _compose_and_relay_terrain(runner, client, 1.0)  # type: ignore[arg-type]
    seq, points = client.sent[-1]
    assert len(points) == len(runner._terrain_sent[seq].points)
    assert runner._mark_heights_pending == []


def test_mi_send_through_the_listener_queues_heights() -> None:
    runner = _real_runner()
    server = WaypointApiServer(
        runner.waypoints,
        host="127.0.0.1",
        port=0,
        on_change=lambda op, gen, count: _on_waypoints_changed(runner, op, gen, count),
    )
    server.open()
    try:
        body = json.dumps([{"x": 1.0, "z": 2.0}, {"x": 3.0, "z": 4.0}]).encode()
        request = urllib.request.Request(
            f"http://127.0.0.1:{server.port}/waypoints",
            data=body,
            method="POST",
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(request, timeout=5) as response:
            assert json.loads(response.read()) == {"ok": True, "count": 2}
    finally:
        server.close()
    assert runner.waypoints_set_this_mission is True
    queued = list(runner._mark_heights_incoming)
    assert [type(r) for r in queued] == [PendingWaypointHeight, PendingWaypointHeight]
    assert [r.point for r in queued] == [(1, 2), (3, 4)]
