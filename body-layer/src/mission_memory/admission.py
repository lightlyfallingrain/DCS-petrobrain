"""The worth-remembering admission rules -- plan Decision 3.

Imports `belief` (the one direction Decision 1 allows); reads a settled
`ContactStore`; calls `store.MissionMemory.append` to write entries, never
constructing `Entry` itself (`tests/test_mission_memory_store.py`'s
`test_admission_and_marks_never_construct_entry_directly` enforces this).
Holds every tuning constant Stage 2/3 introduce.

**Stage 2 added the `group` and `air_defence` rules. Stage 3 adds
`fired_on`** -- a `CONTACT_FIRING_SEEN` event is itself a belief-state
transition `ContactStore.tick()` already materialises, so it belongs here
alongside the other two rather than in `marks.py` (the commanded-mark
path, which has no belief-state transition to react to at all -- a mark
is synchronous on a pilot command, Decision 3's own `mark` row). `mark` is
Stage 3's other addition, in `marks.py`. `attack_run` is deferred (plan's
effort/value flag).

**Writer is driven by belief-state transitions, not by percepts or
callouts** (Decision 3): `step` is called once per poll, from
`_mission_memory_step` in `body.py`, after `ContactStore.tick()` has
settled this poll's belief and before any speech is drained.

**`Contact.last_percept` is not read here.** That field's own docstring
(`belief/contacts.py`) names `belief.attack_run` as its one sanctioned
reader outside the fields already pulled onto `Contact` itself; this
module lives outside `belief/` entirely and has no standing exception.
`SeenHow.optic` is instead read from `Contact.sighting_spans[-1].source`
-- the same channel-identifier string, already a legitimate per-contact
field -- and `SeenHow.range_m` stays `None` (the schema's own nullable
field for exactly this case: a real fact genuinely unavailable here)."""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Final

import tuning
from belief.classification import AIR_DEFENSE_OP_CLASSES, parent_class_of
from belief.contacts import Contact, ContactStore
from belief.decay import certainty_of
from belief.enrichment import EnrichmentContext
from belief.events import CONTACT_FIRING_SEEN, CONTACT_LOST
from belief.mission_phase import MissionPhaseInfo
from belief.speech import cardinality_phrase
from belief.threat import envelope_for
from dcs_coords import dcs_to_wgs84
from mission_memory.entries import (
    AirDefencePayload,
    CompositionItem,
    Entry,
    EntryPosition,
    FiredOnPayload,
    GroupPayload,
    IffInfo,
    MotionInfo,
    PhaseInfo,
    SeenHow,
    ThreatInfo,
)
from mission_memory.store import MissionMemory
from perception import object_model

#: Decision 3's admission floor for the `group` rule: a contact's
#: classification confidence must be held at or above this value before
#: its first memory entry is written, at *whatever* identification level
#: it has (`BL-B108` Stage 4 dropped the separate `CLASS`-specificity
#: gate this comment used to also require -- user, 2026-10-31: "keep the
#: confidence floor" while every group is kept regardless of level).
#: **Reuse-before-declaring per the plan** -- searched for an existing
#: "is this nameable yet" threshold on the describe/callout path
#: (`grep -rn "confidence >=\|CONFIDENCE_FLOOR" src/belief/`, 2026-10-17)
#: and found none: `classification.py`'s per-level confidences
#: (`_DEFAULT_CONFIDENCE_BY_LEVEL`) are starting values for a fold, not a
#: gate anything already checks before speaking or describing a class.
#: So this is a new key, not a second copy of an existing one.
GROUP_ENTRY_CONFIDENCE_FLOOR: Final[float] = tuning.fraction(
    "mission_memory.admission.GROUP_ENTRY_CONFIDENCE_FLOOR",
    0.5,
    status="agreed-guess",
)

#: Minimum believed-position displacement, in metres, a re-sighting must
#: show before a new group/air-defence memory line is written in place of
#: the standing one -- set this too low and the log churns on ordinary
#: position-belief jitter rather than real movement, since `belief.
#: position_belief.PositionEstimate` is a continuously fused estimate
#: carrying per-look noise, not the discrete ~500 m step buckets an
#: earlier model used. Unmeasured; Sortie A (plan's Implementation Plan)
#: is what actually calibrates this.
RESIGHT_MOVE_M: Final[float] = tuning.real(
    "mission_memory.admission.RESIGHT_MOVE_M",
    250.0,
    lo=50.0,
    hi=2000.0,
    status="agreed-guess",
)

#: The minimum sim-time, in seconds, between two memory entries for the
#: same contact -- even a genuine material change (Decision 3's "material
#: change" test) must wait this long since that contact's last entry
#: before it is written again, so a contact oscillating right at the
#: `RESIGHT_MOVE_M` boundary cannot flap the log every poll.
RESIGHT_MIN_INTERVAL_S: Final[float] = tuning.real(
    "mission_memory.admission.RESIGHT_MIN_INTERVAL_S",
    60.0,
    lo=5.0,
    hi=600.0,
    status="agreed-guess",
)

#: How long, in seconds, a `fired_on` entry for one shooter suppresses a
#: second entry from the same shooter -- the user's own "~2 min" (explore
#: notes, Decision 5), stated there as a tunable. Two shots inside this
#: window from one shooter fold into the one standing entry; past it, a
#: new one is written.
FIRED_ON_FOLD_WINDOW_S: Final[float] = tuning.real(
    "mission_memory.admission.FIRED_ON_FOLD_WINDOW_S",
    120.0,
    lo=10.0,
    hi=900.0,
    status="judgement",
)


def to_phase_info(phase: MissionPhaseInfo | None) -> PhaseInfo | None:
    """Public since Stage 5: `mission_memory.tools.remember_location` (the
    brain-facing mark tool) needs the same `belief.mission_phase.
    MissionPhaseInfo` -> `mission_memory.entries.PhaseInfo` conversion this
    module already does for observed entries, and duplicating a
    one-line-but-coupled conversion in a second file is exactly the kind
    of divergence this project's tuning-comment lesson warns about for
    numbers -- the same applies to a type mapping."""
    if phase is None:
        return None
    return PhaseInfo(name=phase.name, waypoint_index=phase.waypoint_index)


def _composition_for(contact: Contact) -> tuple[CompositionItem, ...]:
    """One contact's own classification/cardinality, as the single-element
    composition list a per-contact entry carries. Empty when the contact
    has no classification value at all (`UNKNOWN` level) -- callers only
    reach this once a class-level-or-above check has already passed, but
    it stays total rather than assuming that.

    `immobile` (`[[BL-B112]]`) is resolved via `object_model.profile_for`
    on `contact.last_class_raw` -- the same resolution `belief.
    association_over_time.contact_growth_rate_mps` already applies for the
    growth rate itself, so a contact's immobility is read through one
    path here, not re-derived from the (possibly coarser) `value` this
    composition item carries."""
    value = contact.classification.value
    if value is None:
        return ()
    word = cardinality_phrase(contact.cardinality.lo, contact.cardinality.hi)
    profile = object_model.profile_for(contact.last_class_raw)
    return (
        CompositionItem(
            op_class=value,
            lo=contact.cardinality.lo,
            hi=contact.cardinality.hi,
            confidence=contact.classification.confidence,
            count_word=word,
            immobile=profile.immobile,
        ),
    )


def _motion_info(contact: Contact) -> MotionInfo:
    state = contact.motion.state if contact.motion is not None else None
    # `dir` stays `None` through Stage 2/3 -- no direction belief exists
    # yet (plan Decision 2, point 1; explore-notes.md's two gaps).
    return MotionInfo(state=state, dir=None)


def _seen_how(contact: Contact, now_sim: float) -> SeenHow | None:
    """See module docstring on why this reads `sighting_spans`, never
    `last_percept`. `None` only for a contact with no sighting span at
    all, which `ContactStore.ingest`/`from_percept` never produces -- kept
    as a graceful `None` rather than assumed impossible, consistent with
    `pos`/`seen`'s own nullable schema."""
    if not contact.sighting_spans:
        return None
    return SeenHow(
        optic=contact.sighting_spans[-1].source,
        range_m=None,
        confidence=contact.classification.confidence,
        certainty=certainty_of(contact, now_sim),
    )


def _build_entry_position(
    contact: Contact,
    contacts: ContactStore,
    now_sim: float,
    theatre: str | None,
    enrichment: EnrichmentContext | None,
) -> EntryPosition:
    """Decision 8: every position comes from the *believed* `x`/`z`, never
    a DCS ground-truth position. `lat`/`lon` -- `dcs_to_wgs84` on the
    believed `x`/`z` -- are `None` for an unregistered theatre (caught,
    never raised past here: a memory write must never kill the poll
    loop). `landmark` is populated only from `enrichment.semantic_facts_for`'s
    own near-fact radius (via `EnrichmentContext.cache.get_or_compute`,
    reusing its per-contact cache rather than recomputing) -- `None`,
    the common case, when no `EnrichmentContext` is wired or no fact is
    in range (Decision 9)."""
    position = contact.position
    lat: float | None = None
    lon: float | None = None
    if theatre is not None:
        try:
            lat, lon = dcs_to_wgs84(theatre, position.x, position.z)
        except ValueError:
            lat, lon = None, None

    landmark: str | None = None
    if enrichment is not None:
        _world_position, facts = enrichment.cache.get_or_compute(
            enrichment.conn, enrichment.theatre, contacts, contact, now_sim
        )
        if facts:
            landmark = facts[0].text

    return EntryPosition(
        x=position.x,
        z=position.z,
        y=contact.last_alt_m,
        uncertainty_m=position.radius_m(),
        as_of_sim=position.as_of_sim,
        lat=lat,
        lon=lon,
        landmark=landmark,
    )


def _group_link_for(
    contacts: ContactStore, memory: MissionMemory, contact: Contact
) -> int | None:
    """The latest live memory entry's `seq` for some *other* member of
    `contact`'s `belief.groups.Group`, if it belongs to one with more than
    one member and that other member already has a written entry.

    **One-directional at write time, by design.** Decision 4 forbids
    mutating a past entry, so a group-mate written *before* `contact`
    cannot be retroactively linked -- it only gains the link the next time
    *it itself* is re-written (a resight or material change). Both
    `group`/`air_defence` entries call this the same way, which is what
    makes the link eventually symmetric across the two kinds without
    either one ever being edited in place."""
    group = contacts.group_for_contact(contact.id)
    if group is None or len(group.member_contact_ids) < 2:
        return None
    for other_id in group.member_contact_ids:
        if other_id == contact.id:
            continue
        seq = memory.latest_live_seq(other_id)
        if seq is not None:
            return seq
    return None


def _composition_changed(
    previous: tuple[CompositionItem, ...], current: tuple[CompositionItem, ...]
) -> bool:
    if len(previous) != len(current):
        return True
    for prev_item, cur_item in zip(previous, current):
        if prev_item.op_class != cur_item.op_class:
            return True
        if prev_item.lo != cur_item.lo or prev_item.hi != cur_item.hi:
            return True
    return False


def _material_change(
    last_entry: Entry,
    position_x: float,
    position_z: float,
    composition: tuple[CompositionItem, ...],
    motion: MotionInfo,
) -> bool:
    """Decision 3's "material change" test: believed position moved at
    least `RESIGHT_MOVE_M`, **or** composition changed class or
    cardinality bucket, **or** motion state changed. Does not itself
    check `RESIGHT_MIN_INTERVAL_S` -- callers gate on that separately,
    since it applies identically whether or not this test fires."""
    if last_entry.pos is not None:
        moved_m = math.hypot(
            position_x - last_entry.pos.x, position_z - last_entry.pos.z
        )
        if moved_m >= RESIGHT_MOVE_M:
            return True
    last_payload = last_entry.payload
    if isinstance(last_payload, (GroupPayload, AirDefencePayload)):
        if _composition_changed(last_payload.composition, composition):
            return True
        if isinstance(last_payload, GroupPayload) and last_payload.motion.state != (
            motion.state
        ):
            return True
    return False


def _maybe_write_entry_for_contact(
    memory: MissionMemory,
    contacts: ContactStore,
    contact: Contact,
    now_sim: float,
    theatre: str | None,
    phase: PhaseInfo | None,
    enrichment: EnrichmentContext | None,
) -> None:
    """`BL-B108` Stage 4 (Q4, E7; user, 2026-10-31: "keep them too in
    mission memory... regardless of identification level"): the
    `nameable` (identification-level) gate is gone -- a presence-only
    "group, something" contact is admitted on exactly the same footing
    as a class-level one, once `GROUP_ENTRY_CONFIDENCE_FLOOR` is cleared.
    `GROUP_ENTRY_CONFIDENCE_FLOOR` itself **stays** (the user's plan-
    escalation answer, "keep the confidence floor") -- a single glimpse
    still gets no entry; `_composition_for` already writes an empty
    composition for an `UNKNOWN`-level contact (its own docstring's
    "stays total"), so there is nothing further to special-case here for
    the lowest level."""
    classification = contact.classification
    is_air_defence = (
        classification.value is not None
        and parent_class_of(classification.value) in AIR_DEFENSE_OP_CLASSES
    )

    if is_air_defence:
        _maybe_write_air_defence(
            memory, contacts, contact, now_sim, theatre, phase, enrichment
        )
        return

    if classification.confidence < GROUP_ENTRY_CONFIDENCE_FLOOR:
        last = memory.latest_entry(contact.id)
        if last is None:
            # Not yet confident enough for a *first* entry, at whatever
            # identification level.
            return
        # Already has a standing entry from when confidence was at or
        # above the floor (e.g. a contradiction knocked it back down
        # since) -- Stage 2 does not retract a standing entry on a
        # confidence dip, it only stops offering new material-change
        # writes until confidence recovers. Falling through to the
        # material-change check below with the current (sub-floor)
        # confidence is deliberate: a real position/class/motion change
        # is still worth recording even while confidence is temporarily
        # low.
    _write_group_entry(memory, contacts, contact, now_sim, theatre, phase, enrichment)


def _write_group_entry(
    memory: MissionMemory,
    contacts: ContactStore,
    contact: Contact,
    now_sim: float,
    theatre: str | None,
    phase: PhaseInfo | None,
    enrichment: EnrichmentContext | None,
) -> None:
    composition = _composition_for(contact)
    motion = _motion_info(contact)
    last_entry = memory.latest_entry(contact.id)

    if last_entry is not None:
        if now_sim - last_entry.t_sim < RESIGHT_MIN_INTERVAL_S:
            return
        if not _material_change(
            last_entry, contact.position.x, contact.position.z, composition, motion
        ):
            return

    pos = _build_entry_position(contact, contacts, now_sim, theatre, enrichment)
    memory.append(
        kind="group",
        provenance="observed",
        t_sim=now_sim,
        phase=phase,
        pos=pos,
        seen=_seen_how(contact, now_sim),
        belief_ref=contact.id,
        strikes=last_entry.seq if last_entry is not None else None,
        payload=GroupPayload(
            composition=composition,
            motion=motion,
            ad_link=_group_link_for(contacts, memory, contact),
        ),
    )


def _maybe_write_air_defence(
    memory: MissionMemory,
    contacts: ContactStore,
    contact: Contact,
    now_sim: float,
    theatre: str | None,
    phase: PhaseInfo | None,
    enrichment: EnrichmentContext | None,
) -> None:
    """Decision 3's `air_defence` rule: always its own entry, independent
    of `GROUP_ENTRY_CONFIDENCE_FLOOR` (the table's "always" -- air-defence
    identification is treated as worth recording the moment the class
    resolves, not gated on the same nameability floor as an ordinary
    group)."""
    composition = _composition_for(contact)
    motion = _motion_info(contact)
    last_entry = memory.latest_entry(contact.id)

    if last_entry is not None:
        if now_sim - last_entry.t_sim < RESIGHT_MIN_INTERVAL_S:
            return
        if not _material_change(
            last_entry, contact.position.x, contact.position.z, composition, motion
        ):
            return

    threat_envelope = envelope_for(contact.classification)
    threat = (
        ThreatInfo(
            envelope_m=threat_envelope.range_max_m,
            source=contact.classification.value,
        )
        if threat_envelope is not None and contact.classification.value is not None
        else None
    )
    pos = _build_entry_position(contact, contacts, now_sim, theatre, enrichment)
    memory.append(
        kind="air_defence",
        provenance="observed",
        t_sim=now_sim,
        phase=phase,
        pos=pos,
        seen=_seen_how(contact, now_sim),
        belief_ref=contact.id,
        strikes=last_entry.seq if last_entry is not None else None,
        payload=AirDefencePayload(
            composition=composition,
            group_link=_group_link_for(contacts, memory, contact),
            threat=threat,
        ),
    )


@dataclass
class FiredOnTracker:
    """Per-shooter suppression state for the `fired_on` rule (Decision 3,
    Stage 3). Owned by the poll loop -- one instance per run, passed into
    every `step` call, the same lifetime `MissionMemory` itself has in
    `body.py`'s two poll loops. Deliberately **not** state on
    `MissionMemory`: it is this one admission rule's own bookkeeping,
    not a property of the store."""

    #: How many of `ContactStore.events` have already been scanned --
    #: every `step` call only looks at events appended since the last one,
    #: so a long-lived sortie's growing event log is never rescanned from
    #: the start.
    _scanned_event_count: int = 0
    #: Shooter contact id -> the `t_sim` a `fired_on` entry was last
    #: written for it.
    _last_write_sim: dict[str, float] = field(default_factory=dict)

    def reset_for_new_mission(self) -> None:
        """Give a clean slate on a genuine DCS mission (re)start (`BL-15`,
        Batch 2 review follow-up -- this tracker predates `BL-15` and was
        not brought under its reset mechanism when `ContactStore.
        reset_for_new_mission`/`TaskStore.reset_for_new_mission` were
        added). Without this, `_scanned_event_count` keeps indexing into
        `ContactStore.events` by the *old* mission's length after
        `_reset_mission_state` has reset that list back to empty --
        `events[_scanned_event_count:]` then silently returns nothing
        until the new mission's own event log grows past the old count,
        so `fired_on` mission-memory entries stop being written for an
        arbitrary stretch after every restart. `_last_write_sim` is keyed
        by contact id, which is also mission-scoped (`ContactStore` mints
        fresh ids per mission), so a stale entry there is equally wrong
        even though a collision is unlikely. Re-invokes `__init__`, same
        "every field is mission-scoped, nothing to preserve" idiom
        `ContactStore.reset_for_new_mission` already uses."""
        self.__init__()  # type: ignore[misc]


def _write_fired_on_entries(
    memory: MissionMemory,
    contacts: ContactStore,
    tracker: FiredOnTracker,
    now_sim: float,
    phase: PhaseInfo | None,
) -> None:
    """Decision 3's `fired_on` rule: one entry per `CONTACT_FIRING_SEEN`
    event, suppressed per shooter for `FIRED_ON_FOLD_WINDOW_S` -- two
    shots from one shooter inside the window fold into the one standing
    entry (no strike/replace; the suppressed shot simply writes nothing),
    and a shot past the window writes a fresh one."""
    events = contacts.events
    new_events = events[tracker._scanned_event_count :]
    tracker._scanned_event_count = len(events)

    for event in new_events:
        if event.kind != CONTACT_FIRING_SEEN:
            continue
        shooter_id = event.contact_id
        last_write = tracker._last_write_sim.get(shooter_id)
        if last_write is not None and now_sim - last_write < FIRED_ON_FOLD_WINDOW_S:
            continue
        memory.append(
            kind="fired_on",
            provenance="observed",
            t_sim=now_sim,
            phase=phase,
            pos=None,
            seen=None,
            belief_ref=shooter_id,
            strikes=None,
            payload=FiredOnPayload(
                shooter_seq=memory.latest_live_seq(shooter_id),
                shooter_ref=shooter_id,
                targets_ownship=event.targets_ownship,
            ),
        )
        tracker._last_write_sim[shooter_id] = now_sim


@dataclass
class LostContactTracker:
    """Per-run scan-cursor state for the `[[BL-B112]]` lost-contact
    write (explore-notes.md, user: *"'lost' contacts need to go to
    mission memory"*) -- `FiredOnTracker`'s direct sibling, same shape and
    same reasoning for existing: owned by the poll loop, lives for its
    whole run, and is not state on `MissionMemory` itself."""

    #: `FiredOnTracker._scanned_event_count`'s own twin -- see that
    #: field's docstring.
    _scanned_event_count: int = 0

    def reset_for_new_mission(self) -> None:
        """`FiredOnTracker.reset_for_new_mission`'s own twin, same
        reasoning: without this, `_scanned_event_count` keeps indexing
        into `ContactStore.events` by the *old* mission's length after a
        genuine DCS mission (re)start resets that list back to empty."""
        self.__init__()  # type: ignore[misc]


def _iff_info(
    contacts: ContactStore, contact: Contact, enrichment: EnrichmentContext | None
) -> IffInfo | None:
    """What the pilot last heard of `contact`'s side (`EnrichmentContext.
    iff_facts`, after group combination and the pilot's side -- BL-B12 plan
    check fixes), with the hostile Petrovich saw kept even under a pilot
    side that hides it (U17), and a hostile his group's disagreement left
    unsaid. `None` when there was no verdict."""
    facts = enrichment.iff_facts.get(contact.id) if enrichment is not None else None
    held = contacts.held_iff.get(contact.id)
    if facts is None:
        if held is None or not held.hostile:
            return None
        return IffInfo(
            verdict=held.verdict, strength=held.strength, hostile=True, pilot_set=False
        )
    verdict, strength = facts.get("verdict"), facts.get("strength")
    if verdict not in ("friendly", "enemy", "neutral"):
        return None
    if strength not in ("plain", "suspected"):
        return None
    return IffInfo(
        verdict=verdict,
        strength=strength,
        hostile=facts.get("hostile") is True or (held is not None and held.hostile),
        pilot_set=facts.get("pilot_set") is True,
    )


def _write_lost_entry(
    memory: MissionMemory,
    contacts: ContactStore,
    contact: Contact,
    now_sim: float,
    theatre: str | None,
    phase: PhaseInfo | None,
    enrichment: EnrichmentContext | None,
) -> None:
    """One terminal snapshot of `contact`'s last real look, written when it
    goes `CONTACT_LOST` -- the write half of the working-memory ->
    kneeboard hand-off (explore-notes.md). **Bypasses
    `RESIGHT_MIN_INTERVAL_S`/`_material_change` entirely**: this is a
    forced terminal snapshot, not an ordinary resight, so the usual
    "has it actually changed enough, and not too recently" gates do not
    apply.

    **Air defence: always, mirroring `_maybe_write_air_defence`'s own
    "always, no floor" rule. Otherwise: only if `memory.latest_entry
    (contact.id) is not None`** -- it already cleared `GROUP_ENTRY_
    CONFIDENCE_FLOOR` at some point (Decision 3's own floor, applied once
    more on the way out: a contact that never got a first entry on the
    way in -- "a single glimpse" -- gets no lost note either).

    Reuses `_build_entry_position`/`_seen_how`/`_motion_info`/
    `_composition_for`/`_group_link_for` unmodified. **Position/time
    integrity**: `_build_entry_position` reads `contact.position`, whose
    `as_of_sim`/`fused_at_sim` are only ever updated inside `Contact.
    record`/`from_percept` (which only run when a new percept actually
    exists for that contact this poll) -- so for a contact that has gone
    `CONTACT_LOST`, `position.as_of_sim` is already frozen at the last
    genuine look, not bumped by this write's own `now_sim`. This write
    therefore records the **last seen** place and time, exactly as the
    scope requires, not the moment the note was written."""
    classification = contact.classification
    is_air_defence = (
        classification.value is not None
        and parent_class_of(classification.value) in AIR_DEFENSE_OP_CLASSES
    )
    iff = _iff_info(contacts, contact, enrichment)
    last_entry = memory.latest_entry(contact.id)
    # A hostile contact is always written, like air defence (BL-B12 plan
    # check fixes): one known only by its fire never cleared the first-
    # entry floor, and the user wants it remembered (round 11, 4: *"it
    # should go to mission memory and stay as hostile"*).
    hostile = iff is not None and iff.hostile
    if not is_air_defence and not hostile and last_entry is None:
        return

    composition = _composition_for(contact)
    motion = _motion_info(contact)
    pos = _build_entry_position(contact, contacts, now_sim, theatre, enrichment)
    seen = _seen_how(contact, now_sim)
    strikes = last_entry.seq if last_entry is not None else None

    if is_air_defence:
        threat_envelope = envelope_for(classification)
        threat = (
            ThreatInfo(
                envelope_m=threat_envelope.range_max_m,
                source=classification.value,
            )
            if threat_envelope is not None and classification.value is not None
            else None
        )
        memory.append(
            kind="air_defence",
            provenance="observed",
            t_sim=now_sim,
            phase=phase,
            pos=pos,
            seen=seen,
            belief_ref=contact.id,
            strikes=strikes,
            iff=iff,
            payload=AirDefencePayload(
                composition=composition,
                group_link=_group_link_for(contacts, memory, contact),
                threat=threat,
            ),
        )
        return

    memory.append(
        kind="group",
        provenance="observed",
        t_sim=now_sim,
        phase=phase,
        pos=pos,
        seen=seen,
        belief_ref=contact.id,
        strikes=strikes,
        iff=iff,
        payload=GroupPayload(
            composition=composition,
            motion=motion,
            ad_link=_group_link_for(contacts, memory, contact),
        ),
    )


def _write_lost_entries(
    memory: MissionMemory,
    contacts: ContactStore,
    tracker: LostContactTracker,
    now_sim: float,
    theatre: str | None,
    phase: PhaseInfo | None,
    enrichment: EnrichmentContext | None,
) -> None:
    """`_write_fired_on_entries`'s own sibling: one `_write_lost_entry`
    call per `CONTACT_LOST` event appended since the last `step` call. A
    lost contact is **not** evicted from `ContactStore` on going lost (it
    stays, decaying, until a real eviction/destroyed path elsewhere), so
    `contacts.contact(event.contact_id)` still resolves it here."""
    events = contacts.events
    new_events = events[tracker._scanned_event_count :]
    tracker._scanned_event_count = len(events)

    for event in new_events:
        if event.kind != CONTACT_LOST:
            continue
        contact = contacts.contact(event.contact_id)
        if contact is None:
            continue
        _write_lost_entry(
            memory, contacts, contact, now_sim, theatre, phase, enrichment
        )


def step(
    memory: MissionMemory,
    contacts: ContactStore,
    now_sim: float,
    theatre: str | None = None,
    phase: MissionPhaseInfo | None = None,
    enrichment: EnrichmentContext | None = None,
    fired_on_tracker: FiredOnTracker | None = None,
    lost_contact_tracker: LostContactTracker | None = None,
) -> None:
    """Run every admission rule, once, over every current contact. Called
    once per poll by `body._mission_memory_step`, after
    `ContactStore.tick()` -- see module docstring.

    `fired_on_tracker`/`lost_contact_tracker` are `None` only in a test
    that does not care about the `fired_on`/lost-write rule respectively
    -- every real caller (`body.py`'s poll loop) owns one of each for the
    run's lifetime and always passes them."""
    phase_info = to_phase_info(phase)
    for contact in contacts.contacts:
        if contacts.has_open_check(contact.id):
            # `plans/expected-area-look/plan.md` Stage 3a's own "while
            # held" bullet -- a held contact's identity is not yet
            # settled (it may still turn out to be the very group `A` it
            # was held against), so it is excluded from mission-memory
            # admission the same way `belief.groups.GroupStore.reconcile`
            # is excluded (`belief.contacts.ContactStore.tick`'s own
            # comment on the same cross-cutting exclusion). Skipped, not
            # merely delayed by a cooldown -- once the check resolves,
            # this contact is either gone (merged into A) or an ordinary
            # live contact the very next poll's loop will reach anyway.
            continue
        _maybe_write_entry_for_contact(
            memory, contacts, contact, now_sim, theatre, phase_info, enrichment
        )
    if fired_on_tracker is not None:
        _write_fired_on_entries(memory, contacts, fired_on_tracker, now_sim, phase_info)
    if lost_contact_tracker is not None:
        _write_lost_entries(
            memory,
            contacts,
            lost_contact_tracker,
            now_sim,
            theatre,
            phase_info,
            enrichment,
        )
