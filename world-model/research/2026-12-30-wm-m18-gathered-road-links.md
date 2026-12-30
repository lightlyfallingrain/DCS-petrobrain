# WM-M18: gathered road links against known roads

<!-- doc-provenance:start -->
**Evidence for:** [[WM-M18]]
<!-- doc-provenance:end -->

2026-12-30. Offline check for Petrobrain, a single-player DCS World video game add-on; nothing here
controls real hardware. Data: the Syria probe store from the 2026-12-29 gather flights (7 sessions with
road points, 86,961 snapped points). Links rebuilt exactly as WM-M15 (`road_lines`: pairs ≤ 150 m,
minimum spanning forest). Each link is sampled every 5 m; its deviation is the largest distance from a
sample to a known road.

Known roads: `syria.routes` (backup `syria-full`) everywhere; OSM roads (`latakia-20km`, 2026-09 build)
only within 9.5 km of its centre. Only that box has a usable reference: elsewhere the median snapped
point lies 540 m from any `.routes` road, so `.routes` lacks most roads DCS snaps to there.

## Latakia box (14,455 links)

| Links | Count | Deviation |
|---|---|---|
| Both ends ≤ 15 m from a known road | 12,109 | 55 (0.5 %) over 30 m, none over 50 m |
| An end > 30 m from any known road | 2,346 | not judgeable: the point is on an unmapped road or off-road |

- Snapped points: median 2.7 m from a known road, 90 % within 30 m (P1: 142 of 142 at Stamo).
- The 1,383 points over 30 m from a known road form road-like chains (74 % have three such
  neighbours, clusters up to 585 m long), so most are DCS roads absent from both references.
- Spacing to the nearest snapped point: median 14 m. Links rarely span the full 150 m.

## What the pictures show

![Jablah centre: links over `.routes` and OSM roads](images/wm-m18-jablah-links.png)

- **Jablah (6,800 buildings):** DCS snaps only to the `.routes` main roads. The OSM town streets get
  no points, so there is no dense street grid for links to cross. Links follow the roads.
- Real defects are local: corner cuts at junctions (≤ 30 m), one link across a U-bend (30–50 m),
  and gaps where a sparsely sampled bend is bridged in a straight line.

![Al Ghuzlaniyah: gathered chains with `.routes` as the only reference](images/wm-m18-ghuzlaniyah-links.png)

- **Al Ghuzlaniyah (south of Damascus):** DCS snaps to a dense network that `.routes` lacks (red only
  means "no reference"). The chains look like streets, but without a reference cross-block links
  cannot be counted here.

## Consequence for WM-M18

The 195 cross-block links came from a simulated 120 m grid. In the one town with a full reference,
DCS's road network has no such grid, and links between known-road points stay within 50 m. The
remaining risk is towns where DCS does carry a dense network (Damascus area), which this data cannot
judge.

## Not checked

- Whether the minimum spanning forest cuts real road loops (it cannot represent a loop).
- Towns other than Jablah against a full reference.
