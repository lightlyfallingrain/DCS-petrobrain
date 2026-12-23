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

## Stages

1. **Investigator:** the bridge request/reply path for a one-shot census; whether the player's
   group is populated at `onSimulationStart` or only once the slot is taken; whether
   `onSimulationStop` fires on exit and restart; whether world-object names match
   `Unit:getName()`. Code and docs first; one probe flight only if needed.
2. **aircraft-layer:** census and stop events. Schema, receiver and `GET` endpoint, following the
   mission-start pattern. Lua syntax checks, loopback wire tests.
3. **body-layer:** `wingbrain` package with `Roster`, `Wingbrain` (state from the joined feeds,
   stale/lost detection) and a lifecycle manager wired into mission start, reset and stop.
4. Reviewer; Performance & Security once over the branch; DoD; merge into experiment/codex.

## Verification

- Synthetic census and feeds: flight of one, 1–3 wingmen, wingman killed, restart, link loss,
  stop event. Touched subprojects' full suites at DoD.
- No live check required unless the user asks for one.

## Risks

- The census timing at mission start is unproven (Stage 1 settles it).
- World-object and scripting unit names may differ; the join depends on them matching.
