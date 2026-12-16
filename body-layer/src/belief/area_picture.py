"""The pilot's front and areas, as Petrovich holds them -- `plans/bl-b12-iff/
plan.md` Stages 4-5 (BL-B12). DCS World video game add-on; the areas are
simulated mission ground, nothing here touches real hardware.

**Briefing knowledge, not perception.** The pilot typed these on the brief
page before take-off (mission-interpreter's `service.areas`, wire shape
`schema.area_picture.picture_to_json`); Petrovich knows them the way a crew
knows its own briefing. Nothing here reads DCS truth.

A leaf module: parse (`parse_area_picture`, every coordinate
`math.isfinite`-checked -- a LAN peer's JSON) and pure geometry queries
(`area_at`, `border_distance_m`, `in_known_enemy`).

Rules, all the user's (`plans/bl-b12-iff/explore-notes.md` rounds 6-7):

- **An area beats the line** (round 6, 4).
- **A known enemy location beats an enemy area; any other overlap of
  different kinds is no area** (U15).
- **Past a frontline's ends there is no side** (*"past the ends, no
  activity is expected"*). `left`/`right` are relative to the line's own
  start-to-end direction; DCS `x` is north, `z` east.
- **Nothing given, nothing inferred**: an empty picture answers `None`
  everywhere.

The side-of-line test duplicates mission-interpreter's own
(`schema.area_picture._side_of`) on purpose: module independence, a dozen
lines each side, and the MI one only decides which side is friendly.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any, Literal

import tuning

AreaKind = Literal["friendly", "enemy", "known_enemy", "neutral"]
Side = Literal["friendly", "enemy", "neutral"]
_KINDS: frozenset[str] = frozenset({"friendly", "enemy", "known_enemy", "neutral"})

Point = tuple[float, float]

#: How near a border a contact must be for Petrovich to say whose area it
#: is in, in metres -- farther in, the pilot already knows from where he is
#: flying. User, 2026-12-16 (round 3, G): *"Say "enemy/friendly area" when
#: they are near to the borderline (say <= 2km, configurable)."*
IFF_AREA_BORDER_SPEAK_M: float = tuning.real(
    "belief.area_picture.IFF_AREA_BORDER_SPEAK_M",
    2000.0,
    lo=1000.0,
    hi=5000.0,
    status="judgement",
)

#: Wire bounds -- far above what the brief page's own caps can produce.
_MAX_SHAPES = 2000
_MAX_POINTS = 2000


@dataclass(frozen=True, slots=True)
class Frontline:
    points: tuple[Point, ...]
    #: `None`: the pilot did not say and the route could not tell; the
    #: line then gives no side to anything.
    friendly_side: Literal["left", "right"] | None


@dataclass(frozen=True, slots=True)
class Area:
    kind: AreaKind
    outline: tuple[Point, ...]


@dataclass(frozen=True, slots=True)
class AreaPicture:
    frontlines: tuple[Frontline, ...] = ()
    areas: tuple[Area, ...] = ()

    @property
    def empty(self) -> bool:
        return not self.frontlines and not self.areas


def _points(raw: Any, minimum: int) -> tuple[Point, ...]:
    if not isinstance(raw, list) or not minimum <= len(raw) <= _MAX_POINTS:
        raise ValueError(f"need {minimum}..{_MAX_POINTS} points")
    out: list[Point] = []
    for item in raw:
        if (
            not isinstance(item, list)
            or len(item) != 2
            or any(isinstance(v, bool) or not isinstance(v, (int, float)) for v in item)
        ):
            raise ValueError("a point must be two numbers")
        x, z = float(item[0]), float(item[1])
        if not (math.isfinite(x) and math.isfinite(z)):
            raise ValueError("a point is not finite")
        out.append((x, z))
    return tuple(out)


def parse_area_picture(raw: Any) -> AreaPicture:
    """The stored `edits.picture` -> `AreaPicture`. `None`/absent -> empty.
    Raises `ValueError` on anything malformed or non-finite: a broken
    picture is refused whole, never half-believed."""
    if raw is None:
        return AreaPicture()
    if not isinstance(raw, dict):
        raise ValueError("area picture must be a JSON object")  # noqa: TRY004
    fronts_raw = raw.get("frontlines", [])
    areas_raw = raw.get("areas", [])
    if not isinstance(fronts_raw, list) or not isinstance(areas_raw, list):
        raise ValueError("frontlines/areas must be lists")  # noqa: TRY004
    if len(fronts_raw) + len(areas_raw) > _MAX_SHAPES:
        raise ValueError(f"more than {_MAX_SHAPES} shapes")
    fronts: list[Frontline] = []
    for item in fronts_raw:
        if not isinstance(item, dict):
            raise ValueError("a frontline must be an object")  # noqa: TRY004
        side = item.get("friendly_side")
        if side not in (None, "left", "right"):
            raise ValueError(f"bad friendly_side {side!r}")
        fronts.append(
            Frontline(points=_points(item.get("points"), 2), friendly_side=side)
        )
    areas: list[Area] = []
    for item in areas_raw:
        if not isinstance(item, dict) or item.get("kind") not in _KINDS:
            raise ValueError("an area must be an object with a known kind")
        areas.append(Area(kind=item["kind"], outline=_points(item.get("outline"), 3)))
    return AreaPicture(frontlines=tuple(fronts), areas=tuple(areas))


# -- geometry ---------------------------------------------------------------


def _inside(x: float, z: float, outline: Sequence[Point]) -> bool:
    """Even-odd ray cast."""
    inside = False
    n = len(outline)
    for i in range(n):
        (ax, az), (bx, bz) = outline[i], outline[(i + 1) % n]
        if (az > z) != (bz > z):
            cross_x = ax + (z - az) * (bx - ax) / (bz - az)
            if x < cross_x:
                inside = not inside
    return inside


def _segment_distance(x: float, z: float, a: Point, b: Point) -> tuple[float, float]:
    """`(distance, t)` from `(x, z)` to segment `a`-`b`, `t` in [0, 1]."""
    (ax, az), (bx, bz) = a, b
    dx, dz = bx - ax, bz - az
    length2 = dx * dx + dz * dz
    t = 0.0 if length2 == 0 else ((x - ax) * dx + (z - az) * dz) / length2
    t = min(max(t, 0.0), 1.0)
    return math.hypot(x - (ax + t * dx), z - (az + t * dz)), t


def _line_side(
    line: Sequence[Point], x: float, z: float
) -> Literal["left", "right"] | None:
    best: tuple[float, int, float] | None = None
    for i in range(len(line) - 1):
        dist, t = _segment_distance(x, z, line[i], line[i + 1])
        if best is None or dist < best[0]:
            best = (dist, i, t)
    if best is None:
        return None
    _, i, t = best
    if (i == 0 and t <= 0.0) or (i == len(line) - 2 and t >= 1.0):
        return None
    (ax, az), (bx, bz) = line[i], line[i + 1]
    cross = (bz - az) * (x - ax) - (bx - ax) * (z - az)
    if cross > 0:
        return "left"
    if cross < 0:
        return "right"
    return None


def _kinds_at(picture: AreaPicture, x: float, z: float) -> set[str]:
    return {a.kind for a in picture.areas if _inside(x, z, a.outline)}


def in_known_enemy(picture: AreaPicture, x: float, z: float) -> bool:
    """Inside a known enemy location (round 7: *"know to contain units"*)."""
    return "known_enemy" in _kinds_at(picture, x, z)


def area_at(picture: AreaPicture, x: float, z: float) -> Side | None:
    """Whose ground `(x, z)` is, by what the pilot gave; `None` where he
    gave nothing, past a frontline's ends, or where his areas disagree."""
    kinds = _kinds_at(picture, x, z)
    if kinds:
        if "known_enemy" in kinds:
            kinds = (kinds - {"known_enemy"}) | {"enemy"}
        if len(kinds) != 1:
            return None
        kind = kinds.pop()
        return (
            "enemy"
            if kind == "enemy"
            else "friendly"
            if kind == "friendly"
            else "neutral"
        )
    sides: set[Side] = set()
    for front in picture.frontlines:
        if front.friendly_side is None:
            continue
        side = _line_side(front.points, x, z)
        if side is not None:
            sides.add("friendly" if side == front.friendly_side else "enemy")
    return sides.pop() if len(sides) == 1 else None


#: How far either side of an edge to look when deciding whether the side
#: changes across it -- a geometric probe, not behaviour.
_EDGE_PROBE_M = 25.0


def _segments(picture: AreaPicture) -> list[tuple[Point, Point]]:
    segments: list[tuple[Point, Point]] = []
    for front in picture.frontlines:
        segments.extend(zip(front.points, front.points[1:], strict=False))
    for area in picture.areas:
        n = len(area.outline)
        segments.extend((area.outline[i], area.outline[(i + 1) % n]) for i in range(n))
    return segments


def border_distance_m(picture: AreaPicture, x: float, z: float) -> float | None:
    """Distance from `(x, z)` to the nearest **border** -- a frontline or
    area edge across which the side actually changes (friendly to enemy,
    either to neutral). An edge with the same side, or nothing, beyond it
    (a known enemy square inside enemy ground, the outer edge of a lone
    area) is not a border. `None` when there is none."""
    candidates = sorted(
        (_segment_distance(x, z, a, b) + (a, b) for a, b in _segments(picture)),
        key=lambda item: item[0],
    )
    # Nearest edge first: the first one across which the side changes is
    # the answer, so most calls probe one or two edges, not all of them.
    for dist, t, a, b in candidates:
        (ax, az), (bx, bz) = a, b
        length = math.hypot(bx - ax, bz - az)
        if length == 0:
            continue
        cx, cz = ax + t * (bx - ax), az + t * (bz - az)
        nx, nz = (bz - az) / length, -(bx - ax) / length
        one = area_at(picture, cx + _EDGE_PROBE_M * nx, cz + _EDGE_PROBE_M * nz)
        two = area_at(picture, cx - _EDGE_PROBE_M * nx, cz - _EDGE_PROBE_M * nz)
        if one is not None and two is not None and one != two:
            return dist
    return None


def area_to_speak(
    picture: AreaPicture, x: float, z: float, own_x: float, own_z: float
) -> Side | None:
    """The area word for a contact at `(x, z)` seen from ownship at
    `(own_x, own_z)`, or `None` when it would tell the pilot nothing new
    (user, round 3 G and Q1): spoken when the contact is within
    `IFF_AREA_BORDER_SPEAK_M` of a border, or in a different area from
    ownship; a neutral area always (U10: *"a neutral side that must not be
    engaged"*)."""
    side = area_at(picture, x, z)
    if side is None:
        return None
    if side == "neutral":
        return side
    if area_at(picture, own_x, own_z) != side:
        return side
    distance = border_distance_m(picture, x, z)
    return (
        side if distance is not None and distance <= IFF_AREA_BORDER_SPEAK_M else None
    )
