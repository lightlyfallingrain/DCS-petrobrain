"""Tests for `schema.territory` -- `plans/mi-briefing-reading/plan.md`
Stage 6 (U5, "carry the shapes, they are necessary").

Hand-built `RawMission`s carrying a synthetic `drawings` dict (the real
shape, field names real-bytes-confirmed against Flaming Aleppo --
`mission-interpreter/research/2026-12-07-briefing-fields-real-bytes.md`,
third pass) -- mirrors `test_schema_briefing_facts.py`'s own
hand-built-`RawMission` precedent rather than depending on the gitignored
real sample for the core logic. One skip-guarded real-sample test proves
the real file's own three distinct, non-zero-alpha fill colours and the
reference rectangle's correct exclusion.
"""

from __future__ import annotations

import pytest
from conftest import REAL_FLAMING_ALEPPO_MIZ_PATH

from miz.reader import read_miz
from miz.tree import BriefingText, RawMission
from schema.territory import (
    LEGEND_QUESTION_ID_PREFIX,
    candidate_legend_colours,
    extract_territory,
    join_legend_answers,
    objects_in_scope,
)

_EMPTY_BRIEFING = BriefingText(
    description_text=None,
    description_blue_task=None,
    description_red_task=None,
    description_neutrals_task=None,
    sortie=None,
)


def _mission_with_drawings(layers: list[dict[str, object]]) -> RawMission:
    return RawMission(
        theatre="TestTheatre",
        date={},
        weather={},
        coalitions=(),
        trigger_zones=(),
        trigger_rules=(),
        briefing=_EMPTY_BRIEFING,
        kneeboard_images=(),
        briefing_images={},
        trig_raw={},
        raw={"drawings": {"layers": layers}},
    )


def _common_layer(objects: list[dict[str, object]]) -> dict[str, object]:
    return {"name": "Common", "visible": True, "objects": objects}


def _free_polygon(
    name: str, map_x: float, map_y: float, points: list[tuple[float, float]], fill: str
) -> dict[str, object]:
    return {
        "visible": True,
        "primitiveType": "Polygon",
        "polygonMode": "free",
        "name": name,
        "mapX": map_x,
        "mapY": map_y,
        "fillColorString": fill,
        "colorString": "0x000000ff",
        "points": {i + 1: {"x": x, "y": y} for i, (x, y) in enumerate(points)},
    }


def _rect_polygon(
    name: str,
    map_x: float,
    map_y: float,
    width: float,
    height: float,
    angle: float,
    fill: str,
) -> dict[str, object]:
    return {
        "visible": True,
        "primitiveType": "Polygon",
        "polygonMode": "rect",
        "name": name,
        "mapX": map_x,
        "mapY": map_y,
        "width": width,
        "height": height,
        "angle": angle,
        "fillColorString": fill,
        "colorString": "0x000000ff",
    }


def _oval_polygon(
    name: str, map_x: float, map_y: float, fill: str
) -> dict[str, object]:
    return {
        "visible": True,
        "primitiveType": "Polygon",
        "polygonMode": "oval",
        "name": name,
        "mapX": map_x,
        "mapY": map_y,
        "r1": 100.0,
        "r2": 120.0,
        "angle": 0,
        "fillColorString": fill,
        "colorString": "0x000000ff",
    }


def _line(
    name: str,
    map_x: float,
    map_y: float,
    points: list[tuple[float, float]],
    closed: bool,
) -> dict[str, object]:
    return {
        "visible": True,
        "primitiveType": "Line",
        "name": name,
        "mapX": map_x,
        "mapY": map_y,
        "closed": closed,
        "colorString": "0x000000ff",
        "points": {i + 1: {"x": x, "y": y} for i, (x, y) in enumerate(points)},
    }


def _text_box(
    name: str, map_x: float, map_y: float, text: str, visible: bool = True
) -> dict[str, object]:
    return {
        "visible": visible,
        "primitiveType": "TextBox",
        "name": name,
        "mapX": map_x,
        "mapY": map_y,
        "text": text,
    }


# -- objects_in_scope -------------------------------------------------


def test_objects_in_scope_includes_common_and_own_coalition_layer() -> None:
    red_obj = _text_box("Red label", 0, 0, "Red only")
    common_obj = _text_box("Common label", 0, 0, "Common")
    blue_obj = _text_box("Blue label", 0, 0, "Blue only")
    mission = _mission_with_drawings(
        [
            {"name": "Red", "visible": True, "objects": [red_obj]},
            {"name": "Blue", "visible": True, "objects": [blue_obj]},
            _common_layer([common_obj]),
        ]
    )

    in_scope = objects_in_scope(mission, "red")

    texts = {obj["text"] for obj in in_scope}
    assert texts == {"Red only", "Common"}


def test_objects_in_scope_with_no_own_side_is_common_only() -> None:
    red_obj = _text_box("Red label", 0, 0, "Red only")
    common_obj = _text_box("Common label", 0, 0, "Common")
    mission = _mission_with_drawings(
        [
            {"name": "Red", "visible": True, "objects": [red_obj]},
            _common_layer([common_obj]),
        ]
    )

    in_scope = objects_in_scope(mission, None)

    assert {obj["text"] for obj in in_scope} == {"Common"}


def test_objects_in_scope_excludes_hidden_objects() -> None:
    hidden = _text_box("Hidden", 0, 0, "Hidden text", visible=False)
    visible = _text_box("Visible", 0, 0, "Visible text")
    mission = _mission_with_drawings([_common_layer([hidden, visible])])

    in_scope = objects_in_scope(mission, None)

    assert {obj["text"] for obj in in_scope} == {"Visible text"}


def test_no_drawings_at_all_yields_no_objects_in_scope() -> None:
    mission = RawMission(
        theatre="TestTheatre",
        date={},
        weather={},
        coalitions=(),
        trigger_zones=(),
        trigger_rules=(),
        briefing=_EMPTY_BRIEFING,
        kneeboard_images=(),
        briefing_images={},
        trig_raw={},
        raw={},
    )

    assert objects_in_scope(mission, "red") == ()


# -- extract_territory --------------------------------------------------


def test_free_polygon_outline_is_absolute_from_relative_points() -> None:
    polygon = _free_polygon(
        "Area-1",
        1000.0,
        2000.0,
        [(0.0, 0.0), (100.0, 0.0), (100.0, 100.0)],
        "0xff000028",
    )
    mission = _mission_with_drawings([_common_layer([polygon])])

    territory = extract_territory(mission, None)

    assert len(territory.areas) == 1
    area = territory.areas[0]
    assert area.fill_color == "0xff000028"
    assert area.legend is None
    assert area.outline == (
        (1000.0, 2000.0),
        (1100.0, 2000.0),
        (1100.0, 2100.0),
    )


def test_rect_polygon_outline_at_zero_angle_matches_axis_aligned_corners() -> None:
    rect = _rect_polygon("Rect-1", 1000.0, 2000.0, 200.0, 100.0, 0.0, "0xffff0028")
    mission = _mission_with_drawings([_common_layer([rect])])

    territory = extract_territory(mission, None)

    assert len(territory.areas) == 1
    outline = set(territory.areas[0].outline)
    assert outline == {
        (900.0, 1950.0),
        (1100.0, 1950.0),
        (1100.0, 2050.0),
        (900.0, 2050.0),
    }


def test_rect_polygon_outline_rotated_90_degrees() -> None:
    """A synthetic fixture exercising the rotation formula against a
    non-zero `angle` -- the real sample's one `rect` object has
    `angle: 0` (plan Risks section), so this is the only coverage the
    rotation math gets."""
    rect = _rect_polygon("Rect-2", 0.0, 0.0, 200.0, 100.0, 90.0, "0xffff0028")
    mission = _mission_with_drawings([_common_layer([rect])])

    territory = extract_territory(mission, None)

    outline = territory.areas[0].outline
    # Rotated 90 degrees, the half-width/half-height swap axes.
    xs = sorted(round(x, 3) for x, _ in outline)
    ys = sorted(round(y, 3) for _, y in outline)
    assert xs == [-50.0, -50.0, 50.0, 50.0]
    assert ys == [-100.0, -100.0, 100.0, 100.0]


def test_oval_is_read_but_never_emitted() -> None:
    oval = _oval_polygon("Oval-1", 0.0, 0.0, "0xffff0028")
    mission = _mission_with_drawings([_common_layer([oval])])

    territory = extract_territory(mission, None)

    assert territory.areas == ()


def test_zero_alpha_fill_is_excluded() -> None:
    """The reference-rectangle case: a present `fillColorString` whose
    alpha byte is `0x00` is not a territory marker."""
    rect = _rect_polygon("Reference", 0.0, 0.0, 100.0, 100.0, 0.0, "0xff000000")
    mission = _mission_with_drawings([_common_layer([rect])])

    territory = extract_territory(mission, None)

    assert territory.areas == ()


def test_line_is_carried_as_uncaptioned_territory_line() -> None:
    line = _line("Line-1", 1000.0, 2000.0, [(0.0, 0.0), (500.0, 0.0)], False)
    mission = _mission_with_drawings([_common_layer([line])])

    territory = extract_territory(mission, None)

    assert territory.areas == ()
    assert len(territory.lines) == 1
    assert territory.lines[0].points == ((1000.0, 2000.0), (1500.0, 2000.0))
    assert territory.lines[0].closed is False


def test_hidden_label_never_becomes_a_nearest_label_candidate() -> None:
    polygon = _free_polygon("Area-1", 0.0, 0.0, [(0.0, 0.0), (10.0, 0.0)], "0xff000028")
    hidden_label = _text_box("Hidden", 1.0, 1.0, "Hidden Army", visible=False)
    visible_label = _text_box("Visible", 1000.0, 1000.0, "Far Outpost")
    mission = _mission_with_drawings(
        [_common_layer([polygon, hidden_label, visible_label])]
    )

    candidates = candidate_legend_colours(mission, None)

    assert len(candidates) == 1
    assert candidates[0].nearest_label == "Far Outpost"


def test_mission_with_no_drawings_yields_empty_territory_and_no_candidates() -> None:
    mission = RawMission(
        theatre="TestTheatre",
        date={},
        weather={},
        coalitions=(),
        trigger_zones=(),
        trigger_rules=(),
        briefing=_EMPTY_BRIEFING,
        kneeboard_images=(),
        briefing_images={},
        trig_raw={},
        raw={},
    )

    territory = extract_territory(mission, None)
    candidates = candidate_legend_colours(mission, None)

    assert territory.areas == ()
    assert territory.lines == ()
    assert candidates == ()


def test_non_finite_point_drops_the_whole_shape() -> None:
    """Sane values, always: a non-finite point degrades the whole shape
    to absent rather than emitting a partial outline."""
    polygon = _free_polygon(
        "Area-1", 0.0, 0.0, [(0.0, 0.0), (float("nan"), 5.0)], "0xff000028"
    )
    mission = _mission_with_drawings([_common_layer([polygon])])

    territory = extract_territory(mission, None)

    assert territory.areas == ()


# -- candidate_legend_colours / join_legend_answers ---------------------


def test_candidate_legend_colours_deduplicates_by_fill_color() -> None:
    first = _free_polygon("A", 0.0, 0.0, [(0.0, 0.0), (10.0, 0.0)], "0xff000028")
    second = _free_polygon("B", 500.0, 500.0, [(0.0, 0.0), (10.0, 0.0)], "0xff000028")
    mission = _mission_with_drawings([_common_layer([first, second])])

    candidates = candidate_legend_colours(mission, None)

    assert len(candidates) == 1


def test_join_legend_answers_matches_by_fill_color() -> None:
    polygon = _free_polygon("A", 0.0, 0.0, [(0.0, 0.0), (10.0, 0.0)], "0xff000028")
    other = _free_polygon("B", 0.0, 0.0, [(0.0, 0.0), (10.0, 0.0)], "0x0080001e")
    mission = _mission_with_drawings([_common_layer([polygon, other])])
    territory = extract_territory(mission, None)

    joined = join_legend_answers(territory, {"0xff000028": "enemy-held"})

    by_color = {area.fill_color: area.legend for area in joined.areas}
    assert by_color["0xff000028"] == "enemy-held"
    assert by_color["0x0080001e"] is None


def test_legend_question_id_prefix_round_trips() -> None:
    assert f"{LEGEND_QUESTION_ID_PREFIX}0xff000028".startswith(
        LEGEND_QUESTION_ID_PREFIX
    )


# -- real sample (skip-guarded) ------------------------------------------


@pytest.mark.skipif(
    not REAL_FLAMING_ALEPPO_MIZ_PATH.exists(),
    reason="real third-party sample mission not present in this checkout",
)
def test_real_flaming_aleppo_three_filled_colours_and_excluded_reference() -> None:
    raw = read_miz(REAL_FLAMING_ALEPPO_MIZ_PATH)

    candidates = candidate_legend_colours(raw, "red")
    territory = extract_territory(raw, "red")

    colours = {c.fill_color for c in candidates}
    assert {"0xff000028", "0x00800028", "0xffff0028"} <= colours
    assert "0xff000000" not in colours
    assert len(territory.areas) >= 3
    assert len(territory.lines) == 2
    assert all(area.fill_color != "0xff000000" for area in territory.areas)
