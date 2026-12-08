"""Tests for the own-side knowledge boundary (`plans/mi-briefing-reading/
plan.md` Stage 2) -- `filter.crew_available.filter_crew_available` is
side-aware: an own-side group is "known" unless `late_activation`; a
group on any other side is excluded regardless of its flags, full stop.
This supersedes the pre-Stage-2 invariant ("every hidden/late-activation
group is dropped, no matter the side"), which treated own-side
`hidden`/`hiddenOnPlanner`/`hiddenOnMFD` the same as an enemy's -- the
defect this plan's Stage 1/2 fixes (own-side-hidden-units-as-threats, E3;
explore notes: "location of own coalition units is known, they would
report to HQ").

The primary tests here use the committed synthetic fixture
(`fixtures/synthetic_mission.py`) rather than the gitignored real sample,
since the property must be provable in every checkout.
"""

from __future__ import annotations

import dataclasses
from pathlib import Path

import pytest
from conftest import REAL_SAMPLE_MIZ_PATH
from fixtures.synthetic_mission import (
    BRIEFING_IMAGE_FILENAME,
    HIDDEN_GROUP_NAME,
    LATE_ACTIVATION_GROUP_NAME,
    MFD_HIDDEN_GROUP_NAME,
    PLANNER_HIDDEN_GROUP_NAME,
    VISIBLE_GROUP_NAME,
    write_synthetic_miz,
)

from filter.crew_available import CrewAvailableMission, filter_crew_available
from miz.reader import read_miz
from miz.tree import (
    BriefingText,
    Coalition,
    Country,
    Group,
    RawMission,
    Unit,
)
from schema.build import find_ownship_side


def _all_group_names(raw: RawMission) -> list[str]:
    return [
        group.name
        for coalition in raw.coalitions
        for country in coalition.countries
        for group in country.groups
    ]


def _crew_available_group_names(crew_available: CrewAvailableMission) -> list[str]:
    names: list[str] = []
    for coalition in crew_available.coalitions:
        for country in coalition.countries:
            for group in country.groups:
                names.append(group.name)
    return names


def test_synthetic_fixture_own_side_hidden_groups_are_known_late_activation_is_not(
    tmp_path: Path,
) -> None:
    """The synthetic fixture's own side is blue (the `Visible Group`'s
    `Player`-skill unit). Its hidden/hiddenOnPlanner/hiddenOnMFD groups are
    also blue, so they are now "known" -- only the late-activation group
    stays excluded."""
    raw = read_miz(write_synthetic_miz(tmp_path / "synthetic.miz"))

    # Sanity: the raw tree really does contain all five groups, including
    # the four author-only ones -- otherwise this test would trivially pass
    # by testing nothing.
    assert set(_all_group_names(raw)) == {
        VISIBLE_GROUP_NAME,
        HIDDEN_GROUP_NAME,
        PLANNER_HIDDEN_GROUP_NAME,
        MFD_HIDDEN_GROUP_NAME,
        LATE_ACTIVATION_GROUP_NAME,
    }

    own_side = find_ownship_side(raw)
    assert own_side == "blue"

    crew_available = filter_crew_available(raw, own_side)
    crew_group_names = set(_crew_available_group_names(crew_available))

    assert crew_group_names == {
        VISIBLE_GROUP_NAME,
        HIDDEN_GROUP_NAME,
        PLANNER_HIDDEN_GROUP_NAME,
        MFD_HIDDEN_GROUP_NAME,
    }
    assert LATE_ACTIVATION_GROUP_NAME not in crew_group_names


def test_synthetic_fixture_late_activation_name_does_not_leak_anywhere_in_output(
    tmp_path: Path,
) -> None:
    """Belt-and-suspenders: not just "not in the group list" but "the
    string doesn't appear anywhere in the serialized crew-available
    object" -- guards against a future field accidentally re-embedding an
    excluded group's name (e.g. in a raw-passthrough field added later)."""
    raw = read_miz(write_synthetic_miz(tmp_path / "synthetic.miz"))
    own_side = find_ownship_side(raw)
    crew_available = filter_crew_available(raw, own_side)

    serialized = repr(dataclasses.asdict(crew_available))
    assert LATE_ACTIVATION_GROUP_NAME not in serialized
    for known_name in (
        VISIBLE_GROUP_NAME,
        HIDDEN_GROUP_NAME,
        PLANNER_HIDDEN_GROUP_NAME,
        MFD_HIDDEN_GROUP_NAME,
    ):
        assert known_name in serialized


def test_synthetic_fixture_trigrules_and_trig_are_not_on_crew_available() -> None:
    """`CrewAvailableMission` must not expose `trigrules`/`trig` at all --
    a structural check, not a values check, since the plan requires these
    kept only as raw-tree data for research/debugging (Decision 1a,
    Decision 5)."""
    field_names = {f.name for f in dataclasses.fields(CrewAvailableMission)}
    assert "trigger_rules" not in field_names
    assert "trig_raw" not in field_names
    assert "raw" not in field_names


def test_own_side_none_excludes_every_group(tmp_path: Path) -> None:
    """`own_side=None` (0 or >=2 Player/Client-skill units found) means no
    side is known as "own" -- deny-by-default, every group excluded."""
    raw = read_miz(write_synthetic_miz(tmp_path / "synthetic.miz"))

    crew_available = filter_crew_available(raw, None)

    assert _crew_available_group_names(crew_available) == []


def _unit(unit_id: int, skill: str, x: float = 0.0, y: float = 0.0) -> Unit:
    return Unit(
        unit_id=unit_id,
        name=f"Unit{unit_id}",
        type="T-72",
        x=x,
        y=y,
        skill=skill,
        raw={},
    )


def _group(group_id: int, name: str, units: tuple[Unit, ...], **flags: bool) -> Group:
    return Group(
        group_id=group_id,
        name=name,
        category="vehicle",
        hidden=flags.get("hidden", False),
        hidden_on_planner=flags.get("hidden_on_planner", False),
        hidden_on_mfd=flags.get("hidden_on_mfd", False),
        late_activation=flags.get("late_activation", False),
        route=None,
        units=units,
        raw={},
    )


_EMPTY_BRIEFING = BriefingText(
    description_text=None,
    description_blue_task=None,
    description_red_task=None,
    description_neutrals_task=None,
    sortie=None,
)


def test_visible_enemy_group_is_excluded_regardless_of_side() -> None:
    """A visible (not hidden, not late_activation) group on any side other
    than `own_side` is excluded, full stop -- fog of war waits for a later
    stage; see module docstring."""
    own_group = _group(1, "Ownship", (_unit(1, "Player"),))
    enemy_group = _group(2, "Visible Enemy Armor", (_unit(2, "Average"),))
    own_country = Country(name="USA", country_id=1, groups=(own_group,))
    enemy_country = Country(name="Russia", country_id=2, groups=(enemy_group,))
    raw = RawMission(
        theatre="TestTheatre",
        date={},
        weather={},
        coalitions=(
            Coalition(side="blue", countries=(own_country,)),
            Coalition(side="red", countries=(enemy_country,)),
        ),
        trigger_zones=(),
        trigger_rules=(),
        briefing=_EMPTY_BRIEFING,
        kneeboard_images=(),
        briefing_images={},
        trig_raw={},
        raw={},
    )

    own_side = find_ownship_side(raw)
    assert own_side == "blue"

    crew_available = filter_crew_available(raw, own_side)
    names = set(_crew_available_group_names(crew_available))

    assert names == {"Ownship"}
    assert "Visible Enemy Armor" not in names


@pytest.mark.skipif(
    not REAL_SAMPLE_MIZ_PATH.exists(),
    reason="real sample mission not present locally (gitignored, see conftest.py)",
)
def test_real_sample_excludes_every_other_side_and_own_side_late_activation() -> None:
    raw = read_miz(REAL_SAMPLE_MIZ_PATH)
    own_side = find_ownship_side(raw)
    assert own_side is not None  # sanity: the real sample resolves one

    crew_available = filter_crew_available(raw, own_side)
    crew_group_names = set(_crew_available_group_names(crew_available))

    other_side_names = {
        group.name
        for coalition in raw.coalitions
        if coalition.side != own_side
        for country in coalition.countries
        for group in country.groups
    }
    own_side_late_activation_names = {
        group.name
        for coalition in raw.coalitions
        if coalition.side == own_side
        for country in coalition.countries
        for group in country.groups
        if group.late_activation
    }
    assert len(other_side_names) > 0  # sanity: the real sample has other sides

    assert crew_group_names.isdisjoint(other_side_names)
    assert crew_group_names.isdisjoint(own_side_late_activation_names)


def test_briefing_images_scoped_to_own_side(tmp_path: Path) -> None:
    """`plans/mi-brief-prose/plan.md` Stage 1: only `own_side`'s own
    entry from `RawMission.briefing_images` survives onto
    `CrewAvailableMission` -- the fixture's own briefing image is on the
    red side ("R") only, blue's own entry ("B") is a confirmed-empty
    array (see `test_reader.py`'s own coverage of that shape)."""
    raw = read_miz(
        write_synthetic_miz(tmp_path / "synthetic.miz", include_briefing_images=True)
    )

    red = filter_crew_available(raw, "red")
    assert red.briefing_images == (BRIEFING_IMAGE_FILENAME,)

    blue = filter_crew_available(raw, "blue")
    assert blue.briefing_images == ()

    no_own_side = filter_crew_available(raw, None)
    assert no_own_side.briefing_images == ()
