## Security Deep Analysis: hq-chart-layers, RC-4 (batch 2)

DCS World video game add-on context: this reviews the LAN-facing viewer for DCS World's in-game
RasterCharts tool and its offline calibration tool; nothing here touches real hardware.

**Batch:** everything touching `raster-chart-viewer/` or `dcs-coords/` since the last Security
report for this feature (`plans/hq-chart-layers/security-stage2-1-3.md`, commit `7228071a`),
commit range `7228071a..c2790003` on `feature/hq-chart-layers`. Covers RC-4 Stages 2.4/2.4b (U20
per-cell Coons-patch fit replacing the per-sheet affine), 2.5 (navaid gate, U21), 2.6 (gate
cleanup), the Stage-2.6-and-after graticule-reader rebuild (U20 corrections 4-6: per-cell/per-side
corner reading, the Syria chart-cut split, `clip`), Stage 3/4's HQ-sheet seam-bending fix, the
`d098a71b` tier-validation fix, and (same commit range, same subprojects, reviewed as context)
`dcs-coords` Stage 1's new `snail.py` module and the RC-3 snail-grid/two-finger-touch/harppi work
that landed interleaved with RC-4 on this branch. 50 files, +9,616/-1,806 across
`raster-chart-viewer/` and `dcs-coords/`.

**Already filed, not re-reported here:** `[[RC-B8]]` (`RecursionError` not caught in
`_read_json_body`) and `[[RC-B9]]` (no socket read timeout on the request handler) — both
confirmed still present by reading the current `_read_json_body`/`RasterChartViewerHandler`
source, unchanged by this batch.

### Threat model applied

Single-user, LAN-only, no auth by design. Per root `CLAUDE.md`'s 2026-11-28 rule, an
unauthenticated LAN peer issuing a well-formed PUT/POST (a fit, a mark, a click) is **not a
finding** on its own. In scope: injection into code/paths, malformed/hostile input crashing or
wedging a listener, memory/CPU exhaustion, deserialisation of untrusted data, secrets, listener
scope, dependency/framework issues, and prompt injection (none applies here — this feature has no
text an LLM reads).

### Surfaces reviewed

- `PUT /api/v1/fits/<terrain>/<tier>` (`server.py::_handle_put_fit`, fixed in `d098a71b`) and
  `chartfit.parse_fit`/`_parse_poly_piece`/`_parse_affine_piece` — path handling, piece/coefficient
  bounds, polynomial degree, NaN/Infinity, piece count.
- `calibration.py`'s new `clip` (`_clip`) and `skew` (`_curve`) fields on `PUT .../results`.
- `sheets.py`'s new seam-splitting in `_parse_mark` (polyline marks) and its call into
  `chartfit.ChartFit.split_segment`/`_piece_for_xz`.
- `static/hq-sheets.js`, `static/drawing.js`, `static/calibration.js`, `static/chart-tools.js`,
  `static/grid.js`, `static/harppi.js` — rendering of server-sourced text/marks (DOM injection).
- The offline tools' file/response handling: `tools/fit_chart.py`, `tools/chartlines.py`,
  `tools/graticule.py`, `tools/navaid_beacons.py`, `tools/send_test_sheet.py`.
- `dcs-coords/src/dcs_coords/snail.py` (new, pure math, no I/O).
- Git history in the range, and the whole branch diff against `main` (`729cb67e`), for secrets,
  personal data, LAN addresses, chart images, or other DCS-derived binary data.

**Live reproduction**: standalone server instances built with the project's own
`tests/fixtures` (synthetic DDS/terrain tree, never real DCS data), on OS-assigned ports, over
scratch state dirs under `/tmp/claude-1000/s/762382018130/scratchpad/sec/` — never the live
server on port 18740, which was never contacted. Every scratch server was closed by the script
that started it; confirmed no stray process remained afterward (`pgrep -af live_check`, empty).

### Dependency Status

No dependency change in this batch (`git diff 7228071a..c2790003 -- */pyproject.toml` is empty for
both `raster-chart-viewer/` and `dcs-coords/`). The `pyproj` "fit" optional-dependency group
predates this batch's range (added in `9ef68ac6`, inside the *previous* report's own range) and
was not newly introduced here.

### Code Findings

| File:Line | Pattern | Assessment | Action Required |
|---|---|---|---|
| `sheets.py::_parse_mark` (polyline branch, calls `fit.split_segment`) x `chartfit.py::ChartFit._piece_for_xz` | New seam-splitting code multiplies an unindexed O(pieces) linear scan by up to ~1,345 calls per polyline segment, with no cap on piece count (`chartfit.parse_fit` only checks `len(pieces) > 0`) | **Confirmed, reproduced live.** A fit with ~17,800 tiny pieces (the most `FIT_BODY_MAX_BYTES`, 2 MiB, permits) accepted via `PUT .../fits`, then a 496-byte `POST .../marks` polyline, measured **14.08 s** of server-side CPU for that one request (table and full method in the backlog entry below). `ThreadingHTTPServer` gives each request its own thread, but CPU-bound pure-Python work holds the GIL, so concurrent requests queue up behind it — the single-user viewer goes unresponsive for as long as such requests keep arriving, repeatable at no cost to a LAN host. **New in this batch** — the seam-splitting call does not exist before this range. | **Required fix.** Filed as `[[RC-B11]]` (new, this pass). Not pre-existing: the feature itself created this cost path, so (per this role's own rule not to flag pre-existing issues as blockers) it is in scope and blocking. |
| `d098a71b`'s fix, `server.py::_handle_put_fit` | `terrain`/`tier` URL segments validated against the server's own known terrains/tiers (`terrains.get(terrain)`, `index.tiles_for_label(tier)`) before any path construction | **Verified fixed, reproduced live.** `PUT /api/v1/fits/..%2f..%2fetc/32m` and `PUT /api/v1/fits/Syria/..%2f..%2fpasswd` both return clean `404 unknown tier/terrain` — the traversal-shaped segment is never used to build a filesystem path; it is only ever compared as an opaque string against the discovered terrain index. | None — this was the fix the previous report's reviewer flagged (`.claude/agent-memory/reviewer/project_hq_chart_layers_put_fits_tier_path_traversal.md`); confirmed closed. |
| `chartfit.py::parse_fit` (piece numeric fields, `_parse_point`, `_parse_poly_coeffs`) | NaN/Infinity/non-finite at the wire boundary, polynomial degree bound | **Verified correct**, live and by reading: a `PUT .../fits` body with a bare `NaN` token is refused `400 invalid JSON body` before parsing reaches the fit at all (`_reject_json_constants`, pre-existing); every piece field goes through `_is_finite_number`/`_require`, and `degree`/`inv_degree` are bounded to `[1, 6]` (`_POLY_PIECE_DEGREE_MAX`) with the coefficient-array length checked against the exact count that degree implies. | None. |
| `calibration.py::_clip`/`_curve` (new `clip`, `skew` fields) | NaN/Infinity/bounds on two new fields | **Verified correct**, by reading: `skew`/`bow` go through `_finite` with explicit `±CURVE_COEFF_PX_MAX` bounds and `math.isfinite`; `_clip`'s `axis` is `_whole`-bounded to `{0, 1}` before it indexes `size[axis]`, and `lo`/`hi` are `_finite`-bounded to `[0, size[axis]]` with an explicit `lo < hi` check. No path reads `clip`/`skew` back into a filesystem path, a shell, or a DOM sink. | None. |
| `chartfit.py::parse_fit` — `terrain`/`fit_id`/`source`/`dcs_version` string fields | No length cap or control-character check, unlike `calibration.py`'s own `_text()`/`sheets.py`'s `_validate_text()` used elsewhere for request-facing strings | **Verified low-impact, reproduced live**: a `PUT .../fits` body with a 1 MiB `fit_id` string is accepted (200) — bounded only by the overall 2 MiB `FIT_BODY_MAX_BYTES` body cap, and the field is only ever written to one fixed-name file (`<terrain>-<tier>.json`, overwritten, not accumulated) or echoed back inside a `json.dumps` response (which escapes control characters, so no injection). Not a resource-exhaustion or injection path, just an inconsistency with this project's own "every text field crossing a boundary" convention. | **Not filed, intentionally** — impact is bounded by the existing body cap and the field is never used as a path or rendered as HTML; a correctness/consistency nit, not a security finding on its own. Worth a one-line mention if `chartfit.py` is touched again. |
| `static/hq-sheets.js`, `static/calibration.js`, `static/drawing.js`, `static/chart-tools.js`, `static/grid.js`, `static/harppi.js` | DOM injection from server-sourced text (HQ-sheet `text` marks, calibration overlay data) | **Verified clean**, by grep across every `static/*.js` file touched or newly added in this batch: no `innerHTML`/`outerHTML`/`insertAdjacentHTML`/`document.write`/`eval`/`Function` anywhere except two `innerHTML = ""` clears in `drawing.js` (emptying a container, not injecting data). HQ-sheet `text` marks render via `ctx.fillText` (canvas), never the DOM; the server's own `_validate_text`/`_text` bound length and reject control characters before a label is ever stored. | None. |
| `sheets.py::CLICKS_MAX`/`CalibrationStore.add_click` | Unbounded click accumulation across repeated `POST .../clicks` | **Verified bounded**, by reading: capped at `CLICKS_MAX` (500) with an explicit `too_many_clicks` error on the 501st, never a silent evict. | None. |
| `server.py` `since=` query-param parsing (`_handle_get_calibration`, `_handle_list_sheets`-adjacent sheet poll route) | `int(since_values[0])` on an attacker-controlled string | **Verified safe**, reproduced in isolation: CPython 3.11+'s default `sys.set_int_max_str_digits` limit (4,300 digits) turns an arbitrarily long digit string into a clean `ValueError` (confirmed: `int('9'*100000)` raises `ValueError: Exceeds the limit...`), already caught by the existing `except (ValueError, IndexError)`/`except ValueError` around both call sites. No int-parsing DoS (the historical CVE-2020-10735 class). | None. |
| `tools/fit_chart.py::_http_json`, `load_or_survey`, `calibration_report` | Client trusting server JSON, cache file paths | **Verified safe, same shape as the previous report's Finding** (fit_chart.py's `_http_json`/`cmd_calibrate_once` were already reviewed there): `urlopen(..., timeout=60)` bounds every call; cache paths are built from the operator's own CLI terrain/tier args plus a content hash (`seed_hash`, `fingerprint`), never from the HTTP response body. This tool talks to the operator's own server on the same machine/LAN — outside the stated threat model (malicious dependency, infected LAN host), same as before. | None. |
| `tools/navaid_beacons.py` (new) | Reads DCS's own `beacons.lua` via regex, no `dofile`/`loadstring` | **Verified clean**: a narrow regex-over-text-blocks parser, read-only against the DCS install, no Lua execution. Mirrors `world-model/src/dcs_data/beacons.py`'s own established pattern. | None. |
| `tools/graticule.py`, `tools/chartlines.py` (survey cache read/write) | Deserialisation of a cache file | **False positive / defense-in-depth, not a finding** — same reasoning as the previous report: the tool's own on-disk survey cache, written and read only by the same local process, keyed by a content hash, never transmitted over the LAN. | None. |
| `dcs-coords/src/dcs_coords/snail.py` (new) | — | **Verified clean**: pure math (grid-square arithmetic), no I/O, no `eval`/`exec`/`subprocess`/`open`. | None. |
| Git history, `7228071a..c2790003`, and the whole branch diff against `main` (`729cb67e`) | Secrets, personal data, LAN addresses, chart images, DCS-derived binary data | **Verified clean.** `git log --name-only --diff-filter=A` over the range lists only `.py`/`.js`/`.mjs`/`.md`/`.toml` source, test and doc files — no image/DDS/zip/binary. Grepped the full diff for IP-address patterns (excluding `127.0.0.1`/`0.0.0.0`), email addresses, and `password`/`secret`/`api_key`/`token=`/PEM-block patterns — no hits. The new `research/` notes (`2026-12-14-syria-32m-chart-fit.md`, `2026-12-10-chart-fit-recon.md`) carry derived accuracy/navaid-miss measurements, which this project's own convention already treats as acceptable desk-tool findings, not raw chart imagery or clicks (`raster-chart-viewer/CLAUDE.md`'s "Never commit chart images..." rule; `state/`/`cache/` stay `.gitignore`d). | None. |

### Verdict

**NEEDS FIXES.**

One new, confirmed finding blocks this batch: `[[RC-B11]]`, a CPU-exhaustion path in the new
seam-splitting code (`sheets.py::_parse_mark` x `chartfit.py::ChartFit._piece_for_xz`), measured
live at 14 seconds of server CPU for a single 496-byte request against a fit already accepted
under the existing 2 MiB fit-body cap. Unlike the already-filed `[[RC-B8]]`/`[[RC-B9]]` (isolated
to one blocked/dropped connection, no CPU multiplication), this one saturates the GIL and so
degrades every concurrent request, and it is new code this batch introduced, not a pre-existing
gap the batch merely inherited — so it is in scope as a blocker rather than backlog, per this
role's own rule that a pre-existing issue the feature makes newly reachable is this feature's
finding.

Everything else checked held: the `d098a71b` path-traversal fix is confirmed closed by live
reproduction; every new numeric field (`clip`, `skew`, polynomial degree/coefficients, piece
bounds) rejects NaN/Infinity and respects its stated bounds; no DOM-injection sink exists anywhere
in the touched/added JS; click/mark accumulation is capped; the `since=` query parameter is safe
against the CPython int-parsing DoS class; the offline tools and the new `dcs-coords` module are
clean; no new dependency; no secret, personal data, LAN address, chart image, or other
DCS-derived binary data anywhere in the range or the whole branch diff against `main`.

### Required Fixes

1. **`[[RC-B11]]`** — cap `len(pieces)` in `chartfit.parse_fit` to a bound in keeping with the
   real fit shape (the project's own Syria 32 m fit is ~124 cells, not tens of thousands of
   pieces), and/or give `ChartFit._piece_for_xz` a spatial index so it is no longer O(pieces) per
   call, and/or bound the total `_piece_for_xz` work `split_segment`/`_parse_mark` may spend on one
   request independent of how many output points that leaves. Full measurement and reasoning:
   `raster-chart-viewer/ROADMAP/RC-B11.md`. Per `AGENTS.md`'s "A change request from Security...
   re-enters the loop": this routes to Implementer → Reviewer (review of the fix) → DoD, not
   straight back to DoD.

### Passed to Reviewer

None — no player-facing correctness observation arose during this pass that was not already the
subject of this batch's own Reviewer rounds (`review-stage2-4-6.md`, `review-graticule-reader.md`).

### Findings not filed as backlog items, with reason

- `chartfit.parse_fit`'s unbounded `fit_id`/`source`/`dcs_version`/`terrain` string lengths — see
  the Code Findings table row above: impact is bounded by the existing 2 MiB body cap and the
  fields are never used as a path or rendered as HTML, so this is a consistency nit rather than a
  security finding. Not filed; noted here in case `chartfit.py` is touched again.
