# RC-3 next stage: drawing a line with the ruler (marker snaps to the ruler edge)

Video game add-on context: a drawing aid on the DCS World chart viewer.

User, 2026-12-08: *"when using marker to draw, snap to ruler edge when it's close. But the ruler
first, this after."* Ruler approved 2026-12-09: *"ruler approved. perf, sec, merge. then drawing a
line with the ruler."*

## Proposals put to the user, and the answers (2026-12-09)

| # | proposal | answer |
|---|---|---|
| 1 | Which edge: both long edges, or only the ticked one | *"the edge with ticks"* |
| 2 | Snaps when a stroke starts close to the edge, within about half the ruler's width (~750 m) | *"ok"* |
| 3 | Near the edge the line follows it exactly: a straight line from where you started to where you are | *"yes"* |
| 4 | Drag clearly away mid-stroke: back to freehand from there, or straight until lift | *"changes to freehand from that point"* |
| 5 | Past the ruler's ends | *"change to freehand if drawing beyond ruler end"* |
| 6 | Touch: one finger, same behaviour | *"yes"* |

## Behaviour

- **S1 — Only the ticked edge snaps** (`getEdgeLine()` / `engravedEdgeLine`, already exposed).
- **S2 — A stroke snaps if it starts within half the ruler width of the ticked edge**, on either
  side of it, and between the ruler's ends. With several rulers, the nearest ticked edge wins.
- **S3 — While snapped, the stroke is the straight segment along the edge** from the start
  point's projection to the current point's projection.
- **S4 — Leaving:** when the pointer moves clearly off the edge (first cut: more than one ruler
  width away from it), or its projection goes past either end of the ruler, the stroke continues
  freehand from that point, joined to the snapped segment. It does not snap again within the
  same stroke (first cut, to confirm live).
- **S5 — Touch and pen behave like the mouse.** One finger; holding the ruler with a second finger
  is not part of this stage.
- Strokes keep RC-2's fixed chart-px width and land on the selected layer, as now.

First cuts to tune live: the snap distance (half width), the leave distance (one width), and
re-snapping within a stroke.

## Live acceptance (2026-12-09)

Built on `feature/rc3-ruler-snap` at `4991226d` and handed to the user with a five-item test list
(snap from inside and outside the ruler, leave the edge mid-stroke, draw past the end, press the
unticked half to move the ruler, touch). The user, after testing: *"approved"*.
