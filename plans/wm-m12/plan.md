# WM-M12 — gather elevation and terrain type in flight, end to end

Petrobrain is a single-player DCS World video game add-on; nothing controls real hardware.
Roadmap: `world-model/ROADMAP/WM-M12.md`. Architecture and decisions U1–U6: [WM-B21 plan](../wm-b21/plan.md).
Branch `feature/wm-b21` (M12's roadmap entry and design live there). Workflow: non-agentic, self-review.

## Decisions

- **M1 — Answered (user, 2026-12-28): start before P1.** Call size and rate are bounded tuning values
  with provisional defaults; P1 retunes them.
- **M2 — Answered (user, 2026-12-28): the gather queue** (restates U6):
  - squares that need data form a queue; squares ahead have priority;
  - a square the player has moved far from drops out unfetched and re-enters when the player is near
    it again;
  - a square already in world-model data is never fetched, so it costs no frames.
- **M3 — Answered (user, 2026-12-28): cold start first.** A mission normally starts cold on the ground
  at zero speed, and take-off takes at least about 5 min. Gathering starts with the player's own cell.
- **M4 — Answered (user, 2026-12-28): throttle by snail depth, built before P1, P1 tunes.** When
  requests take too long (for example over a large city), ask one snail depth deeper: a 410 m part
  holds 9x fewer points than its 1.23 km leaf, so one call is shorter. See Throttle below.

## Queue (planner)

```
every gather tick (world-model, ~1 Hz):
  ownship x,z,hdg,TAS ──►  candidates = leaf cells (depth 4, 1.23 km) with centre ≤ R of ownship
                            minus cells already asked for (with data or empty)
                       ──►  order: hierarchical, depth 1 → 4; at each level the cell holding the
                            lead point first, then ahead-weighted distance
                       ──►  head of queue → one gather request
```

- The queue is recomputed from position and coverage each tick, so "drop when far" and "back in when
  near" need no stored state: a cell beyond R is simply not a candidate.
- Lead point, at every depth: where ownship will be in 60 s at its true airspeed, at most 5 km ahead.
  - Parked (M3): lead 0, so the player's own cell comes first, then its neighbours. About 300 cells
    (a radius of about 10 km) are stored before take-off.
  - In flight (M2): about 4.2 km ahead at 250 km/h, so data ahead is stored before the aircraft
    arrives, and the next depth-1 cell starts as the player nears its edge (U2/U3). If the queue
    were centred on ownship, it would finish the aircraft's own cell, behind it included, first.
- Ahead weighting, only at or above 15 m/s (above taxi speed): `distance × (2 − cos(angle off the
  nose))`, so ahead ×1, abeam ×2, behind ×3. Below that speed: plain distance, because a parked
  heading says nothing about where the aircraft will fly.
- Provisional tuning: R = 20 km, lead 60 s capped at 5 km, leaf depth 4, one request per second.
  Lua caps a call at 256 points (a depth-4 cell holds about 152).

## Throttle

```
answer ──► bridge_call_ms (one DCS frame)
whole leaves  ── 2 answers in a row over budget (2 ms) ─────────────────────────►  leaf parts (depth 5)
leaf parts    ── 3 answers in a row: ms/point × leaf points ≤ 75 % of budget ──►  whole leaves
```

- Depth 5 is the floor: a depth-6 cell holds about 2 points.
- A leaf is done when it, or all nine of its parts, is stored. A leaf with some parts stored is
  always finished in parts. `cell_coverage` keys hold cells of either depth; no schema change.
- Timeouts do not count. Request size bounds one stutter; `--interval-s` bounds the share of frames.
- Budget: `--frame-budget-ms` (0.5–20 ms, default 2 ms); counts and ratio in `gather/throttle.py`.

## Interfaces

- **Lattice and membership** (dcs-coords): lattice points are multiples of 100 m in DCS x/z. A point
  belongs to a snail cell if its own natural UTM zone matches the cell's and its UTM position lies in
  the cell's UTM square. Cells therefore partition the lattice exactly, including at zone edges.
- **Request** (world-model → collector → hook): `{"seq", "runs": [[ix, iz0, n], ...]}`, lattice
  indices (×100 m). Each run is a contiguous z stretch on one lattice x. At most 32 runs and 256
  points, validated in both the collector and Lua. The Lua splice is a fixed-shape `%d` template.
- **Hook**: serves at most one pending request per `GATHER_MIN_INTERVAL_S` (0.25 s floor, set in
  Lua). It is a separate `dostring_in` call from the 1 Hz LOS poll. Raw `land.getHeight` and
  `land.getSurfaceType` only. It answers `{"gather": "<seq>|<theatre>|h,s;h,s;...", "bridge_call_ms"}`
  to the LOS receiver port. A failed point answers an empty token, never a guess. `<theatre>` is
  `env.mission.theatre` read in the same call (letters, digits, `_`; empty when unreadable).
- **Collector**: `POST /command/gather` and `GET /gather/latest` (the latest answer, with
  `bridge_call_ms` and receipt time).
- **world-model gatherer**: its own process (`python -m gather`), so the API stays read-only. It reads
  theatre from `/mission_start/latest` and ownship from `/telemetry/latest`, then sends, awaits the
  answer by `seq` (timeout, then drop), and ingests. An answer whose theatre is not the store's (the
  mission switched after planning, or unreadable) is discarded: no samples, no coverage.
- **Probe store**: `PROBE_SCHEMA_VERSION` 2 adds `cell_coverage(kind, cell, status, updated_at)`. A
  version-1 store migrates by creating that table. Elevation and `surface_type` samples go into the
  existing 100 m grids. A cell is marked covered only if every point answered; otherwise it stays
  queued. The gatherer opens the store with theatre from the mission and does not need a base store.
- **Readers**: the world-model API (multi-theatre mode) passes each theatre's probe store to
  `describe_position`, which already prefers probe data. body-layer is unchanged: nothing there reads
  elevation or surface type from `describe_position` (`elevation_at` has no caller).
- **Run**: `run-scripts/run-world-model-gather.sh`, launcher service `world-gather` (Mac).
- **Debug trace** (user, 2026-12-28): `--gather-log` JSONL, on in the run script at
  `world-model/logs/gather.jsonl`. Records and fields: `gather/trace.py`. The Hook logs each call's
  bridge time to `dcs.log` (`PetrobrainLineOfSight`, `gather:`).

## Stages

| # | Stage | Checks |
|---|---|---|
| S1 | dcs-coords: cell UTM bounds, lattice membership, leaf enumeration | partition tests: every point in one cell, including a zone edge |
| S2 | aircraft-layer: hook `gather` op, receiver dispatch, `/command/gather`, `/gather/latest` | template `%d` count, stubbed LuaJIT run, loopback wire tests, bounds |
| S3 | world-model: schema v2, planner, ingest, gatherer process | planner rules M2 (ahead first, drop beyond R, covered skipped), fake-collector loop test |
| S4 | readers: API probe path per theatre, run script, launcher | describe answers from gathered cells; full suites of touched subprojects |
| S5 | throttle (M4): leaf parts one depth deeper while calls are slow | throttle switch rules; loop asks parts when slow, finishes a split leaf in parts, never re-asks a finished leaf |

## Out of scope

Ridges, settlements, roads, airfields (WM-M13–M15); describe without a base store (WM-M16).
