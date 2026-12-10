# Chart point -> MGRS / lat-lon, and a waypoint pushed in by REST — feasibility

**Date:** 2026-12-10. **Question** (user): *"can we calculate a point on map to MGRS/lat lon value?
use case: draw flight waypoint on map with REST API. Would that be possible? do not build API,
just answer question/investigate."* DCS World video game add-on; desk investigation only, nothing
built or measured.

## Answer

Yes, both directions. Every link in the chain exists in this repo except one: an accurate fit of
the **32m tier's** pixels to DCS x/z.

```
viewer image px (32m mosaic)  --[A: affine fit, NOT DONE for 32m]-->  DCS x/z
DCS x/z  --[B: world-model coordinates.dcs_to_wgs84, Syria tmerc, confirmed 0.03 m]-->  lat/lon
lat/lon  --[C: world-model coordinates.mgrs.wgs84_to_mgrs]-->  MGRS
```

A waypoint from a REST call runs the same chain backwards (MGRS -> lat/lon -> x/z -> px). B and C
are invertible with the same pyproj transformers.

## What exists

- **B** `world-model/src/coordinates/__init__.py` `dcs_to_wgs84` / `wgs84_to_dcs`; Syria
  `TmercParams` `confidence="confirmed"` against live `LOtoLL`, 226 points, <=0.03 m.
- **C** `world-model/src/coordinates/mgrs.py` `wgs84_to_mgrs` (pyproj UTM). No `mgrs_to_wgs84`
  yet: a small inverse (zone/band/100 km letters -> UTM -> lat/lon).
- **A, partly** `world-model/src/raster/registration.py`: fitted for Syria **64m sheet aa only**,
  `scale_m=64`, `provisional`, held-out error ~129 m on x and **~5.5 km on z**. The viewer uses the
  **32m** tier; it is not fitted there. As it stands, A is not good enough for a waypoint.

## The missing piece: A for the 32m tier

- The chart is a scan, but it carries the means to fit it: a **black lat/lon graticule with
  printed degree labels** and a **teal 10 km UTM/MGRS grid with 100 km square letters**
  (`2026-12-08-chart-scale-mgrs.md`). Scale is already measured: 32.0 m/px, both axes, ~0.3%.
- Fit an **affine** (6 parameters: scale, rotation, offset per axis, small shear) from ~10-20
  printed graticule/grid intersections spread over the mosaic, each converted with B/C. The
  teal grid's visible tilt against the pixel grid is expected — UTM zones 36/37 vs. DCS's own
  tmerc on 39°E — and an affine fit absorbs it locally.
- Expected accuracy: the 12-08 note's 3-5% region-to-region scale spread suggests a single
  affine could be off by a few hundred metres far from the fit points. If so, a piecewise fit
  (per sheet, or a triangulated mesh) is the next step. Check against held-out intersections
  before trusting it. For a helicopter route waypoint, ~100 m is plenty; 5 km is not.
- Other terrains need their own fit; only Syria's 32m tier is in view.

## The REST-waypoint side (not built — shape only)

- The viewer's drawing lives in the **browser** (`sessionStorage`); the Python server
  (`server.py`) serves tiles only and has no channel to the page. A pushed waypoint needs one:
  the page polls (or reads server-sent events from) a server endpoint holding waypoints, and
  draws them with the existing marker/layer code — ideally a layer of their own.
- Converting on the server keeps the browser free of pyproj; the browser only gets chart px.
- **Seam:** `raster-chart-viewer` importing `world-model` would be a new in-process coupling,
  which CLAUDE.md allows only with a stated reason (body-layer <-> world-model is the one). The
  default is HTTP/JSON. Options: call world-model over HTTP, or carry the small math itself
  (pyproj + Syria tmerc parameters + the fitted affine). Decide at plan time.
- The reverse direction (click a chart point -> show its MGRS / lat-lon in the page) uses the
  same fit; it could be done in the browser alone with a JS port of B and C, or by asking the server.

## Open for the user

1. Accuracy needed for a waypoint — ~100 m, or tighter?
2. Who sends the REST call — Petrovich/body-layer (a route it knows), a mission tool, or you?
   That decides the endpoint's shape and whether waypoints carry names or order.
3. Syria only for now?
