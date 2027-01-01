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
from perception.cockpit_mask import is_visible, wingbrain_mask_for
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

#: Maximum age of a qualifying aircraft sighting for formation.
LEAD_SIGHT_MAX_AGE_S: Final[float] = tuning.real(
    "perception.wingman_source.LEAD_SIGHT_MAX_AGE_S",
    4.0,
    lo=1.0,
    hi=10.0,
    status="judgement",
)
#: Maximum observation window after a modeled flare release.
FLARE_LIFETIME_S: Final[float] = tuning.real(
    "perception.wingman_source.FLARE_LIFETIME_S",
    12.0,
    lo=4.0,
    hi=30.0,
    status="judgement",
)
#: Conservative modeled flare visibility when mission weather is unknown.
FLARE_UNKNOWN_VISIBILITY_M: Final[float] = tuning.real(
    "perception.wingman_source.FLARE_UNKNOWN_VISIBILITY_M",
    2200.0,
    lo=250.0,
    hi=6000.0,
    status="judgement",
)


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
PointSightlineGate = Callable[
    [OwnshipState, int, int, GeoPosition, float | None], Sightline
]


@dataclass(frozen=True, slots=True)
class ModeledFlare:
    """Private optical source, with no identity for the observer to acquire."""

    key: int
    color: str
    x: float
    z: float
    alt_m: float
    t_sim: float

    @property
    def position(self) -> GeoPosition:
        return GeoPosition(self.x, self.z, self.alt_m)


@dataclass(frozen=True, slots=True)
class VisualSighting:
    """Observer estimate; neither a simulator location nor an aircraft ID."""

    t_sim: float
    x: float
    z: float
    alt_m: float
    sigma_m: float
    optic: str


@dataclass(frozen=True, slots=True)
class _AircraftSighting:
    identity: tuple[str | None, str, bool | None]
    sighting: VisualSighting
    independent: bool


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


def _candidate_identity(
    candidate: WorldObjectCandidate,
) -> tuple[str | None, str, bool | None]:
    return candidate.unit_name, candidate.object_type, candidate.is_ownship


def _look_contains(
    ownship: OwnshipState, observer: GeoPosition, point: GeoPosition, look: _Look
) -> bool:
    direction = _direction(ownship, observer, point)
    if look.direction is None:
        bearing = math.degrees(math.atan2(point.z - observer.z, point.x - observer.x))
        if angular_delta_deg(ownship.heading_true_deg, bearing) > VIEW_HALF_ANGLE_DEG:
            return False
    elif not within_optic_fov(
        look.optic,
        look.direction.azimuth_deg,
        direction.azimuth_deg,
        direction.elevation_deg,
        look.direction.elevation_deg,
    ):
        return False
    mask = wingbrain_mask_for(ownship.aircraft_type or "")
    return is_visible(mask, direction.azimuth_deg, direction.elevation_deg)


def _flare_in_look(
    flare: ModeledFlare,
    ownship: OwnshipState,
    observer: GeoPosition,
    look: _Look,
    limit: float,
) -> bool:
    point = flare.position
    horizontal = math.hypot(point.x - observer.x, point.z - observer.z)
    return (
        0 < horizontal
        and math.hypot(horizontal, point.alt_m - observer.alt_m)
        <= min(limit, look.optic.range_cap_m or NAKED_EYE_RANGE_CAP_M)
        and _look_contains(ownship, observer, point, look)
    )


def _within_sight_regard(direction: BodyRelativeDirection) -> bool:
    return within_field_of_regard(
        SIGHT_NARROW_OPTIC, direction.azimuth_deg, direction.elevation_deg
    )


_Detection = tuple[int, tuple[str | None, str, bool | None]]


@dataclass(frozen=True)
class _VisualDraw:
    ownship: OwnshipState
    wall_time: float
    candidate: WorldObjectCandidate
    distance_m: float
    horizontal_m: float
    bearing_deg: float
    look: _Look
    independent: bool = False
    mission_unit_id: int | None = None


class WingmanPerception:
    """Independent visual observations at a bounded simulation cadence."""

    def __init__(self, rng: random.Random | None = None) -> None:
        self._rng = rng if rng is not None else random.Random()
        # Reported altitude must not perturb detection or optic-follow-up draws.
        self._altitude_rng = random.Random()
        self._detected: dict[int, _Detection] = {}
        self._detection_observer: tuple[int, int | None] | None = None
        self._last_scan: float | None = None
        self._scan_slot = 0
        self._sweep_step = 0
        self._follow_up: _FollowUp | None = None
        self._last_observation: dict[int, str] = {}
        self._count = 0
        self._deferred: dict[int, _VisualDraw] = {}
        self._last_ray_candidate: int | None = None
        self._aircraft: dict[int, _AircraftSighting] = {}
        self._flare_sightings: dict[int, tuple[str, VisualSighting]] = {}
        self._pending_flares: dict[int, tuple[OwnshipState, _Look]] = {}

    def object_ids_for(self, observation_ids: Collection[str]) -> frozenset[int]:
        wanted = set(observation_ids)
        return frozenset(
            object_id
            for object_id, observation_id in self._last_observation.items()
            if observation_id in wanted
        )

    def aircraft_sightings(self, now_sim: float) -> dict[int, VisualSighting]:
        """Private association inputs for lead vision, including distractors."""
        return {
            key: row.sighting
            for key, row in self._aircraft.items()
            if 0 <= now_sim - row.sighting.t_sim <= LEAD_SIGHT_MAX_AGE_S
        }

    def lead_sighting(self, object_id: int, now_sim: float) -> VisualSighting | None:
        row = self._aircraft.get(object_id)
        if (
            row is not None
            and row.independent
            and 0 <= now_sim - row.sighting.t_sim <= LEAD_SIGHT_MAX_AGE_S
        ):
            return row.sighting
        return None

    def flare_sighting(self, now_sim: float, heard_color: str) -> VisualSighting | None:
        matching = [
            sighting
            for color, sighting in self._flare_sightings.values()
            if color == heard_color
            and 0 <= now_sim - sighting.t_sim <= LEAD_SIGHT_MAX_AGE_S
        ]
        return matching[0] if len(matching) == 1 else None

    def retain_current_detections(
        self,
        candidates: tuple[WorldObjectCandidate, ...],
        mission_ids: dict[int, int],
        *,
        observer: tuple[int, int | None] | None,
    ) -> frozenset[int]:
        if observer is None:
            self._detected.clear()
            return frozenset()
        self._bind_detection_observer(observer)
        if not self._detected:
            return frozenset()
        self._detected = {
            key: row
            for candidate in candidates
            if (row := self._detected.get(key := candidate.object_id)) is not None
            and row == (mission_ids.get(key), _candidate_identity(candidate))
        }
        return frozenset(row[0] for row in self._detected.values())

    def _bind_detection_observer(self, observer: tuple[int, int | None]) -> None:
        if observer != self._detection_observer:
            self._detection_observer = observer
            self._detected.clear()
            self._deferred.clear()

    def invalidate_lead_sightings(self) -> None:
        """Break continuity after loss of the observer's current world sample."""
        self._aircraft.clear()
        self._flare_sightings.clear()
        self._pending_flares.clear()
        self._deferred = {
            key: draw for key, draw in self._deferred.items() if not draw.independent
        }

    def scan(
        self,
        ownship: OwnshipState,
        own_object_id: int,
        candidates: tuple[WorldObjectCandidate, ...],
        wall_time: float,
        sightline: SightlineGate | None = None,
        *,
        sight_stable: bool = False,
        lead_ids: frozenset[int] = frozenset(),
        lead_sightline: SightlineGate | None = None,
        flares: tuple[ModeledFlare, ...] = (),
        point_sightline: PointSightlineGate | None = None,
        flare_visibility_m: float | None = None,
        mission_ids: dict[int, int] | None = None,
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
            self._detected.clear()
            self.invalidate_lead_sightings()
            return []
        self._bind_detection_observer(
            (own_object_id, mission_ids.get(own_object_id) if mission_ids else None)
        )
        observer = GeoPosition(x=ownship.x, z=ownship.z, alt_m=ownship.alt_m)
        observations: list[Observation] = []
        released: set[int] = set()
        detections: dict[int, _Detection] = {}
        if self._deferred or self._aircraft:
            current = {candidate.object_id: candidate for candidate in candidates}
            self._aircraft = {
                key: row
                for key, row in self._aircraft.items()
                if key in current
                and row.identity == _candidate_identity(current[key])
                and 0 <= ownship.t_sim - row.sighting.t_sim <= LEAD_SIGHT_MAX_AGE_S
                and (
                    not row.independent
                    or (key in lead_ids and lead_sightline is not None)
                )
            }
            for object_id, draw in list(self._deferred.items()):
                candidate = current.get(object_id)
                aim = draw.look.sight_aim
                gate = lead_sightline if draw.independent else sightline
                if (
                    candidate is None
                    or gate is None
                    or _candidate_identity(candidate)
                    != _candidate_identity(draw.candidate)
                    or draw.mission_unit_id
                    != (mission_ids.get(object_id) if mission_ids else None)
                    or (
                        draw.independent
                        and (
                            object_id not in lead_ids
                            or not _look_contains(
                                ownship,
                                observer,
                                _candidate_position(candidate),
                                draw.look,
                            )
                        )
                    )
                ):
                    del self._deferred[object_id]
                    continue
                if aim is not None and (
                    not sight_stable
                    or not _within_sight_regard(_direction(ownship, observer, aim))
                    or not _within_sight_regard(
                        _direction(ownship, observer, _candidate_position(candidate))
                    )
                ):
                    del self._deferred[object_id]
                    continue
                verdict = gate(ownship, own_object_id, candidate, draw.ownship.t_sim)
                if verdict is not Sightline.WAITING:
                    del self._deferred[object_id]
                if verdict is Sightline.CLEAR:
                    self._record_draw(draw, observations, bool(lead_ids), detections)
                    released.add(object_id)
                elif verdict is Sightline.BLOCKED:
                    self._aircraft.pop(object_id, None)
        elapsed = (
            SCAN_INTERVAL_S
            if self._last_scan is None
            else ownship.t_sim - self._last_scan
        )
        if elapsed < SCAN_INTERVAL_S:
            self._detected.update(detections)
            self._observe_flares(
                ownship, own_object_id, flares, point_sightline, flare_visibility_m
            )
            return observations
        self._detected = detections
        self._last_scan = ownship.t_sim
        exposure = min(elapsed, MAX_SCAN_ELAPSED_S)
        mask = wingbrain_mask_for(ownship.aircraft_type or "")
        look = self._next_look(ownship, observer, sight_stable)
        optic = look.optic
        self._observe_flares(
            ownship, own_object_id, flares, point_sightline, flare_visibility_m, look
        )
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
            independent = (
                candidate.object_id in lead_ids and optic is not SIGHT_NARROW_OPTIC
            )
            gate = lead_sightline if independent else sightline
            if (
                candidate.object_id in released
                or candidate.object_id in self._deferred
                or candidate.object_id == own_object_id
                or (candidate.is_ownship is True and not independent)
                or (independent and gate is None)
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
                gate(ownship, own_object_id, candidate, None)
                if gate is not None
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
                    independent,
                    mission_ids.get(candidate.object_id) if mission_ids else None,
                )
                if verdict is Sightline.WAITING:
                    self._deferred[candidate.object_id] = draw
                    self._last_ray_candidate = candidate.object_id
                else:
                    self._record_draw(draw, observations, bool(lead_ids), detections)
            elif verdict is Sightline.BLOCKED:
                self._aircraft.pop(candidate.object_id, None)
        return observations

    def _record_draw(
        self,
        draw: _VisualDraw,
        observations: list[Observation],
        track_aircraft: bool,
        detections: dict[int, _Detection],
    ) -> None:
        if draw.mission_unit_id is not None:
            detections[draw.candidate.object_id] = (
                draw.mission_unit_id,
                _candidate_identity(draw.candidate),
            )
        observation = self._estimate(draw)
        # Affiliated player visibility is only used for formation recovery.
        if draw.candidate.is_ownship is not True:
            observations.append(observation)
        if (
            not track_aircraft
            or draw.look.optic is SIGHT_NARROW_OPTIC
            or (not draw.independent and draw.candidate.is_surface is not False)
        ):
            return
        key = draw.candidate.object_id
        previous = self._aircraft.get(key)
        if previous is not None and previous.sighting.t_sim > draw.ownship.t_sim:
            return
        cross, down = look_sigma_m(draw.horizontal_m, draw.look.optic)
        alt_m = self._rng.gauss(draw.candidate.alt_m, cross)
        estimate = project_from_bearing_range(
            GeoPosition(draw.ownship.x, draw.ownship.z, alt_m),
            observation.bearing_deg,
            observation.range_m,
        )
        self._aircraft[key] = _AircraftSighting(
            _candidate_identity(draw.candidate),
            VisualSighting(
                draw.ownship.t_sim,
                estimate.x,
                estimate.z,
                alt_m,
                max(cross, down),
                draw.look.optic.name,
            ),
            draw.independent,
        )

    def _observe_flares(
        self,
        ownship: OwnshipState,
        own_object_id: int,
        flares: tuple[ModeledFlare, ...],
        gate: PointSightlineGate | None,
        visibility_m: float | None,
        look: _Look | None = None,
    ) -> None:
        if gate is None or not flares:
            self._flare_sightings.clear()
            self._pending_flares.clear()
            return
        limit = FLARE_UNKNOWN_VISIBILITY_M
        if visibility_m is not None and math.isfinite(visibility_m):
            limit = min(visibility_m, NAKED_EYE_RANGE_CAP_M)
        active = {
            flare.key: flare
            for flare in flares
            if 0 <= ownship.t_sim - flare.t_sim < FLARE_LIFETIME_S
        }
        self._flare_sightings = {
            key: value for key, value in self._flare_sightings.items() if key in active
        }
        observer = GeoPosition(ownship.x, ownship.z, ownship.alt_m)
        for key in list(self._pending_flares):
            flare = active.get(key)
            sampled, pending_look = self._pending_flares[key]
            if flare is None or not _flare_in_look(
                flare, ownship, observer, pending_look, limit
            ):
                del self._pending_flares[key]
                continue
            verdict = gate(ownship, own_object_id, key, flare.position, sampled.t_sim)
            if verdict is not Sightline.WAITING:
                del self._pending_flares[key]
            if verdict is Sightline.CLEAR:
                self._record_flare(flare, sampled, pending_look.optic)
            elif verdict is Sightline.BLOCKED:
                self._flare_sightings.pop(key, None)
        if look is None or look.optic is SIGHT_NARROW_OPTIC:
            return
        for key, flare in active.items():
            if key in self._pending_flares or not _flare_in_look(
                flare, ownship, observer, look, limit
            ):
                continue
            verdict = gate(ownship, own_object_id, key, flare.position, None)
            if verdict is Sightline.CLEAR:
                self._record_flare(flare, ownship, look.optic)
            elif verdict is Sightline.WAITING:
                self._pending_flares[key] = (ownship, look)
            elif verdict is Sightline.BLOCKED:
                self._flare_sightings.pop(key, None)

    def _record_flare(
        self, flare: ModeledFlare, ownship: OwnshipState, optic: Optic
    ) -> None:
        dx, dz = flare.x - ownship.x, flare.z - ownship.z
        distance = math.hypot(dx, dz)
        cross, down = look_sigma_m(distance, optic)
        bearing = math.degrees(math.atan2(dz, dx))
        alt_m = self._rng.gauss(flare.alt_m, cross)
        estimate = project_from_bearing_range(
            GeoPosition(ownship.x, ownship.z, alt_m),
            self._rng.gauss(bearing, math.degrees(cross / distance)),
            max(0.0, self._rng.gauss(distance, down)),
        )
        self._flare_sightings[flare.key] = (
            flare.color,
            VisualSighting(
                ownship.t_sim,
                estimate.x,
                estimate.z,
                alt_m,
                max(cross, down),
                optic.name,
            ),
        )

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
        estimated_altitude = self._altitude_rng.gauss(candidate.alt_m, sigma_cross)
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
            estimated_altitude_m=estimated_altitude,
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
