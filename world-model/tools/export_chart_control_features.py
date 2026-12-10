#!/usr/bin/env python3
"""Export DCS-authoritative control features for the chart-fit acceptance
gate (`plans/hq-chart-layers/plan.md` Stage 2c). Read-only against the
installed DCS tree and, optionally, an already-built region store --
nothing here writes into either.

Four feature kinds, three of them optional:

- **`navaid`** -- always available: every `beacons.lua` entry, parsed
  through the existing `dcs_data.beacons.parse_beacons_lua` (no
  re-derivation; DCS-authoritative `x`/`z`, zero geometry uncertainty of
  its own -- see that module's docstring on why `positionGeo` is never
  used to position anything).
- **`runway_axis`** -- always available: the ILS/PRMG localizer and
  glideslope beacon positions `build.ingest_beacons`' same-system pairing
  rule already identifies, one point per antenna (not the midpoint --
  the chart-fit gate wants individual DCS points, not the derived
  antenna-to-antenna segment `ingest_beacons` builds for the world-model
  layer itself).
- **`road_junction`** -- only if `--sqlite` names a built region store
  (`world-model/src/store`) that holds `kind="junction"` rows
  (`roadnet.junctions`). Silently empty otherwise -- a missing store is
  not an error, per the plan's "if one is given".
- **`runway_end`** -- only if `--runway-probe-output` names a
  `runway_probe.lua` output file (Stage 2a); not implemented yet, since
  no live-mission run of that probe has happened as of this tool's first
  use (2a recon, "Unresolved") -- a path that does not parse is reported,
  never guessed at.

Output is the same point-record JSON shape `raster-chart-viewer/tools/
fit_chart.py` reads and writes (`id`, `kind`, `label`, `xz`, `xz_source`,
`role`, `status`, `predicted_px`, `px`, `px_source`, `uncertainty_m`) --
`role="acceptance"`, `status="predicted"`, `px`/`predicted_px`/
`px_source`/`uncertainty_m` left `null`. This tool only ever states a
DCS-side fact; picking each feature's printed chart pixel is a separate,
by-eye step (`fit_chart.py crops`), never guessed here.

Run from `world-model/`:

    .venv/bin/python tools/export_chart_control_features.py \\
        --theatre Syria --beacons <beacons.lua> --out <path> \\
        [--sqlite <theatre-full.sqlite>] [--runway-probe-output <path>]
"""

from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from pathlib import Path
from typing import Any

_WORLD_MODEL_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_WORLD_MODEL_ROOT / "src"))
sys.path.insert(0, str(_WORLD_MODEL_ROOT.parent / "dcs-coords" / "src"))

from build.ingest_beacons import _RUNWAY_SYSTEMS
from dcs_data.beacons import BeaconEntry, parse_beacons_lua
from store.reader import all_features


def _point_record(
    record_id: str,
    kind: str,
    label: str,
    xz: tuple[float, float],
    xz_source: str,
) -> dict[str, Any]:
    return {
        "id": record_id,
        "kind": kind,
        "label": label,
        "xz": list(xz),
        "xz_source": xz_source,
        "role": "acceptance",
        "status": "predicted",
        "predicted_px": None,
        "px": None,
        "px_source": None,
        "uncertainty_m": None,
    }


def export_navaids(entries: list[BeaconEntry]) -> list[dict[str, Any]]:
    """One record per `beacons.lua` entry -- DCS-authoritative `x`/`z`,
    no re-derivation."""
    return [
        _point_record(
            record_id=f"navaid_{entry.beacon_id}",
            kind="navaid",
            label=f"{entry.display_name} ({entry.beacon_type}, {entry.callsign})",
            xz=(entry.x, entry.z),
            xz_source="beacons.lua",
        )
        for entry in entries
    ]


def export_runway_axes(entries: list[BeaconEntry]) -> list[dict[str, Any]]:
    """One record per localizer/glideslope antenna that has a same-
    system partner (`ingest_beacons._RUNWAY_SYSTEMS`'s own pairing rule
    -- never re-derived here, only reused). The airfield group's
    `beacons.lua` entries are grouped by `airfield_group` first, mirroring
    `ingest_beacons.ingest_beacons`'s own grouping, so a localizer/
    glideslope pair from two different airfields is never mismatched."""
    groups: dict[str, list[BeaconEntry]] = {}
    for entry in entries:
        if entry.airfield_group is not None:
            groups.setdefault(entry.airfield_group, []).append(entry)

    records: list[dict[str, Any]] = []
    for group_beacons in groups.values():
        by_type = {b.beacon_type: b for b in group_beacons}
        display_name = group_beacons[0].display_name
        for system, localizer_type, glideslope_type in _RUNWAY_SYSTEMS:
            localizer = by_type.get(localizer_type)
            glideslope = by_type.get(glideslope_type)
            if localizer is None or glideslope is None:
                continue
            for role_label, beacon in (("loc", localizer), ("gs", glideslope)):
                records.append(
                    _point_record(
                        record_id=f"runway_axis_{beacon.beacon_id}",
                        kind="runway_axis",
                        label=f"{display_name} {system} {role_label} ({beacon.callsign})",
                        xz=(beacon.x, beacon.z),
                        xz_source="beacons.lua",
                    )
                )
    return records


def export_road_junctions(sqlite_path: Path) -> list[dict[str, Any]]:
    """Every `kind="junction"` row in the given region store. Returns an
    empty list if the store has none (never an error -- see module
    docstring)."""
    conn = sqlite3.connect(sqlite_path)
    try:
        features = all_features(conn, kinds=["junction"])
    finally:
        conn.close()

    records: list[dict[str, Any]] = []
    for feature in features:
        if feature.geom_type != "Point" or not feature.geometry:
            continue
        x, z = feature.geometry[0]
        degree = feature.tags.get("degree")
        records.append(
            _point_record(
                record_id=f"road_junction_{feature.id}",
                kind="road_junction",
                label=f"junction {feature.id} (degree={degree})",
                xz=(x, z),
                xz_source="routes",
            )
        )
    return records


def export_runway_ends(_probe_output_path: Path) -> list[dict[str, Any]]:
    """Not implemented: `runway_probe.lua`'s own field layout is not yet
    reproduced-locally (Stage 2a recon, "Unresolved" -- only Hoggit's
    documented fields, unconfirmed against a live run). Raises
    `NotImplementedError` naming the gap rather than guessing at a
    schema no live run has confirmed."""
    raise NotImplementedError(
        "runway_probe.lua has not been run on a live DCS mission yet "
        "(Stage 2a recon, 'Unresolved') -- its output's field layout is "
        "not confirmed, so runway_end export is not implemented"
    )


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--theatre", required=True)
    parser.add_argument("--beacons", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--sqlite", type=Path, default=None)
    parser.add_argument("--runway-probe-output", type=Path, default=None)
    args = parser.parse_args(argv)

    entries = parse_beacons_lua(args.beacons, args.theatre)

    records = export_navaids(entries) + export_runway_axes(entries)

    if args.sqlite is not None:
        if not args.sqlite.is_file():
            raise ValueError(f"--sqlite path does not exist: {args.sqlite}")
        records += export_road_junctions(args.sqlite)

    if args.runway_probe_output is not None:
        records += export_runway_ends(args.runway_probe_output)

    args.out.write_text(json.dumps(records, indent=2), encoding="utf-8")
    by_kind: dict[str, int] = {}
    for record in records:
        by_kind[record["kind"]] = by_kind.get(record["kind"], 0) + 1
    print(f"wrote {len(records)} control features -> {args.out} ({by_kind})")


if __name__ == "__main__":
    main()
