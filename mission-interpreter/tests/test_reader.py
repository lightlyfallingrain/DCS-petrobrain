from __future__ import annotations

import math
from pathlib import Path

import pytest
from conftest import (
    REAL_CSAR_MISSION_DIR,
    REAL_SAMPLE_MIZ_PATH,
    zip_real_csar_mission,
)
from fixtures.synthetic_mission import (
    BRIEFING_IMAGE_FILENAME,
    KNEEBOARD_IMAGE_PATH,
    THEATRE_NAME,
    write_synthetic_miz,
)

from miz.reader import _finite_float, _parse_coalition, _parse_group, read_miz


def test_reads_synthetic_fixture(tmp_path: Path) -> None:
    miz_path = write_synthetic_miz(tmp_path / "synthetic.miz")

    mission = read_miz(miz_path)

    assert mission.theatre == THEATRE_NAME
    assert mission.briefing.description_text == "Test briefing text."
    assert mission.briefing.description_blue_task == "Escort the convoy."
    assert mission.briefing.sortie == "Test Sortie"
    assert mission.kneeboard_images == (KNEEBOARD_IMAGE_PATH,)


def test_synthetic_fixture_groups_and_routes(tmp_path: Path) -> None:
    mission = read_miz(write_synthetic_miz(tmp_path / "synthetic.miz"))

    blue = next(c for c in mission.coalitions if c.side == "blue")
    (country,) = blue.countries
    assert len(country.groups) == 5  # all groups, hidden or not, at MI-1 stage

    visible = next(g for g in country.groups if g.name == "Visible Group")
    assert visible.route is not None
    # TakeOffGround (10, 20) -> Turning Point (15, 25) -> Land (30, 40).
    takeoff, turning, land = visible.route.points
    assert takeoff.x == 10
    assert takeoff.y == 20
    assert takeoff.type == "TakeOffGround"
    assert turning.type == "Turning Point"
    assert land.type == "Land"
    (unit,) = visible.units
    assert unit.name == "Unit1"
    assert unit.type == "Mi-24P"
    assert unit.skill == "Player"


def test_synthetic_fixture_author_only_markers_are_parsed(tmp_path: Path) -> None:
    mission = read_miz(write_synthetic_miz(tmp_path / "synthetic.miz"))

    blue = next(c for c in mission.coalitions if c.side == "blue")
    (country,) = blue.countries
    groups_by_name = {g.name: g for g in country.groups}

    assert groups_by_name["Hidden Group"].hidden is True
    assert groups_by_name["Planner Hidden Group"].hidden_on_planner is True
    assert groups_by_name["MFD Hidden Group"].hidden_on_mfd is True
    assert groups_by_name["Late Activation Group"].late_activation is True
    assert groups_by_name["Visible Group"].hidden is False
    assert groups_by_name["Visible Group"].hidden_on_planner is False
    assert groups_by_name["Visible Group"].hidden_on_mfd is False
    assert groups_by_name["Visible Group"].late_activation is False


def test_synthetic_fixture_trigger_zones_including_misspelled_verticies_key(
    tmp_path: Path,
) -> None:
    mission = read_miz(write_synthetic_miz(tmp_path / "synthetic.miz"))

    zones_by_name = {z.name: z for z in mission.trigger_zones}
    circle = zones_by_name["Zone-Circle"]
    assert circle.kind == 0
    assert circle.radius == 50
    assert circle.vertices is None

    polygon = zones_by_name["Zone-Poly"]
    assert polygon.kind == 2
    assert polygon.vertices is not None
    assert len(polygon.vertices) == 2
    assert polygon.vertices[0].x == 1
    assert polygon.vertices[0].y == 2


def test_synthetic_fixture_trigrules_parsed_with_dictkey_resolved(
    tmp_path: Path,
) -> None:
    mission = read_miz(write_synthetic_miz(tmp_path / "synthetic.miz"))

    (rule,) = mission.trigger_rules
    assert rule.predicate == "triggerStart"
    (action,) = rule.actions
    assert action["predicate"] == "a_out_text_delay"
    # DictKey resolution runs over the whole tree, including trigrules'
    # action text -- not just the four briefing fields.
    assert action["text"] == "Radio call text"


@pytest.mark.skipif(
    not REAL_SAMPLE_MIZ_PATH.exists(),
    reason="real sample mission not present locally (gitignored, see conftest.py)",
)
def test_reads_real_sample_mission() -> None:
    mission = read_miz(REAL_SAMPLE_MIZ_PATH)

    assert mission.theatre == "Afghanistan"
    assert mission.date.get("Year") == 1979

    all_groups = [
        group
        for coalition in mission.coalitions
        for country in coalition.countries
        for group in country.groups
    ]
    assert len(all_groups) > 0
    assert any(group.late_activation for group in all_groups)
    assert any(group.hidden_on_planner for group in all_groups)

    assert len(mission.trigger_zones) > 0
    assert any(zone.vertices is not None for zone in mission.trigger_zones)

    assert len(mission.trigger_rules) > 0
    assert any(rule.predicate == "triggerStart" for rule in mission.trigger_rules)


def test_synthetic_fixture_with_no_map_resource_yields_empty_briefing_images(
    tmp_path: Path,
) -> None:
    """`plans/mi-brief-prose/plan.md` Stage 1: a mission with no `l10n/
    DEFAULT/mapResource` member (the default synthetic fixture, and real
    missions that ship none at all) yields `()` for every side, not an
    error."""
    mission = read_miz(write_synthetic_miz(tmp_path / "synthetic.miz"))

    assert mission.briefing_images == {"R": (), "B": (), "N": ()}


def test_synthetic_fixture_with_map_resource_resolves_briefing_images(
    tmp_path: Path,
) -> None:
    mission = read_miz(
        write_synthetic_miz(tmp_path / "synthetic.miz", include_briefing_images=True)
    )

    assert mission.briefing_images["R"] == (BRIEFING_IMAGE_FILENAME,)
    # Present as an empty array (not absent) -- confirmed real-bytes
    # shape (research note) -- not merely "no key at all."
    assert mission.briefing_images["B"] == ()


@pytest.mark.skipif(
    not REAL_CSAR_MISSION_DIR.exists(),
    reason="real CSAR mission not present locally (gitignored, see conftest.py)",
)
def test_reads_real_csar_mission_briefing_images(tmp_path: Path) -> None:
    """`mission-interpreter/research/2026-12-08-pilot-brief-real-bytes.md`:
    5 red-side images in order, resolved through `l10n/DEFAULT/
    mapResource`; both `B` and `N` present as empty arrays."""
    mission = read_miz(zip_real_csar_mission(tmp_path))

    assert mission.briefing_images["R"] == (
        "6-1ENG.png",
        "M6-1ENG.png",
        "M6-2ENG.png",
        "M6-3ENG.png",
        "M6-4ENG.png",
    )
    assert mission.briefing_images["B"] == ()
    assert mission.briefing_images["N"] == ()


@pytest.mark.parametrize("value", [math.nan, math.inf, -math.inf])
def test_finite_float_rejects_non_finite(value: float) -> None:
    """`_finite_float` is the boundary guard for every float parsed
    directly from `.miz` content in this module (review required fix 2,
    `plans/mi-briefing-reading/review-stages1-4.md`) -- a NaN/Inf source
    value must degrade to `None`, the same "absent" outcome a missing
    field already gets, never propagate."""
    assert _finite_float(value) is None


def test_finite_float_passes_through_a_normal_value() -> None:
    assert _finite_float(12.5) == 12.5
    assert _finite_float(0) == 0.0


def test_finite_float_missing_value_is_none() -> None:
    assert _finite_float(None) is None


def test_parse_coalition_rejects_non_finite_bullseye() -> None:
    """A non-finite `bullseye.x`/`.y` must not reach `Coalition.bullseye`
    -- it degrades to `None`, same as a mission that never set a
    bullseye at all, rather than carrying NaN/Inf onward to a world-model
    call (`schema.briefing_facts._bullseye_name`)."""
    node = {"bullseye": {"x": math.nan, "y": 100.0}, "country": {}}

    coalition = _parse_coalition("blue", node)

    assert coalition.bullseye is None


def test_parse_coalition_keeps_finite_bullseye() -> None:
    node = {"bullseye": {"x": 10.0, "y": 20.0}, "country": {}}

    coalition = _parse_coalition("blue", node)

    assert coalition.bullseye == (10.0, 20.0)


def test_parse_group_rejects_non_finite_frequency() -> None:
    """A non-finite `frequency` must not reach `Group.frequency` -- it
    degrades to `None`, the same outcome as a group that never set a
    frequency, rather than carrying NaN/Inf into
    `BriefingFacts.friendly_flights[].frequency_mhz`."""
    node = {"frequency": math.inf, "groupId": 1, "name": "G", "units": {}}

    group = _parse_group(node, "plane")

    assert group.frequency is None


def test_parse_group_keeps_finite_frequency() -> None:
    node = {"frequency": 127.5, "groupId": 1, "name": "G", "units": {}}

    group = _parse_group(node, "plane")

    assert group.frequency == 127.5
