"""Whose side a contact is on. DCS World video game add-on; friend and foe are simulated mission units,
nothing here touches real hardware.

**Inferred, never read from DCS.** Every cue is something Petrovich holds:
his own classification of the contact, his own group motion estimate, the
firing he saw, and what the briefing told him (the pilot's front and areas,
the briefed friendly ground positions, the per-side type classes). The DCS
coalition of a unit is never an input -- `belief.percept` keeps it out.

**Shape (root `CLAUDE.md`, "Behaviour as actions and params").** The cues
are state params (`_cue_*`, pure queries over belief); the order they are
weighed in -- the "when" -- is `evaluate_iff`, in one place; speech is a
separate action (`belief.speech`). Nothing here speaks or decides when to.

Cue order, strongest first (user's rules):

1. firing at us -> enemy;
2. inside a known enemy location -> enemy;
3. inside a briefed friendly circle -> friendly, unless an enemy cue
   (an enemy-only class, or movement deeper into the friendly area) says
   otherwise -> "suspected enemy, friendly position";
4. a class only one side fields -> that side;
5. armour near the front moving deeper into one area -> "suspected": into
   the friendly area, suspected enemy; into the enemy area, suspected
   friendly;
6. otherwise no verdict -- the area alone is not a verdict.

A group whose members' verdicts disagree, or that straddles a border, gets
no verdict: a contact that may hold both sides gets the area only.

**Perceived and held**: Petrovich must *look at* a unit to IFF it (user's
rule). A contact is judged only when a new percept of it arrives
(`judge_seen`), and the result is held until the next one.

**Hostile** is a flag on an enemy verdict, not a fourth verdict: perceived
firing only -- at us, or seen firing by a unit already believed enemy
(`enemy` is a passive enemy unit; `hostile` is an enemy actively shooting
at us or other friendly units). It sticks for the contact's life and is
never spoken (the firing report says it). "At friendlies" and "tracking
us" are not observable yet (`[[BL-B165]]`); fighters wait for an aircraft
class (`[[BL-B163]]`). Enemy/hostile changes are never announced.

"Unknown" is never a value: `None` means no verdict, and nothing is said
about it.
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from typing import Any, Literal

import tuning
from belief import classification
from belief.area_picture import (
    AreaPicture,
    Side,
    area_at,
    border_distance_m,
    in_known_enemy,
)
from belief.contacts import Contact
from belief.groups import Group
from perception import object_model

Verdict = Literal["friendly", "enemy", "neutral"]
Strength = Literal["plain", "suspected"]

#: How close to a briefed friendly ground position a contact must be for
#: Petrovich to call it friendly, in metres -- larger risks calling an enemy
#: next to a friendly position friendly, the costly mistake. User's choice:
#: the 1 km circle the pilot is shown on the map (mission-interpreter
#: `ALLIED_GROUND_RADIUS_M`).
IFF_BRIEFED_POSITION_MATCH_M: float = tuning.real(
    "belief.iff.IFF_BRIEFED_POSITION_MATCH_M",
    1000.0,
    lo=300.0,
    hi=3000.0,
    status="judgement",
)

#: How near the front a moving armoured group must be for its direction to
#: hint at its side -- farther than this its movement says nothing (user's
#: rule: near the front, which way units move); 10 km is a stated first cut.
IFF_MOVEMENT_FRONT_BAND_M: float = tuning.real(
    "belief.iff.IFF_MOVEMENT_FRONT_BAND_M",
    10_000.0,
    lo=2000.0,
    hi=30_000.0,
    status="judgement",
)

#: How steady a group's believed heading must be (0-1, the mean resultant
#: length of its recent steps) before its direction counts as a side hint.
#: Lower lets a wandering group be called "suspected"; a stated first cut.
IFF_MOVEMENT_MIN_HEADING_CONFIDENCE: float = tuning.real(
    "belief.iff.IFF_MOVEMENT_MIN_HEADING_CONFIDENCE",
    0.7,
    lo=0.3,
    hi=0.95,
    status="judgement",
)

#: How far from straight across the border a group may be heading and
#: still count as moving deeper into an area, in degrees. Wider counts
#: groups driving along the front; a stated first cut.
IFF_MOVEMENT_DEEPER_MAX_ANGLE_DEG: float = tuning.real(
    "belief.iff.IFF_MOVEMENT_DEEPER_MAX_ANGLE_DEG",
    60.0,
    lo=20.0,
    hi=80.0,
    status="judgement",
)

#: The look-ahead step used to test "deeper": a geometric probe, not
#: behaviour (any step much shorter than the front band gives the same
#: answer).
_MOVEMENT_PROBE_M = 500.0

_ARMOURED = "OP_ARMORED"


@dataclass(frozen=True, slots=True)
class IffBelief:
    """One contact's side, as Petrovich believes it."""

    verdict: Verdict
    strength: Strength
    #: Short cue name, for logs and the truth log (`"firing_at_us"`,
    #: `"known_enemy_location"`, `"briefed_position"`, `"type"`,
    #: `"movement"`, `"firing_seen"`, `"pilot"`).
    basis: str
    #: Inside a briefed friendly circle while another cue says enemy (Q5):
    #: spoken *"suspected enemy, friendly position"*.
    friendly_position: bool = False
    #: An enemy seen firing (module docstring, "Hostile"); only ever `True`
    #: with `verdict == "enemy"`.
    hostile: bool = False
    #: The pilot set this side by voice; it stands until the pilot
    #: changes it.
    pilot_set: bool = False
    #: What Petrovich's own cues say when they disagree with the
    #: pilot's side -- spoken once, the verdict unchanged.
    contradicted_by: Verdict | None = None


@dataclass(frozen=True, slots=True)
class BriefedGround:
    """A briefed friendly ground group that has a callsign, for *"that's
    <callsign>"* (`briefed_callsigns`)."""

    x: float
    z: float
    callsign: str
    #: The op classes of the group's briefed unit types.
    op_classes: frozenset[str]


@dataclass(frozen=True, slots=True)
class IffContext:
    """What the briefing gave, read once per reading."""

    area_picture: AreaPicture
    #: op_class -> the sides that field it (`"own"`/`"enemy"`/`"neutral"`).
    class_sides: Mapping[str, frozenset[str]]
    friendly_positions: tuple[tuple[float, float], ...]
    briefed_grounds: tuple[BriefedGround, ...] = ()


EMPTY_CONTEXT = IffContext(AreaPicture(), {}, ())


def _finite_xy(item: Any) -> tuple[float, float] | None:
    if not isinstance(item, Mapping):
        return None
    x, y = item.get("x"), item.get("y")
    if not isinstance(x, (int, float)) or not isinstance(y, (int, float)):
        return None
    if isinstance(x, bool) or isinstance(y, bool):
        return None
    fx, fy = float(x), float(y)
    return (fx, fy) if math.isfinite(fx) and math.isfinite(fy) else None


def _value(tagged: Any) -> Any:
    return tagged.get("value") if isinstance(tagged, Mapping) else None


def iff_context(
    compact_artifact: Mapping[str, Any] | None, picture: AreaPicture
) -> IffContext:
    """Builds the context from the reading's compact artifact (MI's
    `RuntimeMissionUnderstanding` as received) and the pilot's areas.
    Malformed parts are skipped, never guessed at: a missing own side
    means no class cue; a non-finite position is dropped."""
    artifact = compact_artifact if isinstance(compact_artifact, Mapping) else {}
    facts = _value(artifact.get("briefing_facts"))
    facts = facts if isinstance(facts, Mapping) else {}
    own_side = facts.get("side") if isinstance(facts.get("side"), str) else None

    class_sides: dict[str, set[str]] = {}
    priors = artifact.get("type_prior")
    if own_side is not None and isinstance(priors, list):
        for tagged in priors:
            prior = _value(tagged)
            if not isinstance(prior, Mapping) or not isinstance(prior.get("side"), str):
                continue
            side = prior["side"]
            role = (
                "own"
                if side == own_side
                else "neutral"
                if side == "neutrals"
                else "enemy"
            )
            categories = prior.get("categories")
            if not isinstance(categories, list):
                continue
            for op_class in categories:
                if (
                    isinstance(op_class, str)
                    and op_class != object_model.DEFAULT_OP_CLASS
                ):
                    class_sides.setdefault(op_class, set()).add(role)

    grounds = facts.get("friendly_ground")
    positions = (
        tuple(p for p in (_finite_xy(g) for g in grounds) if p is not None)
        if isinstance(grounds, list)
        else ()
    )
    return IffContext(
        area_picture=picture,
        class_sides={k: frozenset(v) for k, v in class_sides.items()},
        friendly_positions=positions,
        briefed_grounds=_briefed_grounds(grounds),
    )


def _briefed_grounds(grounds: Any) -> tuple[BriefedGround, ...]:
    """The briefed friendly ground groups with a callsign and a finite
    position. Unit types come from `unit_types`, else `unit_type`."""
    if not isinstance(grounds, list):
        return ()
    result: list[BriefedGround] = []
    for ground in grounds:
        xy = _finite_xy(ground)
        callsign = ground.get("callsign") if isinstance(ground, Mapping) else None
        if xy is None or not isinstance(callsign, str) or not callsign.strip():
            continue
        types = ground.get("unit_types")
        if not isinstance(types, list) or not types:
            types = [ground.get("unit_type")]
        op_classes = frozenset(
            object_model.profile_for(t).op_class for t in types if isinstance(t, str)
        )
        result.append(BriefedGround(xy[0], xy[1], callsign.strip(), op_classes))
    return tuple(result)


# -- cues (state params over belief) ---------------------------------------


def _op_class(contact: Contact) -> str | None:
    value = contact.classification.value
    return classification.parent_class_of(value) if value else None


def _cue_type(context: IffContext, contact: Contact) -> Verdict | None:
    """The side that alone fields this contact's believed class."""
    op_class = _op_class(contact)
    sides = context.class_sides.get(op_class) if op_class is not None else None
    if sides is None or len(sides) != 1:
        return None
    (role,) = sides
    return "friendly" if role == "own" else "neutral" if role == "neutral" else "enemy"


def _cue_briefed_position(context: IffContext, contact: Contact) -> bool:
    x, z = contact.position.x, contact.position.z
    return any(
        math.hypot(x - fx, z - fz) <= IFF_BRIEFED_POSITION_MATCH_M
        for fx, fz in context.friendly_positions
    )


def _cue_movement(
    context: IffContext, contact: Contact, group: Group | None
) -> Side | None:
    """The area an armoured group near the front is driving deeper into."""
    if group is None or group.movement_state != "moving" or group.heading_deg is None:
        return None
    if group.heading_confidence < IFF_MOVEMENT_MIN_HEADING_CONFIDENCE:
        return None
    if _op_class(contact) != _ARMOURED:
        return None
    picture = context.area_picture
    x, z = group.centroid_x, group.centroid_z
    here = area_at(picture, x, z)
    distance = border_distance_m(picture, x, z)
    if here not in ("friendly", "enemy") or distance is None:
        return None
    if distance > IFF_MOVEMENT_FRONT_BAND_M:
        return None
    heading = math.radians(group.heading_deg)
    ax = x + _MOVEMENT_PROBE_M * math.cos(heading)
    az = z + _MOVEMENT_PROBE_M * math.sin(heading)
    ahead = border_distance_m(picture, ax, az)
    if area_at(picture, ax, az) != here or ahead is None:
        return None
    needed = _MOVEMENT_PROBE_M * math.cos(
        math.radians(IFF_MOVEMENT_DEEPER_MAX_ANGLE_DEG)
    )
    return here if ahead - distance >= needed else None


# -- the "when" -------------------------------------------------------------


def _evaluate_side(
    context: IffContext,
    contact: Contact,
    group: Group | None,
    movement_of: dict[str, Side | None],
) -> IffBelief | None:
    if contact.firing_targets_ownship:
        return IffBelief("enemy", "plain", "firing_at_us", hostile=True)
    picture = context.area_picture
    x, z = contact.position.x, contact.position.z
    if in_known_enemy(picture, x, z):
        return IffBelief("enemy", "plain", "known_enemy_location")
    type_side = _cue_type(context, contact)
    # The movement cue is a property of the group, so it is worked out
    # once per group per evaluation (the border search is the costly
    # part); armour only, as `_cue_movement`.
    movement: Side | None
    if group is None or _op_class(contact) != _ARMOURED:
        movement = None
    elif group.id in movement_of:
        movement = movement_of[group.id]
    else:
        movement = movement_of[group.id] = _cue_movement(context, contact, group)
    if _cue_briefed_position(context, contact):
        if type_side == "enemy" or movement == "friendly":
            return IffBelief(
                "enemy", "suspected", "briefed_position", friendly_position=True
            )
        return IffBelief("friendly", "plain", "briefed_position")
    if type_side is not None:
        return IffBelief(type_side, "plain", "type")
    if movement == "friendly":
        return IffBelief("enemy", "suspected", "movement")
    if movement == "enemy":
        return IffBelief("friendly", "suspected", "movement")
    return None


def _judge(
    context: IffContext,
    contact: Contact,
    group: Group | None,
    movement_of: dict[str, Side | None],
    held: IffBelief | None,
    believed_enemy: Strength | None,
) -> IffBelief | None:
    """One look at `contact`:
    firing at us -> enemy, hostile; a held hostile is kept; seen firing
    makes a believed enemy hostile -- believed by its own cues, its held
    verdict, or its group (`believed_enemy`, the strength the pilot last
    heard); otherwise the cues decide."""
    fresh = _evaluate_side(context, contact, group, movement_of)
    if fresh is not None and fresh.hostile:
        return fresh
    if held is not None and held.hostile:
        return held
    if contact.firing_visible:
        if fresh is not None and fresh.verdict == "enemy":
            return replace(fresh, hostile=True)
        if held is not None and held.verdict == "enemy":
            return replace(held, hostile=True)
        if believed_enemy is not None:
            return IffBelief("enemy", believed_enemy, "firing_seen", hostile=True)
    return fresh


def judge_seen(
    context: IffContext,
    contacts: Iterable[Contact],
    groups: Sequence[Group],
    held: dict[str, IffBelief | None],
    judged_at: dict[str, float],
    believed_enemy: Mapping[str, Strength] | None = None,
) -> None:
    """Petrovich must *look at* a unit to IFF it: judges only the contacts with a percept newer than their
    last judgement, and holds the result (a judged "no verdict" too) in
    `held`. A contact not seen since keeps what was held -- a cue that
    changes while he is not looking (an area revision, a unit driving
    into a known-enemy circle unseen) is not seen either."""
    group_of = {
        member: group for group in groups for member in group.member_contact_ids
    }
    movement_of: dict[str, Side | None] = {}
    enemies = believed_enemy or {}
    for contact in contacts:
        if contact.last_percept is None:
            continue
        last = judged_at.get(contact.id)
        if last is not None and contact.last_seen_sim <= last:
            continue
        held[contact.id] = _judge(
            context,
            contact,
            group_of.get(contact.id),
            movement_of,
            held.get(contact.id),
            enemies.get(contact.id),
        )
        judged_at[contact.id] = contact.last_seen_sim


def _with_pilot(own: IffBelief | None, pilot_side: str | None) -> IffBelief | None:
    """The pilot's side wins (user's rule); Petrovich's own differing
    verdict stays underneath as `contradicted_by` (spoken once). Hostile
    shows only under a pilot "enemy"."""
    if pilot_side not in ("friendly", "enemy", "neutral"):
        return own
    verdict: Verdict = (
        "friendly"
        if pilot_side == "friendly"
        else "enemy"
        if pilot_side == "enemy"
        else "neutral"
    )
    against = own.verdict if own is not None and own.verdict != verdict else None
    hostile = verdict == "enemy" and own is not None and own.hostile
    return IffBelief(
        verdict,
        "plain",
        "pilot",
        hostile=hostile,
        pilot_set=True,
        contradicted_by=against,
    )


def evaluate_iff(
    context: IffContext,
    contacts: Iterable[Contact],
    groups: Sequence[Group],
    pilot_set: Mapping[str, str] | None = None,
    held: Mapping[str, IffBelief | None] | None = None,
) -> dict[str, IffBelief]:
    """Every contact's verdict, by contact id; a contact with no verdict is
    absent. `held` is what Petrovich judged on his last look at each
    contact (`judge_seen`); `None` judges every contact now, as if each
    had just been seen (nothing held yet).

    A group is judged as one: members with no verdict of their own take
    the group's (they belong together), and the strongest member belief
    stands for all; two members with *different* verdicts, or a group
    whose members lie on different sides of a border, give the whole
    group no verdict. One hostile member makes an enemy group
    hostile. A mate takes the group's verdict, never another member's
    pilot mark or contradiction.

    `pilot_set` is the side the pilot gave by voice, by contact
    id: it is that contact's verdict whatever its cues or its group say."""
    by_id = {c.id: c for c in contacts}
    group_of: dict[str, Group] = {}
    for group in groups:
        for member in group.member_contact_ids:
            group_of[member] = group
    if held is None:
        movement_of: dict[str, Side | None] = {}
        held = {
            cid: _judge(context, c, group_of.get(cid), movement_of, None, None)
            for cid, c in by_id.items()
        }
    pilot = pilot_set or {}
    own = {cid: _with_pilot(held.get(cid), pilot.get(cid)) for cid in by_id}

    result: dict[str, IffBelief] = {}
    # A group's verdict is the same for every member that is not pilot-set,
    # so it is worked out once per group (its border test is one point-in-
    # shapes test per member; per member per member it would be the
    # poll's largest IFF cost).
    # Keyed on the object, not `Group.id`: callers' groups need not have
    # distinct ids (the tests' `_group` names every group "G1").
    group_verdict: dict[int, IffBelief | None] = {}
    for cid in by_id:
        maybe_group = group_of.get(cid)
        mine = own[cid]
        if mine is not None and mine.pilot_set:
            result[cid] = mine
            continue
        if maybe_group is None:
            if mine is not None:
                result[cid] = mine
            continue
        key = id(maybe_group)
        if key not in group_verdict:
            group_verdict[key] = _group_verdict(context, maybe_group, by_id, own)
        chosen = group_verdict[key]
        if chosen is not None:
            result[cid] = chosen
    return result


def _group_verdict(
    context: IffContext,
    group: Group,
    by_id: Mapping[str, Contact],
    own: Mapping[str, IffBelief | None],
) -> IffBelief | None:
    """The verdict a group's members share (`evaluate_iff`'s docstring), or
    `None` when its members disagree or straddle a border."""
    members = [m for m in group.member_contact_ids if m in by_id]
    beliefs = [b for b in (own[m] for m in members) if b is not None]
    if not beliefs or len({b.verdict for b in beliefs}) != 1:
        return None
    sides = {
        area_at(context.area_picture, by_id[m].position.x, by_id[m].position.z)
        for m in members
    }
    if len(sides - {None}) > 1:
        return None
    chosen = min(beliefs, key=lambda b: (b.strength != "plain", b.basis))
    if chosen.pilot_set or chosen.contradicted_by is not None:
        chosen = replace(chosen, pilot_set=False, contradicted_by=None)
    if chosen.verdict == "enemy" and any(b.hostile for b in beliefs):
        chosen = replace(chosen, hostile=True)
    return chosen


def briefed_callsigns(
    context: IffContext,
    contacts: Iterable[Contact],
    groups: Sequence[Group],
    beliefs: Mapping[str, IffBelief],
) -> dict[str, str]:
    """The briefed callsign each contact probably belongs to, by contact
    id (user: *"Friendly group, 2 o'clock, that's Dagger"*). A group, or a
    lone contact, matches when every member is friendly on the briefed-
    position cue, the nearest briefed group with a callsign lies within
    `IFF_BRIEFED_POSITION_MATCH_M` of the members' mean position, and no
    identified member's class is one that briefed group does not field.
    "Probably" because position and class are all Petrovich has."""
    if not context.briefed_grounds:
        return {}
    by_id = {c.id: c for c in contacts}
    units: list[list[Contact]] = []
    grouped: set[str] = set()
    for group in groups:
        members = [by_id[m] for m in sorted(group.member_contact_ids) if m in by_id]
        grouped.update(c.id for c in members)
        if members:
            units.append(members)
    units.extend([c] for cid, c in by_id.items() if cid not in grouped)

    result: dict[str, str] = {}
    for members in units:
        if not all(
            (b := beliefs.get(c.id)) is not None
            and b.verdict == "friendly"
            and b.basis == "briefed_position"
            for c in members
        ):
            continue
        x = sum(c.position.x for c in members) / len(members)
        z = sum(c.position.z for c in members) / len(members)
        nearest = min(
            context.briefed_grounds, key=lambda g: math.hypot(x - g.x, z - g.z)
        )
        if math.hypot(x - nearest.x, z - nearest.z) > IFF_BRIEFED_POSITION_MATCH_M:
            continue
        if any(
            c.classification.level >= classification.SpecificityLevel.CLASS
            and (op_class := _op_class(c)) is not None
            and op_class != object_model.DEFAULT_OP_CLASS
            and op_class not in nearest.op_classes
            for c in members
        ):
            continue
        for c in members:
            result[c.id] = nearest.callsign
    return result
