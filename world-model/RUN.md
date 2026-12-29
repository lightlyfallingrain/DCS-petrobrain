# Running the World Model Builder

Builds a persistent, queryable geographic model of a DCS theatre (roads, settlements, junctions,
elevation, terrain semantics) into a `.sqlite` file, and queries it.

- **Where this runs:** building reads DCS install files, so it runs on the Windows DCS box — in
  WSL (what the commands below show) or native Windows. A built `.sqlite` is just a file: copy it
  anywhere and query it from any platform.
- **Offline:** nothing here talks to a running DCS.
- **Two jobs, in order:** (a) build the OSM dataset once, then (b) build the whole world model.
  (a) is only needed again when you want fresher OpenStreetMap data.

Background docs (not needed to follow this page): `docs/CONVENTIONS.md` (working rules),
`docs/M7_RUN_INSTRUCTIONS.md` (full-theatre validation), `docs/M9_OSM_RUN_INSTRUCTIONS.md` (OSM
design notes and validation), `docs/M8_PROBE_STORE.md` (the separate live-probe store).

---

## 1. One-time setup

```bash
cd world-model
python3 -m venv .venv
.venv/bin/python -m pip install -e .                  # pyproj, pillow, osmium (Python bindings)
.venv/bin/python -m pip install pytest ruff mypy      # only for the development checks, section 6
```

For job (a) you also need the `osmium-tool` command-line program (separate from the Python
`osmium` package above):

```bash
sudo apt install osmium-tool      # WSL / Debian / Ubuntu
brew install osmium-tool          # macOS
```

Native Windows: use `.venv\Scripts\python` instead of `.venv/bin/python`, and `^` instead of `\`
for line continuation. No `PYTHONPATH` is needed; the `tools/` scripts add `src` (and the shared
`dcs-coords/src` library) themselves.

---

## 2. Job (a): build the OSM dataset

**Result:** one file, `syria-theatre.osm.pbf`: OpenStreetMap data for the seven countries the
Syria theatre touches, cut down to the theatre's area and merged. Job (b) reads it via
`--osm-pbf`. It adds settlement *outlines* (DCS only gives centre points) plus water, landcover,
coastline and named places -- **not roads**: DCS's own roadnet (`--routes`) is the sole road
source (see §3.5). The world model still builds without it; you just lose that layer.

Pick a working directory for the raw OSM files (e.g. `/mnt/f/dcs-world-model/syria/raw/osm`)
and run everything below from there.

### 2.1 Download the seven country extracts

From Geofabrik. **Turkey and Cyprus are under `europe/`**, the rest under `asia/`:

```bash
OSM_DIR=/mnt/f/dcs-world-model/syria/raw/osm        # your choice
mkdir -p "$OSM_DIR" && cd "$OSM_DIR"

for path in asia/syria asia/lebanon asia/israel-and-palestine asia/jordan asia/iraq \
            europe/turkey europe/cyprus; do
  curl -L -O "https://download.geofabrik.de/${path}-latest.osm.pbf"
done
```

About 1 GB in total, most of it Turkey (~650 MB). You get `<country>-latest.osm.pbf` files; the
older files in this project are named with a date instead (e.g. `syria-260911.osm.pbf`). The name
doesn't matter, just use the same one in the next step.

### 2.2 Clip each extract to the theatre

The bounding box below is the `syria-full` region plus a safety margin, in
`west,south,east,north` order (reproducible with `tools/derive_m9_osm_clip_bbox.py`):

```bash
for country in syria lebanon israel-and-palestine jordan iraq turkey cyprus; do
  osmium extract -b 31.4701,30.5157,40.8808,38.7353 \
      --strategy=smart \
      -o "${country}-clipped.osm.pbf" --overwrite \
      "${country}-latest.osm.pbf"
done
```

Keep `--strategy=smart`: it keeps roads that cross the box edge intact (it matters at the
Turkey–Syria border).

### 2.3 Merge into one file

```bash
osmium merge syria-clipped.osm.pbf lebanon-clipped.osm.pbf israel-and-palestine-clipped.osm.pbf \
    jordan-clipped.osm.pbf iraq-clipped.osm.pbf turkey-clipped.osm.pbf cyprus-clipped.osm.pbf \
    -o syria-theatre-unfiltered.osm.pbf --overwrite
```

### 2.4 Pre-filter to the tags the pipeline actually uses

Cuts parse time and file size by dropping everything the classifier (`build/ingest_osm.py`)
never looks at -- roads, buildings, and dozens of other tags. Filtered once, after the merge, so
this is one command over one file; `osmium tags-filter` re-adds any way/node a kept relation
references, so multipolygons (Lake Assad, city/town/village place areas) stay complete.

```bash
osmium tags-filter syria-theatre-unfiltered.osm.pbf \
    -e <repo>/world-model/tools/osm_tags_filter.txt \
    -o syria-theatre.osm.pbf --overwrite
```

`<repo>` is this repository's root. Note: `tags-filter` holds about 2-3 GB of ID tables in memory
regardless of input size -- fine on a 15 GB+ box, worth knowing before you run it on something
smaller.

### 2.5 Check it

```bash
osmium fileinfo -e syria-theatre.osm.pbf | head -30
```

Filtered counts should be roughly a quarter of `syria-theatre-unfiltered.osm.pbf`'s node count and
a few percent of its way count (the 2026-09-13 Syria/Turkey clips: ~13%/~29% of nodes, ~3%/~6% of
ways survived the filter). Don't judge by the `Bounding box` line: `--strategy=smart` pulls in
whole relations such as national borders, so the data box reaches far beyond the clip box
(23.6–48.0°E, 27.0–40.0°N for the 2026-09-11 unfiltered extract). That's expected. The
per-country `*-clipped.osm.pbf` files and `syria-theatre-unfiltered.osm.pbf` can be deleted
afterwards.

**Refreshing the data later:** redo 2.1–2.4. The next world-model build notices the new file
automatically (see "OSM cache" in 3.4) and re-processes it once.

---

## 3. Job (b): build the whole world model (`syria-full`)

### 3.1 Inputs

| flag | file | where it comes from |
|---|---|---|
| `--towns` | `towns.lua` | DCS install: `Mods/terrains/Syria/map/towns.lua` |
| `--beacons` | `beacons.lua` | DCS install: `Mods/terrains/Syria/beacons.lua` |
| `--routes` | `Syria.routes` (~2.25 GB) | DCS install: `Mods/terrains/Syria/roads/Syria.routes` |
| `--srtm-dir` | directory of `.hgt` elevation tiles | SRTM 1×1-degree tiles covering the theatre (~130 tiles, e.g. from viewfinderpanoramas.org; see `docs/M7_RUN_INSTRUCTIONS.md` §2a) |
| `--osm-pbf` | `syria-theatre.osm.pbf` | job (a) |

The DCS files are read in place, read-only; nothing in the DCS install is modified.

> **Trap: a missing input is skipped, not an error.** Mistype `--routes` and you get a store with
> zero roads and a "success" message. Always check the summary and row counts (3.5).

### 3.2 Run it

From `world-model/`. Note `2>&1`: progress is logged to stderr, so without it `tee` saves an
empty log file.

```bash
DCS="/mnt/f/Games/DCS World/Mods/terrains/Syria"

.venv/bin/python tools/build_world_model.py syria-full \
    --towns   "$DCS/map/towns.lua" \
    --beacons "$DCS/beacons.lua" \
    --routes  "$DCS/roads/Syria.routes" \
    --srtm-dir /mnt/f/dcs-world-model/syria/raw/dem/syria-full/ \
    --osm-pbf  /mnt/f/dcs-world-model/syria/raw/osm/syria-theatre.osm.pbf \
    2>&1 | tee syria-full-build.log
```

Output (override with `--out`): `data/world-model/syria-full.sqlite`. The builder **deletes and
recreates** that file on every run; there is no incremental rebuild.

### 3.3 What you'll see: the 8 stages

Every stage logs `[i/8] <name>: starting` and `[i/8] <name>: done (Ns)`. Every operation inside a
stage that can take more than ~30s at this scale reports progress through a shared helper
(`src/progress.py`; see `docs/CONVENTIONS.md`), so a gap of up to about 30s between lines during a
progress-logging stage is normal, and more than a minute or two with no new line at all is worth
reporting (see `plans/osm-landcover-optimization/progress-logging.md` for the incident and fix this
guarantee comes from).

| # | stage | progress lines in between |
|---|---|---|
| 1 | `towns.lua` | — (fast) |
| 2 | `beacons.lua` | — (fast) |
| 3 | `OSM overlay (.osm.pbf)` | `osm.pbf: ~Ns/Ns (~x.x%, elements_seen=N, nodes_kept=N, ways_kept=N, areas_kept=N, Ns elapsed, ~Ns remaining)` every 30 s, from a background heartbeat thread (not the parse loop itself — pyosmium's `apply_file` can go silent for a full pass with no Python callback at all under `KeyFilter` + two-pass area assembly). The done/total/percent/remaining figures are a calibrated *estimate* (elapsed time against a file-size-based ETA, marked `~`); the counters alongside them are exact. Low minutes on the first run against the pre-filtered file (§2.4 cuts this from the old "tens of minutes" — a 20 km region's OSM stage measured well under a minute end to end during validation); low minutes when the OSM cache hits too (3.4), which now also logs `osm_cache_read: N/M (...)` progress if the cache is large |
| 4 | `Syria.routes (N bytes)` | `roadnet.routes: N/N (x.x%, routes=N, Ns elapsed, ~Ns remaining)` every 30 s — `done`/`total` are bytes covered/total in the file (reads the 2.25 GB road file) |
| 5 | `road junctions` | `ingest_junctions: 0/N (0.0%, roads=R, chunk_size_m=..., padding_m=..., ...)` once (N = chunk count), then `ingest_junctions: i/N (x.x%, junctions_kept=J, Ts elapsed, ~Ts remaining)` at most every 30 s. The remaining-time figure is rough, since chunk cost varies a lot |
| 6 | `SRTM elevation grid (N tile(s))` | `ingest_srtm.load_tiles: i/N (...)` while reading `.hgt` tiles from disk, then `ingest_srtm: i/N (...)` while resampling onto the storage grid — both every 30 s |
| 7 | `elevation/surface probe grid` | skipped for `syria-full` (needs `--probe-output` from a live mission probe) |
| 8 | `terrain semantics (ridge/valley)` | skipped with stage 7. Full-theatre ridge/valley data comes from the separate probe store (`docs/M8_PROBE_STORE.md`) |

The final summary prints feature counts by kind and a stats line per stage. For `syria-full`,
`probe: skipped` and `terrain: skipped` are expected; any other `skipped` means an input was
missing.

### 3.4 Files it produces

| file | what | safe to delete? |
|---|---|---|
| `data/world-model/syria-full.sqlite` | the world model (several GB with OSM) | yes, rebuildable |
| `data/world-model/syria-full-osm-cache.sqlite` | **OSM cache**: stage 3's classified OSM features, kept between builds | yes; the next build is just slower |

**OSM cache.** The first build against a given `syria-theatre.osm.pbf` fills the cache. Later
builds with the same file, the same OSM classification rules and the same region skip the OSM
parse (log: `osm_cache: ... matches current .osm.pbf/classifier/region -- serving OSM overlay from
cache, skipping the parse`). A new `.osm.pbf` from job (a) invalidates it automatically. To force
a full re-parse anyway, delete the cache file.

### 3.5 Check the result

```bash
.venv/bin/python - <<'EOF'
import sqlite3
conn = sqlite3.connect("data/world-model/syria-full.sqlite")
for kind, n in conn.execute("SELECT kind, COUNT(*) FROM feature GROUP BY kind ORDER BY kind"):
    print(f"{kind:20} {n}")
EOF
```

`road`, `junction`, `settlement`, `named_place`, `water`, `landcover` and `coastline` should all be
non-zero with every input given. **`road` is DCS-only** (`Syria.routes`) — OSM no longer
contributes `road` rows at all (dropped from ingest entirely; DCS's own roadnet is authoritative).
`landcover` (forest/orchard/fields/scrub/barren polygons) and `coastline` (the shoreline, as its
own kind, separate from `water`) are new as of the osm-landcover-optimization milestone. Then
spot-check a known place (section 4).

### Small regions

`latakia-20km` has registered default inputs (raw files under the repo's `data/raw/`), so only
the region name is needed. `gemerek-20km` has none; give it inputs explicitly like `syria-full`.

```bash
.venv/bin/python tools/build_world_model.py latakia-20km
```

### All options

| flag | meaning |
|---|---|
| `--towns` | DCS `towns.lua`: named places |
| `--beacons` | DCS `beacons.lua`: navigation beacons |
| `--routes` | DCS `.routes` binary: road network (junction detection runs automatically on it) |
| `--osm-pbf` | merged theatre `.osm.pbf` from job (a); takes precedence over `--osm-cache` |
| `--osm-cache` | cached OSM overlay JSON (small regions only, `WM-M3`'s live-Overpass path) |
| `--srtm-dir` | directory of `.hgt` tiles, the primary elevation grid |
| `--srtm-grid-spacing-m` | elevation grid cell spacing, default 1000 m |
| `--srtm-tile` | a single `.hgt`, metadata-only delta stats for a probe grid |
| `--probe-output` | a live mission probe's `.jsonl` output (enables stages 7–8) |
| `--out` | output `.sqlite` path |

---

## 4. Query a built model

```bash
.venv/bin/python tools/describe_position.py data/world-model/syria-full.sqlite Syria <x> <z>
.venv/bin/python tools/describe_position.py data/world-model/syria-full.sqlite Syria --latlon 35.53 35.78
```

### 4.1 Gather in flight (WM-M12)

While a mission runs, `run-scripts/run-world-model-gather.sh` (launcher: `world-gather`) asks DCS,
through the collector and the LOS Hook, for terrain height and surface type on a 100 m lattice:
up to four snail cells (1.23 km) per second, cells ahead of the aircraft first, cells the store already
holds never again. While one call takes longer than `--frame-budget-ms` (default 2 ms), it asks
for 410 m parts instead. Answers go to `<theatre>-full-probe.sqlite` beside the base store, which the API
then answers from. Design: `plans/wm-m12/plan.md`.

From the gathered heights the same process derives ridge and valley lines (WM-M13) into
`<theatre>-full.sqlite`, creating that store, empty but for its region, when missing; at start it
creates it for every registered theatre, so body-layer finds one at mission start. A 11.1 km snail
cell is processed once its heights and 2 km around are in; its lines are judged over 5 km more and
cut to the cell. Lines that may continue into ungathered terrain are tagged `provisional` and
replaced as gathering fills the gap. The store holds only derived data: delete it and the next
session rebuilds it from the probe store. Design: `plans/wm-m13/plan.md`.

Between height requests it searches each gathered cell's scenery objects (WM-M14): one capped
`world.searchObjects` box per cell, its parts one depth deeper when a city overflows the cap,
raw type names into the probe store. Every 30 s it links buildings (type names holding HOUSE,
BUILDING, BLOCK, COMERCIAL/COMMERCIAL, INDUSTRIAL or WAREHOUSE) within 150 m into settlement
outlines in `<theatre>-full.sqlite`, named from the theatre's `towns.lua`, which the collector
serves read-only from the DCS install (`--dcs-install`, set by `run-aircraft-layer.sh` from
`DCS_INSTALL_PATH`). An outline whose surroundings are not all searched yet is `provisional`.
`--no-scenery` gathers heights only. Design: `plans/wm-m14/plan.md`.

Roads, airfields and navaids come from DCS too (WM-M15). Each gathered cell's lattice points are
snapped to the nearest road (`land.getClosestPointOnRoads`); snapping costs about five heights a
point, so road requests shrink to 410 m parts under the same `--frame-budget-ms`. Every 30 s the
snapped points are chained into road lines in `<theatre>-full.sqlite`, `provisional` while an end
may still grow. Once per session it stores `world.getAirbases()`: every base built into the
theatre, with its runways; a base without runways is a `helipad`, which "nearest airfield" skips.
Navaids come from the theatre's `beacons.lua`, served by the collector like `towns.lua`.
`--no-roads` skips road snapping. Design: `plans/wm-m15/plan.md`.

## 5. Diagnostics

Each writes an image or report for eyeballing one layer. Pass `--help` for arguments.

| tool | shows |
|---|---|
| `tools/inspect_raster.py` | raster chart tiles and their registration |
| `tools/inspect_elevation.py` | the elevation grid |
| `tools/inspect_terrain.py` | ridge/valley classification |
| `tools/inspect_osm_overlay.py` | the OSM overlay |
| `tools/export_geojson.py` | GeoJSON export for external viewers |

## 6. Development checks

From the repository root, with the venv's tools:

```bash
V=world-model/.venv/bin
$V/ruff format world-model/src world-model/tests
$V/ruff check world-model/src world-model/tests
(cd world-model && ../$V/mypy src)
(cd world-model && ../$V/pytest tests -q)
```

---

## 7. A second theatre: Afghanistan (`afghanistan-full`)

Everything above is written against Syria, the first theatre built. Afghanistan
(`multi-theatre-afghanistan` plan) follows the exact same two jobs; this section only states
what differs. See `world-model/research/2026-10-04-multi-theatre-afghanistan-caucasus-recon.md`
(recon) and `.../2026-10-05-afghanistan-theatre-build.md` (this build's results) for the
reasoning.

**Path casing differs from Syria's.** Afghanistan ships `beacons.lua` top-level and `towns.lua`
under lowercase `map/`, same as Syria (unlike Caucasus, which capitalizes both `Beacons.lua` and
`Map/`) -- so Afghanistan's paths below look identical in shape to Syria's own, just with
`Afghanistan` substituted for `Syria`.

### 7.1 Job (a): OSM dataset (six countries, not seven)

Afghanistan's bbox touches Afghanistan, Iran, Pakistan, Tajikistan, Turkmenistan, Uzbekistan --
not Turkey/Cyprus/Lebanon/Israel/Jordan/Iraq as Syria's does. Geofabrik paths are all under
`asia/`:

```bash
for path in asia/afghanistan asia/iran asia/pakistan asia/tajikistan asia/turkmenistan \
            asia/uzbekistan; do
  curl -L -O "https://download.geofabrik.de/${path}-latest.osm.pbf"
done
```

Clip bbox (reproducible with `tools/derive_m9_osm_clip_bbox.py afghanistan-full`, in
`west,south,east,north` order): `59.8920,28.4585,75.5807,39.2511`. Then the same
clip/merge/filter steps as §2.2-2.4, substituting the six-country list and this bbox:

```bash
for country in afghanistan iran pakistan tajikistan turkmenistan uzbekistan; do
  osmium extract -b 59.8920,28.4585,75.5807,39.2511 \
      --strategy=smart \
      -o "${country}-clipped.osm.pbf" --overwrite \
      "${country}-latest.osm.pbf"
done

osmium merge afghanistan-clipped.osm.pbf iran-clipped.osm.pbf pakistan-clipped.osm.pbf \
    tajikistan-clipped.osm.pbf turkmenistan-clipped.osm.pbf uzbekistan-clipped.osm.pbf \
    -o afghanistan-theatre-unfiltered.osm.pbf --overwrite

osmium tags-filter afghanistan-theatre-unfiltered.osm.pbf \
    -e <repo>/world-model/tools/osm_tags_filter.txt \
    -o afghanistan-theatre.osm.pbf --overwrite
```

Filtered result (this session's actual run): 7,493,892 nodes / 279,134 ways / 6,806 relations --
16.1% of the merged-unfiltered file's nodes, 5.6% of its ways (Syria's own filter pass was in
the same ~13-29%/~3-6% order).

### 7.2 Job (b): build `afghanistan-full`

```bash
DCS="/mnt/f/Games/DCS World/Mods/terrains/Afghanistan"

.venv/bin/python tools/build_world_model.py afghanistan-full \
    --towns   "$DCS/map/towns.lua" \
    --beacons "$DCS/beacons.lua" \
    --routes  "$DCS/roads/Afghanistan.routes" \
    --srtm-dir /path/to/dem/afganistan-full/ \
    --osm-pbf  /path/to/osm/afganistan-full/afghanistan-theatre.osm.pbf \
    2>&1 | tee afghanistan-full-build.log
```

Output (override with `--out`): `data/world-model/afghanistan-full.sqlite`.

**Took ~82 minutes end to end** (this session's real run, per-stage): towns.lua/beacons.lua
near-instant, OSM overlay 85.9s, `Afghanistan.routes` (~1 GB) 320.2s, road junctions
**1751.1s (~29.2 min)**, SRTM elevation grid (288 tiles staged, 158 actually sampled by the
region's grid) 136.8s, terrain semantics (ridge/valley) **2640.2s (~44.0 min)** -- the last two
stages dominate, same as `syria-full`.

**Result (§3.5's check, run against this real build):**

```
  airfield: 7
  junction: 196
  landcover: 24417
  named_place: 23595
  navaid: 49
  ridge: 634867
  road: 1590
  settlement: 25774
  valley: 551657
  water: 12189
```

`road`/`junction`/`settlement`/`named_place`/`water`/`landcover` are all non-zero, as §3.5
requires. **`coastline` is absent (= 0) -- expected for landlocked Afghanistan**, not a missing
input (the OSM ingest stats confirm `coastline_features=0` explicitly). Spot-checked against
Kabul (`describe_position.py ... Afghanistan --latlon 34.5456 69.2075`): resolves to the correct
area (nearest named places include "Kabul" city/town, "Bibi Mahroo hill"; nearest navaids
include the real Kabul TACAN/VOR-DME; elevation 1792.2 m against Kabul's real ~1,791 m).

**Projection status:** `dcs_coords.projections.THEATRE_PROJECTIONS["Afghanistan"]` is
`confidence="provisional"` (beacon-fit only, no pydcs source exists, not yet confirmed against
a live `coord.LOtoLL` probe) -- see that registry entry's `source` field for the upgrade path.
Positions and distances above are internally consistent but should be read with that caveat
until a live probe (Stage 4 of the `multi-theatre-afghanistan` plan, a user task on the Windows
DCS box) confirms or revises the fit.

## 8. Caucasus (`caucasus-full`) and Kola (`kola-full`)

Same two jobs as §7, registered from `world-model/research/2026-10-05-kola-caucasus-theatre-recon.md`.
Raw inputs are already staged under `data/raw/{dem,osm}/{caucasus,kola}-full/`. Both projections
are **`provisional`** (pydcs parameters reproduced by a beacon fit, ~0.04 m RMS) until a live
`coord_probe.lua` run on each terrain, as was done for Afghanistan.

**Path casing:** Caucasus capitalizes both, `Map/towns.lua` and `Beacons.lua`. Kola matches Syria
and Afghanistan: `map/towns.lua` and `beacons.lua`.

**DEM:** stage tiles as a bounding rectangle freely; the terrain stage only processes tiles the
region touches (`tiles_for_region`). Missing tiles are open sea, with one exception on Kola:
`N71E023` (contains the coastal village Tufjord, extreme NE corner) is not staged. That leaves a
small elevation gap there; fetch it from viewfinderpanoramas if it matters.

### 8.1 Job (a): OSM datasets

Country extracts are already downloaded. Clip, merge and filter as in §2.2-2.4:

```bash
# Caucasus -- six extracts (turkey-260911 is the Syria build's file, reused for the
# NE Turkey sliver the terrain really contains)
cd data/raw/osm/caucasus-full
for f in armenia-261003 azerbaijan-261003 georgia-261003 \
         north-caucasus-fed-district-261003 south-fed-district-261003 turkey-260911; do
  osmium extract -b 35.8314,40.5298,46.6988,46.0123 --strategy=smart \
      -o "${f}-clipped.osm.pbf" --overwrite "${f}.osm.pbf"
done
osmium merge *-clipped.osm.pbf -o caucasus-theatre-unfiltered.osm.pbf --overwrite
osmium tags-filter caucasus-theatre-unfiltered.osm.pbf \
    -e <repo>/world-model/tools/osm_tags_filter.txt -o caucasus-theatre.osm.pbf --overwrite

# Kola -- four extracts
cd ../kola-full
for f in finland-261003 northwestern-fed-district-261003 norway-261003 sweden-261003; do
  osmium extract -b 7.7852,63.8203,42.6509,71.3246 --strategy=smart \
      -o "${f}-clipped.osm.pbf" --overwrite "${f}.osm.pbf"
done
osmium merge *-clipped.osm.pbf -o kola-theatre-unfiltered.osm.pbf --overwrite
osmium tags-filter kola-theatre-unfiltered.osm.pbf \
    -e <repo>/world-model/tools/osm_tags_filter.txt -o kola-theatre.osm.pbf --overwrite
```

Clip bboxes come from `tools/derive_m9_osm_clip_bbox.py caucasus-full` / `kola-full`.

### 8.2 Job (b): build

```bash
DCS="/mnt/f/Games/DCS World/Mods/terrains"

.venv/bin/python tools/build_world_model.py caucasus-full \
    --towns   "$DCS/Caucasus/Map/towns.lua" \
    --beacons "$DCS/Caucasus/Beacons.lua" \
    --routes  "$DCS/Caucasus/roads/Caucasus.routes" \
    --srtm-dir data/raw/dem/caucasus-full/ \
    --osm-pbf  data/raw/osm/caucasus-full/caucasus-theatre.osm.pbf \
    2>&1 | tee caucasus-full-build.log

.venv/bin/python tools/build_world_model.py kola-full \
    --towns   "$DCS/Kola/map/towns.lua" \
    --beacons "$DCS/Kola/beacons.lua" \
    --routes  "$DCS/Kola/roads/Kola.routes" \
    --srtm-dir data/raw/dem/kola-full/ \
    --osm-pbf  data/raw/osm/kola-full/kola-theatre.osm.pbf \
    2>&1 | tee kola-full-build.log
```

Outputs: `data/world-model/{caucasus,kola}-full.sqlite`. Check with §3.5. `Caucasus.routes` is
~1 GB like Afghanistan's, so expect a similar road-junction stage; `Kola.routes` is 68 MB.

---

## Troubleshooting

**`No module named pyproj` / `osmium`**: system Python instead of the venv. Use the
`.venv/bin/python` prefix, and re-run `pip install -e .` if `osmium` is missing.

**`osmium: command not found`** during job (a): install `osmium-tool` (section 1). The Python
`osmium` package does not provide the command.

**Log file is empty**: you piped only stdout. Use `2>&1 | tee <file>` (3.2).

**A layer is missing from the built store**: its input flag was omitted or the path was wrong;
missing inputs are reported as skipped, not errors. Check the summary and row counts (3.5).

**Stage 3 takes as long as a fresh parse again although nothing changed**: the OSM cache missed.
Look for the `osm_cache:` log line; a changed `.osm.pbf`, a classifier update in the code, or a
region change all invalidate it by design. (A fresh parse against the §2.4-filtered file is itself
now low minutes, not the old "tens of minutes" against an unfiltered extract — but it's still far
slower than a cache hit.)

**Elevation looks wrong at a region's edge**: usually a real terrain-resolution mismatch between
SRTM and DCS, not a bug. See `research/2026-09-03-m4-dcs-elevation.md`.

**Queries are slow on `syria-full`**: a known tail; `describe_position` p99 is around 800 ms on
the full theatre.
