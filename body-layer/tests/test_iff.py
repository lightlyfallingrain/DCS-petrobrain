"""`belief.iff` -- whose side a contact is on (BL-B12 Stage 5; DCS World video
game add-on). DCS `x` north, `z` east. The front runs north along z = 0
from x = 0 to x = 20 km, friendly on its left (west, z < 0)."""

from __future__ import annotations

import math
from typing import Any

from belief.area_picture import parse_area_picture
from belief.classification import SpecificityLevel, new_classification_belief
from belief.contacts import Contact
from belief.groups import Group
from belief.iff import (
    EMPTY_CONTEXT,
    IFF_BRIEFED_POSITION_MATCH_M,
    IffBelief,
    evaluate_iff,
    iff_context,
)
from belief.position_belief import Covariance2D, PositionEstimate
from perception.source import OwnshipState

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
    # U8: "that is one case where it's important to check and not fire on friendlies".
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


# -- Stage 7: hostile ---------------------------------------------------------


def _ownship(x: float, z: float, agl: float = 100.0) -> OwnshipState:
    return OwnshipState(
        t_sim=0.0, x=x, z=z, alt_m=agl, alt_agl_m=agl, heading_true_deg=0.0
    )


def test_enemy_air_defence_in_reach_is_hostile_out_of_reach_is_not() -> None:
    # OP_SPAAG: a red-only class, believed reach 2408 m.
    shilka = _contact("C1", 5000, 3000, "OP_SPAAG")
    near = evaluate_iff(_context(), [shilka], [], _ownship(5000, 1000))
    assert near["C1"] == IffBelief("enemy", "plain", "type", hostile=True)
    far = evaluate_iff(_context(), [shilka], [], _ownship(5000, -5000))
    assert far["C1"] == IffBelief("enemy", "plain", "type")


def test_no_ownship_or_no_envelope_is_not_hostile() -> None:
    shilka = _contact("C1", 5000, 3000, "OP_SPAAG")
    assert not evaluate_iff(_context(), [shilka], [])["C1"].hostile
    truck = _contact("C2", 10_000, 6000)  # known enemy location, no envelope
    result = evaluate_iff(_context(), [truck], [], _ownship(10_000, 5900))
    assert result["C2"].verdict == "enemy" and not result["C2"].hostile


def test_firing_makes_an_enemy_hostile_and_firing_at_us_needs_no_other_cue() -> None:
    at_us = _contact("C1", 5000, -3000)
    at_us.firing_targets_ownship = True
    result = evaluate_iff(_context(), [at_us], [])
    assert result["C1"] == IffBelief("enemy", "plain", "firing_at_us", hostile=True)
    seen = _contact("C2", 10_000, 6000)
    seen.firing_visible = True
    assert evaluate_iff(_context(), [seen], [])["C2"].hostile


def test_firing_seen_from_a_no_verdict_or_friendly_contact_is_not_hostile() -> None:
    # `firing_visible` does not know its target's side (plan, Risks).
    unknown = _contact("C1", 5000, 8000)
    unknown.firing_visible = True
    assert evaluate_iff(_context(), [unknown], []) == {}
    own = _contact("C2", 0, 0, "OP_SRSAM")
    own.firing_visible = True
    own_only = _context(priors={"blue": ["OP_SRSAM"], "red": ["OP_TRUCK"]})
    result = evaluate_iff(own_only, [own], [], _ownship(0, 100))
    assert result["C2"].verdict == "friendly" and not result["C2"].hostile


def test_one_hostile_member_makes_the_group_hostile() -> None:
    shilka = _contact("C1", 5000, 3000, "OP_SPAAG")
    truck = _contact("C2", 5050, 3000)
    group = _group({"C1", "C2"}, 5025, 3000)
    result = evaluate_iff(_context(), [shilka, truck], [group], _ownship(5000, 1000))
    assert result["C1"].hostile and result["C2"].hostile
