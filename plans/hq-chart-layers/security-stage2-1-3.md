## Security Deep Analysis: hq-chart-layers, RC-4 Stages 2.1-2.3

DCS World video game add-on context: this reviews the LAN-facing viewer for DCS World's in-game
RasterCharts tool and its offline calibration tool; nothing here touches real hardware.

**Batch:** RC-4 Stages 2.1 (localiser + sheet map), 2.2 (calibration routes, read-only overlay,
`calibrate --once`) and 2.3 (clicks: `POST`/`DELETE`, tap capture, `calibrate --watch`), commit
range `9ef68ac6^..4b31edd5` on `feature/hq-chart-layers`. Stage 2.1 had no prior pass, so it is
folded in here alongside 2.2/2.3. This is the **first Security deep analysis on the whole RC-4
feature** -- Stages 1, 3 and 4 were never put through Mode 2 either (no
`plans/hq-chart-layers/security-*.md` exists before this one, and no commit on this branch names
the Security role). Per this role's own rule ("do not flag pre-existing issues as blockers for the
current feature"), Stage 3/4's `sheets.py`/HQ-marks routes were read only as context for shared
code (`_read_json_body`) that this batch's own routes also go through, not re-reviewed stage by
stage; two findings below do reach back into that pre-existing code because this batch's new
routes share the exact function that has the defect.

### Threat model applied

Single-user, LAN-only, no auth by design (plan, "Server API"/"API additions" tables, both saying
so explicitly). Per root `CLAUDE.md`'s 2026-11-28 rule, an unauthenticated LAN peer issuing a
well-formed calibration click, seam toggle, or results `PUT` is **not a finding** -- that is this
tool working as designed for its one operator. What is in scope: injection into code/paths,
malformed/hostile input crashing or wedging the listener, memory/CPU exhaustion, deserialisation
of untrusted data, secrets, and listener scope -- the OWASP-style issues any network service has.

### Surfaces reviewed

- New routes: `GET /api/v1/calibration/<terrain>/<tier>`, `PUT .../results`,
  `POST .../clicks`, `DELETE .../clicks/<id>`; the new `do_PUT` dispatcher.
- Path handling for `terrain`/`tier` (URL segments) and `edge`/sheet-id/click-id fields.
- JSON validation: NaN/Infinity, types, sizes, bounds (`calibration.py`'s `_finite`/`_whole`/
  `_text`/`_choice`/`_flag`/`_list`/`_obj`/`_PxCounter`).
- The store's file writes (`CalibrationStore`, atomic persist, path construction).
- `fit_chart.py calibrate --once`/`--watch`'s handling of server responses.
- `calibration.js`'s rendering of server data (DOM injection).
- The survey-cache parse in `tools/chartlines.py` (`survey_from_json`, `_finite_float`).
- Git history in the range, for committed chart images or other DCS-derived data.

**Live reproduction**: a standalone server instance on a free port, over a throwaway copy of
`state/` (never the live server on port 18740, which was touched with `GET` only, per the task's
own instruction -- confirmed by reading its real click/results data, never writing to it). Stopped
afterward (`kill` on the specific PID this review started; the live server on port 18740 was never
touched).

### Dependency Status

No dependency change. `fit_chart.py`'s new imports (`chartlines`, `paper_sheets`, `urllib.*`,
`hashlib`, `datetime`, `time`) are all stdlib or in-repo modules; `chartlines.py` is Pillow-only
(the plan's own "Decisions not spelled out", confirmed by reading the file: no `numpy` import).

### Code Findings

| File:Line | Pattern | Assessment | Action Required |
|---|---|---|---|
| `server.py` `_read_json_body` (`json.loads(..., parse_constant=_reject_json_constants)` inside `except (json.JSONDecodeError, ValueError)`) | Uncaught `RecursionError` on a deeply nested JSON body | **Confirmed, reproduced live.** A ~200 KB body of nested `[` brackets (well under every cap: `BODY_MAX_BYTES` 256 KiB, `RESULTS_BODY_MAX_BYTES` 2 MiB) raises `RecursionError`, which is a `RuntimeError` subclass and is not caught by `(json.JSONDecodeError, ValueError)`. Reaches every JSON POST/PUT route, including the new `POST .../clicks` and `PUT .../results`, and the pre-existing `sheets.py` routes that share this function. `ThreadingHTTPServer`'s per-thread error handler isolates it: one dropped connection, stderr noise, server and every other connection unaffected (confirmed: a `GET /terrains` right after succeeded). Same risk class, same remedy shape, as the already-filed `[[RC-B1]]`. | **Not a blocker.** Filed as `[[RC-B8]]` (new). Recommended fix: add `RecursionError` to the `except` tuple. |
| `RasterChartViewerHandler` (whole class, inherited from Stage 1/3) | No `timeout` attribute on a `BaseHTTPRequestHandler`/`ThreadingHTTPServer` pair | **Confirmed, reproduced live.** A connection sending a `Content-Length` larger than the bytes it actually sends leaves `self.rfile.read(length)` blocked with no time bound of the handler's own; the thread is only reclaimed by the OS's own, much longer, TCP timeouts. `ThreadingHTTPServer` caps neither thread count nor time, so many such connections (the project's own "infected machine scanning ports" case) can hold threads open at low cost to the attacker. Pre-existing to Stage 1, not introduced by this batch; this batch's new routes inherit it along with every existing one. | **Not a blocker for this batch** (pre-existing, server-wide, never previously reviewed). Filed as `[[RC-B9]]` (new). Recommended fix: a `timeout` class attribute (a few seconds is ample here). |
| `calibration.py` `_build_calibration_stores`/`CalibrationStore.__init__` (`state_dir / f"calibration-{terrain}-{tier}.clicks.json"`) | File path built from strings that *look* like they could come from the request | **False positive, checked directly.** `terrain`/`tier` here are never the URL segments: `_build_calibration_stores` iterates the server's own `terrains: dict[str, TerrainIndex]` (discovered from the DCS install at startup) and is called once, at construction. The route handlers (`_calibration_store`) only ever do a `dict.get((terrain, tier))` lookup keyed by the *request's* strings -- a request naming an unknown terrain/tier gets a plain 404, never a path built from what it sent. Verified the same holds for `sheets.py`'s `_build_sheet_stores`. No path-traversal path exists here. | None. |
| `calibration.py` `_EDGE_KEY_RE`/`_SHEET_ID_RE`/`_FINGERPRINT_RE`, `click_id` in `DELETE .../clicks/<id>` | Regex-validated or unvalidated strings from the request | **False positive, checked directly.** Every one of these is stored and compared as an opaque string (dict/set membership, `==`), never concatenated into a filesystem path or any other sink. `click_id` in particular has no format check at all, but `delete_click` only ever does `c.get("id") != click_id` over an in-memory list -- an arbitrarily shaped string is harmless there. | None. |
| `calibration.py` `parse_results`/`parse_click_request` (every numeric field) | NaN/Infinity/non-finite at the wire boundary | **Verified correct**, live and by reading: `_reject_json_constants` (pre-existing, Stage 3) refuses the literal tokens `NaN`/`Infinity`/`-Infinity` at JSON-parse time (reproduced: all three return 400 `invalid JSON body`); every numeric field that does get parsed goes through `_finite`/`_whole` with explicit `lo`/`hi` bounds and an `isfinite` check, matching root `CLAUDE.md`'s "every float that crosses a boundary" rule and the project's own prior finding at this exact boundary class (`.claude/agent-memory/security/project_nan_infinity_int_conversion_at_lan_boundary.md`) -- not repeated here. | None. |
| `calibration.py` `_PxCounter` (shared counter across `parse_results`) | Memory/CPU exhaustion via many small bounded lists | **Verified bounded.** Every per-field list already has its own cap (`TRACE_POINTS_MAX`, `OUTLINE_POINTS_MAX`, etc.), and `_PxCounter` additionally caps the *document-wide* point total at `POINTS_TOTAL_MAX` (150,000), so the combinatorial worst case (`SEGMENTS_MAX` x `TRACE_POINTS_MAX`, etc.) cannot be reached -- parsing aborts with 400 once the shared counter is exceeded. The 2 MiB body cap bounds it further upstream. | None. |
| `tools/fit_chart.py` `_http_json`, `cmd_calibrate_once`/`_calibrate_watch_loop` | Client trusting server JSON responses | **Verified safe.** Every field read from a response (`clicks_revision`, `chart_fingerprint`, `clicks` list entries) goes through an `isinstance` check before use; no `eval`/`exec`/`pickle`; file paths written by the tool (`cache_path`, `report_out`) are built from the operator's own CLI args and a content hash, never from the HTTP response body. `urlopen(..., timeout=60)` bounds the request itself. This path is the operator's own tool talking to their own server (same machine/LAN, not a third party), so it sits outside this project's stated threat model (malicious dependency, infected LAN host) in the same way the client-side storage checklist already treats single-user local tooling -- noted, not scored as a finding. | None. |
| `static/calibration.js` (whole file) | DOM injection from server-controlled text | **Verified clean**, by grep and reading. No `innerHTML`/`outerHTML`/`insertAdjacentHTML` anywhere in the file; the only two rendering sinks are `textContent` (a plain status string, not server data) and `ctx.fillText` (sheet id + a rounded number, where the id is already constrained server-side to `^P\d{2,3}$`). `results.requested_clicks[].label` -- the one free-text field the schema allows, bounded and control-char-checked server-side (`_text`, `LABEL_MAX`) -- is not parsed or rendered anywhere in this file; Stage 2.3 never reads that field (confirmed by grep: `requested_clicks` does not appear in `calibration.js`). `?terrain=`/`?calibrate=1`/`&lines=1` query params (added to `index.html` in this batch) are only ever compared by strict membership (`data.terrains.indexOf(wanted) >= 0`) or read as a boolean flag, never written into the DOM. | None. |
| `tools/chartlines.py` `survey_from_json`/`_finite_float`/`_px_load` | Deserialisation of a cache file | **False positive / defense-in-depth, not a finding.** This file is the tool's own on-disk survey cache (`cache/calibration/survey-*.json`), written and read only by the same local process, keyed by a content hash, never transmitted over the LAN and never read by the server. The module's own docstring says so. The `_finite_float` guard (added this batch, per the reviewer's optional suggestion) is correctly scoped as hardening against a corrupted/hand-edited file, not an untrusted-input boundary. | None. |
| Git history, `9ef68ac6^..4b31edd5` | Committed chart images / DCS-derived binary data | **Verified clean.** `git log --name-only` over the range lists only `.py`/`.js`/`.toml`/`.mjs` source and test files -- no image, DDS, zip, or binary fixture. `state/` and `cache/` are both `.gitignore`d at the subproject level (pre-existing), and this batch's own cache files (`cache/calibration/`) fall under the existing `cache/` ignore rule. | None. |

### Verdict

**APPROVED.**

Two new low-severity findings, both reproduced live, both filed to the backlog rather than
blocking, consistent with this project's own precedent for the same risk class
(`[[RC-B1]]`, filed 2026-11-16 for the same "uncaught exception, isolated to one thread, no
crash/data exposure" shape): **[[RC-B8]]** (`RecursionError` not caught in `_read_json_body`) and
**[[RC-B9]]** (no socket read timeout on the request handler). Both are reachable by any LAN peer
with zero prerequisites, which is exactly this project's stated attacker (an infected LAN host
scanning/probing), but neither crashes the server, exposes data, or corrupts stored state --
confirmed, not assumed, by reproducing each and then confirming the server kept serving normally
afterward. Every validated-input path checked (NaN/Infinity, bounds, sizes, body caps, path
construction, DOM rendering, client response handling) held correctly; no path traversal, no code
execution, no prompt-injection-shaped surface (this feature has no text the model reads -- it is
numbers and short ids end to end), no secrets, no new dependency.

### Required Fixes

None.

### Passed to Reviewer

None -- no player-facing correctness observation arose during this pass that wasn't already the
subject of this batch's own Reviewer round (`review-stage2-1-2.md`, `review-stage2-3.md`).
