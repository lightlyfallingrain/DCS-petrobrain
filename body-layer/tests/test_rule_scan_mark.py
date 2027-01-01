"""`config/rules/marks.lua`'s "scan mark N [radius <distance>]" rule,
through the real sandbox and the shipped rule file."""

from __future__ import annotations

import io
from collections.abc import Callable
from typing import Any

import pytest

from belief.ai_pilot_wheel import ParkedFlightState
from belief.aircraft_config import AircraftConfig, load_aircraft_config
from belief.contacts import ContactStore
from belief.crew_console import CrewConsole
from belief.flight_authority import FlightAuthorityState
from perception.geometry import GeoPosition
from rules.actions import ACTION_NAMESPACES, ActionContext, MarkActionOps
from rules.engine import RuleSet, run_rule
from rules.loader import DEFAULT_RULES_DIR
from rules.sandbox import RuleSandbox


class _Console(CrewConsole):
    def __init__(self) -> None:
        super().__init__(store=ContactStore())
        self.output = io.StringIO()
        self.scans: list[tuple[GeoPosition, float]] = []

    def scan_point(  # type: ignore[override]
        self, point: GeoPosition, radius_m: float, now_sim: float
    ) -> dict[str, object]:
        self.scans.append((point, radius_m))
        return {"ok": True, "task_id": "T1"}


def _mark_ops(marks: dict[int, dict[str, object]]) -> MarkActionOps:
    def unused(*_args: object) -> dict[str, object]:
        return {"ok": False, "reason": "NOT_READY"}

    return MarkActionOps(
        here=unused,
        target=unused,
        target_referent=unused,
        exists=unused,
        snail=unused,
        add=unused,
        get=lambda index: marks.get(index, {"ok": True, "found": False}),
        count=lambda: {"ok": True, "count": len(marks)},
    )


def _mark(altitude: float | None) -> dict[str, object]:
    return {
        "ok": True,
        "found": True,
        "index": 3,
        "x": 1000.4,
        "z": -2000.6,
        "altitude": altitude,
        "label": None,
        "anchor": "ownship",
    }


def _observ_ready(console: CrewConsole) -> None:
    console.sight_phase_is_sighting = True
    console.sight_aligned = True


def _run(
    marks: dict[int, dict[str, object]],
    slots: dict[str, Any],
    setup: Callable[[CrewConsole], None] = _observ_ready,
    aircraft_type: str | None = "Mi-24P",
) -> tuple[list[str], _Console]:
    console = _Console()
    if aircraft_type is not None:
        console.aircraft_config = load_aircraft_config(aircraft_type)
    setup(console)
    ctx = ActionContext(
        console=console,
        mark_ops=_mark_ops(marks),
        now_sim=lambda: 10.0,
        theatre=lambda: "Caucasus",
    )
    sandbox = RuleSandbox()
    rule_set = RuleSet.load(DEFAULT_RULES_DIR, sandbox, ACTION_NAMESPACES, ctx)
    assert "scan_mark" in rule_set.rules
    outcome = run_rule(rule_set, "scan_mark", slots, sandbox)
    assert outcome.error is False, outcome.lines
    return outcome.lines, console


def test_scan_mark_default_radius() -> None:
    lines, console = _run({3: _mark(312.6)}, {"index": 3})
    assert lines == ["scanning mark 3."]
    assert len(console.scans) == 1
    point, radius = console.scans[0]
    assert (point.x, point.z, point.alt_m, radius) == (1000.0, -2001.0, 313.0, 1000.0)


def test_scan_mark_with_radius() -> None:
    lines, console = _run({3: _mark(312.6)}, {"index": 3, "radius": 1500})
    assert lines == ["scanning mark 3."]
    assert console.scans[0][1] == 1500.0


def test_scan_mark_no_such_mark() -> None:
    lines, console = _run({}, {"index": 7})
    assert lines == ["unable, no mark 7."]
    assert console.scans == []


@pytest.mark.parametrize("index", [0, 10000])
def test_scan_mark_index_out_of_range_is_no_such_mark(index: int) -> None:
    lines, _ = _run({}, {"index": index})
    assert lines[0].startswith("unable, no mark")


def test_scan_mark_waits_for_the_height() -> None:
    lines, console = _run({3: _mark(None)}, {"index": 3})
    assert lines == ["unable, mark 3 height not known yet."]
    assert console.scans == []


@pytest.mark.parametrize("radius", [0, 60000])
def test_scan_mark_radius_out_of_range(radius: int) -> None:
    lines, console = _run({3: _mark(10.0)}, {"index": 3, "radius": radius})
    assert lines == ["unable, radius out of range."]
    assert console.scans == []


# -- "Recommend observ on." with OBSERV off ------------------------------------


def _observ_off(console: CrewConsole) -> None:
    pass


def _observ_commanded(console: CrewConsole) -> None:
    console.observ_transition = "on"


def _player_in_operator_seat(console: CrewConsole) -> None:
    console.parked_flight_state = ParkedFlightState(player_seat="operator")


def _petrovich_flying(console: CrewConsole) -> None:
    console.flight_authority_state = FlightAuthorityState(fd_mode="m2")


def test_scan_mark_observ_off_recommends_observ_on() -> None:
    lines, console = _run({3: _mark(312.6)}, {"index": 3}, _observ_off)
    assert lines == ["scanning mark 3. Recommend observ on."]
    assert len(console.scans) == 1
    # A recommendation, not a question: nothing waits for yes/no.
    assert console._pending_confirmation is None


@pytest.mark.parametrize("aircraft_type", [None, "Mi-8MT"])
def test_scan_mark_without_observ_still_scans(aircraft_type: str | None) -> None:
    lines, console = _run({3: _mark(312.6)}, {"index": 3}, _observ_off, aircraft_type)
    assert lines == ["scanning mark 3."]
    assert len(console.scans) == 1


def test_scan_mark_with_mi_24p_profile_missing_the_sight() -> None:
    def no_equipment(console: CrewConsole) -> None:
        console.aircraft_config = AircraftConfig("Mi-24P")

    lines, console = _run({3: _mark(312.6)}, {"index": 3}, no_equipment)
    assert lines == ["scanning mark 3."]
    assert len(console.scans) == 1


def test_scan_mark_observ_aligning_no_recommendation() -> None:
    lines, _ = _run({3: _mark(312.6)}, {"index": 3}, _observ_commanded)
    assert lines == ["scanning mark 3."]


@pytest.mark.parametrize("setup", [_player_in_operator_seat, _petrovich_flying])
def test_scan_mark_no_recommendation_where_observ_cannot_help(
    setup: Callable[[CrewConsole], None],
) -> None:
    lines, console = _run({3: _mark(312.6)}, {"index": 3}, setup)
    assert lines == ["scanning mark 3."]
    assert len(console.scans) == 1


def test_scan_mark_height_unknown_never_recommends() -> None:
    lines, _ = _run({3: _mark(None)}, {"index": 3}, _observ_off)
    assert lines == ["unable, mark 3 height not known yet."]
