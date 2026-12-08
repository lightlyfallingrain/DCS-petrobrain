# RC-3 stage 1 — The ruler: plan

Video game add-on context: the raster chart viewer shows DCS World's own RasterCharts. This is a
browser measuring tool over a game map.

Branch: `feature/rc3-chart-measuring`. Roadmap entry: `raster-chart-viewer/ROADMAP/RC-3.md`.
Scale facts: `raster-chart-viewer/research/2026-12-08-chart-scale-mgrs.md`. Rough sketch:
https://claude.ai/artifact/Gx9cjqte9QEb6XWbMBQM1R (tool 1).

**Alignment roles skipped:** no Petrovich behaviour depends on this, which is the same reasoning as
RC-1 and RC-2. The user's decisions below are the behaviour spec.

## User decisions (2026-12-08)

- **U1 — 32m tier only.** As RC-2. On any other tier the ruler is hidden and its button disabled.
- **U2 — Scale correct is the requirement; north is out of scope.** *"Getting the *scale*
  correct is important."* No north, convergence or bearing is computed.
- **U3 — The ruler first.** Dividers and the compass rose are later stages of RC-3.
- **U4 — km only.**
- **U5 — No on-screen readout.** *"No on screen read out."* The user reads the distance off the
  ruler's engraved km scale, as on paper. The ruler shows no number for the span between two
  points.
- **U6 — One ruler. No stored position.** *"One of each tool. Reset at reload."* The ruler is
  either out on the chart or put away. A reload puts it away.
- **U7 — The instrument model now, the look later.** The ruler is placed, dragged and rotated; the
  polish is [[RC-B3]]. User: *"First, though, get tools forwing, UI finesse is later."*

## Chosen first cuts (not asked; flag at acceptance)

- **C1 — The ruler is fixed to the chart, like the RC-2 marker.** It keeps its ground length
  whatever the zoom, so it looks longer when zoomed in, like a real ruler on paper. At high zoom
  only part of it is on screen. The user pans to see the rest, or zooms out to rotate it.
- **C2 — Length 100 km** (`RULER_LENGTH_KM = 100`, i.e. 3,125 chart px), matching the 100 km
  MGRS squares. Width about 6 km. Both are named constants, tuned by eye.
- **C3 — Engraving along one edge:** a tick every 1 km, longer at 5 km, longest at 10 km, with
  labels 0, 10, 20 … 100 and "km" at the end. **Level of detail:** a tick class is not drawn when
  its screen spacing falls below about 4 px, and labels are dropped when they would collide. So
  zoomed far out the ruler shows only the 10 km marks.
- **C4 — Body semi-transparent,** so the chart shows through, as with a clear plastic plotter.
  It is drawn above the marker strokes.

## User answers to the first cuts, and handling (2026-12-08) — supersede C1 and "Interaction" below

> *"1 - fixed size on screen. Scale changes when zooming.*
> *2 - let's start with that*
> *3 - yes*
> *4 - yes*
>
> *Moving it about: grab and drag any location of the ruler to move it, no rotation.*
> *Rotating it: mouse wheel rotates 1 degree per wheel event. With acceleration so that it can be
> rotated fast. A flip, will give it momentum to continue rotation. On touch, two finger twist
> rotates.*
>
> *(We never rotate the map!)"*

- **U8 — Fixed size on screen; the km scale changes with zoom.** This replaces C1. The engraving
  is recomputed for the current zoom: ticks at a sensible 1-2-5 step in km, with labels to match.
  It is read exactly as before, against the printed scale.
- **U9 — Drag anywhere on the ruler moves it. Dragging never rotates it.** The end-handle rotation
  in "Interaction" below is dropped.
- ~~superseded by U18/U19~~ **U10 — The mouse wheel over the ruler rotates it, 1° per wheel event.** Rotation accelerates
  as wheel events come faster, and a fast flick carries on with momentum that decays. The wheel
  away from the ruler still zooms the chart.
- ~~superseded by U18/U19~~ **U11 — On touch, a two-finger twist rotates the ruler.**
- **U12 — The map itself is never rotated.** OpenSeadragon's own rotation stays off.
- **Answered 2026-12-08:** *"1 - the glass metaphor is correct / 2 - Center point / 3 - let's
  try 60% view width / With "Flip" I meant flick. Spin of mouse wheel only. Two finder twist is
  easy and precise"*
  - **U13 — The ruler lies on the glass.** Its position, angle and length are in screen space.
    Panning and zooming move the chart underneath, and the ruler stays where it was put. Only
    its km engraving changes with zoom. So the ruler needs no chart coordinates. The scale is
    screen px per km = (screen px per image px at the current zoom) × 1000 / `CHART_M_PER_PX`.
  - ~~superseded by U18/U19~~ **U14 — It rotates about its centre point.**
  - **U15 — Length is 60% of the viewer's width** (`RULER_VIEW_FRACTION = 0.6`, a first cut).
    Width is a fixed screen size, scaled to match a ~6 km look at the default opening zoom, or
    simply ~56 px; tune by eye. On a window resize, it is re-clamped so the ruler stays on
    screen.
  - ~~superseded by U18/U19~~ **U16 — Momentum is for the mouse wheel only.** A fast wheel spin keeps the ruler turning
    after the last wheel event, slowing to a stop. A new wheel event or a press on the ruler
    stops it. The two-finger twist is direct, with no momentum.

### Handling, as it now stands (replaces "Interaction" below where they differ)

- Ruler button: out or away. It comes out centred in the view, horizontal.
- **Drag anywhere on the ruler moves it** (mouse, pen, one finger). The drag never pans, flings
  or click-zooms the chart. Off the ruler, everything is as RC-2 left it.
- **Wheel over the ruler rotates it** about its centre, ±1° per event with acceleration and
  wheel-only momentum. The wheel over the chart still zooms.
- **Two-finger twist rotates it** about its centre. The second finger may land anywhere while
  the first holds the ruler; this is easier on a narrow ruler, so the implementer should check
  it. While twisting, the chart neither pans nor zooms.
- The map never rotates (U12).
- **Implementation hint, not a requirement:** because the ruler is screen-fixed, a real DOM
  element over the viewer may be simpler than routing through OpenSeadragon's events. That
  would be an absolutely positioned element, rotated with a CSS transform, with
  `touch-action: none`. It would catch its own pointer and wheel events natively, and stop them
  reaching OpenSeadragon, and its hit area would follow its rotation for free. The engraving
  would be drawn inside it with canvas or SVG. The implementer picks between this and the
  shared overlay canvas, and says why.

### Rotation by end handles — user, 2026-12-08, after the first live test (supersedes U10, U11, U14, U16)

> *"mouse wheel rotation was a bad idea. Remove that functionality all together. (and two finger
> twist.) it's dropped for all the tools. instead have a yellow circle at each end of ruler -
> dragging that rotates the ruler, anchor point is the other end. Moving the rules stays same,
> except when dragging on the yellow spot, then the other end stays fixed."*

Captured in `docs/acceptance/2026-12-08-rc3-ruler-feedback.md`. The zoom defect reported in the
same message was withdrawn: *"the zooming does work. I got confused by the visual not being quite
like I expected ... Visual to be worked on later."*

- **U18 — No wheel rotation and no two-finger twist, for any tool.** U10, U11 and U16 are
  reversed; the wheel acceleration and momentum go with them. The wheel over a tool zooms the
  chart, exactly as it does anywhere else (it must not be swallowed by the tool). A two-finger
  gesture that starts on a tool does whatever two fingers do on the chart (pan/zoom), or nothing;
  it never rotates a tool.
- **U19 — A yellow circle at each end of the ruler.** Dragging one rotates the ruler about the
  **other** end, which stays fixed on the glass. The ruler's length does not change: the dragged
  end follows the pointer's *direction* from the fixed end, not its distance. The circles are on
  the ruler's long axis at each end, big enough to grab with a finger (first cut: ~28 px
  diameter hit area, drawn a little smaller), and they are part of the ruler's hit area. U14
  (centre pivot) no longer applies.
- **U9 stands for the rest of the ruler:** a drag anywhere else moves it, never rotates it.
- After an end-handle rotation the ruler is re-clamped to stay on screen, as after a move.
- The ruler's `getEdgeLine()` (for the snap-to-edge stage) must stay correct after a handle
  rotation.
- **The compass rose and harppi specs inherit U18.** The rose needs a different way to rotate
  (to ask when that stage is planned); the harppi's "wheel sets km" is not rotation and is
  to be confirmed then.

## All tools on the glass together — user, 2026-12-08

> *"All of these tool can be "on the glass" at the same time."*

- **U17 — The ruler, the harppi and the compass rose can all be out at once,** one of each (U6).
  The ruler stage must not assume it is the only tool. Hit-testing, the press-priority contract
  and gesture handling should all work against a list of tools.
- **Overlap, a first cut:** the tool last touched comes to the top and gets the press. The
  order is not stored, because a reload puts every tool away.

## Scale — the one number that matters

`CHART_M_PER_PX = 32` for the 32m tier: measured 32.000 ± 0.3% on average, from the research
note. The note's one open caveat is that individual spans ranged 31.0–32.6. That is why
acceptance includes the user checking the ruler against ≥100 km of printed grid in several
corners of the chart (RC-3 entry). The constant takes its value from the tier's own label, and
the research note says why that is right for 32m. It does not reuse world-model's
`registration.py`, which is a different tier and a different job.

**Sane values:** the ruler's position, angle and length are finite. Angles are normalised. A
tick-spacing calculation never divides by a zero zoom, and a hidden or degenerate state draws
nothing rather than NaN.

## Interaction

```mermaid
flowchart TD
  P[canvas-press on the chart] --> H{ruler out and pointer on it?}
  H -->|on an end handle| R[rotate about the other end]
  H -->|on the body| M[move the ruler, keeping its angle]
  H -->|no| D[RC-2 drawing or OpenSeadragon pan, as today]
  R & M --> X[cancel OpenSeadragon's pan, flick and click-zoom for this gesture]
  T[second touch lands] --> C[abandon the ruler drag; OpenSeadragon pinch takes over]
```

- **A "Ruler" button** toggles it out or away. Coming out, it is placed horizontally across the
  centre of the current view.
- **The ruler wins the press.** If a press lands on the ruler, it is grabbed whatever the
  drawing mode, and no stroke starts. Off the ruler, everything works exactly as RC-2 left it.
- **Body drag moves it. End-handle drag rotates it about the opposite end.** That is the
  natural paper motion: pin the 0 on a mark, swing the scale to the other mark. The handles are
  visible marks at each end, with a hit area at least ~44 screen px on touch.
- **What RC-2's live check taught, applied from the start:**
  - Cancel OpenSeadragon's pan on `canvas-drag`, its flick on `canvas-drag-end`, and its
    click-to-zoom on `canvas-click` for a ruler gesture. Flick runs on drag-end, separately from
    the drag, and on touch it is on by default.
  - A second touch abandons the ruler gesture, using the same native capture-phase touch
    tracking RC-2 added.
  - Two fingers on the ruler pinch-zoom the chart; they do not grab the ruler.
- **Space-hold** pans, as in RC-2, even over the ruler.

## Shape of the code

- **Do not fork the RC-2 plumbing** (root `CLAUDE.md`, "Do not reinvent the wheel"). The overlay
  canvas, the redraw on viewport events, the 32m-tier gating, the touch tracking and the
  gesture-setting handling already exist in `drawing.js`. The implementer either
  - lifts the shared parts into one small module that both tools use, or
  - adds the ruler as a second tool inside the same controller.
  Whichever is the smaller change. The ruler's own geometry is a DOM-free pure core, unit-tested
  with `node --test` like RC-2's:
  - its chart-pixel endpoints from its position, angle and length;
  - hit-testing a chart point against the body and the handles;
  - the rotation and move maths;
  - the tick list for a given zoom, including level of detail.
- **The press-priority contract** between the ruler and the drawing is explicit. One handler
  decides, and the other is told. It must not depend on whatever order the handlers happen to be
  registered in.
- **RC-B4** (double redraw per frame) gets fixed here if the shared redraw is touched anyway. The
  ruler adds drawing work every frame, so one redraw per frame now matters more.

## Stages

One stage: the ruler.

- Checks: ruff/mypy/pytest (no Python change expected), `node --check` and `node --test`.
- Acceptance (user, desktop and tablet; `#needs-flight` once merged):
  - Get the ruler out and put it away.
  - Move it and rotate it by either end, with the mouse and with one finger. A ruler drag never
    pans or flings the map. Two fingers still pinch and pan.
  - Read 100 km against the printed MGRS grid in at least three corners of the Syria 32m chart.
    It should agree to within about 1% (about 1 km over 100 km).
  - Check the engraving is readable at a few zoom levels.
  - The ruler is gone after a reload, and gone on 64m.
  - Drawing still works around it.

## Out of scope

- Dividers and the compass rose: later stages of RC-3.
- Any numeric readout (U5).
- North and bearings in this stage.
- 64m ([[RC-B2]]).
- Look and feel ([[RC-B3]]).
- **Snapping the marker to the ruler's edge:** requested by the user 2026-12-08 as the *next*
  step after the ruler, not part of this stage. *"when using marker to draw, snap to ruler edge
  when it's close. But the ruler first, this after."* The ruler's code should expose its edge
  line so this needs nothing more from it.
