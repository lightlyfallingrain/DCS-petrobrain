"""The area picture the pilot gives on the brief page -- `plans/bl-b12-iff/
plan.md` (BL-B12, Amendments 1-2). DCS World video game add-on; the areas
are simulated mission ground, nothing here touches real hardware.

**Nothing here is inferred** (user, 2026-12-16: *"This is players job, to
define frontline and/or friendly/enemy areas."*; *"only what player
specifies"*). This module only turns what the pilot typed into shapes:

| entry | shape | allowed in |
|---|---|---|
| `line(<p>, <p>, ...)` | polyline, >= 2 points | frontline |
| `polygon(<p>, <p>, <p>, ...)` | polygon, >= 3 points | area boxes |
| `area(<snail>, ...)` | each snail square | area boxes |
| `<snail>` alone | same as `area(<snail>)` | area boxes |
| `<p>` alone | `KNOWN_ENEMY_POINT_RADIUS_M` circle | known enemy only |

`<p>` is a point in any supported format and is always a *centre point*,
never an area (user, U11). One entry per line or `;`-separated. A bad
entry is refused on its own, with a reason; every other entry is kept.

Coordinate resolution is injected (`PointResolver`/`SquareResolver`), so
this module has no theatre, no MGRS context and no I/O -- the caller
(`service.areas`) builds the resolvers from the mission. Every coordinate a
resolver hands back is checked `math.isfinite` here (root `CLAUDE.md`,
"Sane values, always"): a non-finite one refuses the entry.

**Friendly side of a frontline** (U3): the side holding WP0, WP1 and the
last landing waypoint. `left`/`right` are relative to the line's own
direction, start to end, on the map (north up). Points past an end of the
line are on no side (round 6: *"past the ends, no activity is expected"*).
"""

from __future__ import annotations

import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Literal

AreaKind = Literal["friendly", "enemy", "known_enemy", "neutral"]
BoxId = Literal["frontline", "friendly", "enemy", "known_enemy", "neutral"]
FriendlySide = Literal["left", "right"]

AREA_BOXES: tuple[AreaKind, ...] = ("friendly", "enemy", "known_enemy", "neutral")
BOXES: tuple[BoxId, ...] = ("frontline", *AREA_BOXES)

#: A known enemy location given as a single point is a circle of this
#: radius (user, U14: the twin of the 1 km friendly circle drawn on the
#: map, `service.chart_route_sender.ALLIED_GROUND_RADIUS_M`). Behaviour-
#: affecting; mission-interpreter has no tuning loader (root `CLAUDE.md`).
KNOWN_ENEMY_POINT_RADIUS_M = 1000.0
#: Vertices of that circle's polygon -- a drawing resolution, not behaviour.
CIRCLE_VERTICES = 24

#: Input bounds -- a typed box is untrusted HTTP input.
MAX_BOX_CHARS = 4000
MAX_ENTRIES_PER_BOX = 50
MAX_POINTS_PER_ENTRY = 100

Point = tuple[float, float]
PointResolver = Callable[[str], "Point | None"]
SquareResolver = Callable[[str], "tuple[Point, ...] | None"]


@dataclass(frozen=True, slots=True)
class Frontline:
    """`points` are DCS `(x, z)`, start to end. `friendly_side` is `None`
    when it could not be decided -- the page then asks."""

    points: tuple[Point, ...]
    friendly_side: FriendlySide | None
    text: str


@dataclass(frozen=True, slots=True)
class AreaShape:
    kind: AreaKind
    outline: tuple[Point, ...]
    text: str


@dataclass(frozen=True, slots=True)
class EntryRefusal:
    box: str
    text: str
    reason: str


@dataclass(frozen=True, slots=True)
class AreaPicture:
    frontlines: tuple[Frontline, ...] = ()
    areas: tuple[AreaShape, ...] = ()

    @property
    def empty(self) -> bool:
        return not self.frontlines and not self.areas


def split_entries(text: str) -> list[str]:
    """Entries of one box: newline- or `;`-separated, never splitting
    inside parentheses. Blank entries dropped."""
    entries: list[str] = []
    depth = 0
    current: list[str] = []
    for char in text:
        if char == "(":
            depth += 1
        elif char == ")":
            depth = max(depth - 1, 0)
        if char in "\n;" and depth == 0:
            entries.append("".join(current))
            current = []
        else:
            current.append(char)
    entries.append("".join(current))
    return [entry.strip() for entry in entries if entry.strip()]


def _call(entry: str) -> tuple[str, list[str]] | None:
    """`name(arg, arg)` -> `("name", ["arg", "arg"])` (name lower-cased);
    `None` when `entry` is not a call."""
    open_at = entry.find("(")
    if open_at <= 0 or not entry.endswith(")"):
        return None
    name = entry[:open_at].strip().lower()
    if not name.isalpha():
        return None
    inner = entry[open_at + 1 : -1]
    if "(" in inner or ")" in inner:
        return None
    args = [arg.strip() for arg in inner.split(",")]
    return name, [arg for arg in args if arg]


def _finite(points: Sequence[Point]) -> bool:
    return all(math.isfinite(x) and math.isfinite(z) for x, z in points)


def _resolve_points(
    args: list[str], resolve_point: PointResolver
) -> tuple[list[Point], str | None]:
    if len(args) > MAX_POINTS_PER_ENTRY:
        return [], f"more than {MAX_POINTS_PER_ENTRY} points"
    points: list[Point] = []
    for arg in args:
        point = resolve_point(arg)
        if point is None or not _finite([point]):
            return [], f"cannot read {arg!r} as a point"
        points.append(point)
    return points, None


def _circle(centre: Point, radius_m: float) -> tuple[Point, ...]:
    x, z = centre
    return tuple(
        (
            x + radius_m * math.cos(2 * math.pi * i / CIRCLE_VERTICES),
            z + radius_m * math.sin(2 * math.pi * i / CIRCLE_VERTICES),
        )
        for i in range(CIRCLE_VERTICES)
    )


def parse_box(
    box: BoxId,
    text: str,
    resolve_point: PointResolver,
    resolve_square: SquareResolver,
) -> tuple[list[tuple[tuple[Point, ...], str]], list[AreaShape], list[EntryRefusal]]:
    """One box's entries -> `(frontline (polyline, text) pairs, area
    shapes, refusals)`. Frontlines carry no side yet (`resolve_frontlines`
    adds it)."""
    lines: list[tuple[tuple[Point, ...], str]] = []
    shapes: list[AreaShape] = []
    refusals: list[EntryRefusal] = []
    if len(text) > MAX_BOX_CHARS:
        return (
            [],
            [],
            [EntryRefusal(box, text[:60], f"longer than {MAX_BOX_CHARS} characters")],
        )
    entries = split_entries(text)
    if len(entries) > MAX_ENTRIES_PER_BOX:
        refusals.append(
            EntryRefusal(
                box,
                entries[MAX_ENTRIES_PER_BOX],
                f"more than {MAX_ENTRIES_PER_BOX} entries",
            )
        )
        entries = entries[:MAX_ENTRIES_PER_BOX]

    def refuse(entry: str, reason: str) -> None:
        refusals.append(EntryRefusal(box, entry, reason))

    for entry in entries:
        call = _call(entry)
        name = call[0] if call is not None else None
        args = call[1] if call is not None else []

        if box == "frontline":
            if name != "line":
                refuse(entry, "a frontline is written line(<point>, <point>, ...)")
                continue
            if len(args) < 2:
                refuse(entry, "line(...) needs at least 2 points")
                continue
            points, problem = _resolve_points(args, resolve_point)
            if problem is not None:
                refuse(entry, problem)
                continue
            lines.append((tuple(points), entry))
            continue

        kind: AreaKind = box
        if name == "line":
            refuse(entry, "line(...) goes in the Frontline box")
        elif name == "polygon":
            if len(args) < 3:
                refuse(entry, "polygon(...) needs at least 3 points")
                continue
            points, problem = _resolve_points(args, resolve_point)
            if problem is not None:
                refuse(entry, problem)
                continue
            shapes.append(AreaShape(kind, tuple(points), entry))
        elif name == "area":
            if not args:
                refuse(entry, "area(...) needs at least one snail square")
                continue
            if len(args) > MAX_POINTS_PER_ENTRY:
                refuse(entry, f"more than {MAX_POINTS_PER_ENTRY} squares")
                continue
            squares: list[tuple[Point, ...]] = []
            for arg in args:
                outline = resolve_square(arg)
                if outline is None or not _finite(outline):
                    refuse(entry, f"cannot read {arg!r} as a snail square")
                    break
                squares.append(outline)
            else:
                shapes.extend(AreaShape(kind, outline, entry) for outline in squares)
        elif name is not None:
            refuse(entry, f"unknown {name}(...): use polygon(...) or area(...)")
        else:
            outline = resolve_square(entry)
            if outline is not None and _finite(outline):
                shapes.append(AreaShape(kind, outline, entry))
                continue
            point = resolve_point(entry)
            if point is None or not _finite([point]):
                refuse(entry, "cannot read this as a snail square or a point")
            elif box == "known_enemy":
                shapes.append(
                    AreaShape(kind, _circle(point, KNOWN_ENEMY_POINT_RADIUS_M), entry)
                )
            else:
                refuse(
                    entry,
                    "a single point is not an area: use area(...) or polygon(...)",
                )
    return lines, shapes, refusals


def _side_of(line: Sequence[Point], point: Point) -> FriendlySide | None:
    """Which side of `line` (start to end) `point` lies on, by its nearest
    segment; `None` past either end or exactly on the line. Axes: DCS `x`
    is north, `z` east."""
    best: tuple[float, int, float] | None = None  # (dist2, segment, t)
    px, pz = point
    for i in range(len(line) - 1):
        (ax, az), (bx, bz) = line[i], line[i + 1]
        dx, dz = bx - ax, bz - az
        length2 = dx * dx + dz * dz
        t = 0.0 if length2 == 0 else ((px - ax) * dx + (pz - az) * dz) / length2
        t = min(max(t, 0.0), 1.0)
        cx, cz = ax + t * dx, az + t * dz
        dist2 = (px - cx) ** 2 + (pz - cz) ** 2
        if best is None or dist2 < best[0]:
            best = (dist2, i, t)
    if best is None:
        return None
    _, i, t = best
    if (i == 0 and t <= 0.0) or (i == len(line) - 2 and t >= 1.0):
        return None
    (ax, az), (bx, bz) = line[i], line[i + 1]
    # east/north cross product: direction (dz, dx), offset (pz-az, px-ax)
    cross = (bz - az) * (px - ax) - (bx - ax) * (pz - az)
    if cross > 0:
        return "left"
    if cross < 0:
        return "right"
    return None


def friendly_side(
    line: Sequence[Point], friendly_points: Sequence[Point]
) -> FriendlySide | None:
    """The side every one of `friendly_points` that lies beside the line
    agrees on; `None` if none lies beside it or they disagree (U3)."""
    sides = {_side_of(line, p) for p in friendly_points} - {None}
    if len(sides) == 1:
        side = sides.pop()
        assert side is not None
        return side
    return None


def resolve_frontlines(
    lines: Sequence[tuple[tuple[Point, ...], str]],
    friendly_points: Sequence[Point],
    side_override: FriendlySide | None,
) -> tuple[Frontline, ...]:
    """Each polyline with its friendly side: the pilot's explicit choice
    when given, else from `friendly_points`."""
    return tuple(
        Frontline(
            points=line,
            friendly_side=side_override or friendly_side(line, friendly_points),
            text=text,
        )
        for line, text in lines
    )


def picture_to_json(picture: AreaPicture) -> dict[str, object]:
    """The wire shape body-layer reads (`belief.area_picture`)."""
    return {
        "frontlines": [
            {
                "points": [[x, z] for x, z in line.points],
                "friendly_side": line.friendly_side,
                "text": line.text,
            }
            for line in picture.frontlines
        ],
        "areas": [
            {
                "kind": shape.kind,
                "outline": [[x, z] for x, z in shape.outline],
                "text": shape.text,
            }
            for shape in picture.areas
        ],
    }
