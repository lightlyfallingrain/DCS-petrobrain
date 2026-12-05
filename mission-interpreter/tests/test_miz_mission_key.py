"""Tests for `miz.mission_key.mission_key` (BL-15 Stage 1, the reuse key,
U1). The committed expected hex value below is **the one constant the
collector's own Stage 4 test must copy verbatim** (module docstring) --
changing it here without changing it there breaks the drift check the
plan calls for."""

from __future__ import annotations

import io
import zipfile
from pathlib import Path

from fixtures.synthetic_mission import write_synthetic_miz

from miz.mission_key import mission_key

#: SHA-256 over the synthetic fixture's `mission` + `l10n/DEFAULT/dictionary`
#: entries (it carries no `l10n/DEFAULT/mapResource` member) -- computed
#: once and pinned here; the collector's Stage 4 test pins the identical
#: value against the identical fixture bytes.
_SYNTHETIC_FIXTURE_KEY = (
    "7a425f5639a7d0126b60765bc115858d82a3f4228897f5d22fa89674216f2d45"
)


def test_mission_key_is_64_lowercase_hex_chars(tmp_path: Path) -> None:
    key = mission_key(write_synthetic_miz(tmp_path / "synthetic.miz"))

    assert len(key) == 64
    assert key == key.lower()
    assert all(c in "0123456789abcdef" for c in key)


def test_mission_key_stable_across_identical_rezip(tmp_path: Path) -> None:
    """A byte-identical re-zip of the same Lua text hashes the same --
    the key must not depend on anything about the zip container itself
    (compression level, member order, timestamps)."""
    first = write_synthetic_miz(tmp_path / "a.miz")
    with zipfile.ZipFile(first) as archive:
        mission_lua = archive.read("mission")
        dictionary_lua = archive.read("l10n/DEFAULT/dictionary")

    second = tmp_path / "b.miz"
    with zipfile.ZipFile(second, "w", compression=zipfile.ZIP_STORED) as archive:
        # Deliberately different member order and compression than
        # `write_synthetic_miz` uses.
        archive.writestr("l10n/DEFAULT/dictionary", dictionary_lua)
        archive.writestr("mission", mission_lua)
        archive.writestr("theatre", "TestTheatre")

    assert mission_key(first) == mission_key(second)


def test_mission_key_changes_when_mission_entry_changes(tmp_path: Path) -> None:
    first = write_synthetic_miz(tmp_path / "a.miz")
    second = write_synthetic_miz(tmp_path / "b.miz", first_point_type="TakeOff")

    assert mission_key(first) != mission_key(second)


def test_mission_key_ignores_other_members(tmp_path: Path) -> None:
    """Changing a member outside the three hashed ones (here, `theatre`,
    a real top-level zip member this fixture also carries) must not
    change the key -- only `mission`/`l10n/DEFAULT/dictionary`/
    `l10n/DEFAULT/mapResource` are hashed."""
    with zipfile.ZipFile(write_synthetic_miz(tmp_path / "synthetic.miz")) as archive:
        mission_lua = archive.read("mission")
        dictionary_lua = archive.read("l10n/DEFAULT/dictionary")

    first = tmp_path / "a.miz"
    with zipfile.ZipFile(first, "w") as archive:
        archive.writestr("mission", mission_lua)
        archive.writestr("l10n/DEFAULT/dictionary", dictionary_lua)
        archive.writestr("theatre", "TestTheatre")

    second = tmp_path / "b.miz"
    with zipfile.ZipFile(second, "w") as archive:
        archive.writestr("mission", mission_lua)
        archive.writestr("l10n/DEFAULT/dictionary", dictionary_lua)
        archive.writestr("theatre", "SomeOtherTheatreString")

    assert mission_key(first) == mission_key(second)


def test_mission_key_missing_map_resource_does_not_change_the_hash(
    tmp_path: Path,
) -> None:
    """`l10n/DEFAULT/mapResource` absent entirely hashes the same as it
    never having been read -- its absence contributes nothing, not even
    an empty placeholder (module docstring)."""
    assert mission_key(write_synthetic_miz(tmp_path / "synthetic.miz")) == (
        _SYNTHETIC_FIXTURE_KEY
    )


def test_mission_key_accepts_an_open_binary_stream(tmp_path: Path) -> None:
    """`zipfile.ZipFile` accepts an already-open binary stream directly,
    not just a path -- a capability this module exposes for a future
    in-memory caller even though nothing in this subproject calls it that
    way today (`mission_key.py`'s own module docstring: no runtime caller
    at all since the Stage 0 probe findings)."""
    path = write_synthetic_miz(tmp_path / "synthetic.miz")
    data = path.read_bytes()

    with io.BytesIO(data) as buffer:
        assert mission_key(buffer) == mission_key(path)
