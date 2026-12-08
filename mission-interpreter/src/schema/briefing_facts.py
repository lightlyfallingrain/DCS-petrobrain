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
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from filter.relevance import is_relevant_flight
from miz.tree import Coalition, Group, RawMission, RoutePoint, Unit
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
    field_name`/`friendly_flights` waypoints already rely on."""

    from_index: int
    to_index: int
    true_bearing_deg: float
    distance_m: float
    from_place_name: str | None = None
    to_place_name: str | None = None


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
    own route) and by a later Follow-grouping stage."""

    callsign: str | None
    aircraft_type: str
    count: int
    frequency_mhz: float | None
    modulation: int | None
    waypoints: tuple[FriendlyWaypoint, ...]
    group_id: int
    relevant: bool


@dataclass(frozen=True, slots=True)
class BriefingFacts:
    """The pilot's printed-brief facts -- all `FACT`, all code, no model
    call. See module docstring."""

    start_date_iso: str | None
    start_time: str | None
    side: str | None
    flight: str | None
    task: str | None
    weather: Weather | None
    departure_field_name: str | None
    bullseye_name: str | None
    nav_table: tuple[NavLeg, ...]
    loadout: Loadout | None
    radio_presets: Mapping[str, Any] | None
    friendly_flights: tuple[FriendlyFlight, ...]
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
    flight = (
        f"{ownship_unit_type} x{len(ownship_group.group.units)}"
        if ownship_group is not None and ownship_unit_type is not None
        else None
    )
    task = ownship_group.group.task if ownship_group is not None else None
    departure_field_name = _departure_field_name(ownship_group)
    bullseye_name = _bullseye_name(raw, own_side, world_client)
    nav_table = _build_nav_table(ownship_group)
    loadout = _build_loadout(ownship_group)
    radio_presets = _build_radio_presets(ownship_group)
    friendly_flights = _build_friendly_flights(enriched, own_side, ownship_group)
    own_callsign = _own_callsign(ownship_group)

    return BriefingFacts(
        start_date_iso=_start_date_iso(raw.date),
        start_time=_start_time(raw.raw),
        side=side,
        flight=flight,
        task=task,
        weather=weather,
        departure_field_name=departure_field_name,
        bullseye_name=bullseye_name,
        nav_table=nav_table,
        loadout=loadout,
        radio_presets=radio_presets,
        friendly_flights=friendly_flights,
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


def _coalition_for_side(raw: RawMission, side: str) -> Coalition | None:
    for coalition in raw.coalitions:
        if coalition.side == side:
            return coalition
    return None


def _build_nav_table(ownship_group: EnrichedGroup | None) -> tuple[NavLeg, ...]:
    if ownship_group is None or not ownship_group.route:
        return ()
    points = ownship_group.route
    legs: list[NavLeg] = []
    for index in range(len(points) - 1):
        start = points[index].point
        end = points[index + 1].point
        dx = end.x - start.x
        dy = end.y - start.y
        legs.append(
            NavLeg(
                from_index=index,
                to_index=index + 1,
                true_bearing_deg=math.degrees(math.atan2(dy, dx)) % 360.0,
                distance_m=math.hypot(dx, dy),
                from_place_name=_place_name(points[index].world_ref),
                to_place_name=_place_name(points[index + 1].world_ref),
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


def _build_friendly_flights(
    enriched: EnrichedMission,
    own_side: str | None,
    ownship_group: EnrichedGroup | None,
) -> tuple[FriendlyFlight, ...]:
    if own_side is None:
        return ()
    own_route = _build_waypoints(
        ownship_group.route if ownship_group is not None else None
    )
    own_group_id = ownship_group.group.group_id if ownship_group is not None else None
    flights: list[FriendlyFlight] = []
    for coalition in enriched.coalitions:
        if coalition.side != own_side:
            continue
        for country in coalition.countries:
            for group in country.groups:
                if ownship_group is not None and group.group is ownship_group.group:
                    continue
                first_unit = group.group.units[0] if group.group.units else None
                if first_unit is None:
                    continue
                waypoints = _build_waypoints(group.route)
                flight_group_id = group.group.group_id
                relevant = (
                    is_relevant_flight(
                        waypoints, own_route, None, own_group_id, flight_group_id
                    )
                    if own_group_id is not None
                    else False
                )
                flights.append(
                    FriendlyFlight(
                        callsign=_callsign_display(first_unit.callsign),
                        aircraft_type=first_unit.type,
                        count=len(group.group.units),
                        frequency_mhz=group.group.frequency,
                        modulation=group.group.modulation,
                        waypoints=waypoints,
                        group_id=flight_group_id,
                        relevant=relevant,
                    )
                )
    return tuple(flights)
