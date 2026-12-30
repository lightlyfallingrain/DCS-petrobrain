"""Numbered point rules through the real sandbox and shipped rule files."""

from __future__ import annotations

import io
from dataclasses import replace
from pathlib import Path
from shutil import copyfile
from typing import Any

import pytest

from belief.ai_pilot_wheel import ParkedFlightState
from belief.contacts import ContactStore
from belief.crew_console import CrewConsole
from mission_memory.mark_geometry import translate_grid
from perception.geometry import GeoPosition
from rules.actions import (
    ACTION_NAMESPACES,
    ActionContext,
    MarkActionOps,
    WaypointActionOps,
)
from rules.engine import RuleSet, run_rule
from rules.loader import DEFAULT_RULES_DIR
from rules.sandbox import RuleSandbox


class _Console(CrewConsole):
    """Copied from `test_rule_scan_mark.py`'s `_Console`, plus the
    has-the-controls state `test_rules_flight_actions.py`'s `_console`
    helper sets, so the `"flight_control"` gate on `fly_to_waypoint`
    is satisfied the same way it is there."""

    def __init__(self) -> None:
        super().__init__(store=ContactStore())
        self.output = io.StringIO()
        self.scans: list[tuple[GeoPosition, float]] = []
        self.lines: list[tuple[GeoPosition | None, GeoPosition, float]] = []
        self.parked_flight_state = replace(ParkedFlightState(), parked_active=True)
        self.flight_authority_state = replace(self.flight_authority_state, fd_mode="m2")

    def scan_point(  # type: ignore[override]
        self, point: GeoPosition, radius_m: float, now_sim: float
    ) -> dict[str, object]:
        self.scans.append((point, radius_m))
        return {"ok": True, "task_id": "T1"}

    def scan_line(  # type: ignore[override]
        self,
        start: GeoPosition | None,
        end: GeoPosition,
        half_width_m: float,
        now_sim: float,
    ) -> dict[str, object]:
        self.lines.append((start, end, half_width_m))
        return {"ok": True, "task_id": "T2"}


def _waypoint(
    altitude: float | None, *, index: int = 0, x: float = 1000.4, z: float = -2000.6
) -> dict[str, object]:
    return {
        "ok": True,
        "found": True,
        "index": index,
        "x": x,
        "z": z,
        "altitude": altitude,
        "label": None,
        "planned_altitude_m": 500,
        "planned_altitude_ref": "barometric",
        "speed_mps": 70,
        "tot": None,
        "notes": None,
        "action": None,
    }


def _waypoint_ops(
    waypoints: dict[int, dict[str, object]],
) -> WaypointActionOps:
    return WaypointActionOps(
        get=lambda index: waypoints.get(index, {"ok": True, "found": False}),
        count=lambda: {"ok": True, "count": len(waypoints)},
        fly_to=lambda _index: {"ok": False, "reason": "NOT_READY"},
    )


def _mark_ops(
    add_offset_calls: list[tuple[float, float, str | None]],
    marks: dict[int, dict[str, object]] | None = None,
) -> MarkActionOps:
    def unused(*_args: object) -> dict[str, object]:
        return {"ok": False, "reason": "NOT_READY"}

    def add_offset(x: float, z: float, label: str | None) -> dict[str, object]:
        add_offset_calls.append((x, z, label))
        return {"ok": True, "index": 4}

    return MarkActionOps(
        here=unused,
        target=unused,
        target_referent=unused,
        exists=unused,
        from_mark=unused,
        from_waypoint=unused,
        add_offset=add_offset,
        snail=unused,
        fly_to=unused,
        get=lambda index: (marks or {}).get(index, {"ok": True, "found": False}),
    )


def _run(
    rule_id: str,
    slots: dict[str, Any],
    *,
    waypoints: dict[int, dict[str, object]] | None = None,
    fly_to_result: dict[str, object] | None = None,
    flight_calls: list[tuple[float, float, str]] | None = None,
    add_offset_calls: list[tuple[float, float, str | None]] | None = None,
    marks: dict[int, dict[str, object]] | None = None,
    expect_error: bool = False,
    rules_dir: Path = DEFAULT_RULES_DIR,
) -> tuple[list[str], _Console]:
    console = _Console()

    def fly_to(x: float, z: float, label: str) -> dict[str, object]:
        if flight_calls is not None:
            flight_calls.append((x, z, label))
        return fly_to_result or {"ok": True, "heading_deg": 45, "already_there": False}

    ctx = ActionContext(
        console=console,
        mark_ops=_mark_ops(
            add_offset_calls if add_offset_calls is not None else [], marks
        ),
        waypoint_ops=_waypoint_ops(waypoints or {}),
        fly_to_location=fly_to,
        now_sim=lambda: 10.0,
        theatre=lambda: "Caucasus",
    )
    sandbox = RuleSandbox()
    rule_set = RuleSet.load(rules_dir, sandbox, ACTION_NAMESPACES, ctx)
    assert rule_id in rule_set.rules
    outcome = run_rule(rule_set, rule_id, slots, sandbox)
    assert outcome.error is expect_error, outcome.lines
    return outcome.lines, console


def test_scan_at_accepts_a_standalone_coordinate(tmp_path: Path) -> None:
    copyfile(DEFAULT_RULES_DIR / "tools.lua", tmp_path / "tools.lua")
    (tmp_path / "probe.lua").write_text(
        'local tools = require("tools")\n'
        'when.speech("probe", "scan probe", "always", function()\n'
        "  tools.scan_at(coord.dcs(1000.4, -2000.6), 120.4, 1500)\n"
        "end)\n",
        encoding="utf-8",
    )
    _, console = _run("probe", {}, rules_dir=tmp_path)
    assert len(console.scans) == 1
    position, radius = console.scans[0]
    assert (position.x, position.z, position.alt_m, radius) == (
        1000.0,
        -2001.0,
        120.0,
        1500.0,
    )


def test_scan_waypoint_zero_looks_at_ground() -> None:
    lines, console = _run(
        "scan_waypoint", {"index": 0}, waypoints={0: _waypoint(120.4)}
    )
    assert lines == ["scanning waypoint 0."]
    assert len(console.scans) == 1
    point, radius = console.scans[0]
    assert (point.x, point.z, point.alt_m, radius) == (1000.0, -2001.0, 120.0, 1000.0)


def test_scan_waypoint_missing() -> None:
    lines, console = _run("scan_waypoint", {"index": 7})
    assert lines == ["unable, no waypoint 7."]
    assert console.scans == []


def test_scan_waypoint_height_unknown() -> None:
    lines, console = _run("scan_waypoint", {"index": 0}, waypoints={0: _waypoint(None)})
    assert lines == ["unable, waypoint 0 height not known yet."]
    assert console.scans == []


@pytest.mark.parametrize("radius", [0, 60000])
def test_scan_waypoint_radius_out_of_range(radius: int) -> None:
    lines, console = _run(
        "scan_waypoint",
        {"index": 0, "radius": radius},
        waypoints={0: _waypoint(10.0)},
    )
    assert lines == ["unable, radius out of range."]
    assert console.scans == []


def test_fly_to_waypoint_turns() -> None:
    calls: list[tuple[float, float, str]] = []
    lines, _ = _run(
        "fly_to_waypoint",
        {"index": 2},
        waypoints={2: _waypoint(None, index=2)},
        flight_calls=calls,
    )
    assert len(lines) == 1
    assert "heading" in lines[0]
    # `digits(45)` reads back digit by digit ("4 5"), like `fly_to_mark`'s
    # own heading readback.
    assert lines == ["turning to waypoint 2, heading 4 5."]
    assert calls == [(1000.4, -2000.6, "waypoint 2")]


def test_fly_to_mark_uses_the_horizontal_coordinate_with_height_pending() -> None:
    calls: list[tuple[float, float, str]] = []
    lines, _ = _run(
        "fly_to_mark",
        {"index": 12},
        marks={12: _mark(None, index=12)},
        flight_calls=calls,
    )
    assert lines == ["turning to mark 1 2, heading 4 5."]
    assert calls == [(5000.0, 6000.0, "mark 12")]


def test_fly_to_waypoint_missing() -> None:
    lines, _ = _run("fly_to_waypoint", {"index": 9})
    assert lines == ["unable, no waypoint 9."]


def test_fly_to_waypoint_already_there() -> None:
    lines, _ = _run(
        "fly_to_waypoint",
        {"index": 2},
        waypoints={2: _waypoint(10.0, index=2)},
        fly_to_result={"ok": True, "heading_deg": 45, "already_there": True},
    )
    assert lines == ["over waypoint 2."]


def test_set_mark_from_waypoint_zero() -> None:
    calls: list[tuple[float, float, str | None]] = []
    lines, _ = _run(
        "set_mark_from",
        {
            "origin_kind": "waypoint",
            "origin_index": 0,
            "bearing_deg": 90,
            "distance": 2000,
        },
        waypoints={0: _waypoint(None)},
        add_offset_calls=calls,
    )
    assert lines == ["mark 4."]
    expected = translate_grid(1000.4, -2000.6, 90, 2000, "Caucasus")
    assert expected is not None and len(calls) == 1
    assert calls[0][:2] == pytest.approx(expected, abs=1e-8)
    assert calls[0][2] is None


def test_set_mark_from_missing_waypoint() -> None:
    calls: list[tuple[float, float, str | None]] = []
    lines, _ = _run(
        "set_mark_from",
        {
            "origin_kind": "waypoint",
            "origin_index": 9,
            "bearing_deg": 90,
            "distance": 2000,
        },
        add_offset_calls=calls,
    )
    assert lines == ["unable, no waypoint 9."]
    assert calls == []


@pytest.mark.parametrize("rule_id", ["set_mark_from", "fly_to_mark"])
@pytest.mark.parametrize(
    ("index", "readbacks", "expect_error"),
    [(9, ["unable, no mark 9."], False), (0, [], True)],
)
def test_mark_existence_guard(
    rule_id: str, index: int, readbacks: list[str], expect_error: bool
) -> None:
    slots = (
        {"index": index}
        if rule_id == "fly_to_mark"
        else {
            "origin_kind": "mark",
            "origin_index": index,
            "bearing_deg": 90,
            "distance": 2000,
        }
    )
    lines, _ = _run(rule_id, slots, expect_error=expect_error)
    assert lines == readbacks


def _mark(altitude: float | None, *, index: int) -> dict[str, object]:
    return {
        "ok": True,
        "found": True,
        "index": index,
        "x": 5000.0,
        "z": 6000.0,
        "altitude": altitude,
        "label": None,
        "anchor": "ownship",
    }


def test_scan_between_waypoint_and_mark() -> None:
    lines, console = _run(
        "scan_between",
        {"from_kind": "waypoint", "from_index": 2, "to_kind": "mark", "to_index": 3},
        waypoints={2: _waypoint(100.4, index=2)},
        marks={3: _mark(50.0, index=3)},
    )
    assert lines == ["scanning between waypoint 2 and mark 3."]
    assert len(console.lines) == 1
    start, end, half_width = console.lines[0]
    assert start is not None
    assert (start.x, start.z, start.alt_m) == (1000.0, -2001.0, 100.0)
    assert (end.x, end.z, end.alt_m) == (5000.0, 6000.0, 50.0)
    # No spoken width: the action's default corridor.
    assert half_width == 2000.0


def test_scan_between_spoken_width_is_full_width() -> None:
    _, console = _run(
        "scan_between",
        {
            "from_kind": "mark",
            "from_index": 3,
            "to_kind": "mark",
            "to_index": 3,
            "width": 1000,
        },
        marks={3: _mark(50.0, index=3)},
    )
    assert console.lines[0][2] == 500.0


def test_scan_between_missing_end() -> None:
    lines, console = _run(
        "scan_between",
        {"from_kind": "waypoint", "from_index": 2, "to_kind": "mark", "to_index": 4},
        waypoints={2: _waypoint(100.0, index=2)},
    )
    assert lines == ["unable, no mark 4."]
    assert console.lines == []


def test_scan_between_end_height_unknown() -> None:
    lines, console = _run(
        "scan_between",
        {"from_kind": "mark", "from_index": 3, "to_kind": "waypoint", "to_index": 2},
        waypoints={2: _waypoint(100.0, index=2)},
        marks={3: _mark(None, index=3)},
    )
    assert lines == ["unable, mark 3 height not known yet."]
    assert console.lines == []


@pytest.mark.parametrize("width", [1, 30000])
def test_scan_line_width_out_of_range(width: int) -> None:
    lines, console = _run(
        "scan_from_here",
        {"to_kind": "waypoint", "to_index": 2, "width": width},
        waypoints={2: _waypoint(100.0, index=2)},
    )
    assert lines == ["unable, width out of range."]
    assert console.lines == []


def test_scan_from_here_starts_at_ownship() -> None:
    lines, console = _run(
        "scan_from_here",
        {"to_kind": "waypoint", "to_index": 2},
        waypoints={2: _waypoint(100.0, index=2)},
    )
    assert lines == ["scanning to waypoint 2."]
    start, end, _ = console.lines[0]
    assert start is None
    assert (end.x, end.z) == (1000.0, -2001.0)


def test_scan_route_waypoint_is_the_leg_into_it() -> None:
    lines, console = _run(
        "scan_route_waypoint",
        {"index": 3},
        waypoints={
            2: _waypoint(100.0, index=2, x=0.0, z=0.0),
            3: _waypoint(200.0, index=3, x=8000.0, z=0.0),
        },
    )
    assert lines == ["scanning route to waypoint 3."]
    start, end, _ = console.lines[0]
    assert start is not None
    assert (start.x, start.z, end.x, end.z) == (0.0, 0.0, 8000.0, 0.0)


def test_scan_route_waypoint_zero_has_no_leg() -> None:
    lines, console = _run("scan_route_waypoint", {"index": 0})
    assert lines == ["unable, no leg to waypoint 0."]
    assert console.lines == []
