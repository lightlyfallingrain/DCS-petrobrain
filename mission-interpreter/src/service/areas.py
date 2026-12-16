"""The brief page's questions box, against one mission -- `plans/bl-b12-iff/
plan.md` Stage 1 (BL-B12). DCS World video game add-on; the areas are
simulated mission ground.

Two jobs, both read the mission file on demand (never stored separately):

- `drawn_rows` -- what the page offers besides the typed boxes: one row per
  filled colour the mission author drew (*"Red shaded area near Kafr Nubl:
  [enemy area]"*) and one per drawn line (*"frontline?"*), user round 8.
- `compile_areas` -- what **Send** does: the pilot's input document (typed
  boxes, drawn-row choices, an optional explicit frontline side) into an
  `AreaPicture` plus per-entry refusals, in the page's grid via the same
  MGRS/snail completion the Navigation plan uses (`nav_edit`), with WP0's
  MGRS as the shorthand context.

**Send never draws on the map** (user, 2026-12-16: *"Drawing on map from
briefing *requires* use to press button."*); this module only compiles.

The free-text box (plan Stage 3) is read by the model before this runs
(`synth.free_text_areas`); its checked entries arrive here as
`FreeTextRead` and go through the same parser as the typed boxes.
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

from coords import (
    mgrs_to_position,
    position_to_mgrs,
    position_to_snail,
    snail_cell_outline,
    snail_to_position,
)
from filter.crew_available import filter_crew_available
from miz.reader import read_miz
from miz.tree import Group, RawMission
from nav_edit.mgrs_input import complete_mgrs
from nav_edit.snail_input import complete_snail
from schema.area_picture import (
    AREA_BOXES,
    BOXES,
    MAX_BOX_CHARS,
    AreaKind,
    AreaPicture,
    AreaShape,
    EntryRefusal,
    FriendlySide,
    Point,
    parse_box,
    picture_to_json,
    resolve_frontlines,
)
from schema.build import find_ownship, find_ownship_side
from schema.territory import (
    candidate_legend_colours,
    colour_name,
    extract_territory,
)

#: Drawn-row choices (user round 8, 3). `"ignore"` drops the drawing.
DRAWN_AREA_CHOICES: tuple[str, ...] = (*AREA_BOXES, "ignore")
#: DCS route point `type` of a landing waypoint (U3: "last landing waypoint").
_LANDING_TYPE = "Land"
#: Protocol bounds on the input document -- untrusted HTTP input.
MAX_FREE_TEXT_CHARS = 4000
MAX_DRAWN_CHOICES = 200


class AreasInputError(ValueError):
    """The input document is malformed (not a per-entry refusal)."""


@dataclass(frozen=True, slots=True)
class FreeTextRead:
    """What the model made of the free-text box. `status` is `"read"`,
    `"empty"` (nothing typed) or `"not_read"` (the model could not answer;
    `reason` says why, and nothing from the text counts)."""

    status: str
    entries: Mapping[str, list[str]]
    refusals: list[dict[str, str]]
    reason: str | None = None


NO_FREE_TEXT = FreeTextRead("empty", {}, [])


@dataclass(frozen=True, slots=True)
class _Mission:
    theatre: str
    context_mgrs: str | None
    friendly_points: tuple[Point, ...]
    drawn_areas: tuple[tuple[str, tuple[Point, ...]], ...]  # (fill colour, outline)
    drawn_lines: tuple[tuple[Point, ...], ...]
    raw: RawMission


def _own_group(raw: RawMission) -> Group | None:
    own_side = find_ownship_side(raw)
    crew = filter_crew_available(raw, own_side)
    groups = [
        g for c in crew.coalitions for country in c.countries for g in country.groups
    ]
    match, _ = find_ownship(groups)
    return match.group if match is not None else None


def _friendly_points(group: Group | None) -> tuple[Point, ...]:
    """WP0, WP1 and the last landing waypoint (U3)."""
    if group is None or group.route is None:
        return ()
    points = group.route.points
    chosen = list(points[:2])
    landings = [p for p in points[2:] if p.type == _LANDING_TYPE]
    if landings:
        chosen.append(landings[-1])
    return tuple(
        (p.x, p.y) for p in chosen if math.isfinite(p.x) and math.isfinite(p.y)
    )


@lru_cache(maxsize=8)
def _load_mission(miz_path: str, mtime_ns: int) -> _Mission:
    raw = read_miz(miz_path)
    own_side = find_ownship_side(raw)
    group = _own_group(raw)
    friendly = _friendly_points(group)
    context = position_to_mgrs(raw.theatre, *friendly[0]) if friendly else None
    territory = extract_territory(raw, own_side)
    return _Mission(
        theatre=raw.theatre,
        context_mgrs=context,
        friendly_points=friendly,
        drawn_areas=tuple((a.fill_color, a.outline) for a in territory.areas),
        drawn_lines=tuple(line.points for line in territory.lines),
        raw=raw,
    )


def _mission(miz_path: Path) -> _Mission:
    return _load_mission(str(miz_path), miz_path.stat().st_mtime_ns)


def _point_resolver(mission: _Mission) -> Any:
    def resolve(text: str) -> Point | None:
        try:
            snail = complete_snail(text, mission.context_mgrs)
            if snail is not None:
                return snail_to_position(mission.theatre, snail)
            mgrs = complete_mgrs(text, mission.context_mgrs)
            if mgrs is not None:
                return mgrs_to_position(mission.theatre, mgrs)
        except ValueError:
            return None
        return None

    return resolve


def _square_resolver(mission: _Mission) -> Any:
    def resolve(text: str) -> tuple[Point, ...] | None:
        snail = complete_snail(text, mission.context_mgrs)
        if snail is None:
            return None
        try:
            return snail_cell_outline(mission.theatre, snail)
        except ValueError:
            return None

    return resolve


def _label(mission: _Mission, x: float, z: float) -> str | None:
    return position_to_snail(mission.theatre, x, z)


def drawn_rows(miz_path: Path) -> dict[str, Any]:
    """The page's drawn-area rows (one per distinct fill colour) and
    drawn-line rows (one per line, by index)."""
    mission = _mission(miz_path)
    own_side = find_ownship_side(mission.raw)
    areas = []
    for candidate in candidate_legend_colours(mission.raw, own_side):
        anchor = candidate.anchor
        areas.append(
            {
                "fill_color": candidate.fill_color,
                "colour": colour_name(candidate.fill_color),
                "near": candidate.nearest_label,
                "at": _label(mission, *anchor) if anchor is not None else None,
            }
        )
    lines = [
        {
            "index": index,
            "from": _label(mission, *points[0]),
            "to": _label(mission, *points[-1]),
        }
        for index, points in enumerate(mission.drawn_lines)
        if points
    ]
    return {"drawn_areas": areas, "drawn_lines": lines}


def _validate(doc: Any) -> dict[str, Any]:
    if not isinstance(doc, Mapping):
        raise AreasInputError("the areas document must be a JSON object")
    boxes = doc.get("boxes", {})
    if not isinstance(boxes, Mapping) or any(
        k not in BOXES or not isinstance(v, str) for k, v in boxes.items()
    ):
        raise AreasInputError(f"boxes must map {list(BOXES)} to text")
    free_text = doc.get("free_text", "")
    if not isinstance(free_text, str) or len(free_text) > MAX_FREE_TEXT_CHARS:
        raise AreasInputError(
            f"free_text must be text of at most {MAX_FREE_TEXT_CHARS} characters"
        )
    drawn_areas = doc.get("drawn_areas", {})
    if (
        not isinstance(drawn_areas, Mapping)
        or len(drawn_areas) > MAX_DRAWN_CHOICES
        or any(
            not isinstance(k, str) or v not in DRAWN_AREA_CHOICES
            for k, v in drawn_areas.items()
        )
    ):
        raise AreasInputError(
            f"drawn_areas must map fill colours to one of {DRAWN_AREA_CHOICES}"
        )
    drawn_lines = doc.get("drawn_lines", {})
    if (
        not isinstance(drawn_lines, Mapping)
        or len(drawn_lines) > MAX_DRAWN_CHOICES
        or any(
            not isinstance(k, str) or not isinstance(v, bool)
            for k, v in drawn_lines.items()
        )
    ):
        raise AreasInputError("drawn_lines must map line indexes to true/false")
    side = doc.get("frontline_side")
    if side not in (None, "left", "right"):
        raise AreasInputError("frontline_side must be left, right or null")
    return {
        "boxes": {k: boxes.get(k, "") for k in BOXES},
        "free_text": free_text,
        "drawn_areas": dict(drawn_areas),
        "drawn_lines": dict(drawn_lines),
        "frontline_side": side,
    }


def validate_areas(doc: Any) -> dict[str, Any]:
    """The normalised input document; raises `AreasInputError`."""
    return _validate(doc)


def compile_areas(
    miz_path: Path, doc: Any, free_text: FreeTextRead = NO_FREE_TEXT
) -> dict[str, Any]:
    """Send: the stored areas document -- the normalised `input`, the
    compiled `picture` (body-layer's wire shape), the `refusals`,
    `side_unknown` (a frontline whose friendly side could not be decided:
    the page asks) and `free_text_read` (what the model's reading added,
    for the page). Raises `AreasInputError` on a malformed document."""
    clean = _validate(doc)
    mission = _mission(miz_path)
    resolve_point = _point_resolver(mission)
    resolve_square = _square_resolver(mission)

    lines: list[tuple[tuple[Point, ...], str]] = []
    shapes: list[AreaShape] = []
    refusals: list[EntryRefusal] = []
    for box in BOXES:
        box_lines, box_shapes, box_refusals = parse_box(
            box, clean["boxes"][box], resolve_point, resolve_square
        )
        lines.extend(box_lines)
        shapes.extend(box_shapes)
        refusals.extend(box_refusals)

    accepted: list[dict[str, str]] = []
    text_refusals = list(free_text.refusals)
    for box in BOXES:
        entries = free_text.entries.get(box, [])
        if not entries:
            continue
        joined = "\n".join(entries)
        box_lines, box_shapes, box_refusals = parse_box(
            box, joined, resolve_point, resolve_square
        )
        lines.extend(
            (points, f"from your text: {label}") for points, label in box_lines
        )
        shapes.extend(
            AreaShape(shape.kind, shape.outline, f"from your text: {shape.text}")
            for shape in box_shapes
        )
        refused = {r.text for r in box_refusals}
        text_refusals.extend(
            {"box": r.box, "text": r.text, "reason": r.reason} for r in box_refusals
        )
        if len(joined) > MAX_BOX_CHARS:
            # `parse_box` refused the whole box (its refusal names only the
            # first 60 characters), so nothing in it was read.
            continue
        accepted.extend(
            {"box": box, "text": entry} for entry in entries if entry not in refused
        )

    for fill_color, outline in mission.drawn_areas:
        choice = clean["drawn_areas"].get(fill_color)
        if choice in AREA_BOXES:
            kind: AreaKind = choice
            shapes.append(
                AreaShape(kind, outline, f"drawn {colour_name(fill_color)} area")
            )
    for index, points in enumerate(mission.drawn_lines):
        if clean["drawn_lines"].get(str(index)) is True and len(points) >= 2:
            lines.append((points, f"drawn line {index + 1}"))

    side: FriendlySide | None = clean["frontline_side"]
    frontlines = resolve_frontlines(lines, mission.friendly_points, side)
    picture = AreaPicture(frontlines=frontlines, areas=tuple(shapes))
    return {
        "input": clean,
        "picture": picture_to_json(picture),
        "refusals": [
            {"box": r.box, "text": r.text, "reason": r.reason} for r in refusals
        ],
        "side_unknown": any(f.friendly_side is None for f in frontlines),
        "free_text_read": {
            "status": free_text.status,
            "reason": free_text.reason,
            "entries": accepted,
            "refusals": text_refusals,
            # The model's checked answer, kept so a re-Send with the same
            # text does not ask the model again.
            "model_entries": {k: list(v) for k, v in free_text.entries.items()},
            "model_refusals": list(free_text.refusals),
        },
    }
