# WB-6 — Wingman attack control

Roadmap: `wingbrain/ROADMAP/WB-6.md`. Context: Petrobrain is a single-player DCS World video-game add-on.
Workflow: non-agentic (self-review only, user direction 2026-12-24). Branch `feature/wb-6-attack` from
`experiment/codex` at `aef514f3`. Mechanism: `wingbrain/research/2026-12-19-wingman-attack-control.md`
(probe flown 2026-12-22). Built on WB-3's goal channel (`plans/wb-3-flight-control/plan.md`).

## Goal

A wingbrain can make its wingman attack one given unit with a chosen weapon, or the first weapon it
carries from a preference order, and knows when the attack is over.

## Decisions Requiring User Input

- **U1 end-of-attack triggers.** Add `wingman-target-destroyed` / `wingman-attack-ended` rule
  triggers now, or leave speech about attacks to WB-7? *Recommended: WB-7.*
- **U2 dropped order.** DCS drops an order it will not fly (`hasTask` false within 2 s); the hook can
  see that, body-layer cannot. Add a hook → collector → body-layer status channel now, or log it in the
  hook and leave "unable" to WB-7? *Recommended: log now, WB-7 decides.*
- **U3 live check.** One debug flight (air start, one AI wingman, two enemy vehicles): attack with ATGM,
  with default weapons, cancel by rejoin. Only if you want one.

## Design

```mermaid
flowchart LR
  D["POST /debug/wingman {kind: attack, target, weapon?}"] --> Q[(queue)]
  Q --> W["Wingbrain: attack goal; ends it on target dead / gone / time limit"]
  W -- "goal, resent each tick" --> C["collector POST /command/wingman: validate"]
  C -- "UDP 127.0.0.1:7807" --> H["mission-start hook: check target, pick weapon from ammo"]
  H -- "resetTask + pushTask AttackUnit" --> DCS[(wingman)]
```

| Layer | Owns |
|---|---|
| Debug API | Test trigger, as WB-3. A `wingman.attack` rule action waits for WB-7, which resolves the target from belief. |
| Wingbrain | Goal `attack`: target unit name, weapon preference list. Ends it (adopts `rejoin`) when the target's life ≤ 0, the target is missing from the unit-velocity feed for `WINGMAN_GONE_AFTER_S`, or `ATTACK_TIME_LIMIT_S` of model time passed. |
| Collector | Validates shape and bounds; forwards. |
| Hook (Lua) | Action and one state query: target must exist and not share the wingman's coalition; takes the first listed weapon the wingman carries (`getAmmo`), else the first listed; `resetTask` then `pushTask` `AttackUnit` with `unitId = target:getID()` and that weapon's flag. |

**Goal `attack`** fields: `target` (DCS unit name, the export/scripting join key), `weapons` (ordered,
1–3 distinct of `atgm`, `cannon`, `rockets`). A command's `weapon` gives a list of one; left out, the
body-layer default order `atgm`, `cannon`, `rockets` (research: ATGM and cannon killed a single vehicle,
33 rockets did not).

| Weapon | `weaponType` (flown 2026-12-22) | Counted as carried when `getAmmo` has, count > 0 |
|---|---|---|
| `atgm` | 131072 | `Weapon.Category.MISSILE`, not `MissileCategory.AAM` |
| `cannon` | 805306368 | `Weapon.Category.SHELL` |
| `rockets` | 30720 | `Weapon.Category.ROCKET` |

- **Always an explicit `weaponType`**: without one DCS dropped the order (probe). No ROE or `knowTarget`:
  not needed (probe).
- **Fallback to the first listed** when nothing classifies as carried: the ammo classification is
  documented, not flown; a wrong classification then costs the preference, not the order.
- **Cancel / replace**: any new goal replaces it (`fly`/`fly_to` `setTask` wipes the task; `hold` and
  `rejoin` reset). Release watchdog unchanged: an attack not resent for 10 s is reset.
- **After a kill** DCS ends the task and the wingman rejoins by itself (probe); body-layer's `rejoin`
  then is a harmless `resetTask`.
- **Knowledge bound**: the target id goes to DCS only (WB-6's narrow exception). Target death and
  disappearance come from the unit-velocity feed, so the wingbrain stops when DCS's AI stops.

**Where this departs from existing patterns:** the attack chunk splices one string, the target name,
with Lua `%q` (made for safe read-back), after the hook checks it is a string of 1–128 characters with
no control characters. WB-3 spliced only integers. Body-layer and collector check the same bounds.

## Wire formats

- Body-layer → collector: `{"sequence", "number", "goal_id", "kind": "attack", "target": "<name>",
  "weapons": ["atgm", ...]}`. Collector → hook: the same plus `"op": "wingman"`.

## Stages

1. **aircraft-layer**: schema `attack` (target, weapons); hook `ATTACK_BODY`, input checks, weapon flag
   map, `%q` splice. Lua tests on stubbed controllers (target missing, friendly, ammo pick, fallback,
   hostile name rejected); schema and loopback tests.
2. **body-layer**: command/goal `attack`, `parse_command` checks, default order, outgoing message,
   end-of-attack checks, tuning `ATTACK_TIME_LIMIT_S` (180 s, 30–900 s), debug view. Tests.
3. Self-review (`review.md`), full suites of both, ask before integrating.

## Verification

- Synthetic: attack end to end to bridged code (stubbed DCS); weapon pick and fallback; friendly/missing
  target refused; bad names rejected at all three layers; end on life ≤ 0, on gone, on time limit; a new
  goal replaces an attack; separation trigger silent during an attack.
- Live: U3.

## Risks

- Ammo classification unflown for the Mi-24P (fallback limits the damage).
- Rockets missed in the one rocket run; the default order puts them last.
- `attackQty`, direction and altitude not controlled (not flown; out of scope).
- A dropped order shows only in the hook log until U2's channel exists; the time limit ends the goal.
