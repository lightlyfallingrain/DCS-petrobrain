---
name: http-server-tests-need-serve-forever-thread
description: a BaseHTTPRequestHandler-style server's open() only binds/listens -- a test that calls open() (or enters it as a context manager) and then makes an HTTP request from the same process will hang forever unless a background thread also calls serve_forever()
type: feedback
---

Every stdlib-`http.server`-based server in this codebase (`brain-layer`'s `BrainLayerServer`,
`world-model`'s `WorldModelAPIServer`, the MI service's `MissionInterpreterServer`) splits `open()`
(bind + listen, returns immediately) from `serve_forever()` (blocks, actually dispatches requests).
`with server: ...` only calls `open()`. A test fixture that does `with server: yield url` and then
has the test make an `urllib.request` call against that URL will hang (no timeout, no error) because
nothing is ever calling `accept()`/dispatching the connection.

**Why this cost a full 120s background-task timeout to diagnose**: the symptom (every test in the
file hangs, even the trivial `/health` one) looks identical to many other causes (a blocked worker
thread, a real network call with no fake server, an infinite loop) and gives zero output to
distinguish them.

**How to apply**: whenever writing an in-process HTTP server test for one of these classes, always
start a `threading.Thread(target=server.serve_forever, daemon=True)` and `.start()` it right after
`open()` (or right after entering the `with` block) -- `brain-layer/tests/test_server.py` and
`world-model/tests/test_api.py` already do this; copy the shape rather than re-deriving it. If a
fixture using `with server:` alone passed review once, it was almost certainly never actually
exercised end-to-end (e.g. only unit-tested the handler function directly) -- don't assume the
pattern is safe to skip because it compiles.
