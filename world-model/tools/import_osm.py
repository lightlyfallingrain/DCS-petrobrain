#!/usr/bin/env python3
"""Import a theatre's OpenStreetMap extract into its gathered store (WM-M16).

Optional: adds landcover (forest), water, coastline and OSM place names to
`<theatre>-full.sqlite`, created when missing. Re-running replaces the
previous import. Stop the gather process first. Run from `world-model/`:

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

from build.region import REGIONS
from gather.osm_import import import_osm

_THEATRES = {
    region.theatre.lower(): region.theatre
    for name, region in REGIONS.items()
    if name == f"{region.theatre.lower()}-full"
}


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("theatre", type=str.lower, choices=sorted(_THEATRES))
    parser.add_argument("--osm-pbf", type=Path, required=True)
    parser.add_argument("--world-model-dir", type=Path, required=True)
    args = parser.parse_args()
    if not args.osm_pbf.is_file():
        parser.error(f"--osm-pbf {args.osm_pbf} is not a file")

    counts = import_osm(args.world_model_dir, _THEATRES[args.theatre], args.osm_pbf)
    print(f"Imported {args.osm_pbf} into {args.world_model_dir}")
    for kind in sorted(counts):
        print(f"  {kind}: {counts[kind]}")


if __name__ == "__main__":
    main()
