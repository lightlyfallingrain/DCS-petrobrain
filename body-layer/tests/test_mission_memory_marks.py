"""`mission_memory.marks` -- `mark_here`/`mark_target`/`mark_offset`/
`mark_snail`, Stage 3/`plans/set-mark/plan.md` Stage 4."""

from __future__ import annotations

from belief.cardinality import OP_1UNIT, new_cardinality_belief
from belief.classification import SpecificityLevel, new_classification_belief
from belief.contacts import Contact, ContactStore
from belief.position_belief import Covariance2D, PositionEstimate
from mission_memory.entries import MarkPayload
from mission_memory.marks import mark_here, mark_offset, mark_snail, mark_target
from mission_memory.store import MissionMemory

_ZERO_COV = Covariance2D(xx=0.0, zz=0.0, xz=0.0)


def _contact(
    contact_id: str = "CONTACT_1", x: float = 1000.0, z: float = 0.0
) -> Contact:
    return Contact(
        id=contact_id,
        position=PositionEstimate(
            x=x,
            z=z,
            covariance=_ZERO_COV,
            as_of_sim=0.0,
            fused_at_sim=0.0,
            fused_covariance=_ZERO_COV,
        ),
        last_alt_m=0.0,
        last_class_raw="OP_BTR",
        classification=new_classification_belief(
            value="OP_BTR", level=SpecificityLevel.CLASS, established_sim=0.0
        ),
        cardinality=new_cardinality_belief(OP_1UNIT, 0.0),
    )


def test_mark_here_writes_an_ownship_anchored_entry_with_no_altitude() -> None:
    """D1: every mark is `(x, z)` only -- `y` is always `None`, even for
    "mark current position" (not "on the ground"/terrain elevation, and
    not ownship's own altitude)."""
    memory = MissionMemory()
    entry = mark_here(memory, 500.0, 1500.0, now_sim=0.0)

    assert entry.kind == "mark"
    assert entry.provenance == "commanded"
    assert entry.belief_ref is None
    assert isinstance(entry.payload, MarkPayload)
    assert entry.payload.anchor == "ownship"
    assert entry.pos is not None
    assert (entry.pos.x, entry.pos.z, entry.pos.y) == (500.0, 1500.0, None)


def test_mark_here_indices_are_minted_through_append_and_never_reused() -> None:
    """The index comes from `store.MissionMemory.append`, the single
    construction site -- `marks.py` never mints its own, and a struck
    mark's number is retired with it (Co-moving Fields table)."""
    memory = MissionMemory()
    first = mark_here(memory, 0.0, 0.0, now_sim=0.0, label="LZ")
    second = mark_here(memory, 0.0, 0.0, now_sim=1.0, label="FARP")

    assert isinstance(first.payload, MarkPayload)
    assert isinstance(second.payload, MarkPayload)
    assert first.payload.index == 1
    assert second.payload.index == 2

    # Strike the first mark (an "update mark 1" path this plan does not
    # build yet, but the store must still honour the invariant if one
    # ever did): a replacement never reuses the struck mark's own number.
    third = memory.append(
        kind="mark",
        provenance="commanded",
        t_sim=2.0,
        phase=None,
        pos=None,
        seen=None,
        belief_ref=None,
        strikes=first.seq,
        payload=MarkPayload(index=0, label="LZ (moved)", anchor="ownship"),
    )
    assert isinstance(third.payload, MarkPayload)
    assert third.payload.index == 3
    assert memory.is_struck(first.seq)


def test_mark_target_writes_the_targets_believed_position_with_no_altitude() -> None:
    """D1: `mark_target` never reads `contact.last_alt_m` any more --
    `y` is `None`, same as every other mark kind."""
    contacts = ContactStore()
    contact = _contact(x=2000.0, z=500.0)
    contacts._contacts[contact.id] = contact
    memory = MissionMemory()

    entry = mark_target(memory, contacts, contact.id, now_sim=0.0)

    assert entry is not None
    # A mark is not a contact (2026-12-13): position only, no reference.
    assert entry.belief_ref is None
    assert isinstance(entry.payload, MarkPayload)
    assert entry.payload.anchor == "target"
    assert entry.pos is not None
    assert (entry.pos.x, entry.pos.z, entry.pos.y) == (2000.0, 500.0, None)


def test_mark_target_unknown_contact_returns_none() -> None:
    memory = MissionMemory()
    result = mark_target(memory, ContactStore(), "CONTACT_NOPE", now_sim=0.0)
    assert result is None
    assert memory.entries == []


def test_mark_here_registered_theatre_populates_lat_lon() -> None:
    """Decision 8's first claim, on `marks.py`'s own `_mark_position` --
    every other test in this file passes `theatre=None` (the default),
    which skips the `if theatre is not None:` branch entirely."""
    from dcs_coords import dcs_to_wgs84

    memory = MissionMemory()
    entry = mark_here(memory, 1000.0, 500.0, now_sim=0.0, theatre="Syria")

    assert entry.pos is not None
    expected_lat, expected_lon = dcs_to_wgs84("Syria", 1000.0, 500.0)
    assert entry.pos.lat == expected_lat
    assert entry.pos.lon == expected_lon


def test_mark_here_unregistered_theatre_yields_null_lat_lon_and_never_raises() -> None:
    """Decision 8's second claim on `marks.py`: an unregistered theatre
    must not propagate `dcs_to_wgs84`'s `ValueError` past `mark_here` --
    a memory write must never kill the poll loop."""
    memory = MissionMemory()
    entry = mark_here(memory, 0.0, 0.0, now_sim=0.0, theatre="Not_A_Registered_Theatre")

    assert entry.pos is not None
    assert entry.pos.lat is None
    assert entry.pos.lon is None


def test_mark_offset_writes_an_offset_anchored_entry_with_no_altitude() -> None:
    memory = MissionMemory()
    entry = mark_offset(memory, 3000.0, 4000.0, now_sim=0.0)

    assert entry.kind == "mark"
    assert entry.belief_ref is None
    assert isinstance(entry.payload, MarkPayload)
    assert entry.payload.anchor == "offset"
    assert entry.pos is not None
    assert (entry.pos.x, entry.pos.z, entry.pos.y) == (3000.0, 4000.0, None)


def test_mark_snail_writes_a_snail_anchored_entry_with_no_altitude() -> None:
    memory = MissionMemory()
    entry = mark_snail(memory, 7000.0, 8000.0, now_sim=0.0)

    assert entry.kind == "mark"
    assert entry.belief_ref is None
    assert isinstance(entry.payload, MarkPayload)
    assert entry.payload.anchor == "snail"
    assert entry.pos is not None
    assert (entry.pos.x, entry.pos.z, entry.pos.y) == (7000.0, 8000.0, None)


def test_a_target_mark_is_not_part_of_the_contacts_chain() -> None:
    """A mark is not a contact (user, 2026-12-13): the contact's own
    mission-memory chain never names the target mark, so a later sighting
    entry for the contact neither compares against nor strikes it -- and
    the mark can still gain its DCS height afterwards."""
    from mission_memory.marks import add_mark_elevation
    from mission_memory.query import chain_for

    memory = MissionMemory()
    contacts = ContactStore()
    contact = _contact()
    contacts._contacts[contact.id] = contact
    mark = mark_target(memory, contacts, contact.id, now_sim=0.0)
    assert mark is not None

    assert memory.latest_entry(contact.id) is None
    assert chain_for(memory, contact.id) == []
    sighting = memory.append(
        kind="fired_on",
        provenance="observed",
        t_sim=1.0,
        phase=None,
        pos=None,
        seen=None,
        belief_ref=contact.id,
        strikes=None,
        payload=mark.payload,
    )
    assert not memory.is_struck(mark.seq)
    updated = add_mark_elevation(memory, mark, 42.0)
    assert updated is not None and updated.belief_ref is None
    assert memory.latest_live_seq(contact.id) == sighting.seq
