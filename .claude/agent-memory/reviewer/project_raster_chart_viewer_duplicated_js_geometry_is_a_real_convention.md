---
name: project_raster_chart_viewer_duplicated_js_geometry_is_a_real_convention
description: raster-chart-viewer's static/*.js files deliberately duplicate small pure geometry helpers (e.g. projectPointOnSegment) across modules instead of requiring cross-module -- a real, pre-existing, cited convention, not scope drift to flag on sight
metadata:
  type: project
---

On the RC-3 snap stage (`plans/rc3-chart-measuring/snap-spec.md`, reviewed at `4991226d`),
`drawing.js` and `chart-tools.js` each carry their own copy of `projectPointOnSegment` (and a
paired distance helper) -- `{x,y}` vs `[x,y]` point convention, otherwise identical logic.

This is not an oversight to flag as "should be shared." `ruler.js`'s own `normalizeAngleDeg`
comment (predates this stage, line ~99) already states the rule explicitly: "the convention of
each pure-core module staying self-contained (no cross-module `require` assumed in the browser)."
This project has no build step for its vendored-vanilla-JS static files (`var`, no arrow
functions, plain `window` globals to match `index.html`'s own inline-script style -- see
`raster-chart-viewer/CLAUDE.md` "Tech stack"), so a cross-module `require` would need either a
bundler or a brittle `<script>`-order dependency; duplication is the deliberate trade.

**How to apply:** before flagging duplicated small pure functions in this subproject's
`static/*.js` files as a DRY violation, grep the existing modules (`ruler.js`,
`chart-tools.js`, `drawing.js`, `wheel-pan.js`) for a comment stating this convention first --
it is cited by name in each new instance ("same convention... applied here to a second small
geometry primitive"), so the Implementer already knows to say so rather than silently repeat it.
A *new* duplication that does NOT cite the convention, or that drifts in behaviour between the
two copies, is still worth flagging -- the convention covers the duplication itself, not a
silent behavioural fork.

See also [[feedback_check_for_an_existing_general_mechanism_before_scoping_a_new_one]] for the
general version of this check.
