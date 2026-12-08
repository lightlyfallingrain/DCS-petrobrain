from __future__ import annotations

import math
import struct
import zipfile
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

from miz.reader import (
    MAX_LUA_MEMBER_BYTES,
    MizParseError,
    _finite_float,
    _parse_coalition,
    _parse_group,
    read_capped_zip_member,
    read_miz,
)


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


# -- [[MI-B2]]/[[MI-B5]]/[[MI-B6]] -- malformed/oversized `.miz` zip-
# member reads must become `MizParseError`, never escape raw.


def _write_miz_with_mission_lua(tmp_path: Path, mission_lua: str) -> Path:
    """A minimal `.miz` (just the two required members) carrying a
    hand-built `mission` Lua text, for exercising `read_miz`'s own
    `loads(...)`/tree-build failure paths directly rather than through
    the full synthetic fixture."""
    path = tmp_path / "custom.miz"
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("mission", mission_lua)
        archive.writestr("l10n/DEFAULT/dictionary", "dictionary = {}")
    return path


def test_deeply_nested_mission_table_raises_miz_parse_error(tmp_path: Path) -> None:
    """[[MI-B2]] Finding 2: the vendored recursive-descent parser has no
    depth limit -- a `mission` Lua text nested deep enough to exceed
    Python's own recursion limit must surface as `MizParseError`, not an
    unhandled `RecursionError`."""
    nested = "{}"
    for _ in range(2000):
        nested = '{ ["a"] = ' + nested + " }"
    mission_lua = 'mission = { ["x"] = ' + nested + " }"
    path = _write_miz_with_mission_lua(tmp_path, mission_lua)

    with pytest.raises(MizParseError):
        read_miz(path)


def test_mixed_key_table_raises_miz_parse_error(tmp_path: Path) -> None:
    """[[MI-B2]] Finding 3: a Lua table with mixed `str`/`int` keys makes
    `_as_ordered_list`'s `sorted(value.keys())` raise `TypeError` --
    exercised here via `coalition.blue.country`, whose keys this parser
    sorts during the tree-build walk. Must surface as `MizParseError`."""
    mission_lua = """
mission = {
    ["theatre"] = "T",
    ["date"] = {},
    ["weather"] = {},
    ["trig"] = {},
    ["triggers"] = { ["zones"] = {} },
    ["trigrules"] = {},
    ["coalition"] = {
        ["blue"] = {
            ["country"] = {
                [1] = { ["id"] = 1, ["name"] = "USA" },
                ["foo"] = { ["id"] = 2, ["name"] = "Bar" },
            },
        },
        ["red"] = { ["country"] = {} },
        ["neutrals"] = { ["country"] = {} },
    },
}
"""
    path = _write_miz_with_mission_lua(tmp_path, mission_lua)

    with pytest.raises(MizParseError):
        read_miz(path)


def test_oversized_mission_member_raises_miz_parse_error(tmp_path: Path) -> None:
    """[[MI-B5]]: an honestly-declared, over-cap `mission` entry is
    rejected by `read_capped_zip_member`'s cheap upfront `file_size`
    check, through the full `read_miz` call chain -- never decompressed
    at all."""
    oversized_mission_lua = "x" * (MAX_LUA_MEMBER_BYTES + 1)
    path = _write_miz_with_mission_lua(tmp_path, oversized_mission_lua)

    with pytest.raises(MizParseError, match="over the"):
        read_miz(path)


def _patch_compression_method_to_unsupported(path: Path, member: str) -> None:
    """Patches `member`'s compression-method field (local header offset
    8, central directory offset 10) to an unsupported value (99) -- a
    zip that opens and lists cleanly (`namelist()` never decompresses
    anything) and only fails once something reads that member's
    content. Mirrors `aircraft-layer/tests/test_mission_file.py`'s own
    `_write_miz_with_unreadable_mission_entry` (module independence, no
    shared import)."""
    data = bytearray(path.read_bytes())
    member_bytes = member.encode("utf-8")
    lfh_name_search_start = 0
    while True:
        lfh_off = data.index(b"PK\x03\x04", lfh_name_search_start)
        name_len = struct.unpack_from("<H", data, lfh_off + 26)[0]
        name = bytes(data[lfh_off + 30 : lfh_off + 30 + name_len])
        if name == member_bytes:
            data[lfh_off + 8 : lfh_off + 10] = (99).to_bytes(2, "little")
            break
        lfh_name_search_start = lfh_off + 4

    cdh_search_start = 0
    while True:
        cdh_off = data.index(b"PK\x01\x02", cdh_search_start)
        name_len = struct.unpack_from("<H", data, cdh_off + 28)[0]
        name = bytes(data[cdh_off + 46 : cdh_off + 46 + name_len])
        if name == member_bytes:
            data[cdh_off + 10 : cdh_off + 12] = (99).to_bytes(2, "little")
            break
        cdh_search_start = cdh_off + 4
    path.write_bytes(bytes(data))


def test_unsupported_compression_method_member_raises_miz_parse_error(
    tmp_path: Path,
) -> None:
    """[[MI-B2]]/[[MI-B5]]/[[MI-B6]] debug pass: a `mission` entry whose
    compression-method byte is patched to an unsupported value opens and
    lists cleanly, and only raises `NotImplementedError` once
    `ZipFile.open(...).read(...)` actually tries to decompress it --
    `read_capped_zip_member` must fold that into `MizParseError`."""
    path = write_synthetic_miz(tmp_path / "synthetic.miz")
    _patch_compression_method_to_unsupported(path, "mission")

    with pytest.raises(MizParseError):
        read_miz(path)


def test_corrupt_member_data_raises_miz_parse_error(tmp_path: Path) -> None:
    """A member whose stored bytes are corrupted (but whose zip structure
    is otherwise intact -- `write_synthetic_miz` writes `ZIP_STORED`, so
    this flips the CRC check rather than a deflate stream, but the same
    `_DECOMPRESSION_ERRORS`/`MizParseError` path applies either way) must
    not escape as a raw `BadZipFile`/`zlib.error`."""
    path = write_synthetic_miz(tmp_path / "synthetic.miz")
    data = bytearray(path.read_bytes())
    # Flip a byte inside the first local file header's data region
    # (right after the 30-byte header + filename "mission", 7 bytes) --
    # corrupts the member's content without touching any header field,
    # so the zip still opens and lists cleanly.
    lfh_off = data.index(b"PK\x03\x04")
    name_len = struct.unpack_from("<H", data, lfh_off + 26)[0]
    extra_len = struct.unpack_from("<H", data, lfh_off + 28)[0]
    data_start = lfh_off + 30 + name_len + extra_len
    data[data_start] ^= 0xFF
    path.write_bytes(bytes(data))

    with pytest.raises(MizParseError):
        read_miz(path)


def test_read_capped_zip_member_rejects_honestly_oversized_member(
    tmp_path: Path,
) -> None:
    """The cheap fast path: a member whose declared `ZipInfo.file_size`
    alone exceeds the cap is rejected before anything is decompressed."""
    path = tmp_path / "big.miz"
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("big", "A" * 2000)

    with (
        zipfile.ZipFile(path) as archive,
        pytest.raises(MizParseError, match="declares"),
    ):
        read_capped_zip_member(archive, "big", cap=1000)


def test_read_capped_zip_member_bounds_memory_against_a_lying_header(
    tmp_path: Path,
) -> None:
    """The live-confirmed finding this whole fix rests on
    (`plans/miz-read-guards/implementation.md`'s "ZipExtFile" section):
    a member whose *declared* `file_size` is small (passes the fast-path
    check) but whose real decompressed content is much larger must still
    be rejected, bounded, by the capped `ZipFile.open(...).read(cap + 1)`
    read -- not silently truncated and not fully decompressed into
    memory first."""
    payload = b"A" * (2 * 1024 * 1024)  # 2 MB -- enough to prove the point without
    # slowing the suite down; the live measurement used 200-500 MB.
    path = tmp_path / "lying.miz"
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("big", payload)

    data = bytearray(path.read_bytes())
    lfh_off = data.index(b"PK\x03\x04")
    uncomp_off = lfh_off + 4 + 2 + 2 + 2 + 2 + 2 + 4 + 4
    struct.pack_into("<I", data, uncomp_off, 100)  # lie: declare only 100 bytes
    cdh_off = data.index(b"PK\x01\x02")
    cd_uncomp_off = cdh_off + 4 + 2 + 2 + 2 + 2 + 2 + 2 + 4 + 4
    struct.pack_into("<I", data, cd_uncomp_off, 100)
    path.write_bytes(bytes(data))

    with zipfile.ZipFile(path) as archive:
        info = archive.getinfo("big")
        assert info.file_size == 100  # the lie passes a naive pre-check

        with pytest.raises(MizParseError):
            # A cap well above the lie (100) but far below the real 2 MB
            # payload -- if this function decompressed unboundedly (like
            # `archive.read(name)` does), it would succeed with the full
            # 2 MB; instead the capped read stops short and the resulting
            # CRC mismatch (not a silently-truncated success) is what
            # raises.
            read_capped_zip_member(archive, "big", cap=8192)
