"""`tools/navaid_beacons.py` -- the narrow, independent `beacons.lua`
reader the navaid gate (Stage 2.5, U15) uses for each candidate's real
DCS position. The `_WORLD_ENTRY`/`_AIRFIELD_ENTRIES` fixtures below are
the same verbatim Syria `beacons.lua` text `world-model/tests/
test_beacons_lua.py` already pins (provenance there), reused here rather
than invented, so this narrower parser is checked against the identical
real-world block. Video game add-on context: a navaid here is a
simulated DCS World radio beacon, nothing real-world."""

from __future__ import annotations

from pathlib import Path

import pytest
from navaid_beacons import (
    GATE_CANDIDATE_TYPES,
    BeaconEntry,
    gate_candidates,
    gate_ring_ids,
    parse_beacons_lua,
)

_WORLD_ENTRY = """\
	{
		display_name = _('BANIAS');
		beaconId = 'world_0';
		type = BEACON_TYPE_AIRPORT_HOMER;
		callsign = 'BAN';
		frequency = 304000.000000;
		position = { 22735.679688, 7.987951, 5935.380859 };
		direction = 0.000000;
		positionGeo = { latitude = 35.228286, longitude = 35.957919 };
		sceneObjects = {'t:138619822'};
	};"""

# `airfield21_0` (ILS glideslope -- not a gate candidate) and
# `airfield21_6` (DME -- a gate candidate), both real Latakia entries,
# same provenance as `_WORLD_ENTRY` above.
_AIRFIELD_ENTRIES = """\
	{
		display_name = _('LATAKIA');
		beaconId = 'airfield21_0';
		type = BEACON_TYPE_ILS_GLIDESLOPE;
		callsign = 'IBA';
		frequency = 109100000.000000;
		position = { 43058.035156, 28.401319, 5704.970703 };
		direction = -1.444000;
		positionGeo = { latitude = 35.411208, longitude = 35.948517 };
		sceneObjects = {'t:380250018'};
	};
	{
		display_name = _('LATAKIA');
		beaconId = 'airfield21_6';
		type = BEACON_TYPE_DME;
		callsign = 'IBA';
		frequency = 109100000.000000;
		position = { 43058.035156, 28.401319, 5704.970703 };
		direction = 0.000000;
		positionGeo = { latitude = 35.411208, longitude = 35.948517 };
		sceneObjects = {'t:380250018'};
	};"""


def _lua(body: str) -> str:
    return (
        "dofile('Scripts/Database/wsTypes.lua')\n"
        "beaconsTableFormat = 2\n"
        "beacons = {\n"
        f"{body}\n"
        "}\n"
    )


def test_parse_beacons_lua_reads_the_real_world_entry(tmp_path: Path) -> None:
    path = tmp_path / "beacons.lua"
    path.write_text(_lua(_WORLD_ENTRY), encoding="utf-8")
    entries = parse_beacons_lua(path)
    assert entries == [
        BeaconEntry(
            beacon_id="world_0",
            display_name="BANIAS",
            beacon_type="AIRPORT_HOMER",
            callsign="BAN",
            x=22735.679688,
            z=5935.380859,
        )
    ]


def test_parse_beacons_lua_keeps_the_positions_third_value_not_the_middle_one(
    tmp_path: Path,
) -> None:
    # The pinned trap (module docstring, and `world-model`'s own test of
    # the same real entry): `position`'s middle value (7.987951) is
    # elevation, not `z` -- a transposed parser would report that
    # instead of the real `z` (5935.380859).
    path = tmp_path / "beacons.lua"
    path.write_text(_lua(_WORLD_ENTRY), encoding="utf-8")
    entry = parse_beacons_lua(path)[0]
    assert entry.z == pytest.approx(5935.380859)
    assert entry.z != pytest.approx(7.987951)


def test_parse_beacons_lua_ignores_text_before_the_table(tmp_path: Path) -> None:
    path = tmp_path / "beacons.lua"
    path.write_text(_lua(_WORLD_ENTRY), encoding="utf-8")
    entries = parse_beacons_lua(path)
    assert len(entries) == 1  # the dofile/table-format lines above are not blocks


def test_parse_beacons_lua_rejects_a_block_missing_a_required_field(
    tmp_path: Path,
) -> None:
    broken = _WORLD_ENTRY.replace("callsign = 'BAN';\n\t\t", "")
    path = tmp_path / "beacons.lua"
    path.write_text(_lua(broken), encoding="utf-8")
    with pytest.raises(ValueError, match="callsign"):
        parse_beacons_lua(path)


def test_parse_beacons_lua_rejects_an_unterminated_block(tmp_path: Path) -> None:
    path = tmp_path / "beacons.lua"
    # Drop the closing `};` of the one block -- `block_lines` is never
    # reset to `None`, so the file ends mid-block.
    truncated = _WORLD_ENTRY.rsplit("\n", 1)[0]
    path.write_text(_lua(truncated), encoding="utf-8")
    with pytest.raises(ValueError, match="unterminated"):
        parse_beacons_lua(path)


def test_gate_candidates_excludes_ils_but_keeps_dme_and_airport_homer(
    tmp_path: Path,
) -> None:
    path = tmp_path / "beacons.lua"
    path.write_text(_lua(_WORLD_ENTRY + "\n" + _AIRFIELD_ENTRIES), encoding="utf-8")
    entries = parse_beacons_lua(path)
    assert len(entries) == 3
    candidates = gate_candidates(entries)
    assert [c.beacon_id for c in candidates] == ["world_0", "airfield21_6"]
    assert {c.beacon_type for c in candidates} <= set(GATE_CANDIDATE_TYPES)
    assert "ILS_GLIDESLOPE" not in GATE_CANDIDATE_TYPES


def test_gate_ring_ids_gives_each_beacon_of_a_shared_callsign_its_own_ring() -> None:
    def beacon(bid: str, kind: str, callsign: str) -> BeaconEntry:
        return BeaconEntry(bid, "X", kind, callsign, 0.0, 0.0)

    ids = gate_ring_ids(
        [
            beacon("world_3", "AIRPORT_HOMER", "KTN"),
            beacon("world_10", "VOR_DME", "KTN"),
            beacon("world_20", "TACAN", "AKR"),
            beacon("world_21", "TACAN", "AKR"),
            beacon("world_22", "TACAN", "AKR"),
        ]
    )
    assert [(i, b.beacon_id) for i, b in ids] == [
        ("KTN.NDB", "world_3"),
        ("KTN.VORDME", "world_10"),
        ("AKR.TACAN", "world_20"),
        ("AKR.TACAN.2", "world_21"),
        ("AKR.TACAN.3", "world_22"),
    ]
