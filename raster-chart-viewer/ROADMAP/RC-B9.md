# RC-B9 — No read timeout on the HTTP request/body socket; a lying `Content-Length` wedges a thread

- [ ] **RC-B9 — `RasterChartViewerHandler` sets no `timeout`, so a client that opens a connection
  and sends an incomplete request line, incomplete headers, or a `Content-Length` larger than the
  bytes it actually sends blocks that server thread indefinitely (until the client closes or the
  OS-level TCP timeout fires, which is typically much longer than any sane request).**
  #status/open

  **Found during Security deep analysis (Mode 2) of `raster-chart-viewer` RC-4 Stages 2.1-2.3,
  2026-12-11** (`plans/hq-chart-layers/security-stage2-1-3.md`, Finding 2). Not filed as a
  Required Fix for this batch -- pre-existing to Stage 1 (every route goes through the same
  `BaseHTTPRequestHandler`/`ThreadingHTTPServer` pair), never previously reviewed (no Security
  pass exists yet for RC-1/3/4 Stage 1/3/4), and this batch's own new routes did not change the
  underlying handler class.

  **Reproduced directly**, 2026-12-11, against a standalone instance on a scratch copy of
  `state/` (never the live server): a raw socket `POST` with `Content-Length: <body+10000>` but
  only `<body>` bytes actually sent, followed by no further data, left `self.rfile.read(length)`
  inside `_read_json_body` blocked -- the client-side read timed out after 5 s with no response,
  while the server process was still alive and responsive to other connections throughout.

  `http.server.BaseHTTPRequestHandler`/`socketserver.ThreadingMixIn` spawn one OS thread per
  accepted connection and never set a `timeout` class attribute on this handler, so neither
  `rfile.readline()` (parsing the request line and headers) nor `rfile.read(length)` (the body)
  has any time bound of its own -- only the underlying TCP stack's own (much longer, OS-default)
  timeouts eventually reclaim the thread. A LAN host opening many such connections (the "infected
  machine scanning ports" case the project's threat model names) can hold a thread per connection
  for a long time at very low cost to itself. `ThreadingHTTPServer` has no cap on concurrent
  threads either, so this scales with however many connections the attacker opens.

  **Risk matrix: probability low-medium** (needs a deliberate script, not just a port scan, but no
  special knowledge or valid terrain/tier/sheet id), **impact low-medium** (resource exhaustion --
  server threads/memory, not data exposure or corruption -- on a single-user LAN tool normally
  reached by one browser and one offline tool; a sustained attack could make the viewer
  unresponsive to its one real user until the attacker stops or the process is restarted).

  **Recommended fix** (cheap): set a `timeout` class attribute on `RasterChartViewerHandler` (a
  Python stdlib handler reads this during `setup()`/`handle_one_request()` and aborts the
  connection past it) -- a few seconds is ample for every route here, all of which are small JSON
  bodies or already-composed tile bytes. No design change, no new dependency.
