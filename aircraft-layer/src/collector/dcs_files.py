"""Read-only access to the few DCS install files world-model needs (WM-M14).

world-model runs on another machine and has no DCS install; it asks the
collector for a theatre's `towns.lua` (named places) and `beacons.lua`
(navaids, WM-M15) once per theatre. Only
the fixed file names below are served, and only from
`<install>/Mods/terrains/<theatre>/`: the theatre is checked to be a plain
name and the resolved path must stay under `Mods/terrains`. The install is
never written.
"""

from __future__ import annotations

import re
from pathlib import Path

#: The served name -> its path under the theatre's terrain folder.
SERVED_FILES: dict[str, tuple[str, ...]] = {
    "towns.lua": ("map", "towns.lua"),
    "beacons.lua": ("beacons.lua",),
}

#: Syria's `towns.lua` is about 100 KB and `beacons.lua` smaller; anything
#: far bigger is not that file.
MAX_FILE_BYTES = 4 * 1024 * 1024

_THEATRE_RE = re.compile(r"[A-Za-z0-9_]{1,64}")


class DcsFileUnavailable(Exception):
    """The file is not served, missing, or unreadable."""


def read_terrain_file(install: Path, theatre: str, name: str) -> bytes:
    """The bytes of `name` for `theatre`, or `DcsFileUnavailable`."""
    relative = SERVED_FILES.get(name)
    if relative is None or _THEATRE_RE.fullmatch(theatre) is None:
        raise DcsFileUnavailable(f"not served: {theatre[:64]!r}/{name[:64]!r}")
    terrains = (install / "Mods" / "terrains").resolve()
    path = terrains.joinpath(theatre, *relative).resolve()
    if not path.is_relative_to(terrains):
        raise DcsFileUnavailable(f"outside the terrains folder: {theatre!r}/{name!r}")
    try:
        if not path.is_file() or path.stat().st_size > MAX_FILE_BYTES:
            raise DcsFileUnavailable(f"no such file: {theatre}/{name}")
        return path.read_bytes()
    except OSError as exc:
        raise DcsFileUnavailable(f"{theatre}/{name}: {exc}") from exc
