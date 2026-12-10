# RC-3 stage 1 — The ruler: plan

Video game add-on context: the raster chart viewer shows DCS World's own RasterCharts. This is a
browser measuring tool over a game map.

Branch: `feature/rc3-chart-measuring`. Roadmap entry: `raster-chart-viewer/ROADMAP/RC-3.md`.
Scale facts: `raster-chart-viewer/research/2026-12-08-chart-scale-mgrs.md`. Rough sketch:
https://claude.ai/artifact/Gx9cjqte9QEb6XWbMBQM1R (tool 1).

**Alignment roles skipped:** no Petrovich behaviour depends on this, which is the same reasoning as
RC-1 and RC-2. The user's decisions below are the behaviour spec.

## 2026-12-08 (second amendment): tools on the map, not on a glass — the glass metaphor abandoned

Live test of `a453bea3` (end-handle rotation) surfaced that the whole "glass over the map"
anchoring does not work as UX. Captured verbatim in
`docs/acceptance/2026-12-08-rc3-tools-on-map-feedback.md`:

> *"yellow circles behave as expected.*
> *The glass over map and tool on glass concept has to be abandoned. The UX does not work.*
> *-> no glass. Tools \*on the map\* and they stay fixed on the map. Viewport on the map moves and
> zooms, tool and map are fixed togher.*
> *-> there still needs to be a drawing layer (support having several layers)*
> *-> ruler: set to fixed 200 km length.*
> *-> there can be multiple instances of a tool on the map"*

Asked about layers-as-a-toolbar-list, add/remove-by-drag-and-a-clear-button, the 200 km ruler, and
reload persistence, the user answered:

> *"1 - yes, this is the use. All tools on top, not per layer. Drawing to top most active layer
> only.*
> *2 - approved, the UI/UX will be refined later, but this is the general principle*
> *3 - we'll need different lenght rulers. Start with 200 km and tick every 20 km. no further
> logic. Needs visual testing first.*
> *4 - survive*
>
> *Mouse right click selects hand tool."*

This reverses the glass-anchoring model built for RC-3 stage 1 at its root: a tool's position,
angle and length move to **chart (image) coordinates**, exactly like an RC-2 marker stroke, instead
of screen coordinates. Everything downstream of that one change — rendering, hit-testing,
clamping, persistence, the "one of each" rule — is re-derived below.

- **U20 — Tools lie on the chart, not the glass.** A tool instance's `center`, `angleDeg` and
  `lengthPx` are chart (image) px, the same frame RC-2 strokes already use. Pan and zoom move and
  scale a tool with the chart, exactly as they already do for a stroke — not a new mechanism, the
  one RC-2 already has. **Supersedes U13** (glass anchoring in screen space) and the "fixed size
  on screen" half of **U8** (the km-scale-changes-with-zoom half of U8 is moot: ticks are now a
  fixed physical marking on the ruler itself, see U21).
- ~~superseded by U26~~ **U21 — The ruler is a fixed 200 km instrument, tick every 20 km, nothing more.** `RULER_LENGTH_KM
  = 200` → `lengthPx = 200,000 / CHART_M_PER_PX = 6,250` chart px. Ticks are drawn at fixed
  fractions of the ruler's own length (0, 20, 40 … 200 km) — not recomputed from the current zoom,
  because the ruler's markings are now physically fixed to the instrument, like a real ruler's
  printed centimetres. This drops the whole adaptive 1-2-5-ladder/level-of-detail tick system
  (`pickMinorStepKm`, `MIN_TICK_SPACING_PX`, `MIN_MINOR_TICK_TARGET_PX`, `MIN_LABEL_SPACING_PX`,
  `STEP_LADDER`) entirely — there is no zoom-dependent step to choose any more. **Supersedes C2**
  (100 km) **and C3** (the adaptive ladder/LOD engraving). Other ruler lengths are later work, per
  the user's own "we'll need different length rulers... Needs visual testing first" — this stage
  ships the 200 km instrument only.
- **U26 — Default ruler: 10 km, minor tick every 500 m, major tick every 1 km** (user,
  2026-12-09: *"let's set a default ruler for now: length 10 km, minor tick every 500m, major
  tick every 1 km"*). Width 48 chart px (~1.5 km), handles sized from the width; first cuts.
  A ruler saved before this change keeps its stored 200 km length.
- **U27 — A tools config file** (user, 2026-12-09: *"we need a config file for the tools /
  rulers: lenght, major tick interval, minor tick interval / just pick the first configured ruler
  until support for many exist / no others yet"*). `raster-chart-viewer/static/tools-config.json`,
  `{"rulers": [{"name", "length_km", "major_tick_km", "minor_tick_km"}]}`; the first entry is used.
  Fetched at page load (no cache); an invalid or missing first ruler falls back to U26's built-in
  ruler with a console warning. Bounds: minor >= 50 m, minor <= major <= length <= 2,000 km,
  at most 4,000 minor ticks. A new ruler takes the configured length; rulers already on the chart
  keep theirs and take the configured ticks. Editing the file needs only a page reload.
- **U28 — Text and tool sizes are configurable** (user, 2026-12-09: *"make the text (number)
  size configurable"*, then *"have it for rulers too. while doing that, also make the tool size
  (=dimensions) configurable."*). Optional fields in `tools-config.json`, all in km on the map:
  rulers `width_km` (default 1.5) and `label_size_km` (0.45); harppis `label_size_km` (0.9),
  `arm_length_km` (default max_spread_km / 1.6) and `bow_radius_km` (default 0.35 x arm). Tick
  heights and the yellow circles follow the width (ruler) or arm (harppi). A bad value falls back
  to the built-in tool with a console warning. **The configured label size wins** (user,
  2026-12-09: *"I don't see the label size setting having any effect"*): the harppi's earlier cap
  at half the tightest major-tick gap (~0.44 km) undercut every configured size, so it was removed;
  overlap at a large size is the config's choice.
- **U29 — The config file documents itself** (user, 2026-12-09: *"I'd need to see the rules and
  available config options in the config file itself as a block comment documentation"*).
  `tools-config.json` opens with a block comment listing every field, its unit, default and rule,
  and what a bad value does. The page strips `/* */` and `//` comments before parsing
  (`static/config-comments.js`; markers inside strings are kept, an unterminated block is an
  error). The file keeps its `.json` name, so an editor may flag the comments as JSON errors.
- **U30 — The ruler pivots on the scale-side corner** (user, 2026-12-09: *"ruler rotate point is
  both end \*corner\* at scale side. The exact point where the scale shows 0 or max number."*).
  Dragging one end's yellow circle rotates the ruler about the *other* end's corner on the ticked
  edge (the 0 or the max-number point), not about that end's centreline. The circles themselves
  stay where they were; the dragged circle stays under the pointer.
- **U31 — Shift + drag on the ruler body rotates it** (user, 2026-12-09):
  > *"when dragging \*on the\* ruler -> normal move ruler; when dragging on the ruler with shift
  > held -> fix \*the end furthest from mouse\* to the map position (the corner as just
  > implemented) and rotate the ruler. rotation follows mouse while shift is held; shift can be
  > pressed while already dragging (=moving) ruler -> rotate mode; shift can be released while
  > dragging -> move ruler mode. touch screen: TBD"*

  The pivot is the U30 scale-side corner of the end farther from the pointer, chosen when Shift
  engages and kept for that rotation (so it cannot flip as the pointer crosses the middle). The
  ruler keeps its angle relative to the grab point, so engaging Shift causes no jump; releasing it
  continues the move from where the ruler now is. The yellow end circles keep U30's behaviour.
  Touch: TBD (user).
- **U32 — Cmd-Z / Ctrl-Z undo** (user, 2026-12-09: *"Cmd-Z / Ctrl-Z act as undo."*). Same as
  the Undo button: removes the active layer's last stroke. Ignored while a stroke is being drawn
  and while typing in a text field. Tool moves are not undoable (the Undo button never covered
  them).
- **U33 — Pen colour keys, in the config file** (user, 2026-12-09: *"keypress: '1' -> select
  red pen, '2' -> select blue pen, '3' -> select black pen -- into config file"*).
  `tools-config.json` `keys: {red, blue, black}`, each one character (not space, letters ignore
  case), defaults 1/2/3; a bad entry falls back to the defaults with a console warning. A key
  selects the pen like its swatch (and repaints the harppi pen, H22). Ignored with Cmd/Ctrl/Alt
  held, in a text field, or mid-stroke.
  Live test: *"nothing happens on 1,2,3 keypress"*. Cause: the terrain `<select>` keeps focus
  after a choice (chart clicks do not take it), and the key guard counted a `<select>` as a text
  field, so the keys -- and Space-to-pan and Cmd/Ctrl-Z -- were ignored for the session. Fixed
  both ways: the guard now means text entry only (INPUT/TEXTAREA/contentEditable), and the
  terrain picker blurs itself after a change.
  Still nothing after that; the real cause was the **Vimium** browser extension, which takes
  digit keys (repeat counts) before any page script sees them -- confirmed by the user: *"it was
  vimium. works now that I added exclusions"*. A focus-on-chart-press change made on the way
  (from a `document.hasFocus()` probe taken with DevTools focused) was reverted as unneeded. The
  config file's KEYS section now says that keyboard extensions may need the viewer excluded.
- **U22 — Multiple instances, added and removed by hand.** Each press of the "Ruler" toolbar
  button adds a *new* instance, horizontal, centred on the current view — it is no longer a
  single out/away toggle. Dragging an instance onto its toolbar button removes that instance. A
  "Clear tools" button removes every tool instance. The tool last touched (grabbed, or just
  dropped) comes to the top. **Supersedes the "one of each tool" clause of U6 and of U17** — the
  rest of U17 (a list of tools, hit-tested and press-arbitrated the same way, not a single
  hardcoded tool) stands and now also covers multiple instances of the *same* tool, not only one
  of each kind.
- **U23 — Tools survive reload**, persisted the same way RC-2's strokes are (sessionStorage, keyed
  per terrain). **Supersedes the "reset at reload" clause of U6.**
- **U24 — Drawing layers.** A layer list in the toolbar: add a layer, select one (the "active"
  layer), hide or show each. A new stroke always goes to the selected layer. Undo and Clear act on
  the selected layer only, not on every layer. Layers persist the same way strokes already do.
  Tools are never on a layer — they are drawn above every layer, always, regardless of which layer
  is selected or hidden. ("Top-most active layer" is read as: there is one selected layer at a
  time, and that is where a new stroke goes — to be confirmed once there is something to look at,
  per the user's own "to confirm at test" framing of this when first asked.)
- **U25 — Right mouse click selects the hand (pan) tool.** `drawing.js` already has a "hand" mode
  (U2 of the RC-2 plan); this binds a right-click anywhere on the chart to it, regardless of what
  is under the pointer (including a tool instance) or what mode/tool was active.

## Chosen first cuts (architect, 2026-12-08) — not asked; flag at acceptance

- ~~superseded by U26: width is now 48 chart px (~1.5 km) for the 10 km ruler~~ **C5 — Ruler width: 150 chart px (≈4.8 km ground width).** About 2.4% of the 200 km length —
  thin relative to its length, matching a real ruler's proportions; tuned by eye, retune freely.
  Replaces the screen-fixed `RULER_WIDTH_PX = 56`.
- ~~superseded 2026-12-08 by the user: "The yellow 'drag here' cirles stay fixed size on screen -> must scale with zoom, they are part of the ruler." The floor is removed; handles are chart-px only.~~ **C6 — End-handle minimum on-screen size: a 14 px screen-px floor on the hit radius (and the
  smaller drawn radius under it), regardless of zoom.** A handle's *nominal* size is a chart-px
  radius (so it looks proportionate to the ruler at a normal viewing zoom, scaling with it like
  the body does); at hit-test and draw time the effective screen radius is `max(nominalChartPx *
  screenPxPerChartPx, 14)` — so zoomed far out, where 6,250 chart px of ruler is a sliver on
  screen, the handles stay grabbable at a constant minimum size instead of shrinking to
  sub-pixel. No ceiling: zoomed in, a handle is allowed to look large, the same way the body does.
  This means `hitTestRuler`'s handle radius becomes a parameter the caller computes for the
  current zoom, not the module constant it reads today.
- **C7 — Rendering: draw tools on a canvas via the viewport's chart→screen projection, like RC-2's
  strokes — not a DOM sibling element with a CSS transform.** One-line reason: U13 (the premise
  for the DOM-sibling choice — "the ruler needs no chart coordinates") is gone; a tool that must
  track pan **and zoom** like a stroke needs exactly the projection machinery `drawing.js` already
  has (`imageToViewerElementCoordinates`/`viewerElementToImageCoordinates`), not a second
  mechanism. A new `#tools-overlay` canvas, DOM-sibling of `#draw-overlay` and after it in document
  order (so it paints on top, matching "tools always drawn above all layers", U24), replaces every
  tool's own per-instance DOM element.
- **C8 — Rename `glass-tools.js` → `chart-tools.js`** (`PetrobrainGlassTools` →
  `PetrobrainChartTools`, `tests/js/glass-tools.test.mjs` → `tests/js/chart-tools.test.mjs`).
  One-line reason: the module's name and every comment in it describe the "glass" metaphor the
  user has now explicitly abandoned ("no glass"); reshaping the manager's behaviour while keeping
  a name that asserts the opposite of what it now does is the kind of stale-name drift root
  `CLAUDE.md` already warns about elsewhere in this project. Local, reversible, no behaviour
  change — decided here rather than left to the implementer.
- **C9 — Tool persistence key and format.** `petrobrain-rc3-tools:<terrainKey>`
  (mirrors `petrobrain-rc2-drawing:<terrainKey>`), a JSON array of `{kind, center: {x, y},
  angleDeg, lengthPx}` (chart px/degrees), parsed as defensively as `parseStrokes` — a malformed
  entry is dropped, never thrown. Z-order is not stored explicitly; array order on load is
  whatever order the instances were last saved in, which already approximates last-touched-on-top
  without a second mechanism.
- **C10 — The native context menu is suppressed over the chart area.** A right-click both
  switches to the hand tool (U25) and calls `preventDefault()` on `contextmenu`, so the browser's
  own menu never appears over the chart. Reason: popping a native menu over the map on every
  right-click while also silently switching tools would read as two unrelated things happening at
  once; suppressing it is what makes "right click selects hand" read as one deliberate action.
- **C11 — Layer-list UI, minimal.** One "Add layer" button; each layer gets one row with its name,
  a visibility checkbox, and a click-to-select affordance highlighting the active one. No rename,
  no delete, no reorder — not asked for, and the user's own "UI/UX will be refined later" covers
  it. A new toolbar container, `#layers-toolbar`, alongside the existing `#draw-toolbar` and
  `#ruler-toolbar`.

## User decisions (2026-12-08)

- **U1 — 32m tier only.** As RC-2. On any other tier the ruler is hidden and its button disabled.
- **U2 — Scale correct is the requirement; north is out of scope.** *"Getting the *scale*
  correct is important."* No north, convergence or bearing is computed.
- **U3 — The ruler first.** Dividers and the compass rose are later stages of RC-3.
- **U4 — km only.**
- **U5 — No on-screen readout.** *"No on screen read out."* The user reads the distance off the
  ruler's engraved km scale, as on paper. The ruler shows no number for the span between two
  points.
- ~~superseded by U22/U23~~ **U6 — One ruler. No stored position.** *"One of each tool. Reset at
  reload."* The ruler is either out on the chart or put away. A reload puts it away.
- **U7 — The instrument model now, the look later.** The ruler is placed, dragged and rotated; the
  polish is [[RC-B3]]. User: *"First, though, get tools forwing, UI finesse is later."*

## Chosen first cuts (not asked; flag at acceptance)

- ~~superseded by U8 at the time; reinstated in substance by U20, 2026-12-08~~ **C1 — The ruler is
  fixed to the chart, like the RC-2 marker.** It keeps its ground length whatever the zoom, so it
  looks longer when zoomed in, like a real ruler on paper. At high zoom only part of it is on
  screen. The user pans to see the rest, or zooms out to rotate it.
- ~~superseded by U21/C5~~ **C2 — Length 100 km** (`RULER_LENGTH_KM = 100`, i.e. 3,125 chart px),
  matching the 100 km MGRS squares. Width about 6 km. Both are named constants, tuned by eye.
- ~~superseded by U21~~ **C3 — Engraving along one edge:** a tick every 1 km, longer at 5 km,
  longest at 10 km, with labels 0, 10, 20 … 100 and "km" at the end. **Level of detail:** a tick
  class is not drawn when its screen spacing falls below about 4 px, and labels are dropped when
  they would collide. So zoomed far out the ruler shows only the 10 km marks.
- **C4 — Body semi-transparent,** so the chart shows through, as with a clear plastic plotter.
  It is drawn above the marker strokes. (Stands, unaffected by this amendment.)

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

- ~~superseded by U20/U21~~ **U8 — Fixed size on screen; the km scale changes with zoom.** This
  replaces C1. The engraving is recomputed for the current zoom: ticks at a sensible 1-2-5 step in
  km, with labels to match. It is read exactly as before, against the printed scale. (C1's
  substance — the ruler fixed to the chart, scaling with zoom like the RC-2 marker — is
  reinstated by U20, 2026-12-08.)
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
  - ~~superseded by U20~~ **U13 — The ruler lies on the glass.** Its position, angle and length
    are in screen space. Panning and zooming move the chart underneath, and the ruler stays where
    it was put. Only its km engraving changes with zoom. So the ruler needs no chart coordinates.
    The scale is screen px per km = (screen px per image px at the current zoom) × 1000 /
    `CHART_M_PER_PX`.
  - ~~superseded by U18/U19~~ **U14 — It rotates about its centre point.**
  - ~~superseded by U21/C5~~ **U15 — Length is 60% of the viewer's width**
    (`RULER_VIEW_FRACTION = 0.6`, a first cut). Width is a fixed screen size, scaled to match a
    ~6 km look at the default opening zoom, or simply ~56 px; tune by eye. On a window resize, it
    is re-clamped so the ruler stays on screen.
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
- ~~superseded by U20/C7~~ **Implementation hint, not a requirement:** because the ruler is
  screen-fixed, a real DOM element over the viewer may be simpler than routing through
  OpenSeadragon's events. That would be an absolutely positioned element, rotated with a CSS
  transform, with `touch-action: none`. It would catch its own pointer and wheel events
  natively, and stop them reaching OpenSeadragon, and its hit area would follow its rotation for
  free. The engraving would be drawn inside it with canvas or SVG. The implementer picks between
  this and the shared overlay canvas, and says why. (This is exactly the DOM-sibling choice the
  first implementation pass made, per its own reasoning in `implementation.md`; C7 above
  supersedes it now that a tool must track zoom like a stroke, not just pan.)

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

- **U17 — The ruler, the harppi and the compass rose can all be out at once,**
  ~~superseded by U22~~ *one of each (U6)*. The ruler stage must not assume it is the only tool.
  Hit-testing, the press-priority contract and gesture handling should all work against a list of
  tools — and now, per U22, against a list that can hold several instances of the *same* tool,
  not only one of each kind.
- **Overlap, a first cut:** the tool last touched comes to the top and gets the press. ~~Revised
  by U23/C9~~ *The order is not stored, because a reload puts every tool away.* Tools now survive
  reload (U23), so the order instances are saved in on disk is loaded back in the same order —
  the last-touched-on-top order approximately carries over for free, with no separate z-order
  field (C9).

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

## Interaction (first-pass diagram; superseded in shape, not in spirit, by the Design Overview below)

```mermaid
flowchart TD
  P[canvas-press on the chart] --> H{ruler out and pointer on it?}
  H -->|on an end handle| R[rotate about the other end]
  H -->|on the body| M[move the ruler, keeping its angle]
  H -->|no| D[RC-2 drawing or OpenSeadragon pan, as today]
  R & M --> X[cancel OpenSeadragon's pan, flick and click-zoom for this gesture]
  T[second touch lands] --> C[abandon the ruler drag; OpenSeadragon pinch takes over]
```

This still describes the *gesture* contract accurately (which zone wins a press, what happens on
a second touch) — only the coordinate frame the hit-test runs in has changed (U20). The bullets
below it (the "Ruler" button as an out/away toggle, re-clamping to stay on screen) are superseded
by U22 (add/remove by button-press/drag, no toggle) and the removal of viewport-clamping (see
Design Overview and Shape of the code below) — not repeated here to avoid saying the same thing
twice; this stage's actual contract is the rewritten "Shape of the code" and "Stages" sections.

## Design Overview (diagrams) — 2026-12-08 amendment

Three modules, four pieces of state, one canvas each for drawing and tools (tools paint above
drawing, per U24):

```mermaid
flowchart TB
  subgraph chart_area["#chart-area (shared viewport frame)"]
    direction TB
    viewer["#viewer — OpenSeadragon canvas"]
    drawOverlay["#draw-overlay canvas (RC-2 strokes, by layer)"]
    toolsOverlay["#tools-overlay canvas (tool instances, always on top)"]
  end

  subgraph dj["drawing.js"]
    layers[("layers: list of {id, name, visible, strokes}\nactiveLayerId")]
    rmb["contextmenu -> hand mode (U25)"]
  end
  dj -- paints --> drawOverlay
  dj -- persists --> ss1[("sessionStorage\npetrobrain-rc2-drawing:&lt;terrain&gt;")]

  subgraph ctj["chart-tools.js (renamed from glass-tools.js, C8)"]
    registry[("tool instances: {kind, center, angleDeg, lengthPx}\nall in CHART px, like a stroke")]
    arbitration["capture-phase pointerdown/move/up on #chart-area:\nhit-test (chart-space projection) -> consume,\nor fall through to #viewer untouched"]
  end
  ctj -- paints --> toolsOverlay
  ctj -- persists --> ss2[("sessionStorage\npetrobrain-rc3-tools:&lt;terrain&gt;")]

  subgraph rj["ruler.js"]
    geom["hitTestRuler / rotateAboutHandle / engravedEdgeLine\n(reused, chart-px units)\nfixed-20km tick list (new, replaces the adaptive ladder)"]
  end
  rj -- "registers instance factory" --> ctj
  ctj -- "calls hitTest/draw per instance" --> rj

  arbitration -- "hit: consume press, mutate" --> registry
  arbitration -- "no hit: untouched" --> viewer
```

Who owns what: `drawing.js` owns stroke **and layer** data and its own persistence key;
`chart-tools.js` owns the tool-instance list, the press-priority arbitration, and its own
persistence key; `ruler.js` owns only the ruler's own shape (geometry, hit-test, draw) and holds
no data of its own — everything it needs is read from the instance object `chart-tools.js` passes
it, the same `registerTool`-style contract as before, just re-expressed for instances rather than
one singleton tool.

## Shape of the code — amended 2026-12-08 (reuse vs. dead weight, named explicitly)

- **Do not fork the RC-2 plumbing** (root `CLAUDE.md`, "Do not reinvent the wheel") — now more
  literally true than the first pass: a chart-anchored tool needs *exactly* the chart↔screen
  projection `drawing.js` already has (`imageToViewerElementCoordinates`/
  `viewerElementToImageCoordinates`), not a parallel mechanism. `chart-tools.js` draws onto its own
  `#tools-overlay` canvas the same way `drawing.js` draws onto `#draw-overlay`: redraw on
  `update-viewport`/`resize`, 32m-tier gating via an `enabled` flag (not per-instance), sessionStorage
  persistence keyed by terrain, defensive parse (malformed entries dropped, never thrown).
- **Carries over unchanged (reused, not reinvented):** `toLocalFrame`, `hitTestRuler` (handle
  radius becomes a parameter, C6, instead of reading the module constant — the only signature
  change), `rotateAboutHandle`, `endPointScreen`, `engravedEdgeLine` (unchanged — it already takes
  center/lengthPx/widthPx/angleDeg as plain numbers, coordinate-system-agnostic, so it is exactly
  as correct in chart px as it was in screen px), `normalizeAngleDeg`. The *rendering* of a tick
  (draw a line, draw a label) carries over too; only how the tick **list** is built changes (see
  below).
- **Dead weight, to delete rather than carry over, because the reason for it is gone:**
  `clampCenter`, `rectHalfExtent`-as-used-for-clamping, `boundingHalfExtent`, `reclampTool`, and
  the whole viewport-clamp-on-resize/-on-gesture-end mechanism. A chart-anchored tool going off
  screen after a pan is **correct**, exactly like an RC-2 stroke going off screen — there is
  nothing left to clamp to the viewport. (`rectHalfExtent`'s rotated-rectangle maths might still be
  useful for a future disc/other-shape tool's own hit-test, but not for this purpose; if the
  implementer finds no other caller, drop it too rather than keep an orphaned export.)
- `pickMinorStepKm`, `buildTickList`'s adaptive-ladder/level-of-detail logic, `MIN_TICK_SPACING_PX`,
  `MIN_MINOR_TICK_TARGET_PX`, `MIN_LABEL_SPACING_PX`, `STEP_LADDER` — **all dead weight**, replaced
  by a fixed `{0, 20, 40, ..., 200}` km tick list (U21: "tick every 20 km, nothing more"), built
  once from `lengthPx` alone, not from the current zoom. No labels this pass (literal reading of
  "nothing more"; the user's own "needs visual testing first" already covers whether labels come
  back).
- **The press-priority contract is unchanged in shape**: one set of capture-phase pointer
  listeners on `#chart-area` is still the single decision point, still independent of registration
  order. What changes is only what the hit-test does with the raw pointer position: convert it to
  a chart-space point (`viewer.viewport.viewerElementToImageCoordinates`, the same conversion
  `drawing.js`'s `onPress` already does) before calling a tool's `hitTest`, instead of comparing it
  directly against screen-space geometry.
- **Instances, not a singleton tool.** `chart-tools.js`'s registry becomes a list of instances
  (already true in shape per U17, now exercised for real by U22): `addInstance(kind)` (view-centre
  placement), `removeInstance(tool)` (drag-release over the owning toolbar button), `clearAll()`.
  `ruler.js` exports an instance **factory**, not a single `tool` closure.
- **Layers are drawing.js's own change**, independent of chart-tools.js: `store` becomes `{layers:
  [{id, name, visible, strokes}], activeLayerId}`; `beginStroke`/`undoStroke`/`clearStrokes` all
  operate on `store.layers.find(l => l.id === store.activeLayerId)` instead of a single
  `store.strokes`; `redraw()` iterates layers in order, skipping hidden ones. **Migration**: a
  sessionStorage value that parses as a bare array (the old format) is wrapped into one layer
  ("Layer 1", visible, id "L1") on first load, then re-saved in the new `{layers, activeLayerId}`
  shape — the same defensive-parse posture `parseStrokes` already has, extended one level.
- **RC-B4** stays fixed (one `update-viewport` registration, not `animation` too) — `chart-tools.js`
  keeps its own single registration for the tools overlay, parallel to `drawing.js`'s for the
  draw overlay, not merged into one redraw function (two independent canvases, two independent
  redraw triggers, each cheap).

## Stages

**One stage.** Checks: ruff/mypy/pytest (no Python change expected — everything here is
`static/*.js` and `static/index.html`), `node --check` on every touched `.js` file and the page's
inline script, `node --test` on every `tests/js/*.test.mjs` (most of `ruler.test.mjs` and
`glass-tools.test.mjs`/`chart-tools.test.mjs` need rewriting: the adaptive-tick tests go with the
code they tested, the clamp tests go with `clampCenter`, and new tests are needed for the
fixed-20km tick list, chart-space hit-testing, and the handle-radius screen-floor formula). Per
root `CLAUDE.md`'s cadence, Performance Reviewer and Security run once, after this one stage, not
per sub-item below.

1. **Tools on the map.** Each tool instance stores `center`/`angleDeg`/`lengthPx` in chart
   (image) px (U20) and is rendered on `#tools-overlay` via the viewport's chart→screen
   projection, so it moves and scales with pan/zoom exactly like an RC-2 stroke. The ruler is
   `RULER_LENGTH_KM = 200` → 6,250 chart px (U21), tick every 20 km, nothing more, width
   `150` chart px (C5). Body drag moves it (now: new chart-space center = pointer's chart
   position + the grab offset, recomputed each `pointermove`); end-circle drag rotates about the
   other end, reusing `rotateAboutHandle` with chart-space points (U19 geometry, chart
   coordinates now). End-handle hit area: a 14 px screen-px floor on top of a chart-px nominal
   size, so handles stay grabbable when the 200 km ruler is a sliver on screen at a far-out zoom
   (C6) — no viewport-clamp of position any more (dead weight, see above): a tool going off
   screen is expected, the user pans back to it, same as a stroke.
2. **Multiple instances.** Each "Ruler" button press adds one instance at the current view
   centre, horizontal (U22). Dragging an instance onto the "Ruler" button removes it; a new
   "Clear tools" button removes every instance. The tool last touched (grabbed, or released) is
   moved to the end of the instance list, which is also paint/hit-test order (top-most wins),
   carrying over the existing `bringToFront`-style reasoning, now applied to array position
   instead of DOM append order.
3. **Persistence.** Tool instances survive reload, keyed per terrain
   (`petrobrain-rc3-tools:<terrainKey>`, C9), the same sessionStorage pattern and defensive parse
   `drawing.js` already has for strokes.
4. **Drawing layers.** A layer list in the toolbar (`#layers-toolbar`, C11): add a layer, select
   one (new strokes go there), hide/show each independently. Undo and Clear act on the selected
   layer only. Layers persist like strokes already do. Tools are never on a layer; `#tools-overlay`
   paints after `#draw-overlay` in DOM order, so a tool is always above every layer regardless of
   which is selected or hidden. **Migration**: old single-layer sessionStorage data (a bare
   stroke array) is wrapped into one default layer on first load under the new terrain-keyed
   format, then re-saved.
5. **Right mouse click selects the hand tool** (U25): a `contextmenu` listener on `#chart-area`
   switches `drawing.js`'s mode to `"hand"` regardless of what was active or what is under the
   pointer, and calls `preventDefault()` so the browser's native context menu never appears over
   the chart (C10).
6. **`glass-tools.js` → `chart-tools.js`** (C8): renamed, module comments rewritten for the
   chart-anchored model (no more "glass", no more screen-space framing), dead viewport-clamp code
   removed per "Shape of the code" above. `tests/js/glass-tools.test.mjs` →
   `tests/js/chart-tools.test.mjs`, same treatment.

Acceptance (user, desktop and tablet; `#needs-flight` once merged):
- Get two rulers out, move one by its body, rotate one by a handle, with the mouse and with one
  finger. A ruler drag never pans or flings the map. Two fingers still pinch and pan.
- Pan and zoom with a ruler out: it tracks the chart (position, size and angle on screen all
  change with the view), the way a marker stroke already does.
- Read 200 km against the printed MGRS grid in at least three corners of the Syria 32m chart (the
  same ≥1% scale check RC-3's roadmap entry already asks for, now against the longer ruler).
- Drag a ruler onto the "Ruler" button to remove it; add a few, hit "Clear tools", confirm all are
  gone.
- Reload the page: rulers and drawing both come back, in the same terrain.
- Add a second drawing layer, draw on each, hide one, confirm Undo/Clear only touch the selected
  layer, confirm the ruler is still drawn above both.
- Right-click anywhere on the chart while a colour or a tool drag is active; confirm it switches
  to the hand tool and no browser context menu appears.
- The ruler tier-gates and persists correctly: gone (not drawn, not grabbable) on 64m, reappears
  on switching back to 32m on the same terrain.

## Risks & Unknowns

- **OSD event interplay: pressing a tool vs. panning, now that hit-testing runs through a chart↔
  screen projection on every pointerdown/move instead of a fixed screen-space comparison.** The
  press-priority contract itself does not change (capture-phase on `#chart-area`, ahead of
  anything OpenSeadragon or `drawing.js` sees), but the *arithmetic* behind a hit now depends on
  the viewport's current state at the instant of the event — if the viewport is mid-animation
  (a spring-zoom still settling) when a press lands, the projection used for that one event must
  be read fresh, not cached from a previous frame. Likely fine (this is exactly what
  `drawing.js`'s own `onPress`/`onDrag` already do, unchanged), but worth a deliberate try during
  acceptance: grab a ruler the instant after a double-tap zoom animation starts.
- ~~Hit-testing in chart coordinates under zoom, specifically the handle-radius floor (C6).~~
  **Moot, 2026-12-08** (`7a096c8a`): C6's screen-px floor was removed per live feedback ("the
  yellow 'drag here' circles... must scale with zoom, they are part of the ruler") — the
  two-unit-system risk this bullet warned about no longer exists, since the handle radius is now a
  bare chart-px constant like the rest of the ruler's geometry. See the "Chosen first cuts"
  section's own strikethrough on C6 above.
- **Rotation across the chart↔screen map.** `rotateAboutHandle`'s reuse (now computing a
  chart-space angle from a chart-space pointer point) is only valid because OpenSeadragon never
  rotates or flips the viewport (U12, already verified with no `setRotation` call in the current
  diff) — so a chart-space angle and its on-screen angle are the same number. True today; worth a
  one-line comment in the code saying so, since it is exactly the kind of invariant that silently
  breaks if rotation is ever turned on for some other reason.
- **Multiple instances: hit-test and redraw cost scale with instance count.** Expected to stay
  small (a handful of rulers at most, per the acceptance list above), so not a performance-review
  trigger by itself, but worth a glance if the user adds many during live testing.
- **Right-click (U25) interacting with an in-progress drag or tool gesture.** Not specified by the
  user; assumed to be a standalone action (right-click while nothing is being dragged), not
  something that needs to interrupt an active left-button/touch gesture. Flag at acceptance if a
  right-click mid-drag does something surprising.
- **Layer migration is the only persistence-format change that must not silently drop a user's
  existing session drawing.** Low real risk (sessionStorage is per-tab, so there is rarely
  anything to migrate), but the defensive-parse posture must extend cleanly to the new
  `{layers, activeLayerId}` shape, not just the old bare-array one, or a reload could show an
  empty chart where strokes used to be.

## Second-order effect

Chart-anchored multi-instance tools and the layer list are both exactly what `compass-rose.js` and
`harppi.js` will need (chart coordinates, the same `registerTool`/instance-factory contract,
several instances, survive reload) — this stage removes, rather than defers, the main structural
work those two later stages would otherwise have had to redo on top of a screen-anchored,
singleton model. The literal-"nothing more" tick list and no-labels-this-pass choice (U21) narrows
what RC-B3's look-and-feel pass starts from, but does not block it.

## Out of scope

- Dividers and the compass rose: later stages of RC-3 (one-line note on each below).
- Any numeric readout (U5) — unaffected by this amendment.
- North and bearings in this stage.
- 64m ([[RC-B2]]).
- ~~Look and feel, including whether the ruler's ticks get labels back~~ **Built 2026-12-09**
  (`452917fe`): km numbers now draw at every major tick, direct user instruction ("draw numbers at
  major ticks"), ahead of the rest of [[RC-B3]]'s look-and-feel pass (material, shadow, engraved
  texture), which is still out of scope here.
- Other ruler lengths (the user's own "we'll need different length rulers... Start with 200 km" —
  this stage ships 200 km only).
- A visible drop-target affordance while dragging a tool onto its toolbar button, and any
  rename/delete/reorder on a drawing layer — not asked for, left to the "UI refined later" the
  user has already said twice.

## Effect on the harppi and compass-rose specs (one line each, not re-planned here)

- **`compass-rose-spec.md`**: it is chart-anchored on the map too (an instance of the same
  `chart-tools.js` registry, geometry just a disc instead of a rectangle) and needs a rotation
  handle by analogy to the ruler's end circles now that wheel/twist rotation is gone for every
  tool (U18/U19 already noted this; unaffected otherwise by U20–U25).
- **`harppi-spec.md`**: its needle/placement is now naturally expressed in chart coordinates too
  (H2, "needle fixed on glass", already flagged as needing testing — read it as "needle fixed on
  the chart" going forward), and "the wheel sets km" still is not rotation, so U18 does not reach
  it; both questions stay open for whoever plans that stage, not resolved here.
- **Snapping the marker to the ruler's edge:** requested by the user 2026-12-08 as the *next*
  step after the ruler, not part of this stage. *"when using marker to draw, snap to ruler edge
  when it's close. But the ruler first, this after."* The ruler's code should expose its edge
  line so this needs nothing more from it.

### Map zoom and pan — user, 2026-12-09

> *"map zoom & pan - disable zoom on click - key '0' zoom map out to fit to window - inhibit"*

- **U34 — No zoom on click, in any mode.** OpenSeadragon's `clickToZoom` is off for mouse, touch
  and pen from the viewer's construction (drawing.js already turned it off while a pen is
  selected; now hand mode too). Wheel, pinch and the zoom buttons still zoom.
- **U35 — Key 0 never zooms out to fit.** OpenSeadragon's keyboard default sends 0 to the home
  view; `index.html` cancels that one key on `canvas-key` (0 selects the eraser, E3). Other
  OpenSeadragon keys unchanged. Checked in headless Chrome with the vendored viewer: zoom 4.00
  stays 4.00 after 0 (without the handler it went to 0.89), `clickToZoom` false for each device.

### Ruler without end circles — user, 2026-12-09

> *"remove the yellow circles from ruler tool"*

- **U36 — No yellow end circles, and no end handles.** The circles were the U19/U30 rotate
  handles; rather than leave invisible handles, a press on the ends now moves the ruler like
  the rest of it. Turning is by Shift-drag (U31), as for the rose and harppi. Supersedes U19/U30
  for the ruler's ends (their geometry code stays, unused).

### Bigger default ruler — user, 2026-12-09

> *"ruler: - keep the image in tool box as it is - set default ruler lenght to 30 km - set default
> ruler width to 2 * it's current width"*

- **U37 — The default ruler is 30 km long and 3 km wide** (ticks unchanged: 500 m / 1 km), both
  built in and in the shipped `tools-config.json`. The toolbox picture keeps the earlier 10 km x
  1.5 km look.

- **U38 — Tools are sized to the view when taken out** (user, 2026-12-10: *"instead of fixed tool
  sizes, dynamic sizes - tool size a certain (configurable) proportion of screen width. Set
  itinial value as .6 for ruler and harppi, .4 for rose"*; asked *when*, the user chose **"At
  take-out"**). A tool taken out of the toolbox is `screen_fraction` of the chart area's width:
  the ruler's length, the harppi's maximum opening (so it reaches as far as the ruler), the rose's
  diameter. It then stays chart-anchored (U20): zooming scales it, a harppi keeps its opening.
  The configured tool is the template for proportions: width, number size, arm and bow scale with
  the size; the long-tick step scales and is rounded to 1/2/2.5/5 x 10^n km, the short step
  divides it as the template's does. Sane bounds as before (ruler 0.5-2000 km, harppi 1-500 km,
  rose 0.5-500 km radius, tick caps, 50 m minimum step). Tools already on the chart keep their
  size; the harppi's maximum opening is saved with it (`sizePx`). Resolves the deferred "Main use
  range" question in `toolbox-spec.md`: at a 100 km view the ruler reads 0-60 km, at 300 km
  0-180 km, both with readable numbers.

- **U39 — A lighter harppi, same reach** (user, 2026-12-10: *"harppi needs to be visually
  smaller, lighter. Still have the same reach, but narrower parts."*). Drawn arms about half as
  wide (0.032 of the arm, was 0.06), shorter grip (0.15, was 0.22), and so a smaller hinge block;
  bow ticks shortened (1/20 and 1/10 of the bow radius, were 1/12 and 1/6), bow numbers 0.6 km in
  the template (was 0.9), so the metal scale band is slimmer. Grab areas of the arms, grip and
  hinge are unchanged (they are no harder to pick up); the scale band's move-only area shrinks
  with the band. Arm length and maximum opening unchanged.

- **U40 — Harppi takes 0.4 of the view** (user, 2026-12-10: *"set default size to .4"*): the
  harppi's default `screen_fraction` is 0.4 (its widest opening), like the rose; the ruler stays 0.6.

- **U41 — Harppi scale arc: short ticks, one between, bigger numbers** (user, 2026-12-10:
  *"tick length *=.3 - small ticks every .5 of large ticks - use freed space for larger
  numbers"*). Ticks 0.3 x their U39 length (0.015 and 0.03 of the bow radius); the template's
  short step is half its long step (2.5 / 5 km), and scaled harppis keep that ratio; numbers 1.0 km
  in the template (were 0.6). Where the non-linear scale crowds them, numbers are drawn every
  2nd / 4th / 8th long tick, the smallest step at which none run into each other (ticks all stay).

- **U42 — The harppi's scale rides the needle arm** (user, 2026-12-10: *"harppi scale arg - fix 0
  at the sharp arm - do not draw arc towards negative values"*). Like the arc riveted to one leg
  of real dividers: 0 is on the needle arm, spread s is engraved at twice the apex half-angle from
  it towards the pen arm, so the pen arm still points at the current reading; the arc and its
  metal band run from 0 (a small pad for the 0 to sit on) to the maximum, nothing towards negative
  values. The scale now turns with the needle arm as the harppi opens. Twice the old angular
  spread, so the numbers have room again (all shown at a 100 km view). The band's move-only grab
  area follows the same extent.

- **U43 — The harppi drawn from the user's pictures** (user, 2026-12-10: *"texture files for harppi
  in textures/harppi/ left_arm, right_arm, head, arc, pen_red, pen_blue, pen_black. left_arm,
  right_arm and head have a white round dot for alignment. That dot is the connection/rotation
  point, align the images by that. I will later remove the white dot, so save the coordinate. the
  goal is to assemble the parts to look like the attached image. The arc does not have the scale,
  that has to be drawn. Replace the CSS parts with these textures. Harppi functionality stays
  same, only visual representation changes."*). Assembly, bottom to top: pen (selected colour; a
  grey-filtered pen when none), pen arm, needle arm, the arc with the km scale drawn on it, the
  head. The dots sit on the hinge; arms run dot -> tip onto hinge -> needle / hinge -> marker (pen
  arm + pen fitted together, the pen's top 20 px inside the collar). The arc's own centre sits on
  the hinge; its picture is bent (48 wedges) so the scale's 0 is just past the rivet at the needle
  arm and its maximum just short of the far rivet -- the picture's rivets are ~102 deg apart, the
  default scale spans ~106 deg. Scale line near the arc's inner edge, ticks outward, bold numbers
  beyond them, top towards the hinge, thinned evenly when crowded (U41); the red reading mark
  (H18). Numbers are capped to fit the arc. Geometry, grabs and readings unchanged; the arc's grab
  band now follows the picture's edges. Measured alignment points are `HARPPI_TEXTURES` in
  harppi.js (dots: left arm (79, 53), right arm (68, 48), head (90, 320)). Vector harppi drawn
  until the pictures load, or if one fails.

- **U44 — Ruler, toolbox and toolbox pens from the user's pictures; head without its dot** (user,
  2026-12-10: *"head_no_dot.png -> replaces head.png ... tool_box.PNG -> replaces the current tool
  box. Resize (stretch if needed) to fit current tool box dimensions. Replace CSS toolbox with this
  image. ruler.PNG texture for the ruler, without scale. replace ruler CSS with this image.
  ruler_ref.PNG is reference image for what it should look like. use the harppi pen images for the
  pens in the toolbox. Resize for toolbox as necessary, keep harppi pens current dimensions. All of
  this following the same principle as harppi. Visual change only."*).
  - **Head:** the dot-less picture is the old one re-saved ~1% larger; the dot mapped to (91, 320).
  - **Ruler:** the steel picture in three pieces -- the hole end and the far end at the picture's
    own proportions *past* the measuring length, the middle stretched over it (the picture is ~7:1,
    the ruler 10:1) -- so 0 and the scale sit exactly where they did. The km scale like the
    reference: ticks down from the engraved top edge, bold condensed numbers (up to 0.15 of the
    width), "KM" on the far end. The reference's lower scale is left out: it is a 1:100 000 map
    scale at a different spacing, wrong for these charts. The ends are grabbable (the hit length
    grows by the longer end, both ways); snapping and readings unchanged. The ruler is now
    **opaque steel** -- the see-through celluloid (C4) is gone with the picture; the map under
    it is hidden.
  - **Toolbox:** the picture (cropped to its opaque 504 x 1383) as a CSS 9-slice border image,
    110 px corner slices, stretched to the box; the frame (drag margin) and drawn rim follow the
    box width (42/504 and 110/504 of it). Wood SVG, sheen and inset shadows removed.
  - **Toolbox pens:** the harppi's pen pictures, lying tip-left, as thick as fit.
  - Vector drawings stay as the fallback until each picture loads.

- **U45 — The pen at the pointer is the pen picture** (user, 2026-12-10: *"'The pen and eraser
  drawn at the pointer are still the old ones' -> use the textures"*): `drawPenAt` draws the
  harppi's pen picture of the selected colour, tip on the pointer, same length (64 px) and slant
  as before. The eraser keeps its drawn look: there is no eraser picture yet.

- **U47 — Right-button drag = Shift + left-button drag** (user, 2026-12-10: *"on mouse right
  button drag - same behaviour as shift+left button drag"*; explored: right-click *"keep as is for
  now"*, on the map with a pen *"eraser, yes"*, *"tools mainly, but eraser is nice to have"*).
  - On a tool: grabs it as Shift + left would, Shift held for the whole drag -- ruler and rose turn,
    harppi pen arm / pen tip turn and scale, other harppi parts as a plain drag (H24 band moves).
  - On the map with a pen selected: rubs out (as E6's Shift), the eraser shown at the pointer.
  - A right-*click* (moved <= 4 px) still switches to the hand (U25); a right-*drag* does not, so the
    pen stays in hand after turning a tool or erasing. Middle button unchanged; hand mode: a
    right-drag on the map does nothing new.

- **U48 — The hand moves to the middle button; the right button is always Shift** (user,
  2026-12-10: *"'A plain right-click still switches to the hand tool.' -> lets make it middle
  (=button 3) click. Then plain right click can erase on map and act on tool"*). Supersedes U25's
  right-click and U47's click/drag split: a middle-button click (moved <= 4 px) anywhere on the
  chart selects the hand (its autoscroll suppressed); any right-button press -- click or drag --
  is a Shift + left press: on a tool, a Shift press; on the map with a pen, the eraser. The
  native context menu stays suppressed on the chart.
