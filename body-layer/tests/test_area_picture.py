"""`belief.area_picture` -- the pilot's front and areas (BL-B12; DCS World
video game add-on). DCS `x` north, `z` east."""

from __future__ import annotations

import math

import pytest

from belief.area_picture import (
    AreaPicture,
    area_at,
    border_distance_m,
    in_known_enemy,
    parse_area_picture,
)

# A front from 0 to 10 km north along z = 0; friendly on its left (west).
FRONT = {"points": [[0, 0], [10_000, 0]], "friendly_side": "left", "text": "f"}


def square(x0: float, z0: float, size: float) -> list[list[float]]:
    return [[x0, z0], [x0, z0 + size], [x0 + size, z0 + size], [x0 + size, z0]]


def test_empty_picture_answers_nothing() -> None:
    picture = parse_area_picture(None)
    assert picture.empty
    assert area_at(picture, 0, 0) is None and border_distance_m(picture, 0, 0) is None


def test_frontline_sides_and_no_side_past_the_ends() -> None:
    picture = parse_area_picture({"frontlines": [FRONT], "areas": []})
    assert area_at(picture, 5000, -3000) == "friendly"
    assert area_at(picture, 5000, 3000) == "enemy"
    assert area_at(picture, -2000, 3000) is None
    assert area_at(picture, 12_000, -3000) is None
    assert border_distance_m(picture, 5000, 1500) == pytest.approx(1500)


def test_unknown_friendly_side_gives_no_side() -> None:
    front = dict(FRONT, friendly_side=None)
    assert area_at(parse_area_picture({"frontlines": [front]}), 5000, 3000) is None


def test_area_beats_line() -> None:
    picture = parse_area_picture(
        {
            "frontlines": [FRONT],
            "areas": [{"kind": "enemy", "outline": square(4000, -4000, 2000)}],
        }
    )
    assert area_at(picture, 5000, -3000) == "enemy"  # pocket behind the line


def test_known_enemy_beats_enemy_area_other_overlaps_give_nothing() -> None:
    picture = parse_area_picture(
        {
            "areas": [
                {"kind": "enemy", "outline": square(0, 0, 4000)},
                {"kind": "known_enemy", "outline": square(1000, 1000, 1000)},
                {"kind": "friendly", "outline": square(3000, 3000, 2000)},
            ]
        }
    )
    assert area_at(picture, 1500, 1500) == "enemy" and in_known_enemy(
        picture, 1500, 1500
    )
    assert area_at(picture, 500, 500) == "enemy" and not in_known_enemy(
        picture, 500, 500
    )
    assert area_at(picture, 3500, 3500) is None  # enemy and friendly overlap
    assert area_at(picture, 4500, 4500) == "friendly"


def test_neutral_area() -> None:
    picture = parse_area_picture(
        {"areas": [{"kind": "neutral", "outline": square(0, 0, 100)}]}
    )
    assert area_at(picture, 50, 50) == "neutral"


@pytest.mark.parametrize(
    "raw",
    [
        [],
        {"frontlines": "x"},
        {"frontlines": [{"points": [[0, 0]], "friendly_side": "left"}]},
        {"frontlines": [{"points": [[0, 0], [1, math.nan]], "friendly_side": "left"}]},
        {"frontlines": [{"points": [[0, 0], [1, 1]], "friendly_side": "up"}]},
        {"areas": [{"kind": "hostile", "outline": square(0, 0, 1)}]},
        {"areas": [{"kind": "enemy", "outline": [[0, 0], [1, math.inf], [2, 2]]}]},
        {"areas": [{"kind": "enemy", "outline": [[0, 0], [True, 1], [2, 2]]}]},
    ],
)
def test_malformed_or_non_finite_picture_is_refused_whole(raw: object) -> None:
    with pytest.raises(ValueError):
        parse_area_picture(raw)


def test_dataclass_default_is_empty() -> None:
    assert AreaPicture().empty


def test_border_is_only_where_the_side_changes() -> None:
    picture = parse_area_picture(
        {
            "frontlines": [FRONT],
            "areas": [
                {"kind": "known_enemy", "outline": square(4000, 5000, 1000)},
                {"kind": "friendly", "outline": square(40_000, 40_000, 1000)},
            ],
        }
    )
    # Next to the known-enemy square, deep in enemy ground: the front is
    # the nearest border, not the square's edge.
    assert border_distance_m(picture, 4500, 6100) == pytest.approx(6100)
    # A lone area's outer edge, nothing beyond: no border at all near it.
    lone = parse_area_picture(
        {"areas": [{"kind": "friendly", "outline": square(0, 0, 1000)}]}
    )
    assert border_distance_m(lone, 500, 500) is None
