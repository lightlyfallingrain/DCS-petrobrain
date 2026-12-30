#!/usr/bin/env python3
"""Import a theatre's OpenStreetMap extract into its gathered store (WM-M16).

Optional: adds landcover (forest), water, coastline and OSM place names to
`<theatre>-full.sqlite`, which the gatherer creates for every installed
terrain (WM-M17). Re-running replaces the previous import. Stop the gather
process first. Run from `world-model/`:

    .venv/bin/python tools/import_osm.py Syria \\
        --osm-pbf <syria-theatre.osm.pbf> --world-model-dir <dir>

The `.osm.pbf` is prepared as in `RUN.md`'s OSM section. See
`gather.osm_import`.
"""

import argparse
import logging
import sys
from pathlib import Path

_WORLD_MODEL_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_WORLD_MODEL_ROOT / "src"))
sys.path.insert(0, str(_WORLD_MODEL_ROOT.parent / "dcs-coords" / "src"))

import sqlite3

from gather.osm_import import import_osm
from gather.processing import theatre_store_path
from store.reader import load_only_region
from store.theatre import is_theatre_name


def _stored_theatre(world_model_dir: Path, name: str) -> str | None:
    """The DCS theatre name (its case) of `name`'s store, if it exists."""
    path = theatre_store_path(world_model_dir, name)
    if not path.is_file():
        return None
    store = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    try:
        region = load_only_region(store)
    finally:
        store.close()
    return None if region is None else region.theatre


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("theatre", help="DCS theatre name, any case (Syria)")
    parser.add_argument("--osm-pbf", type=Path, required=True)
    parser.add_argument("--world-model-dir", type=Path, required=True)
    args = parser.parse_args()
    if not args.osm_pbf.is_file():
        parser.error(f"--osm-pbf {args.osm_pbf} is not a file")

    if not is_theatre_name(args.theatre):
        parser.error(f"theatre {args.theatre!r} is not a plain name")
    theatre = _stored_theatre(args.world_model_dir, args.theatre)
    if theatre is None:
        parser.error(
            f"no store for {args.theatre} in {args.world_model_dir}: "
            "run the gatherer once first"
        )
    counts = import_osm(args.world_model_dir, theatre, args.osm_pbf)
    print(f"Imported {args.osm_pbf} into {args.world_model_dir}")
    for kind in sorted(counts):
        print(f"  {kind}: {counts[kind]}")


if __name__ == "__main__":
    main()
