"""The MI service (`plans/bl15-mission-start/plan-stage2.md` Stages 1-2):
`store.py` (Stage 1, this package's library half -- the per-key readings
store, no HTTP) and `server.py`/`runs.py` (Stage 2 -- the HTTP surface and
the one-worker-thread run queue). body-layer never imports this package
(module independence) -- the seam is HTTP/JSON."""

from __future__ import annotations
