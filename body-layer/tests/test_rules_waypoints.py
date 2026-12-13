"""`rules.actions.WAYPOINT_ACTIONS` (`plans/waypoints/plan.md` Stage 3)
-- the read-only `waypoint` Lua namespace, through the real sandbox
with a fake ops object (the real closures come in S3-P3)."""

from __future__ import annotations

import io
from pathlib import Path

from belief.contacts import ContactStore
from belief.crew_console import CrewConsole
from rules.actions import (
    ACTION_NAMESPACES,
    WAYPOINT_ACTIONS,
    ActionContext,
    WaypointActionOps,
)
from rules.engine import RuleSet, run_rule
from rules.sandbox import RuleSandbox

_WP0: dict[str, object] = {
    "ok": True,
    "found": True,
    "index": 0,
    "x": 1000.0,
    "z": -2000.0,
    "altitude": 312.5,
    "label": "start",
    "planned_altitude_m": 500,
    "planned_altitude_ref": "barometric",
    "speed_mps": 70,
    "tot": None,
    "notes": "hold here",
    "action": "takeoff",
}


def _console() -> CrewConsole:
    console = CrewConsole(store=ContactStore())
    console.output = io.StringIO()
    return console


def _fake_waypoint_ops() -> WaypointActionOps:
    waypoints = {0: _WP0}
    return WaypointActionOps(
        get=lambda index: waypoints.get(index, {"ok": True, "found": False}),
        count=lambda: {"ok": True, "count": len(waypoints)},
        fly_to=lambda index: {"ok": True, "heading_deg": 90, "already_there": False},
    )


def _load(
    tmp_path: Path, rule_body: str, ctx: ActionContext, sandbox: RuleSandbox
) -> RuleSet:
    (tmp_path / "r.lua").write_text(
        f'when.speech("probe_waypoint", "x", "always", function(s)\n{rule_body}\nend)\n',
        encoding="utf-8",
    )
    rule_set = RuleSet.load(tmp_path, sandbox, ACTION_NAMESPACES, ctx)
    assert rule_set.failures == ()
    return rule_set


def _run(tmp_path: Path, rule_body: str, ctx: ActionContext) -> tuple[bool, list[str]]:
    sandbox = RuleSandbox()
    rule_set = _load(tmp_path, rule_body, ctx, sandbox)
    outcome = run_rule(rule_set, "probe_waypoint", None, sandbox)
    return outcome.error, outcome.lines


def _ctx() -> ActionContext:
    return ActionContext(console=_console(), waypoint_ops=_fake_waypoint_ops())


def test_waypoint_get_returns_coord_and_fields(tmp_path: Path) -> None:
    rule_body = (
        "local w = waypoint.get(0)\n"
        "local x, z = w.coord:dcs()\n"
        'say(x .. "," .. z)\n'
        "say(w.notes)\n"
        "say(w.label)\n"
        "say(tostring(w.altitude))\n"
        "say(tostring(w.index))"
    )
    error, lines = _run(tmp_path, rule_body, _ctx())
    assert error is False
    assert lines == ["1000.0,-2000.0", "hold here", "start", "312.5", "0"]


def test_waypoint_get_missing_is_nil(tmp_path: Path) -> None:
    error, lines = _run(tmp_path, "say(tostring(waypoint.get(9)))", _ctx())
    assert error is False
    assert lines == ["nil"]


def test_waypoint_count(tmp_path: Path) -> None:
    error, lines = _run(tmp_path, "say(tostring(waypoint.count()))", _ctx())
    assert error is False
    assert lines == ["1"]


def test_waypoint_get_index_zero_allowed(tmp_path: Path) -> None:
    error, lines = _run(tmp_path, "say(tostring(waypoint.get(0).index))", _ctx())
    assert error is False
    assert lines == ["0"]


def test_waypoint_get_negative_is_a_range_error(tmp_path: Path) -> None:
    error, lines = _run(tmp_path, "local w = waypoint.get(-1)\nreturn", _ctx())
    assert error is True
    assert lines == []


def test_waypoint_without_ops_is_not_ready(tmp_path: Path) -> None:
    ctx = ActionContext(console=_console(), waypoint_ops=None)
    error, lines = _run(tmp_path, "local w = waypoint.get(0)\nreturn", ctx)
    assert error is False
    assert lines == ["Unable, not ready."]


def test_no_waypoint_write_actions() -> None:
    assert {a.name for a in WAYPOINT_ACTIONS} == {"get", "count", "fly_to"}
