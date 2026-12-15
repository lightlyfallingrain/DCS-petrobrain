"""`BriefingFacts`: the pilot's printed-brief facts, built by pure
deterministic code -- `plans/mi-briefing-reading/plan.md` Stage 4. No
model, no judgment; every value traces to one `.miz` field or a fixed,
documented conversion (date/time, weather unit conversions, true-course
nav bearings, loadout/radio passthrough, the two world-model-resolved
place names).

**Deliberately does not import `schema.build`** (circularity: `schema.
build` imports `schema.understanding`, which declares `BriefingFacts` as
one of its own fields). The caller (`player_intent.main.interpret`)
resolves the ownship group once via `schema.build.find_ownship` -- the
same public resolver `runtime.route_read` already calls independently,
per that function's own docstring ("so a model-free route read can call
the exact same resolver... rather than a second, independently-maintained
copy") -- and passes the resolved `EnrichedGroup`/unit-type straight in as
plain values, not a second import of this module's own dependency chain.

**Own-side only.** `friendly_flights` walks `enriched`'s own coalition's
groups only; by the time `enriched` reaches this function, `filter.
crew_available`'s Stage 2 side-aware rule has already dropped every other
side's group entirely, so "every remaining group besides ownship's own"
*is* "every other known own-side flight" with no further filtering needed
here.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from coords import position_to_mgrs
from filter.relevance import (
    is_point_relevant_to_route,
    is_relevant_flight,
    named_in_order,
)
from miz.tree import Coalition, Group, RawMission, RoutePoint, Unit, find_group_by_id
from world_enrich.schema import (
    EnrichedGroup,
    EnrichedMission,
    EnrichedRoutePoint,
    WorldRef,
)
from world_enrich.world_model_client import WorldModelClient

#: The real, DCS-shipped `unit.skill` values that mark a player-controlled
#: slot -- mirrors `schema.build`'s own (private) `_PLAYER_SKILLS`, copied
#: rather than imported to keep this module out of `schema.build`'s import
#: chain (see module docstring).
_PLAYER_SKILLS = ("Player", "Client")

#: `weather.wind`'s three real keys and the altitude (metres) each one
#: represents -- real-bytes-confirmed (`mission-interpreter/research/
#: 2026-12-07-briefing-fields-real-bytes.md`).
_WIND_LEVEL_ALTITUDES_M: dict[str, float] = {
    "atGround": 0.0,
    "at2000": 2000.0,
    "at8000": 8000.0,
}

#: mmHg -> hPa / inHg, the two fixed conversion factors -- checked against
#: the explore notes' own worked example (760 mmHg -> 1013.25 hPa /
#: 29.92 inHg).
_HPA_PER_MMHG = 1.33322368
_INHG_PER_MMHG = 0.0393701

#: `weather.groundTurbulence` is in DCS's own internal unit; ×0.1 is the
#: conversion to m/s (explore notes' worked example: 13 -> 1.3 m/s).
_TURBULENCE_MPS_PER_UNIT = 0.1

#: How close a route waypoint must be to a settlement/airfield/runway
#: before its own route-point label gets that place's name appended
#: (user, 2026-12-08, `docs/acceptance/2026-12-08-brief-route-loadout-
#: feedback.md`: "within a few hundred metres" -- taken as 400 m, a
#: main-loop first cut, not a measured figure).
_WAYPOINT_LABEL_RADIUS_M = 400.0


@dataclass(frozen=True, slots=True)
class WindReading:
    """One `weather.wind.<level>` entry, converted to the *from* (meteo)
    bearing the pilot wants -- the file's own `dir` is the *to* bearing
    (explore notes: "here I want to know the bearing wind is blowing
    *from* not *to*")."""

    level: str
    altitude_m: float
    speed_mps: float
    from_bearing_deg: float


@dataclass(frozen=True, slots=True)
class Weather:
    temperature_c: float
    qnh_hpa: float
    qnh_mmhg: float
    qnh_inhg: float
    cloud_base_m: float
    turbulence_mps: float
    wind: tuple[WindReading, ...]


@dataclass(frozen=True, slots=True)
class NavLeg:
    """One leg of the own-side route: true bearing (planar `atan2`, DCS
    coordinates are already a flat projection, no geodesy needed) and
    distance between two consecutive waypoints. Never reconciled against
    the author's own prose heading (explore notes: Flaming Aleppo's
    "057° vs. 062° disagreement" is never consulted here).

    `from_place_name`/`to_place_name` (added for Stage 7's rendering,
    `plans/mi-briefing-reading/plan.md`) reuse the same already-enriched
    `world_ref` each route point already carries (MI-2) -- not a new
    world-model lookup, the same "already-enriched" reuse `departure_
    field_name`/`friendly_flights` waypoints already rely on.

    **A route-point's own label is always `WP<index>`** (user, 2026-12-08,
    `docs/acceptance/2026-12-08-brief-route-loadout-feedback.md`); these
    two fields hold a place name to *append* to that label -- "inside the
    place or within `_WAYPOINT_LABEL_RADIUS_M`" (`_route_point_name`) --
    never a replacement for it, and `None` when the waypoint doesn't
    qualify. Not the same rule as `_place_name` (used for the departure
    field, bullseye, and other flights' waypoints), which has no
    distance threshold at all -- scoped to this field only, see
    `_route_point_name`'s own docstring."""

    from_index: int
    to_index: int
    true_bearing_deg: float
    distance_m: float
    from_place_name: str | None = None
    to_place_name: str | None = None
    #: `plans/mi-brief-prose/plan.md` Stage 6 ("MGRS as last column") --
    #: the leg's destination waypoint's own MGRS grid reference, from the
    #: world-model's `describe_position` (same call `_bullseye_name`/the
    #: legend join already make), `None` when the world-model build in
    #: use doesn't carry the `mgrs` field.
    to_mgrs: str | None = None
    #: The leg's own *origin* waypoint's MGRS, same lookup as `to_mgrs`
    #: against the other end of the leg (2026-12-08 late follow-up: the
    #: page's per-waypoint nav rows need each waypoint's own position,
    #: not only where each leg ends -- `schema.pilot_brief_page._nav_table`
    #: reads a waypoint's `from_mgrs` off the leg that starts there, and
    #: the route's own last waypoint's `to_mgrs` off the leg that ends
    #: there, since no leg starts at the last waypoint).
    from_mgrs: str | None = None


@dataclass(frozen=True, slots=True)
class Loadout:
    """`unit.payload.fuel`/`.pylons[*].CLSID` verbatim, plus each pylon's
    own station number (`.pylons[*].num`, `None` when absent) in the same
    order. The brief prints names (`miz.weapon_names`); the data keeps the
    CLSIDs, the stable identity."""

    fuel_kg: float | None
    pylons: tuple[str, ...]
    stations: tuple[int | None, ...] = ()


@dataclass(frozen=True, slots=True)
class WaypointTask:
    """One task attached to a route point's own
    `task.params.tasks[*]` entry (`RoutePoint.raw`, real shape confirmed
    against the CSAR mission, `mission-interpreter/research/
    2026-12-08-pilot-brief-real-bytes.md`) -- its `id` (e.g. `"Follow"`/
    `"Orbit"`/`"AttackGroup"`) and, when present, the group id it names
    (`params.groupId`). `WrappedAction` entries (editor-option toggles --
    ROE, reaction-to-threat, and the like -- never a real order) are
    never captured here, see `_parse_waypoint_tasks`. Read by
    `filter.relevance` for the order/operating-in-area tests; a later
    Follow-grouping stage reuses this same field rather than re-walking
    the route (plan Stage 3's own note)."""

    id: str
    group_id: int | None = None


@dataclass(frozen=True, slots=True)
class FriendlyWaypoint:
    """One `Route.points[]` entry on a friendly flight's route -- waypoint
    number (its index), the already-enriched place name, altitude, speed,
    ETA and action, i.e. `RoutePoint`'s own fields plus the enrichment
    WP0 already gets. `x`/`y` (DCS's native planar coordinates) and
    `tasks` (Stage 3 above) were added so `filter.relevance` can test
    geometry/orders without a second pass over the raw route."""

    index: int
    place_name: str | None
    altitude_m: float
    speed_mps: float
    eta_s: float
    action: str
    x: float
    y: float
    tasks: tuple[WaypointTask, ...] = ()


@dataclass(frozen=True, slots=True)
class FriendlyFlight:
    """One other known own-side flight (U3) -- callsign, aircraft type,
    unit count, comms, and its route. **Carried, not rendered this pass**
    (U3: "prose for now... bring the data in for later use") --
    `service/briefing_text.py` (Stage 7) has no code path reading this.

    `relevant` (Stage 3, `filter.relevance.is_relevant_flight`) is
    computed and stored for **every** known own-side flight -- the page
    (Stage 6, not built yet) is the only place that filters on it (plan
    Invariants: "Code owns facts; the page filters, the data doesn't").
    `group_id` is the flight's own `Group.group_id` -- needed by
    `filter.relevance`'s order test (naming this flight from ownship's
    own route) and by a later Follow-grouping stage.

    `mission_label` (Stage 4) is the *lead* group's own editor "Task"
    dropdown (`Group.task`, e.g. `"Transport"`) when this entry already
    folds a `Follow`-linked group into the one it follows (explore
    notes: *"that's a DCS limitation, use editor task name"* -- never an
    inferred label like "SAR"). `target_place_name` (Stage 4) is the
    place name of this flight's attack-task target, resolved only when
    that target's `category == "static"` (a fixed site) -- `None` for a
    mobile target (per the explore notes' "known unit" rule) or a flight
    with no attack task at all."""

    callsign: str | None
    aircraft_type: str
    count: int
    frequency_mhz: float | None
    modulation: int | None
    waypoints: tuple[FriendlyWaypoint, ...]
    group_id: int
    relevant: bool
    mission_label: str | None = None
    target_place_name: str | None = None


@dataclass(frozen=True, slots=True)
class FriendlyGround:
    """One own-side `vehicle`/`ship` group kept as data regardless of
    relevance (`plans/mi-brief-prose/plan.md` Stage 4, E10) -- the page
    (Stage 6) shows only `relevant` ones, one line each: `'Friendly
    ground: <type> group "<name>" beside WP<n>, <MGRS>'`. Built from
    every own-side group `filter.crew_available` already keeps (own
    side, not late-activation -- HQ knows its own units), not filtered
    by this module any further.

    `unit_type` is the first unit's raw `Unit.type` string (DCS type
    names, e.g. `"BTR-82A"`, are already the display name -- no separate
    lookup table exists for this). `nearest_waypoint_index` is the own
    route's closest waypoint by planar distance, `None` when the own
    route is empty or the group's own position is non-finite. `relevant`
    (`filter.relevance.is_point_relevant_to_route`) is `True` iff this
    group's position lies within `PLAYER_BUBBLE_RADIUS_M` of any leg of
    the own route."""

    name: str
    unit_type: str
    nearest_waypoint_index: int | None
    x: float
    y: float
    mgrs: str | None
    relevant: bool
    #: Every unit's `Unit.type`, in unit order (MI-B12: the chart label
    #: summarises the group's main categories). Defaulted so a reading
    #: stored before this field existed still loads; its readers fall back
    #: to `unit_type`.
    unit_types: tuple[str, ...] = ()
    #: The first unit's callsign that has one (`_callsign_display`), for the
    #: chart tag (user, 2026-12-16: "most don't, mission important ones may
    #: have"). `None` for most ground groups.
    callsign: str | None = None


@dataclass(frozen=True, slots=True)
class BriefingFacts:
    """The pilot's printed-brief facts -- all `FACT`, all code, no model
    call. See module docstring."""

    start_date_iso: str | None
    start_time: str | None
    side: str | None
    flight: str | None
    task: str | None
    #: The pilot brief page's title (2026-12-08 brief-page feedback, item
    #: 1): the mission's own `sortie` field (dictionary-resolved,
    #: `RawMission.briefing.sortie`), or `raw.theatre` when `sortie` is
    #: absent/empty -- **never** the mission's storage key hash, which
    #: has no relation to the mission's own content at all.
    mission_name: str | None
    weather: Weather | None
    departure_field_name: str | None
    bullseye_name: str | None
    nav_table: tuple[NavLeg, ...]
    loadout: Loadout | None
    radio_presets: Mapping[str, Any] | None
    friendly_flights: tuple[FriendlyFlight, ...]
    #: `plans/mi-brief-prose/plan.md` Stage 4, E10 -- every own-side
    #: `vehicle`/`ship` group, kept as data regardless of relevance (same
    #: "code owns facts; the page filters" posture as `friendly_flights`).
    friendly_ground: tuple[FriendlyGround, ...] = ()
    #: The player's own aircraft's callsign display string (Stage 7's
    #: rendering, added for the "Flight: 1 * Mi-8 callsign 800" / "group
    #: name: 800" lines in the explore notes' worked example) -- resolved
    #: the same way as `_callsign_display` already resolves every other
    #: unit's callsign (`Unit.callsign`'s two real shapes). `None` when
    #: the player's own unit has no callsign.
    own_callsign: str | None = None
    #: The player's own aircraft type (DCS unit type, e.g. "Mi-24P"), so
    #: the brief can number radio channels the way that cockpit's own
    #: selector does (`service.briefing_text._RADIO_COCKPIT_NUMBERING`).
    ownship_unit_type: str | None = None


def build_briefing_facts(
    raw: RawMission,
    enriched: EnrichedMission,
    own_side: str | None,
    ownship_group: EnrichedGroup | None,
    ownship_unit_type: str | None,
    world_client: WorldModelClient,
) -> BriefingFacts:
    """Build `BriefingFacts` from `raw`/`enriched` plus the already-
    resolved ownship (`ownship_group`/`ownship_unit_type`, `None` when
    `schema.build.find_ownship` found 0 or >=2 matches -- the same
    cardinality posture every other stage uses, no guessed fallback).

    `own_side`/`ownship_group` being `None` degrades every side-dependent
    field to `None`/empty rather than a guessed value ("Sane values,
    always" -- root `CLAUDE.md`)."""
    weather = _build_weather(raw.weather)
    side = own_side
    mission_name = _mission_name(raw)
    own_group_id = ownship_group.group.group_id if ownship_group is not None else None
    task = ownship_group.group.task if ownship_group is not None else None
    departure_field_name = _departure_field_name(ownship_group)
    bullseye_name = _bullseye_name(raw, own_side, world_client)
    nav_table = _build_nav_table(ownship_group, enriched.theatre)
    loadout = _build_loadout(ownship_group)
    radio_presets = _build_radio_presets(ownship_group)
    own_route = _build_waypoints(
        ownship_group.route if ownship_group is not None else None
    )
    friendly_flights, own_wingman_units = _build_friendly_flights(
        raw, enriched, own_side, own_group_id, own_route, world_client
    )
    flight = (
        f"{ownship_unit_type} x{len(ownship_group.group.units) + own_wingman_units}"
        if ownship_group is not None and ownship_unit_type is not None
        else None
    )
    friendly_ground = _build_friendly_ground(enriched, own_side, own_route)
    own_callsign = _own_callsign(ownship_group)

    return BriefingFacts(
        start_date_iso=_start_date_iso(raw.date),
        start_time=_start_time(raw.raw),
        side=side,
        flight=flight,
        task=task,
        mission_name=mission_name,
        weather=weather,
        departure_field_name=departure_field_name,
        bullseye_name=bullseye_name,
        nav_table=nav_table,
        loadout=loadout,
        radio_presets=radio_presets,
        friendly_flights=friendly_flights,
        friendly_ground=friendly_ground,
        own_callsign=own_callsign,
        ownship_unit_type=ownship_unit_type,
    )


def _start_date_iso(date: Mapping[str, int]) -> str | None:
    year, month, day = date.get("Year"), date.get("Month"), date.get("Day")
    if year is None or month is None or day is None:
        return None
    return f"{int(year):04d}-{int(month):02d}-{int(day):02d}"


def _start_time(raw_mission: Mapping[str, Any]) -> str | None:
    seconds = raw_mission.get("start_time")
    if not isinstance(seconds, (int, float)):
        return None
    total = int(seconds)
    hours, remainder = divmod(total, 3600)
    minutes, secs = divmod(remainder, 60)
    return f"{hours:02d}:{minutes:02d}:{secs:02d}"


def _finite_or_none(value: Any) -> float | None:
    """`float(value)`, or `None` if `value` isn't an `int`/`float` or
    doesn't parse to a finite number -- mirrors `miz/reader.py`'s own
    `_finite_float` for the same reason (root `CLAUDE.md`, "Sane values,
    always"): `weather` is raw `.miz`-file content crossing the same
    boundary, and this module's own "no guessed value" posture (module
    docstring) means a non-finite source value degrades to absent rather
    than propagating a NaN/Inf into a conversion."""
    if not isinstance(value, (int, float)):
        return None
    parsed = float(value)
    return parsed if math.isfinite(parsed) else None


def _build_weather(weather: Mapping[str, Any]) -> Weather | None:
    season = weather.get("season")
    clouds = weather.get("clouds")
    temperature_c = (
        _finite_or_none(season.get("temperature")) if isinstance(season, dict) else None
    )
    qnh_mmhg_f = _finite_or_none(weather.get("qnh"))
    cloud_base_m = (
        _finite_or_none(clouds.get("base")) if isinstance(clouds, dict) else None
    )
    turbulence_mps = _finite_or_none(weather.get("groundTurbulence"))
    if (
        temperature_c is None
        or qnh_mmhg_f is None
        or cloud_base_m is None
        or turbulence_mps is None
    ):
        return None

    wind_raw = weather.get("wind")
    wind: list[WindReading] = []
    if isinstance(wind_raw, dict):
        for level, altitude_m in _WIND_LEVEL_ALTITUDES_M.items():
            reading = wind_raw.get(level)
            if not isinstance(reading, dict):
                continue
            speed = _finite_or_none(reading.get("speed"))
            to_bearing = _finite_or_none(reading.get("dir"))
            if speed is None or to_bearing is None:
                continue
            wind.append(
                WindReading(
                    level=level,
                    altitude_m=altitude_m,
                    speed_mps=speed,
                    from_bearing_deg=(to_bearing + 180.0) % 360.0,
                )
            )

    return Weather(
        temperature_c=temperature_c,
        qnh_hpa=qnh_mmhg_f * _HPA_PER_MMHG,
        qnh_mmhg=qnh_mmhg_f,
        qnh_inhg=qnh_mmhg_f * _INHG_PER_MMHG,
        cloud_base_m=cloud_base_m,
        turbulence_mps=turbulence_mps * _TURBULENCE_MPS_PER_UNIT,
        wind=tuple(wind),
    )


def _place_name(world_ref: WorldRef) -> str | None:
    """Mirrors `synth.prompts._place_name`'s own resolution order (name
    match first, then `describe_position`'s nested nearest-settlement) --
    duplicated locally rather than imported since that function is
    private to `synth.prompts` and this module deliberately does not
    depend on `synth` (a model-facing stage) for a code-only fact."""
    if world_ref.name_matches:
        name = world_ref.name_matches[0].get("name")
        if isinstance(name, str) and name:
            return name
    position = world_ref.position
    nearest = position.get("nearest_settlement") if isinstance(position, dict) else None
    if isinstance(nearest, dict):
        name = nearest.get("name")
        if isinstance(name, str) and name:
            return name
    return None


def _named_within(entry: Any, name_key: str, radius_m: float) -> str | None:
    """`entry`'s own `name_key` when `entry` is a dict carrying both that
    key (a non-empty string) and a finite `distance_m` within `radius_m`
    -- the one shared shape `_route_point_name` below checks three times
    (`nearest_settlement`/`nearest_airfield`/`nearest_runway`, each a
    `describe_position` sub-object with a differently-named name field)."""
    if not isinstance(entry, dict):
        return None
    name = entry.get(name_key)
    distance_m = entry.get("distance_m")
    if not isinstance(name, str) or not name:
        return None
    if not isinstance(distance_m, (int, float)) or not math.isfinite(distance_m):
        return None
    return name if distance_m <= radius_m else None


def _route_point_name(world_ref: WorldRef) -> str | None:
    """The name to append to a route point's own `WP<N>` label (user,
    2026-12-08, `docs/acceptance/2026-12-08-brief-route-loadout-
    feedback.md`): "always WP<N>; append apt/settlement name if
    waypoint is inside it or within a few hundred metres"
    (`_WAYPOINT_LABEL_RADIUS_M`). A distinct rule from `_place_name`
    (used for the departure field, bullseye, and other flights'
    waypoints, which has no distance threshold) -- scoped to this one
    field, not a drop-in replacement for it.

    Checked against `describe_position`'s own fields
    (`world-model/src/query/describe.py`): `inside_settlement` (distance
    already zero when present, so it always qualifies), `nearest_
    settlement`, `nearest_airfield`, and `nearest_runway` (whose own name
    field is `airfield_name`, not `name`). **An airfield/runway match
    wins over a settlement match when both qualify** (user's own
    "accepted" example: WP0/WP5 sit 242 m from Kobuleti's own airfield
    and 2.7 km from the nearest *named* settlement -- the airfield name
    is the one printed)."""
    position = world_ref.position
    if not isinstance(position, dict):
        return None
    airfield = _named_within(
        position.get("nearest_airfield"), "name", _WAYPOINT_LABEL_RADIUS_M
    )
    if airfield is not None:
        return airfield
    runway = _named_within(
        position.get("nearest_runway"), "airfield_name", _WAYPOINT_LABEL_RADIUS_M
    )
    if runway is not None:
        return runway
    inside = _named_within(
        position.get("inside_settlement"), "name", _WAYPOINT_LABEL_RADIUS_M
    )
    if inside is not None:
        return inside
    return _named_within(
        position.get("nearest_settlement"), "name", _WAYPOINT_LABEL_RADIUS_M
    )


def _departure_field_name(ownship_group: EnrichedGroup | None) -> str | None:
    if ownship_group is None or not ownship_group.route:
        return None
    return _place_name(ownship_group.route[0].world_ref)


def _bullseye_name(
    raw: RawMission, own_side: str | None, world_client: WorldModelClient
) -> str | None:
    if own_side is None:
        return None
    coalition = _coalition_for_side(raw, own_side)
    if coalition is None or coalition.bullseye is None:
        return None
    x, y = coalition.bullseye
    world_ref = WorldRef(
        position=world_client.get_describe_position(x, y), name_matches=()
    )
    return _place_name(world_ref)


def _mission_name(raw: RawMission) -> str | None:
    """The page's title (2026-12-08 brief-page feedback, item 1): the
    mission's own `sortie` field, already DictKey-resolved
    (`RawMission.briefing.sortie`), or `raw.theatre` when `sortie` is
    absent or empty -- never the mission's storage key hash, which this
    function has no access to and which carries no relation to the
    mission's own content."""
    sortie = raw.briefing.sortie
    if isinstance(sortie, str) and sortie:
        return sortie
    return raw.theatre or None


def _coalition_for_side(raw: RawMission, side: str) -> Coalition | None:
    for coalition in raw.coalitions:
        if coalition.side == side:
            return coalition
    return None


def leg_bearing_distance_m(
    start_x: float, start_y: float, end_x: float, end_y: float
) -> tuple[float, float]:
    """`(true_bearing_deg, distance_m)` for the leg `(start_x, start_y)`
    -> `(end_x, end_y)` -- the planar `atan2`/`hypot` math every nav leg
    in this pipeline uses (DCS coordinates are already a flat projection,
    no geodesy needed). Factored out of `_build_nav_table` (`plans/
    mi-brief-nav-edit/plan.md`, Implementation Plan step 2) so the pilot
    page's edit-mode recompute endpoint (`service.nav_edit.
    recompute_nav_table`) calls this exact function too, rather than a
    second, independently-maintained copy of the formula -- "lookup-only,
    nothing drifts" only holds if both callers share one implementation."""
    dx = end_x - start_x
    dy = end_y - start_y
    return math.degrees(math.atan2(dy, dx)) % 360.0, math.hypot(dx, dy)


def _build_nav_table(
    ownship_group: EnrichedGroup | None, theatre: str | None
) -> tuple[NavLeg, ...]:
    if ownship_group is None or not ownship_group.route:
        return ()
    points = ownship_group.route
    legs: list[NavLeg] = []
    for index in range(len(points) - 1):
        start = points[index].point
        end = points[index + 1].point
        true_bearing_deg, distance_m = leg_bearing_distance_m(
            start.x, start.y, end.x, end.y
        )
        legs.append(
            NavLeg(
                from_index=index,
                to_index=index + 1,
                true_bearing_deg=true_bearing_deg,
                distance_m=distance_m,
                from_place_name=_route_point_name(points[index].world_ref),
                to_place_name=_route_point_name(points[index + 1].world_ref),
                # MGRS converted in-process (`coords`), not read off the
                # world-model's `describe_position` answer (user, 2026-12-11).
                to_mgrs=position_to_mgrs(theatre, end.x, end.y),
                from_mgrs=position_to_mgrs(theatre, start.x, start.y),
            )
        )
    return tuple(legs)


def _player_unit(group: Group) -> Unit | None:
    for unit in group.units:
        if unit.skill in _PLAYER_SKILLS:
            return unit
    return None


def _build_loadout(ownship_group: EnrichedGroup | None) -> Loadout | None:
    if ownship_group is None:
        return None
    unit = _player_unit(ownship_group.group)
    if unit is None:
        return None
    payload = unit.raw.get("payload")
    if not isinstance(payload, dict):
        return None
    fuel = payload.get("fuel")
    pylons_raw = payload.get("pylons")
    # The pylon table's key is the station number (`pylons = {[1] = {CLSID
    # = ...}, ...}` in a real Syria `.miz`, 2026-12-07); an explicit `num`
    # field wins where an exporter writes one.
    loaded = [
        (key, pylon)
        for key, pylon in (
            sorted(pylons_raw.items(), key=lambda item: str(item[0]).zfill(8))
            if isinstance(pylons_raw, dict)
            else ()
        )
        if isinstance(pylon, dict) and "CLSID" in pylon
    ]
    return Loadout(
        fuel_kg=float(fuel) if isinstance(fuel, (int, float)) else None,
        pylons=tuple(str(pylon["CLSID"]) for _, pylon in loaded),
        stations=tuple(
            _station(pylon["num"]) if "num" in pylon else _station(key)
            for key, pylon in loaded
        ),
    )


def _station(value: object) -> int | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    if not math.isfinite(value) or value != int(value):
        return None
    return int(value)


def _build_radio_presets(
    ownship_group: EnrichedGroup | None,
) -> Mapping[str, Any] | None:
    if ownship_group is None:
        return None
    unit = _player_unit(ownship_group.group)
    if unit is None:
        return None
    radio = unit.raw.get("Radio")
    return radio if isinstance(radio, dict) else None


def _callsign_display(callsign: int | Mapping[str, Any] | None) -> str | None:
    """Resolves `Unit.callsign`'s two real shapes (see that field's
    docstring): the mapping's `name` key when present, else the bare
    integer itself. `None` when the unit has no callsign at all, or a
    mapping without a usable `name` key."""
    if isinstance(callsign, int):
        return str(callsign)
    if isinstance(callsign, Mapping):
        name = callsign.get("name")
        if isinstance(name, str) and name:
            return name
        return None
    return None


def _own_callsign(ownship_group: EnrichedGroup | None) -> str | None:
    if ownship_group is None:
        return None
    unit = _player_unit(ownship_group.group)
    if unit is None:
        return None
    return _callsign_display(unit.callsign)


def _parse_waypoint_tasks(point: RoutePoint) -> tuple[WaypointTask, ...]:
    """Reads `point.raw["task"]["params"]["tasks"]` (real shape
    confirmed, `mission-interpreter/research/
    2026-12-08-pilot-brief-real-bytes.md`) -- `WrappedAction` entries
    (editor-option toggles, never a real order) are skipped. Mirrors
    `miz/reader.py`'s own `_as_ordered_list` for the integer-keyed
    `tasks` table, duplicated rather than imported since that helper is
    private to `miz.reader` and this is the one other place needing it."""
    task_node = point.raw.get("task")
    if not isinstance(task_node, dict):
        return ()
    params = task_node.get("params")
    tasks_node = params.get("tasks") if isinstance(params, dict) else None
    if not isinstance(tasks_node, dict):
        return ()
    tasks: list[WaypointTask] = []
    for key in sorted(tasks_node.keys()):
        entry = tasks_node[key]
        if not isinstance(entry, dict):
            continue
        task_id = entry.get("id")
        if not isinstance(task_id, str) or task_id == "WrappedAction":
            continue
        entry_params = entry.get("params")
        group_id_raw = (
            entry_params.get("groupId") if isinstance(entry_params, dict) else None
        )
        group_id = (
            group_id_raw
            if isinstance(group_id_raw, int) and not isinstance(group_id_raw, bool)
            else None
        )
        tasks.append(WaypointTask(id=task_id, group_id=group_id))
    return tuple(tasks)


def _build_waypoints(
    route: tuple[EnrichedRoutePoint, ...] | None,
) -> tuple[FriendlyWaypoint, ...]:
    if not route:
        return ()
    return tuple(
        FriendlyWaypoint(
            index=index,
            place_name=_place_name(point.world_ref),
            altitude_m=point.point.alt,
            speed_mps=point.point.speed,
            eta_s=point.point.eta,
            action=point.point.action,
            x=point.point.x,
            y=point.point.y,
            tasks=_parse_waypoint_tasks(point.point),
        )
        for index, point in enumerate(route)
    )


#: Folds a followed-by group into the group it follows (plan Stage 4) --
#: deliberately narrower than `filter.relevance._ORDER_TASK_IDS`
#: (`Follow`/`Escort`), since only an explicit `Follow` on a *known
#: own-side* group is a "this is really the same flight" signal; an
#: `Escort` order relates two genuinely separate flights, not one
#: flight's own second aircraft (the plan's own worked example, 21+252,
#: is `Follow`).
_FOLLOW_TASK_ID = "Follow"

#: An own-side flight's attack-task ids this module resolves a target
#: name for (Stage 4) -- real-bytes-confirmed `AttackGroup` (the CSAR
#: Su-25 pair); `EngageTargets` is the plan's own second named id,
#: narrower than `filter.relevance._ATTACK_TASK_IDS` (which exists for a
#: different purpose -- "is this flight operating nearby," not "name its
#: target").
_TARGET_TASK_IDS: tuple[str, ...] = ("AttackGroup", "EngageTargets")

#: `plans/mi-brief-prose/plan.md` Stage 4, E10 -- own-side ground/naval
#: groups a "Friendly ground" line is built for.
_GROUND_CATEGORIES: frozenset[str] = frozenset({"vehicle", "ship"})

#: Own-side categories that can fly a route and carry an order -- a
#: "friendly flight" line is built only for these. Of `miz.reader.
#: _UNIT_CATEGORIES`'s other three values, `"static"` is scenery, never a
#: flight (performance review, `plans/mi-brief-prose/performance.md`: 451
#: of 459 own-side candidates on the real CSAR mission were static), and
#: `"vehicle"`/`"ship"` are already covered by `_GROUND_CATEGORIES`.
_FLIGHT_CATEGORIES: frozenset[str] = frozenset({"helicopter", "plane"})


def _target_group_id(waypoints: tuple[FriendlyWaypoint, ...]) -> int | None:
    for waypoint in waypoints:
        for task in waypoint.tasks:
            if task.id in _TARGET_TASK_IDS and task.group_id is not None:
                return task.group_id
    return None


def _target_place_name(
    raw: RawMission,
    world_client: WorldModelClient,
    waypoints: tuple[FriendlyWaypoint, ...],
) -> str | None:
    """The attack-task target's place name, resolved only when the
    target group's `category == "static"` (a fixed site) -- `None` for
    a mobile target (`miz.tree.find_group_by_id`'s own docstring: no
    omniscience beyond that one field) or a flight with no attack task."""
    target_group_id = _target_group_id(waypoints)
    if target_group_id is None:
        return None
    target = find_group_by_id(raw, target_group_id)
    if target is None or target.category != "static" or not target.units:
        return None
    unit = target.units[0]
    world_ref = WorldRef(
        position=world_client.get_describe_position(unit.x, unit.y), name_matches=()
    )
    return _place_name(world_ref)


def _follow_leads(
    members: Sequence[tuple[Group, tuple[FriendlyWaypoint, ...]]],
) -> dict[int, int]:
    """`{group_id: root_lead_group_id}` for every group in `members` --
    a group that follows no known-own-side group (or follows one not in
    `members`) is its own root. One hop is resolved past any cycle
    (guarded, never an infinite loop) -- the plan's own worked case (21
    follows 252... actually 252 follows 21) is a single hop; nothing in
    either sample mission chains deeper."""
    group_ids = {group.group_id for group, _ in members}
    follow_target: dict[int, int] = {}
    for group, waypoints in members:
        for waypoint in waypoints:
            matched = False
            for task in waypoint.tasks:
                if (
                    task.id == _FOLLOW_TASK_ID
                    and task.group_id in group_ids
                    and task.group_id != group.group_id
                ):
                    follow_target[group.group_id] = task.group_id
                    matched = True
                    break
            if matched:
                break

    roots: dict[int, int] = {}
    for group_id in group_ids:
        seen = {group_id}
        current = group_id
        while current in follow_target and follow_target[current] not in seen:
            seen.add(follow_target[current])
            current = follow_target[current]
        roots[group_id] = current
    return roots


def _build_friendly_flights(
    raw: RawMission,
    enriched: EnrichedMission,
    own_side: str | None,
    own_group_id: int | None,
    own_route: tuple[FriendlyWaypoint, ...],
    world_client: WorldModelClient,
) -> tuple[tuple[FriendlyFlight, ...], int]:
    """Returns `(flights, own_wingman_units)` -- `own_wingman_units` is
    the unit count of every own-side flight directly linked to
    *ownship's own group* by a `Follow`/`Escort` order, either direction
    (`filter.relevance.named_in_order`, 2026-12-08 brief-page feedback,
    item 3: "the Flight line counts the whole flight ... and that lead
    group leaves the Allied operations table"). Such a flight is not an
    ally -- it is folded into the Flight line by the caller and never
    appears in `flights` or in the ordinary Follow-fold clustering below
    (which is for two *other* own-side groups folding into each other,
    e.g. the predecessor plan's 21+252 worked example)."""
    if own_side is None:
        return (), 0

    members: list[tuple[Group, tuple[FriendlyWaypoint, ...]]] = []
    own_wingman_units = 0
    for coalition in enriched.coalitions:
        if coalition.side != own_side:
            continue
        for country in coalition.countries:
            for group in country.groups:
                if own_group_id is not None and group.group.group_id == own_group_id:
                    continue
                if not group.group.units:
                    continue
                if group.group.category not in _FLIGHT_CATEGORIES:
                    continue
                waypoints = _build_waypoints(group.route)
                if own_group_id is not None and named_in_order(
                    waypoints, own_route, own_group_id, group.group.group_id
                ):
                    own_wingman_units += len(group.group.units)
                    continue
                members.append((group.group, waypoints))

    roots = _follow_leads(members)
    by_id: dict[int, tuple[Group, tuple[FriendlyWaypoint, ...]]] = {
        group.group_id: (group, waypoints) for group, waypoints in members
    }
    clusters: dict[int, list[int]] = {}
    for group_id, root in roots.items():
        clusters.setdefault(root, []).append(group_id)

    flights: list[FriendlyFlight] = []
    for lead_id, member_ids in clusters.items():
        if lead_id not in by_id:
            continue
        lead_group, lead_waypoints = by_id[lead_id]
        ordered_ids = [lead_id] + sorted(gid for gid in member_ids if gid != lead_id)
        count = sum(len(by_id[gid][0].units) for gid in ordered_ids)
        callsigns = [
            _callsign_display(by_id[gid][0].units[0].callsign) for gid in ordered_ids
        ]
        callsign = ", ".join(c for c in callsigns if c) or None
        first_unit = lead_group.units[0]
        relevant = (
            is_relevant_flight(lead_waypoints, own_route, None, own_group_id, lead_id)
            if own_group_id is not None
            else False
        )
        flights.append(
            FriendlyFlight(
                callsign=callsign,
                aircraft_type=first_unit.type,
                count=count,
                frequency_mhz=lead_group.frequency,
                modulation=lead_group.modulation,
                waypoints=lead_waypoints,
                group_id=lead_id,
                relevant=relevant,
                mission_label=lead_group.task or None,
                target_place_name=_target_place_name(raw, world_client, lead_waypoints),
            )
        )
    return tuple(flights), own_wingman_units


def _nearest_own_waypoint_index(
    x: float, y: float, own_route: tuple[FriendlyWaypoint, ...]
) -> int | None:
    if not (math.isfinite(x) and math.isfinite(y)) or not own_route:
        return None
    best_index: int | None = None
    best_distance = math.inf
    for waypoint in own_route:
        if not (math.isfinite(waypoint.x) and math.isfinite(waypoint.y)):
            continue
        distance = math.hypot(waypoint.x - x, waypoint.y - y)
        if distance < best_distance:
            best_distance = distance
            best_index = waypoint.index
    return best_index


def _build_friendly_ground(
    enriched: EnrichedMission,
    own_side: str | None,
    own_route: tuple[FriendlyWaypoint, ...],
) -> tuple[FriendlyGround, ...]:
    if own_side is None:
        return ()
    grounds: list[FriendlyGround] = []
    for coalition in enriched.coalitions:
        if coalition.side != own_side:
            continue
        for country in coalition.countries:
            for group in country.groups:
                raw_group = group.group
                if raw_group.category not in _GROUND_CATEGORIES or not raw_group.units:
                    continue
                unit = raw_group.units[0]
                mgrs = position_to_mgrs(enriched.theatre, unit.x, unit.y)
                grounds.append(
                    FriendlyGround(
                        name=raw_group.name,
                        unit_type=unit.type,
                        nearest_waypoint_index=_nearest_own_waypoint_index(
                            unit.x, unit.y, own_route
                        ),
                        x=unit.x,
                        y=unit.y,
                        mgrs=mgrs,
                        relevant=is_point_relevant_to_route(unit.x, unit.y, own_route),
                        unit_types=tuple(u.type for u in raw_group.units),
                        callsign=next(
                            (
                                display
                                for u in raw_group.units
                                if (display := _callsign_display(u.callsign))
                                is not None
                            ),
                            None,
                        ),
                    )
                )
    return tuple(grounds)
