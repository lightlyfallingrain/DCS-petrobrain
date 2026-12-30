"""Mark flight -- "fly to mark N", heading only. Pure, no I/O: `decide_mark_flight` is the one "when"
function, mirroring `belief.expected_area.resolve_checks`'s shape (state
params in, a decision out) -- `body.py`'s per-poll driver applies the
heading through whichever mode's own setter is live.

Video game add-on context: Petrobrain is a hobby add-on for the DCS
World flight-simulation video game; a mark is an in-game map position,
nothing here touches real hardware.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Final, Literal

import tuning
from perception.geometry import GeoPosition, angular_delta_deg, bearing_deg, range_m
from perception.source import OwnshipState

#: A mark-flight heading is re-issued only once the live bearing
#: has drifted this far past the last one actually sent, so the AI-
#: wheel's own physical-knob convergence (mode 2) and mode 1's own axes
#: goal are not re-targeted every poll before either has settled ("Sane
#: values, always": a goal that never stops moving is not a sane one).
#: First-cut, unsortied.
MARK_FLIGHT_HEADING_DEADBAND_DEG: Final[float] = tuning.real(
    "belief.mark_flight.MARK_FLIGHT_HEADING_DEADBAND_DEG",
    5.0,
    lo=1.0,
    hi=30.0,
    status="agreed-guess",
)

#: The closest-point-of-approach range (metres) below which the
#: overflight is declared even if range is technically still falling
#: (a mark passed very close abeam) -- the other declaration condition
#: is range starting to *increase* (the pass has already happened).
#: First-cut, unsortied.
MARK_FLIGHT_CPA_THRESHOLD_M: Final[float] = tuning.real(
    "belief.mark_flight.MARK_FLIGHT_CPA_THRESHOLD_M",
    100.0,
    lo=10.0,
    hi=1_000.0,
    status="agreed-guess",
)


@dataclass(frozen=True)
class MarkFlightGoal:
    """`CrewConsole.mark_flight_goal` -- a standing, mode-agnostic "fly
    to mark N". `min_range_m` tracks the closest range-to-mark seen
    so far; once a fresh sample's range exceeds it (the pass has
    happened) or falls under `MARK_FLIGHT_CPA_THRESHOLD_M`, `decide_
    mark_flight` declares the overflight and the goal is cleared."""

    mark_index: int | None
    world_center: tuple[float, float]
    last_issued_heading_deg: float | None = None
    min_range_m: float | None = None
    #: What is being flown to, for the arrival line: `"mark"` or
    #: `"waypoint"` ("fly to waypoint N" -- same steering,
    #: the goal holds the point it started with even if the list changes).
    kind: Literal["mark", "waypoint"] = "mark"
    arrival_label: str | None = None


def decide_mark_flight(
    ownship: OwnshipState, goal: MarkFlightGoal, now_sim: float
) -> tuple[MarkFlightGoal | None, float | None, str | None]:
    """One poll of mark-flight steering -- returns `(new_goal, heading_to_
    issue, says)`. `new_goal` is `None` exactly once, the poll the
    overflight is declared (`says` carries "over mark N" that same
    poll); every other poll it is the same goal, possibly with `min_
    range_m`/`last_issued_heading_deg` refreshed. `heading_to_issue` is
    `None` whenever no re-issue is due this poll (the deadband) or
    once the overflight has been declared (hold whatever heading
    was last commanded, under ordinary control -- this function simply
    stops issuing, it never issues a "hold this heading" command of its
    own)."""
    observer = GeoPosition(x=ownship.x, z=ownship.z, alt_m=ownship.alt_m)
    mark_x, mark_z = goal.world_center
    target = GeoPosition(x=mark_x, z=mark_z, alt_m=ownship.alt_m)
    range_to_mark_m = range_m(observer, target)
    min_range_m = (
        range_to_mark_m
        if goal.min_range_m is None
        else min(goal.min_range_m, range_to_mark_m)
    )
    past_cpa = range_to_mark_m <= MARK_FLIGHT_CPA_THRESHOLD_M or (
        goal.min_range_m is not None and range_to_mark_m > goal.min_range_m
    )
    if past_cpa:
        label = goal.arrival_label or (
            f"{goal.kind} {goal.mark_index}" if goal.mark_index is not None else "point"
        )
        return None, None, f"Over {label}."
    desired_heading_deg = bearing_deg(observer, target)
    heading_to_issue: float | None = None
    if (
        goal.last_issued_heading_deg is None
        or angular_delta_deg(desired_heading_deg, goal.last_issued_heading_deg)
        >= MARK_FLIGHT_HEADING_DEADBAND_DEG
    ):
        heading_to_issue = desired_heading_deg
    new_goal = replace(
        goal,
        last_issued_heading_deg=(
            desired_heading_deg
            if heading_to_issue is not None
            else goal.last_issued_heading_deg
        ),
        min_range_m=min_range_m,
    )
    return new_goal, heading_to_issue, None
