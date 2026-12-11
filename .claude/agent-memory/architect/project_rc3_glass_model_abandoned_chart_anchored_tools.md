---
name: rc3-glass-model-abandoned-chart-anchored-tools
description: RC-3's "glass over the map" screen-anchored tool model was abandoned 2026-12-08 for chart-anchored tools; the pure rotation/hit-test geometry carried over unchanged, but viewport-clamp code became dead weight
metadata:
  type: project
---

RC-3's measuring tools (ruler, later harppi/compass rose) were first built screen-anchored (a
"glass" lying over the map, position/angle/length in screen px, independent of pan/zoom). Two
live checks the same day found this UX did not work; the user abandoned the metaphor entirely:
"no glass. Tools *on the map* and they stay fixed on the map." Tools now live in chart (image)
coordinates, exactly like an RC-2 marker stroke — moving and scaling with pan/zoom via the same
`imageToViewerElementCoordinates`/`viewerElementToImageCoordinates` projection `drawing.js`
already has. Amendment: `plans/rc3-chart-measuring/plan.md`, U20–U25/C5–C11 (2026-12-08, second
amendment).

**Why this matters for whoever plans the harppi or compass rose next:**

1. **Pure, coordinate-agnostic geometry survives a frame swap unchanged.** `hitTestRuler`,
   `rotateAboutHandle`, `endPointScreen`, `engravedEdgeLine`, `normalizeAngleDeg` all take plain
   `center`/`lengthPx`/`angleDeg` numbers and never assumed a unit — they were exactly as correct
   operating on chart px as they were on screen px. Nothing about their math needed to change,
   only what numbers get passed in. When a plan reuses geometry like this, check first whether it
   is already unit-agnostic before assuming a rewrite is needed.
2. **Viewport-clamping dies when the anchoring model flips, and it must be *removed*, not carried
   forward.** The whole `clampCenter`/`boundingHalfExtent`/`reclampTool` mechanism existed only
   because a screen-anchored tool needed to stay inside the viewport. A chart-anchored tool going
   off-screen after a pan is correct — exactly like an RC-2 stroke going off-screen — so that
   entire mechanism became dead weight to delete, not refactor. Watch for this shape generally:
   a "stay within the viewport" clamp is a tell that something is anchored to the screen, and it
   should be one of the first things re-examined when an anchoring model changes.
3. **A screen-space floor can still coexist with chart-space geometry, deliberately.** The end
   handles' hit/draw radius keeps a *screen-px* minimum (14px) even though the handle's nominal
   size is chart-px, specifically so they stay grabbable when the instrument is tiny on screen at
   a far-out zoom. Mixing a chart-native body with a screen-floored handle size is intentional
   here, not an inconsistency — but it is exactly the kind of two-unit-system seam worth flagging
   for the reviewer to re-derive by hand.
4. **An earlier "first cut" can be reinstated verbatim when feedback swings back.** The original
   plan's C1 ("the ruler is fixed to the chart, like the RC-2 marker") was superseded by U8
   (screen-fixed) after the user's first round of answers, then reinstated in substance by U20
   after the live check. When amending a plan, check whether the new direction is actually an old,
   already-reasoned-through first cut rather than something to design afresh.
