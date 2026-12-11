## Security Deep Analysis: rc3-chart-measuring

Batch: all RC-3 stages built on `feature/rc3-chart-measuring` (ruler tool, chart-anchored tool
manager, tools-config.json, layers, touchpad pan heuristic, multitouch fix), commit range
`868db5a3..452917fe`. Context: a hobby DCS World video game add-on; `raster-chart-viewer` is a
single-user, LAN-only web page served by a stdlib Python HTTP server, viewed over a chart image —
nothing here touches real-world systems. Threat model per root `CLAUDE.md`: (1) malicious
dependency code, (2) an infected LAN host port-scanning. A LAN peer sending a well-formed request
is not a threat under this project's standing rule.

### Dependency Status

No dependency change. No new package in `raster-chart-viewer/pyproject.toml`, no `package.json`
in this subproject (vanilla JS, `node --test` for unit tests only, no bundler/npm runtime deps).

### Server-side change

`raster-chart-viewer/src/raster_chart_viewer/server.py` is byte-for-byte unchanged on this branch
(confirmed via `git diff main...452917fe -- raster-chart-viewer/src/`: no output). It now also
serves `static/tools-config.json`, but through the pre-existing generic static-file path
(`_serve_static`), which already: (a) resolves the request path under `resolved_static_dir` and
rejects anything that escapes it via `relative_to`, returning `403`; (b) already had `.json` in
`_STATIC_CONTENT_TYPES` before this branch. Serving one more static file of an already-supported
extension through an unmodified, already-contained handler adds no new attack surface.

### Code Findings — client-side (the entire feature)

All new code is browser JavaScript (`chart-tools.js`, `ruler.js`, `drawing.js` changes,
`wheel-pan.js`) plus `index.html` wiring and the static `tools-config.json`. Reviewed against the
checklist this role wrote after RC-2
(`.claude/agent-memory/security/reference_client_side_canvas_storage_review_checklist.md`), now
updated with this feature's findings, plus the two untrusted-input sources the task named:
sessionStorage round-trip and the user-edited `tools-config.json`.

| File:Line | Pattern | Assessment | Action Required |
|---|---|---|---|
| `chart-tools.js` `parseTools` (~L166-204) | `JSON.parse` of sessionStorage value, built back into tool instances | Builds a fresh object field-by-field (`{x: entry.center.x, ...}`); every numeric field (`center.x/y`, `angleDeg`, `lengthPx`) passed through `isFiniteNumber` before use; unknown `kind` or malformed entry silently dropped, never throws. No spread/`Object.assign` merge anywhere — the actual prototype-pollution precondition is absent. | None |
| `ruler.js` `rulerSpecFromConfig` (~L159-186) | Parses `tools-config.json` (a file the user hand-edits) into ruler geometry | Every field (`length_km`, `major_tick_km`, `minor_tick_km`) is finite-checked, then bounded against named constants (`RULER_MAX_LENGTH_KM=2000`, `RULER_MIN_TICK_KM=0.05`, `RULER_MAX_TICKS=4000`) before being used anywhere; an invalid config falls back to `DEFAULT_RULER_SPEC` and only ever logs via `console.warn`. The config's `name` field (e.g. `"10 km"`) is read by nothing — no rendering path exists for it at all. | None |
| `ruler.js` `buildTickList` (~L110-139) | Loop bound by a config-derived tick count | Independently re-checks `count > RULER_MAX_TICKS` before building the array — defense in depth even if `rulerSpecFromConfig`'s own bound were ever bypassed by a future caller. Caps the only loop in this feature whose iteration count is config/storage-derived. | None |
| `index.html` `renderLayers` (~L233-261), `populateTiers`, terrain `<option>` building | Values from `drawingController.getLayers()` (sessionStorage-derived `layer.name`) and from the server's `/terrains`, `/terrains/<t>/tiers` JSON written into the DOM | Every one of these assigns via `textContent` or element properties (`.value`, `.dataset.tier`), never `innerHTML`/`insertAdjacentHTML` with a built string. The three `innerHTML` writes in this diff (`rowsEl.innerHTML = ""`, `tierButtons.innerHTML = ""`, `terrainSelect.innerHTML = ""`) are all clear-to-empty-string, confirmed by reading the exact assignment, not just grepping the property name. | None |
| `drawing.js` `parseStore` (~L267-301) | Parses sessionStorage into the new layer-list shape; migrates a pre-U24 bare-array value | Same posture as `parseTools`: builds `{id, name, visible, strokes}` field-by-field from the parsed value, with `typeof`/non-empty-string checks on `id`/`name` and `parseStrokeList` (unchanged finite-point logic from RC-2) on `strokes`. A value with zero valid layers falls back to a fresh `createStore()`, never an empty-layer state that downstream code would have to special-case. | None |
| `wheel-pan.js` (whole file) | Classifies native `WheelEvent` fields (`deltaX/Y`, `deltaMode`, `ctrlKey`, `wheelDeltaY`) to decide pan-vs-zoom | These are browser-assigned event fields from the user's own local input device, not data that crosses the LAN or comes from storage/a file — outside this role's three checks by the same reasoning the earlier RC-2 multitouch memory gives for `pointerId`/`isPrimary`. `isFiniteNumber` guards are present anyway (defensive, not required). | None |
| server static-file path (`_serve_static`, unchanged) | New file served (`tools-config.json`) through existing path-containment + extension-type logic | No new route, no new regex, no new `int()`/path-building from request data. Pre-existing containment check (`relative_to`) and pre-existing `.json` content-type entry both already covered this before the file existed. | None |

### What was checked and found not applicable

- **Resource exhaustion from crafted stored/config data**: the one loop whose bound is
  config/storage-derived (`buildTickList`) is capped twice (`RULER_MAX_TICKS`, checked at both
  config-parse and tick-build time). Unbounded tool-instance count (repeatedly clicking "Ruler")
  and unbounded stroke/layer count are self-inflicted client-only state, not reachable by a LAN
  peer or a malicious file this project's threat model names — consistent with the RC-2 memory's
  same conclusion for stroke/point counts.
  — **informational, not a threat-model finding**, noted per that same memory's own convention
  rather than silently skipped.
- **Prototype pollution**: no code path in this diff spreads or merges a freshly-parsed object
  (`JSON.parse` result) into another object via `Object.assign`/`{...a, ...b}`/a recursive merge
  helper. `JSON.parse` alone does not create a live prototype link.
- **The server is unchanged**, so the previously-recorded LAN-boundary findings on this subproject
  (`reference_int_digit_length_at_lan_http_path_boundary.md`, the `/tile` route's `int()` on a
  regex-captured digit string) are pre-existing and out of scope for this feature — noted, not
  re-litigated or re-filed here.

### Passed to Reviewer

Two gesture-interaction edge cases already recorded in the Reviewer's own agent memory
(`project_rc3_glass_tool_vs_drawing_multitouch_gap.md`, `project_rc3_nonprimary_button_guard_scoping_mismatch.md`)
and in `review-3.md` — a second finger landing on a tool while a stroke is active elsewhere, and a
pen barrel-button press being scoped differently between `drawing.js` and `chart-tools.js`. Both
are input-handling correctness/UX questions over local pointer/gesture state, not network-facing
or code-execution issues, so no verdict from this role; already flagged optional by Reviewer.

### Verdict

APPROVED

### Required Fixes

None.

### Findings filed

No finding in this report crossed the bar for a backlog item — every row above resolved to "no
action required" or "informational, not a threat-model finding" (explicitly marked, not silently
dropped). Nothing filed to any `ROADMAP/` backlog as a result of this pass.
