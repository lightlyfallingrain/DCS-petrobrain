---
name: reference_glass_tool_pointer_events_none_pure_hit_test
description: raster-chart-viewer glass tools (ruler, future compass rose/harppi) hit-test purely in script, with pointer-events:none on the DOM element -- not via event.target/CSS clip
type: reference
---

For RC-3's "glass tool" mechanism (`raster-chart-viewer/static/glass-tools.js` + `ruler.js`), the
first stage relied on the browser's own native hit-testing (`event.target`) to recognise a press
on a tool, which worked for a CSS-rotated *rectangle* (confirmed by testing) but left an open
question for a future *circular* hit area (the compass rose): whether `border-radius`/`clip-path`
actually constrains pointer hit-testing, not just paint, on the target browsers.

When the user later asked for end-handle rotation (two small circles per ruler, hit area bigger
than the drawn circle, extending past the tool's own body rectangle), that question would have
had to be answered to ship it via native hit-testing. Instead, the manager
(`glass-tools.js`'s `createManager`) was changed to do **all** tool hit-testing itself, in pure
script, from the raw pointer position (`findHit(point)`, each registered tool's own
`hitTest(point)`, top-most tool tried first) -- not just for the new handles, for the body too.
Every tool's own DOM element is `pointer-events: none`, so it never resolves as a native event's
target at all; a wheel event over a tool's visual area now passes straight through to whatever is
underneath (OpenSeadragon's own canvas), with no suppression code needed.

**Why this is the right default for a *second* glass tool with a non-rectangular shape**: it
removes the open "does a CSS clip constrain hit-testing" question rather than extending it to a
new shape, and it is what makes "the wheel over a tool must zoom the chart, never swallowed" hold
structurally rather than by convention. A future compass rose (a disc) or harppi should hit-test
itself the same way (rotate the point into its own local frame, test against its own shape) rather
than reaching for `border-radius`/`clip-path` and hoping the browser's hit-test matches the paint.

See `plans/rc3-chart-measuring/implementation.md`'s "Second pass: U18/U19" section for the full
account, and
`.claude/agent-memory/implementer/reference_openseadragon_sibling_dom_overlay_isolation.md` for
the sibling-DOM-subtree isolation finding this builds on (still true: a tool's element must stay a
sibling of `#viewer`, never a descendant, regardless of `pointer-events`).
