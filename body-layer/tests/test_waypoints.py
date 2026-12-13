"""Tests for `belief.waypoints` -- `plans/waypoints/plan.md` Stage 1. Pure
data and parsing, no live DCS session (body-layer `CLAUDE.md`'s hard design
requirement); the thread-safety surface is exercised by its own calls under
the lock, not by racing threads."""

from __future__ import annotations

import pytest

from belief.mission_phase import CompactRoutePoint
from belief.waypoints import (
    GROUND_Y_MAX_M,
    MAX_TEXT_LEN,
    MAX_WAYPOINTS,
    Waypoint,
    WaypointList,
    parse_waypoint_batch,
    waypoints_from_route,
)


def _waypoint(index: int = 0) -> Waypoint:
    return Waypoint(index=index, x=float(index), z=float(index), label="WP")


# --- parse_waypoint_batch ---------------------------------------------------


def test_parse_valid_batch_indexes_by_position() -> None:
    points = parse_waypoint_batch(
        [
            {"x": 10.0, "z": 20.0, "label": "start"},
            {"x": 30.0, "z": 40.0, "label": "target"},
        ]
    )
    assert [point.index for point in points] == [0, 1]
    assert points[0].x == 10.0
    assert points[0].z == 20.0
    assert points[1].label == "target"
    assert all(point.ground_y is None for point in points)


def test_parse_rejects_non_list() -> None:
    with pytest.raises(ValueError, match="must be a list"):
        parse_waypoint_batch({"x": 0.0, "z": 0.0})


def test_parse_rejects_non_dict_item() -> None:
    with pytest.raises(ValueError, match="waypoint 0"):
        parse_waypoint_batch(["not a waypoint"])


def test_parse_rejects_too_many() -> None:
    with pytest.raises(ValueError, match=str(MAX_WAYPOINTS)):
        parse_waypoint_batch([{"x": 0.0, "z": 0.0}] * (MAX_WAYPOINTS + 1))


def test_parse_rejects_bool_coordinate() -> None:
    with pytest.raises(ValueError, match="waypoint 0"):
        parse_waypoint_batch([{"x": True, "z": 0.0}])


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("x", float("nan")),
        ("x", float("inf")),
        ("altitude_m", float("inf")),
    ],
)
def test_parse_rejects_nan_and_inf(field: str, value: float) -> None:
    item: dict[str, object] = {"x": 1.0, "z": 2.0}
    item[field] = value
    with pytest.raises(ValueError, match="waypoint 0"):
        parse_waypoint_batch([item])


def test_parse_rejects_bad_altitude_ref() -> None:
    with pytest.raises(ValueError, match="waypoint 0"):
        parse_waypoint_batch([{"x": 0.0, "z": 0.0, "altitude_ref": "AGL"}])


def test_parse_rejects_far_coordinate() -> None:
    with pytest.raises(ValueError, match="waypoint 0"):
        parse_waypoint_batch([{"x": 2_000_001.0, "z": 0.0}])


def test_parse_cuts_long_text() -> None:
    (point,) = parse_waypoint_batch([{"x": 0.0, "z": 0.0, "notes": "n" * 300}])
    assert point.notes is not None
    assert len(point.notes) == MAX_TEXT_LEN


def test_parse_ignores_wire_ground_y() -> None:
    (point,) = parse_waypoint_batch([{"x": 0.0, "z": 0.0, "ground_y": 5.0}])
    assert point.ground_y is None


# --- waypoints_from_route ---------------------------------------------------


def test_from_route_maps_y_to_z() -> None:
    route = [
        CompactRoutePoint(
            index=0,
            x=1.0,
            y=2.0,
            place_name="Hama",
            epistemic_status="observed",
            basis=(),
        )
    ]
    assert waypoints_from_route(route) == (
        Waypoint(index=0, x=1.0, z=2.0, label="Hama"),
    )


# --- WaypointList -----------------------------------------------------------


def test_set_all_reindexes_and_bumps_generation() -> None:
    waypoint_list = WaypointList()
    first = waypoint_list.set_all([_waypoint(7), _waypoint(3)])
    assert first == 1
    assert [point.index for point in waypoint_list.snapshot()[1]] == [0, 1]
    second = waypoint_list.set_all([_waypoint(5)])
    assert second > first


def test_clear_empties_and_bumps_generation() -> None:
    waypoint_list = WaypointList()
    generation = waypoint_list.set_all([_waypoint(0)])
    cleared = waypoint_list.clear()
    assert cleared > generation
    assert waypoint_list.count() == 0
    assert waypoint_list.snapshot() == (cleared, ())


def test_get_out_of_range_is_none() -> None:
    waypoint_list = WaypointList()
    waypoint_list.set_all([_waypoint(0)])
    assert waypoint_list.get(-1) is None
    assert waypoint_list.get(waypoint_list.count()) is None


def test_ground_height_stale_generation_ignored() -> None:
    waypoint_list = WaypointList()
    stale = waypoint_list.set_all([_waypoint(0)])
    waypoint_list.set_all([_waypoint(0)])
    assert waypoint_list.set_ground_height(stale, 0, 100.0) is False
    point = waypoint_list.get(0)
    assert point is not None
    assert point.ground_y is None


@pytest.mark.parametrize("ground_y", [float("nan"), GROUND_Y_MAX_M + 1.0])
def test_ground_height_rejects_nan_and_out_of_range(ground_y: float) -> None:
    waypoint_list = WaypointList()
    generation = waypoint_list.set_all([_waypoint(0)])
    assert waypoint_list.set_ground_height(generation, 0, ground_y) is False
    point = waypoint_list.get(0)
    assert point is not None
    assert point.ground_y is None


def test_ground_height_sets_value() -> None:
    waypoint_list = WaypointList()
    generation = waypoint_list.set_all([_waypoint(0), _waypoint(1)])
    assert waypoint_list.set_ground_height(generation, 1, 123.0) is True
    point = waypoint_list.get(1)
    assert point is not None
    assert point.ground_y == 123.0
    assert waypoint_list.snapshot()[0] == generation
