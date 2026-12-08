"""Which other known own-side flights (`plans/mi-brief-prose/plan.md`
Stage 3) are relevant enough to show the pilot on the brief page.

**Code owns facts; the page filters, the data doesn't** (plan
Invariants, carried forward from alignment Finding 2): every known
own-side `FriendlyFlight` is kept as data regardless
(`schema.briefing_facts._build_friendly_flights`) -- this module only
computes the `relevant: bool` stored on it. The page (Stage 6, not built
yet) is the one place that filters on it.

Four tests (`is_relevant_flight`), first match wins:

1. **named in an order, either direction** -- `flight`'s own route
   carries a `Follow`/`Escort` task naming `own_group_id`, or ownship's
   own route carries one naming `flight_group_id` (reads
   `FriendlyWaypoint.tasks`, the same raw-task walk `schema.
   briefing_facts._parse_waypoint_tasks` already does per waypoint --
   not a second parser; a later Follow-grouping stage can reuse the same
   field rather than re-walking the route).
2. **shared destination** -- the flight's own final waypoint's place
   name matches `own_task_place` (not resolved by this plan's own Stage
   3 wiring -- always `None` today, see `schema.briefing_facts.
   build_briefing_facts`; a future stage that parses the author's task
   text for a named place can supply it without touching this function),
   or lies within `PLAYER_BUBBLE_RADIUS_M` of ownship's own final
   waypoint.
3. **operating in the area** -- any waypoint carrying an `Orbit`
   (racetrack/station-keeping) or attack task lies within
   `PLAYER_BUBBLE_RADIUS_M` of any leg of `own_route`, altitude ignored
   entirely (explore notes, "Goal check answers", Q4: *"if something is
   operating continuously overhead, that gets in"* -- the high-altitude
   cut applies only to a transient pass, never to continuous operation).
4. **low and in area** -- any waypoint both at or below
   `_LOW_ALTITUDE_CEILING_M` and within `PLAYER_BUBBLE_RADIUS_M` of any
   leg of `own_route`.

**Two deviations from the plan's literal wording, flagged in the
Implementer's report rather than resolved by the plan itself** -- both
found by measuring the real CSAR mission's own bytes, 2026-12-08
(`mission-interpreter/research/2026-12-08-pilot-brief-real-bytes.md`):

- **A waypoint carrying a ground-start/landing action
  (`_GROUND_WAYPOINT_ACTIONS`: `"From Ground Area"`/`"From Parking
  Area"`/`"Landing"`) is excluded from tests 3 and 4** (never from the
  order test or the shared-destination test, both of which have their
  own reason to look at exactly that waypoint). Without this, **every**
  own-side flight based at the same field as ownship trivially passes
  "low and in area" through its own departure point alone -- ownship's
  own route starts at that field too, so the point is always within
  `PLAYER_BUBBLE_RADIUS_M` and always at ground altitude. This is not a
  single case: the real mission's Su-25 pair (`SU-25-30`) only reads
  `False` overall (matching the plan's own amended table) once this
  filter is applied -- without it, its ground-parked wp0 alone makes it
  relevant regardless of where its `AttackGroup` task actually points,
  which both reinstates "same departure base" as a relevance signal
  (explore notes: *"same base may launch very different flights -
  no"*) and would make the test meaningless for any flight based at the
  same field.
- **A flight whose own route never leaves the ground (fewer than two
  waypoints at all -- e.g. a group parked at the departure field for
  the whole mission with no second waypoint to even carry a ground
  action) is excluded from tests 2-4 outright**, as a second line of
  defence for the same reason. Confirmed on the real mission's parked
  Mi-26 (`Rotary-3`, one waypoint, ground action, 904 m from ownship's
  own route): either fix alone makes it read `False`, matching the
  plan's own table. The order test still applies regardless of route
  length or waypoint action (a parked group could, in principle, still
  carry a Follow/Escort task on ownship).

**A second, separately-flagged discrepancy the research note also
measured and this module does not attempt to resolve**: the real
mission's Su-33 CAP pair orbits only ~3.3 km from ownship's own route
(well inside the bubble) while flying a real `Orbit` task, so test 3
reads `True` under the four tests exactly as written -- the plan's own
worked table says `False`. No guard here changes this; see the research
note and the Implementer's report for both discrepancies, and this
module's own test file for a test that documents the measured (not the
plan's claimed) outcome.

Module independence: `PLAYER_BUBBLE_RADIUS_M` is copied from body-layer's
`perception.association.PLAYER_BUBBLE_RADIUS_M` (10000.0 m, checked
2026-12-08) rather than imported (root `CLAUDE.md`, "Module
independence") -- pinned by this module's own test file and mirrored in
body-layer's own test suite, the same posture `filter.type_prior`'s
`op_class` copy already established (U2)."""

from __future__ import annotations

import math
from typing import TYPE_CHECKING, Final

if TYPE_CHECKING:
    from schema.briefing_facts import FriendlyWaypoint

#: Copied literally from body-layer's `perception.association.
#: PLAYER_BUBBLE_RADIUS_M` -- checked 2026-12-08. Not imported (module
#: independence, root `CLAUDE.md`). Pinned against that value by this
#: module's own test file and mirrored in body-layer's own test suite
#: (`test_relevance_radius_pin.py`) -- keep both literals identical.
PLAYER_BUBBLE_RADIUS_M: Final[float] = 10000.0

#: First cut, not copied from any body-layer constant -- none answers
#: "low" for a relevance *filter* (as opposed to a flight-control concept
#: like `HELI_SURFACE_AGL_MAX_M`/`FLOOR_AGL_M`). Plan's U3: 800 m, source
#: `project_operating_altitude_envelope` agent memory's own figure for
#: normal low-level Mi-24P operations (root `CLAUDE.md`, "Sane values,
#: always" -- every new numeric boundary names its source). Compared
#: against whatever `FriendlyWaypoint.altitude_m` already is, which is
#: not guaranteed to be AGL (plan's own Risks section) -- not converted
#: here.
_LOW_ALTITUDE_CEILING_M: Final[float] = 800.0

#: `route.points[*].task.params.tasks[*]` ids that name another group as
#: "ours to follow/escort" -- the order test, either direction.
_ORDER_TASK_IDS: Final[frozenset[str]] = frozenset({"Follow", "Escort"})

#: Attack-task ids an own-side flight's waypoint can carry -- real-bytes-
#: confirmed shape is `AttackGroup` (CSAR's Su-25 pair, research note);
#: the rest are the plan's own documented list, same closed-vocabulary
#: posture.
_ATTACK_TASK_IDS: Final[frozenset[str]] = frozenset(
    {
        "AttackGroup",
        "AttackUnit",
        "AttackMapObject",
        "Bombing",
        "BombingRunway",
        "EngageTargetsInZone",
    }
)

#: Test 3's own task-id vocabulary -- attack tasks plus `Orbit`.
_OPERATING_TASK_IDS: Final[frozenset[str]] = _ATTACK_TASK_IDS | {"Orbit"}

#: `RoutePoint.action` values that mark a waypoint as "on the ground,"
#: not "operating" anywhere -- real-bytes-confirmed (`mission-interpreter/
#: research/2026-12-08-pilot-brief-real-bytes.md`): `"From Ground Area"`
#: (`TakeOffGround`), `"From Parking Area"` (`TakeOffParking`), and
#: `"Landing"` (`Land`). See module docstring's "Deviation" note -- tests
#: 3/4 only; the order and shared-destination tests have their own
#: reason to look at exactly this waypoint.
_GROUND_WAYPOINT_ACTIONS: Final[frozenset[str]] = frozenset(
    {"From Ground Area", "From Parking Area", "Landing"}
)


def _finite_point(x: float, y: float) -> tuple[float, float] | None:
    """`(x, y)` or `None` if either coordinate is not finite -- "Sane
    values, always" (root `CLAUDE.md`): a malformed waypoint coordinate
    is excluded from every geometry test rather than treated as "near"
    or "far" by a guess, mirroring `schema.territory._finite_float`'s
    established pattern (plan Invariants)."""
    if not (math.isfinite(x) and math.isfinite(y)):
        return None
    return (x, y)


def _point_to_segment_distance(
    point: tuple[float, float],
    start: tuple[float, float],
    end: tuple[float, float],
) -> float:
    px, py = point
    ax, ay = start
    bx, by = end
    dx, dy = bx - ax, by - ay
    if dx == 0.0 and dy == 0.0:
        return math.hypot(px - ax, py - ay)
    t = ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy)
    t = max(0.0, min(1.0, t))
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))


def _point_to_polyline_distance(
    point: tuple[float, float], polyline: tuple[tuple[float, float], ...]
) -> float | None:
    """Minimum distance from `point` to any leg of `polyline` (treated
    as a single point if `polyline` has exactly one vertex). `None` if
    `polyline` is empty -- no route to measure against."""
    if not polyline:
        return None
    if len(polyline) == 1:
        return math.hypot(point[0] - polyline[0][0], point[1] - polyline[0][1])
    return min(
        _point_to_segment_distance(point, polyline[i], polyline[i + 1])
        for i in range(len(polyline) - 1)
    )


def _waypoint_point(waypoint: FriendlyWaypoint) -> tuple[float, float] | None:
    return _finite_point(waypoint.x, waypoint.y)


def _own_polyline(
    own_route: tuple[FriendlyWaypoint, ...],
) -> tuple[tuple[float, float], ...]:
    points: list[tuple[float, float]] = []
    for waypoint in own_route:
        point = _waypoint_point(waypoint)
        if point is not None:
            points.append(point)
    return tuple(points)


def named_in_order(
    flight_waypoints: tuple[FriendlyWaypoint, ...],
    own_route: tuple[FriendlyWaypoint, ...],
    own_group_id: int,
    flight_group_id: int,
) -> bool:
    """`True` iff `flight_waypoints`' own route carries a `Follow`/
    `Escort` task naming `own_group_id`, or `own_route` carries one
    naming `flight_group_id` -- either direction. Public (not `_`-
    prefixed): `schema.briefing_facts` reuses this exact test to fold a
    flight that orders *ownship* specifically into the Flight line
    (2026-12-08 brief-page feedback, item 3) rather than re-walking the
    route a second time."""
    for waypoint in flight_waypoints:
        for task in waypoint.tasks:
            if task.id in _ORDER_TASK_IDS and task.group_id == own_group_id:
                return True
    for waypoint in own_route:
        for task in waypoint.tasks:
            if task.id in _ORDER_TASK_IDS and task.group_id == flight_group_id:
                return True
    return False


def _shares_destination(
    flight_waypoints: tuple[FriendlyWaypoint, ...],
    own_route: tuple[FriendlyWaypoint, ...],
    own_task_place: str | None,
) -> bool:
    if not flight_waypoints or not own_route:
        return False
    flight_destination = flight_waypoints[-1]
    own_destination = own_route[-1]
    if (
        own_task_place is not None
        and flight_destination.place_name is not None
        and flight_destination.place_name == own_task_place
    ):
        return True
    flight_point = _waypoint_point(flight_destination)
    own_point = _waypoint_point(own_destination)
    if flight_point is None or own_point is None:
        return False
    distance = math.hypot(
        flight_point[0] - own_point[0], flight_point[1] - own_point[1]
    )
    return distance <= PLAYER_BUBBLE_RADIUS_M


def _operates_in_area(
    flight_waypoints: tuple[FriendlyWaypoint, ...],
    polyline: tuple[tuple[float, float], ...],
) -> bool:
    for waypoint in flight_waypoints:
        if waypoint.action in _GROUND_WAYPOINT_ACTIONS:
            continue
        if not any(task.id in _OPERATING_TASK_IDS for task in waypoint.tasks):
            continue
        point = _waypoint_point(waypoint)
        if point is None:
            continue
        distance = _point_to_polyline_distance(point, polyline)
        if distance is not None and distance <= PLAYER_BUBBLE_RADIUS_M:
            return True
    return False


def _low_and_in_area(
    flight_waypoints: tuple[FriendlyWaypoint, ...],
    polyline: tuple[tuple[float, float], ...],
) -> bool:
    for waypoint in flight_waypoints:
        if waypoint.action in _GROUND_WAYPOINT_ACTIONS:
            continue
        if not math.isfinite(waypoint.altitude_m):
            continue
        if waypoint.altitude_m > _LOW_ALTITUDE_CEILING_M:
            continue
        point = _waypoint_point(waypoint)
        if point is None:
            continue
        distance = _point_to_polyline_distance(point, polyline)
        if distance is not None and distance <= PLAYER_BUBBLE_RADIUS_M:
            return True
    return False


def is_point_relevant_to_route(
    x: float, y: float, own_route: tuple[FriendlyWaypoint, ...]
) -> bool:
    """Whether the point `(x, y)` (a friendly ground group's position,
    `plans/mi-brief-prose/plan.md` Stage 4/E10) lies within
    `PLAYER_BUBBLE_RADIUS_M` of any leg of `own_route` -- the same
    proximity test `_shares_destination`/`_operates_in_area` already use
    internally for a flight's own waypoints, exposed here rather than
    duplicated (plan: "the same geometry helper Stage 3 uses")."""
    point = _finite_point(x, y)
    if point is None:
        return False
    polyline = _own_polyline(own_route)
    distance = _point_to_polyline_distance(point, polyline)
    return distance is not None and distance <= PLAYER_BUBBLE_RADIUS_M


def is_relevant_flight(
    flight_waypoints: tuple[FriendlyWaypoint, ...],
    own_route: tuple[FriendlyWaypoint, ...],
    own_task_place: str | None,
    own_group_id: int,
    flight_group_id: int,
) -> bool:
    """`True` iff the flight whose route is `flight_waypoints` (another
    known own-side flight, never ownship itself) is relevant enough to
    show the pilot -- see module docstring for the four tests and the
    documented deviation/discrepancies."""
    if named_in_order(flight_waypoints, own_route, own_group_id, flight_group_id):
        return True
    if len(flight_waypoints) < 2:
        # See module docstring's "Deviation" note.
        return False
    if _shares_destination(flight_waypoints, own_route, own_task_place):
        return True
    polyline = _own_polyline(own_route)
    if not polyline:
        return False
    if _operates_in_area(flight_waypoints, polyline):
        return True
    return _low_and_in_area(flight_waypoints, polyline)
