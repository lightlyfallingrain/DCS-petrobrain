"""Tests for `collector.mission_file` -- BL-15 Stage 2 (`plans/
bl15-mission-start/plan-stage2.md`, Stage 4): the collector's own read/
validate/key logic for the mission-start channel's two file paths.

`_MISSION_LUA`/`_DICTIONARY_LUA` below are copied **verbatim** from
`mission-interpreter/tests/fixtures/synthetic_mission.py`'s own
`_MISSION_LUA`/`_DICTIONARY_LUA` (module independence, root `CLAUDE.md`:
each subproject carries its own few lines rather than importing the
other's test fixture) -- byte-identical so this module's
`mission_key_from_bytes` and `miz.mission_key.mission_key` hash the same
input to the same `_SYNTHETIC_FIXTURE_KEY`, pinned in both test files.
A drift in either implementation, or either copy of the fixture text,
fails both (that module's own docstring)."""

from __future__ import annotations

import io
import zipfile
from pathlib import Path

import pytest

from collector.mission_file import (
    _DECOMPRESSION_ERRORS,
    MAX_MISSION_FILE_SIZE_BYTES,
    MAX_MIZ_MEMBER_BYTES,
    MissionFileResult,
    compute_mission_file_result,
    mission_key_from_bytes,
)

#: Copied verbatim from `mission-interpreter/tests/fixtures/
#: synthetic_mission.py`'s `_MISSION_LUA` -- see module docstring.
_MISSION_LUA = """
mission =
{
    ["theatre"] = "TestTheatre",
    ["date"] = { ["Year"] = 2024, ["Month"] = 1, ["Day"] = 1 },
    ["weather"] = {},
    ["descriptionText"] = "DictKey_descriptionText_1",
    ["descriptionBlueTask"] = "DictKey_descriptionBlueTask_2",
    ["descriptionRedTask"] = "",
    ["descriptionNeutralsTask"] = "",
    ["sortie"] = "DictKey_sortie_3",
    ["trig"] = {},
    ["triggers"] =
    {
        ["zones"] =
        {
            [1] =
            {
                ["zoneId"] = 1,
                ["name"] = "Zone-Circle",
                ["type"] = 0,
                ["x"] = 100,
                ["y"] = 200,
                ["radius"] = 50,
                ["hidden"] = false,
            },
            [2] =
            {
                ["zoneId"] = 2,
                ["name"] = "Zone-Poly",
                ["type"] = 2,
                ["x"] = 300,
                ["y"] = 400,
                ["hidden"] = false,
                ["verticies"] =
                {
                    [1] = { ["x"] = 1, ["y"] = 2 },
                    [2] = { ["x"] = 3, ["y"] = 4 },
                },
            },
        },
    },
    ["trigrules"] =
    {
        [1] =
        {
            ["predicate"] = "triggerStart",
            ["comment"] = "test rule",
            ["eventlist"] = "",
            ["rules"] = {},
            ["actions"] =
            {
                [1] = { ["predicate"] = "a_out_text_delay", ["text"] = "DictKey_ActionText_9" },
            },
        },
    },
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
                                ["name"] = "Visible Group",
                                ["hidden"] = false,
                                ["hiddenOnPlanner"] = false,
                                ["hiddenOnMFD"] = false,
                                ["lateActivation"] = false,
                                ["route"] =
                                {
                                    ["points"] =
                                    {
                                        [1] =
                                        {
                                            ["x"] = 10,
                                            ["y"] = 20,
                                            ["alt"] = 500,
                                            ["alt_type"] = "BARO",
                                            ["speed"] = 50,
                                            ["type"] = "TakeOffGround",
                                            ["action"] = "From Ground Area",
                                            ["ETA"] = 0,
                                            ["ETA_locked"] = true,
                                        },
                                        [2] =
                                        {
                                            ["x"] = 15,
                                            ["y"] = 25,
                                            ["alt"] = 500,
                                            ["alt_type"] = "BARO",
                                            ["speed"] = 50,
                                            ["type"] = "Turning Point",
                                            ["action"] = "Turning Point",
                                            ["ETA"] = 0,
                                            ["ETA_locked"] = true,
                                        },
                                        [3] =
                                        {
                                            ["x"] = 30,
                                            ["y"] = 40,
                                            ["alt"] = 0,
                                            ["alt_type"] = "BARO",
                                            ["speed"] = 50,
                                            ["type"] = "Land",
                                            ["action"] = "Landing",
                                            ["ETA"] = 0,
                                            ["ETA_locked"] = true,
                                        },
                                    },
                                },
                                ["units"] =
                                {
                                    [1] = { ["unitId"] = 1, ["name"] = "Unit1", ["type"] = "Mi-24P", ["x"] = 10, ["y"] = 20, ["skill"] = "Player" },
                                },
                            },
                            [2] =
                            {
                                ["groupId"] = 2,
                                ["name"] = "Hidden Group",
                                ["hidden"] = true,
                                ["hiddenOnPlanner"] = false,
                                ["hiddenOnMFD"] = false,
                                ["lateActivation"] = false,
                                ["units"] = { [1] = { ["unitId"] = 2, ["name"] = "HiddenUnit", ["type"] = "T-72", ["x"] = 1, ["y"] = 1, ["skill"] = "Average" } },
                            },
                            [3] =
                            {
                                ["groupId"] = 3,
                                ["name"] = "Planner Hidden Group",
                                ["hidden"] = false,
                                ["hiddenOnPlanner"] = true,
                                ["hiddenOnMFD"] = false,
                                ["lateActivation"] = false,
                                ["units"] = { [1] = { ["unitId"] = 3, ["name"] = "PlannerHiddenUnit", ["type"] = "T-72", ["x"] = 2, ["y"] = 2, ["skill"] = "Average" } },
                            },
                            [4] =
                            {
                                ["groupId"] = 4,
                                ["name"] = "MFD Hidden Group",
                                ["hidden"] = false,
                                ["hiddenOnPlanner"] = false,
                                ["hiddenOnMFD"] = true,
                                ["lateActivation"] = false,
                                ["units"] = { [1] = { ["unitId"] = 4, ["name"] = "MFDHiddenUnit", ["type"] = "T-72", ["x"] = 3, ["y"] = 3, ["skill"] = "Average" } },
                            },
                            [5] =
                            {
                                ["groupId"] = 5,
                                ["name"] = "Late Activation Group",
                                ["hidden"] = false,
                                ["hiddenOnPlanner"] = false,
                                ["hiddenOnMFD"] = false,
                                ["lateActivation"] = true,
                                ["units"] = { [1] = { ["unitId"] = 5, ["name"] = "LateUnit", ["type"] = "T-72", ["x"] = 4, ["y"] = 4, ["skill"] = "Average" } },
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

#: Copied verbatim from `mission-interpreter/tests/fixtures/
#: synthetic_mission.py`'s `_DICTIONARY_LUA` -- see module docstring.
_DICTIONARY_LUA = """
dictionary =
{
    ["DictKey_descriptionText_1"] = "Test briefing text.",
    ["DictKey_descriptionBlueTask_2"] = "Escort the convoy.",
    ["DictKey_sortie_3"] = "Test Sortie",
    ["DictKey_ActionText_9"] = "Radio call text",
}
"""

#: `mission-interpreter/tests/test_miz_mission_key.py`'s own pinned
#: `_SYNTHETIC_FIXTURE_KEY` -- SHA-256 over this fixture's `mission` +
#: `l10n/DEFAULT/dictionary` entries (it carries no `l10n/DEFAULT/
#: mapResource` member). Changing this value here without changing it
#: there breaks the drift check the plan calls for.
_SYNTHETIC_FIXTURE_KEY = (
    "7a425f5639a7d0126b60765bc115858d82a3f4228897f5d22fa89674216f2d45"
)


def _write_miz(
    path: Path,
    *,
    mission_lua: str = _MISSION_LUA,
    dictionary_lua: str | None = _DICTIONARY_LUA,
    extra_members: dict[str, bytes] | None = None,
) -> Path:
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("mission", mission_lua)
        if dictionary_lua is not None:
            archive.writestr("l10n/DEFAULT/dictionary", dictionary_lua)
        for name, data in (extra_members or {}).items():
            archive.writestr(name, data)
    return path


def _write_miz_with_unreadable_mission_entry(path: Path) -> Path:
    """A zip that opens and lists cleanly (`namelist()` never decompresses
    anything) but whose `mission` entry's compression-method field is
    patched to an unsupported value (99) -- reviewer's own reproduction
    (`plans/bl15-mission-start/review-stage2-stage4.md`): the failure only
    surfaces once `archive.read("mission")` actually tries to decompress
    it, raising `NotImplementedError`. `mission` is written first by
    `_write_miz`, so both its local file header (the first 4 bytes of a
    freshly-written zip) and its central directory record (the first
    `PK\\x01\\x02` signature) are the first occurrences of each -- patching
    the compression-method field (local header offset 8, central
    directory offset 10) at those first occurrences hits exactly the
    `mission` entry and no other member."""
    _write_miz(path)
    data = bytearray(path.read_bytes())
    assert data[:4] == b"PK\x03\x04"  # mission's own local file header
    data[8:10] = (99).to_bytes(2, "little")
    central_dir_offset = data.index(b"PK\x01\x02")
    data[central_dir_offset + 10 : central_dir_offset + 12] = (99).to_bytes(2, "little")
    path.write_bytes(bytes(data))
    return path


# -- `mission_key_from_bytes` parity with `miz.mission_key.mission_key` --


def test_mission_key_from_bytes_matches_pinned_fixture_key(tmp_path: Path) -> None:
    """The collector-parity check the plan calls for: this independent
    implementation hashes the synthetic fixture to the same value
    `mission-interpreter/tests/test_miz_mission_key.py` pins."""
    path = _write_miz(tmp_path / "synthetic.miz")

    assert mission_key_from_bytes(path.read_bytes()) == _SYNTHETIC_FIXTURE_KEY


def test_mission_key_from_bytes_ignores_other_members(tmp_path: Path) -> None:
    path = _write_miz(
        tmp_path / "synthetic.miz", extra_members={"theatre": b"TestTheatre"}
    )

    assert mission_key_from_bytes(path.read_bytes()) == _SYNTHETIC_FIXTURE_KEY


def test_mission_key_from_bytes_changes_when_mission_entry_changes(
    tmp_path: Path,
) -> None:
    changed = _write_miz(
        tmp_path / "changed.miz",
        mission_lua=_MISSION_LUA.replace("TakeOffGround", "TakeOff", 1),
    )

    assert mission_key_from_bytes(changed.read_bytes()) != _SYNTHETIC_FIXTURE_KEY


def test_mission_key_from_bytes_missing_dictionary_member_still_hashes(
    tmp_path: Path,
) -> None:
    """A missing hashed member contributes nothing (not even an empty
    placeholder) -- same tolerance `miz.mission_key.mission_key` has, by
    design (both implementations skip absent members)."""
    path = _write_miz(tmp_path / "no_dictionary.miz", dictionary_lua=None)

    # Different from the pinned key (the dictionary entry is gone), but
    # must not raise, and must be deterministic.
    first = mission_key_from_bytes(path.read_bytes())
    second = mission_key_from_bytes(path.read_bytes())
    assert first == second
    assert first != _SYNTHETIC_FIXTURE_KEY


def test_mission_key_from_bytes_bad_zip_raises() -> None:
    with pytest.raises(zipfile.BadZipFile):
        mission_key_from_bytes(b"not a zip")


# -- [[MI-B5]]: per-entry decompressed-size cap --


def test_mission_key_from_bytes_rejects_honestly_oversized_member(
    tmp_path: Path,
) -> None:
    """The cheap fast path: an honestly-declared `mission` entry over
    `MAX_MIZ_MEMBER_BYTES` is rejected via `MizMemberTooLargeError`
    (a `zipfile.BadZipFile` subclass, so `mission_key_from_bytes`'s own
    docstring -- "raises `zipfile.BadZipFile` ... or any of
    `_DECOMPRESSION_ERRORS`'s other members" -- already covers it)
    before anything is decompressed."""
    path = _write_miz(
        tmp_path / "oversized.miz",
        mission_lua="x" * (MAX_MIZ_MEMBER_BYTES + 1),
    )

    with pytest.raises(zipfile.BadZipFile):
        mission_key_from_bytes(path.read_bytes())


def test_mission_key_from_bytes_bounds_memory_against_a_lying_header(
    tmp_path: Path,
) -> None:
    """The live-confirmed finding this whole fix rests on
    (`plans/miz-read-guards/implementation.md`'s "ZipExtFile" section,
    mirrored from `mission-interpreter/src/miz/reader.py`'s own test of
    the same mechanism): a member whose *declared* `file_size` is small
    (passes the fast-path check) but whose real decompressed content is
    much larger must still be rejected by the capped
    `ZipFile.open(...).read(cap + 1)` read, not fully decompressed into
    memory first the way an unbounded `archive.read(name)` would."""
    payload = b"A" * (2 * 1024 * 1024)  # 2 MB -- enough to prove the point
    # without slowing the suite; the live measurement used 200-500 MB.
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("mission", payload)
        archive.writestr("l10n/DEFAULT/dictionary", _DICTIONARY_LUA)
    data = bytearray(buffer.getvalue())

    lfh_off = data.index(b"PK\x03\x04")
    uncomp_off = lfh_off + 4 + 2 + 2 + 2 + 2 + 2 + 4 + 4
    data[uncomp_off : uncomp_off + 4] = (100).to_bytes(4, "little")  # lie: 100 bytes
    cdh_off = data.index(b"PK\x01\x02")
    cd_uncomp_off = cdh_off + 4 + 2 + 2 + 2 + 2 + 2 + 2 + 4 + 4
    data[cd_uncomp_off : cd_uncomp_off + 4] = (100).to_bytes(4, "little")

    with zipfile.ZipFile(io.BytesIO(bytes(data))) as archive:
        assert archive.getinfo("mission").file_size == 100  # the lie

    with pytest.raises(zipfile.BadZipFile):
        mission_key_from_bytes(bytes(data))


def test_mission_key_from_bytes_unsupported_compression_method_raises(
    tmp_path: Path,
) -> None:
    """Same decompression-time failure `_write_miz_with_unreadable_
    mission_entry` already exercises for `compute_mission_file_result`,
    asserted directly against `mission_key_from_bytes`: it must raise
    (one of `_DECOMPRESSION_ERRORS`), never hang or silently truncate."""
    path = _write_miz_with_unreadable_mission_entry(tmp_path / "temp.miz")

    with pytest.raises(_DECOMPRESSION_ERRORS):
        mission_key_from_bytes(path.read_bytes())


# -- `compute_mission_file_result` --


def test_content_from_temp_key_from_original(tmp_path: Path) -> None:
    """The U1-REVISED split: content is the temp copy's bytes; the key is
    computed from the *original*'s entries, even though the two files
    differ (a re-serialised original, mirroring the Stage 0 probe's own
    finding 3 that DCS's temp copy is never byte-identical)."""
    original = _write_miz(tmp_path / "original.miz")
    temp = _write_miz(
        tmp_path / "tempMission.miz",
        mission_lua=_MISSION_LUA + "\n-- re-serialised by DCS, same content\n",
    )

    result = compute_mission_file_result(str(original), str(temp))

    assert result.error is None
    assert result.data == temp.read_bytes()
    assert result.size_bytes == len(temp.read_bytes())
    # Key must match hashing the ORIGINAL directly, not the temp copy.
    assert result.key == mission_key_from_bytes(original.read_bytes())
    assert result.key != mission_key_from_bytes(temp.read_bytes())


def test_key_stable_across_a_restart_that_rewrites_the_temp_copy(
    tmp_path: Path,
) -> None:
    """Probe finding 6: a restart rewrites the temp copy (new mtime,
    same bytes) but the key -- from the unchanged original -- must not
    move."""
    original = _write_miz(tmp_path / "original.miz")
    temp_a = _write_miz(tmp_path / "temp_a.miz")
    temp_b = _write_miz(tmp_path / "temp_b.miz")

    first = compute_mission_file_result(str(original), str(temp_a))
    second = compute_mission_file_result(str(original), str(temp_b))

    assert first.key == second.key


def test_key_changes_when_the_original_is_edited(tmp_path: Path) -> None:
    original_a = _write_miz(tmp_path / "original_a.miz")
    original_b = _write_miz(
        tmp_path / "original_b.miz",
        mission_lua=_MISSION_LUA.replace("TakeOffGround", "TakeOff", 1),
    )
    temp = _write_miz(tmp_path / "temp.miz")

    first = compute_mission_file_result(str(original_a), str(temp))
    second = compute_mission_file_result(str(original_b), str(temp))

    assert first.key != second.key


@pytest.mark.parametrize(
    "break_original",
    ["missing", "not_a_zip", "directory"],
    ids=["missing", "not-a-zip", "directory"],
)
def test_fallback_key_computed_from_temp_when_original_is_unusable(
    tmp_path: Path, break_original: str
) -> None:
    """Plan wording: "if that path is missing or unreadable [or not a
    valid zip], key from the cached temp copy's own entries instead" --
    and this must not be a `mission_file_error`: the temp copy is a fine,
    valid mission file; only the *key's preferred source* was unusable."""
    temp = _write_miz(tmp_path / "temp.miz")

    if break_original == "missing":
        original_path = str(tmp_path / "does_not_exist.miz")
    elif break_original == "not_a_zip":
        original_path = str(tmp_path / "original.miz")
        Path(original_path).write_bytes(b"not a zip at all")
    else:
        original_path = str(tmp_path / "original_dir.miz")
        Path(original_path).mkdir()

    result = compute_mission_file_result(original_path, str(temp))

    assert result.error is None
    assert result.key == mission_key_from_bytes(temp.read_bytes())
    assert result.data == temp.read_bytes()


def test_unreadable_temp_entry_is_mission_file_error_not_a_crash(
    tmp_path: Path,
) -> None:
    """Stage 4 review required fix: a `.miz` whose `mission` entry can't
    actually be decompressed (unsupported compression method) must not
    propagate `NotImplementedError` -- it opens and lists cleanly, so
    `_validate_as_mission_zip` passes it, and only the later hash attempt
    hits the unreadable entry. With no original to fall back to, this
    becomes a `MissionFileResult.error`, same shape as every other
    unreadable-temp-copy case."""
    temp = _write_miz_with_unreadable_mission_entry(tmp_path / "temp.miz")

    result = compute_mission_file_result(None, str(temp))

    assert result.error is not None
    assert result.key is None
    assert result.data is None
    assert result.size_bytes is None


def test_unreadable_original_entry_falls_back_to_temp_key_not_a_crash(
    tmp_path: Path,
) -> None:
    """Same decompression-time failure as above, but on the *original*,
    with a perfectly good temp copy available -- must fall back to the
    temp copy's own key (plan wording: unreadable original -> fall back),
    not propagate `NotImplementedError` and not become
    `mission_file_error` (the temp copy being served is fine)."""
    original = _write_miz_with_unreadable_mission_entry(tmp_path / "original.miz")
    temp = _write_miz(tmp_path / "temp.miz")

    result = compute_mission_file_result(str(original), str(temp))

    assert result.error is None
    assert result.key == mission_key_from_bytes(temp.read_bytes())
    assert result.data == temp.read_bytes()


def test_oversized_original_falls_back_to_temp_key(tmp_path: Path) -> None:
    """Optional refinement from the Stage 4 review: the original's own
    "oversized" case had no dedicated test, though the shared
    `_read_file_bytes_capped` code path made it very likely already
    correct."""
    temp = _write_miz(tmp_path / "temp.miz")
    oversized_original = tmp_path / "original.miz"
    oversized_original.write_bytes(b"0" * (MAX_MISSION_FILE_SIZE_BYTES + 1))

    result = compute_mission_file_result(str(oversized_original), str(temp))

    assert result.error is None
    assert result.key == mission_key_from_bytes(temp.read_bytes())
    assert result.data == temp.read_bytes()


def test_fallback_key_when_mission_path_is_none(tmp_path: Path) -> None:
    """The Hook could not resolve `mission_path` at all this firing --
    same fallback as an unreadable path."""
    temp = _write_miz(tmp_path / "temp.miz")

    result = compute_mission_file_result(None, str(temp))

    assert result.error is None
    assert result.key == mission_key_from_bytes(temp.read_bytes())


def test_original_missing_mission_entry_does_not_trigger_fallback(
    tmp_path: Path,
) -> None:
    """A readable, valid zip that simply has no `mission` member is not
    "unreadable" or "not a valid zip" -- `mission_key_from_bytes` already
    tolerates a missing member, so the key is still computed from the
    original (now possibly a degenerate hash), never falling back to the
    temp copy."""
    original = _write_miz(tmp_path / "original.miz", mission_lua="not-a-mission-table")
    # Make the original's "mission" entry absent entirely, not just odd
    # content, by writing it under a different member name.
    with zipfile.ZipFile(original, "w") as archive:
        archive.writestr("not_mission", "irrelevant")
        archive.writestr("l10n/DEFAULT/dictionary", _DICTIONARY_LUA)
    temp = _write_miz(tmp_path / "temp.miz")

    result = compute_mission_file_result(str(original), str(temp))

    assert result.error is None
    assert result.key == mission_key_from_bytes(original.read_bytes())
    assert result.key != mission_key_from_bytes(temp.read_bytes())


@pytest.mark.parametrize(
    "break_temp",
    ["oversized", "not_a_zip", "missing_entry", "non_miz_suffix", "directory"],
)
def test_bad_temp_copy_is_mission_file_error_with_null_key(
    tmp_path: Path, break_temp: str
) -> None:
    """The content file (temp copy) is the one whose failure the plan's
    Stage 4 test list names explicitly -- `mission_file_error` set,
    `key`/`data`/`size_bytes` all `None` -- because there is then nothing
    to serve and no validated bytes to fall back on for the key either."""
    original = _write_miz(tmp_path / "original.miz")

    if break_temp == "oversized":
        temp_path = str(tmp_path / "temp.miz")
        Path(temp_path).write_bytes(b"0" * (MAX_MISSION_FILE_SIZE_BYTES + 1))
    elif break_temp == "not_a_zip":
        temp_path = str(tmp_path / "temp.miz")
        Path(temp_path).write_bytes(b"not a zip")
    elif break_temp == "missing_entry":
        temp_path = str(tmp_path / "temp.miz")
        with zipfile.ZipFile(temp_path, "w") as archive:
            archive.writestr("not_mission", "irrelevant")
    elif break_temp == "non_miz_suffix":
        temp_path = str(_write_miz(tmp_path / "temp.notmiz"))
    else:
        temp_path = str(tmp_path / "temp_dir.miz")
        Path(temp_path).mkdir()

    result = compute_mission_file_result(str(original), temp_path)

    assert result.error is not None
    assert result.key is None
    assert result.data is None
    assert result.size_bytes is None


def test_no_temp_mission_path_is_mission_file_error(tmp_path: Path) -> None:
    original = _write_miz(tmp_path / "original.miz")

    result = compute_mission_file_result(str(original), None)

    assert result.error is not None
    assert result.key is None


def test_result_accepts_an_in_memory_rebuilt_archive(tmp_path: Path) -> None:
    """Sanity check that `mission_key_from_bytes` works the same whether
    the bytes came from disk or were rebuilt in memory -- not a behaviour
    this module exposes to any runtime caller, just confirming the
    algorithm has no on-disk-only dependency (mirrors `mission-
    interpreter`'s own open-binary-stream test for `miz.mission_key.
    mission_key`)."""
    original_bytes = _write_miz(tmp_path / "a.miz").read_bytes()
    with zipfile.ZipFile(io.BytesIO(original_bytes)) as archive:
        mission_lua = archive.read("mission")
        dictionary_lua = archive.read("l10n/DEFAULT/dictionary")
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("l10n/DEFAULT/dictionary", dictionary_lua)
        archive.writestr("mission", mission_lua)

    assert mission_key_from_bytes(buffer.getvalue()) == mission_key_from_bytes(
        original_bytes
    )


def test_mission_file_result_is_frozen() -> None:
    result = MissionFileResult(key=None, size_bytes=None, data=None, error="x")
    with pytest.raises(AttributeError):
        result.error = None  # type: ignore[misc]
