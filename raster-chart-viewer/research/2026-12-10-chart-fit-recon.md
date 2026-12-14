# Chart fit recon (Stage 2a) — getRunways, and what the 32m chart actually prints

**Date:** 2026-12-10
**DCS version:** 2.9.32.30490 — read from `/mnt/f/Games/DCS World/autoupdate.cfg`'s `"version"`
field, on the WSL session this investigation ran in (the DCS install was directly readable from
`/mnt/f/Games/DCS World/`; this reachability is per-session, not a project fact — see
`world-model/WORKFLOW.md`).
**Theatre:** Syria, `RasterCharts/rasterCharts.zip`, 32m tier only.

### Question

Stage 2a of `plans/hq-chart-layers/plan.md`: (1) confirm or refute `Airbase.getRunways()` on
2.9.32 and its fields; (2) for at least 8 Syria/Turkey airfields, spread across the chart, find
whether the 32m chart prints a runway outline and whether navaids print a symbol (not only a text
box), with approximate chart px and the DCS-side feature's x/z; (3) a quick, non-binding first
look at the offset between a provisional registration and the printed chart, for 2-3 features, if
cheap.

### Findings

**1. `Airbase.getRunways()`**

- **The binding is real and in active use by ED's own shipped Lua**, called as
  `airbase:getRunways()` in `Scripts/GeneratedTasks/modules/{airdefence_50_light,airdefence_50_heavy,
  airdefence_60_light,airdefence_60_heavy,airdefence_80_light,airdefence_80_heavy,
  airdefence_modern_light,airdefence_modern_heavy,one_plane_airborn_4sq_blue,
  one_plane_airborn_4sq_red,one_plane_airborn_20p_blue,one_plane_airborn_20p_red}.lua` (16 call
  sites total, grepped directly against the installed 2.9.32.30490 tree) — **evidence:**
  reproduced-locally (direct grep of real, shipped files) — **source:**
  `/mnt/f/Games/DCS World/Scripts/GeneratedTasks/modules/*.lua`. The result (a runway table) is
  passed to an ED-internal `Disposition.getRunwayPerimetr(...)` whose own source is not present in
  the install (compiled/obfuscated) — so the exact field layout could not be read directly from
  ED's own code this session.
- **No ED-authored documentation of `getRunways`'s fields exists anywhere in the installed tree**
  — searched `API/*.html`, `API/*.md`, `Scripts/`, `MissionEditor/modules/` for the literal string
  `getRunways`; only the call sites above matched, no doc/comment near them explains the return
  shape — **evidence:** documented gap (negative search result against the real install) —
  **source:** same tree, broad grep.
- **Field names, per the Hoggit wiki** (`wiki.hoggitworld.com/view/DCS_func_getRunways`, fetched
  this session): `table Airbase.getRunways(Class Self)`, called `base[i]:getRunways()` in the
  page's own example. Each returned entry carries `course` (bearing in **radians**; the page notes
  "multiply by -1 to make it useful"), `Name` (capital N — the runway identifier, e.g. `8`/`26`),
  `position` (`{x, y, z}`, the runway's **center**, not an end), `length`, `width` (metres). **No
  `edge1`/`edge2` fields are documented** — the page's own worked example derives the four corners
  from `position`/`course`/`length`/`width` rather than reading endpoints directly. The page states
  the environment as **"Mission Scripting"** — the same class as `coord.LOtoLL` and
  `land.getHeight` (both already confirmed live-mission-only by M1/M4 recon) — and its example
  obtains airbases via `world.getAirbases()`, matching `coord_probe.lua`'s own pattern in this repo.
  — **evidence:** forum-claim (Hoggit wiki is this project's source #4, "practical reference, not
  ED documentation") — **source:** `wiki.hoggitworld.com/view/DCS_func_getRunways`, fetched via
  `WebFetch` this session (full page content, not independently archived).
- **Not reproduced locally this session: no live DCS mission was reachable from this WSL
  environment** (only the static install tree, no running `DCS.exe`/Mission Scripting instance) —
  so the Hoggit field names are not yet upgraded from "forum-claim" to "reproduced-locally". A
  ready-to-run probe script is provided (see Reproducible Test) for the user to run on the Windows
  DCS machine, following `coord_probe.lua`'s exact workflow.

**2. What the 32m chart actually prints, at 8 confirmed airfields**

Real `.tif.dds` tiles were decoded **in memory, read-only**, directly from the installed
`Mods/terrains/Syria/RasterCharts/rasterCharts.zip`, using the viewer's own
`discovery.discover_terrains` / `mosaic.MosaicGrid` / `ddsmip.decode_mip` (no reimplementation,
per the task). Airfield DCS x/z and lat/lon came from `Mods/terrains/Syria/beacons.lua`
(`position`/`positionGeo` fields — the same file `world-model/src/dcs_data/beacons.py`'s
`parse_beacons_lua` already parses for the pipeline; reused its field semantics here, not its
code, since this was a scratch probe). **No chart image or DCS-derived data is committed** —
only the measurements below and the probe method.

- **Every one of 8 confirmed airfields prints a distinct dark-ink disc symbol (not merely a
  labeled dot), with one or more white diagonal strokes through it, and this is visually distinct
  from a plain town/village marker.** — **evidence:** reproduced-locally (direct visual
  inspection of real decoded tiles, cropped around each predicted location, the airfield's name
  label confirmed adjacent to the symbol in every case) — **source:** probe script below, this
  session.
- **The stroke count visually matches each airfield's actual runway count**: a single stroke at
  Aleppo, Gaziantep, Incirlik, Adana, Latakia (Basel al-Assad Intl), Palmyra and Deir ez-Zor (each
  a known single-runway field); **two crossing strokes** at Damascus International and at Mezzeh
  (both of which do have two runways in reality). This is suggestive that the symbol encodes real
  runway *orientation*, not just "an airport exists here" — but the symbol is a small (~20-30px,
  ~650-950m at 32m/px) filled disc, **not a to-scale rectangular runway outline** (an actual
  3000m×45m runway would print as ~94px×1.4px at this resolution — far thinner than what's drawn).
  **So the literal question ("does it print a runway outline") is best answered: no, not a
  to-scale outline; yes, a conventional aeronautical-chart airfield symbol whose stroke
  approximates the runway's bearing** — this is the standard 1:250,000-class
  topographic/aeronautical-overprint chart convention already identified in
  `world-model/research/2026-09-03-m2-rastercharts-recon.md` (JOG-A-like series), not a
  DCS-specific rendering. — **evidence:** reproduced-locally for the symbol's existence/shape;
  **inferred** for "the stroke angle tracks true runway bearing" (plausible from the
  single-vs-double-stroke correlation with known runway count, but no numeric bearing was measured
  against the stroke angle this session).
- **Two of the airfields (Gaziantep, Incirlik) additionally show a small 5-pointed open star
  above the disc; the others checked (Aleppo, Latakia, Palmyra, Deir ez-Zor, Adana, Mezzeh) do
  not.** Both starred fields are long-standing NATO/joint-use military airbases in real life. This
  plausibly reads as a chart-legend distinction (e.g. "military/major airfield" vs "civil"), but
  **no chart legend/key was located or decoded this session**, so the star's meaning is
  **inferred, not confirmed**. — **evidence:** reproduced-locally (symbol presence/absence);
  inferred (meaning).
- **Every navaid checked (Aleppo's and Gaziantep's `VOR DME-NDB` text boxes) connects via a
  printed leader line to a small point symbol on the map — a thin open circle (`o`), in one case
  (Deir ez-Zor's NDB) a circle with a center dot (`⊙`) — distinct from the text box itself.** This
  directly answers the question: **yes, the navaid prints a symbol, not only a text box**, in
  every case checked. Whether the plain-circle vs dot-in-circle distinction tracks navaid *type*
  (e.g. NDB vs VOR/DME) was not established this session — only suggestive, since Deir ez-Zor's
  beacon is `BEACON_TYPE_AIRPORT_HOMER` (an NDB-class beacon) in `beacons.lua`, while Aleppo's and
  Gaziantep's boxes cover combined VOR/DME+NDB stations. — **evidence:** reproduced-locally (symbol
  presence); inferred (type correlation).
- **Measured results, 8 confirmed airfields** (chart px is a **measured centroid** of the disc's
  own ink color via a small color-threshold script, not eyeballed — see Reproducible Test; DCS x/z
  is the representative beacon's `position` from `beacons.lua`, picked as the VOR/DME, TACAN, or
  AIRPORT_HOMER entry for that `airfieldNN` group):

  | airfield | DCS x | DCS z | chart px (col, row), 32m mosaic | runway symbol | star | navaid symbol confirmed |
  |---|---:|---:|---|---|---|---|
  | Aleppo (Halab Intl) | 126175.3 | 123040.0 | (20272, 12456) | 1 stroke | no | yes (open circle) |
  | Gaziantep | 210917.5 | 146450.4 | (21083, 9848) | 1 stroke | **yes** | yes (open circle, visually confirmed; centroid not isolated) |
  | Incirlik AB | 222639.4 | -33216.3 | (15287, 9597) | 1 stroke | **yes** | not checked (no separate navaid box cropped) |
  | Adana | 218312.3 | -50018.8 | (14888, 9581) | 1 stroke | no | not checked |
  | Latakia (Basel al-Assad Intl) | 41480.6 | 5966.4 | (16659, 15064) | 1 stroke | no | yes (open circle near disc) |
  | Damascus International | -185235.7† | 47226.8† | (18279, 22029) | **2 crossing strokes** | no | not checked |
  | Mezzeh | -171265.8 | 25122.7 | (17429, 21832) | **2 crossing strokes** | no | not checked |
  | Palmyra (Tudmur) | -55843.9 | 215545.7 | (23411, 18185) | 1 stroke | no | yes (open circle adjacent) |
  | Deir ez-Zor | 25885.6 | 390774.9 | (28782, 15658) | 1 stroke | no | yes (dot-in-circle) |

  † Damascus International's row uses the nearest `beacons.lua` entry found (`NDB ABYAD`,
  `airfield7_*`, a VOR/DME a few km from the airport, not the airport's own ARP) — **flagged, not
  a precise pairing.** `beacons.lua` likely carries a closer entry for Damascus Intl itself
  (DCS airfield ID lookup, not navaid-keyed) that this scratch probe did not specifically search
  for; Stage 2's real `export_chart_control_features.py` should pull airbase ARPs from
  `world.getAirbases()`/the mission-editor DB, not infer them from the nearest navaid.
  — **evidence:** reproduced-locally (table above) — **source:** probe scripts, this session
  (not committed to the repo; see Reproducible Test to re-run).
- **Spread:** the 8 confirmed airfields run from the Turkish border (Gaziantep/Incirlik/Adana,
  north) to central Syria (Damascus/Mezzeh, south) and from the coast (Latakia, west) to the
  Euphrates valley (Deir ez-Zor, east) — **good geographic spread, but none of these sit at the
  mosaic's literal pixel edge** (col/row within roughly [14, 29] of the 32-tile-wide [0, 31]
  range). The plan's "edges included" requirement for the real 2c gate is **not satisfied by this
  recon's sample** — it was not attempted this session (see Unresolved).
- **One airfield (Hatay/Antakya) was not located.** The `HATAY` VOR/DME's predicted chart
  position (from the same crude origin estimate used for the table above) was searched across two
  candidate tiles (predicted tile and one tile south) and showed only the town of Antakya, no
  airport disc — **evidence:** unresolved / gap — **source:** same probe method; not pursued
  further this session (time-boxed).

**3. Quick, non-binding offset check (item 3)**

Using a crude origin/scale estimate (not the chart's own printed grid — that is Stage 2b's job
and uses a completely different, more precise method) derived from the **existing** M2 recon's
two 64m-tier control points (Sivas, Erzincan — `world-model/research/2026-09-03-m2-rastercharts-
recon.md` session 7), extrapolated to the 32m tier assuming both tiers share one coordinate
origin (**inferred, not confirmed** — flagged explicitly, see Unresolved) and the confirmed
32.000 m/px scale (`2026-12-08-chart-scale-mgrs.md`), predicted chart px were compared against
the 8 measured centroids above:

| airfield | predicted px | measured px | offset (px) | offset (km) |
|---|---|---|---|---:|
| Aleppo | (20113, 12395) | (20272, 12456) | (159, 61) | 5.5 |
| Gaziantep | (20845, 9747) | (21083, 9848) | (239, 102) | 8.3 |
| Incirlik | (15230, 9380) | (15287, 9597) | (57, 217) | 7.2 |
| Adana | (14705, 9515) | (14888, 9581) | (183, 66) | 6.2 |
| Latakia | (16454, 15041) | (16659, 15064) | (205, 23) | 6.6 |
| Mezzeh | (17053, 21690) | (17429, 21832) | (376, 142) | 12.9 |
| Palmyra | (23004, 18083) | (23411, 18185) | (407, 102) | 13.4 |
| Deir ez-Zor | (28480, 15529) | (28782, 15658) | (302, 129) | 10.5 |

**The offset is consistently in the same direction (measured sits east and south of predicted in
every case) and grows roughly with distance from the Sivas/Erzincan anchor region** (5.5 km
nearby, up to 13.4 km far away) — a pattern **consistent with "coherent" in the Stage 2c gate's
sense** (plan diagram: "offset is coherent (similar vector within a sheet)" → 2d), not the
"irregular, changes direction within a few km" pattern that would mean stopping. **This is weak,
non-binding evidence** — the underlying origin estimate is itself inferred from only 2 points on
one axis at a different tier (64m), extrapolated ~5-10× further than it was validated, and this
recon's method (tile-index arithmetic) is explicitly **not** the method Stage 2b will actually use
(the chart's own printed UTM grid). The growing-with-distance pattern is at least as consistent
with "my crude origin/scale estimate has a small systematic error" as with "DCS terrain is
offset from the printed chart" — Stage 2b's grid-based fit should be expected to do much better
than this crude check, not be alarmed by it. — **evidence:** inferred (both the residual pattern
and its interpretation) — **source:** same probe scripts.

### Reproducible Test

All of the following ran against the real installed `Mods/terrains/Syria/RasterCharts/
rasterCharts.zip`, read-only, decoding tiles in memory via the viewer's own
`raster_chart_viewer.discovery`/`.mosaic`/`.ddsmip` (no reimplementation). Scripts lived in this
session's scratch area, not committed (per the task's instruction and this project's "never
commit chart images or DCS-derived data" rule):

1. **Airfield list with DCS x/z and lat/lon**: regex over
   `/mnt/f/Games/DCS World/Mods/terrains/Syria/beacons.lua`, grouping entries by the shared
   `airfieldNN_` prefix of `beaconId`, picking the first `VOR_DME`/`AIRPORT_HOMER`/`TACAN`-type
   entry per group as the representative position.
2. **A crude global px predictor**: `px_col = (z - ORIGIN_Z_WEST) / 32.0`,
   `px_row = (ORIGIN_X_NORTH - x) / 32.0`, with `ORIGIN_X_NORTH = 522804.0`,
   `ORIGIN_Z_WEST = -520572.0` derived from the M2 session-7 control points (see that research
   note's Sivas/Erzincan DCS-x/z and 64m-tile-index arithmetic; this session re-derived the same
   origin independently as a cross-check and got matching numbers).
3. **Tile decode**: `discovery.discover_terrains(dcs_install)["Syria"].tiles_for_label("32m")`,
   `mosaic.MosaicGrid(tiles32.keys())` for the global (col,row) grid, `ddsmip.decode_mip(data, 0)`
   via a `batch_tile_reader()` to decode a 3×3-tile block (3072×3072px) centered on each predicted
   tile.
4. **Visual confirmation**: crop and (where helpful) 2-3x upscale around the predicted center;
   confirmed each airfield by its printed name label (`HALAB`, `GAZIANTEP`, `INCIRLIK`, `ADANA`,
   `BASEL AL-ASSAD INTERNATIONAL`, `DAMASCUS INTERNATIONAL`, `MEZZE`, `TUDMUR (PALMYRA)`,
   `DEIR ZZOR`) adjacent to the disc symbol, read directly off the decoded tile pixels (not an F10
   screenshot).
5. **Measured centroid**: a small color-threshold script over each confirmed region
   (`b > 70 and b > r+15 and b > g and r < 110 and g < 110`, tuned against the disc's own sampled
   dark-navy ink color), centroid of matching pixels, converted to global mosaic px via the tile
   grid's (col,row) origin.

Needed a scratch Python venv (`pillow>=9.1`) since neither `raster-chart-viewer/.venv` nor any
system Python in this WSL session had Pillow installed — `raster-chart-viewer/.venv` does not
exist in this worktree; create it per that subproject's `CLAUDE.md` "Commands" to get a
project-managed equivalent.

**`runway_probe.lua`** (new, committed — `world-model/tools/dcs-mission-probe/runway_probe.lua`):
a live-mission probe, same shape/workflow as `coord_probe.lua` in the same directory. Dumps
`Airbase.getRunways()` output (and every key actually present on each runway table, not just the
Hoggit-documented ones) for every `world.getAirbases()` entry, to
`Saved Games/DCS/Logs/runway_probe_output.json`. **Needs the user to run it on the Windows DCS
machine** (Mission Editor, Syria terrain, `DO SCRIPT FILE` trigger, same steps as
`coord_probe.lua`) — not runnable from this WSL session (no live mission).

### Possible Approaches

- **For Stage 2c's acceptance set**: treat each airfield's navaid point symbol (the small open
  circle / dot-in-circle, confirmed real and distinct from its text box) as the primary
  high-precision control-point candidate — a thin printed symbol is a much tighter px target than
  the runway disc's own center (which is large, ~20-30px, and whose "center" is a matter of
  convention). The runway disc is still useful as a coarse cross-check (does it land roughly
  where the navaid/beacon-derived prediction says) and the stroke's angle as a weak orientation
  check, but not as a precise control point.
- **`Airbase.getRunways()`'s likely absence of `edge1`/`edge2`** (per Hoggit; unconfirmed without
  a live run) means the plan's "runway ends" acceptance feature, if pursued, needs deriving
  endpoints from `position ± (length/2) * unit_vector(course)` — course is in radians and the
  Hoggit page itself warns the sign needs flipping ("multiply by -1"); this should be checked
  directly against `runway_probe.lua`'s own output (which records every key present) rather than
  assumed from the wiki page alone.
- **Reuse `world-model/src/dcs_data/beacons.py`'s `parse_beacons_lua` directly** for
  `export_chart_control_features.py`'s navaid export (Stage 2) — it already handles the
  `position`/`positionGeo` field semantics correctly (middle value is elevation, not z) and already
  has `EXPECTED_BEACON_COUNT["Syria"] = 151` as a completeness check. No new parser needed for
  navaids.
- **Damascus International's own ARP** should come from `world.getAirbases()` (a live-mission
  probe, matching `coord_probe.lua`'s existing pattern) or the Mission Editor database, not a
  nearby navaid — this recon's Damascus row is flagged for exactly that reason.
- The quick offset check (item 3) suggests, weakly, that Stage 2's gate is more likely to land in
  the "coherent offset → 2d" branch than the "irregular → STOP" branch, but this is far too crude
  a method to act on directly — it is not a substitute for 2b's grid-based fit.

### Unresolved

- **`Airbase.getRunways()`'s exact field set is not reproduced-locally** — only documented
  (Hoggit) and indirectly corroborated (real call sites in shipped Lua, whose own argument-passing
  confirms the function exists and returns *something* usable by `Disposition.getRunwayPerimetr`,
  but not what each field is literally named). `runway_probe.lua` is ready; needs a live run on
  the Windows DCS machine.
- **No true mosaic-edge airfield was checked.** All 8 confirmed airfields sit well inside the
  32×32-tile grid (col/row roughly 14-29 of 0-31); the plan's 2c gate wants "at least 4 sheets
  incl. edges" — a future pass should specifically target airfields/navaids predicted near col/row
  0-3 or 28-31 (e.g. far-western Turkey, far-eastern Syria near the Iraqi border, or the
  southernmost Israel/Jordan beacons in `beacons.lua`, several of which are plausibly off the
  32m-tier mosaic entirely and would themselves be a useful negative data point).
- **Hatay/Antakya's airport was not located** — either the crude origin estimate degrades enough
  this far north-west to miss by more than one tile, or the disc is obscured/overlapped by
  other ink in the two tiles checked. Needs a wider tile search or a tighter origin estimate
  before concluding anything.
- **Whether the 32m and 64m tiers truly share one coordinate origin is assumed, not confirmed.**
  This recon's crude origin estimate was derived at the 64m tier (M2 session 7) and applied
  directly to 32m tile math; if the tiers are *not* co-registered (e.g. each independently
  centered on the theatre bounding box rather than edge-aligned), every px prediction in this
  note's section 3 is systematically wrong in a way that would not be distinguishable from a real
  DCS/chart offset. Stage 2b's own method (the chart's own printed UTM grid, independent of any
  tier-origin assumption) does not have this problem and is the one to trust.
- **The star symbol's meaning (Gaziantep/Incirlik) and the open-circle-vs-dot-circle distinction
  (navaid type?) are both inferred, not confirmed against a chart legend.** No legend/key tile was
  located or decoded this session — worth a targeted look (likely a margin/corner sheet) if the
  distinction ever matters to the pipeline.
