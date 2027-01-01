"""Read-only projection of one Wingbrain's belief for Lua rules."""

from __future__ import annotations

import math
from typing import TYPE_CHECKING, NotRequired, TypedDict

from belief.classification import SpecificityLevel, parent_class_of
from belief.decay import certainty_of

if TYPE_CHECKING:
    from belief.contacts import Contact, ContactStore


class UnitView(TypedDict):
    belief_id: str
    x: float
    z: float
    altitude_m: NotRequired[float]
    iff: NotRequired[str]
    unit_class: NotRequired[str]
    unit_type: NotRequired[str]
    destroyed: NotRequired[bool]


class SelectionView(TypedDict):
    belief_id: str
    unit: NotRequired[UnitView]
    group: list[UnitView]


class WingmanContactView(TypedDict):
    selected_targets: list[SelectionView]
    groups: NotRequired[list[list[UnitView]]]


def _unit_view(store: ContactStore, contact: Contact) -> UnitView:
    view: UnitView = {
        "belief_id": contact.id,
        "x": contact.position.x,
        "z": contact.position.z,
    }
    percept = contact.last_percept
    if percept is not None:
        altitude = percept.estimated_altitude_m
        if altitude is None:
            altitude = percept.surface_alt_m
        if altitude is not None and math.isfinite(altitude):
            view["altitude_m"] = altitude
    held = store.held_iff.get(contact.id)
    iff = store.pilot_iff.get(contact.id)
    if iff is None and held is not None:
        iff = held.verdict
    if iff is not None:
        view["iff"] = iff
    classification = contact.classification
    if (
        classification.value is not None
        and classification.level >= SpecificityLevel.CLASS
    ):
        unit_class = parent_class_of(classification.value)
        if unit_class is not None:
            view["unit_class"] = unit_class
        if classification.level == SpecificityLevel.TYPE:
            view["unit_type"] = classification.value
    # The belief store does not currently have a per-unit destruction verdict.
    return view


def contact_view(
    store: ContactStore,
    selection: str | None,
    now_sim: float | None,
    origin: tuple[float, float] | None,
) -> WingmanContactView:
    """Project current contacts while the caller owns the actor's contact lock."""
    view: WingmanContactView = {"selected_targets": []}
    contacts = {
        c.id: c
        for c in store.contacts
        if now_sim is None or certainty_of(c, now_sim) != "lost"
    }
    units = {
        cid: c
        for cid, c in contacts.items()
        if c.cardinality.lo == c.cardinality.hi == 1 and not store.has_open_check(cid)
    }

    grouped: set[str] = set()
    groups: list[list[str]] = []
    selected_group: list[str] = []
    for group in store.groups:
        members = sorted(group.member_contact_ids & units.keys())
        grouped.update(members)
        if members:
            groups.append(members)
        if selection in group.member_contact_ids:
            selected_group = members
    groups.extend([cid] for cid in units.keys() - grouped)
    if selection is not None and selection in contacts:
        if selection in units and selection not in grouped:
            selected_group = [selection]
        selected: SelectionView = {
            "belief_id": selection,
            "group": [_unit_view(store, units[cid]) for cid in selected_group],
        }
        if selection in units:
            selected["unit"] = _unit_view(store, units[selection])
        view["selected_targets"].append(selected)
    if origin is not None:
        nearby = (
            group
            for group in groups
            if any(
                math.dist(origin, (units[cid].position.x, units[cid].position.z))
                <= 5_000.0
                for cid in group
            )
        )
        view["groups"] = [
            [_unit_view(store, units[cid]) for cid in group] for group in sorted(nearby)
        ]
    return view
