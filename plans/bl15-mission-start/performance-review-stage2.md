### Performance Review

Batch: BL-15 Stage 2, Stages 1-6 · 050ed4f7..d3c1cfb0 (fast-forwarded from 22c25dd3)

DCS World video game add-on context: this reviews the mission-start/briefing pipeline that lets
Petrovich read a mission file at mission start and brief the player; nothing here controls real
hardware.

### Findings

#### Mission-start Hook scripts (`onSimulationStart`, both resolveTheatre/Qnh/AtmosphereType and
the new `mission_path`/`temp_mission_path` resolution)
- **Location:** `aircraft-layer/dcs-export/petrobrain-mission-start-hook.lua`
- **Risk:** None realistic. Registered only on `onSimulationStart`, no `onSimulationFrame`
  handler exists — fires once per mission (re)start, not per frame/poll. The Stage-0 probe Hook
  (`petrobrain-mission-file-probe-hook.lua`) that walked this question live was an investigation
  throwaway, added and removed within this same range (`94bfbff8`) — not shipped.
- **Action:** MONITOR (no action needed; noted for completeness since the plan's own review
  passes already covered this).

#### Mission file read + SHA-256 key computation on mission start
- **Location:** `aircraft-layer/src/collector/mission_file.py` `compute_mission_file_result`,
  called from `collector/mission_start_receiver.py:_handle_datagram`
- **Risk:** Reads up to two files capped at 100 MB each (temp copy + original, when the original
  is also readable) and computes SHA-256 over up to three zip entries from each — real work, not
  O(1). The concern this would raise on a hot path is it blocking telemetry/world-object polling.
  Verified it does not: `MissionStartReceiver.serve_forever` runs on its own dedicated background
  thread (`collector/__main__.py:286-294`), separate from the telemetry collector thread and the
  API server thread. A mission start is a rare event (once per mission (re)start), so even a
  worst-case 100 MB read + double zip-entry hash costs nothing the project's "minutes not hours"
  or "no per-request allocation on hot paths" rules were written to guard against — this is a
  one-shot, not a request.
- **Action:** MONITOR. If a future mission ever approaches the 100 MB cap in practice (current
  measured sample is 16 MB), reading the original file twice (once to hash, already-read temp
  copy reused only as fallback) is still bounded and isolated from any hot path — no action
  needed now.

#### `GET /mission_start/miz` serving
- **Location:** `aircraft-layer/src/api/server.py:_handle_mission_start_miz`
- **Risk:** None. Serves already-cached bytes from `MissionFileCache` — no re-read, no
  re-hashing, no per-request allocation beyond the response write. Called once per mission start
  by MI's route-fetch worker, not per poll.
- **Action:** MONITOR (no finding).

#### `MissionInterpreterClient` (body-layer's MI seam)
- **Location:** `body-layer/src/mission_reading_client.py`
- **Risk:** None realistic. `ensure_route`/`request_full`/`cancel`/`finish_without_answers` are
  all fire-and-forget, each starting at most one background worker thread per key (guarded
  against duplicate workers for the same key). All actual HTTP calls (`urllib.request`, 5 s
  timeout) happen on those background threads, never on the poll thread. `drain_results()` — the
  one method called every poll (`body.py:_advance_mission_briefing`) — is non-blocking: it
  swaps a `deque` under a lock and returns at most "one of each kind," cost O(items deposited
  since the previous drain), which in practice is 0 or 1 per poll. Matches `BrainLayerClient`'s
  already-reviewed shape (`project_body_layer_poll_loop_serial_unpooled_gets` memory, a
  pre-existing pattern this does not add to).
- **Action:** MONITOR (no finding).

#### `advance_briefing_state` / `_advance_mission_briefing` (body-layer per-poll)
- **Location:** `body-layer/src/belief/briefing.py:advance_briefing_state`,
  `body-layer/src/body.py:_advance_mission_briefing`
- **Risk:** None realistic. `advance_briefing_state` is pure, no I/O, called unconditionally every
  poll; a quiet poll (`route_result`/`status_result` both `None`) is "a near no-op" by its own
  docstring (give-up timer check only). `mission_reading_from_full_reading` — the one path that
  does real parsing — only runs on a `"done"` status transition (once per mission's full MI run,
  not per poll). `_advance_mission_briefing` rebuilds `MissionPhaseTracker` only when the loaded
  reading's `route`/`phases` tuples actually changed (equality-gated, and the tuples themselves
  are "at most a few dozen points/phases" per that function's own docstring) — the equality check
  itself runs every poll but over small tuples, negligible.
- **Action:** MONITOR (no finding).

#### Mission-interpreter service (`route_read.py`, `store.py`, `runs.py`, `server.py`)
- **Location:** `mission-interpreter/src/runtime/route_read.py`,
  `mission-interpreter/src/service/{store,runs,server}.py`
- **Risk:** None realistic for this phase — this is explicitly an offline, on-request service, not
  a hot path or whole-theatre batch pipeline. `read_route` parses one `.miz` synchronously inside
  `PUT /missions/{key}` ("seconds, no model, no world-model call" per its own docstring), but the
  service uses `ThreadingHTTPServer` (confirmed, `service/server.py`), so this cannot block a
  concurrent `GET /readings/{key}` status poll from body-layer — each request gets its own thread.
  `RunManager` uses a single FIFO worker thread for full runs, one run in flight at a time,
  idempotent per key (`has_reading`/in-memory record both checked before queuing) — correctly
  prevents duplicate runs for the same mission, no batching concern since there is exactly one
  mission in flight at a time in single-player.
- **Action:** MONITOR (no finding).

#### World-model multi-theatre connection cache
- **Location:** `world-model/src/api/server.py:_TheatreConnectionCache`
- **Risk:** Theoretical only at this project's scale. Connections are opened lazily (only for a
  theatre actually requested) and cached indefinitely with no eviction — an unbounded dict keyed
  by theatre string. For a single-player, LAN-only hobby project where a body-layer process
  realistically touches at most a handful of theatres per run (and the set of DCS theatres that
  exist at all is small, enumerable via `coordinates.projections.THEATRE_PROJECTIONS`), this never
  grows large enough to matter. Each `sqlite3.connect(..., mode=ro)` is file-backed, not an
  in-memory load of the whole store, so "several theatres loaded at once" does not mean several
  theatres' data held in RAM — just a handful of open read-only file handles.
- **Action:** MONITOR. No action needed now; would only become real if this server ever ran
  long-lived across many theatre switches in one process (not this project's usage pattern).

### Verdict
APPROVED
