# RC-3 — Chart tools, stage 2: distance and bearing on the 32m chart

- [~] **RC-3 — Measuring tools on the chart: distance and bearing. 32m tier only. They are modelled
  as hand-held instruments that the user drags and rotates, the shape the user's guideline sets,
  with plain visuals for now.** #status/in-progress
  Filed 2026-12-08 by user direction. Stage 2 of two; drawing is [[RC-2]], which this follows. The
  user's words are quoted in full on [[RC-2]]. The guideline that shapes this entry:

  > *"Mi-24 is a pre-computer are aircraft. I'd like to bring that hand-held tools feel, like
  > simulated physical ruler, harppi, 360 degree compass rose. User could drag them around and
  > rotate. Silent Hunter III has that feel and I like it, I'm going for something similar. First,
  > though, get tools forwing, UI finesse is later."*

  **How the guideline is applied:** the instrument model comes **now**. A ruler, dividers
  (*harppi*) and a compass rose are chart-anchored objects the user can place, drag and rotate.
  The *look* comes later under [[RC-B3]]: textures, engraved scales, physical handling. That way
  the later work is a reskin rather than a rebuild, because a measure-by-click-two-points tool
  could not be reshaped into a draggable ruler. **Confirmed by the user 2026-12-08:** *"correct"*.

  **Why (inferred):** the pilot's planning question is "how far, and which way." Examples are
  distance and heading to the target area, or how far a threat ring reaches. A pre-computer crew
  answered it with a ruler, dividers and a protractor on a paper chart.

  ## The fact this depends on: the chart's scale and orientation

  Distance needs metres per chart pixel, and bearing needs to know which way is north on the
  chart. **Neither has been measured.** What is known:

  - **Scale: an inference, not a measurement.** The 32m tier is a 4 × 4 mosaic of 8192 px sheets,
    so 32,768 px across. The 64m tier covers the same ground in 2 × 2 sheets, so 16,384 px across
    (`raster-chart-viewer/research/2026-11-16-rastercharts-all-terrains-recon.md`). That fits a
    prefix that means **metres per base-level pixel**. Both tiers then come to about 1,049 km
    across. It must be checked against something printed on the chart before a distance is shown
    to the user. The chart's own UTM grid lines are the obvious ruler: their spacing is a known
    distance.
  - **North: unknown.** The scans carry a UTM grid, so "chart up" is roughly grid north. It
    differs from true north by the grid convergence, which grows away from the zone's central
    meridian. Magnetic variation is a separate offset again. Which north a bearing is read
    against is a plan-time question. A real crew reads the protractor against the printed grid or
    meridian, so the tool may need nothing more than that.
  - Georeferencing to DCS x/z (`world-model/src/raster/registration.py`) is **not** needed to
    measure. It covers Syria 64m only and is provisional.

  ## Scope

  - **Distance:** between two points on the chart, in km. Nautical miles too, if the user wants
    them; the Mi-24 instruments are metric.
  - **Bearing:** from one point to another, in degrees, against the north settled above.
  - **32m tier only.** Supporting 64m is [[RC-B2]].

  **Scope set — user, 2026-12-08:** *"note that north alignment can differ in different secions of
  the map. Alignning to notrh is out of scope. Getting the *scale* correct is important."*
  - **Scale is the requirement.** Distances must be right, so the metres-per-pixel calibration
    against the MGRS lines is the core of this milestone. It must also be checked in several parts
    of the mosaic, not only one.
  - **No north correction.** The tool does not compute or apply grid convergence or true or
    magnetic north. The "North" bullets above and below are background only, not work. Bearings are
    read against chart-up. A rotatable compass rose lets the user line it up with the
    printed grid lines by hand, the way it is done on paper. **Confirmed by the user 2026-12-08:**
    *"yes"*.

  **The calibration reference — user, 2026-12-08:** *"the chart tiles have MGRS lines (light blue)
  in them. That is a usefull tool for calibration."* MGRS is the UTM grid with lettered squares, so
  the light-blue lines are a printed metric ruler.
  - **Scale:** the pixel spacing between adjacent lines, divided into their known ground spacing
    (to be read off the chart), gives metres per pixel. **User's understanding, 2026-12-08:**
    *"Major grid lines 100 km and minor ticks 10 km"*. If the tier is 32 m/px, that predicts
    3,125 px between major lines and about 312 px between ticks. The measurement checks both. That settles the 32 m/px inference above.
    Measuring across many lines averages out scan error, and doing it in several parts of the
    mosaic shows whether the scale is uniform.
  - **North:** the lines' tilt from chart-vertical is grid north relative to chart-up, measured
    rather than assumed.
  - It can be measured on the tiles themselves, as a first plan step, before any distance is
    shown to the user.

  **Correction, 2026-12-08:** *harppi* is Finnish for a pair of **dividers**, not a protractor.
  The earlier text on this entry and [[RC-B3]] said protractor, and is corrected.

  **Scale measured, 2026-12-08** (`raster-chart-viewer/research/2026-12-08-chart-scale-mgrs.md`).
  The Syria 32m tier is **32.000 m/px**. Seven long-span measurements of the teal MGRS grid came
  within 0.3% of 32 on average. The individual spans ranged 31.0–32.6 m/px; the investigator
  attributes that to the measuring method, but it is unproven. The grid is a uniform 10 km line
  network, not 100 km lines with 10 km ticks. A 100 km boundary shows only by the change of square
  letters. **Acceptance therefore includes the user checking the ruler against ≥100 km of printed
  grid in several parts of the chart.** If it reads more than about 1% off anywhere, per-area
  calibration becomes a follow-up item.

  **Decisions — user, 2026-12-08** (answers to the questions below):
  *"Ruler first. Km only. No on screen read out. One of each tool. Reset at reload."*
  - **The ruler is built first.** Dividers and the compass rose follow, as later stages of this
    entry. Their order is not set yet.
  - **km only.**
  - **No on-screen readout.** The distance is read off the ruler's own engraved km scale, as on
    paper.
  - **One of each tool.** No tool position is stored: a reload puts the tools away.
  - Sketch of the three tools (throwaway): https://claude.ai/artifact/Gx9cjqte9QEb6XWbMBQM1R.
  - Plan: `plans/rc3-chart-measuring/plan.md`. Branch: `feature/rc3-chart-measuring`.

  **The harppi, described by the user 2026-12-08:** a drawing compass that holds a red, blue or
  black marker. The wheel sets the arm separation in km, read off a scale on the curved quadrant.
  Dragging the needle places it. Dragging the top swings the tool around the needle. Dragging the
  marker swings it and draws the arc. Verbatim, with open questions:
  `plans/rc3-chart-measuring/harppi-spec.md`. It is a later stage, after the ruler, and it
  replaces the plain "dividers" in the sketch.

  **Planned order of stages — user, 2026-12-08:**
  1. The ruler.
  2. *"when using marker to draw, snap to ruler edge when it's close. But the ruler first, this
     after."*
  3. Then the harppi (`plans/rc3-chart-measuring/harppi-spec.md`) and the compass rose
     (`plans/rc3-chart-measuring/compass-rose-spec.md`), in an order not yet set.
  All tools can be out on the glass together.

  **Amended 2026-12-08: the "glass" model abandoned, tools move to the chart.** Two live checks
  of the ruler (`docs/acceptance/2026-12-08-rc3-ruler-feedback.md`,
  `docs/acceptance/2026-12-08-rc3-tools-on-map-feedback.md`) found the screen-anchored "glass over
  the map" UX did not work: *"The glass over map and tool on glass concept has to be abandoned."*
  Tools now live in chart (image) coordinates, exactly like an RC-2 marker stroke, and move/scale
  with pan and zoom instead of staying screen-fixed. This also brought several further decisions
  forward that were originally left to later stages: the ruler is a fixed 200 km instrument
  (tick every 20 km, nothing more, for now); several instances of a tool can be out at once, added
  by its toolbar button and removed by dragging onto it or a "Clear tools" button; tools and
  drawings both survive a reload; the drawing layer gains real support for several layers,
  selected one at a time; and a right-click selects the hand (pan) tool. Full account and the
  superseded decisions: `plans/rc3-chart-measuring/plan.md` (U20–U25, C5–C11).

  ## Open questions for plan time

  1. Which instruments come first: a ruler, a protractor, a compass rose, or a single combined
     tool? Which one answers "how far and which way" fastest?
  2. ~~Which north do bearings use?~~ Settled 2026-12-08: aligning to north is out of scope (above).
  3. Can one 32m scale constant serve every terrain, or does each need its own check? Syria,
     Afghanistan and Kola all have 32m tiers, and Caucasus has a 0.5M folder holding 32m tiles.
