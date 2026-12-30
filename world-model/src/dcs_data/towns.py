"""Parses `Mods/terrains/<Terrain>/map/towns.lua` -- DCS's offline named-place
gazetteer.

Format (confirmed exhaustively against the full Syria dump, see
`world-model/research/2026-09-03-m5-nodes-lua-probe.txt`): a single global
`towns = { ... }` table, one line per entry, closed by a bare `}`:

    ["Aleppo"] = { latitude = 36.219471, longitude = 37.142091, display_name = _("Aleppo")},

Exactly three fields per entry -- no category, type, radius, or extent.
`parse_towns_lua` returns a `list`, never a `dict`: **31 of Syria's 1,182
entries share a name with another entry at a different coordinate** (all
real, distinct places), so a dict keyed by name would silently discard 31
real places. This is a deliberate scope guard, not an oversight -- see
`test_towns_lua.py`'s duplicate-name test.

No per-theatre entry count (WM-M17): any terrain module's file parses,
and a DCS update that adds or removes places is taken as it is. A line of
another shape, or a file with no entry, still fails loudly.
"""

import re
from dataclasses import dataclass
from pathlib import Path

_TABLE_START = "towns = {"
_TABLE_END = "}"

_ENTRY_RE = re.compile(
    r'^\["(?P<name>[^"]*)"\]\s*=\s*\{\s*'
    r"latitude\s*=\s*(?P<lat>-?\d+(?:\.\d+)?)\s*,\s*"
    r"longitude\s*=\s*(?P<lon>-?\d+(?:\.\d+)?)\s*,\s*"
    r'display_name\s*=\s*_\("(?P<display_name>[^"]*)"\)\s*\}\s*,?\s*$'
)


@dataclass(frozen=True)
class TownEntry:
    """One `towns.lua` entry. `name` is the table key; `display_name` is
    the (usually identical) label DCS shows the player -- kept separate
    since nothing guarantees the two always match."""

    name: str
    display_name: str
    lat: float
    lon: float


def parse_towns_lua(path: Path) -> list[TownEntry]:
    """Parse a `towns.lua` file at `path` into a list of `TownEntry`.

    Strict and fully-anchored: any non-blank line inside the `towns = {
    ... }` table that does not match the expected entry shape raises
    `ValueError` rather than being skipped, and so does a file with no
    entry.
    """
    return parse_towns_text(path.read_text(encoding="utf-8"))


def parse_towns_text(text: str) -> list[TownEntry]:
    """`parse_towns_lua` on the file's text, for a caller that received it
    rather than reading it (the gatherer, from the collector; WM-M14)."""
    entries: list[TownEntry] = []
    in_table = False
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not in_table:
            if line == _TABLE_START:
                in_table = True
            continue
        if line == _TABLE_END:
            break
        if not line:
            continue
        match = _ENTRY_RE.match(line)
        if match is None:
            raise ValueError(f"Unparseable towns.lua entry: {line!r}")
        entries.append(
            TownEntry(
                name=match["name"],
                display_name=match["display_name"],
                lat=float(match["lat"]),
                lon=float(match["lon"]),
            )
        )

    if not entries:
        raise ValueError("towns.lua holds no entry -- format may have changed")
    return entries
