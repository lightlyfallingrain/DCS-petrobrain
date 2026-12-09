## Security Deep Analysis: rc3-chart-measuring — compass rose stage

Batch: `feature/rc3-compass-rose`, commit range `9b60f9fa..73cf9e82` (the compass rose tool:
`rose.js`, its `tools-config.json` `roses` block, `index.html` wiring, unit tests, spec doc).
Context: a hobby DCS World video game add-on; `raster-chart-viewer` is a single-user, LAN-only web
page served by a stdlib Python HTTP server, viewed over a chart image — nothing here touches
real-world systems. Threat model per root `CLAUDE.md`: (1) malicious dependency code, (2) an
infected LAN host port-scanning. A LAN peer sending a well-formed request is not a threat under
this project's standing rule.

### Dependency Status

No dependency change. `git diff 9b60f9fa...73cf9e82 -- raster-chart-viewer/pyproject.toml
raster-chart-viewer/package.json raster-chart-viewer/src` is empty — confirmed directly. No new
package anywhere in this subproject.

### Server-side change

None. The diff touches only `raster-chart-viewer/static/` (browser JS, `index.html`,
`tools-config.json`) and `plans/`/test files — `git diff` against `raster-chart-viewer/src/`
is empty. `tools-config.json` continues to be served through the same already-contained,
already-reviewed generic static-file path (established in `security-review.md`); nothing here
changes it.

### New/changed surfaces reviewed

Checked against this role's standing checklist
(`.claude/agent-memory/security/reference_client_side_canvas_storage_review_checklist.md`) and the
task's three named new surfaces (`roses` config block, restored-radius sessionStorage round-trip,
canvas drawing).

| File:Line | Pattern | Assessment | Action Required |
|---|---|---|---|
| `rose.js` `roseSpecFromConfig` (~L62-82) | Parses `tools-config.json`'s new `roses[0]` entry | Same posture as the already-approved `rulerSpecFromConfig`/`harppiSpecFromConfig`: every numeric field (`radius_km`, `label_size_km`) is `isFiniteNumber`-checked, then range-bounded against named constants (`ROSE_RADIUS_MIN_KM`/`MAX_KM` = 0.5/500, `ROSE_LABEL_SIZE_MIN_KM` and a radius-relative max), with `label_size_km`'s bound correctly computed *after* `radius_km` is validated (so a bad radius can't poison the label bound). Any violation falls back to `DEFAULT_ROSE_SPEC` and only ever logs via `console.warn`, never throws into the fetch chain. `roses` entirely absent is explicitly not an error (`config.roses === undefined` → default, no `error`). | None |
| `rose.js` config `name` field, `tools-config.json` doc comment | New free-text field ("A label for you. Not shown anywhere yet.") | Confirmed by grep: no `.name` read anywhere in `rose.js`, no `fillText`/`innerHTML`/`textContent` call takes config-derived text. The only `fillText` call (~L290) draws `roseLabel(d)`, a string built purely from the internal `d` loop variable (0..350 step 10) via a fixed cardinal map or `("00"+d).slice(-3)` — never config or storage data. The only `textContent` write is the literal `"Rose"` button label. Same "declared but unread" posture already approved for the ruler's and harppi's `name` fields. | None |
| `rose.js` `restoredRadiusPx` (~L160-167) | sessionStorage-restored `lengthPx` reused as the rose's radius | `isFiniteNumber` plus a hard bound check against `ROSE_RADIUS_MIN_KM/MAX_KM * CHART_PX_PER_KM` before the stored value is used at all; anything outside that range (including `NaN`/`Infinity`/negative/huge) falls back to the *current* `spec.radiusKm`, not the stored value — matches this project's "sane values, always" rule and the harppi stage's equivalent `clampSpreadPx` pattern. Exercised directly by `rose.test.mjs`'s "restoredRadiusPx keeps a sane stored radius…" test (`NaN`, `1e9`, `1`, `undefined` all fall back; `20*K` is kept). The actual sessionStorage parse/restore path (`chart-tools.js` `parseTools`, ~L264-302) is unchanged by this diff — confirmed no hunk touches `chart-tools.js` — and was already reviewed in `security-review.md`/`security-review-harppi.md`: it builds a fresh object field-by-field with its own `isFiniteNumber(entry.lengthPx)` guard before `restoredRadiusPx` even sees the value, so the check is defense-in-depth on top of an already-guarded path, not the only guard. | None |
| `rose.js` draw loop (`ROSE_TICKS.forEach`, ~L260-277; label loop `for (d = 0; d < 360; d += 10)`, ~L282-296) | Canvas drawing of the engraving | Both loops iterate a **fixed** 360-element array / fixed 36-step range built once at module load (`ROSE_TICKS`), not a count derived from config or storage — unlike the ruler's/harppi's tick-count loops (which needed, and got, an explicit cap), there is no config/storage-controlled iteration count here to bound. `visibleTickKinds` only *skips* kinds, never adds iterations. | None |
| `rose.js` `shiftRotateStart`/`shiftRotate` (~L142-159) | New Shift-drag rotation geometry, fed by pointer position | Same posture as the already-approved ruler/harppi Shift-drag code: finite-point checks before every `Math.atan2`/division, a degenerate-distance guard (`ROTATE_MIN_RADIUS_PX = 1e-6`) returning `null` (keep last pose) rather than propagating a NaN from a press/pointer on the centre. Pointer position is native, browser-assigned, local-input-device data, not LAN- or storage-derived. | None |
| `rose.js` `hitTestRose` (~L128-135) | Hit-test against the disc | Finite-point/finite-radius checks before the distance comparison; no division, no loop. Same shape as the already-approved ruler/harppi hit-tests. | None |
| `index.html` wiring (`roseController`, toolbar div, script tag, `setConfig`/`onTierOpened` calls) | New controller instantiation and fetch-chain hookup | Mechanical addition alongside the already-reviewed ruler/harppi equivalents; no new `innerHTML` write, no new route, no new fetch target — `roseController.setConfig(config)` is called on the same already-reviewed `fetch("tools-config.json")` result as the other two controllers. | None |

### What was checked and found not applicable

- **Prototype pollution**: no `Object.assign`/spread/merge of a `JSON.parse`d value anywhere in
  this diff; `roseSpecFromConfig` builds a fresh `{radiusKm, labelSizeKm}` object field-by-field,
  same posture as the ruler's and harppi's config parsers (prior reviews, same conclusion).
- **Resource exhaustion**: no loop in this diff has a config- or storage-controlled bound (see
  table above) — `ROSE_TICKS` and the label loop are both fixed-size. Unbounded rose instance
  count (clicking "Rose" repeatedly) is local, self-inflicted UI state, not LAN- or file-reachable,
  same conclusion as every prior RC-3 pass for ruler/harppi instance counts.
- **Server/LAN surface**: unchanged by this stage; the subproject's one pre-existing LAN-boundary
  finding (`reference_int_digit_length_at_lan_http_path_boundary.md`, the `/tile` route) is
  untouched here and not re-litigated.
- **Code execution from config/storage data**: no `eval`/`new Function`/`Function`/`dostring`-shaped
  construct anywhere in `rose.js`; `JSON.parse` (via the existing `fetch(...).then(r.json())` /
  `config-comments.js` chain, both unchanged) is the only parser in the path.

### Passed to Reviewer

None — no player-experience/correctness observation surfaced during this pass that isn't already
covered by the approved user direction recorded in `rose.js`'s own header comment (R2-R4,
2026-12-09).

### Verdict

APPROVED

### Required Fixes

None.

### Findings filed

No finding in this report crossed the bar for a backlog item — every row above resolved to "no
action required." Nothing filed to any `ROADMAP/` backlog as a result of this pass.
