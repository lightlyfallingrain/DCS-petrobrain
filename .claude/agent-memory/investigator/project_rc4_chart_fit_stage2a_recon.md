---
name: project_rc4_chart_fit_stage2a_recon
description: RC-4 hq-chart-layers Stage 2a recon (2026-12-10) -- getRunways confirmed real but not live-reproduced, 32m chart prints a real airfield symbol (disc + runway-bearing stroke) and a real navaid point symbol at every one of 8 checked Syria/Turkey airfields
metadata:
  type: project
---

Full note: `raster-chart-viewer/research/2026-12-10-chart-fit-recon.md`.

**`Airbase.getRunways()` is confirmed in real, active use by ED's own shipped Lua**
(16 call sites in `Scripts/GeneratedTasks/modules/*.lua`, grepped against the installed
2.9.32.30490 tree) but its exact field names (`course`/`Name`/`position`/`length`/`width`,
per Hoggit) are **not yet reproduced-locally** -- no live DCS mission was reachable from this
WSL session (static install files only). `world-model/tools/dcs-mission-probe/runway_probe.lua`
is written and ready (same shape as `coord_probe.lua`), needs the user to run it on Windows.

**The 32m Syria chart prints a real, distinctive airfield symbol at every one of 8 checked
airfields** (Aleppo, Gaziantep, Incirlik, Adana, Latakia, Damascus Intl, Mezzeh, Palmyra,
Deir ez-Zor) -- a dark disc (~20-30px) with one or more white diagonal strokes whose count
visually matches the real runway count (1 at seven of them, 2 crossing at Damascus Intl and
Mezzeh, both genuinely two-runway fields). **This is a conventional 1:250k-class aeronautical
symbol, not a to-scale runway outline** -- a real runway would print at ~1-3px wide at 32m/px,
far thinner than the drawn disc. Every navaid text box checked (Aleppo, Gaziantep) connects via
a printed leader line to a small separate point symbol (open circle, or dot-in-circle at
Deir ez-Zor's NDB) -- navaids print a real symbol, not only a text box. One airfield (Hatay/
Antakya) was searched for and not found in two candidate tiles -- unresolved, not a negative
finding (likely the crude origin estimate used, not evidence the symbol is absent).

**A crude, non-binding offset check** (8 airfields' measured chart-px centroid vs. a predicted
px from a crude origin/scale extrapolated from M2's old 64m-tier 2-point fit) found a
**consistent, same-direction offset growing with distance from the anchor** (5.5km near, 13.4km
far) -- weakly consistent with the Stage 2c gate's "coherent offset -> 2d" branch, but this uses
a cruder method than Stage 2b's actual (printed-UTM-grid-based) fit will, so should not be read
as a prediction of Stage 2b/2c's real result.

**Technique note, reusable for any future chart/registration recon**: `beacons.lua` already
carries both `position` (DCS x/y/z) AND `positionGeo` (lat/lon) per entry -- no coordinate
transform is needed to get a navaid's real-world lat/lon for chart cross-referencing, and
`world-model/src/dcs_data/beacons.py`'s `parse_beacons_lua` already parses this file correctly
(middle `position` value is elevation, not z -- see that module's own docstring). Grouping by
the shared `airfieldNN_` prefix of `beaconId` gives one representative position per airfield
(picked the first VOR_DME/AIRPORT_HOMER/TACAN-type entry in each group) -- same grouping
`dcs_data/beacons.py` itself already encodes via `airfield_group`, see
[[multi-theatre-afghanistan-caucasus]].

See also [[reference_rc4_scratch_venv_for_raster_chart_viewer]] for the tile-decode/visual-recon
method itself.
