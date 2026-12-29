# WM-B21 P1: gathering from DCS in flight, probe results

<!-- doc-provenance:start -->
**Evidence for:** [[WM-B21]]
<!-- doc-provenance:end -->

2026-12-28. One probe flight for Petrobrain, a single-player DCS World video game add-on; nothing here
controls real hardware. Syria, air start near a city, about 500 m AGL. Probe
`aircraft-layer/dcs-export/petrobrain-wm-b21-gather-probe-hook.lua`, card
`docs/acceptance/2026-12-28-wm-b21-gather-probe.md`. Logs (git-ignored):
`docs/acceptance/logs-2026-12-28/`.

Timing is `os.clock` around each `net.dostring_in` call, 1 ms granularity: a median of 0 means under
1 ms. Every measured call touched ground not touched before (cold).

## Felt (user)

A few jerks, about every 20–30 s, in every phase including the quiet ones; the user puts them on DCS
over a large city, not the probe. No difference between quiet, 1 call/s and 4 calls/s.

## Measured

| Item | Result |
|---|---|
| Gather, 1 call/s, 10 points | 60 calls: mean 1.25 ms, peak 20 ms, 2 over 12 ms |
| Gather, 4 calls/s, 10 points | 240 calls: mean 2.45 ms, peak 17 ms, 56 over 4 ms, 6 over 12 ms; slow calls come in runs |
| `getSurfaceType` only | 150 points: mean 0.2 ms, peak 1 ms |
| `getHeight` + `getSurfaceType` | 10 points: mean 1 ms, peak 3 ms |
| Scenery search, ownship | 873 m radius, 438 objects: peak 1 ms |
| Scenery search, remote, 97 m | 0–14 objects: mean 1.3–2.3 ms, peak 4–7 ms |
| Handler returning false | stops the search (1 object returned) |
| Scenery types | houses and blocks mixed with trash cans, traffic lights, greenhouses, bridges, a gas station |
| Road snapping | 9 points 2 ms; 144 points 7 ms |
| Railroad snapping | 9 points under 1 ms |
| `world.getAirbases` | 225 (airfields, helipads, FARPs) in one 9 ms call, runway course/length/width readable |

## Findings

- 4 calls/s is not felt: the gatherer's interval is the LOS Hook's floor, 0.25 s.
- The gather phases ran 10-point calls, not the planned ~150–215: the probe sized them from a 3 ms
  peak on 10 points. Cost per call is mostly fixed (bridge call, cold terrain), not per point. Whole
  leaf calls (≈150 points) stay unflown; the gatherer's throttle (2 ms budget, 410 m parts when slow)
  covers them, and its trace (`bridge_call_ms`, `throttle`) measures them on the first gather flight.
- A capped scenery search works (WM-M14). Settlements must filter scenery by type.
- Airfields: one call per mission is enough (WM-M15).
- The quiet phases ran twice their nominal length (60 s, 40 s): a probe timing slip, no effect on the
  numbers.

## Road snapping against stored roads (offline, 2026-12-29)

The 144 snapped points at Stamo (12 × 12 lattice, 100 m; 142 distinct), measured against the moved-aside
stores (`syria-full` backup: `.routes` only; `latakia-20km`: `.routes` plus OSM roads):

| Compared with | Snapped points within 50 m | Distance |
|---|---|---|
| `.routes` roads | 80 of 142 | median 2 m; the other 62 lie on no `.routes` road |
| `.routes` + OSM roads | 142 of 142 | p90 9 m, max 26 m: the 62 lie on OSM roads |

- Snapped points sit on DCS's road geometry, and DCS snaps to roads the `.routes` decode lacks.
- Within the lattice square, 88 % of `.routes` road length and 49 % of OSM road length lie within 60 m
  of a snapped point: a 100 m lattice misses short village streets between lattice points.
- Consequence (WM-M15): snapping is the road source; reading `.routes` on Windows is not needed.

## Not checked

The Stamo village point found no scenery and may sit off the houses.
