---
name: project-raster-chart-viewer-read-json-body-hardening-gaps
description: raster-chart-viewer server.py's shared _read_json_body (every POST/PUT JSON route) misses RecursionError on deeply-nested JSON and has no socket read timeout -- both reproduced live, filed RC-B8/RC-B9, not blockers
metadata:
  type: project
---

Security deep analysis of RC-4 Stages 2.1-2.3 (`plans/hq-chart-layers/security-stage2-1-3.md`,
2026-12-11) was the **first** Mode 2 pass on the whole `hq-chart-layers` feature -- Stages 1, 3
and 4 were never put through Security either (no prior `security-*.md` file, no Security-role
commit on the branch). Two findings surfaced on `server.py`'s shared `_read_json_body`, which
every JSON-accepting route in this subproject goes through (the pre-existing `sheets.py` routes
from Stage 3, and this batch's new `calibration.py` routes alike):

1. **`RecursionError` not caught** (`[[RC-B8]]`). `except (json.JSONDecodeError, ValueError)`
   does not catch `RecursionError`, which `json.loads` raises on deeply nested JSON
   (`"["*100000 + "]"*100000`, ~200 KB, well under every body-size cap in this subproject).
   Reproduced live against a scratch server instance: the exception propagates out of
   `do_POST`/`do_PUT` uncaught, `ThreadingHTTPServer`'s per-thread handler isolates it (one
   dropped connection, stderr noise, confirmed the server kept serving other requests normally
   right after), same risk shape as the already-filed `[[RC-B1]]` (int-digit-length). Fix: add
   `RecursionError` to the except tuple.
2. **No socket read timeout** (`[[RC-B9]]`). `RasterChartViewerHandler` sets no `timeout` class
   attribute, so a connection with a `Content-Length` larger than the bytes actually sent leaves
   `rfile.read(length)` blocked indefinitely (only the OS's own, much longer, TCP timeout
   eventually reclaims it). Reproduced live with a raw socket: client-side 5 s timeout fired with
   no response, server process stayed alive and responsive to other connections throughout.
   Pre-existing to Stage 1, not introduced by this batch. Fix: set a `timeout` class attribute (a
   few seconds is ample for this subproject's small JSON/already-composed-tile-bytes routes).

**Pattern for the next route added to this server**: any new JSON POST/PUT route inherits both of
these through the shared `_read_json_body`/handler class until `[[RC-B8]]`/`[[RC-B9]]` are fixed
-- don't re-discover them per route, and don't treat a clean `except (json.JSONDecodeError,
ValueError)` as sufficient coverage for "malformed JSON" without checking for `RecursionError`
specifically; it is a `RuntimeError` subclass, easy to miss by reading the `except` tuple alone.

**Why filed, not blocked**: both match this project's own established precedent for this risk
shape (`[[RC-B1]]`, `.claude/agent-memory/security/reference_int_digit_length_at_lan_http_path_boundary.md`)
-- reachable by any LAN peer with zero prerequisites (fits the project's "infected machine
scanning ports" threat model), but isolated to one dropped connection/thread with no crash, data
exposure or corruption, confirmed by reproduction rather than assumed.

**Verified clean on this same pass** (so don't re-check from scratch next time, unless the code
changes): path construction for `terrain`/`tier`/`edge`/sheet-id/click-id never uses request
strings to build a filesystem path (only server-known names from startup discovery do);
NaN/Infinity rejection and finite/bounds checks on every numeric field in `calibration.py`'s
`parse_results`/`parse_click_request`; the shared `_PxCounter` document-wide point cap prevents
combinatorial blowup even though each individual list is already capped; `calibration.js` has no
`innerHTML`/`outerHTML` anywhere and never reads the one free-text field (`requested_clicks[].label`)
it has access to; `tools/chartlines.py`'s survey-cache parse is local-process-only, not a wire
boundary, despite its own defensive `_finite_float` guard; no DCS-derived data or chart images in
the git history of the range.
