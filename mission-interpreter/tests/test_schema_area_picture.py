"""`schema.area_picture` -- the pilot's area entries (BL-B12, DCS World video
game add-on). Resolvers are fakes: names map to DCS `(x, z)`."""

from __future__ import annotations

import math

from schema.area_picture import (
    CIRCLE_VERTICES,
    KNOWN_ENEMY_POINT_RADIUS_M,
    AreaPicture,
    friendly_side,
    parse_box,
    picture_to_json,
    resolve_frontlines,
    split_entries,
)

POINTS = {
    "A": (0.0, 0.0),
    "B": (10_000.0, 0.0),  # 10 km north of A
    "C": (20_000.0, 5_000.0),
    "NAN": (math.nan, 0.0),
}
SQUARES = {
    "CU 5": ((0.0, 0.0), (0.0, 100.0), (100.0, 100.0), (100.0, 0.0)),
    "CU 5-8": ((0.0, 0.0), (0.0, 10.0), (10.0, 10.0), (10.0, 0.0)),
    "CU INF": ((0.0, 0.0), (0.0, math.inf), (1.0, 1.0)),
}


def point(text: str) -> tuple[float, float] | None:
    if text in POINTS:
        return POINTS[text]
    outline = SQUARES.get(text)
    if outline is None:
        return None
    return (
        sum(p[0] for p in outline) / len(outline),
        sum(p[1] for p in outline) / len(outline),
    )


def square(text: str) -> tuple[tuple[float, float], ...] | None:
    return SQUARES.get(text)


def test_split_entries_keeps_commas_inside_calls() -> None:
    assert split_entries("line(A, B); CU 5\n\n polygon(A,B,C) ") == [
        "line(A, B)",
        "CU 5",
        "polygon(A,B,C)",
    ]


def test_frontline_line_parses_points_in_order() -> None:
    lines, shapes, refusals = parse_box("frontline", "line(A, B, C)", point, square)
    assert lines == [((POINTS["A"], POINTS["B"], POINTS["C"]), "line(A, B, C)")]
    assert shapes == [] and refusals == []


def test_snail_in_line_is_its_centre_point() -> None:
    lines, _, _ = parse_box("frontline", "line(CU 5, A)", point, square)
    assert lines[0][0][0] == (50.0, 50.0)


def test_frontline_refuses_anything_but_line() -> None:
    _, _, refusals = parse_box(
        "frontline", "CU 5\npolygon(A, B, C)\nline(A)", point, square
    )
    assert [r.text for r in refusals] == ["CU 5", "polygon(A, B, C)", "line(A)"]


def test_bare_snail_is_area_of_that_square() -> None:
    _, shapes, refusals = parse_box("enemy", "CU 5", point, square)
    assert refusals == []
    assert shapes[0].kind == "enemy" and shapes[0].outline == SQUARES["CU 5"]


def test_area_call_marks_every_square() -> None:
    _, shapes, _ = parse_box("friendly", "area(CU 5, CU 5-8)", point, square)
    assert [s.outline for s in shapes] == [SQUARES["CU 5"], SQUARES["CU 5-8"]]


def test_polygon_needs_three_points() -> None:
    _, shapes, refusals = parse_box(
        "neutral", "polygon(A, B)\npolygon(A, B, C)", point, square
    )
    assert len(shapes) == 1 and shapes[0].outline == (
        POINTS["A"],
        POINTS["B"],
        POINTS["C"],
    )
    assert refusals[0].text == "polygon(A, B)"


def test_point_alone_is_circle_in_known_enemy_only() -> None:
    _, shapes, refusals = parse_box("known_enemy", "A", point, square)
    assert refusals == [] and len(shapes[0].outline) == CIRCLE_VERTICES
    assert all(
        math.isclose(math.hypot(x, z), KNOWN_ENEMY_POINT_RADIUS_M)
        for x, z in shapes[0].outline
    )
    _, shapes, refusals = parse_box("enemy", "A", point, square)
    assert shapes == [] and len(refusals) == 1


def test_bad_entry_refused_alone_rest_kept() -> None:
    _, shapes, refusals = parse_box(
        "enemy", "CU 5; nonsense; area(CU 5-8)", point, square
    )
    assert len(shapes) == 2
    assert [r.text for r in refusals] == ["nonsense"]


def test_line_in_area_box_refused() -> None:
    _, shapes, refusals = parse_box("enemy", "line(A, B)", point, square)
    assert shapes == [] and "Frontline" in refusals[0].reason


def test_non_finite_coordinates_refuse_the_entry() -> None:
    _, shapes, refusals = parse_box(
        "enemy", "polygon(A, B, NAN)\nCU INF", point, square
    )
    assert shapes == [] and len(refusals) == 2
    lines, _, refusals = parse_box("frontline", "line(A, NAN)", point, square)
    assert lines == [] and len(refusals) == 1


def test_oversize_box_refused() -> None:
    _, shapes, refusals = parse_box("enemy", "CU 5;" * 2000, point, square)
    assert shapes == [] and len(refusals) == 1


# Line from (0,0) north to (10000,0). DCS x north, z east: z > 0 is east,
# which is the right-hand side walking north.
LINE = ((0.0, 0.0), (10_000.0, 0.0))


def test_friendly_side_from_route_points() -> None:
    assert friendly_side(LINE, [(5000.0, -3000.0), (2000.0, -100.0)]) == "left"
    assert friendly_side(LINE, [(5000.0, 3000.0)]) == "right"


def test_points_past_the_ends_are_on_no_side() -> None:
    assert friendly_side(LINE, [(-5000.0, 3000.0), (15_000.0, -3000.0)]) is None


def test_disagreeing_points_give_no_side() -> None:
    assert friendly_side(LINE, [(5000.0, 3000.0), (5000.0, -3000.0)]) is None


def test_pilot_override_beats_route_points() -> None:
    lines = [(LINE, "line(A, B)")]
    (front,) = resolve_frontlines(lines, [(5000.0, 3000.0)], "left")
    assert front.friendly_side == "left"
    (front,) = resolve_frontlines(lines, [(5000.0, 3000.0)], None)
    assert front.friendly_side == "right"


def test_picture_json_shape() -> None:
    lines = [(LINE, "line(A, B)")]
    frontlines = resolve_frontlines(lines, [], None)
    _, shapes, _ = parse_box("enemy", "CU 5", point, square)
    data = picture_to_json(AreaPicture(frontlines=frontlines, areas=tuple(shapes)))
    assert data["frontlines"] == [
        {
            "points": [[0.0, 0.0], [10_000.0, 0.0]],
            "friendly_side": None,
            "text": "line(A, B)",
        }
    ]
    assert data["areas"] == [
        {"kind": "enemy", "outline": [list(p) for p in SQUARES["CU 5"]], "text": "CU 5"}
    ]
    assert AreaPicture().empty
