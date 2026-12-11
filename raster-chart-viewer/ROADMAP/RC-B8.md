# RC-B8 — `_read_json_body`'s exception handling misses `RecursionError` on deeply nested JSON

- [ ] **RC-B8 — Any `POST`/`PUT` route that parses a JSON body (`POST .../marks`,
  `POST .../clicks`, `PUT .../results`) can be crashed to an uncaught exception by a small,
  well-under-the-size-cap body that nests brackets past Python's default recursion limit.**
  #status/open

  **Found during Security deep analysis (Mode 2) of `raster-chart-viewer` RC-4 Stages 2.1-2.3,
  2026-12-11** (`plans/hq-chart-layers/security-stage2-1-3.md`, Finding 1). Reproduced live
  against a scratch copy of the server (not the live state dir). Not a blocker -- same risk class
  as `[[RC-B1]]`, reproduced and confirmed low-impact, not filed as a Required Fix.

  `server.py`'s `_read_json_body` does:
  ```python
  try:
      return json.loads(raw_body or b"{}", parse_constant=_reject_json_constants)
  except (json.JSONDecodeError, ValueError) as exc:
      self._respond_json(400, {"error": f"invalid JSON body: {exc}"})
      return None
  ```
  `json.loads`'s recursive-descent parser raises `RecursionError` (a `RuntimeError` subclass, not
  a `ValueError`) once the nesting depth of a JSON array/object exceeds the interpreter's
  recursion limit (1000 by default). A body of `"[" * 100000 + "]" * 100000` -- 200,000 bytes,
  comfortably under every cap in this subproject (`sheets.BODY_MAX_BYTES` 256 KiB,
  `calibration.RESULTS_BODY_MAX_BYTES` 2 MiB) -- triggers it. `except (json.JSONDecodeError,
  ValueError)` does not catch `RecursionError`, so it propagates out of `do_POST`/`do_PUT`
  uncaught.

  **Reproduced directly**, 2026-12-11, against a standalone instance on a scratch copy of
  `state/` (never the live server on port 18740): `POST
  http://127.0.0.1:45288/api/v1/calibration/Syria/32m/clicks` with that body produced
  `RecursionError: maximum recursion depth exceeded while decoding a JSON array from a unicode
  string` in the server's stderr log, from inside `json.loads` itself (before
  `parse_click_request` or `parse_results` ever run -- those modules' own validators are plain
  iterative loops with no recursion-depth exposure of their own). `http.server.
  ThreadingHTTPServer`'s per-thread `handle_error` catches it at the top, same as `[[RC-B1]]`: a
  traceback to stderr, the one request's connection dropped, every other connection and the server
  itself unaffected -- confirmed by a `GET /terrains` immediately afterward on the same server
  instance succeeding normally.

  This is the same shared `_read_json_body` every POST/PUT route in this subproject goes through,
  so it also covers `sheets.py`'s pre-existing `POST .../sheets`, `.../marks` and
  `.../publish` (Stage 3, never previously reviewed) -- not only the three routes RC-4 Stage
  2.1-2.3 added.

  **Why this is filed, not fixed in-line or blocked on:** reachable by any LAN peer with zero
  prerequisites (no valid terrain/tier or sheet id needed -- `json.loads` runs before any of those
  lookups), trivial to trigger with an ordinary HTTP client, matching the "infected machine on the
  LAN scanning ports" case the project's security threat model names. But the impact is bounded to
  log noise and one dropped connection per attempt -- no crash, no data exposure, no partial write
  (the body is never stored before the exception), no persistent effect. Risk matrix:
  **probability medium** (trivial to trigger, no special knowledge needed, same shape as
  `[[RC-B1]]`), **impact low** (one request fails uncleanly at the interpreter level; service and
  every other connection stay healthy).

  **Recommended fix** (cheap, one place fixes every route): add `RecursionError` to the `except`
  tuple in `_read_json_body`, same 400 response. A regression test posting a deeply nested body
  (a few thousand levels is enough, well under any size cap) to any one JSON route is enough to
  cover all of them, since they share this one function.
