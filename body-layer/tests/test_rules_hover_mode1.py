"""BL-B144: the mode-1 hover commands in the shipped `config/rules/flight.lua`
-- the hover test, the slide, the move up or down with its stop, "hold", the
`hover-stop` trigger's lines -- and the body-layer pieces under them (the
goal request's wire fields, `hover_stop_edge`). DCS World video game add-on:
nothing here touches real hardware."""

from __future__ import annotations

from dataclasses import replace

import pytest

from belief.contacts import ContactStore
from belief.crew_console import CrewConsole
from belief.flight_authority import (
    FlightAuthorityState,
    hover_stop_edge,
    ped_notice_edge,
)
from belief.flight_control import FlightControlGoalRequest, goal_request_fields
from belief.speech import render_unable
from rules.actions import ACTION_NAMESPACES, ActionContext
from rules.engine import RuleSet, run_rule, run_trigger_handlers
from rules.loader import DEFAULT_RULES_DIR
from rules.sandbox import RuleSandbox


def _console(
    *,
    fd_mode: str = "m1",
    ground_speed_kmh: float | None = 5.0,
    hover_h: str | None = None,
    hover_v: str | None = None,
    hover_end: str | None = None,
    ped_margin_blocked: bool | None = None,
) -> tuple[CrewConsole, RuleSet, RuleSandbox]:
    console = CrewConsole(store=ContactStore())
    console.flight_authority_state = replace(
        FlightAuthorityState(),
        fd_mode=fd_mode,
        hover_h=hover_h,
        hover_v=hover_v,
        hover_end=hover_end,
    )
    console.flight_control_state = replace(
        console.flight_control_state,
        measured_ground_speed=ground_speed_kmh,
        ped_margin_blocked=ped_margin_blocked,
    )
    sandbox = RuleSandbox()
    rule_set = RuleSet.load(
        DEFAULT_RULES_DIR, sandbox, ACTION_NAMESPACES, ActionContext(console=console)
    )
    assert rule_set.failures == ()

    def runner(
        token: str, slots: dict[str, int | str] | None
    ) -> tuple[list[str], bool]:
        outcome = run_rule(rule_set, token, slots, sandbox)
        return outcome.lines, outcome.error

    console.rule_runner = runner
    console.set_enabled_rule_ids(
        frozenset(rule_set.rules),
        {rid: r.category for rid, r in rule_set.rules.items()},
    )
    return console, rule_set, sandbox


@pytest.mark.parametrize(
    "token,direction,readback",
    [
        ("hvrt_translate_left", "left", "Left."),
        ("hvrt_translate_right", "right", "Right."),
        ("hvrt_translate_forward", "forward", "Forward."),
        ("hvrt_translate_back", "back", "Back."),
    ],
)
def test_a_slide_at_hover_is_one_set_request_at_10_kmh(
    token: str, direction: str, readback: str
) -> None:
    console, _rules, _sandbox = _console()
    lines = console.handle_command(token, now_sim=0.0)
    assert lines == [readback]
    assert console.flight_control_goal_transition == FlightControlGoalRequest(
        hover_h=direction,  # type: ignore[arg-type]
        hover_kmh=10.0,
    )
    # Spoken once Lua accepts it, like every mode-1 command.
    assert console.pending_flight_readback_lines == [readback]


@pytest.mark.parametrize(
    "token,direction,readback",
    [("hvrt_step_up", "up", "Up."), ("hvrt_step_down", "down", "Down.")],
)
def test_a_move_up_or_down_is_2_mps_with_the_15_m_stop(
    token: str, direction: str, readback: str
) -> None:
    console, _rules, _sandbox = _console()
    assert console.handle_command(token, now_sim=0.0) == [readback]
    assert console.flight_control_goal_transition == FlightControlGoalRequest(
        hover_v=direction,  # type: ignore[arg-type]
        hover_mps=2.0,
        hover_stop_m=15.0,
    )


def test_not_in_hover_is_unable_and_sends_nothing() -> None:
    console, _rules, _sandbox = _console(ground_speed_kmh=25.0)
    lines = console.handle_command("hvrt_translate_left", now_sim=0.0)
    assert lines == ["Unable, not in hover."]
    assert console.flight_control_goal_transition is None
    assert console.pending_flight_readback_lines is None


def test_no_ground_speed_yet_is_not_ready() -> None:
    console, _rules, _sandbox = _console(ground_speed_kmh=None)
    assert console.handle_command("hvrt_step_up", now_sim=0.0) == [
        render_unable("NOT_READY").text
    ]
    assert console.flight_control_goal_transition is None


def test_hold_at_hover_keeps_the_spot() -> None:
    console, _rules, _sandbox = _console()
    assert console.handle_command("hvrt_hold", now_sim=0.0) == ["Holding."]
    assert console.flight_control_goal_transition == FlightControlGoalRequest(
        hover_h="hold"
    )


def test_hold_stops_a_move_even_above_hover_speed() -> None:
    console, _rules, _sandbox = _console(ground_speed_kmh=30.0, hover_v="down")
    assert console.handle_command("hvrt_hold", now_sim=0.0) == ["Holding."]
    assert console.flight_control_goal_transition == FlightControlGoalRequest(
        hover_h="hold"
    )


def test_hold_above_hover_speed_with_nothing_moving_is_unable() -> None:
    console, _rules, _sandbox = _console(ground_speed_kmh=30.0, hover_h="hold")
    assert console.handle_command("hvrt_hold", now_sim=0.0) == ["Unable, not in hover."]
    assert console.flight_control_goal_transition is None


def test_mode_2_keeps_ed_s_hvrt() -> None:
    """Parked: the rule calls ED's HVRT, never the mode-1 hover request."""
    console, _rules, _sandbox = _console(fd_mode="m2")
    console.parked_flight_state = replace(
        console.parked_flight_state, parked_active=True, ai_mode="HVR"
    )
    assert console.handle_command("hvrt_translate_left", now_sim=0.0) == ["Left."]
    assert console.ai_pilot_hvrt_transition == "left"
    assert console.flight_control_goal_transition is None


@pytest.mark.parametrize(
    "hover_end,fd_mode,hover_h,expected",
    [
        ("floor", "m1", None, ["Holding, 15 meters."]),
        ("floor", "m1", "hold", ["Holding, 15 meters."]),
        ("floor", "m1", "left", ["15 meters."]),
        ("mode", "m2", None, ["Holding."]),
        ("mode", "off", None, []),
        ("pedal", "m1", None, []),
        ("hold", "m1", "hold", []),
        ("speed", "m1", None, []),
    ],
)
def test_the_hover_stop_trigger_says_what_the_end_means(
    hover_end: str, fd_mode: str, hover_h: str | None, expected: list[str]
) -> None:
    _, rule_set, sandbox = _console(
        fd_mode=fd_mode, hover_h=hover_h, hover_end=hover_end
    )
    outcome = run_trigger_handlers(rule_set, "hover-stop", "copilot", sandbox)
    assert not outcome.error
    assert outcome.lines == expected


def test_the_hover_part_rides_the_wire_flat() -> None:
    request = FlightControlGoalRequest(hover_v="down", hover_mps=2.0, hover_stop_m=15.0)
    assert goal_request_fields(request) == {
        "hover_v": "down",
        "hover_mps": 2.0,
        "hover_stop_m": 15.0,
    }


@pytest.mark.parametrize(
    "prev_n,new_n,fires",
    [(None, 1, False), (0, 1, True), (1, 1, False), (3, 0, False), (3, 1, True)],
)
def test_hover_stop_edge_fires_once_per_end(
    prev_n: int | None, new_n: int, fires: bool
) -> None:
    prev = replace(FlightAuthorityState(), hover_end_n=prev_n)
    new = replace(FlightAuthorityState(), hover_end_n=new_n)
    assert hover_stop_edge(prev, new) is fires


@pytest.mark.parametrize(
    "prev_n,new_n,fires",
    [(None, 1, False), (0, 1, True), (1, 1, False), (3, 0, False), (3, 1, True)],
)
def test_ped_notice_edge_fires_once_per_notice(
    prev_n: int | None, new_n: int, fires: bool
) -> None:
    console, _rules, _sandbox = _console()
    prev = replace(console.flight_control_state, ped_notice_n=prev_n)
    new = replace(console.flight_control_state, ped_notice_n=new_n)
    assert ped_notice_edge(prev, new) is fires


def test_pedal_margin_blocked_refuses_a_move_up_at_once() -> None:
    console, _rules, _sandbox = _console(ped_margin_blocked=True)
    assert console.handle_command("hvrt_step_up", now_sim=0.0) == [
        "Unable, no right pedal."
    ]
    assert console.flight_control_goal_transition is None


def test_pedal_margin_blocked_does_not_refuse_a_move_down() -> None:
    console, _rules, _sandbox = _console(ped_margin_blocked=True)
    assert console.handle_command("hvrt_step_down", now_sim=0.0) == ["Down."]
    assert console.flight_control_goal_transition is not None


def test_the_hover_ped_notice_trigger_says_the_line() -> None:
    _, rule_set, sandbox = _console()
    outcome = run_trigger_handlers(rule_set, "hover-ped-notice", "copilot", sandbox)
    assert not outcome.error
    assert outcome.lines == ["Unable, no right pedal."]


def test_a_bad_direction_from_a_rule_is_an_action_file_error() -> None:
    console, _rules, _sandbox = _console()
    action = next(a for a in ACTION_NAMESPACES["flight"] if a.name == "hover_move")
    with pytest.raises(ValueError):
        action.invoke(
            ActionContext(console=console), {"direction": "sideways", "kmh": 10}
        )
    assert console.flight_control_goal_transition is None
