---
name: client-side-canvas-storage-review-checklist
description: Checklist for reviewing a browser-side (no server round-trip) drawing/canvas feature that reads sessionStorage/localStorage -- what actually matters vs. what doesn't, learned on RC-2 (raster-chart-viewer freehand drawing)
metadata:
  type: reference
---

RC-2 (`raster-chart-viewer`, freehand marker drawing over an OpenSeadragon canvas, strokes kept in
`sessionStorage`, no server round-trip at all) was the first pure-client-side-storage feature this
project's security role reviewed. Three checks turned out to matter, and one worry turned out not
to apply. Useful for any future `raster-chart-viewer` client feature (`[[RC-3]]` measuring,
`[[RC-B2]]`/`[[RC-B3]]`) or any other browser-side storage/canvas code in this repo.

**What to check, in order of actually finding something:**

1. **Does every value from parsed storage reach a canvas style property
   (`ctx.strokeStyle`/`fillStyle`) or a DOM attribute through an allow-list, at *every* creation
   path — not just the common one?** RC-2 had two paths that add a stroke to the store
   (`beginStroke` for a live pointer, `parseStrokes` for a sessionStorage reload) and both
   independently ran the same `isAllowedColor` check before the stroke became visible/storable.
   Check both, don't assume the second mirrors the first just because the code looks parallel.
2. **Is every `innerHTML`/`outerHTML`/`insertAdjacentHTML` write a clear-to-empty-string, or does
   it ever carry a value built from storage/network data?** `grep` the exact assignment, not just
   the property name — `x.innerHTML = ""` and `x.innerHTML = someValue + "..."` grep-match
   identically on the property name alone.
3. **Does any code path spread or `Object.assign`-merge a freshly `JSON.parse`d object into an
   existing object or into a fresh object via rest/spread?** That's the actual prototype-pollution
   precondition — `JSON.parse` alone does **not** create a live prototype link even for a
   `"__proto__"` key (it is an ordinary own data property via `defineProperty`); the hazard only
   exists once that parsed object gets merged with `Object.assign`/`{...a, ...b}`/a recursive merge
   helper. If the code builds a *fresh* plain object field-by-field (as RC-2's `parseStrokes` does:
   `{color: stroke.color, points: points}`), there's no pollution path regardless of what the JSON
   contains.

**What turned out not to matter here, and probably won't on a similar feature:** unbounded
stroke/point counts, sessionStorage quota exhaustion — this project's threat model is (1) malicious
dependency code and (2) an infected LAN host scanning ports (root `CLAUDE.md`, user direction
2026-10-21). Client-only state that never crosses the LAN and is never read back by the server
(sessionStorage here; nothing like it existed in this codebase before RC-2) doesn't fit either
attacker. Don't spend review time modeling "what if the user's own browser data is huge" on a
single-user hobby tool unless the task brief names it explicitly (it did here, for RC-2 — still
worth a one-line "informational, not a threat-model finding" note rather than silently skipping it).

**A native `PointerEvent`-based gesture fix (`fix/rc2-multitouch-dot`, `drawing.js`
`onTouchPointerDown`/`onTouchPointerUp`/`cancelStroke`, 2026-12-08) added no new review category.**
`pointerId`/`isPrimary`/`pointerType` are browser-assigned values read by a capture-phase listener
on the page's own element — not data that crosses the LAN or comes from storage/network, so they
don't get the three checks above at all; the only thing worth confirming is that per-gesture state
(a `touchIds` dict keyed by `pointerId`) is reset on every new primary press, so it can't grow
across gestures. If a future `raster-chart-viewer` feature adds more native pointer/gesture
wiring, that one check (state resets per gesture, not just appended to) is the whole of it.

**One thing that is genuinely different between client-side `JSON.parse` and the Python-side
boundary this project has been bitten by before** (`project_nan_infinity_int_conversion_at_lan_boundary.md`,
`BL-B104`): JSON's text grammar has no `NaN`/`Infinity` literal, so `JSON.parse` on untrusted text
cannot itself hand back a non-finite number the way Python's `json.loads` can. The non-finite-number
guard in `drawing.js` (`isFiniteNumber`/`isFinitePoint`) earns its keep from OpenSeadragon viewport
edge cases and defensive-in-depth, not from `JSON.parse` permissiveness — don't assume the Python
finding's exact mechanism transfers to a JS client parser; check what the parser you're actually
looking at can produce.

**RC-3 (ruler/measuring, `feature/rc3-chart-measuring`, reviewed 2026-12-09) held the checklist
clean, plus one new source worth naming explicitly: a user-edited static JSON config file
(`static/tools-config.json`), fetched client-side and never round-tripped to the server.**
`chart-tools.js`'s `parseTools` (sessionStorage) and `ruler.js`'s `rulerSpecFromConfig`
(tools-config.json) both build fresh objects field-by-field with finite-number checks on every
numeric field — no spread/merge, same as RC-2. Nothing from either source ever reaches
`innerHTML`; every rendered value (`layer.name`, a tick's km label) goes through `textContent` or
`ctx.fillText`, and the config's own `name` field (e.g. `"10 km"`) is parsed but never read by
`rulerSpecFromConfig` at all — it has no rendering path, so it couldn't inject anything even if it
tried. The one thing that *is* new and worth the pattern: `ruler.js` bounds every config-derived
quantity against named sane-value constants before it can reach a loop or canvas draw call
(`RULER_MAX_LENGTH_KM`, `RULER_MIN_TICK_KM`, `RULER_MAX_TICKS`) — checked once at config-parse
time (`rulerSpecFromConfig`) and again independently at tick-build time (`buildTickList`'s own
`count > RULER_MAX_TICKS` check), so a malformed or absurd `tools-config.json` (e.g.
`minor_tick_km: 0.0000001`) degrades to the built-in default rather than spinning a loop building
millions of ticks. Same category as the threat model's "sane values" rule, just applied to a
static-file config boundary rather than a wire boundary — worth checking for on any future feature
that adds a user-edited config file read by client JS.

**RC-3's marker-snap-to-ruler-edge stage (`feature/rc3-ruler-snap`, 4991226d, reviewed 2026-12-09)
introduced a new *cross-module in-page* interface (`chart-tools.js`'s `findNearestSnapEdge` called
from `drawing.js`, and `drawing.js`'s `isMarkerActive()` called from `chart-tools.js`, wired
through `index.html`'s forward-declared `var drawingController`) and held the checklist clean —
worth recording as a pattern, since it's the first feature in this subproject where two browser
modules call into each other's closures rather than each reading only its own storage/config/DOM
input.** Nothing here crosses the LAN or touches storage differently from before: both sides pass
plain `{x, y}`/`[x, y]` numbers and `{edge, snapDistancePx, leaveDistancePx}` objects built
field-by-field from the *same* already-checked geometry (ruler center/length/angle, themselves
checked at their own creation site), never a spread/merge of anything freshly parsed. Every new
function on the hot path (`projectPointOnSegment`, `distanceToEdge`/`distanceBetweenPoints`,
`pickNearestEdge`, `advanceSnap`, `setSnappedEndpoint`) returns `null`/`{snapped: false}` on
non-finite or degenerate input (zero-length segment, `lenSq < 1e-9`) rather than letting a NaN
propagate — the project's "sane values, always" rule (root `CLAUDE.md`), applied correctly to a
client-side geometry/state-machine, not just to a wire boundary or a config file. The one loop this
stage adds (`pickNearestEdge`'s `candidates.forEach`) is bounded by the number of live tool
instances, which is local, user-created, UI-gated state (RC-2/RC-3's existing "unbounded
instance/stroke count is self-inflicted client-only state, not a threat-model fit" reasoning,
restated above, applies unchanged). **Pattern for the next feature that adds a second
cross-module call**: check that every value crossing the new interface is already
sane-values-checked at its origin (not re-trusted blindly on the other side) and that the new
function's own non-finite/degenerate-input return path is `null`/a safe default, not a silent NaN
— that was true here by construction (`sane values` doc-commented at nearly every new function),
so this stage cost no new finding, only confirmation.
