"""`belief.mark_flight.decide_mark_flight`.

Video game add-on context: Petrobrain is a hobby add-on for the DCS
World flight-simulation video game; a mark is an in-game map position,
nothing here touches real hardware.
"""

from __future__ import annotations

import pytest

from belief.mark_flight import (
    MARK_FLIGHT_CPA_THRESHOLD_M,
    MarkFlightGoal,
    decide_mark_flight,
)
from perception.source import OwnshipState


def _ownship(x: float, z: float, heading_true_deg: float = 0.0) -> OwnshipState:
    return OwnshipState(
        t_sim=0.0, x=x, z=z, alt_m=500.0, heading_true_deg=heading_true_deg
    )


class TestDecideMarkFlight:
    def test_turns_toward_the_mark_on_first_poll(self) -> None:
        """Mark due east of ownship -- the issued heading is 90 deg."""
        goal = MarkFlightGoal(arrival_label="mark 6", world_center=(0.0, 1000.0))
        ownship = _ownship(0.0, 0.0)
        new_goal, heading, says = decide_mark_flight(ownship, goal, 0.0)
        assert says is None
        assert heading == pytest.approx(90.0, abs=1e-6)
        assert new_goal is not None
        assert new_goal.last_issued_heading_deg == pytest.approx(90.0, abs=1e-6)

    def test_reissues_only_past_the_deadband(self) -> None:
        goal = MarkFlightGoal(
            arrival_label="mark 6",
            world_center=(0.0, 1000.0),
            last_issued_heading_deg=90.0,
        )
        # Ownship has drifted a little north -- bearing to the mark is
        # now slightly less than 90, but well inside the deadband.
        ownship = _ownship(10.0, 0.0)
        new_goal, heading, _says = decide_mark_flight(ownship, goal, 1.0)
        assert heading is None
        assert new_goal is not None
        assert new_goal.last_issued_heading_deg == 90.0

    def test_compensates_drift_before_overflight(self) -> None:
        """A synthetic crosswind drift large enough to clear the
        deadband re-issues a corrected heading."""
        goal = MarkFlightGoal(
            arrival_label="mark 6",
            world_center=(0.0, 1000.0),
            last_issued_heading_deg=90.0,
        )
        # Drifted well north of the direct line -- bearing to the mark
        # is now noticeably less than 90 degrees.
        ownship = _ownship(400.0, 0.0)
        new_goal, heading, _says = decide_mark_flight(ownship, goal, 1.0)
        assert heading is not None
        assert heading != pytest.approx(90.0, abs=1e-6)
        assert new_goal is not None
        assert new_goal.last_issued_heading_deg == pytest.approx(heading)

    def test_says_over_mark_once_at_cpa(self) -> None:
        goal = MarkFlightGoal(
            arrival_label="mark 6", world_center=(0.0, 0.0), min_range_m=200.0
        )
        ownship = _ownship(0.0, MARK_FLIGHT_CPA_THRESHOLD_M - 1.0)
        new_goal, heading, says = decide_mark_flight(ownship, goal, 10.0)
        assert new_goal is None
        assert heading is None
        assert says == "Over mark 6."

    def test_says_over_mark_once_range_starts_increasing(self) -> None:
        """Passed abeam at a range above the CPA threshold -- declared
        once range stops decreasing."""
        goal = MarkFlightGoal(
            arrival_label="mark 6", world_center=(0.0, 0.0), min_range_m=500.0
        )
        ownship = _ownship(0.0, 600.0)
        new_goal, heading, says = decide_mark_flight(ownship, goal, 10.0)
        assert new_goal is None
        assert heading is None
        assert says == "Over mark 6."

    def test_holds_heading_after_overflight_issues_nothing_further(self) -> None:
        """Once the overflight is declared (`new_goal is None`), the
        caller stops calling this function for that goal at all -- E9's
        "holds whatever heading was last commanded" is enforced by that
        absence, not by this function issuing a hold command."""
        goal = MarkFlightGoal(arrival_label="mark 6", world_center=(0.0, 0.0))
        ownship = _ownship(0.0, 50.0)
        new_goal, heading, says = decide_mark_flight(ownship, goal, 0.0)
        assert new_goal is None
        assert heading is None
        assert says is not None

    def test_min_range_tracks_the_closest_approach_so_far(self) -> None:
        goal = MarkFlightGoal(arrival_label="mark 6", world_center=(0.0, 2000.0))
        ownship = _ownship(0.0, 0.0)
        new_goal, _heading, _says = decide_mark_flight(ownship, goal, 0.0)
        assert new_goal is not None
        assert new_goal.min_range_m == pytest.approx(2000.0, abs=1e-6)
