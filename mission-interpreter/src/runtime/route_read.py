"""Model-free route read: parse a `.miz` -> `filter_crew_available` ->
resolve the ownship group (`schema.build.find_ownship`, the exact same
resolver `schema.build._build_ownship` uses -- not a second one) -> the
resolved group's route as compact points (`place_name` always `None`,
since nothing here calls the world model), start kind and ownship radio presets.

No model, no world-model call, no HTTP -- a pure library function over a
path, seconds not minutes (the MI service's synchronous
`PUT /missions/{key}` handler calls it). "Video game add-on"
context: this reads a DCS World mission file for the simulated Mi-24P
crew; nothing here touches real hardware.
"""

from __future__ import annotations

import logging
import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

from filter.crew_available import CrewAvailableMission, filter_crew_available
from miz.radio_presets import PresetFrequenciesHz, mi24_preset_frequencies_hz
from miz.reader import MizParseError, read_miz
from miz.tree import Group
from runtime.compact import CompactRoutePoint
from schema.build import find_ownship, find_ownship_side

logger = logging.getLogger(__name__)

StartKind = Literal["cold", "hot", "air"]

#: Real-bytes-confirmed cold-spawn point types (engines off, on the
#: ground). See `mission-interpreter/research/
#: 2026-09-12-miz-validation-against-real-sample.md`.
_COLD_TYPES = frozenset({"TakeOffParking", "TakeOffGround"})

#: pydcs-documented hot-spawn point types (engines running, on the ground
#: or runway) -- not real-bytes-confirmed against a sample.
_HOT_TYPES = frozenset({"TakeOffParkingHot", "TakeOffGroundHot", "TakeOff"})

#: The one other real-bytes-confirmed first-point type -- an air start.
#: Anything else is *also* treated as an air start (never cold), but is
#: logged, since it is a genuinely unrecognized value rather than this
#: known one (an unknown type is not cold: route only, logged).
_AIR_TYPE = "Turning Point"


@dataclass(frozen=True, slots=True)
class RouteRead:
    """The route read's result: the ownship group's route (empty if no
    ownship could be resolved, or it has no route at all) plus the start
    kind derived from its first point's `type` and authored Mi-24P presets."""

    route: tuple[CompactRoutePoint, ...]
    start_kind: StartKind
    radio_presets_hz: PresetFrequenciesHz = field(default_factory=dict)


def read_route(miz_path: str | Path) -> RouteRead:
    """Reads `miz_path` and returns its ownship route + start kind. Never
    raises on an unresolved ownship or a routeless group -- both degrade to
    an empty route and `start_kind="air"` (never cold), logged -- the
    same "no plausible-looking default" posture as every other parse
    failure in this pipeline.

    Raises `MizParseError` if any route point's `x`/`y` is non-finite
    (`.miz` is a third-party, community-authored boundary like any other
    parsed-from-outside-the-process float: a non-finite x/y fails the
    route read as `bad_mission_file`, never a plausible-looking point). The
    caller (`service/server.py`'s `PUT /missions/{key}` handler) already
    catches `MizParseError` via `BAD_MISSION_FILE_EXCEPTIONS` and responds
    the same way it does for a mission that fails to parse at all, so no
    plausible-looking value is ever stored or returned for that mission."""
    raw = read_miz(miz_path)
    own_side = find_ownship_side(raw)
    crew_available = filter_crew_available(raw, own_side)
    groups = _all_groups(crew_available)

    match, match_count = find_ownship(groups)
    if match is None:
        logger.warning(
            "route_read: found %d Player/Client-skill units, expected exactly 1 "
            "-- no route, start_kind=air",
            match_count,
        )
        return RouteRead(route=(), start_kind="air")

    presets = (
        mi24_preset_frequencies_hz(match.unit.raw.get("Radio"))
        if match.unit_type == "Mi-24P"
        else {}
    )
    if match.group.route is None:
        return RouteRead(route=(), start_kind="air", radio_presets_hz=presets)

    points = []
    for index, point in enumerate(match.group.route.points):
        if not (math.isfinite(point.x) and math.isfinite(point.y)):
            logger.warning(
                "route_read: non-finite route point coordinate at index %d "
                "(x=%r, y=%r) -- bad_mission_file, no route stored",
                index,
                point.x,
                point.y,
            )
            raise MizParseError(
                f"non-finite route point coordinate at index {index} "
                f"(x={point.x!r}, y={point.y!r})"
            )
        points.append(
            CompactRoutePoint(index=index, x=point.x, y=point.y, place_name=None)
        )
    first_type = match.group.route.points[0].type if match.group.route.points else ""
    return RouteRead(
        route=tuple(points),
        start_kind=_classify_start(first_type),
        radio_presets_hz=presets,
    )


def read_briefing_images(miz_path: str | Path) -> tuple[str, ...]:
    """The own side's briefing-image filenames -- re-parses `miz_path` independently of
    `read_route` (a second, cheap `read_miz` call at `PUT /missions/
    {key}` time only, never per `GET`; the result is stored once,
    `service.store.ReadingStore.save_images`). Reuses the exact same
    `find_ownship_side`/`filter_crew_available` resolution `read_route`
    already does, not a second ownship-resolution path. `()` when no
    ownship could be resolved or the side has no briefing images at
    all -- never a guess."""
    raw = read_miz(miz_path)
    own_side = find_ownship_side(raw)
    return filter_crew_available(raw, own_side).briefing_images


def _all_groups(mission: CrewAvailableMission) -> list[Group]:
    return [
        group
        for coalition in mission.coalitions
        for country in coalition.countries
        for group in country.groups
    ]


def _classify_start(point_type: str) -> StartKind:
    if point_type in _COLD_TYPES:
        return "cold"
    if point_type in _HOT_TYPES:
        return "hot"
    if point_type != _AIR_TYPE:
        logger.warning(
            "route_read: unrecognized first-point type %r; treating as not-cold (air)",
            point_type,
        )
    return "air"
