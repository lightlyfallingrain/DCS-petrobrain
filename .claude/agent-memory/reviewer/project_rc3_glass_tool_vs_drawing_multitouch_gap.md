---
name: project_rc3_glass_tool_vs_drawing_multitouch_gap
description: RC-3 ruler review -- a second finger landing on an out tool while a draw stroke is active elsewhere bypasses drawing.js's RC-2 multitouch-cancel listener, because the chart-tools manager's capture-phase listener on #chart-area consumes that pointerdown before it reaches #viewer. Not a stated-decision violation (unspecified scenario); flagged optional, worth a deliberate live-acceptance try. STILL LIVE after the glass->chart-anchored rewrite (review-3.md, third pass) -- the module was renamed glass-tools.js -> chart-tools.js but the gap's structural cause is unchanged.
metadata:
  type: project
---

**2026-12-08 update (third-pass review, `review-3.md`):** `glass-tools.js` was renamed
`chart-tools.js` and fully rewritten for chart-anchored (not screen-anchored) tools as part of the
same branch, after the user abandoned the "glass" metaphor. The gap described below is **still
live, unchanged in shape**, in the new module: `chart-tools.js`'s capture-phase listeners still
bind to `#chart-area` (one level above `#viewer`), so the same sequence (first finger drawing on
the open chart, second finger landing on an out tool) still lets the tool's manager consume the
second pointerdown before `drawing.js`'s own `#viewer`-bound second-touch-cancel listener ever
sees it. Still not a violation of any stated decision (U18 covers a second finger landing while a
tool is *already held*, not this case) -- carried forward as still worth a deliberate live-
acceptance try, same wording as before. Read everything below with s/glass-tools.js/chart-tools.js/
and s/the ruler/an out tool/ -- the original text is left as written at the time for the history,
not because the file names are still current.


RC-3 stage 1 (the ruler, `feature/rc3-chart-measuring`) layers a new sibling-DOM glass-tools
manager (`static/glass-tools.js`) alongside RC-2's `drawing.js`, both ultimately living under a
shared `#chart-area` wrapper. `drawing.js`'s own multitouch-cancel fix
(`fix/rc2-multitouch-dot`) binds capture-phase pointer listeners on `#viewer` to cancel any
in-progress stroke the instant a second touch lands **anywhere** — this is what stops a pinch
gesture from leaving a spurious dot.

**The gap:** `glass-tools.js` binds its own capture-phase listeners one level higher, on
`#chart-area` (the common ancestor of both `#viewer` and every tool's sibling element), so it sees
every pointerdown before `#viewer`'s own listener does. If a draw stroke is active (first finger
on the open chart) and a second finger then lands specifically on the *out* ruler (not on
`#viewer`), `glass-tools.js`'s handler matches the ruler via `findTool`, calls
`preventDefault()`/`stopPropagation()`, and starts a new ruler "move" gesture — and because
`stopPropagation()` during capture phase halts the event's path to every descendant, `drawing.js`'s
listener on `#viewer` never sees that pointerdown at all. The first finger's stroke keeps
extending, uncancelled, while the ruler simultaneously starts moving from the second finger.

**Why this isn't a required fix:** the plan's U17 (`plans/rc3-chart-measuring/plan.md`) only
specifies behaviour for a second finger landing anywhere *while the tool itself is already held*
(the twist case) — it says nothing about a finger drawing elsewhere while another independently
grabs a tool. The primary RC-2 invariant this fix protects — "two fingers both on the open
chart draws nothing" — is unaffected: traced through `onPointerDownCapture` and confirmed neither
pointer resolves to a tool in that case, so the event reaches `drawing.js`'s own cancel listener
exactly as before. This is a new, narrower scenario only possible now that a glass tool exists at
all, genuinely unspecified by any decision on file.

**How to apply:** when a future stage adds a second glass tool (harppi, compass rose) or revisits
RC-2/RC-3 interaction, check whether this combination (draw stroke active + a second finger
landing on *any* glass tool) should also cancel the stroke, matching the spirit of RC-2's
original fix. The straightforward fix, if wanted, is to have `drawing.js`'s own
second-touch-cancel path also listen at `#chart-area` (or have `glass-tools.js`'s manager expose
a "a tool just grabbed a second pointer" hook `drawing.js` can subscribe to) rather than relying on
`#viewer`-local capture order. Not raised as a required fix on RC-3 stage 1 because no accepted
decision covers it either way — flagged instead for the user's live acceptance pass ("draw with
one finger, touch the ruler with the other mid-stroke") and for whoever next touches this
boundary.
