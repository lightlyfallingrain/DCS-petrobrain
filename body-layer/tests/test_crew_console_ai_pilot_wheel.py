"""`CrewConsole`'s mode-2 dispatch.

"Turn left/right NN" and every other flight command (`level_flight`/
`turn_heading`/`set_speed`/`speed_step`/`set_altitude`/`altitude_step`/
`hold_altitude`/`level_off`, and HVRT translate/hold/step) are rules
(`config/rules/flight.lua`, `[[BL-17]]`); their differential pins live in
`test_rules_flight_actions.py`, which dispatches through the real gate and
the real shipped `flight.lua`, not a static token. What remains here is
`TestIncrementAiHeading` (the extracted action `turn_heading_relative`
calls) and `TestDrainAiPilotWheelSpeech` (the "mode_blocked" readback,
never a command token at all)."""

from __future__ import annotations

from dataclasses import replace

import pytest

from belief.ai_pilot_wheel import AiPilotGoalRequest, ParkedFlightState
from belief.contacts import ContactStore
from belief.crew_console import CrewConsole


def _console(**state_fields: object) -> CrewConsole:
    console = CrewConsole(store=ContactStore())
    console.parked_flight_state = replace(ParkedFlightState(), **state_fields)
    return console


class TestIncrementAiHeading:
    """Rule "turn left/right NN" (`config/rules/flight.lua`'s
    `turn_heading_relative`, dispatched through `enabled_rule_ids`/
    `_handle_rule`) calls `CrewConsole.increment_ai_heading` directly --
    `test_rules_flight_actions.py` pins the rule end to end; these three
    are the unit-level tests of the extracted method. The third test below
    pins that calling it directly without a held heading is a precondition
    violation, not a degrade."""

    def test_turns_right_from_the_held_heading(self) -> None:
        console = _console(held_heading=10.0)
        result = console.increment_ai_heading(20)
        assert result == {"ok": True, "reason": None}
        assert console.ai_pilot_goal_transition == AiPilotGoalRequest(
            param="heading", heading_deg=30.0
        )

    def test_turns_left_from_the_held_heading(self) -> None:
        console = _console(held_heading=10.0)
        result = console.increment_ai_heading(-20)
        assert result == {"ok": True, "reason": None}
        assert console.ai_pilot_goal_transition == AiPilotGoalRequest(
            param="heading", heading_deg=350.0
        )

    def test_asserts_the_precondition_the_gate_now_owns(self) -> None:
        """The `"flight_control_heading"` category gate owns the "no held
        heading" precondition for the whole category (the gate only ever
        reaches `PASS`, and thus calls this method at all, once
        `held_heading is not None`), so `increment_ai_heading` has no
        `current is None` degrade of its own. Calling this method directly
        with no held heading, bypassing the gate the way this unit test
        does, is a precondition violation the method asserts rather than
        degrades -- the real "unable, not flying" case is
        `test_rules_flight_actions.py`'s own gate-level tests."""
        console = _console()
        with pytest.raises(AssertionError):
            console.increment_ai_heading(-20)


class TestDrainAiPilotWheelSpeech:
    """`"mode_blocked"`'s own spoken line -- edge-triggered, once per
    exhausted attempt."""

    def test_speaks_once_when_mode_blocked_first_appears(self) -> None:
        console = _console(lua_goal_progress="mode_blocked")
        lines = console.drain_ai_pilot_wheel_speech(now_sim=0.0)
        assert lines == ["Unable, not ready."]

    def test_does_not_repeat_while_still_blocked(self) -> None:
        console = _console(lua_goal_progress="mode_blocked")
        console.drain_ai_pilot_wheel_speech(now_sim=0.0)
        lines = console.drain_ai_pilot_wheel_speech(now_sim=0.2)
        assert lines == []

    def test_speaks_again_after_a_fresh_exhaustion(self) -> None:
        console = _console(lua_goal_progress="mode_blocked")
        console.drain_ai_pilot_wheel_speech(now_sim=0.0)
        console.parked_flight_state = replace(
            console.parked_flight_state, lua_goal_progress="pressing"
        )
        console.drain_ai_pilot_wheel_speech(now_sim=0.2)
        console.parked_flight_state = replace(
            console.parked_flight_state, lua_goal_progress="mode_blocked"
        )
        lines = console.drain_ai_pilot_wheel_speech(now_sim=0.4)
        assert lines == ["Unable, not ready."]

    def test_silent_outside_mode_blocked(self) -> None:
        console = _console(lua_goal_progress="pressing")
        lines = console.drain_ai_pilot_wheel_speech(now_sim=0.0)
        assert lines == []
