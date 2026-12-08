"""Tests for `filter.relevance.is_relevant_flight` (`plans/mi-brief-
prose/plan.md` Stage 3).

The four tests are pinned with clean, boundary-exact synthetic
coordinates (mirroring `body-layer/tests/test_association.py`'s own
convention, e.g. `x=PLAYER_BUBBLE_RADIUS_M - 1.0`), since those are
deterministic and don't depend on disputed real-mission geometry. A
second block reproduces the real CSAR mission's own measured numbers
(`mission-interpreter/research/2026-12-08-pilot-brief-real-bytes.md`),
asserting the **measured** outcome -- which, for three of the six real
flights, disagrees with the plan's own worked table; see that research
note and `filter/relevance.py`'s own module docstring for the two
documented discrepancies this file does not paper over.
"""

from __future__ import annotations

from filter.relevance import PLAYER_BUBBLE_RADIUS_M, is_relevant_flight
from schema.briefing_facts import FriendlyWaypoint, WaypointTask

_OWN_GROUP_ID = 731
_FLIGHT_GROUP_ID = 900


def _waypoint(
    index: int,
    x: float,
    y: float,
    altitude_m: float = 500.0,
    tasks: tuple[WaypointTask, ...] = (),
    place_name: str | None = None,
    action: str = "Turning Point",
) -> FriendlyWaypoint:
    return FriendlyWaypoint(
        index=index,
        place_name=place_name,
        altitude_m=altitude_m,
        speed_mps=50.0,
        eta_s=0.0,
        action=action,
        x=x,
        y=y,
        tasks=tasks,
    )


#: A simple 10 km straight route, high altitude throughout -- the
#: baseline "own route" every synthetic test below measures against.
_OWN_ROUTE: tuple[FriendlyWaypoint, ...] = (
    _waypoint(0, 0.0, 0.0, altitude_m=500.0),
    _waypoint(1, 10_000.0, 0.0, altitude_m=500.0),
)


def test_false_when_nothing_matches_any_test() -> None:
    flight = (
        _waypoint(0, 0.0, 100_000.0, altitude_m=5000.0),
        _waypoint(1, 10_000.0, 100_000.0, altitude_m=5000.0),
    )

    assert (
        is_relevant_flight(flight, _OWN_ROUTE, None, _OWN_GROUP_ID, _FLIGHT_GROUP_ID)
        is False
    )


def test_order_true_when_flight_follows_ownship() -> None:
    flight = (
        _waypoint(
            0,
            0.0,
            100_000.0,
            tasks=(WaypointTask(id="Follow", group_id=_OWN_GROUP_ID),),
        ),
    )

    assert is_relevant_flight(flight, _OWN_ROUTE, None, _OWN_GROUP_ID, _FLIGHT_GROUP_ID)


def test_order_true_when_ownship_follows_flight() -> None:
    own_route = (
        _waypoint(0, 0.0, 0.0),
        _waypoint(
            1,
            10_000.0,
            0.0,
            tasks=(WaypointTask(id="Escort", group_id=_FLIGHT_GROUP_ID),),
        ),
    )
    flight = (_waypoint(0, 0.0, 100_000.0),)

    assert is_relevant_flight(flight, own_route, None, _OWN_GROUP_ID, _FLIGHT_GROUP_ID)


def test_order_false_when_task_names_a_different_group() -> None:
    flight = (
        _waypoint(
            0,
            0.0,
            100_000.0,
            tasks=(WaypointTask(id="Follow", group_id=999),),
        ),
    )

    assert (
        is_relevant_flight(flight, _OWN_ROUTE, None, _OWN_GROUP_ID, _FLIGHT_GROUP_ID)
        is False
    )


def test_shared_destination_true_within_bubble_of_own_final_waypoint() -> None:
    flight = (
        _waypoint(0, 0.0, 100_000.0),
        _waypoint(1, 10_000.0, PLAYER_BUBBLE_RADIUS_M - 1.0, altitude_m=5000.0),
    )

    assert is_relevant_flight(flight, _OWN_ROUTE, None, _OWN_GROUP_ID, _FLIGHT_GROUP_ID)


def test_shared_destination_false_just_outside_bubble() -> None:
    flight = (
        _waypoint(0, 0.0, 100_000.0),
        _waypoint(1, 10_000.0, PLAYER_BUBBLE_RADIUS_M + 1.0, altitude_m=5000.0),
    )

    assert (
        is_relevant_flight(flight, _OWN_ROUTE, None, _OWN_GROUP_ID, _FLIGHT_GROUP_ID)
        is False
    )


def test_shared_destination_true_via_matching_place_name() -> None:
    own_route = (
        _waypoint(0, 0.0, 0.0),
        _waypoint(1, 10_000.0, 0.0, place_name="Kepir"),
    )
    flight = (
        _waypoint(0, 0.0, 100_000.0),
        # Far from ownship's own final waypoint, but the author's task
        # text names the same place -- place-name match wins outright.
        _waypoint(1, 500_000.0, 500_000.0, altitude_m=5000.0, place_name="Kepir"),
    )

    assert is_relevant_flight(
        flight, own_route, "Kepir", _OWN_GROUP_ID, _FLIGHT_GROUP_ID
    )


def test_operating_in_area_true_for_orbit_at_high_altitude() -> None:
    """Explore notes, Q4: altitude is ignored entirely for continuous
    operation (an Orbit/racetrack), unlike a transient high pass."""
    flight = (
        _waypoint(0, 0.0, 300_000.0, altitude_m=6000.0),
        _waypoint(
            1,
            5_000.0,
            PLAYER_BUBBLE_RADIUS_M - 1.0,
            altitude_m=6000.0,
            tasks=(WaypointTask(id="Orbit"),),
        ),
    )

    assert is_relevant_flight(flight, _OWN_ROUTE, None, _OWN_GROUP_ID, _FLIGHT_GROUP_ID)


def test_operating_in_area_true_for_attack_task() -> None:
    flight = (
        _waypoint(0, 0.0, 200_000.0, altitude_m=4500.0),
        _waypoint(
            1,
            5_000.0,
            PLAYER_BUBBLE_RADIUS_M - 1.0,
            altitude_m=4500.0,
            tasks=(WaypointTask(id="AttackGroup", group_id=777),),
        ),
    )

    assert is_relevant_flight(flight, _OWN_ROUTE, None, _OWN_GROUP_ID, _FLIGHT_GROUP_ID)


def test_operating_in_area_false_when_task_waypoint_is_outside_bubble() -> None:
    flight = (
        _waypoint(0, 0.0, 200_000.0, altitude_m=4500.0),
        _waypoint(
            1,
            5_000.0,
            PLAYER_BUBBLE_RADIUS_M + 1.0,
            altitude_m=4500.0,
            tasks=(WaypointTask(id="AttackGroup", group_id=777),),
        ),
    )

    assert (
        is_relevant_flight(flight, _OWN_ROUTE, None, _OWN_GROUP_ID, _FLIGHT_GROUP_ID)
        is False
    )


def test_high_altitude_transit_near_route_is_not_relevant() -> None:
    """A high-altitude waypoint near the route but carrying no Orbit/
    attack task is a transient pass, not "operating" -- explore notes:
    "I'm not interested in friendly jets passing over at high alt."
    """
    flight = (_waypoint(0, 5_000.0, 1_000.0, altitude_m=9000.0),)

    assert (
        is_relevant_flight(flight, _OWN_ROUTE, None, _OWN_GROUP_ID, _FLIGHT_GROUP_ID)
        is False
    )


def test_low_and_in_area_true_at_ceiling_and_within_bubble() -> None:
    flight = (
        _waypoint(0, 0.0, 500_000.0, altitude_m=9000.0),
        _waypoint(1, 5_000.0, PLAYER_BUBBLE_RADIUS_M, altitude_m=800.0),
    )

    assert is_relevant_flight(flight, _OWN_ROUTE, None, _OWN_GROUP_ID, _FLIGHT_GROUP_ID)


def test_low_and_in_area_false_when_just_above_ceiling() -> None:
    flight = (_waypoint(0, 5_000.0, 0.0, altitude_m=800.1),)

    assert (
        is_relevant_flight(flight, _OWN_ROUTE, None, _OWN_GROUP_ID, _FLIGHT_GROUP_ID)
        is False
    )


def test_low_and_in_area_false_when_just_outside_bubble() -> None:
    flight = (_waypoint(0, 5_000.0, PLAYER_BUBBLE_RADIUS_M + 1.0, altitude_m=100.0),)

    assert (
        is_relevant_flight(flight, _OWN_ROUTE, None, _OWN_GROUP_ID, _FLIGHT_GROUP_ID)
        is False
    )


def test_single_waypoint_flight_near_departure_is_not_relevant() -> None:
    """The documented deviation (module docstring): a flight that never
    leaves the ground, parked near ownship's own departure point, is
    excluded from every geometry test -- without this a parked flight at
    the shared base would trivially pass "low and in area" through base
    proximity alone (rejected explicitly by the explore notes: "same
    base may launch very different flights - no")."""
    flight = (_waypoint(0, 100.0, 50.0, altitude_m=29.0),)  # one waypoint only

    assert (
        is_relevant_flight(flight, _OWN_ROUTE, None, _OWN_GROUP_ID, _FLIGHT_GROUP_ID)
        is False
    )


def test_single_waypoint_flight_still_eligible_for_order_test() -> None:
    """The length guard only gates tests 2-4 -- a parked flight with an
    (unusual, but possible) order naming ownship still counts."""
    flight = (
        _waypoint(
            0,
            100.0,
            50.0,
            altitude_m=29.0,
            tasks=(WaypointTask(id="Follow", group_id=_OWN_GROUP_ID),),
        ),
    )

    assert is_relevant_flight(flight, _OWN_ROUTE, None, _OWN_GROUP_ID, _FLIGHT_GROUP_ID)


def test_no_own_route_is_never_relevant() -> None:
    flight = (_waypoint(0, 0.0, 0.0, altitude_m=100.0),)

    assert (
        is_relevant_flight(flight, (), None, _OWN_GROUP_ID, _FLIGHT_GROUP_ID) is False
    )


# ---------------------------------------------------------------------------
# Real CSAR mission geometry (research note, 2026-12-08) -- own route is
# WP0 (Khmeimim) -> WP1, matching the mock's own "15 deg, 28.0 km".
# ---------------------------------------------------------------------------

_CSAR_OWN_ROUTE: tuple[FriendlyWaypoint, ...] = (
    _waypoint(0, 42926.0, 6270.0, altitude_m=29.0),
    _waypoint(1, 70033.0, 13344.0, altitude_m=618.0),
)


def test_real_mi8_21_low_and_in_area() -> None:
    """`0MI-8MTV2-21` (group 732): wp20 is 208 m from the own route, at
    400 m -- low and in area. The real group's own wp0 (ground action,
    departure field) is included too, to confirm it does not need to be
    the cause -- it is excluded from this test by
    `_GROUND_WAYPOINT_ACTIONS` either way."""
    flight = (
        _waypoint(0, 42852.0, 6252.0, altitude_m=29.0, action="From Ground Area"),
        _waypoint(20, 70217.0, 13440.0, altitude_m=400.0),
    )

    assert is_relevant_flight(flight, _CSAR_OWN_ROUTE, None, 731, 732)


def test_real_mi8_252_low_and_in_area() -> None:
    """`0MI-8MTV2-252` (group 733): wp1 is 9 m from the own route, at
    200 m -- low and in area."""
    flight = (
        _waypoint(0, 42853.0, 6303.0, altitude_m=29.0),
        _waypoint(1, 44691.0, 6721.0, altitude_m=200.0),
    )

    assert is_relevant_flight(flight, _CSAR_OWN_ROUTE, None, 731, 733)


def test_real_wingloong_uav_operating_in_area_despite_6000m_altitude() -> None:
    """`UAV-1` (group 716): orbits 2 849 m from the own route at
    6 000 m -- altitude ignored for a continuous Orbit (Q4)."""
    flight = (
        _waypoint(0, 72313.0, 12602.0, altitude_m=6000.0),
        _waypoint(
            1,
            72809.0,
            12702.0,
            altitude_m=6000.0,
            tasks=(WaypointTask(id="Orbit"),),
        ),
    )

    assert is_relevant_flight(flight, _CSAR_OWN_ROUTE, None, 731, 716)


def test_real_parked_mi26_not_relevant_with_the_documented_guard() -> None:
    """`Rotary-3` (group 530): one waypoint ("From Parking Area"),
    parked 904 m from ownship's own departure leg -- the plan's own
    worked table says `False`; either documented fix alone makes this
    hold (the ground-action exclusion, or the single-waypoint guard --
    see the module docstring and the research note's "found
    discrepancy": a strict reading of the four tests alone reads `True`
    here)."""
    flight = (
        _waypoint(0, 42752.0, 5383.0, altitude_m=29.0, action="From Parking Area"),
    )

    assert is_relevant_flight(flight, _CSAR_OWN_ROUTE, None, 731, 530) is False


def test_ground_action_waypoint_excluded_even_with_a_second_real_waypoint() -> None:
    """Isolates the ground-action fix from the single-waypoint guard: a
    two-waypoint flight whose *first* waypoint is a ground-start action
    sitting near ownship's own departure leg, at low altitude, must not
    be relevant on that waypoint alone -- its second (real, airborne)
    waypoint is far away and carries nothing."""
    flight = (
        _waypoint(0, 100.0, 50.0, altitude_m=29.0, action="From Ground Area"),
        _waypoint(1, 500_000.0, 500_000.0, altitude_m=4000.0),
    )

    assert (
        is_relevant_flight(flight, _OWN_ROUTE, None, _OWN_GROUP_ID, _FLIGHT_GROUP_ID)
        is False
    )


def test_real_su33_cap_reads_relevant_despite_the_plans_own_table() -> None:
    """`SU-35-23` (group 729): orbits only 3 323 m from ownship's own
    departure leg -- well inside the 10 km bubble -- while flying a real
    `Orbit` task. Under the four tests exactly as written this reads
    `True`; the plan's own worked table says `False`. No guard in this
    module changes this (see module docstring and the research note's
    second documented discrepancy) -- asserting the measured outcome
    rather than papering over it."""
    flight = (
        _waypoint(0, 53077.0, 4135.0, altitude_m=4500.0),
        _waypoint(
            1,
            53631.0,
            5629.0,
            altitude_m=4500.0,
            tasks=(WaypointTask(id="Orbit"),),
        ),
    )

    assert is_relevant_flight(flight, _CSAR_OWN_ROUTE, None, 731, 729)


def test_real_su25_attack_task_reads_not_relevant_despite_the_plans_amendment() -> None:
    """`SU-25-30` (group 730): its `AttackGroup` task sits at
    `(82214, 2791)`, 16 117 m from ownship's own route -- outside the
    10 km bubble. The plan's own amendment describes this pair as
    relevant ("~4 km from the pickup"), but that distance is measured
    from the **target group's** actual position (never read by this
    filter, no-omniscience) to the pickup, not from the Su-25's own task
    waypoint to ownship's route -- the only distance this filter can
    compute without reading enemy position. See the research note's
    third documented discrepancy.

    Its own wp0 ("From Parking Area", the real action) is 815 m from
    ownship's own departure leg at 29 m -- confirms the ground-action
    fix above is load-bearing here too: without it, this flight would
    read `True` via wp0's base proximity alone, independent of the
    attack task entirely."""
    flight = (
        _waypoint(0, 43049.0, 5464.0, altitude_m=29.0, action="From Parking Area"),
        _waypoint(
            1,
            82214.0,
            2791.0,
            altitude_m=4500.0,
            tasks=(WaypointTask(id="AttackGroup", group_id=725),),
        ),
    )

    assert is_relevant_flight(flight, _CSAR_OWN_ROUTE, None, 731, 730) is False


def test_player_bubble_radius_m_pinned_against_body_layer() -> None:
    """**The shared anchor (module independence, root `CLAUDE.md`).**
    `PLAYER_BUBBLE_RADIUS_M` is a copied literal, not an import, from
    body-layer's `perception.association.PLAYER_BUBBLE_RADIUS_M` -- this
    pins this side's own copy against the externally-fixed value;
    body-layer's own `tests/test_relevance_radius_pin.py` pins its real
    value against the identical literal. Keep both in sync."""
    assert PLAYER_BUBBLE_RADIUS_M == 10_000.0
