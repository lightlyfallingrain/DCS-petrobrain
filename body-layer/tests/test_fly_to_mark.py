"""`[[BL-20]]`, `plans/use-marks/plan.md` D6/D8 -- `CrewConsole.
fly_to_mark`/`drain_mark_flight` and the Co-moving Fields clears.

Video game add-on context: Petrobrain is a hobby add-on for the DCS
World flight-simulation video game; a mark is an in-game map position,
nothing here touches real hardware.
"""

from __future__ import annotations

from dataclasses import replace

import pytest

from belief.ai_pilot_wheel import AiPilotGoalRequest
from belief.contacts import ContactStore
from belief.crew_console import CrewConsole
from belief.flight_control import FlightControlGoalRequest
from belief.mark_flight import MARK_FLIGHT_CPA_THRESHOLD_M, MarkFlightGoal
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
        result = console.fly_to_mark(6, (0.0, 1000.0), ownship, 0.0)
        assert result["ok"] is True
        assert result["already_there"] is False
        assert result["heading_deg"] == 90
        assert console.mark_flight_goal is not None
        assert isinstance(console.ai_pilot_goal_transition, AiPilotGoalRequest)
        assert console.ai_pilot_goal_transition.heading_deg == pytest.approx(90.0)

    def test_starts_the_goal_and_issues_the_first_heading_mode1(self) -> None:
        console = _console_mode1()
        ownship = _ownship(0.0, 0.0)
        result = console.fly_to_mark(6, (0.0, 1000.0), ownship, 0.0)
        assert result["ok"] is True
        assert isinstance(
            console.flight_control_goal_transition, FlightControlGoalRequest
        )
        assert console.flight_control_goal_transition.heading_deg == pytest.approx(90.0)

    def test_already_there_answers_without_starting_a_goal(self) -> None:
        console = _console_mode2()
        ownship = _ownship(0.0, MARK_FLIGHT_CPA_THRESHOLD_M - 1.0)
        result = console.fly_to_mark(6, (0.0, 0.0), ownship, 0.0)
        assert result == {"ok": True, "heading_deg": 0, "already_there": True}
        assert console.mark_flight_goal is None


class TestDrainMarkFlight:
    def test_true_no_op_without_a_goal(self) -> None:
        console = _console_mode2()
        assert console.drain_mark_flight(0.0) == []

    def test_speaks_over_mark_once_and_clears_the_goal(self) -> None:
        console = _console_mode2()
        console.mark_flight_goal = MarkFlightGoal(
            mark_index=6, world_center=(0.0, 0.0), min_range_m=500.0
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
    ends a standing "fly to mark N" (the plan's own Co-moving Fields
    table)."""

    def test_set_heading_clears_it(self) -> None:
        console = _console_mode2()
        console.parked_flight_state = replace(
            console.parked_flight_state, held_heading=0.0
        )
        console.mark_flight_goal = MarkFlightGoal(mark_index=6, world_center=(0.0, 0.0))
        console.set_heading(90)
        assert console.mark_flight_goal is None

    def test_increment_ai_heading_clears_it(self) -> None:
        console = _console_mode2()
        console.parked_flight_state = replace(
            console.parked_flight_state, held_heading=0.0
        )
        console.mark_flight_goal = MarkFlightGoal(mark_index=6, world_center=(0.0, 0.0))
        console.increment_ai_heading(10)
        assert console.mark_flight_goal is None

    def test_level_off_clears_it(self) -> None:
        console = _console_mode2()
        console.parked_flight_state = replace(
            console.parked_flight_state, held_heading=0.0
        )
        console.mark_flight_goal = MarkFlightGoal(mark_index=6, world_center=(0.0, 0.0))
        console.level_off()
        assert console.mark_flight_goal is None

    def test_level_flight_clears_it(self) -> None:
        console = _console_mode2()
        console.parked_flight_state = replace(
            console.parked_flight_state, held_heading=0.0
        )
        console.mark_flight_goal = MarkFlightGoal(mark_index=6, world_center=(0.0, 0.0))
        console.level_flight()
        assert console.mark_flight_goal is None

    def test_cbtm_break_clears_it(self) -> None:
        """Review fix, `plans/use-marks/review-fly.md` Required Fix 1 --
        a break turn (mode 2) must end a standing "fly to mark N" (E10:
        any new heading or turn command ends it), not re-fight it on the
        next poll."""
        console = _console_mode2()
        console.mark_flight_goal = MarkFlightGoal(mark_index=6, world_center=(0.0, 0.0))
        console.cbtm_break(1)
        assert console.mark_flight_goal is None

    def test_cbtm_break_away_clears_it(self) -> None:
        """Same review fix as `test_cbtm_break_clears_it`, for "break away"."""
        console = _console_mode2()
        console.mark_flight_goal = MarkFlightGoal(mark_index=6, world_center=(0.0, 0.0))
        console.cbtm_break_away()
        assert console.mark_flight_goal is None

    def test_axes_set_heading_clears_it(self) -> None:
        console = _console_mode1()
        console.mark_flight_goal = MarkFlightGoal(mark_index=6, world_center=(0.0, 0.0))
        console.axes_set_heading(90)
        assert console.mark_flight_goal is None

    def test_axes_increment_heading_clears_it(self) -> None:
        console = _console_mode1()
        console.flight_control_state = replace(
            console.flight_control_state, measured_heading=0.0
        )
        console.mark_flight_goal = MarkFlightGoal(mark_index=6, world_center=(0.0, 0.0))
        console.axes_increment_heading(10)
        assert console.mark_flight_goal is None

    def test_axes_level_off_clears_it(self) -> None:
        console = _console_mode1()
        console.flight_control_state = replace(
            console.flight_control_state, measured_heading=0.0
        )
        console.mark_flight_goal = MarkFlightGoal(mark_index=6, world_center=(0.0, 0.0))
        console.axes_level_off()
        assert console.mark_flight_goal is None

    def test_axes_level_flight_clears_it(self) -> None:
        console = _console_mode1()
        console.mark_flight_goal = MarkFlightGoal(mark_index=6, world_center=(0.0, 0.0))
        console.axes_level_flight()
        assert console.mark_flight_goal is None

    def test_axes_turn_continuous_clears_it(self) -> None:
        console = _console_mode1()
        console.mark_flight_goal = MarkFlightGoal(mark_index=6, world_center=(0.0, 0.0))
        console.axes_turn_continuous(1)
        assert console.mark_flight_goal is None

    def test_axes_break_turn_clears_it(self) -> None:
        """Same review fix as `test_cbtm_break_clears_it`, for mode 1's
        axes body (`flight.cbtm_break`)."""
        console = _console_mode1()
        console.flight_control_state = replace(
            console.flight_control_state, measured_heading=0.0
        )
        console.mark_flight_goal = MarkFlightGoal(mark_index=6, world_center=(0.0, 0.0))
        console.axes_break_turn(1, 45.0)
        assert console.mark_flight_goal is None

    def test_axes_break_away_clears_it(self) -> None:
        """Same review fix as `test_cbtm_break_clears_it`, for mode 1's
        axes body (`flight.cbtm_break_away`)."""
        console = _console_mode1()
        console.flight_control_state = replace(
            console.flight_control_state, measured_heading=0.0
        )
        console.mark_flight_goal = MarkFlightGoal(mark_index=6, world_center=(0.0, 0.0))
        console.axes_break_away(45.0)
        assert console.mark_flight_goal is None

    def test_i_have_controls_clears_it(self) -> None:
        console = _console_mode1()
        console.mark_flight_goal = MarkFlightGoal(mark_index=6, world_center=(0.0, 0.0))
        console.release_controls()
        assert console.mark_flight_goal is None

    def test_mark_flight_goal_survives_park_unpark_mode_switch(self) -> None:
        """The one transition that must *not* clear it (Decision 24,
        U5: park/unpark changes only the mode, never who has the
        controls) -- nothing in either mode's own switch path touches
        this field, so it simply survives by construction. Pinned here
        as a regression guard: a future mode-switch change that adds a
        clear here would break this."""
        console = _console_mode2()
        console.mark_flight_goal = MarkFlightGoal(mark_index=6, world_center=(0.0, 0.0))
        console.flight_authority_state = replace(
            console.flight_authority_state, fd_mode="m1"
        )
        assert console.mark_flight_goal is not None
