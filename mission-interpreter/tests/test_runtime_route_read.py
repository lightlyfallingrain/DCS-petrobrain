"""Tests for `runtime.route_read.read_route` (BL-15 Stage 1, `plans/
bl15-mission-start/plan-stage2.md`): the model-free route read -- WP0 is
the mission's first route point with a running number after it, each
start-point `type` maps to the right `start_kind` (U2), an unrecognized
type is never cold, and a hidden/late-activation group never contributes
a route point (MI-1.5's filter still sits in the path)."""

from __future__ import annotations

import zipfile
from pathlib import Path

import pytest
from fixtures.synthetic_mission import write_synthetic_miz

from runtime.route_read import read_route


def test_wp0_is_first_point_then_running_numbers(tmp_path: Path) -> None:
    result = read_route(write_synthetic_miz(tmp_path / "synthetic.miz"))

    assert [point.index for point in result.route] == [0, 1, 2]
    assert result.route[0].x == 10
    assert result.route[0].y == 20
    assert all(point.place_name is None for point in result.route)


@pytest.mark.parametrize(
    "first_point_type,expected_kind",
    [
        ("TakeOffParking", "cold"),
        ("TakeOffGround", "cold"),
        ("TakeOffParkingHot", "hot"),
        ("TakeOffGroundHot", "hot"),
        ("TakeOff", "hot"),
        ("Turning Point", "air"),
        ("Something DCS Never Documented", "air"),
    ],
)
def test_start_kind_from_first_point_type(
    tmp_path: Path, first_point_type: str, expected_kind: str
) -> None:
    result = read_route(
        write_synthetic_miz(tmp_path / "synthetic.miz", first_point_type)
    )

    assert result.start_kind == expected_kind


def test_unrecognized_type_logs_a_warning(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level("WARNING"):
        result = read_route(
            write_synthetic_miz(tmp_path / "synthetic.miz", "Something Unknown")
        )

    assert result.start_kind == "air"
    assert any(
        "unrecognized first-point type" in message for message in caplog.messages
    )


_TWO_PLAYER_UNITS_MISSION_LUA = """
mission =
{
    ["theatre"] = "TestTheatre",
    ["date"] = { ["Year"] = 2024, ["Month"] = 1, ["Day"] = 1 },
    ["weather"] = {},
    ["trig"] = {},
    ["triggers"] = { ["zones"] = {} },
    ["trigrules"] = {},
    ["coalition"] =
    {
        ["blue"] =
        {
            ["country"] =
            {
                [1] =
                {
                    ["id"] = 1,
                    ["name"] = "USA",
                    ["helicopter"] =
                    {
                        ["group"] =
                        {
                            [1] =
                            {
                                ["groupId"] = 1,
                                ["name"] = "Two Player Group",
                                ["hidden"] = false,
                                ["hiddenOnPlanner"] = false,
                                ["hiddenOnMFD"] = false,
                                ["lateActivation"] = false,
                                ["units"] =
                                {
                                    [1] = { ["unitId"] = 1, ["name"] = "Unit1", ["type"] = "Mi-24P", ["x"] = 10, ["y"] = 20, ["skill"] = "Player" },
                                    [2] = { ["unitId"] = 2, ["name"] = "Unit2", ["type"] = "Mi-24P", ["x"] = 11, ["y"] = 21, ["skill"] = "Player" },
                                },
                            },
                        },
                    },
                },
            },
        },
        ["red"] = { ["country"] = {} },
        ["neutrals"] = { ["country"] = {} },
    },
}
"""


def test_no_unique_ownship_yields_empty_route_and_air(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    # Two Player-skill units in the one group that exists -- `find_ownship`
    # must see 2 matches and resolve to no ownship, the same zero/multiple-
    # match rule MI-3's own `schema.build._build_ownship` applies (and
    # delegates to this exact function for).
    path = tmp_path / "two-player.miz"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("mission", _TWO_PLAYER_UNITS_MISSION_LUA)
        archive.writestr("l10n/DEFAULT/dictionary", "dictionary = {}")
        archive.writestr("theatre", "TestTheatre")

    with caplog.at_level("WARNING"):
        result = read_route(path)

    assert result.route == ()
    assert result.start_kind == "air"
    assert any("Player/Client-skill units" in message for message in caplog.messages)
