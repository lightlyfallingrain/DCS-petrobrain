"""`belief.iff` -- whose side a contact is on (DCS World video game
add-on). DCS `x` north, `z` east. The front runs north along z = 0 from
x = 0 to x = 20 km, friendly on its left (west, z < 0)."""

from __future__ import annotations

import math
from dataclasses import replace
from typing import Any, cast

import pytest

from belief import iff as iff_module
from belief.area_picture import parse_area_picture
from belief.classification import SpecificityLevel, new_classification_belief
from belief.contacts import Contact
from belief.groups import Group
from belief.iff import (
    EMPTY_CONTEXT,
    IFF_BRIEFED_POSITION_MATCH_M,
    IffBelief,
    Strength,
    briefed_callsigns,
    evaluate_iff,
    iff_context,
    judge_seen,
)
from belief.position_belief import Covariance2D, PositionEstimate

FRONT: dict[str, Any] = {
    "points": [[0, 0], [20_000, 0]],
    "friendly_side": "left",
    "text": "f",
}
KNOWN_ENEMY: dict[str, Any] = {
    "kind": "known_enemy",
    "outline": [[9000, 5000], [9000, 7000], [11000, 7000], [11000, 5000]],
    "text": "k",
}


def _contact(cid: str, x: float, z: float, class_value: str = "OP_TRUCK") -> Contact:
    zero = Covariance2D(xx=0.0, zz=0.0, xz=0.0)
    return Contact(
        id=cid,
        position=PositionEstimate(
            x=x,
            z=z,
            covariance=zero,
            as_of_sim=0.0,
            fused_at_sim=0.0,
            fused_covariance=zero,
        ),
        last_alt_m=0.0,
        last_class_raw=class_value,
        classification=new_classification_belief(
            value=class_value, level=SpecificityLevel.CLASS, established_sim=0.0
        ),
    )


def _group(
    members: set[str], x: float, z: float, heading: float | None = None
) -> Group:
    return Group(
        id="G1",
        member_contact_ids=frozenset(members),
        established_sim=0.0,
        last_reconciled_sim=0.0,
        centroid_x=x,
        centroid_z=z,
        movement_state="moving" if heading is not None else None,
        heading_deg=heading,
        heading_confidence=0.9 if heading is not None else 0.0,
    )


def _artifact(
    own: str = "blue",
    priors: dict[str, list[str]] | None = None,
    friendly_ground: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    priors = (
        priors
        if priors is not None
        else {
            "blue": ["OP_ARMORED", "OP_TRUCK"],
            "red": ["OP_ARMORED", "OP_TRUCK", "OP_SPAAG"],
        }
    )
    return {
        "briefing_facts": {
            "value": {"side": own, "friendly_ground": friendly_ground or []}
        },
        "type_prior": [
            {"value": {"side": side, "categories": cats}}
            for side, cats in priors.items()
        ],
    }


def _context(**kwargs: Any) -> Any:
    picture = parse_area_picture({"frontlines": [FRONT], "areas": [KNOWN_ENEMY]})
    return iff_context(_artifact(**kwargs), picture)


def test_nothing_known_means_no_verdict_never_unknown() -> None:
    assert evaluate_iff(EMPTY_CONTEXT, [_contact("C1", 5000, 3000)], []) == {}


def test_area_alone_is_not_a_verdict() -> None:
    # Deep in the enemy area, a class both sides field: area, no verdict.
    assert evaluate_iff(_context(), [_contact("C1", 5000, 8000)], []) == {}


def test_firing_at_us_is_enemy() -> None:
    contact = _contact("C1", 5000, -3000)
    contact.firing_targets_ownship = True
    assert evaluate_iff(_context(), [contact], [])["C1"] == IffBelief(
        "enemy", "plain", "firing_at_us", hostile=True
    )


def test_known_enemy_location_is_plain_enemy() -> None:
    result = evaluate_iff(_context(), [_contact("C1", 10_000, 6000)], [])
    assert (
        result["C1"].verdict == "enemy" and result["C1"].basis == "known_enemy_location"
    )


def test_one_side_class_gives_that_side() -> None:
    result = evaluate_iff(_context(), [_contact("C1", 5000, 3000, "OP_SPAAG")], [])
    assert result["C1"] == IffBelief("enemy", "plain", "type")
    own_only = _context(priors={"blue": ["OP_SRSAM"], "red": ["OP_TRUCK"]})
    assert (
        evaluate_iff(own_only, [_contact("C1", 0, 0, "OP_SRSAM")], [])["C1"].verdict
        == "friendly"
    )


def test_no_own_side_no_class_cue() -> None:
    picture = parse_area_picture(None)
    context = iff_context({"type_prior": _artifact()["type_prior"]}, picture)
    assert evaluate_iff(context, [_contact("C1", 0, 0, "OP_SPAAG")], []) == {}


def test_briefed_friendly_circle_and_its_conflict() -> None:
    context = _context(friendly_ground=[{"x": 5000.0, "y": -3000.0}])
    inside = 5000 + IFF_BRIEFED_POSITION_MATCH_M * 0.5
    assert evaluate_iff(context, [_contact("C1", inside, -3000)], [])[
        "C1"
    ] == IffBelief("friendly", "plain", "briefed_position")
    outside = 5000 + IFF_BRIEFED_POSITION_MATCH_M * 1.5
    assert evaluate_iff(context, [_contact("C1", outside, -3000)], []) == {}
    # Q5: an enemy-only class inside the friendly circle.
    shilka = evaluate_iff(context, [_contact("C1", inside, -3000, "OP_SPAAG")], [])[
        "C1"
    ]
    assert shilka == IffBelief(
        "enemy", "suspected", "briefed_position", friendly_position=True
    )


def test_non_finite_briefed_position_is_dropped() -> None:
    context = _context(
        friendly_ground=[{"x": math.nan, "y": 0.0}, {"x": True, "y": 0.0}]
    )
    assert context.friendly_positions == ()


def test_armour_moving_deeper_into_friendly_area_is_suspected_enemy() -> None:
    # West of the front, heading west (270 deg) -> deeper into friendly.
    tank = _contact("C1", 5000, -2000, "OP_ARMORED")
    group = _group({"C1"}, 5000, -2000, heading=270.0)
    assert evaluate_iff(_context(), [tank], [group])["C1"] == IffBelief(
        "enemy", "suspected", "movement"
    )


def test_armour_moving_deeper_into_enemy_area_is_suspected_friendly() -> None:
    # User: "that is one case where it's important to check and not fire on friendlies".
    tank = _contact("C1", 5000, 2000, "OP_ARMORED")
    group = _group({"C1"}, 5000, 2000, heading=90.0)
    assert evaluate_iff(_context(), [tank], [group])["C1"].verdict == "friendly"


def test_movement_along_the_front_or_far_from_it_says_nothing() -> None:
    tank = _contact("C1", 5000, 2000, "OP_ARMORED")
    along = _group({"C1"}, 5000, 2000, heading=0.0)
    assert evaluate_iff(_context(), [tank], [along]) == {}
    far_tank = _contact("C1", 5000, 15_000, "OP_ARMORED")
    far = _group({"C1"}, 5000, 15_000, heading=90.0)
    assert evaluate_iff(_context(), [far_tank], [far]) == {}
    truck = _contact("C1", 5000, 2000, "OP_TRUCK")
    assert (
        evaluate_iff(_context(), [truck], [_group({"C1"}, 5000, 2000, heading=90.0)])
        == {}
    )


def test_group_shares_one_verdict_and_conflict_gives_none() -> None:
    a = _contact("A", 5000, 3000, "OP_SPAAG")  # enemy by type
    b = _contact("B", 5100, 3000, "OP_TRUCK")  # no cue
    result = evaluate_iff(_context(), [a, b], [_group({"A", "B"}, 5050, 3000)])
    assert result["A"].verdict == "enemy" and result["B"].verdict == "enemy"

    c = _contact("C", 5100, 3000)
    c.firing_targets_ownship = True
    context = _context(priors={"blue": ["OP_SRSAM"], "red": ["OP_TRUCK"]})
    d = _contact("D", 5000, 3000, "OP_SRSAM")  # friendly by type
    assert evaluate_iff(context, [c, d], [_group({"C", "D"}, 5050, 3000)]) == {}


def test_group_straddling_the_front_gets_no_verdict() -> None:
    a = _contact("A", 5000, -300, "OP_SPAAG")
    b = _contact("B", 5000, 300, "OP_SPAAG")
    assert evaluate_iff(_context(), [a, b], [_group({"A", "B"}, 5000, 0)]) == {}


def test_a_groups_border_test_runs_once_per_member_not_per_member_pair(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Performance: the group verdict is shared, so its border test is
    # worked out once per group -- three members, three tests.
    calls: list[tuple[float, float]] = []
    real = iff_module.area_at

    def counting(picture: Any, x: float, z: float) -> Any:
        calls.append((x, z))
        return real(picture, x, z)

    monkeypatch.setattr(iff_module, "area_at", counting)
    members = [
        _contact(cid, 5000 + 50 * i, 3000, "OP_SPAAG") for i, cid in enumerate("ABC")
    ]
    result = evaluate_iff(_context(), members, [_group({"A", "B", "C"}, 5050, 3000)])
    assert {cid: b.verdict for cid, b in result.items()} == dict.fromkeys(
        "ABC", "enemy"
    )
    assert len(calls) == 3


def test_two_groups_sharing_an_id_keep_their_own_verdicts() -> None:
    # The once-per-group verdict is keyed on the group, not its id.
    a = _contact("A", 5000, 3000, "OP_SPAAG")  # enemy by type
    b = _contact("B", 9000, 3000, "OP_TRUCK")  # both sides field it: none
    c = _contact("C", 9050, 3000, "OP_TRUCK")
    result = evaluate_iff(
        _context(),
        [a, b, c],
        [_group({"A"}, 5000, 3000), _group({"B", "C"}, 9025, 3000)],
    )
    assert set(result) == {"A"}


# -- judged when seen, then held; hostile = perceived firing -------------------


def _seen(contact: Contact, t_sim: float) -> Contact:
    """A percept of `contact` at `t_sim` (`judge_seen` reads only that there
    is one, and when)."""
    contact.last_percept = cast(Any, object())
    contact.last_seen_sim = t_sim
    return contact


class _Look:
    """`ContactStore`'s held map and look times, judged and combined the way
    `body._refresh_iff` does each poll."""

    def __init__(self) -> None:
        self.held: dict[str, IffBelief | None] = {}
        self.judged_at: dict[str, float] = {}

    def __call__(
        self,
        context: Any,
        contacts: list[Contact],
        groups: list[Group] | None = None,
        believed_enemy: dict[str, Strength] | None = None,
    ) -> dict[str, IffBelief]:
        judge_seen(
            context, contacts, groups or [], self.held, self.judged_at, believed_enemy
        )
        return evaluate_iff(context, contacts, groups or [], held=self.held)


def test_firing_at_us_is_enemy_hostile_whatever_the_cues() -> None:
    at_us = _contact("C1", 5000, -3000)  # friendly area, no cue
    at_us.firing_targets_ownship = True
    result = evaluate_iff(_context(), [at_us], [])
    assert result["C1"] == IffBelief("enemy", "plain", "firing_at_us", hostile=True)
    own_only = _context(priors={"blue": ["OP_SRSAM"], "red": ["OP_TRUCK"]})
    own = _contact("C2", 0, 0, "OP_SRSAM")  # friendly by type
    own.firing_targets_ownship = True
    assert evaluate_iff(own_only, [own], [])["C2"].hostile


def test_firing_seen_makes_only_a_believed_enemy_hostile() -> None:
    seen = _contact("C1", 10_000, 6000)  # known enemy location
    seen.firing_visible = True
    assert evaluate_iff(_context(), [seen], [])["C1"] == IffBelief(
        "enemy", "plain", "known_enemy_location", hostile=True
    )
    # `firing_visible` does not know its target's side.
    unknown = _contact("C2", 5000, 8000)
    unknown.firing_visible = True
    assert evaluate_iff(_context(), [unknown], []) == {}
    own = _contact("C3", 0, 0, "OP_SRSAM")
    own.firing_visible = True
    own_only = _context(priors={"blue": ["OP_SRSAM"], "red": ["OP_TRUCK"]})
    result = evaluate_iff(own_only, [own], [])
    assert result["C3"].verdict == "friendly" and not result["C3"].hostile


def test_a_contact_never_perceived_is_not_judged() -> None:
    look = _Look()
    assert look(_context(), [_contact("C1", 10_000, 6000)]) == {}
    assert look.held == {}


def test_an_unseen_contact_keeps_its_verdict_when_its_cue_changes() -> None:
    look = _Look()
    truck = _seen(_contact("C1", 5000, 8000), 1.0)  # enemy area: no verdict
    assert look(_context(), [truck]) == {}
    # It drives into the known-enemy circle while he is not looking.
    truck.position = replace(truck.position, x=10_000.0, z=6000.0)
    assert look(_context(), [truck]) == {}
    # A new area picture is not seen either.
    tank = _seen(_contact("C2", 5000, 3000, "OP_SPAAG"), 1.0)
    assert look(_context(), [tank])["C2"].verdict == "enemy"
    assert look(_context(priors={"blue": ["OP_SPAAG"]}), [tank])["C2"].verdict == (
        "enemy"
    )
    # Seen again: judged on what is there now.
    _seen(truck, 2.0)
    assert look(_context(), [truck])["C1"].basis == "known_enemy_location"


def test_hostile_sticks_through_a_later_look() -> None:
    look = _Look()
    context = _context(friendly_ground=[{"x": 5000.0, "y": -3000.0}])
    truck = _seen(_contact("C1", 5000, -3000), 1.0)  # briefed friendly circle
    truck.firing_targets_ownship = True
    assert look(context, [truck])["C1"].hostile
    truck.firing_targets_ownship = False
    _seen(truck, 2.0)
    assert look(context, [truck])["C1"] == IffBelief(
        "enemy", "plain", "firing_at_us", hostile=True
    )


def test_firing_seen_on_a_contact_its_group_made_enemy() -> None:
    look = _Look()
    truck = _seen(_contact("C1", 5000, 8000), 1.0)  # no verdict of its own
    truck.firing_visible = True
    result = look(_context(), [truck], believed_enemy={"C1": "suspected"})
    assert result["C1"] == IffBelief("enemy", "suspected", "firing_seen", hostile=True)


def test_one_hostile_member_makes_the_group_hostile() -> None:
    look = _Look()
    shooter = _seen(_contact("C1", 5000, 3000), 1.0)
    shooter.firing_targets_ownship = True
    mate = _seen(_contact("C2", 5050, 3000), 1.0)
    result = look(_context(), [shooter, mate], [_group({"C1", "C2"}, 5025, 3000)])
    assert result["C1"].hostile and result["C2"].hostile
    assert result["C2"].verdict == "enemy"


# -- briefed callsigns (BL-B186) --------------------------------------------

_DAGGER = {
    "x": 5000.0,
    "y": -3000.0,
    "callsign": "Dagger",
    "unit_types": ["Ural-375", "BMP-2"],
}
_BRIEFED = IffBelief("friendly", "plain", "briefed_position")


def test_briefed_friendly_group_gets_its_callsign() -> None:
    context = _context(friendly_ground=[_DAGGER])
    contacts = [_contact("C1", 5000, -3000), _contact("C2", 5100, -3000, "OP_ARMORED")]
    groups = [_group({"C1", "C2"}, 5050, -3000)]

    result = briefed_callsigns(
        context, contacts, groups, evaluate_iff(context, contacts, groups)
    )

    assert result == {"C1": "Dagger", "C2": "Dagger"}


def test_briefed_callsign_needs_a_matching_class() -> None:
    """A class the briefed group does not field is not "probably" it."""
    context = _context(friendly_ground=[_DAGGER])
    contacts = [_contact("C1", 5000, -3000, "OP_SPAAG")]
    assert briefed_callsigns(context, contacts, [], {"C1": _BRIEFED}) == {}


def test_briefed_callsign_ignores_an_unidentified_member() -> None:
    context = _context(friendly_ground=[_DAGGER])
    contact = _contact("C1", 5000, -3000, "ground")
    contact.classification = replace(
        contact.classification, level=SpecificityLevel.PRESENCE
    )
    assert briefed_callsigns(context, [contact], [], {"C1": _BRIEFED}) == {
        "C1": "Dagger"
    }


def test_briefed_callsign_needs_the_briefed_position_cue() -> None:
    context = _context(friendly_ground=[_DAGGER])
    contacts = [_contact("C1", 5000, -3000)]
    by_type = {"C1": IffBelief("friendly", "plain", "type")}
    assert briefed_callsigns(context, contacts, [], by_type) == {}


def test_briefed_callsign_needs_the_position_within_the_match_radius() -> None:
    context = _context(friendly_ground=[_DAGGER])
    far = 5000 + IFF_BRIEFED_POSITION_MATCH_M + 1.0
    contacts = [_contact("C1", far, -3000)]
    assert briefed_callsigns(context, contacts, [], {"C1": _BRIEFED}) == {}


def test_briefed_ground_without_a_callsign_names_nothing() -> None:
    context = _context(friendly_ground=[{**_DAGGER, "callsign": None}])
    contacts = [_contact("C1", 5000, -3000)]
    assert briefed_callsigns(context, contacts, [], {"C1": _BRIEFED}) == {}
