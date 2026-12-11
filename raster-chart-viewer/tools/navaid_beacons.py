"""A narrow, independent reader for `beacons.lua` -- DCS's own navaid
gazetteer (Stage 2.5, U15: the navaid gate needs each gate navaid's real
DCS position to compute its search ring).

This is **not** `world_model.dcs_data.beacons`. raster-chart-viewer has no
sanctioned cross-subproject import onto world-model (root `CLAUDE.md`,
"Module independence": the only in-process exceptions are body-layer <->
world-model and `dcs-coords`), so this file re-implements the same
regex-over-text-blocks parse narrowly, for only what the navaid gate
needs (id/callsign/type/DCS `x`/`z`); it does not carry world-model's own
`EXPECTED_BEACON_COUNT` theatre registry or its `airfield_group`
grouping, since neither is this tool's concern.

Two traps carried over from `world_model/src/dcs_data/beacons.py`'s own
docstring, because they are properties of the file format, not of that
module:

- `position = { x, y, z }` -- the *middle* value is elevation, not part
  of the DCS x/z ground plane. `x` and the position's own third value
  (`z` here) are the plane coordinates this tool needs.
- `positionGeo` (DCS's own lat/lon for the same beacon) is parsed and
  kept for inspection, but must never position or validate anything --
  checking a projection against `positionGeo` would test DCS against
  itself (`world-model/research/2026-09-03-m1-coordinate-transform-
  verification.md`, Finding 2). Geometry always comes from `position`.

Video game add-on context: a navaid here is a simulated DCS World radio
beacon, not a real-world aid to navigation.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

_TABLE_START = "beacons = {"
_BLOCK_START = "{"
_BLOCK_END = "};"

_DISPLAY_NAME_RE = re.compile(r"display_name\s*=\s*_\('([^']*)'\)")
_BEACON_ID_RE = re.compile(r"beaconId\s*=\s*'([^']*)'")
_TYPE_RE = re.compile(r"type\s*=\s*BEACON_TYPE_([A-Z_]+)")
_CALLSIGN_RE = re.compile(r"callsign\s*=\s*'([^']*)'")
_POSITION_RE = re.compile(
    r"position\s*=\s*\{\s*(-?[\d.]+)\s*,\s*(-?[\d.]+)\s*,\s*(-?[\d.]+)\s*\}"
)


@dataclass(frozen=True, slots=True)
class BeaconEntry:
    """One `beacons.lua` entry -- only the fields the navaid gate needs.
    `x`/`z` are DCS-plane metres from `position` (its first/third
    values); `beacon_id` is the file's own `beaconId`, kept so two
    entries with the same `callsign` (an airport's VOR and its DME,
    say) stay distinguishable."""

    beacon_id: str
    display_name: str
    beacon_type: str
    callsign: str
    x: float
    z: float


def _parse_block(block_text: str, path: Path) -> BeaconEntry:
    display_name_match = _DISPLAY_NAME_RE.search(block_text)
    beacon_id_match = _BEACON_ID_RE.search(block_text)
    type_match = _TYPE_RE.search(block_text)
    callsign_match = _CALLSIGN_RE.search(block_text)
    position_match = _POSITION_RE.search(block_text)
    missing = [
        name
        for name, match in (
            ("display_name", display_name_match),
            ("beaconId", beacon_id_match),
            ("type", type_match),
            ("callsign", callsign_match),
            ("position", position_match),
        )
        if match is None
    ]
    if missing:
        raise ValueError(f"{path}: block missing required field(s) {missing}")
    assert display_name_match is not None
    assert beacon_id_match is not None
    assert type_match is not None
    assert callsign_match is not None
    assert position_match is not None
    return BeaconEntry(
        beacon_id=beacon_id_match.group(1),
        display_name=display_name_match.group(1),
        beacon_type=type_match.group(1),
        callsign=callsign_match.group(1),
        x=float(position_match.group(1)),
        z=float(position_match.group(3)),
    )


def parse_beacons_lua(path: Path) -> list[BeaconEntry]:
    """Every entry in `path`'s `beacons = { ... }` table. Raises
    `ValueError` for a block missing a required field, or a block left
    unterminated at end of file (no matching `'};'`) -- this tool never
    guesses at a malformed navaid gazetteer."""
    entries: list[BeaconEntry] = []
    in_table = False
    block_lines: list[str] | None = None
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not in_table:
            if line == _TABLE_START:
                in_table = True
            continue
        if block_lines is None:
            if line == _BLOCK_START:
                block_lines = []
            continue
        if line == _BLOCK_END:
            entries.append(_parse_block("\n".join(block_lines), path))
            block_lines = None
            continue
        block_lines.append(line)
    if block_lines is not None:
        raise ValueError(f"{path}: unterminated block (no matching end marker)")
    return entries


#: Beacon types that print as a distinct point symbol on an en-route
#: chart and are plausible navaid-gate candidates (plan U15/U18): VOR
#: family (bearing/distance fixes) and the NDB-style airport homer.
#: Deliberately excludes `ILS_LOCALIZER`/`ILS_GLIDESLOPE`/`PRMG_*`
#: (per-runway approach aids, not charted as their own point symbol) and
#: `RSBN` (a Soviet-era system this chart does not print).
GATE_CANDIDATE_TYPES = (
    "VOR",
    "VOR_DME",
    "VORTAC",
    "DME",
    "TACAN",
    "AIRPORT_HOMER",
    "AIRPORT_HOMER_WITH_MARKER",
    "HOMER",
)


def gate_candidates(entries: list[BeaconEntry]) -> list[BeaconEntry]:
    """`entries` restricted to `GATE_CANDIDATE_TYPES`, in file order."""
    return [e for e in entries if e.beacon_type in GATE_CANDIDATE_TYPES]


#: The short type name in a gate ring's id, as the chart reader would say it.
_RING_TYPE_NAMES = {
    "VOR": "VOR",
    "VOR_DME": "VORDME",
    "VORTAC": "VORTAC",
    "DME": "DME",
    "TACAN": "TACAN",
    "AIRPORT_HOMER": "NDB",
    "AIRPORT_HOMER_WITH_MARKER": "NDB",
    "HOMER": "NDB",
}


def gate_ring_ids(candidates: list[BeaconEntry]) -> list[tuple[str, BeaconEntry]]:
    """One ring id per candidate beacon, in order: `<callsign>.<type>`
    (`KTN.NDB`, `KTN.VORDME`), with `.2`, `.3` appended when even that
    repeats (Syria has two `AKR` TACANs 349 km apart).

    A callsign alone is not an id: in Syria's `beacons.lua` 17 callsigns
    name two or three beacons -- an airfield's NDB and its VOR/DME, up
    to 9 km apart -- and keying by callsign drew one beacon's ring while
    the report scored the tap against the other (user, 2026-12-12:
    "KTN - there's NDB and TACAN but only one circle. Which beacon?").
    The push and the report both take ids from here, so they cannot
    disagree."""
    out: list[tuple[str, BeaconEntry]] = []
    used: set[str] = set()
    for beacon in candidates:
        base = f"{beacon.callsign}.{_RING_TYPE_NAMES.get(beacon.beacon_type, beacon.beacon_type)}"
        ring_id = base
        n = 2
        while ring_id in used:
            ring_id = f"{base}.{n}"
            n += 1
        used.add(ring_id)
        out.append((ring_id, beacon))
    return out


def beacons_lua_path(dcs_install: Path, terrain: str) -> Path:
    """`Mods/terrains/<terrain>/beacons.lua` -- confirmed directly
    against the installed Syria terrain (2026-12-12), which has no
    `map/` subdirectory in this path. `world_model/src/dcs_data/
    beacons.py`'s own docstring claims `Mods/terrains/<Terrain>/map/
    beacons.lua`; that claim is stale/unverified for this install and
    is flagged in `world-model/research/` rather than carried over
    here, per root `CLAUDE.md`'s "verify against the installed DCS
    version" rule."""
    return dcs_install / "Mods" / "terrains" / terrain / "beacons.lua"
