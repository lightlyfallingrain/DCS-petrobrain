"""Video game add-on context: Petrobrain is a hobby add-on for the DCS World
flight-simulation video game; nothing here touches real hardware.

The brief page's "Draw on map" buttons. Turns page content into the raster
chart viewer's HQ-sheet marks and lays them on the chart: create a draft
sheet, add the marks, publish (`raster-chart-viewer/CLAUDE.md`, "API"):

- the Navigation plan's resolved `NavEditRow`s -> sheet "FPL"
  (`plans/mi-b10-draw-route/plan.md`, `POST /missions/{key}/draw-route`);
- Allied operations' listed flights -> "allied flights" (route lines) and
  friendly ground -> "allied ground" (1 km circles, close ones merged into
  one), in the own coalition's
  colour (`plans/mi-b13-draw-allied/plan.md`,
  `POST /missions/{key}/draw-allied`);
- the questions box's sent front and areas -> "areas" (BL-B12,
  `plans/bl-b12-iff/plan.md` Stage 2, `POST /missions/{key}/draw-areas`).

Called only when the pilot presses a button.

Every press makes a new sheet; nothing is replaced, the player bins the old
one in the viewer (user, `plans/hq-chart-layers/plan.md` explore round 3).
The call is made here, server-side, because the viewer sends no CORS headers
-- the brief page's browser could not reach its API directly.

No retry: a failure is reported to the page, and the pilot presses again.
"""

from __future__ import annotations

import json
import math
import urllib.error
import urllib.request
from collections.abc import Mapping, Sequence
from typing import Any
from urllib.parse import quote, urlsplit

from filter.type_prior import op_class_for
from service.nav_edit import NavEditRow

#: One HTTP exchange with the chart viewer, seconds. The pilot is waiting
#: on the brief page; the viewer answers in milliseconds on the LAN at
#: route sizes. A first cut, not measured (`waypoint_sender.SEND_TIMEOUT_S`
#: precedent).
SEND_TIMEOUT_S = 3.0

#: The sheet's name, as the viewer's layer list shows it (user, 2026-12-15).
SHEET_NAME = "FPL"

#: Mark colour (user, 2026-12-15: "use black color").
COLOR = "black"

#: Waypoint circle radius (user, 2026-12-15, plan U2: "use 300 m"; 50 m was
#: ~3 screen px across at the viewer's full zoom on the 32 m/px chart. Then,
#: once the line was 256 m wide: "double the WP circle radius").
WAYPOINT_RADIUS_M = 600.0

#: Pen width for circles and the route line. Must be given: the viewer's
#: default is 512 m (16 chart px), which buries the circles. 256 m = 8 chart
#: px at 32 m/px, half the viewer's own pen (user, 2026-12-15: the first cut,
#: 64 m = 2 chart px, drew "very thin"; "256m").
LINE_WIDTH_M = 256.0


#: Allied operations sheet names (user, 2026-12-15).
ALLIED_FLIGHTS_SHEET_NAME = "allied flights"
ALLIED_GROUND_SHEET_NAME = "allied ground"

#: Circle radius on a friendly ground group's position (user, 2026-12-15:
#: "draw circle at ground unit group positions (r=1km)").
ALLIED_GROUND_RADIUS_M = 1000.0

#: Friendly ground groups whose centres lie closer than this are drawn as
#: one circle (user, 2026-12-16: "if allied ground circles overlap (they
#: are close to each other in coordinates) just draw a larger circle").
#: Strict overlap (2 radii) is too tight: in the user's example an SA-11
#: search radar / Tor pair sat ~2.3 km from a T-80 and four SKP-11s, drawn
#: as one tangle, and the user asked for one circle over all seven. So:
#: circles less than one radius apart. A first cut, from that one case.
ALLIED_GROUND_MERGE_DISTANCE_M = 3 * ALLIED_GROUND_RADIUS_M

#: Own coalition -> mark colour; anything else (`"neutrals"`, unknown) is
#: black (plan U3, user: "use black"). The viewer's palette is red/blue/black.
_COALITION_COLORS = {"red": "red", "blue": "blue"}
_FALLBACK_COLOR = "black"


#: Text label height for every drawn label (user, 2026-12-15, MI-B12 U1:
#: "use waypoint circle diameter").
LABEL_SIZE_M = 2 * WAYPOINT_RADIUS_M

#: Gap between a mark and the start of its label. The viewer draws text
#: left-aligned and vertically centred on its anchor, so a label anchored
#: east (`.miz` +y) of a mark reads beside it. A first cut.
LABEL_GAP_M = 200.0

#: Allied flight callsign tag (user, 2026-12-15, after seeing the first
#: build: "The allied flight callsign gets mixed in with the other lines
#: and is nearly invisible. We'll need a tag and tag line pointing to the
#: route. Kinda like navaids"): a boxed label set `TAG_DISTANCE_M` back
#: from the route's start, opposite its first leg, joined to the start by a
#: leader line. First cuts, not measured.
TAG_DISTANCE_M = 4000.0
TAG_LINE_WIDTH_M = LINE_WIDTH_M / 2
TAG_PAD_M = 0.3 * LABEL_SIZE_M
#: Glyph width per character as a fraction of text height -- an estimate
#: for the viewer's sans-serif label font, used only to size the box.
_TAG_CHAR_WIDTH = 0.65
#: Distance between stacked tag lines' centres, as a fraction of text height.
_TAG_LINE_SPACING = 1.2
#: Unit direction of a ground group's tag from its circle (`.miz` x north,
#: y east).
_NORTH_EAST = (math.sqrt(0.5), math.sqrt(0.5))

#: The viewer's own text bound (`raster_chart_viewer.sheets.TEXT_MAX`).
_LABEL_MAX_CHARS = 40

#: `filter.type_prior` op_class -> friendly ground label category, in tie
#: order (user, 2026-12-15: "MBT"/"APC"/"IFV"/"AAA"/"SAM"/"INF", then "just
#: use "armor" for now"). Trucks and unmapped types contribute nothing.
_GROUND_CATEGORIES: tuple[tuple[str, str], ...] = (
    ("OP_ARMORED", "armor"),
    ("OP_SPAAG", "AAA"),
    ("OP_ZU23", "AAA"),
    ("OP_SRSAM", "SAM"),
    ("OP_MRSAM", "SAM"),
    ("OP_INFANTRY", "INF"),
)
_GROUND_CATEGORY_ORDER = ("armor", "AAA", "SAM", "INF")

#: At most this many categories per ground label (user: "Max 3 types").
_GROUND_CATEGORIES_MAX = 3


class ChartRouteError(Exception):
    """The exchange with the chart viewer failed or was refused."""


def chart_mission_key(key: str) -> str:
    """The viewer's mission key for MI's 64-hex mission key: its first 12
    characters -- the same rule as the brief page's Map tab
    (`static/edit-sync.js`'s `chartMissionKey`), so the sheet lands on the
    chart the Map tab shows."""
    return key[:12]


def rows_to_marks(rows: Sequence[NavEditRow]) -> list[dict[str, object]]:
    """Rows -> viewer marks: one circle per row, in row order, then one
    polyline through every row (when there are at least two). Raises
    `ValueError` at the first row that is not resolved or not finite: a
    route with a hole would join the wrong waypoints, so nothing is drawn.
    Coordinates are `.miz` `[x, y]` (north, east), the viewer API's own
    convention."""
    points: list[list[float]] = []
    for row in rows:
        if row.error is not None or row.x is None or row.y is None:
            raise ValueError(
                f"waypoint {row.index} is not resolved: {row.error or 'no position'}"
            )
        if not (math.isfinite(row.x) and math.isfinite(row.y)):
            raise ValueError(f"waypoint {row.index} has a non-finite position")
        points.append([row.x, row.y])
    marks: list[dict[str, object]] = []
    for i, (x, y) in enumerate(points):
        marks.append(
            {
                "kind": "circle",
                "at": [x, y],
                "radius_m": WAYPOINT_RADIUS_M,
                "width_m": LINE_WIDTH_M,
                "color": COLOR,
            }
        )
        # The nav table's own numbering: row i is WP<i>, WP0 the start.
        marks.append(_label(f"WP{i}", x, y + WAYPOINT_RADIUS_M + LABEL_GAP_M, COLOR))
    if len(points) >= 2:
        marks.append(
            {
                "kind": "polyline",
                "points": points,
                "width_m": LINE_WIDTH_M,
                "color": COLOR,
            }
        )
    return marks


def _label(text: str, x: float, y: float, color: str) -> dict[str, object]:
    """A text mark anchored at `.miz` `[x, y]`, clipped to the viewer's
    40 characters with control characters dropped."""
    return {
        "kind": "text",
        "at": [x, y],
        "text": _clean_label(text),
        "size_m": LABEL_SIZE_M,
        "color": color,
    }


def _clean_label(text: str) -> str:
    return "".join(ch for ch in text if ord(ch) >= 0x20 and ord(ch) != 0x7F)[
        :_LABEL_MAX_CHARS
    ]


def _tag(
    lines: Sequence[str],
    from_x: float,
    from_y: float,
    ux: float,
    uy: float,
    distance: float,
    color: str,
) -> list[dict[str, object]]:
    """A navaid-style tag: `lines` stacked top to bottom in a box whose near
    side sits `distance` from `(from_x, from_y)` along the unit direction
    `(ux, uy)`, and a leader line from that point to the box. `.miz` axes:
    `x` north, `y` east; the viewer draws text running east from its
    anchor, vertically centred on it, so the box extends east of the tag
    point when the tag lies east of the leader's start, west otherwise."""
    clean = [_clean_label(line) for line in lines]
    start_x, start_y = from_x, from_y
    tag_x = start_x + distance * ux
    tag_y = start_y + distance * uy

    width = max(len(line) for line in clean) * _TAG_CHAR_WIDTH * LABEL_SIZE_M
    width += 2 * TAG_PAD_M
    line_step = LABEL_SIZE_M * _TAG_LINE_SPACING
    half_height = (LABEL_SIZE_M + line_step * (len(clean) - 1)) / 2 + TAG_PAD_M
    if tag_y >= start_y:
        west, east, near_y = tag_y, tag_y + width, tag_y
    else:
        west, east, near_y = tag_y - width, tag_y, tag_y
    south, north = tag_x - half_height, tag_x + half_height
    # First line's centre, then each next one a line step further south.
    top_x = tag_x + line_step * (len(clean) - 1) / 2
    marks: list[dict[str, object]] = [
        {
            "kind": "polyline",
            "points": [[start_x, start_y], [tag_x, near_y]],
            "width_m": TAG_LINE_WIDTH_M,
            "color": color,
        },
        {
            "kind": "polyline",
            "points": [
                [south, west],
                [north, west],
                [north, east],
                [south, east],
                [south, west],
            ],
            "width_m": TAG_LINE_WIDTH_M,
            "color": color,
            # The viewer's translucent backdrop (user, 2026-12-16: "add
            # dark grey transparent bg to those boxes so that they are easier
            # to read"; then "replace grey with white"). A viewer that predates
            # `fill` ignores it.
            "fill": "backdrop",
        },
    ]
    for i, line in enumerate(clean):
        marks.append(
            {
                "kind": "text",
                "at": [top_x - i * line_step, west + TAG_PAD_M],
                "text": line,
                "size_m": LABEL_SIZE_M,
                "color": color,
            }
        )
    return marks


def _route_tag(
    lines: Sequence[str], points: Sequence[Sequence[float]], color: str
) -> list[dict[str, object]]:
    """A route's tag, `TAG_DISTANCE_M` back from its start, opposite its
    first leg, so clear of its own line."""
    start_x, start_y = points[0][0], points[0][1]
    dx, dy = 0.0, 0.0
    for px, py in points[1:]:
        dx, dy = px - start_x, py - start_y
        if math.hypot(dx, dy) > 0.0:
            break
    length = math.hypot(dx, dy)
    # A route that never leaves its start: put the tag due west.
    ux, uy = (dx / length, dy / length) if length > 0.0 else (0.0, 1.0)
    return _tag(lines, start_x, start_y, -ux, -uy, TAG_DISTANCE_M, color)


def ground_label(unit_types: Sequence[str]) -> str | None:
    """A friendly ground group's main categories, e.g. `"armor INF"`: up to
    `_GROUND_CATEGORIES_MAX`, most units first, ties in `armor, AAA, SAM,
    INF` order. The first unit's raw type when no unit maps to a category;
    `None` for an empty group."""
    classes = _ground_classes(unit_types)
    return " ".join(classes) if classes else None


def _ground_classes(unit_types: Sequence[str]) -> list[str]:
    """`ground_label`'s parts: the ranked categories, or `[raw type]`."""
    if not unit_types:
        return []
    category_of = dict(_GROUND_CATEGORIES)
    counts: dict[str, int] = {}
    for unit_type in unit_types:
        category = category_of.get(op_class_for(unit_type))
        if category is not None:
            counts[category] = counts.get(category, 0) + 1
    if not counts:
        return [unit_types[0]]
    ranked = sorted(counts, key=lambda c: (-counts[c], _GROUND_CATEGORY_ORDER.index(c)))
    return ranked[:_GROUND_CATEGORIES_MAX]


def shape_count(marks: Sequence[Mapping[str, object]]) -> int:
    """How many routes and circles `marks` draw -- not their labels, tags or
    leader lines (a tag's lines use `TAG_LINE_WIDTH_M`, a route
    `LINE_WIDTH_M`)."""
    return sum(
        mark.get("kind") == "circle"
        or (mark.get("kind") == "polyline" and mark.get("width_m") == LINE_WIDTH_M)
        for mark in marks
    )


def coalition_color(side: object) -> str:
    """The own coalition's mark colour: `"red"`/`"blue"`, else black."""
    return (
        _COALITION_COLORS.get(side, _FALLBACK_COLOR)
        if isinstance(side, str)
        else _FALLBACK_COLOR
    )


def _stored_point(raw: Any, what: str) -> list[float]:
    """`[x, y]` from a stored reading's `{"x", "y"}` -- refuses a missing,
    boolean or non-finite coordinate rather than drawing it somewhere
    wrong."""
    x = raw.get("x") if isinstance(raw, Mapping) else None
    y = raw.get("y") if isinstance(raw, Mapping) else None
    for value in (x, y):
        if (
            isinstance(value, bool)
            or not isinstance(value, (int, float))
            or not math.isfinite(value)
        ):
            raise ValueError(f"{what} has no finite position in the stored reading")
    assert isinstance(x, (int, float)) and isinstance(y, (int, float))
    return [float(x), float(y)]


def allied_flight_marks(flights: Any, color: str) -> list[dict[str, object]]:
    """One polyline per listed (`relevant`) friendly flight, through its
    route points in order -- the same filter the page's Allied operations
    table applies, so the chart shows what the page lists. A flight with
    fewer than two route points has no route to draw and is skipped
    (MI-B13 U2). No circles and no waypoint labels; one tag (`_tag`) on the
    route's start: callsign over aircraft type, either alone when the other
    is missing, no tag when both are (MI-B12 U3)."""
    marks: list[dict[str, object]] = []
    if not isinstance(flights, Sequence):
        return marks
    for flight in flights:
        if not isinstance(flight, Mapping) or flight.get("relevant") is not True:
            continue
        waypoints = flight.get("waypoints")
        if not isinstance(waypoints, Sequence) or len(waypoints) < 2:
            continue
        callsign = _non_empty_str(flight.get("callsign"))
        aircraft_type = _non_empty_str(flight.get("aircraft_type"))
        # Callsign over aircraft type (user, 2026-12-16: "add aircraft type
        # below callsign"); whichever is missing is left out.
        tag_lines = [
            line
            for line in (callsign, aircraft_type)
            if line is not None and _clean_label(line)
        ]
        name = callsign or aircraft_type or "flight"
        points = [_stored_point(wp, f"allied flight {name}") for wp in waypoints]
        marks.append(
            {
                "kind": "polyline",
                "points": points,
                "width_m": LINE_WIDTH_M,
                "color": color,
            }
        )
        if tag_lines:
            marks.extend(_route_tag(tag_lines, points, color))
    return marks


def _non_empty_str(value: object) -> str | None:
    return value if isinstance(value, str) and value.strip() else None


def allied_ground_marks(grounds: Any, color: str) -> list[dict[str, object]]:
    """One circle of `ALLIED_GROUND_RADIUS_M` per listed (`relevant`)
    friendly ground group -- the page's Friendly ground table's filter --
    with a tag: callsign over main categories (`ground_label`). `unit_types` is
    absent from a reading stored before MI-B12; the first unit's
    `unit_type` stands in for it.

    Groups closer than `ALLIED_GROUND_MERGE_DISTANCE_M` are drawn as one
    (user, 2026-12-16: "if allied ground circles overlap (they are close to
    each other in coordinates) just draw a larger circle to cover the area
    and then list the (unique) classes in the label box"). Closeness chains:
    a group joins a cluster when it is close to any member. The cluster's circle is
    centred on its members' bounding box and just covers every member's
    circle; its tag lists the members' unique callsigns, then their unique
    classes, one per line, in listing order."""
    groups: list[tuple[float, float, str | None, list[str]]] = []
    if not isinstance(grounds, Sequence):
        return []
    for ground in grounds:
        if not isinstance(ground, Mapping) or ground.get("relevant") is not True:
            continue
        what = f"friendly ground {ground.get('unit_type') or 'group'}"
        x, y = _stored_point(ground, what)
        stored_types = ground.get("unit_types")
        types = (
            [t for t in stored_types if isinstance(t, str)]
            if isinstance(stored_types, Sequence) and not isinstance(stored_types, str)
            else []
        )
        if not types and _non_empty_str(ground.get("unit_type")):
            types = [ground["unit_type"]]
        groups.append((x, y, _non_empty_str(ground.get("callsign")), types))

    marks: list[dict[str, object]] = []
    for cluster in _overlap_clusters([(g[0], g[1]) for g in groups]):
        members = [groups[i] for i in cluster]
        if len(members) == 1:
            x, y, callsign, types = members[0]
            radius = ALLIED_GROUND_RADIUS_M
            # A tag like the flights' (user, 2026-12-16: "do similar box for
            # allied ground units. If they have a callsign, show, if not just
            # class(/type)"): callsign over class, or class alone.
            candidates = [callsign, ground_label(types)]
        else:
            xs = [m[0] for m in members]
            ys = [m[1] for m in members]
            x, y = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
            radius = ALLIED_GROUND_RADIUS_M + max(
                math.hypot(mx - x, my - y) for mx, my in zip(xs, ys, strict=True)
            )
            candidates = list(
                dict.fromkeys(
                    [m[2] for m in members if m[2] is not None]
                    + [c for m in members for c in _ground_classes(m[3])]
                )
            )
        marks.append(
            {
                "kind": "circle",
                "at": [x, y],
                "radius_m": radius,
                "width_m": LINE_WIDTH_M,
                "color": color,
            }
        )
        tag_lines = [
            line for line in candidates if line is not None and _clean_label(line)
        ]
        # Ground has no direction to keep clear of, so the tag goes
        # north-east, its box `TAG_DISTANCE_M - ALLIED_GROUND_RADIUS_M`
        # beyond the circle's edge whatever the circle's size.
        if tag_lines:
            marks.extend(
                _tag(
                    tag_lines,
                    x + radius * _NORTH_EAST[0],
                    y + radius * _NORTH_EAST[1],
                    *_NORTH_EAST,
                    TAG_DISTANCE_M - ALLIED_GROUND_RADIUS_M,
                    color,
                )
            )
    return marks


def _overlap_clusters(points: Sequence[tuple[float, float]]) -> list[list[int]]:
    """Indices of `points` grouped so that two points closer than
    `ALLIED_GROUND_MERGE_DISTANCE_M` share a group, transitively.
    Groups in order of their first member; members in index order."""
    parent = list(range(len(points)))

    def root(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    reach = ALLIED_GROUND_MERGE_DISTANCE_M
    for i, (xi, yi) in enumerate(points):
        for j in range(i + 1, len(points)):
            xj, yj = points[j]
            if math.hypot(xi - xj, yi - yj) < reach:
                ri, rj = root(i), root(j)
                if ri != rj:
                    parent[max(ri, rj)] = min(ri, rj)
    clusters: dict[int, list[int]] = {}
    for i in range(len(points)):
        clusters.setdefault(root(i), []).append(i)
    return list(clusters.values())


def _refusal_text(exc: urllib.error.HTTPError) -> str:
    """The viewer's own `{"error", "reason"?}` body, so the page can show
    why (e.g. `terrain_not_fitted`); the bare status when there is none."""
    try:
        body = json.loads(exc.read().decode("utf-8"))
    except (UnicodeDecodeError, ValueError, OSError):
        return str(exc.code)
    if not isinstance(body, dict):
        return str(exc.code)
    parts = [str(body[k]) for k in ("error", "reason") if body.get(k) is not None]
    return f"{exc.code} {': '.join(parts)}" if parts else str(exc.code)


def _exchange(
    method: str, url: str, body: object | None, timeout_s: float
) -> dict[str, object]:
    data = None if body is None else json.dumps(body, allow_nan=False).encode("utf-8")
    request = urllib.request.Request(
        url,
        data=data,
        headers={"Content-Type": "application/json"},
        method=method,
    )
    what = f"{method} {urlsplit(url).path}"
    try:
        with urllib.request.urlopen(request, timeout=timeout_s) as response:
            raw = response.read()
    except urllib.error.HTTPError as exc:
        raise ChartRouteError(f"{what} answered {_refusal_text(exc)}") from exc
    except (urllib.error.URLError, OSError) as exc:
        # `OSError` covers a timeout while reading, which `urlopen` does not
        # wrap in `URLError`.
        raise ChartRouteError(f"{what} failed: {exc}") from exc
    try:
        payload = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as exc:
        raise ChartRouteError(f"{what} bad response: {exc}") from exc
    if not isinstance(payload, dict):
        raise ChartRouteError(f"{what} bad response: {payload!r}")
    return payload


#: BL-B12 Stage 2: the questions box's sheet name.
AREAS_SHEET_NAME = "areas"
#: Word drawn in each area, so a kind never depends on colour alone (the
#: viewer has three pens).
_AREA_WORDS = {
    "friendly": "FRIENDLY",
    "enemy": "ENEMY",
    "known_enemy": "KNOWN ENEMY",
    "neutral": "NEUTRAL",
}
#: How far the "friendly" word sits off the frontline, on its friendly side.
FRONT_SIDE_LABEL_OFFSET_M = 2000.0


def _other_color(color: str) -> str:
    return {"red": "blue", "blue": "red"}.get(color, _FALLBACK_COLOR)


def _picture_points(raw: Any, what: str) -> list[list[float]]:
    if not isinstance(raw, Sequence) or isinstance(raw, str):
        raise ValueError(f"{what}: no points")  # noqa: TRY004
    points: list[list[float]] = []
    for item in raw:
        if (
            not isinstance(item, Sequence)
            or isinstance(item, str)
            or len(item) != 2
            or not all(
                isinstance(v, (int, float)) and not isinstance(v, bool) for v in item
            )
            or not all(math.isfinite(float(v)) for v in item)
        ):
            raise ValueError(f"{what}: a point is not two finite numbers")
        points.append([float(item[0]), float(item[1])])
    return points


def areas_marks(picture: Any, own_color: str) -> list[dict[str, object]]:
    """The sent area picture (`schema.area_picture.picture_to_json`'s
    shape, as stored) -> viewer marks. Friendly in the own coalition's
    colour, enemy and known enemy in the other's, neutral in black; each
    area closed and labelled with its kind once per entry; each frontline
    black with "friendly" written on its friendly side. Raises
    `ValueError` on a stored point that is not finite."""
    if not isinstance(picture, Mapping):
        return []
    enemy_color = _other_color(own_color)
    colors = {
        "friendly": own_color,
        "enemy": enemy_color,
        "known_enemy": enemy_color,
        "neutral": _FALLBACK_COLOR,
    }
    marks: list[dict[str, object]] = []
    for front in picture.get("frontlines") or []:
        if not isinstance(front, Mapping):
            continue
        points = _picture_points(front.get("points"), "frontline")
        if len(points) < 2:
            continue
        marks.append(
            {
                "kind": "polyline",
                "points": points,
                "width_m": LINE_WIDTH_M,
                "color": COLOR,
            }
        )
        side = front.get("friendly_side")
        if side in ("left", "right"):
            i = (len(points) - 1) // 2
            (ax, az), (bx, bz) = points[i], points[i + 1]
            length = math.hypot(bx - ax, bz - az) or 1.0
            # Left of travel, in (x north, z east): heading north
            # (dx > 0) the left is west (z < 0), so left = (dz, -dx).
            nx, nz = (bz - az) / length, -(bx - ax) / length
            if side == "right":
                nx, nz = -nx, -nz
            mx, mz = (ax + bx) / 2, (az + bz) / 2
            marks.append(
                _label(
                    "friendly",
                    mx + nx * FRONT_SIDE_LABEL_OFFSET_M,
                    mz + nz * FRONT_SIDE_LABEL_OFFSET_M,
                    own_color,
                )
            )
    labelled: set[tuple[str, str]] = set()
    for area in picture.get("areas") or []:
        if not isinstance(area, Mapping) or area.get("kind") not in colors:
            continue
        kind = str(area["kind"])
        points = _picture_points(area.get("outline"), f"{kind} area")
        if len(points) < 3:
            continue
        color = colors[kind]
        marks.append(
            {
                "kind": "polyline",
                "points": [*points, points[0]],
                "width_m": LINE_WIDTH_M,
                "color": color,
            }
        )
        entry = (kind, str(area.get("text", "")))
        if entry not in labelled:
            labelled.add(entry)
            cx = sum(p[0] for p in points) / len(points)
            cz = sum(p[1] for p in points) / len(points)
            marks.append(_label(_AREA_WORDS[kind], cx, cz, color))
    return marks


def draw_route(
    viewer_url: str,
    mission_short_key: str,
    terrain: str,
    marks: list[dict[str, object]],
    timeout_s: float = SEND_TIMEOUT_S,
) -> str:
    """The nav plan's sheet: `publish_sheet` named "FPL"."""
    return publish_sheet(
        viewer_url, mission_short_key, terrain, SHEET_NAME, marks, timeout_s
    )


def publish_sheet(
    viewer_url: str,
    mission_short_key: str,
    terrain: str,
    name: str,
    marks: list[dict[str, object]],
    timeout_s: float = SEND_TIMEOUT_S,
) -> str:
    """Create draft `name` for the mission, add `marks`, publish; returns
    the sheet id. A failure after the draft exists deletes it (best effort)
    so a refused sheet leaves no half-drawn draft behind. Raises
    `ChartRouteError` on any failure."""
    base = viewer_url.rstrip("/") + "/api/v1"
    created = _exchange(
        "POST",
        f"{base}/missions/{quote(mission_short_key, safe='')}/sheets",
        {"name": name, "terrain": terrain},
        timeout_s,
    )
    sheet_id = created.get("sheet_id")
    if not isinstance(sheet_id, str) or not sheet_id:
        raise ChartRouteError(f"create sheet gave no sheet_id: {created!r}")
    sheet_url = f"{base}/sheets/{quote(sheet_id, safe='')}"
    try:
        _exchange("POST", f"{sheet_url}/marks", {"marks": marks}, timeout_s)
        _exchange("POST", f"{sheet_url}/publish", {}, timeout_s)
    except ChartRouteError:
        try:
            _exchange("DELETE", sheet_url, None, timeout_s)
        except ChartRouteError:
            pass  # the viewer sweeps unpublished drafts itself (DRAFT_TTL_S)
        raise
    return sheet_id
