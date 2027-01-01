"""Private per-wingman formation recovery and visual slot capture."""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Final

import tuning
from perception.wingman_source import VisualSighting
from wingbrain.commands import Goal
from wingbrain.lead_vision import LeadVision

#: Maximum estimated horizontal slot error while capturing formation.
CAPTURE_RADIUS_M: Final[float] = tuning.real(
    "wingbrain.formation_recovery.CAPTURE_RADIUS_M",
    150.0,
    lo=40.0,
    hi=400.0,
    status="judgement",
)
#: Maximum estimated relative drift while capturing formation.
CAPTURE_RATE_MPS: Final[float] = tuning.real(
    "wingbrain.formation_recovery.CAPTURE_RATE_MPS",
    30.0,
    lo=5.0,
    hi=60.0,
    status="judgement",
)
#: Time of stable relative motion needed to establish formation.
CAPTURE_DWELL_S: Final[float] = tuning.real(
    "wingbrain.formation_recovery.CAPTURE_DWELL_S",
    3.0,
    lo=1.0,
    hi=12.0,
    status="judgement",
)


@dataclass
class SlotCapture:
    sample: tuple[float, float, float] | None = None
    since: float | None = None
    established: bool = False

    def clear(self) -> None:
        self.interrupt()
        self.established = False

    def interrupt(self) -> None:
        self.sample = None
        self.since = None

    def observe(
        self,
        when: float,
        relative: tuple[float, float],
        desired: tuple[float, float],
    ) -> bool:
        error = math.dist(relative, desired)
        if error > 2 * CAPTURE_RADIUS_M:
            self.clear()
            return False
        previous = self.sample
        if previous is not None and when <= previous[0]:
            return self.established
        self.sample = (when, *relative)
        if previous is None:
            return self.established
        rate = math.dist(relative, previous[1:]) / (when - previous[0])
        if error > CAPTURE_RADIUS_M or rate > CAPTURE_RATE_MPS:
            self.since = None
        elif self.since is None:
            self.since = when
        elif when - self.since >= CAPTURE_DWELL_S:
            self.established = True
        return self.established


@dataclass
class FormationRecovery:
    episode: int
    lead: tuple[int | None, int | None]
    temporary_lead: int | None = None
    vision: LeadVision = field(default_factory=LeadVision)
    three_vision: LeadVision = field(default_factory=LeadVision)
    visual: VisualSighting | None = None
    three_visual: VisualSighting | None = None
    three_cue: tuple[tuple[float, float], float] | None = None
    identified_other: tuple[int, VisualSighting] | None = None
    expected: tuple[float, float] | None = None
    expected_at: float | None = None
    reported: tuple[float, float] | None = None
    reported_at: float | None = None
    course: Goal | None = None
    point: tuple[int, int] | None = None
    own_capture: SlotCapture = field(default_factory=SlotCapture)
    three_capture: SlotCapture = field(default_factory=SlotCapture)
    no_visual_sent: bool = False
    handoff_ready: bool = False

    def can_handoff(self) -> bool:
        return self.three_visual is not None and (
            not self.own_capture.established or self.three_capture.established
        )


def grid_offset(
    goal: Goal, heading: float, *, origin: Goal | None = None
) -> tuple[float, float]:
    forward = (goal.forward_m or 0) - ((origin.forward_m or 0) if origin else 0)
    right = (goal.right_m or 0) - ((origin.right_m or 0) if origin else 0)
    return (
        forward * math.cos(heading) - right * math.sin(heading),
        forward * math.sin(heading) + right * math.cos(heading),
    )
