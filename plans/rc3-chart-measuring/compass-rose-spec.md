# RC-3 later stage — the compass rose: the user's description

Video game add-on context: a bearing tool over DCS World's RasterCharts in the raster chart viewer.

Captured 2026-12-08, before planning. This follows the ruler stage and is not built yet.

## The user's words

> *"Compass rose similarly, plastic see through tool that has the degree markings on the outer
> edge.*
> *Wheel / two finger twist rotates."*

## Reading

"Similarly" is read as **handled like the ruler** (`plan.md`, U8–U16):

- It lies on the glass, at a fixed screen size. It carries degrees only, so zoom changes nothing
  on it.
- A drag anywhere on it moves it.
- The wheel rotates it about its centre, with the ruler's acceleration and wheel-only momentum.
  A two-finger twist also rotates it.
- It is a clear plastic disc, with degree markings on the outer edge: 1° minor, 5° medium and
  10° major ticks, and labels every 10° or 30°. N is marked.
- **No on-screen readout** (U5). The user turns it until N lines up with a grid line, and reads
  the bearing off the edge where the target lies. No north is computed (U2).

The ruler's code should be shaped so this is a second instance of the same handling (move, wheel
and twist rotation, glass anchoring) with different engraving, not a copy.

## Not yet settled, for this stage's plan

- **Size on screen.** A first cut would be about 40% of the shorter view dimension.
- ~~Whether a thin line from the centre to the pointer helps~~ **Settled 2026-12-08, no:** *"it
  would, but that's digital tools. The player will have to draw a line."* To read a bearing to a
  far mark, the player draws the line with the marker, as on paper.
- **One of each tool** (U6) still holds, and a reload puts it away.

## Rotation re-settled — user, 2026-12-09

Wheel and twist rotation were dropped for every tool (U18). Proposed: a yellow circle on the rim,
like the ruler's end circles. The user: *"yes"*.

- **R1 — Dragging a yellow circle on the rim rotates the rose about its centre.** Dragging
  anywhere else on it moves it. It lies on the chart (U20); several instances, persistence and
  config as for the ruler.

## Settled before build — user, 2026-12-09

Three questions put to the user with the mock (tinted clear disc, 1°/5°/10° ticks, numbers every
10°, N/E/S/W, centre cross). Answers: *"1 - yes 2 - yes 3 - mock-up look"*.

- **R2 — On the chart, sized in km.** Like every tool since U20 the rose lies on the chart and
  scales with zoom; its radius comes from `tools-config.json` (`radius_km`, first cut 10 km).
  Supersedes "fixed screen size" and "40% of the shorter view dimension" above.
- **R3 — Rotation as the ruler's (U31), no circle.** A plain drag anywhere on it moves it;
  Shift-drag rotates it about its centre, following the mouse; Shift may be pressed or released
  mid-drag. Supersedes R1's yellow rim circle (circles were dropped from the harppi, H19).
- **R4 — The mock's look:** clear tinted plastic disc, dark engraving, 1° minor / 5° medium /
  10° major ticks, numbers every 10° (N/E/S/W at the cardinals), a centre cross.

## Drawing through the disc — user, 2026-12-09

Asked whether, with a pen selected, the clear middle should let the pen draw (only the rim
grabbing), since as built a press anywhere on the disc grabs it. Answer: *"keep as is"*.

- **R5 — The whole disc grabs, pen selected or not.** To read a bearing, draw the line first,
  then lay the rose over it.

## Approval — user, 2026-12-09

> *"review + merge"*

Live-tested by the user on `feature/rc3-compass-rose` (R2-R5). Next in RC-3: an eraser.

- **R5** (user, 2026-12-10: *"draw faint lines from center point to each x*10 bearing"*): 36
  faint hairlines (0.8 px, 22% ink) from the centre to the inner ring at every 10 deg, turning
  with the disc; they start just past the centre cross so it stays clear, and run to the ticks
  when the numbers are too small to draw.
