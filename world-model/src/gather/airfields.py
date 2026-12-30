"""Airfields, runways and navaids from DCS without a theatre build (WM-M15).

```
world.getAirbases() once per mission (raw, every category)
  ──► category 0, theatre-built (decision D2): an `airfield` point each;
      one without runways gets subtype `helipad`, which `nearest_airfield`
      skips and `find_place_by_name` still finds
  ──► each runway: a `runway` line, centre ± length / 2 along its heading
  ──► theatre store: every gathered airfield/runway row replaced

beacons.lua from the collector, again whenever the file changes (WM-M17)
  ──► `parse_beacons_text` + `ingest_beacons` (the build's own) ──► `navaid`
      rows only: airfields and runways come from getAirbases, exact
```

Other categories (a mission's FARPs, ships) are units, not world data, and
are dropped. **Runway heading**: DCS's `course` is the negative of the true
heading in radians; P1's runway "27" read `course` 1.504 rad, 274° true,
which fits 27 (270° magnetic) with Syria's ~4° east variation.
"""

import datetime
import math
import sqlite3
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from build.ingest_beacons import ingest_beacons
from dcs_data.beacons import parse_beacons_text
from store.models import Source, StoredFeature
from store.reader import load_only_region
from store.schema import check_schema_version
from store.theatre import set_file_version
from store.writer import (
    delete_features_of_source,
    insert_source,
    replace_features_by_ref_prefix,
)

AIRBASES_SOURCE_NAME = "DCS world.getAirbases (via the collector)"
BEACONS_SOURCE_NAME = "DCS beacons.lua (via the collector)"
#: The deprecated full build's source for the same file (`build.pipeline`).
LEGACY_BEACONS_SOURCE_NAME = "beacons.lua"
BEACONS_FILE_NAME = "beacons.lua"
#: `Airbase.Category.AIRDROME`: every base built into the theatre (P1: all
#: 225 on Syria, with and without runways).
THEATRE_CATEGORY = 0
HELIPAD = "helipad"


@dataclass(frozen=True)
class Airbase:
    name: str
    category: int
    x: float
    z: float


@dataclass(frozen=True)
class Runway:
    #: 0-based index into the airbase list.
    airbase: int
    name: str
    course_rad: float
    length_m: float
    width_m: float
    x: float
    z: float


@dataclass(frozen=True)
class AirbaseCounts:
    airfields: int
    helipads: int
    runways: int
    #: Bases left out, by DCS category.
    dropped: dict[int, int]


def runway_heading_deg(course_rad: float) -> float:
    """True heading of a runway's direction from DCS's `course`."""
    return math.degrees(-course_rad) % 360.0


def airbase_features(
    airbases: Sequence[Airbase], runways: Sequence[Runway], source_id: int | None
) -> tuple[list[StoredFeature], AirbaseCounts]:
    """`airfield` and `runway` rows for the theatre's own bases."""
    features: list[StoredFeature] = []
    dropped: dict[int, int] = {}
    with_runways = {r.airbase for r in runways}
    helipads = 0
    for k, base in enumerate(airbases):
        if base.category != THEATRE_CATEGORY:
            dropped[base.category] = dropped.get(base.category, 0) + 1
            continue
        helipad = k not in with_runways
        helipads += helipad
        features.append(
            StoredFeature(
                kind="airfield",
                geom_type="Point",
                geometry=[(base.x, base.z)],
                name=base.name or None,
                subtype=HELIPAD if helipad else None,
                tags={"derivation": "dcs_airbase"},
                source_id=source_id,
                source_ref=f"airbase/{k}",
                provenance={"geometry": "dcs", "name": "dcs"},
                confidence={"geometry": "high", "name": "high"},
                position_uncertainty_m=0.0,
            )
        )
    runway_count = 0
    for j, runway in enumerate(runways):
        base = airbases[runway.airbase]
        if base.category != THEATRE_CATEGORY:
            continue
        heading = runway_heading_deg(runway.course_rad)
        half = runway.length_m / 2.0
        dx = math.cos(math.radians(heading)) * half
        dz = math.sin(math.radians(heading)) * half
        runway_count += 1
        features.append(
            StoredFeature(
                kind="runway",
                geom_type="LineString",
                geometry=[
                    (runway.x - dx, runway.z - dz),
                    (runway.x + dx, runway.z + dz),
                ],
                name=base.name or None,
                subtype=None,
                tags={
                    "orientation_deg": heading,
                    "runway_name": runway.name,
                    "length_m": runway.length_m,
                    "width_m": runway.width_m,
                },
                source_id=source_id,
                source_ref=f"runway/{j}",
                provenance={"geometry": "dcs", "name": "dcs"},
                confidence={"geometry": "high", "name": "high"},
                position_uncertainty_m=0.0,
            )
        )
    airfields = sum(1 for f in features if f.kind == "airfield")
    return features, AirbaseCounts(
        airfields - helipads, helipads, runway_count, dropped
    )


def store_airbases(
    store_path: Path,
    airbases: Sequence[Airbase],
    runways: Sequence[Runway],
) -> AirbaseCounts:
    """Replace the store's gathered airfield and runway rows."""
    store = sqlite3.connect(f"file:{store_path}?mode=rw", uri=True)
    try:
        check_schema_version(store)
        source_id = _source_id(
            store,
            AIRBASES_SOURCE_NAME,
            "world.getAirbases() in the running mission, category 0 only",
        )
        features, counts = airbase_features(airbases, runways, source_id)
        replace_features_by_ref_prefix(store, source_id, "", features)
    finally:
        store.close()
    return counts


def store_navaids(
    store_path: Path, theatre: str, text: str, version: str | None = None
) -> int:
    """Parse `text` as the theatre's `beacons.lua`, replace the store's
    gathered navaids, clipped to the store's region, then record the file's
    `version` (its `ETag`); the count written. `ValueError` when
    it does not parse (`parse_beacons_text`'s strict checks) or the store
    has no region."""
    entries = parse_beacons_text(text)
    store = sqlite3.connect(f"file:{store_path}?mode=rw", uri=True)
    try:
        check_schema_version(store)
        region = load_only_region(store)
        if region is None:
            raise ValueError(f"store {store_path} has no region")
        source_id = _source_id(
            store,
            BEACONS_SOURCE_NAME,
            "Mods/terrains/<theatre>/beacons.lua, read-only; navaids only",
        )
        features, _stats = ingest_beacons(
            entries,
            region.centre_x,
            region.centre_z,
            region.half_extent_x_m,
            region.half_extent_z_m,
            source_id,
        )
        navaids = [f for f in features if f.kind == "navaid"]
        # A store from the deprecated full build holds the same navaids
        # under its own source; the refreshed file replaces them too.
        delete_features_of_source(store, LEGACY_BEACONS_SOURCE_NAME, "navaid")
        replace_features_by_ref_prefix(store, source_id, "", navaids)
        set_file_version(store, BEACONS_FILE_NAME, version)
    finally:
        store.close()
    return len(navaids)


def _source_id(store: sqlite3.Connection, name: str, notes: str) -> int:
    row = store.execute(
        "SELECT id FROM source WHERE name = ? ORDER BY id LIMIT 1", (name,)
    ).fetchone()
    if row is not None:
        return int(row[0])
    return insert_source(
        store,
        Source(
            name=name,
            fetched_at=datetime.datetime.now(datetime.UTC).isoformat(),
            raw_path="",
            attribution="Eagle Dynamics DCS World terrain data",
            notes=notes,
        ),
    )
