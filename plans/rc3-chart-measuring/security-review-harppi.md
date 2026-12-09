## Security Deep Analysis: rc3-chart-measuring — harppi (drawing-compass) stage

Batch: all commits on `feature/rc3-harppi` (the harppi drawing-compass tool, its `tools-config.json`
block-comment support, ruler/harppi Shift-drag rotation, and Cmd/Ctrl-Z undo), commit range
`bba6596e..1ed3f9e1`. Context: a hobby DCS World video game add-on; `raster-chart-viewer` is a
single-user, LAN-only web page served by a stdlib Python HTTP server, viewed over a chart image —
nothing here touches real-world systems. Threat model per root `CLAUDE.md`: (1) malicious
dependency code, (2) an infected LAN host port-scanning. A LAN peer sending a well-formed request
is not a threat under this project's standing rule.

### Dependency Status

No dependency change. `git diff bba6596e...1ed3f9e1 -- raster-chart-viewer/pyproject.toml
raster-chart-viewer/package.json raster-chart-viewer/src` is empty — confirmed directly. No new
package anywhere in this subproject.

### Server-side change

None. `git diff bba6596e...1ed3f9e1 -- raster-chart-viewer/src/` is empty — confirmed directly, not
inferred. Every changed/added file is browser JS (`chart-tools.js`, `drawing.js`, `ruler.js`,
the new `config-comments.js` and `harppi.js`), `index.html` wiring, the static `tools-config.json`
content and its own doc comment, test files, and docs. No new route, listener, or static-file type
— `tools-config.json` was already served through the generic, already-contained static-file path
before this feature (established in `security-review.md`), and that path is unchanged here.

### New/changed surfaces reviewed

Checked against this role's own checklist
(`.claude/agent-memory/security/reference_client_side_canvas_storage_review_checklist.md`), plus
the task's four named surfaces.

| File:Line | Pattern | Assessment | Action Required |
|---|---|---|---|
| `config-comments.js` `stripJsonComments` (L11-58) | New hand-written comment stripper run on `tools-config.json`'s text before `JSON.parse` | Character-by-character scan using `indexOf`/manual indices, no regex backtracking anywhere in the hot loop (the one `.replace(/[^\n]/g, " ")` runs once over an already-bounded, already-located block-comment slice, not over the whole input) — no ReDoS shape. Never calls `eval`/`new Function`/`Function` — output still goes through plain `JSON.parse`, so a crafted comment can at most produce a JSON-parse error, not executable code. String-literal tracking (`inString`) correctly keeps `//`/`/* */` markers inside quotes untouched, verified by its own test (`config-comments.test.mjs` "comment markers inside strings are kept"). An unterminated block comment throws rather than silently truncating (tested). | None |
| `config-comments.js` → `index.html` fetch chain (L243-260) | `fetch("tools-config.json")` → `.text()` → `parseCommentedJson` → `rulerController.setConfig`/`harppiController.setConfig` | Same-origin GET of a static file the server already served before this feature (established prior review); not attacker-reachable from the LAN in a way this project's threat model counts (a LAN peer cannot write this file — no endpoint exists to modify it, confirmed no server change above). Any failure (bad fetch, bad JSON, unterminated comment) is caught and logged via `console.warn`, leaving both tools at their built-in defaults — matches the file's own documented "falls back for BOTH tools" behaviour. | None |
| `harppi.js` `harppiSpecFromConfig` (L505-567) | Parses `tools-config.json`'s new `harppis[0]` entry into drawing geometry | Mirrors `ruler.js`'s already-reviewed `rulerSpecFromConfig` posture exactly: every numeric field (`max_spread_km`, `spread_step_km`/`minor_tick_km`, `major_tick_km`, `label_size_km`, `arm_length_km`, `bow_radius_km`) is `isFiniteNumber`-checked, then range-bounded against named constants (`HARPPI_MAX_SPREAD_KM_CAP`, `HARPPI_MIN_STEP_KM`, `HARPPI_MAX_TICKS`, `HARPPI_LABEL_SIZE_MIN_KM/MAX_KM`, `HARPPI_MIN_ARM_SPREAD_RATIO`) before any value can reach a loop bound or canvas draw call; any violation falls back to `DEFAULT_HARPPI_SPEC` with a logged reason, never throws into the fetch chain. The `name` field is documented as "Not shown anywhere yet" and confirmed by grep (`fillText`/`textContent`) to have no rendering path at all, same as the ruler's. | None |
| `harppi.js` `quadrantTickList` (L459-492) | Loop bound (`count`) derived from config's `max_spread_km`/`minor_tick_km` | Independently re-checks `count > HARPPI_MAX_TICKS` before building the tick array, in addition to `harppiSpecFromConfig`'s own `maxSpreadKm / minorTickKm > HARPPI_MAX_TICKS` check at config-parse time — the same two-layer defense-in-depth pattern `ruler.js`'s `buildTickList` already had (prior review). | None |
| `chart-tools.js` `parseTools` (L264-302), new `lengthPx` reuse for harppi "spread" | sessionStorage round-trip now also carries the harppi's spread (`lengthPx`, reusing the ruler's existing generic field for a different quantity) | Same guard as before this feature: `isFiniteNumber(entry.lengthPx)` or `undefined`, built into a fresh object field-by-field — no spread/`Object.assign` merge of the parsed value anywhere. The harppi factory layers its own check on top: `isFiniteNumber(initial.lengthPx) && initial.lengthPx > 0` before even treating it as a candidate spread (L675), and every subsequent read of `tool.lengthPx` goes through `core.clampSpreadPx(tool.lengthPx, spec.maxSpreadKm)` (L680, 683, 700, 750, 778, 808) — so a crafted sessionStorage value (e.g. a huge-but-finite `lengthPx`) is clamped to the live config's `maxSpreadKm` at every single use, not just at restore time, and a late-arriving/changed `tools-config.json` re-clamps existing instances automatically (matches the module's own documented intent). `clampSpreadPx` itself (L402-408) rejects non-finite/non-positive input before the clamp. | None |
| `harppi.js` geometry core (`toLocalFrame`, `markerPoint`, `hingePoint`, `apexHalfAngleRad`, `hingeHeightPx`, `hingeDragSpreadPx`, `swingAngleDeg`, etc., L160-408) | New trigonometry fed by pointer position, config-derived arm length, and the stored spread | Every one of these functions leads with `isFiniteNumber`/null-object checks on all its inputs and returns `null` (or a zero/clamped default) on degenerate input (`lenSq`/distance `< 1e-6`, `armLengthPx <= 0`) before any division or `Math.asin`/`Math.sqrt` of a possibly-negative value — `apexHalfAngleRad`/`hingeHeightPx` explicitly clamp their ratio/inner value into `[-1, 1]`/`[0, ∞)` before the trig call, which is exactly the "sane values, always" discipline root `CLAUDE.md` asks for, applied correctly at a client-side geometry boundary. No path here can hand a NaN/Infinity forward into `stroke.points` (which reaches sessionStorage) or into a canvas draw call. | None |
| `ruler.js` `rotateAboutScaleCorner`/`shiftRotateStart`/`shiftRotate` (L360-431), `harppi.js` Shift+drag equivalent | New Shift-drag rotation geometry (U30/U31/H15/H16), fed by pointer position and live modifier state (`e.shiftKey`) read every move | Same posture as the rest of this feature's geometry: finite/degenerate-distance checks (`dist < 1e-6`) before every `Math.atan2`/division, returning `null` to keep the previous pose rather than propagating a NaN. `e.shiftKey`/`e.metaKey`/`e.ctrlKey` are native, browser-assigned `PointerEvent`/`KeyboardEvent` fields from the user's own local input device — not LAN- or storage-derived, so outside this role's three storage/DOM/prototype checks by the same reasoning already on record for `wheel-pan.js`'s event fields (prior review). | None |
| `chart-tools.js` `onPointerDownCapture`/`onPointerMoveCapture`/`onPointerUpCapture` generalisation (handle/`handleDragStart`/`handleDragEnd`, L223-580) | Generalises the rotate gesture from "two named ends" to "any zone a tool defines", and adds lifecycle hooks a tool can use to open/close a side effect (harppi's external stroke) | Purely an internal dispatch refactor over already-locally-validated state (`hit.zone`, `e.shiftKey`, pointer position already chart-point-projected). No new DOM write, no new network/file read, no new storage format beyond the already-covered `lengthPx` reuse above. A second pointer landing mid-"handle" gesture now calls `handleDragEnd` before abandoning it (U18 extended) — closes harppi's external stroke rather than leaving it open, which is a correctness fix (an abandoned-but-still-open external stroke would otherwise keep accepting `extendExternalStroke` calls indefinitely from a now-irrelevant gesture state) rather than an attacker-reachable condition, since nothing about it is reachable from outside the local page's own pointer events. | None |
| `drawing.js` `beginExternalStroke`/`extendExternalStroke`/`endExternalStroke` (L938-978) | New narrow interface harppi.js's marker-end drag uses to open/extend/close a stroke, instead of drawing.js's own pointer handlers | Each guards `state.enabled`/`state.mode !== "hand"`/`isFinitePoint(point)` before doing anything — "never start or extend a stroke with no colour to draw it in" per its own comment, same sane-values discipline as every other entry point into the stroke store. Feeds the same `beginStroke`/`appendPoint` pure core and the same `saveStrokes()` (sessionStorage write) that a pointer-driven stroke already uses and that the prior RC-2/RC-3 reviews already covered (`isAllowedColor`, finite-point checks on every path that writes a stroke) — no new write path, just a new caller of the existing one, and the new caller is itself finite-checked. | None |
| `drawing.js` `onKeyDown` Cmd/Ctrl-Z handler (L645-663) | New keyboard shortcut calling the same `undoLastStroke()` the existing Undo button already called | Reads only native `KeyboardEvent` fields (`e.key`, `e.metaKey`/`e.ctrlKey`/`e.shiftKey`/`e.altKey`) from the user's own local keyboard, gated by the existing `isTypingTarget` guard (unchanged) so it doesn't fire while an input/textarea has focus. No new code path into storage or the DOM beyond what the pre-existing Undo button already exercised — this is a second entry point to an already-reviewed action, not a new one. | None |
| `harppi.js` `tickLabelKm` → `ctx.fillText` (L889), `ruler.js` equivalent (L596, unchanged call site) | Canvas text drawing of the bow/ruler scale numbers | The string passed is always `tickLabelKm`'s own output — a number rounded to the millimetre and `String()`-coerced, never a config/storage string (the config's own `name` field, the only free-text field either config object has, is never read into any rendering path, confirmed by grep across both modules). `fillText` draws canvas pixels; it has no HTML-interpretation step even if it were handed an arbitrary string, so this is not an injection vector regardless. | None |

### What was checked and found not applicable

- **Prototype pollution**: no `Object.assign`/spread/merge of a freshly-`JSON.parse`d value
  anywhere in this diff, in `config-comments.js`'s output or in `parseTools`'s per-entry object
  construction — both build fresh objects field-by-field, the same posture as RC-2/RC-3 before this
  stage.
- **Resource exhaustion from the comment stripper**: `stripJsonComments` is a single linear pass
  (`O(n)` in input length) with no nested/backtracking regex; the file it runs on is a local,
  user-edited static file, not something a LAN peer can grow or resubmit. Even a pathological input
  (thousands of comment markers) costs one linear scan, not combinatorial time.
- **Resource exhaustion from config/storage-derived loops**: `quadrantTickList`'s bound is checked
  twice (config-parse time in `harppiSpecFromConfig`, build time in `quadrantTickList` itself),
  matching the ruler's already-reviewed pattern. Unbounded harppi/ruler instance count (clicking
  "Harppi" repeatedly) is local, user-created UI state, not LAN- or file-reachable — same
  conclusion as every prior RC-2/RC-3 pass.
- **Server/LAN surface**: unchanged by this stage; the subproject's one pre-existing LAN-boundary
  finding (`reference_int_digit_length_at_lan_http_path_boundary.md`, the `/tile` route) is
  untouched here and not re-litigated.

### Passed to Reviewer

None new from this stage worth a line — the Shift-latch modifier bug this branch's own final
commit (`1ed3f9e1`) fixed was caught and fixed within this same branch, already recorded in
Reviewer's own agent memory (`feedback_modifier_latched_flag_must_reset_on_release.md`) and
`review-harppi.md`; it is resolved on this branch, not an open item to hand off.

### Verdict

APPROVED

### Required Fixes

None.

### Findings filed

No finding in this report crossed the bar for a backlog item — every row above resolved to "no
action required." Nothing filed to any `ROADMAP/` backlog as a result of this pass.
