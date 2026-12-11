## Security Deep Analysis: rc2-chart-drawing (RC-2 Stage 1, batch: the one stage, built alone)

Batch: RC-2 Stage 1 only (`ca2de19b..e85bc767`). One stage built alone is its own batch per root
`CLAUDE.md`'s cadence rule.

Branch `feature/rc2-chart-drawing`, fast-forwarded into this worktree at tip
`e85bc767100b54e83f673bbac36578c7a266cd78` (HEAD was `56e23d56`, a strict ancestor, tree clean —
`git merge --ff-only` applied cleanly, no conflicts).

Video game add-on context: this reviews a browser drawing layer over DCS World's own RasterCharts
in the raster chart viewer, LAN-only, single-user. Nothing here touches real hardware.

**Threat model** (root `CLAUDE.md`/user direction, 2026-10-21): single-user, LAN-only hobby tool.
Realistic attackers are (1) malicious code in a dependency and (2) an infected LAN machine probing
an open port. An unauthenticated LAN peer issuing a well-formed request is explicitly not a threat
(user direction, 2026-11-28) — this review does not flag the absence of auth on any endpoint.

Scope read in full: `raster-chart-viewer/static/drawing.js` (504 lines, new),
`raster-chart-viewer/static/index.html`'s diff, `raster-chart-viewer/tests/js/drawing.test.mjs`,
`plans/rc2-chart-drawing/plan.md`, `implementation.md`, `review.md`, and the RC-1 baseline
(`plans/raster-chart-viewer/security-review.md`) for the already-assessed server/dependency
posture this feature sits on top of.

### Dependency Status

**No new dependency.** No `package.json`, lock file, or `node_modules` added anywhere under
`raster-chart-viewer/` (checked: `find raster-chart-viewer -iname "package*.json" -o -iname
"*.lock"` — empty). Node's built-in `node --test` runner is used exactly as `node --check` already
was for `index.html`'s inline script (a dev-time check, not a runtime dependency, and not shipped
to the browser). The feature exercises additional public APIs of the already-vendored OpenSeadragon
4.1.1 (`gestureSettingsMouse`, `viewport.imageToViewerElementCoordinates`/
`viewerElementToImageCoordinates`, `addHandler("canvas-press"/"canvas-drag"/"canvas-release")`,
`OpenSeadragon.Point`) — all documented public surface, no `eval`/dynamic-code path anywhere in
how they're called. OpenSeadragon's own dependency/advisory status was already searched and cleared
in the RC-1 baseline (no advisories against 4.1.1 or the npm package generally); this feature does
not change that. No Python/server file changed, so RC-1's `pillow` CVE assessment is unaffected.

### Code Findings

| File:Line | Pattern | Assessment | Action Required |
|---|---|---|---|
| `drawing.js:126-156` `parseStrokes` | Untrusted `sessionStorage` value run through `JSON.parse` then walked field-by-field | Safe. `JSON.parse` never executes code (unlike `eval`/`Function`/`dostring`). Every field read (`stroke.color`, `stroke.points`, each point) is validated before use — `isAllowedColor`/`isFinitePoint` — and bad strokes/points are dropped, never thrown. Fresh plain objects (`{color: stroke.color, points: points}`) are built; nothing from the parsed JSON is ever spread or `Object.assign`-merged into an existing object or prototype, so there is no prototype-pollution path even if a crafted value contained a `"__proto__"` key. | None. |
| `drawing.js:272-297` `drawStroke` — `ctx.strokeStyle = stroke.color; ctx.fillStyle = stroke.color;` | A string read from a stroke (which may have come from `sessionStorage` via `parseStrokes`) is assigned directly to a canvas 2D context property | Safe by construction, checked at every path a stroke can be created: `beginStroke` rejects any `color` not in `ALLOWED_COLORS` (`drawing.js:61-64`), and `parseStrokes` applies the identical `isAllowedColor` check (`drawing.js:139`) before a stroke is ever added to `result`. There is no third path that adds a stroke to `state.store`. So `stroke.color` is always exactly `"red"`/`"blue"`/`"black"` by the time it reaches the canvas — not a DOM/XSS vector in any case (canvas fill/stroke style isn't HTML), but the allow-list closes it structurally regardless. | None. |
| `drawing.js:404` `toolbarContainer.innerHTML = ""` (also `index.html:238`,`:268` pre-existing `tierButtons.innerHTML = ""`/`terrainSelect.innerHTML = ""`) | `innerHTML` assignment | Every `innerHTML` use in the diff and in the unchanged surrounding code assigns the empty string only (clearing children before rebuilding with `createElement`/`textContent`/`dataset`) — never writes a string built from storage, network, or any other untrusted source into `innerHTML`. No DOM-injection path. | None. |
| `drawing.js:403-463` `buildToolbar` — `btn.className = "draw-swatch draw-swatch-" + color` | String concatenation into a DOM attribute | `color` here is bound from `ALLOWED_COLORS.forEach`, a fixed 3-element literal array (`drawing.js:18`) — never from storage or any external input. Not reachable with an attacker-chosen string. | None. |
| `drawing.js:209-236` `storageKey`/`loadStrokes`/`saveStrokes` | `sessionStorage` key built as `"petrobrain-rc2-drawing:" + terrainKey` | `terrainKey` is the terrain string the existing `index.html` terrain `<select>` already uses (populated from the server's own closed terrain list, per the RC-1 baseline) — same already-assessed provenance, not newly untrusted here. `saveStrokes` wraps the `setItem` call in `try`/`catch` so a full or disabled storage degrades quietly (U4's own stated behaviour) rather than throwing. | None. |
| `drawing.js:35-48`, used at `beginStroke`/`appendPoint`/`parseStrokes`/`onPress` | `isFiniteNumber`/`isFinitePoint` gate every point from a pointer event or from storage | This is the sane-values rule (root `CLAUDE.md`) applied client-side: a `NaN`/`Infinity` coordinate — which `JSON.parse` does *not* produce from JSON text (JSON has no NaN/Infinity literal, unlike Python's `json.loads`, so this class of parser-permissiveness bug the security role has flagged before on the Python side at `BL-B104` does not exist for `JSON.parse`) but which could arise from an OpenSeadragon viewport computation during an edge-case viewport state — is screened out before it reaches the stroke list, canvas arc/line calls, or `JSON.stringify`. Checked this is exhaustive: every call site that constructs a `[x, y]` pair from external data (pointer event, stored JSON) goes through one of these two guards before the point is stored. | None. |
| `drawing.js:238-252` `resizeCanvas` | Canvas backing-store size from `devicePixelRatio × getBoundingClientRect()` | Bounded by the actual viewer element's layout size and the browser's own DPR — not attacker-influenced, no unbounded-allocation path. | None. |
| `index.html` diff | New `<script src="drawing.js">`, new `#draw-overlay`/`#draw-toolbar` elements, one new call site (`drawingController.onTierOpened`) | No new server endpoint, no new request path. `drawing.js` is served exactly like every other file under `static/` by the generic static handler the RC-1 baseline already checked for path-traversal (`server.py:219-236` `_serve_static`, `candidate.relative_to(resolved_static_dir)` guard) — adding one more file does not change that handler's behaviour or its surface. | None. |

**LAN exposure.** No Python/server file in this diff (confirmed by the file list: only
`static/index.html`, `static/drawing.js`, `tests/js/drawing.test.mjs`, plus docs/roadmap/agent-memory).
No new HTTP route, no new request parameter, no change to what a port scanner or an infected LAN
peer can reach — the server surface is exactly what RC-1's own security review already assessed
and filed (`[[RC-B1]]` for the unbounded-digit-length finding, still open, not reachable from or
widened by this feature). This feature is pure client-side JavaScript shipped as a static asset.

**LLM prompt injection.** Not applicable — confirmed by reading: `raster-chart-viewer/` imports
from and is imported by no other subproject (same statement the RC-1 baseline made, still true;
this diff adds no import either way), so there is no Petrovich/brain code path anywhere near this
feature for a hijacked model to exploit.

**Unbounded growth (informational, not a threat-model finding).** Stroke/point counts are bounded
only by the user's own drawing session and `sessionStorage`'s browser-enforced quota (`saveStrokes`
catches the quota-exceeded case). This data never crosses the LAN and is never read back by the
server — it is purely client-side state the single user creates for themselves. Not an attack
surface under this project's threat model (malicious dependency code; an infected LAN host scanning
ports), so not filed as a finding. Noted for completeness since it was named explicitly in the task
brief.

### Verdict

**APPROVED.**

No exploitable vulnerability, no DOM-injection path, no prototype-pollution path, no new LAN
surface, no new dependency. Every value that crosses from `sessionStorage` or a pointer event into
the canvas or a stroke's stored shape is validated (allow-listed colour, finite-number points)
before use, structurally rather than by convention — the allow-list check sits at every creation
path (`beginStroke`, `parseStrokes`), not just the common one. `[[RC-B1]]`, the one open low-risk
finding from the RC-1 baseline, is in `server.py`/`cache.py`, neither of which this feature touches;
it is not re-litigated here and not widened by this diff.

### Required Fixes

None.

### Checks run

- `security-grep`-equivalent pattern search on the diff: `eval\(`, `new Function`, `innerHTML`,
  `outerHTML`, `document.write`, `insertAdjacentHTML`, `dangerouslySetInnerHTML`, `localStorage`,
  `sessionStorage` — every `innerHTML` hit is a clear-to-empty-string, every `sessionStorage` hit is
  the already-assessed `loadStrokes`/`saveStrokes`/`storageKey` path, no `eval`/`Function`/
  `document.write`/`insertAdjacentHTML` anywhere in the diff.
- `find raster-chart-viewer -iname "package*.json" -o -iname "*.lock"`: no results — no new JS
  dependency surface.
- Read `drawing.js` in full (504 lines) and the `index.html` diff in full, cross-checked against
  `plan.md`'s U1-U5 and `review.md`'s already-verified OpenSeadragon-internals claims rather than
  re-deriving them from scratch.

### Not filed

No finding from this pass needed filing — every item above closed at "None" in the Code Findings
table, and the one pre-existing open backlog item relevant to this subproject (`[[RC-B1]]`) was
filed by the RC-1 security pass, not reopened or widened here.
