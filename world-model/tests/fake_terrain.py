"""Test helpers for the gatherer's terrain side (WM-M17): a registered
theatre's store made from its registered region, and a mixin giving a fake
collector the client's mission/terrain-file calls on top of its own
`theatre()`, `towns_lua()` and `beacons_lua()`."""

import sqlite3
from pathlib import Path

from build.region import REGIONS
from gather.client import UNCHANGED, DcsFile, MissionStart
from gather.processing import theatre_store_path
from store.models import Region
from store.writer import create_store_if_missing


def make_theatre_store(world_model_dir: Path, theatre: str) -> bool:
    """`theatre`'s empty store with its registered region; True when made."""
    definition = REGIONS[f"{theatre.lower()}-full"]
    return create_store_if_missing(
        theatre_store_path(world_model_dir, theatre),
        Region(
            name=definition.name,
            theatre=definition.theatre,
            centre_x=definition.centre_x,
            centre_z=definition.centre_z,
            half_extent_x_m=definition.half_extent_x_m,
            half_extent_z_m=definition.half_extent_z_m,
            built_at="2026-12-30T00:00:00+00:00",
        ),
    )


def count_kind(store_path: Path, kind: str) -> int:
    """Rows of `kind` in the store."""
    store = sqlite3.connect(store_path)
    try:
        row = store.execute(
            "SELECT COUNT(*) FROM feature WHERE kind = ?", (kind,)
        ).fetchone()
    finally:
        store.close()
    return int(row[0])


class TerrainFilesMixin:
    """`mission()` from the fake's `theatre()` and `sequence` (default 1);
    `terrains()` from `installed` (default none listed); `dcs_file()` from
    `towns_lua()`/`beacons_lua()` when the fake has them, versioned by
    `file_version` (default "v1"), `UNCHANGED` when asked with it."""

    def theatre(self) -> str | None:
        raise NotImplementedError

    def mission(self) -> MissionStart | None:
        theatre = self.theatre()
        return (
            None
            if theatre is None
            else MissionStart(theatre, getattr(self, "sequence", 1))
        )

    def terrains(self) -> list[str] | None:
        installed: list[str] | None = getattr(self, "installed", [])
        return installed

    def dcs_file(
        self, theatre: str, name: str, if_modified_since: str | None = None
    ) -> DcsFile | str | None:
        getter = getattr(self, name.replace(".lua", "_lua"), None)
        text = getter(theatre) if getter is not None else None
        if text is None:
            return None
        version: str = getattr(self, "file_version", "v1")
        if if_modified_since is not None and if_modified_since == version:
            return UNCHANGED
        return DcsFile(text, version)
