"""Actor-local evidence for read-only Lua unit sight queries."""

from __future__ import annotations

import math
from collections import Counter
from dataclasses import dataclass
from typing import Any

from perception.association import WorldObjectCandidate
from perception.cockpit_mask import OcclusionMask, is_visible
from perception.geometry import GeoPosition, body_relative_direction
from perception.source import OwnshipState


@dataclass(frozen=True, slots=True)
class UnitSight:
    visible: frozenset[int] = frozenset()
    detected: frozenset[int] = frozenset()


def mission_unit_id(value: object) -> int | None:
    if type(value) is int and 0 < value < 2**53:
        return value
    if type(value) is float and 0 < value < 2**53 and value.is_integer():
        return int(value)
    return None


def current_sample(
    sample: dict[str, Any] | None,
    mission_receipt: float | None,
    t_sim: float,
    max_skew: float,
) -> bool:
    if sample is None or mission_receipt is None:
        return False
    time = sample.get("dcs_model_time_s")
    receipt = sample.get("received_wall_clock_s")
    return (
        isinstance(time, (float, int))
        and not isinstance(time, bool)
        and 0 <= time < math.inf
        and abs(time - t_sim) <= max_skew
        and isinstance(receipt, (float, int))
        and not isinstance(receipt, bool)
        and mission_receipt <= receipt < math.inf
    )


def mission_ids_by_object(
    world: dict[str, Any] | None,
    velocity: dict[str, Any] | None,
    mission_receipt: float | None,
    t_sim: float,
    world_max_skew: float,
    velocity_max_skew: float,
) -> dict[int, int]:
    if (
        world is None
        or velocity is None
        or not current_sample(world, mission_receipt, t_sim, world_max_skew)
        or not current_sample(
            velocity, mission_receipt, world["dcs_model_time_s"], velocity_max_skew
        )
    ):
        return {}
    ids = velocity.get("unit_ids")
    objects = world.get("objects")
    if not isinstance(ids, dict) or not ids or not isinstance(objects, list):
        return {}
    id_counts = Counter(
        unit_id
        for value in ids.values()
        if (unit_id := mission_unit_id(value)) is not None
    )
    names = Counter(
        row["unit_name"]
        for row in objects
        if isinstance(row, dict) and isinstance(row.get("unit_name"), str)
    )
    keys = Counter(
        row["object_id"]
        for row in objects
        if isinstance(row, dict) and type(row.get("object_id")) is int
    )
    result: dict[int, int] = {}
    for row in objects:
        if not isinstance(row, dict):
            continue
        name, key = row.get("unit_name"), row.get("object_id")
        if not isinstance(name, str) or type(key) is not int:
            continue
        unit_id = mission_unit_id(ids.get(name))
        if unit_id is not None and names[name] == keys[key] == id_counts[unit_id] == 1:
            result[key] = unit_id
    return result


def within_mask(
    ownship: OwnshipState, candidate: WorldObjectCandidate, mask: OcclusionMask
) -> bool:
    if not all(
        math.isfinite(value)
        for value in (
            ownship.x,
            ownship.z,
            ownship.alt_m,
            ownship.heading_true_deg,
            ownship.pitch_deg,
            ownship.bank_deg,
            candidate.x,
            candidate.z,
            candidate.alt_m,
        )
    ):
        return False
    observer = GeoPosition(ownship.x, ownship.z, ownship.alt_m)
    target = GeoPosition(candidate.x, candidate.z, candidate.alt_m)
    if observer == target:
        return False
    direction = body_relative_direction(
        observer,
        target,
        heading_true_deg=ownship.heading_true_deg,
        pitch_deg=ownship.pitch_deg,
        bank_deg=ownship.bank_deg,
    )
    return is_visible(mask, direction.azimuth_deg, direction.elevation_deg)
