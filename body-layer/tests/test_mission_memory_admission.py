"""`mission_memory.admission` -- Stage 2's `group`/`air_defence` rules,
against a `ContactStore` built the same way `tests/test_belief_truth_log.
py`'s `_contact` fixture does: a real `ContactStore` with contacts injected
directly into its private dict, which is this codebase's own established
"fake store" pattern for these tests."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any, cast

import pytest

from belief.cardinality import (
    OP_1UNIT,
    OP_TO5UNITS,
    CardinalityBelief,
    new_cardinality_belief,
)
from belief.classification import SpecificityLevel, new_classification_belief
from belief.contacts import Contact, ContactStore, SightingSpan
from belief.events import CONTACT_FIRING_SEEN, CONTACT_LOST, Event
from belief.expected_area import ExpectedAreaCheck
from belief.groups import Group
from belief.iff import IffBelief
from belief.motion import MotionBelief
from belief.position_belief import Covariance2D, PositionEstimate
from mission_memory.admission import (
    FIRED_ON_FOLD_WINDOW_S,
    GROUP_ENTRY_CONFIDENCE_FLOOR,
    RESIGHT_MIN_INTERVAL_S,
    RESIGHT_MOVE_M,
    FiredOnTracker,
    LostContactTracker,
    _iff_info,
    step,
)
from mission_memory.entries import (
    AirDefencePayload,
    FiredOnPayload,
    GroupPayload,
    IffInfo,
)
from mission_memory.query import recall_memory
from mission_memory.store import MissionMemory

_ZERO_COV = Covariance2D(xx=0.0, zz=0.0, xz=0.0)


def _contact(
    *,
    contact_id: str = "CONTACT_1",
    x: float = 1000.0,
    z: float = 0.0,
    class_value: str | None = "OP_BTR",
    level: SpecificityLevel = SpecificityLevel.CLASS,
    confidence: float = 0.9,
    cardinality: CardinalityBelief | None = None,
    motion: MotionBelief | None = None,
    established_sim: float = 0.0,
    source: str = "naked_eye_visual_filtered",
) -> Contact:
    classification = new_classification_belief(
        value=class_value if class_value is not None else "OP_GROUPSOMETHING",
        level=level,
        established_sim=established_sim,
    )
    # `new_classification_belief` seeds the per-level default confidence;
    # override it directly where a test needs a specific value.
    classification = type(classification)(
        value=classification.value,
        level=classification.level,
        confidence=confidence,
        established_sim=classification.established_sim,
    )
    contact = Contact(
        id=contact_id,
        position=PositionEstimate(
            x=x,
            z=z,
            covariance=_ZERO_COV,
            as_of_sim=established_sim,
            fused_at_sim=established_sim,
            fused_covariance=_ZERO_COV,
        ),
        last_alt_m=0.0,
        last_class_raw=class_value or "unknown",
        classification=classification,
        cardinality=(
            cardinality
            if cardinality is not None
            else new_cardinality_belief(OP_1UNIT, established_sim)
        ),
        motion=motion,
        first_seen_sim=established_sim,
        last_seen_sim=established_sim,
    )
    contact.sighting_spans.append(
        SightingSpan(start_sim=established_sim, end_sim=established_sim, source=source)
    )
    return contact


def _store_with(*contacts: Contact) -> ContactStore:
    store = ContactStore()
    for contact in contacts:
        store._contacts[contact.id] = contact
    return store


# --- group rule -----------------------------------------------------------


def test_group_entry_written_once_crossing_the_confidence_floor() -> None:
    contact = _contact(confidence=GROUP_ENTRY_CONFIDENCE_FLOOR + 0.1)
    store = _store_with(contact)
    memory = MissionMemory()

    step(memory, store, now_sim=0.0)
    assert len(memory.entries) == 1
    assert memory.entries[0].kind == "group"
    assert memory.entries[0].belief_ref == "CONTACT_1"

    # `_seen_how`'s output, written once per entry: `optic` is the most
    # recent sighting span's own channel string (`_contact`'s default
    # source, "naked_eye_visual_filtered"), `range_m` is honestly `None`
    # (the sighting source cannot supply a range -- module docstring),
    # and `confidence`/`certainty` are populated from the contact's own
    # belief, not fabricated.
    seen = memory.entries[0].seen
    assert seen is not None
    assert seen.optic == contact.sighting_spans[-1].source
    assert seen.range_m is None
    assert seen.confidence == GROUP_ENTRY_CONFIDENCE_FLOOR + 0.1
    assert seen.certainty == "observed"

    # Same poll state, re-run immediately -- must not write a second time
    # (not enough time has passed, and nothing changed).
    step(memory, store, now_sim=1.0)
    assert len(memory.entries) == 1


def test_presence_only_stationary_group_lost_under_the_nose_stays_recallable() -> None:
    """E7 end to end: a presence-only group, once admitted, stays in
    mission memory through a cockpit-mask "lost" period -- `step` is
    simply never called again for a masked contact (naked-eye emits no
    further percept for it), and `recall_memory` reads the append-only
    log directly, never `ContactStore`'s own current belief, so a
    contact going stale has no bearing on whether its entry is still
    recallable two minutes (120 s of sim-time) later."""
    contact = _contact(
        level=SpecificityLevel.PRESENCE,
        confidence=GROUP_ENTRY_CONFIDENCE_FLOOR + 0.05,
        class_value="OP_GROUPSOMETHING",
    )
    store = _store_with(contact)
    memory = MissionMemory()

    step(memory, store, now_sim=0.0)
    assert len(memory.entries) == 1

    # The contact goes masked here (module docstring: no further percept
    # reaches `step` for it) -- nothing calls `step` again until well
    # past a 2-minute "lost" window (120 s of sim-time), and `recall_
    # memory` never reads `now_sim` at all -- it answers from the
    # append-only log alone.
    recalled = recall_memory(memory)
    assert len(recalled) == 1
    assert recalled[0]["belief_ref"] == "CONTACT_1"


def test_below_confidence_floor_writes_nothing() -> None:
    contact = _contact(confidence=GROUP_ENTRY_CONFIDENCE_FLOOR - 0.1)
    store = _store_with(contact)
    memory = MissionMemory()

    step(memory, store, now_sim=0.0)
    assert memory.entries == []


# --- BL-B108 Stage 4 (Q4, E7; user, 2026-10-31: "keep them too in mission
# memory... regardless of identification level") -- the `nameable`
# (identification-level) gate is gone; `GROUP_ENTRY_CONFIDENCE_FLOOR`
# stays as the first-entry gate at *every* level.


def test_class_level_contact_gets_an_entry_on_founding() -> None:
    """The unchanged case, restated explicitly for `BL-B108`: a class-level
    claim starts at `_DEFAULT_CONFIDENCE_BY_LEVEL[CLASS]` (0.6), already
    above the floor (0.5), so it is admitted the first time `step` sees
    it -- no reinforcement needed. (`test_group_entry_written_once_
    crossing_the_confidence_floor` above already pins this exact
    behaviour via an explicit confidence; this test pins the *default*
    class-level confidence crossing the floor on its own.)"""
    contact = _contact(level=SpecificityLevel.CLASS, confidence=0.6)
    store = _store_with(contact)
    memory = MissionMemory()

    step(memory, store, now_sim=0.0)

    assert len(memory.entries) == 1
    assert memory.entries[0].kind == "group"


def test_held_contact_gets_no_entry_even_above_the_confidence_floor() -> None:
    """`plans/expected-area-look/plan.md` Stage 3a's own "while held"
    bullet -- a held contact (an open `ExpectedAreaCheck`'s `b_id`) is
    excluded from admission entirely, regardless of confidence, because
    its own identity is not yet settled: it may still turn out to be the
    very group A it is held against."""
    contact = _contact(confidence=GROUP_ENTRY_CONFIDENCE_FLOOR + 0.1)
    store = _store_with(contact)
    store.open_check(
        ExpectedAreaCheck(
            b_id=contact.id,
            a_id="A_NOT_PRESENT",
            kind="fold",
            opened_sim=0.0,
            a_snapshot=contact,
        )
    )
    memory = MissionMemory()

    step(memory, store, now_sim=0.0)

    assert memory.entries == []


def test_single_glimpse_presence_only_contact_gets_no_entry() -> None:
    """A presence-only claim starts at `_DEFAULT_CONFIDENCE_BY_LEVEL[
    PRESENCE]` (0.3), well under `GROUP_ENTRY_CONFIDENCE_FLOOR` (0.5) --
    a single glimpse of "something out there" is not remembered, exactly
    as `GROUP_ENTRY_CONFIDENCE_FLOOR`'s own confidence test already
    enforces for any level; this pins it for the specific presence-only
    case `explore-notes.md`'s plan-escalation answer describes."""
    contact = _contact(
        level=SpecificityLevel.PRESENCE, confidence=0.3, class_value="OP_GROUPSOMETHING"
    )
    store = _store_with(contact)
    memory = MissionMemory()

    step(memory, store, now_sim=0.0)

    assert memory.entries == []


def test_presence_only_contact_gets_an_entry_once_reinforcement_lifts_confidence() -> (
    None
):
    """`BL-B108` Stage 4's whole point: a presence-only contact ("group,
    something") that is never classified further still earns a memory
    entry, once enough reinforcing looks lift its confidence to the
    floor -- the `nameable` gate that used to require `CLASS` specificity
    first is gone. `_composition_for` writes this contact's own
    presence-level value/confidence into the entry (its own docstring:
    "stays total"), not an empty composition -- empty is only for a
    contact with no classification value at all (`UNKNOWN`)."""
    contact = _contact(
        level=SpecificityLevel.PRESENCE,
        confidence=GROUP_ENTRY_CONFIDENCE_FLOOR + 0.05,
        class_value="OP_GROUPSOMETHING",
    )
    store = _store_with(contact)
    memory = MissionMemory()

    step(memory, store, now_sim=0.0)

    assert len(memory.entries) == 1
    entry = memory.entries[0]
    assert entry.kind == "group"
    assert isinstance(entry.payload, GroupPayload)
    assert len(entry.payload.composition) == 1
    assert entry.payload.composition[0].op_class == "OP_GROUPSOMETHING"
    assert entry.payload.composition[0].confidence == pytest.approx(
        GROUP_ENTRY_CONFIDENCE_FLOOR + 0.05
    )


def test_jitter_below_resight_move_m_writes_nothing() -> None:
    contact = _contact(confidence=GROUP_ENTRY_CONFIDENCE_FLOOR + 0.1, x=1000.0, z=0.0)
    store = _store_with(contact)
    memory = MissionMemory()
    step(memory, store, now_sim=0.0)
    assert len(memory.entries) == 1

    # Move by less than RESIGHT_MOVE_M and let enough time pass that the
    # interval gate would not itself be the reason nothing is written.
    contact.position = PositionEstimate(
        x=1000.0 + RESIGHT_MOVE_M * 0.1,
        z=0.0,
        covariance=_ZERO_COV,
        as_of_sim=RESIGHT_MIN_INTERVAL_S * 2,
        fused_at_sim=RESIGHT_MIN_INTERVAL_S * 2,
        fused_covariance=_ZERO_COV,
    )
    step(memory, store, now_sim=RESIGHT_MIN_INTERVAL_S * 2)
    assert len(memory.entries) == 1


def test_resight_past_the_move_threshold_strikes_and_appends() -> None:
    contact = _contact(confidence=GROUP_ENTRY_CONFIDENCE_FLOOR + 0.1, x=1000.0, z=0.0)
    store = _store_with(contact)
    memory = MissionMemory()
    step(memory, store, now_sim=0.0)
    first = memory.entries[0]

    contact.position = PositionEstimate(
        x=1000.0 + RESIGHT_MOVE_M * 2,
        z=0.0,
        covariance=_ZERO_COV,
        as_of_sim=RESIGHT_MIN_INTERVAL_S * 2,
        fused_at_sim=RESIGHT_MIN_INTERVAL_S * 2,
        fused_covariance=_ZERO_COV,
    )
    step(memory, store, now_sim=RESIGHT_MIN_INTERVAL_S * 2)

    entries = memory.entries
    assert len(entries) == 2
    assert entries[1].strikes == first.seq
    assert memory.is_struck(first.seq)


def test_resight_within_min_interval_is_suppressed_even_if_moved() -> None:
    contact = _contact(confidence=GROUP_ENTRY_CONFIDENCE_FLOOR + 0.1, x=1000.0, z=0.0)
    store = _store_with(contact)
    memory = MissionMemory()
    step(memory, store, now_sim=0.0)

    contact.position = PositionEstimate(
        x=1000.0 + RESIGHT_MOVE_M * 5,
        z=0.0,
        covariance=_ZERO_COV,
        as_of_sim=1.0,
        fused_at_sim=1.0,
        fused_covariance=_ZERO_COV,
    )
    step(memory, store, now_sim=1.0)
    assert len(memory.entries) == 1


# --- air defence rule ------------------------------------------------------


def test_air_defence_class_always_writes_its_own_entry() -> None:
    """Below the group floor on purpose -- the air-defence rule's
    "always" is independent of `GROUP_ENTRY_CONFIDENCE_FLOOR`."""
    contact = _contact(
        contact_id="CONTACT_AD",
        class_value="OP_SRSAM",
        confidence=GROUP_ENTRY_CONFIDENCE_FLOOR - 0.3,
        source="scope",
    )
    store = _store_with(contact)
    memory = MissionMemory()

    step(memory, store, now_sim=0.0)
    assert len(memory.entries) == 1
    assert memory.entries[0].kind == "air_defence"

    # `seen.optic` tracks whichever channel the contact was actually last
    # sighted through -- "scope" here, not the group test's naked-eye
    # default -- so this also distinguishes "reads the real sighting span"
    # from "hardcodes the common-case string".
    seen = memory.entries[0].seen
    assert seen is not None
    assert seen.optic == "scope"
    assert seen.range_m is None


def test_air_defence_and_group_entries_link_both_ways_eventually() -> None:
    """Two contacts in one `belief.groups.Group`: a non-AD contact and an
    AD contact. Linking is one-directional at write time (Decision 4), so
    the AD entry links to the group entry immediately (written second),
    and the group entry only gains its own link back once it is re-written
    (module docstring's own explanation)."""
    group_contact = _contact(contact_id="CONTACT_GROUP", class_value="OP_BTR")
    ad_contact = _contact(contact_id="CONTACT_AD", class_value="OP_SRSAM")
    store = _store_with(group_contact, ad_contact)
    # `GroupStore.groups` (what `group_for_contact` reads) only returns a
    # group matched on the *most recent* `reconcile()` call -- injected
    # directly here (never calling `reconcile`), so both private fields
    # have to agree by hand: `_last_reconciled_sim` and the group's own
    # `last_observed_sim` must be equal, per `GroupStore.groups`'s filter.
    store._groups._groups = {"GROUP_1": _fake_group(group_contact.id, ad_contact.id)}
    store._groups._last_reconciled_sim = 0.0

    memory = MissionMemory()
    step(memory, store, now_sim=0.0)

    group_entry = next(e for e in memory.entries if e.belief_ref == "CONTACT_GROUP")
    ad_entry = next(e for e in memory.entries if e.belief_ref == "CONTACT_AD")
    assert isinstance(ad_entry.payload, AirDefencePayload)
    assert ad_entry.payload.group_link == group_entry.seq
    # Written in the same pass, before the AD entry existed yet.
    assert isinstance(group_entry.payload, GroupPayload)
    assert group_entry.payload.ad_link is None

    # Force the group contact's own re-write (material change) -- now it
    # can see the AD entry that already exists.
    group_contact.position = PositionEstimate(
        x=group_contact.position.x + RESIGHT_MOVE_M * 2,
        z=0.0,
        covariance=_ZERO_COV,
        as_of_sim=RESIGHT_MIN_INTERVAL_S * 2,
        fused_at_sim=RESIGHT_MIN_INTERVAL_S * 2,
        fused_covariance=_ZERO_COV,
    )
    step(memory, store, now_sim=RESIGHT_MIN_INTERVAL_S * 2)
    second_group_entry = next(
        e
        for e in memory.entries
        if e.belief_ref == "CONTACT_GROUP" and e.seq != group_entry.seq
    )
    assert isinstance(second_group_entry.payload, GroupPayload)
    assert second_group_entry.payload.ad_link == ad_entry.seq


def _fake_group(*member_ids: str) -> Group:
    return Group(
        id="GROUP_1",
        member_contact_ids=frozenset(member_ids),
        established_sim=0.0,
        last_reconciled_sim=0.0,
        last_observed_sim=0.0,
    )


# --- degenerate contact -----------------------------------------------------


def test_nullable_everything_contact_still_produces_a_valid_entry() -> None:
    """No motion belief, default `OP_1UNIT` cardinality, no world-model
    connection (`theatre=None`, `enrichment=None`) -- the common, mostly-
    empty case must still produce a valid, fully-decoded-shape entry
    rather than raising."""
    contact = _contact(
        confidence=GROUP_ENTRY_CONFIDENCE_FLOOR + 0.1,
        cardinality=new_cardinality_belief(OP_TO5UNITS, 0.0),
        motion=None,
    )
    store = _store_with(contact)
    memory = MissionMemory()

    step(memory, store, now_sim=0.0, theatre=None, phase=None, enrichment=None)

    assert len(memory.entries) == 1
    entry = memory.entries[0]
    assert entry.phase is None
    assert entry.pos is not None
    assert entry.pos.lat is None
    assert entry.pos.lon is None
    assert entry.pos.landmark is None
    assert isinstance(entry.payload, GroupPayload)
    assert entry.payload.motion.state is None
    assert entry.payload.motion.dir is None
    assert entry.payload.ad_link is None


# --- Decision 8: lat/lon from believed x/z, via a registered theatre -----


def test_registered_theatre_populates_lat_lon_from_believed_position() -> None:
    """Decision 8's first claim: `lat`/`lon` are `dcs_to_wgs84` applied to
    the believed `x`/`z` -- exercised here against "Syria", a theatre
    actually registered in `dcs_coords.projections.THEATRE_PROJECTIONS`,
    which every other admission test skips by passing `theatre=None`."""
    from dcs_coords import dcs_to_wgs84

    contact = _contact(confidence=GROUP_ENTRY_CONFIDENCE_FLOOR + 0.1, x=1000.0, z=500.0)
    store = _store_with(contact)
    memory = MissionMemory()

    step(memory, store, now_sim=0.0, theatre="Syria")

    assert len(memory.entries) == 1
    pos = memory.entries[0].pos
    assert pos is not None
    expected_lat, expected_lon = dcs_to_wgs84("Syria", 1000.0, 500.0)
    assert pos.lat == expected_lat
    assert pos.lon == expected_lon


def test_unregistered_theatre_yields_null_lat_lon_and_never_raises() -> None:
    """Decision 8's second claim, and the one place in this batch a
    regression could silently reintroduce a crash on the poll thread: an
    unregistered theatre string must not propagate the `ValueError`
    `dcs_to_wgs84` raises for it (`coordinates/__init__.py`) past
    `admission.step` -- a memory write must never kill the poll loop."""
    contact = _contact(confidence=GROUP_ENTRY_CONFIDENCE_FLOOR + 0.1)
    store = _store_with(contact)
    memory = MissionMemory()

    step(memory, store, now_sim=0.0, theatre="Not_A_Registered_Theatre")

    assert len(memory.entries) == 1
    pos = memory.entries[0].pos
    assert pos is not None
    assert pos.lat is None
    assert pos.lon is None


# --- fired_on rule (Stage 3) -------------------------------------------


def _firing_event(contact_id: str, event_id: str, t_sim: float) -> Event:
    return Event(
        id=event_id,
        contact_id=contact_id,
        kind=CONTACT_FIRING_SEEN,
        t_sim=t_sim,
        certainty="observed",
        targets_ownship=True,
    )


def test_two_shots_inside_the_fold_window_produce_one_entry() -> None:
    store = ContactStore()
    memory = MissionMemory()
    tracker = FiredOnTracker()

    store._events.append(_firing_event("CONTACT_SHOOTER", "EVENT_1", 0.0))
    step(memory, store, now_sim=0.0, fired_on_tracker=tracker)

    store._events.append(
        _firing_event("CONTACT_SHOOTER", "EVENT_2", FIRED_ON_FOLD_WINDOW_S * 0.5)
    )
    step(
        memory,
        store,
        now_sim=FIRED_ON_FOLD_WINDOW_S * 0.5,
        fired_on_tracker=tracker,
    )

    fired_on_entries = [e for e in memory.entries if e.kind == "fired_on"]
    assert len(fired_on_entries) == 1


def test_two_shots_outside_the_fold_window_produce_two_entries() -> None:
    store = ContactStore()
    memory = MissionMemory()
    tracker = FiredOnTracker()

    store._events.append(_firing_event("CONTACT_SHOOTER", "EVENT_1", 0.0))
    step(memory, store, now_sim=0.0, fired_on_tracker=tracker)

    store._events.append(
        _firing_event("CONTACT_SHOOTER", "EVENT_2", FIRED_ON_FOLD_WINDOW_S * 2)
    )
    step(
        memory,
        store,
        now_sim=FIRED_ON_FOLD_WINDOW_S * 2,
        fired_on_tracker=tracker,
    )

    fired_on_entries = [e for e in memory.entries if e.kind == "fired_on"]
    assert len(fired_on_entries) == 2
    for entry in fired_on_entries:
        assert isinstance(entry.payload, FiredOnPayload)
        assert entry.payload.targets_ownship is True


def test_fired_on_tracker_never_rescans_already_seen_events() -> None:
    """Each `step` call only looks at events appended since the last call
    -- two shooters' events arriving in the same poll must each still
    produce their own entry, and neither shooter's old event is
    reprocessed on a later poll with no new events."""
    store = ContactStore()
    memory = MissionMemory()
    tracker = FiredOnTracker()

    store._events.append(_firing_event("CONTACT_A", "EVENT_1", 0.0))
    store._events.append(_firing_event("CONTACT_B", "EVENT_2", 0.0))
    step(memory, store, now_sim=0.0, fired_on_tracker=tracker)
    assert len([e for e in memory.entries if e.kind == "fired_on"]) == 2

    # No new events -- a later poll must not re-write either shooter's
    # entry a second time.
    step(memory, store, now_sim=1.0, fired_on_tracker=tracker)
    assert len([e for e in memory.entries if e.kind == "fired_on"]) == 2


# --- lost-contact write (`[[BL-B112]]`, the working-memory -> kneeboard
# hand-off's write half) -----------------------------------------------


def _lost_event(contact_id: str, event_id: str, t_sim: float) -> Event:
    return Event(
        id=event_id,
        contact_id=contact_id,
        kind=CONTACT_LOST,
        t_sim=t_sim,
        certainty="lost",
    )


def test_lost_group_contact_writes_a_terminal_entry_and_strikes_the_prior_one() -> None:
    """A contact that already cleared `GROUP_ENTRY_CONFIDENCE_FLOOR` (one
    standing entry exists) gets a forced terminal snapshot on
    `CONTACT_LOST`, striking the one it replaces -- same continuation
    bookkeeping an ordinary resight uses."""
    contact = _contact(confidence=GROUP_ENTRY_CONFIDENCE_FLOOR + 0.1)
    store = _store_with(contact)
    memory = MissionMemory()
    tracker = LostContactTracker()

    # Founding entry, via the ordinary group rule -- no CONTACT_LOST event
    # yet, so the lost-write path has nothing to act on this poll.
    step(memory, store, now_sim=0.0, lost_contact_tracker=tracker)
    first_entries = [e for e in memory.entries if e.kind == "group"]
    assert len(first_entries) == 1

    # The lost write, a fresh poll's event log, bypassing RESIGHT_MIN_
    # INTERVAL_S entirely (0.0 s since the first entry).
    store._events.append(_lost_event(contact.id, "EVENT_1", 0.0))
    step(memory, store, now_sim=0.0, lost_contact_tracker=tracker)
    group_entries = [e for e in memory.entries if e.kind == "group"]
    assert len(group_entries) == 2
    assert group_entries[1].strikes == group_entries[0].seq


def test_lost_air_defence_contact_always_writes_even_below_the_floor() -> None:
    """The air-defence rule's own "always, no floor" posture, applied
    once more on the way out -- mirrors `test_air_defence_class_always_
    writes_its_own_entry`."""
    contact = _contact(
        contact_id="CONTACT_AD",
        class_value="OP_SRSAM",
        confidence=GROUP_ENTRY_CONFIDENCE_FLOOR - 0.3,
    )
    store = _store_with(contact)
    store._events.append(_lost_event(contact.id, "EVENT_1", 0.0))
    memory = MissionMemory()
    tracker = LostContactTracker()

    step(memory, store, now_sim=0.0, lost_contact_tracker=tracker)
    ad_entries = [e for e in memory.entries if e.kind == "air_defence"]
    # One from the ordinary air-defence rule (always writes), one from
    # the lost write (also always writes) -- both fire in this single
    # `step` call, since the lost write is unconditional for air defence.
    assert len(ad_entries) == 2


def test_lost_group_contact_never_entered_writes_nothing() -> None:
    """Explore-notes.md Q5's own floor logic, applied once more: a
    contact that never cleared `GROUP_ENTRY_CONFIDENCE_FLOOR` on the way
    in (a single glimpse, `memory.latest_entry` is `None`) gets no lost
    note either."""
    contact = _contact(confidence=GROUP_ENTRY_CONFIDENCE_FLOOR - 0.1)
    store = _store_with(contact)
    store._events.append(_lost_event(contact.id, "EVENT_1", 0.0))
    memory = MissionMemory()
    tracker = LostContactTracker()

    step(memory, store, now_sim=0.0, lost_contact_tracker=tracker)
    assert len(memory.entries) == 0


# BL-B12 Amendment 3 / plan check fixes: the lost entry carries the side.


def test_lost_hostile_contact_always_writes_and_stays_hostile() -> None:
    """Round 11, 4: *"it should go to mission memory and stay as hostile"* --
    a unit known only by its fire never cleared the first-entry floor."""
    contact = _contact(confidence=GROUP_ENTRY_CONFIDENCE_FLOOR - 0.1)
    store = _store_with(contact)
    store.held_iff[contact.id] = IffBelief(
        "enemy", "plain", "firing_at_us", hostile=True
    )
    store._events.append(_lost_event(contact.id, "EVENT_1", 0.0))
    memory = MissionMemory()
    step(memory, store, now_sim=0.0, lost_contact_tracker=LostContactTracker())
    (entry,) = memory.entries
    assert entry.iff == IffInfo("enemy", "plain", hostile=True, pilot_set=False)


def test_lost_entry_without_a_verdict_carries_no_side() -> None:
    contact = _contact(confidence=GROUP_ENTRY_CONFIDENCE_FLOOR + 0.1)
    store = _store_with(contact)
    memory = MissionMemory()
    tracker = LostContactTracker()
    step(memory, store, now_sim=0.0, lost_contact_tracker=tracker)
    store._events.append(_lost_event(contact.id, "EVENT_1", 0.0))
    step(memory, store, now_sim=0.0, lost_contact_tracker=tracker)
    assert [e.iff for e in memory.entries] == [None, None]


def test_lost_side_is_what_the_pilot_heard_with_hostile_kept_underneath() -> None:
    """Plan check finding 1: the combined belief (a mate's group verdict, the
    pilot's side), not the contact's own held judgement; U17: hostile kept
    under the pilot's side."""
    contact = _contact()
    store = _store_with(contact)
    mate_view = cast(
        Any,
        SimpleNamespace(
            iff_facts={contact.id: {"verdict": "enemy", "strength": "suspected"}}
        ),
    )
    assert _iff_info(store, contact, mate_view) == IffInfo(
        "enemy", "suspected", hostile=False, pilot_set=False
    )
    store.held_iff[contact.id] = IffBelief(
        "enemy", "plain", "firing_at_us", hostile=True
    )
    pilot_view = cast(
        Any,
        SimpleNamespace(
            iff_facts={
                contact.id: {
                    "verdict": "friendly",
                    "strength": "plain",
                    "hostile": False,
                    "pilot_set": True,
                }
            }
        ),
    )
    assert _iff_info(store, contact, pilot_view) == IffInfo(
        "friendly", "plain", hostile=True, pilot_set=True
    )


def test_lost_contact_tracker_never_rescans_already_seen_events() -> None:
    """`FiredOnTracker`'s own dedup guarantee, mirrored."""
    contact = _contact(confidence=GROUP_ENTRY_CONFIDENCE_FLOOR + 0.1)
    store = _store_with(contact)
    memory = MissionMemory()
    tracker = LostContactTracker()

    step(memory, store, now_sim=0.0, lost_contact_tracker=tracker)
    first_count = len(memory.entries)

    store._events.append(_lost_event(contact.id, "EVENT_1", 1.0))
    step(memory, store, now_sim=1.0, lost_contact_tracker=tracker)
    after_first_lost = len(memory.entries)
    assert after_first_lost == first_count + 1

    # No new events -- a later poll must not re-process the same
    # CONTACT_LOST event a second time.
    step(memory, store, now_sim=2.0, lost_contact_tracker=tracker)
    assert len(memory.entries) == after_first_lost


def test_lost_contact_tracker_reset_for_new_mission_rescans_from_zero() -> None:
    """`FiredOnTracker.reset_for_new_mission`'s own direct twin -- without
    this, `_scanned_event_count` would keep indexing into a fresh
    mission's `ContactStore.events` by the old mission's length."""
    tracker = LostContactTracker()
    tracker._scanned_event_count = 5
    tracker.reset_for_new_mission()
    assert tracker._scanned_event_count == 0
