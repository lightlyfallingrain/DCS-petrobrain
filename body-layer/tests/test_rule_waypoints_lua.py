"""`config/rules/waypoints.lua` (`plans/waypoints/plan.md` Stage 3,
`[[BL-B143]]`) and `marks.lua`'s `set_mark_from` waypoint branch,
through the real sandbox and the shipped rule files, with fake
mark/waypoint ops (the real closures come in S3-P3)."""

from __future__ import annotations

import io
from dataclasses import replace
from typing import Any

import pytest

from belief.ai_pilot_wheel import ParkedFlightState
from belief.contacts import ContactStore
from belief.crew_console import CrewConsole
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
        self.parked_flight_state = replace(ParkedFlightState(), parked_active=True)
        self.flight_authority_state = replace(self.flight_authority_state, fd_mode="m2")

    def scan_point(  # type: ignore[override]
        self, point: GeoPosition, radius_m: float, now_sim: float
    ) -> dict[str, object]:
        self.scans.append((point, radius_m))
        return {"ok": True, "task_id": "T1"}


def _waypoint(altitude: float | None, *, index: int = 0) -> dict[str, object]:
    return {
        "ok": True,
        "found": True,
        "index": index,
        "x": 1000.4,
        "z": -2000.6,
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
    *,
    fly_to_result: dict[str, object] | None = None,
) -> WaypointActionOps:
    return WaypointActionOps(
        get=lambda index: waypoints.get(index, {"ok": True, "found": False}),
        count=lambda: {"ok": True, "count": len(waypoints)},
        fly_to=lambda index: (
            fly_to_result or {"ok": True, "heading_deg": 45, "already_there": False}
        ),
    )


def _mark_ops(
    from_waypoint_calls: list[tuple[int, int, int]],
) -> MarkActionOps:
    def unused(*_args: object) -> dict[str, object]:
        return {"ok": False, "reason": "NOT_READY"}

    def from_waypoint(
        origin_index: int, bearing_deg: int, distance_m: int
    ) -> dict[str, object]:
        from_waypoint_calls.append((origin_index, bearing_deg, distance_m))
        return {"ok": True, "index": 4}

    return MarkActionOps(
        here=unused,
        target=unused,
        target_referent=unused,
        exists=unused,
        from_mark=unused,
        from_waypoint=from_waypoint,
        snail=unused,
        fly_to=unused,
    )


def _run(
    rule_id: str,
    slots: dict[str, Any],
    *,
    waypoints: dict[int, dict[str, object]] | None = None,
    fly_to_result: dict[str, object] | None = None,
    from_waypoint_calls: list[tuple[int, int, int]] | None = None,
) -> tuple[list[str], _Console]:
    console = _Console()
    ctx = ActionContext(
        console=console,
        mark_ops=_mark_ops(
            from_waypoint_calls if from_waypoint_calls is not None else []
        ),
        waypoint_ops=_waypoint_ops(waypoints or {}, fly_to_result=fly_to_result),
        now_sim=lambda: 10.0,
        theatre=lambda: "Caucasus",
    )
    sandbox = RuleSandbox()
    rule_set = RuleSet.load(DEFAULT_RULES_DIR, sandbox, ACTION_NAMESPACES, ctx)
    assert rule_id in rule_set.rules
    outcome = run_rule(rule_set, rule_id, slots, sandbox)
    assert outcome.error is False, outcome.lines
    return outcome.lines, console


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
    lines, _ = _run(
        "fly_to_waypoint",
        {"index": 2},
        waypoints={2: _waypoint(10.0, index=2)},
        fly_to_result={"ok": True, "heading_deg": 45, "already_there": False},
    )
    assert len(lines) == 1
    assert "heading" in lines[0]
    # `digits(45)` reads back digit by digit ("4 5"), like `fly_to_mark`'s
    # own heading readback.
    assert lines == ["turning to waypoint 2, heading 4 5."]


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
    calls: list[tuple[int, int, int]] = []
    lines, _ = _run(
        "set_mark_from",
        {
            "origin_kind": "waypoint",
            "origin_index": 0,
            "bearing_deg": 90,
            "distance": 2000,
        },
        waypoints={0: _waypoint(120.4)},
        from_waypoint_calls=calls,
    )
    assert lines == ["mark 4."]
    assert calls == [(0, 90, 2000)]


def test_set_mark_from_missing_waypoint() -> None:
    calls: list[tuple[int, int, int]] = []
    lines, _ = _run(
        "set_mark_from",
        {
            "origin_kind": "waypoint",
            "origin_index": 9,
            "bearing_deg": 90,
            "distance": 2000,
        },
        from_waypoint_calls=calls,
    )
    assert lines == ["unable, no waypoint 9."]
    assert calls == []
