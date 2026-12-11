## Security Deep Analysis: fix/rc2-multitouch-dot

Batch: `fix/rc2-multitouch-dot`, two commits (`2ec6536b`, `070c6dd4`) plus the `17ee2006` fix round
Reviewer required, squashed into the merge to `main`. Commit range `e39f5182..c49a72fc`. One fix
built alone — its own batch per root `CLAUDE.md`'s cadence rule.

Video game add-on context: this is a fix in the raster chart viewer's browser drawing layer, a
client-side overlay over DCS World's own RasterCharts rendered through OpenSeadragon. LAN-only,
single-user. Nothing here touches real hardware.

**First action:** `git rev-parse HEAD` was `e39f5182` (strict ancestor of the expected tip
`c49a72fc84992832ae67be7cfdbc88d72cd089a8`, tree clean) — `git merge --ff-only` applied, fast-forward,
no conflicts.

**Threat model** (root `CLAUDE.md`/user direction, 2026-10-21, restated 2026-11-28): single-user,
LAN-only hobby tool. Realistic attackers are (1) malicious code in a dependency and (2) an infected
LAN machine probing an open port. A LAN peer sending a well-formed request is explicitly not a
threat and is not flagged here, consistent with the RC-2 baseline.

### Scope read

`raster-chart-viewer/static/drawing.js` diff in full (`git diff e39f5182..c49a72fc --
raster-chart-viewer/static/drawing.js`): native `pointerdown`/`pointerup`/`pointercancel` capture
listeners on `viewerElement`, the new pure `cancelStroke`, the `touchIds`/`multiTouch` state fields,
and the `DRAW_MODE_OFF` gesture-settings sweep (`clickToZoom`, `dblClickToZoom`, `flickEnabled`)
replacing the single `originalClickToZoom` variable. Also read: the RC-2 baseline
(`plans/rc2-chart-drawing/security-review.md`, APPROVED) and `plans/rc2-chart-drawing/review-multitouch-fix.md`
(Reviewer's two passes — required fixes found and confirmed fixed, final verdict APPROVED).
Checked `.claude/agent-memory/security/reference_client_side_canvas_storage_review_checklist.md`,
the standing checklist for this exact file/feature class, and reran its three checks against this
diff specifically (not just cited it).

### Dependency Status

No dependency change. No `package.json`/lock file anywhere under `raster-chart-viewer/` (unchanged
by this diff; already confirmed absent in the RC-2 baseline). The fix calls no new OpenSeadragon
API surface beyond what RC-2 already used (`addHandler`, `gestureSettings*`) plus native
`EventTarget.addEventListener`/`PointerEvent` — both standard browser APIs, not a library surface.
Nothing here touches `eval`/`Function`/`dostring`/shell-out/deserialization.

### Code Findings

| File:Line | Pattern | Assessment | Action Required |
|---|---|---|---|
| `drawing.js:90-96` `cancelStroke` | Removes a stroke from the in-memory store by object-identity (`indexOf`/`splice`), called from a new pointer-event path | Pure function, no new input source — operates only on `state.activeStroke`, which is always a reference the module's own `beginStroke` created. Not reachable with attacker-chosen data; no new sink. | None. |
| `drawing.js:211-217` `state.touchIds`, `state.multiTouch` | New per-session state, keyed by native `PointerEvent.pointerId` | `pointerId` values originate from the browser's own input subsystem (or, if this page's own JS were already compromised, from script that already owns the page — not a privilege boundary this feature crosses). `onTouchPointerDown`'s `isPrimary` branch resets `state.touchIds = {}` at the start of every new gesture, so the dict's size is bounded by concurrent pointers within one gesture (real touch hardware: single digits), not by anything external or persistent. No unbounded-growth path across gestures. | None. |
| `drawing.js:411-451` `onTouchPointerDown`/`onTouchPointerUp`, added as capture-phase listeners on `viewerElement` | New native event listeners | Both gate on `e.pointerType !== "touch"` first — cannot be triggered by mouse/pen/keyboard, and do not read or write `sessionStorage`, the DOM, or any network surface. No new exfiltration or injection path; this is pure gesture-arbitration logic sitting entirely within the existing trust boundary (the page's own script, already trusted to draw on the canvas). | None. |
| `drawing.js:224-258` `DRAW_MODE_OFF`/`gestureSettingsSets`/`originalGestureSettings`/`applyDrawModeGestures` | Replaces the single `clickToZoom` save/restore with a 3-key × 3-pointer-type sweep | Values assigned (`false` or the saved original) are drawn only from `OpenSeadragon.DEFAULT_SETTINGS` (read once at construction) and the fixed `DRAW_MODE_OFF` literal array — no external or untrusted value is ever written into a `gestureSettings*` object. Same shape as the single-key version the RC-2 baseline already cleared; widening the key set does not introduce a new data-flow class. | None. |
| (unchanged in this diff) `drawing.js:265`, `:277` `sessionStorage.getItem`/`setItem`, `:494` `toolbarContainer.innerHTML = ""` | Re-verified these lines are untouched by `git diff e39f5182..c49a72fc` | Confirmed by diff and by `grep` for `innerHTML`/`sessionStorage`/`eval`/`Function` across the current file — every hit is outside this diff's changed-line ranges. The RC-2 baseline's assessment of these (allow-listed colour, finite-point guard, empty-string-only `innerHTML`) stands unchanged. | None (not this feature's finding; re-confirmed, not re-litigated). |

**LAN exposure.** No Python/server file in this diff (`git diff --stat` for the range: only
`drawing.js`, a test file, docs/roadmap, and reviewer agent-memory). No new HTTP route, no new
request parameter, no change to what a LAN port scanner or an infected LAN peer can reach. This
fix is pure client-side JavaScript already shipped as the same static asset RC-2 added; the server
surface is exactly what the RC-2 baseline assessed.

**LLM prompt injection.** Not applicable, unchanged from the RC-2 baseline: `raster-chart-viewer/`
has no import relationship with any brain/Petrovich code path.

**Secrets.** None introduced or touched.

### Passed to Reviewer

(One line, no verdict, per role scope.) `review-multitouch-fix.md`'s own "Observation, not a
finding on this round" — `RC-2.md`'s stale "Live acceptance: PENDING" prose sitting below an
"Accepted and closed" header — is a documentation-currency item, not security; left to Reviewer/DoD
as already noted there.

### Verdict

**APPROVED.**

Every changed line stays inside the existing trust boundary (the page's own already-trusted
script and already-vendored OpenSeadragon public API); no new input source, no new storage write,
no new DOM-injection sink, no new LAN-facing surface, no new dependency. The one superficially
new "input" — native `PointerEvent.pointerId`/`isPrimary`/`pointerType` — is browser-assigned and
gated to `pointerType === "touch"` before any state mutation, with the per-gesture dict reset on
every new primary press, so there is no growth or spoofing path worth modeling under this
project's threat model (malicious dependency code, an infected LAN host scanning ports — neither
applies to a same-origin DOM event handler).

### Required Fixes

None.

### Checks run

- `git rev-parse HEAD` / `git merge-base --is-ancestor` / `git merge --ff-only` — confirmed clean
  fast-forward to the expected tip.
- `git diff e39f5182..c49a72fc --stat` and the full diff of `raster-chart-viewer/static/drawing.js`
  — read in full, cross-checked line-by-line above.
- `grep -n` for `innerHTML|eval(|new Function|document.write|insertAdjacentHTML|localStorage|sessionStorage|dostring|exec(`
  across the current `drawing.js` — every hit falls outside this diff's changed ranges (re-verified
  against the diff, not assumed).
- `python3 .claude/scripts/memory-search.py rc2 chart` / `multitouch` — found and applied the
  standing client-side canvas/storage review checklist
  (`.claude/agent-memory/security/reference_client_side_canvas_storage_review_checklist.md`) and
  the two Reviewer memory items for this branch (`project_rc2_osd_gesture_settings_sibling_key_gap.md`,
  `project_rc2_roadmap_acceptance_vs_pending_prose.md`) — both Reviewer-side findings, already
  resolved or passed on above, not re-opened here.
- Read `plans/rc2-chart-drawing/security-review.md` (RC-2 baseline, APPROVED) and
  `plans/rc2-chart-drawing/review-multitouch-fix.md` (Reviewer's full two-pass account, APPROVED)
  in full.

### Not filed

No finding from this pass needed filing — every Code Findings row above closed at "None," and the
one item passed to Reviewer is a documentation-currency note already on record in
`review-multitouch-fix.md`, not a security finding of this role's own.
