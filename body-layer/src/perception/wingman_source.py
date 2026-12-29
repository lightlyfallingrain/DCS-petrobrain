"""Wingman visual estimates from the shared simulator snapshot.

The statistical model weights each look by distance inside the chosen
optic’s presence envelope. Sighting history and random draws belong to one observer.
The source retains the object IDs solely for the wingman's DCS action join.
"""

from __future__ import annotations

import math
import random
from collections.abc import Callable, Collection
from dataclasses import dataclass
from enum import Enum, auto
from functools import cache
from itertools import chain, islice
from typing import Final

import tuning
from perception.association import WorldObjectCandidate
from perception.cockpit_mask import (
    COCKPIT_MASKS,
    STATION_CO_PILOT,
    cockpit_station,
    is_visible,
)
from perception.estimation import look_sigma_m
from perception.geometry import (
    BodyRelativeDirection,
    GeoPosition,
    angular_delta_deg,
    body_relative_direction,
    heading_relative_to_body_relative,
    project_from_bearing_range,
)
from perception.object_model import (
    classification_for_tier,
    distinctiveness_of,
    profile_for,
)
from perception.optics import (
    BINOCULAR_OPTIC,
    SIGHT_NARROW_OPTIC,
    UNAIDED_OPTIC,
    Optic,
    within_field_of_regard,
    within_optic_fov,
)
from perception.source import (
    SOURCE_WINGMAN_VISUAL,
    Observation,
    OwnshipState,
    PositionUncertainty,
)
from perception.visibility import NAKED_EYE_RANGE_CAP_M, tier_ranges

#: Minimum simulation time between independent scans.
SCAN_INTERVAL_S: Final[float] = tuning.real(
    "perception.wingman_source.SCAN_INTERVAL_S",
    1.0,
    lo=0.25,
    hi=5.0,
    status="judgement",
)
#: Maximum exposure credited to a single scan after a polling gap.
MAX_SCAN_ELAPSED_S: Final[float] = tuning.real(
    "perception.wingman_source.MAX_SCAN_ELAPSED_S",
    3.0,
    lo=1.0,
    hi=10.0,
    status="judgement",
)
#: Visual search extent either side of the wingman’s heading.
VIEW_HALF_ANGLE_DEG: Final[float] = tuning.real(
    "perception.wingman_source.VIEW_HALF_ANGLE_DEG",
    110.0,
    lo=30.0,
    hi=150.0,
    status="judgement",
)
#: Off-axis angle where the effective presence range is half the forward range.
ANGLE_HALF_RANGE_DEG: Final[float] = tuning.real(
    "perception.wingman_source.ANGLE_HALF_RANGE_DEG",
    60.0,
    lo=15.0,
    hi=150.0,
    status="judgement",
)
#: Detection rate at the near end of an optic’s presence envelope.
NEAR_DETECTION_RATE_HZ: Final[float] = tuning.real(
    "perception.wingman_source.NEAR_DETECTION_RATE_HZ",
    2.0,
    lo=0.25,
    hi=10.0,
    status="judgement",
)

#: Broad unaided looks before one binocular search and one closer-look slot.
BROAD_LOOKS: Final[int] = tuning.whole(
    "perception.wingman_source.BROAD_LOOKS", 4, lo=3, hi=8, status="judgement"
)
#: Number of binocular sweep steps on each side of the heading.
SWEEP_STEPS_PER_SIDE: Final[int] = tuning.whole(
    "perception.wingman_source.SWEEP_STEPS_PER_SIDE",
    3,
    lo=1,
    hi=8,
    status="judgement",
)
#: Maximum age of an estimate used to direct a closer look.
FOLLOW_UP_MAX_AGE_S: Final[float] = tuning.real(
    "perception.wingman_source.FOLLOW_UP_MAX_AGE_S",
    18.0,
    lo=5.0,
    hi=90.0,
    status="judgement",
)

_PROVENANCE = "world_objects/wingman_statistical_visual"


@cache
def _type_thresholds(
    object_type: str, optic: Optic = UNAIDED_OPTIC
) -> tuple[float, float, float, str]:
    profile = profile_for(object_type)
    presence, class_range, type_range = tier_ranges(
        presence_size_m=profile.size_m,
        recognition_extent_m=profile.size_m,
        distinctiveness=distinctiveness_of(profile),
        optic=optic,
    )
    return presence, class_range, type_range, profile.op_class


class Sightline(Enum):
    CLEAR = auto()
    BLOCKED = auto()
    WAITING = auto()
    UNKNOWN = auto()


SightlineGate = Callable[
    [OwnshipState, int, WorldObjectCandidate, float | None], Sightline
]


@dataclass(frozen=True)
class _Look:
    optic: Optic
    direction: BodyRelativeDirection | None = None
    sight_aim: GeoPosition | None = None


@dataclass(frozen=True)
class _FollowUp:
    t_sim: float
    optic: Optic
    estimate: GeoPosition
    observation_id: str


def _direction(
    ownship: OwnshipState, observer: GeoPosition, target: GeoPosition
) -> BodyRelativeDirection:
    return body_relative_direction(
        observer,
        target,
        heading_true_deg=ownship.heading_true_deg,
        pitch_deg=ownship.pitch_deg,
        bank_deg=ownship.bank_deg,
    )


def _candidate_position(candidate: WorldObjectCandidate) -> GeoPosition:
    return GeoPosition(x=candidate.x, z=candidate.z, alt_m=candidate.alt_m)


def _within_sight_regard(direction: BodyRelativeDirection) -> bool:
    return within_field_of_regard(
        SIGHT_NARROW_OPTIC, direction.azimuth_deg, direction.elevation_deg
    )


@dataclass(frozen=True)
class _VisualDraw:
    ownship: OwnshipState
    wall_time: float
    candidate: WorldObjectCandidate
    distance_m: float
    horizontal_m: float
    bearing_deg: float
    look: _Look


class WingmanPerception:
    """Independent visual observations at a bounded simulation cadence."""

    def __init__(self, rng: random.Random | None = None) -> None:
        self._rng = rng if rng is not None else random.Random()
        self._last_scan: float | None = None
        self._scan_slot = 0
        self._sweep_step = 0
        self._follow_up: _FollowUp | None = None
        self._last_observation: dict[int, str] = {}
        self._count = 0
        self._deferred: dict[int, _VisualDraw] = {}
        self._last_ray_candidate: int | None = None

    def object_ids_for(self, observation_ids: Collection[str]) -> frozenset[int]:
        wanted = set(observation_ids)
        return frozenset(
            object_id
            for object_id, observation_id in self._last_observation.items()
            if observation_id in wanted
        )

    def scan(
        self,
        ownship: OwnshipState,
        own_object_id: int,
        candidates: tuple[WorldObjectCandidate, ...],
        wall_time: float,
        sightline: SightlineGate | None = None,
        *,
        sight_stable: bool = False,
    ) -> list[Observation]:
        if not all(
            map(
                math.isfinite,
                (
                    ownship.t_sim,
                    ownship.x,
                    ownship.z,
                    ownship.alt_m,
                    ownship.heading_true_deg,
                    ownship.pitch_deg,
                    ownship.bank_deg,
                ),
            )
        ):
            return []
        observer = GeoPosition(x=ownship.x, z=ownship.z, alt_m=ownship.alt_m)
        observations: list[Observation] = []
        released: set[int] = set()
        if self._deferred and sightline is not None:
            current = {candidate.object_id: candidate for candidate in candidates}
            for object_id, draw in list(self._deferred.items()):
                candidate = current.get(object_id)
                aim = draw.look.sight_aim
                if aim is not None and (
                    not sight_stable
                    or candidate is None
                    or not _within_sight_regard(_direction(ownship, observer, aim))
                    or not _within_sight_regard(
                        _direction(ownship, observer, _candidate_position(candidate))
                    )
                ):
                    del self._deferred[object_id]
                    continue
                verdict = (
                    sightline(ownship, own_object_id, candidate, draw.ownship.t_sim)
                    if candidate is not None
                    else Sightline.UNKNOWN
                )
                if verdict is not Sightline.WAITING:
                    del self._deferred[object_id]
                if verdict is Sightline.CLEAR:
                    observations.append(self._estimate(draw))
                    released.add(object_id)
        elapsed = (
            SCAN_INTERVAL_S
            if self._last_scan is None
            else ownship.t_sim - self._last_scan
        )
        if elapsed < SCAN_INTERVAL_S:
            return observations
        self._last_scan = ownship.t_sim
        exposure = min(elapsed, MAX_SCAN_ELAPSED_S)
        station = cockpit_station(ownship.aircraft_type, "copilot")
        mask = COCKPIT_MASKS.get(station, COCKPIT_MASKS[STATION_CO_PILOT])
        look = self._next_look(ownship, observer, sight_stable)
        optic = look.optic
        # Resume after the last admitted ray so saturated scans progress
        # through all candidates as answers expire or come back unknown.
        start = 0
        if self._last_ray_candidate is not None:
            start = next(
                (
                    index + 1
                    for index, candidate in enumerate(candidates)
                    if candidate.object_id == self._last_ray_candidate
                ),
                0,
            )
        for candidate in chain(
            islice(candidates, start, None), islice(candidates, start)
        ):
            if (
                candidate.object_id in released
                or candidate.object_id in self._deferred
                or candidate.object_id == own_object_id
                or candidate.is_ownship is True
            ):
                continue
            dx, dz = candidate.x - ownship.x, candidate.z - ownship.z
            horizontal_m = math.hypot(dx, dz)
            if not 0.0 < horizontal_m < (optic.range_cap_m or NAKED_EYE_RANGE_CAP_M):
                continue
            distance_m = math.hypot(horizontal_m, candidate.alt_m - ownship.alt_m)
            presence, _, _, _ = _type_thresholds(candidate.object_type, optic)
            if not distance_m < presence:
                continue
            bearing = math.degrees(math.atan2(dz, dx)) % 360.0
            effective_distance_m = distance_m
            if look.direction is None:
                off_axis_deg = angular_delta_deg(ownship.heading_true_deg, bearing)
                if off_axis_deg > VIEW_HALF_ANGLE_DEG:
                    continue
                angle_ratio = off_axis_deg / ANGLE_HALF_RANGE_DEG
                effective_distance_m *= 1.0 + angle_ratio * angle_ratio
                if effective_distance_m >= presence:
                    continue
            direction = _direction(ownship, observer, _candidate_position(candidate))
            if look.direction is not None and not within_optic_fov(
                optic,
                look.direction.azimuth_deg,
                direction.azimuth_deg,
                direction.elevation_deg,
                look.direction.elevation_deg,
            ):
                continue
            if look.sight_aim is not None:
                if not _within_sight_regard(direction):
                    continue
            elif not is_visible(mask, direction.azimuth_deg, direction.elevation_deg):
                continue
            rate = NEAR_DETECTION_RATE_HZ * (1.0 - effective_distance_m / presence)
            if self._rng.random() >= -math.expm1(-rate * exposure):
                continue
            verdict = (
                sightline(ownship, own_object_id, candidate, None)
                if sightline is not None
                else Sightline.CLEAR
            )
            if verdict in (Sightline.CLEAR, Sightline.WAITING):
                draw = _VisualDraw(
                    ownship,
                    wall_time,
                    candidate,
                    distance_m,
                    horizontal_m,
                    bearing,
                    look,
                )
                if verdict is Sightline.WAITING:
                    self._deferred[candidate.object_id] = draw
                    self._last_ray_candidate = candidate.object_id
                else:
                    observations.append(self._estimate(draw))
        return observations

    def _next_look(
        self, ownship: OwnshipState, observer: GeoPosition, sight_stable: bool
    ) -> _Look:
        slot = self._scan_slot
        self._scan_slot = (slot + 1) % (BROAD_LOOKS + 2)
        if slot < BROAD_LOOKS:
            return _Look(UNAIDED_OPTIC)
        if slot > BROAD_LOOKS and self._follow_up is not None:
            follow_up = self._follow_up
            if ownship.t_sim - follow_up.t_sim <= FOLLOW_UP_MAX_AGE_S:
                direction = _direction(ownship, observer, follow_up.estimate)
                if follow_up.optic is UNAIDED_OPTIC:
                    return _Look(BINOCULAR_OPTIC, direction)
                if sight_stable and _within_sight_regard(direction):
                    return _Look(SIGHT_NARROW_OPTIC, direction, follow_up.estimate)
            else:
                self._follow_up = None

        # Interleave level and depressed looks at each azimuth. The pattern
        # advances regardless of what the simulator snapshot contains.
        step = self._sweep_step
        columns = SWEEP_STEPS_PER_SIDE * 2 + 1
        self._sweep_step = (step + 1) % (columns * 2)
        column, row = divmod(step, 2)
        offset = (column + 1) // 2 * (-1 if column % 2 else 1)
        spacing = (BINOCULAR_OPTIC.fov_half_angle_deg or 0.0) * math.sqrt(2.0)
        return _Look(
            BINOCULAR_OPTIC,
            heading_relative_to_body_relative(
                offset * spacing,
                -row * spacing,
                heading_true_deg=ownship.heading_true_deg,
                pitch_deg=ownship.pitch_deg,
                bank_deg=ownship.bank_deg,
            ),
        )

    def _estimate(self, draw: _VisualDraw) -> Observation:
        candidate = draw.candidate
        optic = draw.look.optic
        _, class_range, type_range, op_class = _type_thresholds(
            candidate.object_type, optic
        )
        tier = (
            "hires"
            if draw.distance_m <= type_range
            else ("medres" if draw.distance_m <= class_range else "lowres")
        )
        label, level = classification_for_tier(tier, candidate.object_type, op_class)
        sigma_cross, sigma_down = look_sigma_m(draw.horizontal_m, optic)
        angle_sigma = math.degrees(sigma_cross / draw.horizontal_m)
        estimate = max(0.0, self._rng.gauss(draw.horizontal_m, sigma_down))
        estimated_bearing = self._rng.gauss(draw.bearing_deg, angle_sigma) % 360.0
        self._count += 1
        observation_id = f"WING_VIS_{self._count}"
        observation = Observation(
            id=observation_id,
            contact_id=None,
            t_sim=draw.ownship.t_sim,
            t_wall=draw.wall_time,
            source=SOURCE_WINGMAN_VISUAL,
            classification_raw=label,
            bearing_deg=estimated_bearing,
            range_m=estimate,
            ownship_at_observation=draw.ownship,
            derived_world_position=None,
            provenance=_PROVENANCE,
            classification_level=level,
            continues_observation_id=self._last_observation.get(candidate.object_id),
            position_uncertainty=PositionUncertainty(
                sigma_cross_m=sigma_cross, sigma_down_m=sigma_down
            ),
        )
        self._last_observation[candidate.object_id] = observation_id
        self._remember_follow_up(draw, observation, tier == "hires", sigma_cross)
        return observation

    def _remember_follow_up(
        self,
        draw: _VisualDraw,
        observation: Observation,
        identified: bool,
        sigma_cross_m: float,
    ) -> None:
        focus = self._follow_up
        follows_focus = (
            focus is not None
            and focus.observation_id == observation.continues_observation_id
        )
        if focus is not None and draw.ownship.t_sim < focus.t_sim:
            return
        if identified or draw.look.sight_aim is not None:
            if follows_focus:
                self._follow_up = None
            return
        if (
            focus is not None
            and focus.optic is BINOCULAR_OPTIC
            and draw.look.optic is UNAIDED_OPTIC
            and draw.ownship.t_sim - focus.t_sim <= FOLLOW_UP_MAX_AGE_S
        ):
            if follows_focus:
                self._follow_up = _FollowUp(
                    focus.t_sim, focus.optic, focus.estimate, observation.id
                )
            return
        estimated_alt = self._rng.gauss(draw.candidate.alt_m, sigma_cross_m)
        estimate = project_from_bearing_range(
            GeoPosition(x=draw.ownship.x, z=draw.ownship.z, alt_m=estimated_alt),
            observation.bearing_deg,
            observation.range_m,
        )
        self._follow_up = _FollowUp(
            draw.ownship.t_sim, draw.look.optic, estimate, observation.id
        )
