---
name: bl15-mission-start-pipeline-isolation
description: BL-15 Stage 2's mission-file read/hash/serve chain (collector Hook -> MissionFileCache -> MI's ThreadingHTTPServer -> briefing poll) — where each piece runs and why none of it is a hot-path risk
metadata:
  type: project
---

Reviewed 2026-12-05 (`plans/bl15-mission-start/performance-review-stage2.md`,
050ed4f7..d3c1cfb0). Mapped where each stage of the new mission-file pipeline actually executes,
since the names alone (reading a `.miz`, hashing zip entries, a "service") suggest hot-path risk
that isn't real here:

- **`aircraft-layer/src/collector/mission_file.py`'s `compute_mission_file_result`** (reads up to
  two files capped at 100 MB, SHA-256 over up to 3 zip entries each) runs inside
  `MissionStartReceiver._handle_datagram`, which runs on its **own dedicated background thread**
  (`collector/__main__.py`), separate from the telemetry collector and API threads. Mission start
  fires once per mission (re)start, never per poll/frame — this is a one-shot, not a request.
- **`mission-interpreter/src/service/server.py` uses `ThreadingHTTPServer`**, not a single-
  threaded `HTTPServer` — `PUT /missions/{key}`'s synchronous `read_route` call ("seconds, no
  model, no world-model call" per its own docstring) cannot block a concurrent `GET
  /readings/{key}` status poll; each request gets its own thread. `RunManager`'s own full-run
  worker is a single FIFO thread (one run at a time, idempotent per key) — correct for
  single-player, not a batching concern.
- **`body-layer/src/mission_reading_client.py`** mirrors `brain_client.BrainLayerClient`'s
  shape: every real HTTP call happens on a background worker thread per concern (route fetch, full
  run+poll); `drain_results()` — the one method called every poll — is non-blocking, O(items
  since last drain), typically 0-1.
- **`world-model/src/api/server.py`'s `_TheatreConnectionCache`** opens theatre sqlite connections
  lazily, caches with no eviction — unbounded in principle, but each is a read-only file-backed
  connection (not an in-RAM load), and a single-player process only ever touches a handful of
  theatres. Flagged MONITOR, not NOW — would only matter for a long-lived process switching many
  theatres, not this project's usage pattern.

General lesson for next review in this area: when a mission-start/briefing-shaped PR touches
"reads a file"/"hashes something"/"a service," check **which thread it runs on** before assuming
hot-path risk — this codebase's convention is consistently to isolate exactly this kind of
one-shot work onto its own receiver thread or a `ThreadingHTTPServer`, and three separate pieces
of this batch all followed that convention correctly.
