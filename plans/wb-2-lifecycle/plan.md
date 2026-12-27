# WB-2 — Wingbrain lifecycle: one per AI wingman

Roadmap: `wingbrain/ROADMAP/WB-2.md`. Context: Petrobrain is a single-player DCS World video-game add-on.

## Goal

At mission start, find the AI wingmen in the player's group and start one wingbrain for each. Stop
them at mission end, or when their wingman is gone. A flight of one starts nothing.

## Scope / non-scope

- In: roster, start/stop, each wingbrain holding its wingman's identity and state, logging.
- Out: flying the wingman (`WB-3`), belief (`WB-5`), radio, commands, mixed-type behaviour.

## Decisions Requiring User Input

All **Answered** 2026-12-23: approved as recommended.

- **U1 (settles D1): where it runs.** **Answered:** inside body-layer's process, as one plain object
  per wingman, ticked from body-layer's loop. No threads and no separate service.
  - Rationale: rules (`BL-17`), belief, the aircraft client and speech are already in that process;
    0–3 wingmen are cheap; every command goes through one bridge. Python's GIL means threads add
    locking without parallelism. The brain stays asynchronous as it is.
  - **Isolation rule:** each wingbrain owns all of its mutable state. Nothing mutable is shared with
    Petrovich or the other wingbrains. Inputs arrive as read-only snapshots (world objects, mission
    understanding, later the LOS cache); outputs leave as messages. Later own belief and perception
    (`WB-10`, `WB-11`) are new instances of the existing classes inside the wingbrain.
  - **Own tick rate:** start at 1 Hz, staggered, separate from Petrovich's loop and tick budget.
  - **Escape path:** under measured CPU pressure, one worker process per wingbrain behind a queue,
    not threads. The isolation rule keeps that a wrapper, not a redesign.
- **U2: code location.** **Answered:** `body-layer/src/wingbrain/`. `wingbrain/` keeps the roadmap
  and research. No second in-process import exception.
- **U3: mission end signal.** **Answered:** add `onSimulationStop` to the existing mission-start
  hook and receiver, as a stop event with the same sequence. A new mission start or link loss also
  stops all wingbrains.
- **U4: which members count.** **Answered:** only AI units in the player's group (human clients
  skipped). A different aircraft type still gets a wingbrain, with its type recorded.

## Design: reuse first

- **Roster:** a live census through the existing mission-scripting bridge (player unit → group →
  other units: name, id, type), the census `WB-1`'s probe ran. DCS is authoritative, not the
  mission file.
- **Wingman state** (the new telemetry source `X-B21` named): no new feed. Join
  `LoGetWorldObjects` (position, heading, altitude) with the mission-telemetry hook's per-unit
  velocity and life, by unit name.
- **Mission start:** hangs off body-layer's existing mission-start sequence and its
  awaiting-aircraft latch; the census runs once the player's aircraft exists.

## Stage 1 findings (self-review, from code and flown logs; no probe flight needed)

| Question | Answer | Evidence |
|---|---|---|
| Bridge path for a one-shot census | Hook calls `net.dostring_in("scripting", ...)` synchronously and pushes the result over UDP, as the mission-start hook already does. No request from body-layer. | `petrobrain-mission-start-hook.lua`, `petrobrain-mission-telemetry-hook.lua` |
| Player's group populated at start? | Yes, by the first `onSimulationFrame` after `onSimulationStart` (0.3 s later, model time 0, player still in the briefing). The census retries each second anyway, so a later slot pick is covered. | `win-mac-sync/from-windows/dcs2.log:1102` (`world.getPlayer()` gives `Rotary-2-1` on poll 1) |
| `onSimulationStop` on exit and restart? | Fires before every restart: 10 of 10 restarts in one session show `Stop`, then `Start` 10-100 s later. | `win-mac-sync/from-windows/dcs.crew-behaviour-sortie.log` (`PetrobrainMissionTelemetry`) |
| World-object names = `Unit:getName()`? | Yes. 50/50 units and 94/94 statics join by name, no nil or duplicate names. | `aircraft-layer/research/2026-10-06-unit-id-join-results.md` |

## Design detail

```mermaid
flowchart LR
  H[mission-start hook] -- "start (unchanged)<br>roster / stop, same sequence" --> R[MissionStartReceiver :7799]
  R --> C1[MissionStartCache] --> E1["GET /mission_start/latest"]
  R --> C2[FlightRosterCache] --> E2["GET /flight_roster/latest"]
  E2 --> M[WingbrainManager in body-layer poll loop]
  WO["GET /world_objects/latest<br>GET /unit_velocity/latest"] --> M
  M --> W1[Wingbrain 1] & W2[Wingbrain n]
```

- **Wire:** datagrams with no `kind` stay mission-start events. New: `{"kind":"roster","sequence":n,
  "player_unit":"...","members":[{"unit_name","type","human"}]}` and `{"kind":"stop","sequence":n}`.
  The hook sends every other group member; body-layer keeps only AI ones (U4).
- **Census:** fixed-string bridge code, retried at 1 s from `onSimulationFrame` until it answers or the
  mission stops. A flight of one sends a roster with no members.
- **Collector:** `FlightRosterCache` holds the latest roster or stop state; the collector applies no rules.
- **Body-layer:** `WingbrainManager.poll()` once per crew poll, after the mission-start check. The roster
  it wants is the cached one only when its `sequence` equals body-layer's current mission sequence and
  its phase is not `stop`; anything else, or a lost link, means no wingbrains. The manager fetches world
  objects and unit velocity only while a wingbrain exists, and hands each wingbrain read-only snapshots.
- **Wingbrain:** the unit's identity plus a frozen `WingmanState` (lat/lon, altitude, true heading, velocity,
  speed, life, model time), joined by `unit_name`. Missing from the velocity feed while that feed is fresh,
  or life at 0, for `WINGMAN_GONE_AFTER_S` means gone: stopped. Its own tick clock: 1 Hz, offset by index.

## Stages

1. ~~Investigator~~: done, see findings. Stages 2-3 done (`5c64614c`, `e31323a7`); self-review `review.md`.
2. **aircraft-layer:** hook census/stop, `FlightRosterState` schema, receiver dispatch, cache,
   `GET /flight_roster/latest`. Lua syntax check, loopback wire tests.
3. **body-layer:** client method, `wingbrain` package (`Wingbrain`, `WingmanState`, `WingbrainManager`),
   wired into the crew poll loop and mission reset.
4. Self-review; full suites; ask the user before integrating without independent review.

## Verification

- Synthetic census and feeds: flight of one, 1–3 wingmen, wingman killed, restart, link loss,
  stop event. Touched subprojects' full suites at DoD.
- No live check required unless the user asks for one.

## Risks

- Late-activated or respawned group members after the census are not picked up (out of scope).
