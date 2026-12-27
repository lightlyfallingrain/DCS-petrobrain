# WB-3 — Wingman flight control

Roadmap: `wingbrain/ROADMAP/WB-3.md`. Context: Petrobrain is a single-player DCS World video-game add-on.
Built on `feature/wb-2-lifecycle` as one combined feature with WB-2 (user, 2026-12-24).
Mechanism: WB-1 (`wingbrain/research/2026-12-18-wingman-flight-control.md`).

## Goal

A wingbrain can make its wingman fly a heading, altitude and speed; fly to a point, then hold there or
rejoin; hold; or rejoin. DCS AI keeps flying formation until told otherwise.

## Decisions Requiring User Input

- **U1 ending a mode.** **Answered (2026-12-24):** fly and hold last until a new command or `rejoin`.
- **U2 fly to a point.** **Answered:** on arrival, hold if the command said so, otherwise rejoin. No
  "next waypoint" mode (replaces the roadmap's "or go on to the next waypoint").
- **U3 triggers.** **Answered:** `wingman.*` rule actions plus a debug-API write for test flights. The
  `wingman` rule role and command gating are WB-4's.
- **U4 altitude.** **Answered:** every action carries its reference, `agl` or `msl`.
- **Design diagram and layer split.** **Answered:** approved as below.

## Design

```mermaid
flowchart LR
  R["rule: wingman.fly / fly_to / hold / rejoin"] --> Q[(queue)]
  D["POST /debug/wingman"] --> Q
  Q --> W["Wingbrain: holds the goal, checks arrival"]
  W -- "goal, resent each tick" --> C["collector POST /command/wingman: validate"]
  C -- "UDP 127.0.0.1:7807" --> H["mission-start hook (Lua): clamp, fixed templates,<br>moves steering point 1.5 km ahead when under 800 m"]
  H -- "setTask / pushTask / resetTask" --> DCS[(wingman)]
```

| Layer | Owns |
|---|---|
| Rule / debug API | *When*: the action and its parameters; optional wingman number, else every wingman. Validates types and input bounds, then only enqueues. |
| Wingbrain (body-layer) | *What*: current goal; fills missing values from its current goal, else the wingman's state; on arrival within `ARRIVAL_RADIUS_M` of a fly-to point switches to hold-at-point or rejoin. |
| Collector | Validates shape and bounds again; forwards to the hook. |
| Hook (Lua) | Action only: WB-1's proven calls; steering loop; clamps by unit category. |

**Goals** (one `goal_id` each; the hook applies a `goal_id` once per wingman):

| Goal | Fields | Hook call |
|---|---|---|
| `fly` | `heading_deg` (true), `speed_kmh`, `altitude_m`, `ref` | `setTask` one-point `Mission` 1.5 km ahead; moved when under 800 m |
| `fly_to` | `x`, `z`, `speed_kmh`, `altitude_m`, `ref`, `then` = `hold`/`rejoin` | `setTask` one-point `Mission` at the point |
| `hold` | `x`, `z` or none (where it is) | `pushTask` `Orbit` at the point, current altitude; speed 0 for a helicopter |
| `rejoin` | – | `resetTask` |

- **Fill rules.** `fly` fields left out keep the current `fly` goal's value, else the wingman's heading,
  speed and altitude (`msl`). `altitude_m` and `ref` come together or not at all. `fly_to` speed and
  altitude default the same way.
- **Heading** is true; body-layer converts it to the theatre's grid with `dcs_coords` at the wingman's
  position, because the hook steers in DCS `x`/`z`.
- **Addressing.** The census adds each member's flight number (its position in the group) and stores
  the group's unit names in the scripting state by that number. A command carries the number and the
  mission `sequence`; only numbers are spliced into bridged code, and the hook drops a command for
  another sequence.
- **Resend.** The wingbrain resends its goal every tick, `rejoin` for 3 ticks. A lost datagram costs a
  tick, not the command.
- **Release.** The hook resets a wingman whose goal has not been resent for 10 s of real time (body-layer
  gone; real time, so time acceleration does not release it) and forgets the goal, so a later resend
  applies it again; and body-layer sends `rejoin` to every commanded wingman when it stops. Either way the
  wingman goes back to formation instead of flying a heading for ever.
- **Clamps (hook, by category).** Helicopter: 40–320 km/h, 10–3,000 m AGL, up to 6,000 m MSL. Aircraft:
  200–1,100 km/h, 50–12,000 m AGL, up to 15,000 m MSL. `agl` → waypoint `alt_type = "RADIO"`, `msl` →
  `"BARO"`.
- **Threads.** Rule actions and the debug API run on other threads and only enqueue; the manager
  drains the queue on the poll thread. Reads from other threads use a snapshot tuple the poll
  replaces whole.

**Where this departs from existing patterns:**
- `POST /debug/wingman` is the first write on body-layer's debug API (read-only until now), because
  wingmen have no spoken command path until WB-4.
- The mission-start hook gains a command listener, because it holds the sequence and the unit table.

## Wire formats

- Census member line: `<unit_name>\t<type>\t<human>\t<number>`.
- Body-layer → collector, `POST /command/wingman`: `{"sequence", "number", "goal_id", "kind", ...goal
  fields}`; integers only, `null` for "not given" where the table allows.
- Collector → hook: the same object plus `"op": "wingman"`.

## Stages

1. **aircraft-layer** (done, 0ed1a276): census number field and unit table; hook listener, goal templates, steering
   loop, release watchdog, clamps; `POST /command/wingman` with validation; `WingmanSender`. Lua tests
   on stubbed controllers; loopback wire tests.
2. **body-layer** (done, 58eb5cf4): goal model and fill rules, arrival switch, command queue, `wingman.*` actions,
   `POST /debug/wingman`, client method, rejoin on stop. Tuning: `ARRIVAL_RADIUS_M`.
3. Self-review PASS (`review.md`); full suites green; ask before integrating.

## Verification

- Synthetic: each goal end to end to the bridged code (stubbed DCS); duplicate `goal_id` ignored; wrong
  sequence dropped; out-of-range clamped; release after 10 s; arrival → hold / rejoin; partial goals
  filled; true → grid heading.
- Live: a debug flight (air start, one AI wingman): fly, fly-to + hold, fly-to + rejoin, hold, rejoin.
  Only if the user agrees to one.

## Risks

- Steering route damage accepted (WB-B1).
- The first steering turn from close formation went the long way round in WB-1 (330°); not fixed here.
- `RADIO` waypoint altitude and `Orbit` for an aircraft are documented, not flown in WB-1.
- A fast aircraft may cross the arrival radius between 1 s ticks; `fly_to … rejoin` still rejoins
  (DCS ends the task at the point), `… hold` would not hold. Helicopters cover under 100 m a tick.
- Every wingman told to fly to the same point converges on it; separation is DCS AI's.
