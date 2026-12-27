"""The units behind a wingbrain's target contact (WB-7,
`plans/wb-7-target-engage/plan.md`).

A belief contact holds no DCS ids (`belief/percept.py`). The perception
sources remember which DCS objects went into each observation they emitted;
`contact_object_ids` reads that back for one contact. This is the second
sanctioned truth/belief join after `belief_truth_log`, and as narrow as
WB-6's exception: the ids go only to a wingbrain, only to name the unit DCS
attacks. Only objects the wingman's perception put into the contact count. Nothing here writes belief.

Poll thread only: the sources update their maps on it."""

from __future__ import annotations

import math
from collections.abc import Collection, Iterable
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Protocol, runtime_checkable

from perception.emitters import is_burning
from wingbrain.commands import WingmanCommandError, parse_command

if TYPE_CHECKING:
    from belief.contacts import ContactStore


@runtime_checkable
class ObjectIdIndex(Protocol):
    """A perception source that can say which objects its observations
    came from (`NakedEyePerceptionSource`, `HybridPerceptionSource`)."""

    def object_ids_for(self, observation_ids: Collection[str]) -> frozenset[int]: ...


class RadioObjectIndex:
    """Simulator-side bindings for locally authored radio observations."""

    def __init__(self) -> None:
        self._bindings: dict[str, frozenset[int]] = {}

    def bind(self, observation_id: str, object_ids: frozenset[int]) -> None:
        if len(self._bindings) >= 128:
            del self._bindings[next(iter(self._bindings))]
        self._bindings[observation_id] = object_ids

    def object_ids_for(self, observation_ids: Collection[str]) -> frozenset[int]:
        return frozenset(
            object_id
            for key in observation_ids
            for object_id in self._bindings.get(key, ())
        )


def contact_object_ids(
    store: ContactStore, sources: Iterable[object], contact_id: str
) -> frozenset[int]:
    """The DCS objects whose latest observation belongs to `contact_id`;
    empty when the contact is not in `store`."""
    contact = store.contact(contact_id)
    if contact is None:
        return frozenset()
    observation_ids = contact.contributing_observation_ids
    found: set[int] = set()
    for source in sources:
        if isinstance(source, ObjectIdIndex):
            found |= source.object_ids_for(observation_ids)
    return frozenset(found)


@dataclass(frozen=True, slots=True)
class Member:
    """One unit of the target contact, as this poll's world objects give it."""

    object_id: int
    unit_name: str
    lat_deg: float
    lon_deg: float


def live_members(
    object_ids: Collection[int],
    world_objects: dict[str, Any] | None,
    unit_velocity: dict[str, Any] | None,
    done: Collection[str],
) -> list[Member]:
    """The members of `object_ids` in `world_objects` that are still worth
    attacking: not already attacked (`done`, unit names), not burning (the
    threshold Petrovich's perception uses), not dead, and present in a
    fresh unit-velocity feed, which lists only units that exist. An
    unavailable velocity feed proves nothing either way. A unit name DCS
    could not take as a target is skipped."""
    if world_objects is None:
        return []
    objects = world_objects.get("objects")
    if not isinstance(objects, list):
        return []
    samples = unit_velocity.get("samples") if unit_velocity is not None else None
    members: list[Member] = []
    for obj in objects:
        if not isinstance(obj, dict):
            continue
        object_id = _object_id(obj.get("object_id"))
        if object_id is None or object_id not in object_ids:
            continue
        name = obj.get("unit_name")
        lat, lon = _number(obj.get("lat_deg")), _number(obj.get("lon_deg"))
        if not isinstance(name, str) or name in done or lat is None or lon is None:
            continue
        if not _valid_target_name(name):
            continue
        if isinstance(samples, dict):
            sample = samples.get(name)
            if not isinstance(sample, dict):
                continue
            life = _number(sample.get("life"))
            if is_burning(sample.get("life"), sample.get("life0")) or (
                life is not None and life <= 0.0
            ):
                continue
        members.append(
            Member(
                object_id=object_id,
                unit_name=name,
                lat_deg=lat,
                lon_deg=lon,
            )
        )
    return members


def nearest(
    members: list[Member], lat_deg: float | None, lon_deg: float | None
) -> Member | None:
    """The member nearest the wingman; by object id when its position is
    unknown, so the pick is still deterministic."""
    if not members:
        return None
    if lat_deg is None or lon_deg is None:
        return min(members, key=lambda m: m.object_id)
    scale = math.cos(math.radians(lat_deg))
    return min(
        members,
        key=lambda m: (
            math.hypot((m.lon_deg - lon_deg) * scale, m.lat_deg - lat_deg),
            m.object_id,
        ),
    )


def _valid_target_name(name: str) -> bool:
    try:
        parse_command({"kind": "attack", "target": name})
    except WingmanCommandError:
        return False
    return True


def _object_id(value: Any) -> int | None:
    """The world-objects feed's id, as `perception.association` reads it."""
    if isinstance(value, bool):
        return None
    try:
        return int(value)
    except (TypeError, ValueError, OverflowError):
        return None


def _number(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value) if math.isfinite(value) else None
