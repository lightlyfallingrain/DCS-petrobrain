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

import runtime.route_read as route_read_module
from miz.reader import MizParseError
from miz.tree import (
    BriefingText,
    Coalition,
    Country,
    Group,
    RawMission,
    Route,
    RoutePoint,
    Unit,
)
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


def _raw_mission_with_route_point(x: float, y: float) -> RawMission:
    # Built directly from `miz.tree` dataclasses, not via a Lua-text
    # fixture: the vendored Lua parser's number tokenizer (`_vendor.
    # dcs_lua.parse.py`'s `number()`) only accepts digits/`.`/`e`/`-`, so a
    # NaN literal has no spellable Lua-source form -- this is the only way
    # to get a non-finite `RoutePoint.x`/`.y` into the pipeline for a test.
    point = RoutePoint(
        x=x,
        y=y,
        alt=500,
        alt_type="BARO",
        speed=50,
        type="TakeOffGround",
        action="From Ground Area",
        eta=0,
        eta_locked=True,
        raw={},
    )
    unit = Unit(
        unit_id=1, name="Unit1", type="Mi-24P", x=10, y=20, skill="Player", raw={}
    )
    group = Group(
        group_id=1,
        name="Visible Group",
        category="helicopter",
        hidden=False,
        hidden_on_planner=False,
        hidden_on_mfd=False,
        late_activation=False,
        route=Route(points=(point,)),
        units=(unit,),
        raw={},
    )
    country = Country(name="USA", country_id=1, groups=(group,))
    coalition = Coalition(side="blue", countries=(country,))
    return RawMission(
        theatre="TestTheatre",
        date={},
        weather={},
        coalitions=(coalition,),
        trigger_zones=(),
        trigger_rules=(),
        briefing=BriefingText(None, None, None, None, None),
        kneeboard_images=(),
        briefing_images={},
        trig_raw={},
        raw={},
    )


@pytest.mark.parametrize(
    "x,y",
    [
        (float("nan"), 20.0),
        (10.0, float("nan")),
        (float("inf"), 20.0),
        (10.0, float("-inf")),
    ],
)
def test_non_finite_route_point_fails_bad_mission_file(
    monkeypatch: pytest.MonkeyPatch, x: float, y: float
) -> None:
    # Plan's "Boundary values": "a non-finite x/y makes that mission's
    # route empty and the route read fails `bad_mission_file` (never a
    # plausible-looking point)" -- `MizParseError` is the exception
    # `service/server.py`'s `PUT /missions/{key}` handler already maps to
    # that failure reason via `BAD_MISSION_FILE_EXCEPTIONS`.
    monkeypatch.setattr(
        route_read_module, "read_miz", lambda path: _raw_mission_with_route_point(x, y)
    )

    with pytest.raises(MizParseError, match="non-finite"):
        read_route(Path("unused.miz"))
