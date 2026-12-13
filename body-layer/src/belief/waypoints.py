"""Video game add-on context: Petrobrain is a hobby add-on for the DCS World
flight-simulation video game; nothing here touches real hardware.

`plans/waypoints/plan.md` Stage 1 -- the mission waypoints at the waypoint
stage of operations. Nothing calls this module yet; it is the record, the
thread-safe list, and the two ways in (mission-interpreter's JSON batch over
HTTP, and the `.miz` route body-layer already loads via
`belief.mission_phase`).

**One list, written by the HTTP thread and read by the poll thread**, so
every access takes a lock and every value is immutable -- a reader never
holds a half-replaced list, and `WaypointList.snapshot` hands out the
generation its tuple belongs to. `set_ground_height` is the one write that
does not bump the generation: it fills in a height that belongs to the same
waypoint set (DCS's own terrain answer arrives after the batch), so a reader
that already snapshotted is not invalidated by it.

Waypoint numbers start at **0** (WP0 is the mission start location), matching
`belief.mission_phase.CompactRoutePoint.index`'s own numbering rather than
DCS's 1-based route numbering.

`ground_y` is never read from the wire: a batch carries mission-interpreter's
planned route, and the ground under each point is DCS's answer at the live
mission, not the plan's. It is `None` until `set_ground_height` receives it.
"""

from __future__ import annotations

import math
import threading
from collections.abc import Sequence
from dataclasses import dataclass, replace
from typing import Any, Final

from belief.mission_phase import CompactRoutePoint

#: A mission's route is a handful of waypoints in every real DCS mission; a
#: batch past this is a broken request, not a long route.
MAX_WAYPOINTS: Final[int] = 100

#: Labels, times, notes and action names are short strings; a longer one is
#: cut rather than rejected, since it still identifies the waypoint.
MAX_TEXT_LEN: Final[int] = 200

#: DCS maps are at most ~500 km across in any direction from the origin, so
#: a coordinate past 2 000 km is a broken value, not a position ("sane
#: values, always").
MAX_ABS_COORD_M: Final[float] = 2_000_000.0

#: Plausible DCS ground height, metres above sea level -- the same range
#: `mission_memory.marks.MARK_ELEVATION_MIN_M`/`MAX_M` accepts (the Dead Sea
#: shore is ~-430 m, no DCS theatre's terrain reaches 9 km).
GROUND_Y_MIN_M: Final[float] = -500.0
GROUND_Y_MAX_M: Final[float] = 9_000.0

#: The altitude references a waypoint may carry. Each point in a DCS route
#: is either barometric or radar-relative; anything else is a broken value.
ALTITUDE_REFS: Final[tuple[str, ...]] = ("BARO", "RADIO")


@dataclass(frozen=True, slots=True)
class Waypoint:
    """One mission waypoint, as belief holds it.

    `x`/`z` are DCS-native planar coordinates (`x` = northing, `z` = easting
    per `world-model/research/2026-09-02-m1-coordinate-transform.md`), the
    same convention `belief.mission_phase.CompactRoutePoint` and every other
    body-layer position already use -- its own `y` field is this `z`.

    `ground_y` is DCS's own height under the point, filled in live by
    `WaypointList.set_ground_height`; the wire never carries it. `tot` is
    mission-interpreter's time-on-target string, passed through rather than
    parsed here.
    """

    index: int
    x: float
    z: float
    label: str | None
    ground_y: float | None = None
    altitude_m: float | None = None
    altitude_ref: str | None = None
    speed_mps: float | None = None
    tot: str | None = None
    notes: str | None = None
    action: str | None = None


def parse_waypoint_batch(raw: object) -> tuple[Waypoint, ...]:
    """Parse mission-interpreter's JSON batch (`POST`ed decoded, not text)
    into waypoints. Raises `ValueError` naming the offending item's number;
    `index` is the array position, so a batch is always re-indexed 0..n-1.
    An empty list is a valid batch (a mission with no route)."""
    if not isinstance(raw, list):
        raise ValueError(  # noqa: TRY004 -- plan: one error type for the HTTP layer
            f"waypoint batch must be a list, got {type(raw).__name__}"
        )
    if len(raw) > MAX_WAYPOINTS:
        raise ValueError(f"waypoint batch has {len(raw)} items, max {MAX_WAYPOINTS}")
    return tuple(_parse_waypoint(item, index) for index, item in enumerate(raw))


def waypoints_from_route(route: Sequence[CompactRoutePoint]) -> tuple[Waypoint, ...]:
    """Convert the `.miz` route body-layer already loads (`belief.
    mission_phase`) into waypoints. Only the position and the place name
    survive from `CompactRoutePoint` -- it carries no altitude, speed, tot
    or action, and its `y` is DCS `z`."""
    return tuple(
        Waypoint(
            index=index,
            x=point.x,
            z=point.y,
            label=point.place_name,
        )
        for index, point in enumerate(route)
    )


def _parse_waypoint(item: object, index: int) -> Waypoint:
    if not isinstance(item, dict):
        raise ValueError(  # noqa: TRY004 -- plan: one error type for the HTTP layer
            f"waypoint {index}: expected an object, got {type(item).__name__}"
        )
    return Waypoint(
        index=index,
        x=_coordinate(item, "x", index),
        z=_coordinate(item, "z", index),
        label=_optional_text(item, "label", index),
        ground_y=None,
        altitude_m=_optional_number(item, "altitude_m", index),
        altitude_ref=_altitude_ref(item, index),
        speed_mps=_optional_number(item, "speed_mps", index),
        tot=_optional_text(item, "tot", index),
        notes=_optional_text(item, "notes", index),
        action=_optional_text(item, "action", index),
    )


def _coordinate(item: dict[str, Any], field: str, index: int) -> float:
    value = item.get(field)
    number = _number(value, field, index)
    if abs(number) > MAX_ABS_COORD_M:
        raise ValueError(
            f"waypoint {index}: {field} {number} is outside +/-{MAX_ABS_COORD_M} m"
        )
    return number


def _optional_number(item: dict[str, Any], field: str, index: int) -> float | None:
    value = item.get(field)
    if value is None:
        return None
    return _number(value, field, index)


def _number(value: object, field: str, index: int) -> float:
    # `bool` is an `int` subclass, so it has to be excluded before the
    # `int`/`float` check -- a JSON `true` never means a coordinate.
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(  # noqa: TRY004 -- plan: one error type for the HTTP layer
            f"waypoint {index}: {field} must be a number, got {value!r}"
        )
    number = float(value)
    if not math.isfinite(number):
        raise ValueError(f"waypoint {index}: {field} is not finite ({number!r})")
    return number


def _altitude_ref(item: dict[str, Any], index: int) -> str | None:
    value = item.get("altitude_ref")
    if value is None:
        return None
    if not isinstance(value, str) or value not in ALTITUDE_REFS:
        raise ValueError(
            f"waypoint {index}: altitude_ref must be one of {ALTITUDE_REFS}, "
            f"got {value!r}"
        )
    return value


def _optional_text(item: dict[str, Any], field: str, index: int) -> str | None:
    value = item.get(field)
    if value is None:
        return None
    if not isinstance(value, str):
        raise ValueError(  # noqa: TRY004 -- plan: one error type for the HTTP layer
            f"waypoint {index}: {field} must be a string, got {type(value).__name__}"
        )
    return value[:MAX_TEXT_LEN]


class WaypointList:
    """The mission's waypoints, replaced wholesale per mission reading and
    read every poll -- the one piece of state both threads touch, hence one
    lock around every method and an immutable tuple as the only stored
    shape."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._points: tuple[Waypoint, ...] = ()
        self._generation = 0

    def clear(self) -> int:
        """Drop every waypoint (a mission end or a failed reading). Returns
        the new generation."""
        with self._lock:
            self._points = ()
            self._generation += 1
            return self._generation

    def set_all(self, points: Sequence[Waypoint]) -> int:
        """Replace the whole list, re-indexing by position. `ground_y` is
        cleared too: the heights belonged to the previous set, and the DCS
        terrain answers for the new one arrive separately. Returns the new
        generation."""
        with self._lock:
            self._points = tuple(
                replace(point, index=index, ground_y=None)
                for index, point in enumerate(points)
            )
            self._generation += 1
            return self._generation

    def snapshot(self) -> tuple[int, tuple[Waypoint, ...]]:
        """The current generation and the points it names, together under
        one lock -- so a later `set_ground_height` can be checked against
        exactly the set it was computed for."""
        with self._lock:
            return self._generation, self._points

    def get(self, index: int) -> Waypoint | None:
        """One waypoint by number, or `None` for a negative or out-of-range
        index."""
        with self._lock:
            if 0 <= index < len(self._points):
                return self._points[index]
            return None

    def count(self) -> int:
        with self._lock:
            return len(self._points)

    def set_ground_height(self, generation: int, index: int, ground_y: float) -> bool:
        """Fill in DCS's ground height for one waypoint. `False` (and no
        change) when `generation` is stale, `index` is not present, or
        `ground_y` is not a plausible finite height. Does not bump the
        generation -- the waypoint set is the same one."""
        with self._lock:
            if generation != self._generation:
                return False
            if not 0 <= index < len(self._points):
                return False
            if not math.isfinite(ground_y) or not (
                GROUND_Y_MIN_M <= ground_y <= GROUND_Y_MAX_M
            ):
                return False
            point = self._points[index]
            self._points = (
                self._points[:index]
                + (replace(point, ground_y=ground_y),)
                + self._points[index + 1 :]
            )
            return True
