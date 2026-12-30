# Running the World Model

Keeps a queryable geographic model of each installed DCS terrain (heights, terrain type, ridges
and valleys, settlements, roads, airfields, navaids, place names) in `<theatre>-full.sqlite`,
filled from DCS while you fly. Nothing needs downloading or building first, and no terrain needs
registering (WM-M17).

```
 default                                    optional (§5)
 fresh clone ─► gather (flight) ─► <theatre>-full.sqlite ◄─ OSM import
                                   (made from the terrain's  forest and other landcover,
                                    towns.lua + beacons.lua) water, coastline, OSM names
```

- **Needs the DCS install path:** the collector serves each terrain's `towns.lua` and
  `beacons.lua` read-only (`--dcs-install`, set by `run-aircraft-layer.sh` from `DCS_INSTALL_PATH`
  in `run-scripts/petrobrain.env`). Without it no store is made, and body-layer refuses the player.

- **Where this runs:** gather and the API run on the Mac beside body-layer
  (`~/dcs-petrobrain-world-models/`); DCS answers through the collector on the Windows box.
- **The stores are files:** delete `<theatre>-full.sqlite` and the next gather session derives it
  again from `<theatre>-full-probe.sqlite` (an OSM import must then be run again).

Background docs (not needed to follow this page): `docs/CONVENTIONS.md` (working rules),
`docs/M8_PROBE_STORE.md` (the probe store), `docs/M9_OSM_RUN_INSTRUCTIONS.md` (OSM design notes).

---

## 1. One-time setup

```bash
cd world-model
python3 -m venv .venv
.venv/bin/python -m pip install -e .                  # pyproj, pillow, osmium (Python bindings)
.venv/bin/python -m pip install pytest ruff mypy      # only for the development checks, section 7
```

The OSM import (§5) also needs the `osmium-tool` command-line program (separate from the Python
`osmium` package above):

```bash
sudo apt install osmium-tool      # WSL / Debian / Ubuntu
brew install osmium-tool          # macOS
```

Native Windows: use `.venv\Scripts\python` instead of `.venv/bin/python`, and `^` instead of `\`
for line continuation. No `PYTHONPATH` is needed; the `tools/` scripts add `src` (and the shared
`dcs-coords/src` library) themselves.

---

## 2. Gather in flight

While a mission runs, `run-scripts/run-world-model-gather.sh` (launcher: `world-gather`) asks DCS,
through the collector and the LOS Hook, for terrain height and surface type on a 100 m lattice:
up to four snail cells (1.23 km) per second, cells ahead of the aircraft first, cells the store
already holds never again. While one call takes longer than `--frame-budget-ms` (default 2 ms), it
asks for 410 m parts instead. Answers go to `<theatre>-full-probe.sqlite` beside the theatre store,
which the API then answers from. Design: `plans/wm-m12/plan.md`.

**The theatre store (WM-M17).** As soon as the collector answers, gather makes
`<theatre>-full.sqlite` for every installed terrain that has none, so body-layer finds one at
mission start; a theatre first seen in a mission gets one then. Its region is the terrain's
`towns.lua` places and `beacons.lua` navaids plus 30 km. A terrain outside the
`dcs_coords` registry gets its projection fitted from `beacons.lua`'s position/lat-lon pairs and
stored with it; a fit worse than 1 m is refused, logged, and the theatre stays unknown (retried
next mission). The first start after installing a terrain takes a moment longer. At each mission
start gather asks the collector once whether `towns.lua` or `beacons.lua` changed (a DCS update);
only a changed file is read and stored again, whatever its entry count.

From the gathered heights the same process derives ridge and valley lines (WM-M13) into
`<theatre>-full.sqlite`. A 11.1 km snail
cell is processed once its heights and 2 km around are in; its lines are judged over 5 km more and
cut to the cell. Lines that may continue into ungathered terrain are tagged `provisional` and
replaced as gathering fills the gap. Design: `plans/wm-m13/plan.md`.

Between height requests it searches each gathered cell's scenery objects (WM-M14): one capped
`world.searchObjects` box per cell, its parts one depth deeper when a city overflows the cap,
raw type names into the probe store. Every 30 s it links buildings (type names holding HOUSE,
BUILDING, BLOCK, COMERCIAL/COMMERCIAL, INDUSTRIAL or WAREHOUSE) within 150 m into settlement
outlines in `<theatre>-full.sqlite`, named from the theatre's `towns.lua`. An outline whose
surroundings are not all searched yet is `provisional`.
`--no-scenery` gathers heights only. Design: `plans/wm-m14/plan.md`.

Roads, airfields and navaids come from DCS too (WM-M15). Each gathered cell's lattice points are
snapped to the nearest road (`land.getClosestPointOnRoads`); snapping costs about five heights a
point, so road requests shrink to 410 m parts under the same `--frame-budget-ms`. Every 30 s the
snapped points are chained into road lines in `<theatre>-full.sqlite`, `provisional` while an end
may still grow. Once per session it stores `world.getAirbases()`: every base built into the
theatre, with its runways; a base without runways is a `helipad`, which "nearest airfield" skips.
Navaids come from the theatre's `beacons.lua`, served by the collector like `towns.lua`.
`--no-roads` skips road snapping. Design: `plans/wm-m15/plan.md`.

---

## 3. Query

`run-scripts/run-world-model-api.sh` serves every theatre store in `~/dcs-petrobrain-world-models/`
to body-layer. By hand:

```bash
.venv/bin/python tools/describe_position.py ~/dcs-petrobrain-world-models/syria-full.sqlite Syria <x> <z>
.venv/bin/python tools/describe_position.py ~/dcs-petrobrain-world-models/syria-full.sqlite Syria --latlon 35.53 35.78
```

---

## 4. What is not there

| missing | because | effect |
|---|---|---|
| terrain data where nobody has flown | only gathered cells are stored | no elevation, ridges, roads or outlines there; places, airfields and navaids are theatre-wide |
| forest and other landcover | OSM only (§5); no DCS scripting call sees trees (`aircraft-layer/research/2026-09-29-tree-los-probe-results.md`) | forest hides no area-check target (`plans/wm-m14/review.md` F5) |
| water, coastline | OSM only (§5) | none reported |
| OSM place names (peaks, dams, places missing from `towns.lua`) | OSM only (§5) | only `towns.lua` names |
| road junctions | full build only (§8); no consumer outside world-model | none |

---

## 5. Optional: OSM import

Adds landcover (forest, orchard, fields, scrub, barren), water, coastline and OSM named places to
the theatre store. OSM settlements are dropped: gathered outlines own settlements. Roads are never
taken from OSM. Re-running replaces the previous import; gathered rows are untouched.

### 5.1 Prepare the theatre's `.osm.pbf`

Once per theatre, or when you want fresher OSM data. Example for Syria; other theatres in 5.3.
Pick a working directory for the raw OSM files and run everything there.

Download the country extracts from Geofabrik (**Turkey and Cyprus are under `europe/`**, the rest
under `asia/`; about 1 GB, most of it Turkey):

```bash
for path in asia/syria asia/lebanon asia/israel-and-palestine asia/jordan asia/iraq \
            europe/turkey europe/cyprus; do
  curl -L -O "https://download.geofabrik.de/${path}-latest.osm.pbf"
done
```

Clip each to the theatre (`west,south,east,north`, the `syria-full` region plus margin,
reproducible with `tools/derive_m9_osm_clip_bbox.py syria-full`). Keep `--strategy=smart`: it keeps
features that cross the box edge intact.

```bash
for country in syria lebanon israel-and-palestine jordan iraq turkey cyprus; do
  osmium extract -b 31.4701,30.5157,40.8808,38.7353 --strategy=smart \
      -o "${country}-clipped.osm.pbf" --overwrite "${country}-latest.osm.pbf"
done
```

Merge, then keep only the tags the classifier (`build/ingest_osm.py`) reads. `tags-filter` re-adds
every way and node a kept relation references, so multipolygons stay complete; it holds about
2-3 GB of ID tables in memory whatever the input size.

```bash
osmium merge syria-clipped.osm.pbf lebanon-clipped.osm.pbf israel-and-palestine-clipped.osm.pbf \
    jordan-clipped.osm.pbf iraq-clipped.osm.pbf turkey-clipped.osm.pbf cyprus-clipped.osm.pbf \
    -o syria-theatre-unfiltered.osm.pbf --overwrite

osmium tags-filter syria-theatre-unfiltered.osm.pbf \
    -e <repo>/world-model/tools/osm_tags_filter.txt \
    -o syria-theatre.osm.pbf --overwrite
```

Check with `osmium fileinfo -e syria-theatre.osm.pbf | head -30`: filtered counts are roughly
13-29 % of the unfiltered nodes and 3-6 % of its ways. The `Bounding box` line reaches far beyond
the clip box (`--strategy=smart` pulls in whole relations such as borders); that is expected. The
`*-clipped` and `*-unfiltered` files can be deleted afterwards.

### 5.2 Import

The store must exist: gather makes it (§2). Stop the gather process first (both write the theatre
store). From `run-scripts/`:

```bash
./run-world-osm-import.sh syria /path/to/syria-theatre.osm.pbf
```

Without the second argument it reads
`world-model/data/raw/osm/<terrain>-full/<terrain>-theatre.osm.pbf`. Directly, from
`world-model/`: `.venv/bin/python tools/import_osm.py syria --osm-pbf <file> --world-model-dir
~/dcs-petrobrain-world-models/`. It prints the rows imported by kind.

The first import of a file classifies it (minutes; progress logged every 30 s) and keeps the result
in `<theatre>-full-osm-cache.sqlite` beside the store; later imports of the same file, classifier
and region read that cache. A full build's `<theatre>-full-osm-cache.sqlite` copied there is
reused.

### 5.3 Other theatres

Same steps, with these extracts (from Geofabrik) and clip boxes
(`tools/derive_m9_osm_clip_bbox.py <theatre>-full`):

| theatre | extracts | clip box |
|---|---|---|
| Afghanistan | `asia/`: afghanistan, iran, pakistan, tajikistan, turkmenistan, uzbekistan | `59.8920,28.4585,75.5807,39.2511` |
| Caucasus | armenia, azerbaijan, georgia, north-caucasus-fed-district, south-fed-district, turkey | `35.8314,40.5298,46.6988,46.0123` |
| Kola | finland, northwestern-fed-district, norway, sweden | `7.7852,63.8203,42.6509,71.3246` |

Another terrain: the import clips to the store's own region; take a clip box a little wider than
its lat/lon extent.

---

## 6. Diagnostics

Pass `--help` for arguments.

| tool | shows |
|---|---|
| `tools/describe_position.py` | everything the store says about one position (§3) |
| `tools/export_geojson.py` | GeoJSON export of a store for external viewers |
| `tools/inspect_raster.py` | raster chart tiles and their registration |
| `tools/inspect_elevation.py` | DCS probe heights against an SRTM DEM |
| `tools/inspect_terrain.py` | ridge/valley classification over an SRTM window |
| `tools/inspect_osm_overlay.py` | a cached OSM feature set over a raster tile |

## 7. Development checks

From the repository root:

```bash
.claude/scripts/subproject-checks.sh world-model --verify
.claude/scripts/fast-tests.sh --full world-model
```

---

## 8. Deprecated: full theatre build

`tools/build_world_model.py <theatre>-full` still builds a whole store in one run from the DCS
`towns.lua`, `beacons.lua` and `<Theatre>.routes`, SRTM `.hgt` tiles and the `.osm.pbf`: about
80 min per theatre, and the only source of road junctions. It deletes and recreates its output.
It is no setup step, and its store does not mix with a gathered one: keep it out of
`~/dcs-petrobrain-world-models/`. `--help` lists the inputs; `docs/M7_RUN_INSTRUCTIONS.md` has the
SRTM staging.

---

## Troubleshooting

**`No module named pyproj` / `osmium`**: system Python instead of the venv. Use the
`.venv/bin/python` prefix, and re-run `pip install -e .` if `osmium` is missing.

**`osmium: command not found`** while preparing OSM data: install `osmium-tool` (section 1). The
Python `osmium` package does not provide the command.

**An OSM import classifies the whole file again although nothing changed**: the OSM cache missed.
A changed `.osm.pbf`, a classifier update in the code or a region change invalidates it by design.

**`database is locked` during an OSM import**: the gather process is writing the store. Stop it and
import again.
