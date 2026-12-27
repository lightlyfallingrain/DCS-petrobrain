"""`rules.actions.POINT_ACTIONS` -- `point.scan` (naked eye + binoculars,
a standing `scan_point` task) and `point.sight` (the 9K113 bounded look on
the same ground box), run through the real sandbox."""

from __future__ import annotations

import io
from pathlib import Path

from belief.contacts import ContactStore
from belief.crew_console import CrewConsole
from belief.optic_policy import BoundedSightLook
from belief.tasks import TaskStore
from perception.geometry import GeoPosition
from rules.actions import ACTION_NAMESPACES, ActionContext
from rules.engine import RuleSet, run_rule
from rules.sandbox import RuleSandbox


def _console() -> CrewConsole:
    console = CrewConsole(store=ContactStore(), tasks=TaskStore())
    console.output = io.StringIO()
    console.on_ground = False
    return console


def _run(tmp_path: Path, rule_body: str, ctx: ActionContext) -> tuple[list[str], bool]:
    (tmp_path / "r.lua").write_text(
        f'when.speech("probe_point", "x", "always", function(s)\n{rule_body}\nend)\n',
        encoding="utf-8",
    )
    sandbox = RuleSandbox()
    rule_set = RuleSet.load(tmp_path, sandbox, ACTION_NAMESPACES, ctx)
    assert rule_set.failures == ()
    outcome = run_rule(rule_set, "probe_point", None, sandbox)
    return outcome.lines, outcome.error


def test_point_scan_registers_a_scan_point_task(tmp_path: Path) -> None:
    console = _console()
    ctx = ActionContext(console=console, now_sim=lambda: 12.0)

    lines, error = _run(
        tmp_path, 'point.scan(4000, -2500, 180, 1000)\nsay("scanning.")', ctx
    )

    assert error is False
    assert lines == ["scanning."]
    assert console.tasks is not None
    (task,) = console.tasks.tasks
    assert task.kind == "scan_point"
    assert task.point == GeoPosition(x=4000.0, z=-2500.0, alt_m=180.0)
    assert task.radius_m == 1000.0
    assert task.created_sim == 12.0


def test_point_scan_without_a_clock_is_not_ready(tmp_path: Path) -> None:
    ctx = ActionContext(console=_console())

    lines, error = _run(tmp_path, 'point.scan(0, 0, 0, 500)\nsay("no.")', ctx)

    assert error is False
    assert lines == ["Unable, not ready."]


def test_point_scan_rejects_an_out_of_bounds_radius(tmp_path: Path) -> None:
    console = _console()
    ctx = ActionContext(console=console, now_sim=lambda: 0.0)

    _, error = _run(tmp_path, "point.scan(0, 0, 0, 0)", ctx)

    assert error is True
    assert console.tasks is not None
    assert console.tasks.tasks == []


def test_point_sight_starts_a_ground_point_bounded_look(tmp_path: Path) -> None:
    console = _console()
    console.sight_phase_is_sighting = True
    console.sight_aligned = True
    ctx = ActionContext(console=console, now_sim=lambda: 0.0)

    lines, error = _run(
        tmp_path, 'point.sight(4000, 0, 0, 1000, "the bridge")\nsay("bridge.")', ctx
    )

    assert error is False
    assert lines == ["bridge."]
    look = console.point_request_transition
    assert isinstance(look, BoundedSightLook)
    assert look.point == GeoPosition(x=4000.0, z=0.0, alt_m=0.0)
    assert look.radius_m == 1000.0
    assert look.label == "the bridge"


def test_point_sight_refuses_while_observ_is_off(tmp_path: Path) -> None:
    console = _console()
    ctx = ActionContext(console=console, now_sim=lambda: 0.0)

    lines, error = _run(tmp_path, 'point.sight(4000, 0, 0, 1000)\nsay("no.")', ctx)

    assert error is False
    assert lines == ["Unable, guidance unit not ready."]
    assert console.point_request_transition is None


def test_point_scan_line_registers_a_line_task(tmp_path: Path) -> None:
    console = _console()
    ctx = ActionContext(console=console, now_sim=lambda: 3.0)

    lines, error = _run(
        tmp_path,
        'point.scan_line(0, 0, 10, 4000, 2000, 20, 750)\nsay("scanning.")',
        ctx,
    )

    assert error is False
    assert lines == ["scanning."]
    assert console.tasks is not None
    (task,) = console.tasks.tasks
    assert task.kind == "scan_point"
    assert task.line_start == GeoPosition(x=0.0, z=0.0, alt_m=10.0)
    assert task.point == GeoPosition(x=4000.0, z=2000.0, alt_m=20.0)
    assert task.radius_m == 750.0
    assert task.line_from_ownship is False


def test_point_scan_from_here_defaults_the_corridor(tmp_path: Path) -> None:
    from belief.tools import BETWEEN_CORRIDOR_HALF_WIDTH_M

    console = _console()
    ctx = ActionContext(console=console, now_sim=lambda: 3.0)

    _, error = _run(tmp_path, "point.scan_from_here(4000, 0, 0)", ctx)

    assert error is False
    assert console.tasks is not None
    (task,) = console.tasks.tasks
    assert task.line_from_ownship is True
    assert task.line_start is None
    assert task.radius_m == BETWEEN_CORRIDOR_HALF_WIDTH_M


def test_point_scan_line_on_the_ground_is_unable(tmp_path: Path) -> None:
    console = _console()
    console.on_ground = True
    ctx = ActionContext(console=console, now_sim=lambda: 3.0)

    lines, error = _run(
        tmp_path, 'point.scan_line(0, 0, 0, 10, 10, 0)\nsay("no.")', ctx
    )

    assert error is False
    assert lines == ["Unable, on the ground."]
    assert console.tasks is not None
    assert console.tasks.tasks == []
