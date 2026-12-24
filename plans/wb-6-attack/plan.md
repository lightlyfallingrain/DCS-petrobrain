# WB-6 — Wingman attack control

Roadmap: `wingbrain/ROADMAP/WB-6.md`. Context: Petrobrain is a single-player DCS World video-game add-on.
Workflow: non-agentic (self-review only, user direction 2026-12-24). Branch `feature/wb-6-attack` from
`experiment/codex` at `aef514f3`. Mechanism: `wingbrain/research/2026-12-19-wingman-attack-control.md`
(probe flown 2026-12-22). Built on WB-3's goal channel (`plans/wb-3-flight-control/plan.md`).

## Goal

A wingbrain can make its wingman attack one given unit with a chosen weapon, or the first weapon it
carries from a preference order, and knows when the attack is over.

## Decisions Requiring User Input

- **U1 end-of-attack triggers.** **Answered (2026-12-25):** none in WB-6; WB-7 decides speech.
- **U2 dropped order.** **Answered:** the hook logs it; a status channel and "unable" are WB-7's call.
- **U3 live check.** **Answered:** synthetic only.
- **U4 time limit.** **Answered:** none. An attack lasts until the target is dead or gone, or a new goal.
- **U5 named weapon.** **Answered:** a weapon the player names is the only one used, never swapped
  (so a wingman does not attack AAA with a short-range weapon). Not carried → DCS drops the order.
- **U6 burning ends it.** **Answered (2026-12-25):** an attack ends when the target burns, at the
  threshold Petrovich's perception uses (`perception.emitters.FIRE_LIFE_FRACTION_MAX`, life/life0 ≤
  0.765, measured bracket 0.69–0.84), not only at life 0.
- **Design.** **Answered:** approved with U4–U6.

## Design

```mermaid
flowchart LR
  D["POST /debug/wingman {kind: attack, target, weapon?}"] --> Q[(queue)]
  Q --> W["Wingbrain: attack goal; ends it on target burning / dead / gone"]
  W -- "goal, resent each tick" --> C["collector POST /command/wingman: validate"]
  C -- "UDP 127.0.0.1:7807" --> H["mission-start hook: check target, pick weapon from ammo"]
  H -- "resetTask + pushTask AttackUnit" --> DCS[(wingman)]
```

| Layer | Owns |
|---|---|
| Debug API | Test trigger, as WB-3. A `wingman.attack` rule action waits for WB-7, which resolves the target from belief. |
| Wingbrain | Goal `attack`: target unit name, weapon preference list. Ends it (adopts `rejoin`, which resets the task) when the target burns (`perception.emitters.is_burning`, U6), its life ≤ 0, or it is missing from the unit-velocity feed for `WINGMAN_GONE_AFTER_S` (U4: no time limit). |
| Collector | Validates shape and bounds; forwards. |
| Hook (Lua) | Action and one state query: target must exist and not share the wingman's coalition; one weapon listed → that one (U5); several → the first the wingman carries (`getAmmo`), else the first listed; `resetTask` then `pushTask` `AttackUnit` with `unitId = target:getID()` and that weapon's flag. |

**Goal `attack`** fields: `target` (DCS unit name, the export/scripting join key), `weapons` (ordered,
1–3 distinct of `atgm`, `cannon`, `rockets`). A command's `weapon` gives a list of one, used alone (U5); left out, the
body-layer default order `atgm`, `cannon`, `rockets` (research: ATGM and cannon killed a single vehicle,
33 rockets did not).

| Weapon | `weaponType` (flown 2026-12-22) | Counted as carried when `getAmmo` has, count > 0 |
|---|---|---|
| `atgm` | 131072 | `Weapon.Category.MISSILE`, not `MissileCategory.AAM` |
| `cannon` | 805306368 | `Weapon.Category.SHELL` |
| `rockets` | 30720 | `Weapon.Category.ROCKET` |

- **Always an explicit `weaponType`**: without one DCS dropped the order (probe). No ROE or `knowTarget`:
  not needed (probe).
- **Default order only:** fallback to the first listed when nothing classifies as carried: the ammo
  classification is documented, not flown; a wrong classification then costs the preference, not the
  order. A named weapon skips the ammo check.
- **Cancel / replace**: any new goal replaces it (`fly`/`fly_to` `setTask` wipes the task; `hold` and
  `rejoin` reset). Release watchdog unchanged: an attack not resent for 10 s is reset.
- **Burning target**: DCS would keep attacking until life 0; body-layer's `rejoin` resets the task.
  After a kill DCS ends the task itself (probe); the `rejoin` is then harmless.
- **Knowledge bound**: the target id goes to DCS only (WB-6's narrow exception). Burning, death and
  disappearance come from the unit-velocity feed: a burning target is visible to the wingman.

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
   end-of-attack checks, debug view. Tests.
3. Self-review (`review.md`), full suites of both, ask before integrating.

## Verification

- Synthetic: attack end to end to bridged code (stubbed DCS); weapon pick and fallback; friendly/missing
  target refused; named weapon never swapped; bad names rejected at all three layers; end on life ≤ 0 and
  on gone, on burning (not while only damaged), not on time; a new
  goal replaces an attack; separation trigger silent during an attack.
- Live: U3.

## Risks

- Ammo classification unflown for the Mi-24P (fallback limits the damage).
- Rockets missed in the one rocket run; the default order puts them last.
- `attackQty`, direction and altitude not controlled (not flown; out of scope).
- A dropped order (e.g. named weapon not carried) shows only in the hook log; the wingbrain keeps the
  attack goal until the target is dead or gone or a new goal comes (U2, U4).
