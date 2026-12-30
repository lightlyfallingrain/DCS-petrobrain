"""A store for any DCS terrain, from the terrain's own files (WM-M17).

```
beacons.lua ─► registered theatre? THEATRE_PROJECTIONS : fit_projection(position/positionGeo)
towns.lua ───► region = towns (projected) ∪ beacons, padded REGION_PAD_M per side
           ──► <theatre>-full.sqlite: region row (+ fitted projection in meta)
```

The region bounds what is stored; DCS's own terrain bounds what DCS can
answer. Same method the registered regions were derived by
(`tools/derive_afghanistan_full_region.py`). Neither the projection nor the
region is refitted when a file changes later; the files' contents are
(`gather.runner`).
"""

import datetime
from pathlib import Path

from dcs_coords import register_projection, wgs84_to_dcs
from dcs_coords.fit import GeoPair, fit_projection
from dcs_coords.projections import THEATRE_PROJECTIONS
from dcs_data.beacons import BeaconEntry, parse_beacons_text
from dcs_data.towns import TownEntry, parse_towns_text
from store.models import Region
from store.theatre import is_theatre_name
from store.writer import create_store_if_missing

from .processing import theatre_store_path

#: Padding beyond the outermost town or beacon, as the registered regions.
REGION_PAD_M = 30_000.0


def derive_region(
    theatre: str, towns: list[TownEntry], beacons: list[BeaconEntry]
) -> Region:
    """The padded rectangle around every town and beacon. `theatre` must be
    convertible (`dcs_coords.has_projection`). `ValueError` with neither."""
    xs = [b.x for b in beacons]
    zs = [b.z for b in beacons]
    for town in towns:
        x, z = wgs84_to_dcs(theatre, town.lat, town.lon)
        xs.append(x)
        zs.append(z)
    if not xs:
        raise ValueError(f"no towns.lua or beacons.lua entry for {theatre!r}")
    return Region(
        name=f"{theatre.lower()}-full",
        theatre=theatre,
        centre_x=(min(xs) + max(xs)) / 2,
        centre_z=(min(zs) + max(zs)) / 2,
        half_extent_x_m=(max(xs) - min(xs)) / 2 + REGION_PAD_M,
        half_extent_z_m=(max(zs) - min(zs)) / 2 + REGION_PAD_M,
        built_at=datetime.datetime.now(datetime.UTC).isoformat(),
    )


def create_theatre_store(
    world_model_dir: Path,
    theatre: str,
    towns_text: str | None,
    beacons_text: str | None,
) -> bool:
    """Create `theatre`'s store from its files unless it exists; True when
    created. An unregistered terrain's projection is fitted from
    `beacons.lua` and registered in this process. `ValueError` (a
    `FitRefused` among them) when the files do not parse, do not fit, or
    give no point."""
    if not is_theatre_name(theatre):
        raise ValueError(f"not a theatre name: {theatre[:64]!r}")
    if theatre_store_path(world_model_dir, theatre).exists():
        return False
    towns = parse_towns_text(towns_text) if towns_text is not None else []
    beacons = parse_beacons_text(beacons_text) if beacons_text is not None else []
    fitted = None
    if theatre not in THEATRE_PROJECTIONS:
        fitted = fit_projection(
            [GeoPair(b.x, b.z, b.lat, b.lon) for b in beacons],
            f"{theatre} beacons.lua",
        ).params
        register_projection(theatre, fitted)
    region = derive_region(theatre, towns, beacons)
    return create_store_if_missing(
        theatre_store_path(world_model_dir, theatre), region, fitted
    )
