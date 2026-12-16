"""`FilledArea`/`TerritoryLine`/`Territory`: the drawing-derived territory
data Petrovich holds -- `plans/mi-briefing-reading/plan.md` Stage 6,
amended 2026-12-07 (U5, user verbatim: "carry the shapes, they are
necessary").

Reads `mission.drawings.layers` directly off `RawMission.raw` (that field
is never given its own `miz.tree` dataclass -- see that module's
docstring) rather than through `filter.crew_available`/`world_enrich`:
this data never carries a position Petrovich couldn't see on his own
F10 map legend-wise, so it is not an author-only-knowledge boundary
`crew_available.py` needs to filter the way it filters units.

**Scope: `Common` plus the player's own coalition's named layer, visible
objects only** (U2, "as recommended") -- `objects_in_scope`.

**Colour format is `RRGGBBAA` (alpha last byte), confirmed from real
drawing bytes** (`mission-interpreter/research/
2026-12-07-briefing-fields-real-bytes.md`, third pass). A filled area is
a `Polygon` (`rect`/`free`) whose `fillColorString`'s alpha byte is
non-zero -- a present-but-fully-transparent fill (the sample's one
reference rectangle) is not a territory marker and must not produce a
spurious legend question.

**`oval` is read but never emitted** -- a genuinely different primitive
(centre + two radii) from a polygon outline; no sample mission needs a
filled oval yet (the plan's Risks section names this a known gap, not a
guessed ellipse-to-polygon approximation).

**Geometry only here -- the legend join happens in `player_intent.main.
interpret()`**, after the console has collected every legend answer
(`join_legend_answers`), so this module never needs to know about
`schema.understanding.PlayerAnswer`/`Tagged` at all (avoids a circular
import: `schema.understanding` imports `Territory` from here)."""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass, replace
from typing import Any

from miz.tree import RawMission

#: `RawMission.raw["drawings"]["layers"][*]["name"]` values, confirmed
#: real (`research/2026-12-07-briefing-fields-real-bytes.md`): every
#: filled/line drawing object also carries every coalition the mission
#: author put it on ... and the player's own coalition's layer name does
#: **not** match `miz.tree.Coalition.side` byte-for-byte -- it is
#: capitalised and `"neutrals"` (plural, `Coalition.side`'s own spelling)
#: maps to the singular `"Neutral"` layer name.
_SIDE_TO_LAYER_NAME: dict[str, str] = {
    "red": "Red",
    "blue": "Blue",
    "neutrals": "Neutral",
}
_COMMON_LAYER_NAME = "Common"

#: Shared with `player_intent.questions` so a legend `Question.id` and
#: this module's own join both agree on the same prefix without either
#: side hand-copying the string.
LEGEND_QUESTION_ID_PREFIX = "territory_legend:"


@dataclass(frozen=True, slots=True)
class FilledArea:
    """One filled `Polygon` (`rect`/`free`) in scope, non-zero fill alpha.
    `outline` is absolute DCS map `(x, y)` coordinates, in order.
    `legend` is `None` until `join_legend_answers` fills it in from the
    pilot's console answer for this `fill_color` -- or permanently, if
    that colour was never asked about (see the plan's U5 amendment and
    `plan-alignment.md`'s open question on what a future consumer should
    read `legend is None` as)."""

    outline: tuple[tuple[float, float], ...]
    fill_color: str
    legend: str | None


@dataclass(frozen=True, slots=True)
class TerritoryLine:
    """One `Line` in scope -- carried uncaptioned (a `Line` has no
    `fillColorString` at all, so the legend question never asks about
    one, see module docstring)."""

    points: tuple[tuple[float, float], ...]
    closed: bool


@dataclass(frozen=True, slots=True)
class Territory:
    areas: tuple[FilledArea, ...]
    lines: tuple[TerritoryLine, ...]


@dataclass(frozen=True, slots=True)
class LegendColourCandidate:
    """One distinct, in-scope, non-zero-alpha fill colour -- what
    `player_intent.questions._detect_legend_questions` needs to ask one
    question per colour. `nearest_label` is the nearest in-scope
    `TextBox`'s own text, by planar distance from the first matching
    area's outline centroid -- `None` if no `TextBox` is in scope at
    all. `anchor` is that centroid (DCS x, z; `None` if the outline could
    not be read); `mgrs` is its MGRS grid reference, filled in from the
    world-model by the caller (`player_intent.main.interpret`), since a
    label alone does not say where the area is (user, 2026-12-07)."""

    fill_color: str
    nearest_label: str | None
    anchor: tuple[float, float] | None = None
    mgrs: str | None = None


def _finite_float(value: Any) -> float | None:
    """Mirrors `miz/reader.py`'s own `_finite_float` -- every float parsed
    from this untrusted `.miz` drawing content is checked for being
    finite where it enters (root `CLAUDE.md`, "Sane values, always").
    Duplicated rather than imported: that function is private to
    `miz.reader`, and this module reads raw drawing dicts directly
    rather than through a `miz.tree` dataclass."""
    if value is None or isinstance(value, bool):
        return None
    if not isinstance(value, (int, float)):
        return None
    parsed = float(value)
    return parsed if math.isfinite(parsed) else None


def _ordered(value: Any) -> list[Any]:
    """The vendored Lua parser returns a DCS array (`[1]`, `[2]`, ...) as
    a plain `dict` keyed by `int`, not a Python `list` -- mirrors
    `miz/reader.py`'s own `_as_ordered_list` for the same raw-dict shape,
    duplicated for the same reason as `_finite_float` above."""
    if isinstance(value, list):
        return value
    if isinstance(value, dict):
        return [value[key] for key in sorted(value.keys())]
    return []


def _alpha_byte(color: Any) -> int | None:
    """The last byte of a `"0xRRGGBBAA"` colour string -- `None` if
    `color` isn't a well-formed 8-hex-digit `"0x..."` string."""
    if not isinstance(color, str):
        return None
    text = color[2:] if color.lower().startswith("0x") else color
    if len(text) != 8:
        return None
    try:
        return int(text[6:8], 16)
    except ValueError:
        return None


def objects_in_scope(
    mission: RawMission, own_side: str | None
) -> tuple[Mapping[str, Any], ...]:
    """Every `visible: True` drawing object on the `Common` layer plus
    the player's own coalition's named layer (U2, "as recommended") --
    `own_side=None` means only `Common` is in scope (no own-coalition
    layer resolved)."""
    drawings = mission.raw.get("drawings")
    if not isinstance(drawings, dict):
        return ()
    layers_raw = drawings.get("layers")
    allowed_names = {_COMMON_LAYER_NAME}
    own_layer_name = _SIDE_TO_LAYER_NAME.get(own_side) if own_side is not None else None
    if own_layer_name is not None:
        allowed_names.add(own_layer_name)

    objects: list[Mapping[str, Any]] = []
    for layer in _ordered(layers_raw):
        if not isinstance(layer, dict) or layer.get("name") not in allowed_names:
            continue
        for obj in _ordered(layer.get("objects")):
            if isinstance(obj, dict) and obj.get("visible") is True:
                objects.append(obj)
    return tuple(objects)


def _relative_points_absolute(
    obj: Mapping[str, Any], map_x: float, map_y: float
) -> tuple[tuple[float, float], ...] | None:
    """`obj["points"]` entries are `{x, y}` offsets relative to `(map_x,
    map_y)` (real-bytes-confirmed, both `free` polygons and `Line`s --
    see module docstring). `None` (the whole shape dropped, never a
    partial outline) if `points` is missing or any single point is
    missing/non-finite -- "Sane values, always" extends to not emitting a
    geometrically broken shape."""
    points_raw = obj.get("points")
    if not isinstance(points_raw, dict):
        return None
    absolute: list[tuple[float, float]] = []
    for point in _ordered(points_raw):
        if not isinstance(point, dict):
            return None
        px = _finite_float(point.get("x"))
        py = _finite_float(point.get("y"))
        if px is None or py is None:
            return None
        absolute.append((map_x + px, map_y + py))
    return tuple(absolute) if absolute else None


def _rect_corners(
    map_x: float, map_y: float, width: float, height: float, angle_deg: float
) -> tuple[tuple[float, float], ...]:
    """Four corners of a `rect` polygon, centred on `(map_x, map_y)`,
    rotated by `angle_deg` degrees. **Untested against a non-zero
    `angle_deg` on real data** -- the one `rect` object in the sample
    mission has `angle: 0` (plan Risks section); a synthetic fixture with
    a non-zero angle exercises the rotation formula instead (see
    `tests/test_schema_territory.py`)."""
    half_w = width / 2.0
    half_h = height / 2.0
    angle_rad = math.radians(angle_deg)
    cos_a, sin_a = math.cos(angle_rad), math.sin(angle_rad)
    corners = []
    for dx, dy in (
        (-half_w, -half_h),
        (half_w, -half_h),
        (half_w, half_h),
        (-half_w, half_h),
    ):
        rotated_x = dx * cos_a - dy * sin_a
        rotated_y = dx * sin_a + dy * cos_a
        corners.append((map_x + rotated_x, map_y + rotated_y))
    return tuple(corners)


def _polygon_outline(
    obj: Mapping[str, Any], mode: str
) -> tuple[tuple[float, float], ...] | None:
    """`None` for `oval` (never emitted, see module docstring) or any
    missing/non-finite required field."""
    map_x = _finite_float(obj.get("mapX"))
    map_y = _finite_float(obj.get("mapY"))
    if map_x is None or map_y is None:
        return None
    if mode == "free":
        return _relative_points_absolute(obj, map_x, map_y)
    if mode == "rect":
        width = _finite_float(obj.get("width"))
        height = _finite_float(obj.get("height"))
        angle = _finite_float(obj.get("angle"))
        if width is None or height is None or angle is None:
            return None
        return _rect_corners(map_x, map_y, width, height, angle)
    return None  # "oval", or an unrecognised polygonMode.


def _is_filled_polygon(obj: Mapping[str, Any]) -> bool:
    if obj.get("primitiveType") != "Polygon":
        return False
    mode = obj.get("polygonMode")
    if mode not in ("rect", "free"):
        return False
    alpha = _alpha_byte(obj.get("fillColorString"))
    return alpha is not None and alpha != 0


def extract_territory(mission: RawMission, own_side: str | None) -> Territory:
    """Geometry only -- every `FilledArea.legend` is `None`;
    `join_legend_answers` fills it in once the console has answers. A
    mission with no drawings in scope yields an empty `Territory` (plan
    Stage 6 test), never an error."""
    areas: list[FilledArea] = []
    lines: list[TerritoryLine] = []
    for obj in objects_in_scope(mission, own_side):
        primitive = obj.get("primitiveType")
        if primitive == "Polygon":
            mode = obj.get("polygonMode")
            if not isinstance(mode, str) or not _is_filled_polygon(obj):
                continue
            outline = _polygon_outline(obj, mode)
            if outline is None:
                continue
            fill_color = obj.get("fillColorString")
            if not isinstance(fill_color, str):
                continue
            areas.append(
                FilledArea(outline=outline, fill_color=fill_color, legend=None)
            )
        elif primitive == "Line":
            map_x = _finite_float(obj.get("mapX"))
            map_y = _finite_float(obj.get("mapY"))
            if map_x is None or map_y is None:
                continue
            points = _relative_points_absolute(obj, map_x, map_y)
            if points is None:
                continue
            lines.append(
                TerritoryLine(points=points, closed=bool(obj.get("closed", False)))
            )
    return Territory(areas=tuple(areas), lines=tuple(lines))


def _centroid(points: tuple[tuple[float, float], ...]) -> tuple[float, float] | None:
    if not points:
        return None
    sum_x = sum(p[0] for p in points)
    sum_y = sum(p[1] for p in points)
    count = len(points)
    return sum_x / count, sum_y / count


def _nearest_label(
    x: float, y: float, text_objects: list[Mapping[str, Any]]
) -> str | None:
    best_label: str | None = None
    best_distance: float | None = None
    for obj in text_objects:
        label_x = _finite_float(obj.get("mapX"))
        label_y = _finite_float(obj.get("mapY"))
        text = obj.get("text")
        if label_x is None or label_y is None:
            continue
        if not isinstance(text, str) or not text.strip():
            continue
        distance = math.hypot(label_x - x, label_y - y)
        if best_distance is None or distance < best_distance:
            best_distance = distance
            best_label = text.strip()
    return best_label


def candidate_legend_colours(
    mission: RawMission, own_side: str | None
) -> tuple[LegendColourCandidate, ...]:
    """One `LegendColourCandidate` per distinct, in-scope, non-zero-alpha
    fill colour -- the data `player_intent.questions._detect_legend_
    questions` needs. Order follows first appearance among in-scope
    objects, for a deterministic question order."""
    objects = objects_in_scope(mission, own_side)
    text_objects = [o for o in objects if o.get("primitiveType") == "TextBox"]

    anchors: dict[str, tuple[float, float] | None] = {}
    order: list[str] = []
    for obj in objects:
        mode = obj.get("polygonMode")
        if not isinstance(mode, str) or not _is_filled_polygon(obj):
            continue
        fill_color = obj.get("fillColorString")
        if not isinstance(fill_color, str) or fill_color in anchors:
            continue
        outline = _polygon_outline(obj, mode)
        anchors[fill_color] = _centroid(outline) if outline is not None else None
        order.append(fill_color)

    candidates: list[LegendColourCandidate] = []
    for fill_color in order:
        anchor = anchors[fill_color]
        label = (
            _nearest_label(anchor[0], anchor[1], text_objects)
            if anchor is not None
            else None
        )
        candidates.append(
            LegendColourCandidate(
                fill_color=fill_color, nearest_label=label, anchor=anchor
            )
        )
    return tuple(candidates)


def join_legend_answers(
    territory: Territory, legend_answers: Mapping[str, str]
) -> Territory:
    """`legend_answers` maps `fill_color -> the pilot's console answer`
    (built by `player_intent.main.interpret` from `understanding.
    player_intent`, keyed by stripping `LEGEND_QUESTION_ID_PREFIX` off
    each `PlayerAnswer.question_id`). An area whose colour was never
    asked about (or never answered) gets `legend: None` rather than
    blocking the build -- see this module's `FilledArea` docstring."""
    areas = tuple(
        replace(area, legend=legend_answers.get(area.fill_color))
        for area in territory.areas
    )
    return replace(territory, areas=areas)


#: Basic colour names the pilot would use looking at the F10 map, by
#: RGB. Black is "grey": a drawing's fill is always see-through on the
#: map, and see-through black reads as grey shading.
_COLOUR_NAMES: tuple[tuple[str, tuple[int, int, int]], ...] = (
    ("red", (255, 0, 0)),
    ("red", (128, 0, 0)),
    ("green", (0, 128, 0)),
    ("green", (0, 255, 0)),
    ("blue", (0, 0, 255)),
    ("blue", (0, 0, 128)),
    ("light blue", (0, 255, 255)),
    ("yellow", (255, 255, 0)),
    ("orange", (255, 165, 0)),
    ("purple", (128, 0, 128)),
    ("pink", (255, 0, 255)),
    ("brown", (139, 69, 19)),
    ("white", (255, 255, 255)),
    ("grey", (128, 128, 128)),
    ("grey", (0, 0, 0)),
)


def colour_name(colour: str) -> str:
    """A DCS drawing colour (`"0xRRGGBBAA"`) as the plain colour word a
    pilot would use -- the nearest `_COLOUR_NAMES` entry by RGB distance;
    opacity is ignored. The raw string itself when it does not parse.
    User, 2026-12-07: a hex code in the legend question meant nothing
    ("I cannot know what "0x00000032" means here"); wording is just
    "<colour> shaded area" and near what."""
    text = colour[2:] if colour.lower().startswith("0x") else colour
    if len(text) != 8:
        return colour
    try:
        r, g, b = (int(text[i : i + 2], 16) for i in (0, 2, 4))
    except ValueError:
        return colour
    return min(
        _COLOUR_NAMES,
        key=lambda entry: sum((c - e) ** 2 for c, e in zip((r, g, b), entry[1])),
    )[0]
