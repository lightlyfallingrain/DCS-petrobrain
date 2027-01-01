"""Association of one Wingbrain's visual tracks with its assigned lead."""

from __future__ import annotations

import math
from typing import Final

import tuning
from perception.wingman_source import (
    FOLLOW_UP_MAX_AGE_S,
    VisualSighting,
    WingmanPerception,
)

#: Minimum search radius around a known lead position estimate.
CUE_RADIUS_M: Final[float] = tuning.real(
    "wingbrain.lead_vision.CUE_RADIUS_M",
    125.0,
    lo=10.0,
    hi=500.0,
    status="judgement",
)
#: Growth rate of the association envelope after a visual sighting.
CONTINUITY_DRIFT_MPS: Final[float] = tuning.real(
    "wingbrain.lead_vision.CONTINUITY_DRIFT_MPS",
    65.0,
    lo=10.0,
    hi=200.0,
    status="judgement",
)


class LeadVision:
    """Keep only observation-derived continuity for one lead assignment."""

    def __init__(self) -> None:
        self._lead_id: int | None = None
        self._started_s: float | None = None
        self.last_seen: VisualSighting | None = None

    def reset(self) -> None:
        self._lead_id = None
        self._started_s = None
        self.last_seen = None

    def update(
        self,
        perception: WingmanPerception,
        lead_id: int | None,
        now_sim: float,
        *,
        expected: tuple[float, float] | None = None,
        identified_other: tuple[int, VisualSighting] | None = None,
    ) -> VisualSighting | None:
        if lead_id is None or not math.isfinite(now_sim):
            self.reset()
            return None
        if lead_id != self._lead_id or (
            self._started_s is not None and now_sim < self._started_s
        ):
            self.last_seen = None
            # The caller may receive a delayed sighting from a scan already
            # active for this assignment, such as a binocular look awaiting LOS.
            self._started_s = now_sim if self._lead_id is not None else None
            self._lead_id = lead_id

        binding = perception.lead_sighting(lead_id, now_sim)
        if binding is None or (
            self._started_s is not None and binding.t_sim < self._started_s
        ):
            return None
        previous = self.last_seen
        radius = CUE_RADIUS_M
        if (
            previous is not None
            and 0 <= now_sim - previous.t_sim <= FOLLOW_UP_MAX_AGE_S
        ):
            if expected is None:
                expected = previous.x, previous.z
            radius = max(
                radius,
                previous.sigma_m + CONTINUITY_DRIFT_MPS * (now_sim - previous.t_sim),
            )
        candidates = perception.aircraft_sightings(now_sim)
        if identified_other is not None:
            other, sighting = identified_other
            if other != lead_id and candidates.get(other) == sighting:
                # Only discard the specific observation already identified
                # as another aircraft, never a new look or a presumed ID.
                del candidates[other]
        if expected is not None:
            candidates = {
                key: sighting
                for key, sighting in candidates.items()
                if math.dist((sighting.x, sighting.z), expected)
                <= radius + sighting.sigma_m
            }
        # Compare the source's binding only after the observed scene singles
        # out a candidate. It cannot resolve two plausible observed aircraft.
        if len(candidates) != 1 or candidates.get(lead_id) != binding:
            return None
        self.last_seen = binding
        return binding
