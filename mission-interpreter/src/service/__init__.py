"""The MI service: `store.py` (this package's library half -- the per-key
readings store, no HTTP) and `server.py`/`runs.py` (the HTTP surface and
the one-worker-thread run queue). body-layer never imports this package
(module independence) -- the seam is HTTP/JSON."""

from __future__ import annotations
