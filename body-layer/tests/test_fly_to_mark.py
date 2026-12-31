"""`CrewConsole.fly_to_mark`/`drain_mark_flight` and the fields that clear
a standing "fly to mark N".

Video game add-on context: Petrobrain is a hobby add-on for the DCS
World flight-simulation video game; a mark is an in-game map position,
nothing here touches real hardware.
"""

from __future__ import annotations

from dataclasses import replace
from typing import Any

import pytest

from belief.ai_pilot_wheel import AiPilotGoalRequest, ParkedFlightState
from belief.contacts import ContactStore
from belief.crew_console import CrewConsole
from belief.flight_control import FlightControlGoalRequest
from belief.mark_flight import MARK_FLIGHT_CPA_THRESHOLD_M, MarkFlightGoal
from body import ConsolePerceptionRunner, _apply_ai_pilot_wheel_goal
from perception.source import OwnshipState


def _console_mode2() -> CrewConsole:
    console = CrewConsole(store=ContactStore())
    console.flight_authority_state = replace(
        console.flight_authority_state, fd_mode="m2"
    )
    return console


def _console_mode1() -> CrewConsole:
    console = CrewConsole(store=ContactStore())
    console.flight_authority_state = replace(
        console.flight_authority_state, fd_mode="m1"
    )
    return console


def _ownship(x: float, z: float) -> OwnshipState:
    return OwnshipState(t_sim=0.0, x=x, z=z, alt_m=500.0, heading_true_deg=0.0)


class TestFlyToMark:
    def test_starts_the_goal_and_issues_the_first_heading_mode2(self) -> None:
        console = _console_mode2()
        ownship = _ownship(0.0, 0.0)
        result = console.fly_to_location((0.0, 1000.0), ownship, 0.0, "mark 6")
        assert result["ok"] is True
        assert result["already_there"] is False
        assert result["heading_deg"] == 90
        assert console.mark_flight_goal is not None
        assert isinstance(console.ai_pilot_goal_transition, AiPilotGoalRequest)
        assert console.ai_pilot_goal_transition.heading_deg == pytest.approx(90.0)

    def test_starts_the_goal_and_issues_the_first_heading_mode1(self) -> None:
        console = _console_mode1()
        ownship = _ownship(0.0, 0.0)
        result = console.fly_to_location((0.0, 1000.0), ownship, 0.0, "mark 6")
        assert result["ok"] is True
        assert isinstance(
            console.flight_control_goal_transition, FlightControlGoalRequest
        )
        assert console.flight_control_goal_transition.heading_deg == pytest.approx(90.0)

    def test_already_there_answers_without_starting_a_goal(self) -> None:
        console = _console_mode2()
        ownship = _ownship(0.0, MARK_FLIGHT_CPA_THRESHOLD_M - 1.0)
        result = console.fly_to_location((0.0, 0.0), ownship, 0.0, "mark 6")
        assert result == {"ok": True, "heading_deg": 0, "already_there": True}
        assert console.mark_flight_goal is None


class TestDrainMarkFlight:
    def test_true_no_op_without_a_goal(self) -> None:
        console = _console_mode2()
        assert console.drain_mark_flight(0.0) == []

    def test_speaks_over_mark_once_and_clears_the_goal(self) -> None:
        console = _console_mode2()
        console.mark_flight_goal = MarkFlightGoal(
            arrival_label="mark 6", world_center=(0.0, 0.0), min_range_m=500.0
        )
        from belief.enrichment import EnrichmentContext

        console.enrichment = EnrichmentContext(
            conn=None, theatre="Syria", ownship=_ownship(0.0, 600.0)
        )
        lines = console.drain_mark_flight(10.0)
        assert lines == ["Over mark 6."]
        assert console.mark_flight_goal is None
        # A second poll must not speak it again -- the goal is gone.
        assert console.drain_mark_flight(11.0) == []


class TestMarkFlightGoalCoMovingFields:
    """A later voice heading/turn/level-off command, or either handover,
    ends a standing "fly to mark N"."""

    def test_set_heading_clears_it(self) -> None:
        console = _console_mode2()
        console.parked_flight_state = replace(
            console.parked_flight_state, held_heading=0.0
        )
        console.mark_flight_goal = MarkFlightGoal(
            arrival_label="mark 6", world_center=(0.0, 0.0)
        )
        console.set_heading(90)
        assert console.mark_flight_goal is None

    def test_increment_ai_heading_clears_it(self) -> None:
        console = _console_mode2()
        console.parked_flight_state = replace(
            console.parked_flight_state, held_heading=0.0
        )
        console.mark_flight_goal = MarkFlightGoal(
            arrival_label="mark 6", world_center=(0.0, 0.0)
        )
        console.increment_ai_heading(10)
        assert console.mark_flight_goal is None

    def test_level_off_clears_it(self) -> None:
        console = _console_mode2()
        console.parked_flight_state = replace(
            console.parked_flight_state, held_heading=0.0
        )
        console.mark_flight_goal = MarkFlightGoal(
            arrival_label="mark 6", world_center=(0.0, 0.0)
        )
        console.level_off()
        assert console.mark_flight_goal is None

    def test_level_flight_clears_it(self) -> None:
        console = _console_mode2()
        console.parked_flight_state = replace(
            console.parked_flight_state, held_heading=0.0
        )
        console.mark_flight_goal = MarkFlightGoal(
            arrival_label="mark 6", world_center=(0.0, 0.0)
        )
        console.level_flight()
        assert console.mark_flight_goal is None

    def test_cbtm_break_clears_it(self) -> None:
        """A break turn (mode 2) must end a standing "fly to mark N" (any
        new heading or turn command ends it), not re-fight it on the next
        poll."""
        console = _console_mode2()
        console.mark_flight_goal = MarkFlightGoal(
            arrival_label="mark 6", world_center=(0.0, 0.0)
        )
        console.cbtm_break(1)
        assert console.mark_flight_goal is None

    def test_cbtm_break_away_clears_it(self) -> None:
        """Same review fix as `test_cbtm_break_clears_it`, for "break away"."""
        console = _console_mode2()
        console.mark_flight_goal = MarkFlightGoal(
            arrival_label="mark 6", world_center=(0.0, 0.0)
        )
        console.cbtm_break_away()
        assert console.mark_flight_goal is None

    def test_axes_set_heading_clears_it(self) -> None:
        console = _console_mode1()
        console.mark_flight_goal = MarkFlightGoal(
            arrival_label="mark 6", world_center=(0.0, 0.0)
        )
        console.axes_set_heading(90)
        assert console.mark_flight_goal is None

    def test_axes_increment_heading_clears_it(self) -> None:
        console = _console_mode1()
        console.flight_control_state = replace(
            console.flight_control_state, measured_heading=0.0
        )
        console.mark_flight_goal = MarkFlightGoal(
            arrival_label="mark 6", world_center=(0.0, 0.0)
        )
        console.axes_increment_heading(10)
        assert console.mark_flight_goal is None

    def test_axes_level_off_clears_it(self) -> None:
        console = _console_mode1()
        console.flight_control_state = replace(
            console.flight_control_state, measured_heading=0.0
        )
        console.mark_flight_goal = MarkFlightGoal(
            arrival_label="mark 6", world_center=(0.0, 0.0)
        )
        console.axes_level_off()
        assert console.mark_flight_goal is None

    def test_axes_level_flight_clears_it(self) -> None:
        console = _console_mode1()
        console.mark_flight_goal = MarkFlightGoal(
            arrival_label="mark 6", world_center=(0.0, 0.0)
        )
        console.axes_level_flight()
        assert console.mark_flight_goal is None

    def test_axes_turn_continuous_clears_it(self) -> None:
        console = _console_mode1()
        console.mark_flight_goal = MarkFlightGoal(
            arrival_label="mark 6", world_center=(0.0, 0.0)
        )
        console.axes_turn_continuous(1)
        assert console.mark_flight_goal is None

    def test_axes_break_turn_clears_it(self) -> None:
        """Same review fix as `test_cbtm_break_clears_it`, for mode 1's
        axes body (`flight.cbtm_break`)."""
        console = _console_mode1()
        console.flight_control_state = replace(
            console.flight_control_state, measured_heading=0.0
        )
        console.mark_flight_goal = MarkFlightGoal(
            arrival_label="mark 6", world_center=(0.0, 0.0)
        )
        console.axes_break_turn(1, 45.0)
        assert console.mark_flight_goal is None

    def test_axes_break_away_clears_it(self) -> None:
        """Same review fix as `test_cbtm_break_clears_it`, for mode 1's
        axes body (`flight.cbtm_break_away`)."""
        console = _console_mode1()
        console.flight_control_state = replace(
            console.flight_control_state, measured_heading=0.0
        )
        console.mark_flight_goal = MarkFlightGoal(
            arrival_label="mark 6", world_center=(0.0, 0.0)
        )
        console.axes_break_away(45.0)
        assert console.mark_flight_goal is None

    def test_hvrt_translate_clears_it(self) -> None:
        """Every hover command ends fly-to-mark: hovering near a mark is
        the pilot taking over the approach, the same reasoning as
        `cbtm_break`'s own clear."""
        console = _console_mode2()
        console.parked_flight_state = replace(
            console.parked_flight_state, ai_mode="HVR"
        )
        console.mark_flight_goal = MarkFlightGoal(
            arrival_label="mark 6", world_center=(0.0, 0.0)
        )
        result = console.hvrt_translate("left")
        assert result["ok"] is True
        assert console.mark_flight_goal is None

    def test_hvrt_hold_clears_it(self) -> None:
        """Same review fix as `test_hvrt_translate_clears_it`, for
        "Hold" -- both of its success paths clear the goal."""
        console = _console_mode2()
        console.parked_flight_state = replace(
            console.parked_flight_state, ai_mode="HVRT"
        )
        console.mark_flight_goal = MarkFlightGoal(
            arrival_label="mark 6", world_center=(0.0, 0.0)
        )
        result = console.hvrt_hold()
        assert result["ok"] is True
        assert console.mark_flight_goal is None

    def test_hvrt_step_clears_it(self) -> None:
        """Same review fix as `test_hvrt_translate_clears_it`, for the
        2 m HVRT altitude tap."""
        console = _console_mode2()
        console.parked_flight_state = replace(
            console.parked_flight_state, ai_mode="HVRT"
        )
        console.mark_flight_goal = MarkFlightGoal(
            arrival_label="mark 6", world_center=(0.0, 0.0)
        )
        result = console.hvrt_step("up")
        assert result["ok"] is True
        assert console.mark_flight_goal is None

    def test_i_have_controls_clears_it(self) -> None:
        console = _console_mode1()
        console.mark_flight_goal = MarkFlightGoal(
            arrival_label="mark 6", world_center=(0.0, 0.0)
        )
        console.release_controls()
        assert console.mark_flight_goal is None

    def test_mark_flight_goal_survives_park_unpark_mode_switch(self) -> None:
        """The one transition that must *not* clear it (park/unpark
        changes only the mode, never who has the controls) -- nothing in
        either mode's own switch path touches this field, so it simply
        survives by construction. Pinned here as a regression guard: a
        future mode-switch change that adds a clear here would break
        this."""
        console = _console_mode2()
        console.mark_flight_goal = MarkFlightGoal(
            arrival_label="mark 6", world_center=(0.0, 0.0)
        )
        console.flight_authority_state = replace(
            console.flight_authority_state, fd_mode="m1"
        )
        assert console.mark_flight_goal is not None


class _FakeAircraftClient:
    """A minimal `write_ai_pilot_goal`/`write_flight` double, local to
    this file rather than imported from `test_body_ai_pilot_wheel.py` --
    no existing precedent in this subproject for sharing a test double
    across test files (see that file's own `_RecordingSpeechClient`)."""

    def write_ai_pilot_goal(self, *args: Any, **kwargs: Any) -> None:
        pass

    def write_flight(self, *args: Any) -> None:
        pass


class TestHvrtTranslateEndsMarkFlight:
    """End to end: mode 2, parked, HVRT translating left, with a standing
    "fly to mark N" 2000 m out -- through the real
    `_apply_ai_pilot_wheel_goal`/`drain_mark_flight` poll-loop path.
    `drain_mark_flight`'s automatic re-issue (first poll, no
    `last_issued_heading_deg` yet, so it fires unconditionally) would
    silently end the translate; `hvrt_translate` ends the standing
    mark-flight goal at the moment the hover command starts, so the later
    drain is a no-op and the translate survives."""

    def test_translate_survives_a_standing_fly_to_mark(self) -> None:
        client = _FakeAircraftClient()
        runner = ConsolePerceptionRunner(
            aircraft_client=client,  # type: ignore[arg-type]
            last_t_sim=0.0,
            parked_flight_state=replace(
                ParkedFlightState(parked_active=True), ai_mode="HVR"
            ),
        )
        console = _console_mode2()
        console.parked_flight_state = runner.parked_flight_state
        console.mark_flight_goal = MarkFlightGoal(
            arrival_label="mark 6", world_center=(0.0, 2000.0)
        )

        result = console.hvrt_translate("left")
        assert result["ok"] is True
        assert console.mark_flight_goal is None

        _apply_ai_pilot_wheel_goal(runner, console, client)  # type: ignore[arg-type]
        goal = runner.parked_flight_state.goal
        assert goal is not None
        assert goal.hvrt_direction == "left"

        # The poll loop would hand the console the same `parked_flight_
        # state` the apply above just updated, then drain mark-flight.
        console.parked_flight_state = runner.parked_flight_state
        lines = console.drain_mark_flight(1.0)
        assert lines == []
        assert console.mark_flight_goal is None

        _apply_ai_pilot_wheel_goal(runner, console, client)  # type: ignore[arg-type]
        goal = runner.parked_flight_state.goal
        assert goal is not None
        assert goal.hvrt_direction == "left"
