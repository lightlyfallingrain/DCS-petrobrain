## Security Deep Analysis: rc3-chart-measuring — marker-snap-to-ruler-edge stage

Batch: the single stage built on `feature/rc3-ruler-snap` (marker-snap-to-ruler-edge, snap-spec.md),
commit range `main (5e51e89d)..4991226d`. Context: a hobby DCS World video game add-on;
`raster-chart-viewer` is a single-user, LAN-only web page (OpenSeadragon 4.1.1) served by a stdlib
Python HTTP server, viewed over a chart image — nothing here touches real-world systems. Threat
model per root `CLAUDE.md`: (1) malicious dependency code, (2) an infected LAN host port-scanning.
A LAN peer sending a well-formed request is not a threat under this project's standing rule.

### Dependency Status

No dependency change. No new package in `raster-chart-viewer/pyproject.toml`, no `package.json`
dependency addition (vanilla JS, `node --test` for unit tests only).

### Server-side change

None. `git diff main...4991226d -- raster-chart-viewer/src/` is empty — confirmed directly, not
inferred. All changed files are browser JS (`chart-tools.js`, `drawing.js`, `ruler.js`),
`index.html` wiring, two new test files, `CLAUDE.md` docs, and `plans/rc3-chart-measuring/
implementation.md`. No new listener, route, or static-file type.

### Code Findings — client-side (the entire stage)

Reviewed against this role's own checklist
(`.claude/agent-memory/security/reference_client_side_canvas_storage_review_checklist.md`), which
already covers this subproject's three load-bearing checks (storage value → canvas style/DOM
through an allow-list; `innerHTML` writes; `JSON.parse` + spread/merge for prototype pollution) and
the project's "sane values, always" rule for non-finite numbers.

| File:Line | Pattern | Assessment | Action Required |
|---|---|---|---|
| `drawing.js` `projectPointOnSegment`/`distanceBetweenPoints`/`advanceSnap`/`setSnappedEndpoint` (~L172-263) | New stroke-snap geometry/state machine, fed by the current pointer position and the candidate edge from `chart-tools.js` | Every function checks `isFinitePoint`/`isFiniteNumber` on its inputs and the zero-length-segment case (`lenSq < 1e-9`) before any division, returning `null`/`{snapped: false}` rather than propagating NaN. The point written into the stroke (`setSnappedEndpoint`) is always one that already passed `isFinitePoint` one call up. No code path can push a non-finite value into `stroke.points`, which is what eventually reaches `sessionStorage` via the pre-existing `saveStrokes`/`serializeStore`. | None |
| `chart-tools.js` `projectPointOnSegment`/`distanceToEdge`/`pickNearestEdge` (~L96-166) | Cross-instance "nearest edge wins" lookup, iterating every enabled tool instance's own `snapEdge()` | Same finite/degenerate-input guards as the `drawing.js` sibling (duplicated rather than shared, per this project's existing per-module pure-core convention — not a divergence risk since both copies are reviewed here). The loop (`candidates.forEach`) is bounded by the number of live tool instances, which is local, user-created UI state (clicking "Ruler" repeatedly) — not LAN- or file-reachable, consistent with the RC-2/RC-3 "unbounded local instance count is not this project's threat model" conclusion already on record. | None |
| `ruler.js` `snapDistancesForWidth`, `snapEdge()` (~L221-233, ~L419-432) | New per-instance accessor exposing the ticked edge and snap/leave distances | `snapDistancesForWidth` rejects non-finite/non-positive width before computing; `snapEdge()` returns `null` whenever `engravedEdgeLine`/`snapDistancesForWidth` do (both pre-existing or newly-added sane-value checks). Nothing here changes how `RULER_WIDTH_CHART_PX` itself is derived — it's the same constant the already-reviewed tick-list/handle code uses. | None |
| `index.html` forward-declared `var drawingController` / mutual closures (~L163-200) | `chartTools.isMarkerActive` closes over `drawingController` before it's assigned; `drawingController.findNearestSnapEdge` is passed `chartTools.findNearestSnapEdge` after `chartTools` exists | Ordinary JS hoisting/closure pattern — both halves of the mutual reference resolve by the time either is called from a real pointer event, since the script runs synchronously to completion first. No eval/`Function`, no data crossing a trust boundary — both sides are same-origin, same-page in-memory function references, not parsed strings. | None |
| `chart-tools.js` `onPointerDownCapture` body-vs-marker priority check (~L462-478) | New branch deciding whether a body press is consumed by the tool manager or left for `drawing.js` | Reads only local, already-validated state: `hit.zone.zone`, `options.isMarkerActive()` (a boolean from `drawing.js`'s own local UI state), and `findNearestSnapEdge(chartPoint)`'s own result (already null-checked above). No new DOM write, no new network/file read. This is a UX/gesture-arbitration decision, not a security boundary. | None |

### Non-finite handling — the recurring project-wide category, checked explicitly here

Root `CLAUDE.md`'s "sane values, always" rule and this project's long-running "unguarded
non-finite float at a boundary" finding category (nine prior instances across `body-layer`,
summarized in `.claude/agent-memory/security/project_recurring_unguarded_nonfinite_float_before_conversion.md`)
both bear directly on this stage, since it adds a new geometry/state-machine pipeline carrying
numeric values from pointer input through to stored stroke points. Checked explicitly:

- Every new function's first check is a finiteness/degeneracy guard (`isFiniteNumber`,
  `isFinitePoint`, `lenSq < 1e-9`), and every failure path returns `null`/a safe default rather
  than letting a NaN or Infinity continue downstream — the pattern the recurring finding asks for,
  present here from the first commit rather than retrofitted.
- The one place a non-finite value could originate — `imagePoint`/`e.position` from OpenSeadragon's
  own viewport math — is the same source `isFinitePoint(point)` already guarded against before this
  stage (RC-2); this stage's new code sits downstream of that existing guard and adds its own
  guards again at each new function, so the non-finite case is caught at least twice before it
  could reach `stroke.points`.
- No wire/LAN boundary is touched by this stage at all (confirmed above: server unchanged), so the
  specific nine-instance recurring category (which is about a *boundary* this codebase did not
  fully construct) does not strictly apply here — noted as a deliberate "checked and not
  applicable" rather than skipped, per this role's own closing-step discipline.

### What was checked and found not applicable

- **Prototype pollution**: no `Object.assign`/spread/merge of a freshly-parsed value anywhere in
  this diff. The `candidate`/`edge` objects passed between `ruler.js` → `chart-tools.js` →
  `drawing.js` are built field-by-field at each hop, never merged.
- **`innerHTML`/DOM-write injection**: no new `innerHTML`/`outerHTML`/`insertAdjacentHTML` call in
  this diff at all (`git diff main...4991226d | grep -nE 'innerHTML|eval\(|new Function'` — no
  hits).
- **Resource exhaustion**: the only new loop (`pickNearestEdge`'s instance scan) is bounded by
  local, user-created tool-instance count, not LAN- or file-reachable — same reasoning as the
  RC-2/RC-3 prior passes, not re-argued differently here.
- **Server/LAN surface**: unchanged; the subproject's one pre-existing LAN-boundary finding
  (`reference_int_digit_length_at_lan_http_path_boundary.md`, the `/tile` route) is untouched by
  this stage and not re-litigated here.

### Passed to Reviewer

None new from this stage. The two gesture-interaction edge cases already carried forward from the
prior RC-3 batch (a second finger landing on a tool while a stroke is active elsewhere; a pen
barrel-button press scoped differently between `drawing.js` and `chart-tools.js`) are unchanged by
this diff and already recorded in Reviewer's own memory and `review-3.md` — not restated here as a
new finding.

### Verdict

APPROVED

### Required Fixes

None.

### Findings filed

No finding in this report crossed the bar for a backlog item — every row resolved to "no action
required" or an explicit "checked and not applicable." Nothing filed to any `ROADMAP/` backlog as a
result of this pass. The memory update
(`.claude/agent-memory/security/reference_client_side_canvas_storage_review_checklist.md`) records
the new cross-module-closure pattern for the next feature that adds one, per this role's own
"rate a fallback"/pattern-recording practice — not a backlog item, since nothing here needs
scheduled work.
