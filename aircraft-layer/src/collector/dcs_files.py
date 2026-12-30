"""Read-only access to the few DCS install files world-model needs (WM-M14).

world-model runs on another machine and has no DCS install; it asks the
collector which terrains are installed and, per terrain, for `towns.lua`
(named places) and `beacons.lua` (navaids, WM-M15), each mission start with
the version it holds (WM-M17: `ETag` / `If-None-Match`, from the file's
nanosecond modification time and size, so a rewrite within the same second
still counts; one `stat` per file when unchanged). Only the fixed file
names below are served, and only from `<install>/Mods/terrains/<theatre>/`:
the theatre is checked to be a plain name, matched to its folder ignoring
case (DCS's mission theatre name and the folder name may differ in case),
and the resolved path must stay under `Mods/terrains`. The install is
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

#: More terrain folders than this is not a DCS install.
MAX_TERRAINS = 256


class DcsFileUnavailable(Exception):
    """The file is not served, missing, or unreadable."""


def list_terrains(install: Path) -> list[str]:
    """Installed terrain folder names (plain names holding a served file),
    sorted; at most `MAX_TERRAINS`."""
    terrains = install / "Mods" / "terrains"
    try:
        entries = sorted(p.name for p in terrains.iterdir() if p.is_dir())
    except OSError:
        return []
    names = [
        name
        for name in entries
        if _THEATRE_RE.fullmatch(name) is not None
        and any(
            terrains.joinpath(name, *relative).is_file()
            for relative in SERVED_FILES.values()
        )
    ]
    return names[:MAX_TERRAINS]


def terrain_file_etag(install: Path, theatre: str, name: str) -> str:
    """`name`'s HTTP entity tag: nanosecond modification time and size, or
    `DcsFileUnavailable`."""
    path = _terrain_file(install, theatre, name)
    try:
        stat = path.stat()
    except OSError as exc:
        raise DcsFileUnavailable(f"{theatre}/{name}: {exc}") from exc
    return f'"{stat.st_mtime_ns}-{stat.st_size}"'


def _terrain_file(install: Path, theatre: str, name: str) -> Path:
    relative = SERVED_FILES.get(name)
    if relative is None or _THEATRE_RE.fullmatch(theatre) is None:
        raise DcsFileUnavailable(f"not served: {theatre[:64]!r}/{name[:64]!r}")
    terrains = (install / "Mods" / "terrains").resolve()
    path = terrains.joinpath(_folder(terrains, theatre), *relative).resolve()
    if not path.is_relative_to(terrains):
        raise DcsFileUnavailable(f"outside the terrains folder: {theatre!r}/{name!r}")
    return path


def _folder(terrains: Path, theatre: str) -> str:
    """The terrain folder named `theatre`, ignoring case; `theatre` itself
    when there is none (the path is then missing)."""
    if terrains.joinpath(theatre).is_dir():
        return theatre
    wanted = theatre.casefold()
    try:
        for entry in terrains.iterdir():
            if entry.name.casefold() == wanted and entry.is_dir():
                return entry.name
    except OSError:
        pass
    return theatre


def read_terrain_file(install: Path, theatre: str, name: str) -> bytes:
    """The bytes of `name` for `theatre`, or `DcsFileUnavailable`."""
    path = _terrain_file(install, theatre, name)
    try:
        if not path.is_file() or path.stat().st_size > MAX_FILE_BYTES:
            raise DcsFileUnavailable(f"no such file: {theatre}/{name}")
        return path.read_bytes()
    except OSError as exc:
        raise DcsFileUnavailable(f"{theatre}/{name}: {exc}") from exc
