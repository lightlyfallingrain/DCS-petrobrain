"""Review, BL-21 stage 3 (follow-up on 84a32b419): `clamp_speed`/`axes_
set_speed`/`axes_set_speed_max`/`axes_step_speed`/`axes_level_flight`
(`crew_console.py`) and `decide_carried_value_speech` (`flight_authority.py`,
covered in `test_flight_authority.py`) must bound and read back speed
against the LATCHED aircraft's own `MAX_IAS_KMH_BY_TYPE` entry, not the
type-agnostic `MAX_IAS_KMH` (280). Before this fix, "speed 235" on the
Mi-8 (ceiling 220, `3d480190e`) was accepted and read back as 235 while
`Export.lua`'s `speed_goal_bounded` silently flew 220 -- a spoken number
that did not match what the aircraft did.

Video game add-on context: Petrobrain is a hobby add-on for the DCS
World flight-simulation video game; nothing here touches real hardware.
"""

from __future__ import annotations

from dataclasses import replace

from belief.aircraft_config import AircraftConfig
from belief.contacts import ContactStore
from belief.crew_console import CrewConsole
from belief.flight_control import MAX_IAS_KMH, FlightControlState


def _mi8_console() -> CrewConsole:
    console = CrewConsole(store=ContactStore())
    console.aircraft_config = AircraftConfig(type_name="Mi-8MT")
    console.flight_authority_state = replace(
        console.flight_authority_state, fd_mode="m1"
    )
    return console


def _unlatched_console() -> CrewConsole:
    console = CrewConsole(store=ContactStore())
    console.flight_authority_state = replace(
        console.flight_authority_state, fd_mode="m1"
    )
    return console


class TestAxesSetSpeedByType:
    def test_a_mi8_speed_above_220_is_clamped_and_read_back_at_220(self) -> None:
        console = _mi8_console()
        result = console.axes_set_speed(235)
        assert result == {"ok": True, "is_max": True, "speed_kmh": 220}
        assert console.flight_control_goal_transition is not None
        assert console.flight_control_goal_transition.ias_kmh == 220.0

    def test_a_mi8_speed_under_220_passes_through_not_maxed(self) -> None:
        console = _mi8_console()
        result = console.axes_set_speed(150)
        assert result == {"ok": True, "is_max": False, "speed_kmh": 150}

    def test_an_unlatched_aircraft_keeps_the_old_280_bound(self) -> None:
        console = _unlatched_console()
        result = console.axes_set_speed(235)
        assert result == {"ok": True, "is_max": False, "speed_kmh": 235}
        result = console.axes_set_speed(int(MAX_IAS_KMH) + 10)
        assert result == {"ok": True, "is_max": True, "speed_kmh": int(MAX_IAS_KMH)}


class TestAxesSetSpeedMaxByType:
    def test_a_mi8_speed_max_asks_for_220_not_280(self) -> None:
        console = _mi8_console()
        result = console.axes_set_speed_max()
        assert result == {"ok": True, "is_max": True, "speed_kmh": 220}
        assert console.flight_control_goal_transition is not None
        assert console.flight_control_goal_transition.ias_kmh == 220.0

    def test_an_unlatched_aircraft_speed_max_keeps_280(self) -> None:
        console = _unlatched_console()
        result = console.axes_set_speed_max()
        assert result == {"ok": True, "is_max": True, "speed_kmh": int(MAX_IAS_KMH)}


class TestAxesStepSpeedByType:
    def test_a_mi8_step_up_past_220_clamps_and_reads_back_220(self) -> None:
        console = _mi8_console()
        console.flight_authority_state = replace(
            console.flight_authority_state, ias_kmh=218.0
        )
        result = console.axes_step_speed(1)
        assert result["speed_kmh"] == 220
        assert result["is_max"] is True

    def test_a_mi8_step_down_well_under_220_is_not_max(self) -> None:
        console = _mi8_console()
        console.flight_authority_state = replace(
            console.flight_authority_state, ias_kmh=150.0
        )
        result = console.axes_step_speed(-1)
        assert result["is_max"] is False


class TestAxesLevelFlightByType:
    def test_a_mi8_level_flight_freezes_speed_clamped_to_220(self) -> None:
        console = _mi8_console()
        console.flight_control_state = replace(
            FlightControlState(), measured_speed=235.0
        )
        console.axes_level_flight()
        assert console.flight_control_goal_transition is not None
        assert console.flight_control_goal_transition.ias_kmh == 220.0
