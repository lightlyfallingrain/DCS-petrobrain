---
name: reference_dcs_controller_task_api
description: DCS scripting Controller/Task API facts for commanding AI units (group vs unit control, setSpeed/setAltitude, Orbit/Follow/Escort/Mission tasks, no runtime group split, AttackUnit/AttackGroup/EngageUnit/EngageTargets/FireAtPoint/Bombing, Weapon.flag values, ROE, popTask/hasTask/resetTask) — gathered for WB-1/WB-6, reusable for any future AI-wingman or AI-tasking investigation
metadata:
  type: reference
---

Gathered while investigating `[[WB-1]]` (wingbrain, controlling an AI wingman in the player's own
group). None of this is specific to player-group wingmen — it is general DCS scripting-API fact,
documented on the Hoggit wiki and mirrored in MOOSE's source — so it should not need
re-investigating for later wingbrain milestones (`[[WB-3]]`, `[[WB-6]]`) or any other AI-tasking
question. See `wingbrain/research/2026-12-18-wingman-flight-control.md` for what is still
*unverified specifically for a player-occupied group*, which this memory does not resolve.

**Group vs. unit level control** (Hoggit `DCS_func_getController`): ships and ground units can be
controlled only at the group level (one `Controller` per group). Airplanes and helicopters support
control at *both* group and unit level — `Unit:getController()` is meant to work independently of
`Group:getController()` for aircraft. Forum reports are mixed on whether unit-level tasking behaves
identically to group-level for every task type (one report: a refueling task given to a `Unit`
controller made the wingman RTB instead of refueling — forum-claim-unverified,
`forum.dcs.world/topic/374632`).

**Direct speed/altitude setters, no heading equivalent**: `Controller:setSpeed(speed, keep)` and
`Controller:setAltitude(altitude, keep, altType)` were added in DCS **2.7.11** (2022-04-08 patch).
`keep=false`/omitted reverts to the route's value at the next waypoint; `keep=true` persists
through waypoints. `altType` is `"RADIO"` or `"BARO"`. **No `setHeading` exists anywhere** — heading
is only reachable through a task (a `Mission` waypoint ahead on the desired bearing, or an `Orbit`).
MOOSE's `CONTROLLABLE:SetSpeed`/`SetAltitude` are thin wrappers over the same call, confirmed from
MOOSE's own GitHub source (`Moose Development/Moose/Wrapper/Controllable.lua`).

**`setTask` clears everything; `pushTask` queues**: `setTask` stops the current task, clears the
whole queue (including the unit's own route), and activates the new one — documented behavior, not
a bug, and the mechanism behind a single-point `Mission` task's route damage. `pushTask` places a
task at the front of the queue without clearing it; behaves like `setTask` if the queue was empty.
One ED bug report (`forum.dcs.world/topic/301450`, forum-claim-unverified) says a triggered `Orbit`
started from the aircraft's current position via `setTask` but sent it back to its start point
first via `pushTask` — the two are not simply interchangeable even for the same task.

**`Follow`/`Escort` tasks, same shape**: both take `groupId` (who to follow), `pos` (Vec3 offset),
`lastWptIndexFlag`/`lastWptIndex`. **The AI abandons the task immediately if `lastWptIndexFlag` is
true and `lastWptIndex` is left unset** — use `lastWptIndexFlag=false` for "follow indefinitely".
Escort adds `engagementDistMax` (disengage-and-reform distance) and `targetTypes`. A real,
apparently ED-acknowledged bug exists adjacent to this: after an "Engage With" command, a wingman
can stop responding to any rejoin-formation order at all (`forum.dcs.world/topic/383624`,
`.../topic/265156`) — budget for a rejoin command sometimes simply failing, not just being slow.

**`Orbit` task, speed=0 for hover**: `pattern` (Circle/Race-Track/Anchored since 2.9.14), `point`,
`point2` (Race-Track only), `speed` (omitted = 1.5x stall speed), `altitude`. Setting `speed=0` is a
repeated community recipe for a helicopter hover (forum-claim-unverified, convergent across
independent threads/eras) — not confirmed against any specific airframe, and no source says whether
it produces a true stationary hover or a very slow tight circle.

**No runtime group split/join**: DCS has no scripting call to split a unit out of its group or merge
groups at runtime. The only way is despawn-and-respawn as a new group, which loses the unit's
current health/ammo/tasking state (forum-claim-unverified but convergent, consistent with DCS's
group-centric data model throughout every other source read). Don't design around splitting a
wingman out of its group; command it in place via its `Unit` controller instead.

**Where to look**: Hoggit wiki pages are named `DCS_func_<name>` for functions and
`DCS_task_<name>` for tasks (lowercase after the prefix) — `DCS_singleton_Controller` and
`DCS_class_Controller` both 404; there may be no single page listing every Controller method, use
the function-specific pages or the live `Controller_methods` dump technique below instead. MOOSE's
raw source on GitHub is directly readable via `WebFetch` on the `raw.githubusercontent.com` URL
(not `gh`, no auth needed) and is large enough (`Wrapper/Controllable.lua` ~221k chars) to need
`offset` to read past the first ~100k characters.

**Attack tasks, added while investigating `[[WB-6]]` (2026-12-19) — see
`wingbrain/research/2026-12-19-wingman-attack-control.md` for the full account**:

- **`AttackUnit`/`AttackGroup` are Main tasks** (pushed/set directly on a controller, same
  mechanism as any other Main task) that target one specific `Unit.ID`/`Group.ID` and
  **auto-detect their target** — Hoggit's own wording: "the targeted unit becomes automatically
  detected for the controlled group." No separate `knowTarget` call is documented as required.
  `EngageUnit`/`EngageTargets` are **En-route tasks** and explicitly **require prior detection**
  ("the target must be detected in order for AI to engage it") — `EngageTargets` additionally
  targets by attribute array, not a specific unit id at all.
- **`FireAtPoint` is documented for ground vehicles/ships only — not aircraft at all.** `Bombing`
  is the aircraft-applicable point-attack task (explicitly "For: Airplanes and Helicopters").
  Don't reach for `FireAtPoint` for any airborne-wingman "attack this location" need.
- **`Weapon.flag` composite values worth reusing** (Hoggit `DCS_enum_weapon_flag`):
  `AntiTankMissile = 131072` (ATGM), `AnyRocket = 30720`, `Cannons = 805306368`,
  `GUN_POD = 268435456`, `BuiltInCannon = 536870912`, `AnyBomb = 2147485694`. MOOSE's own
  `TaskStrafing` wrapper (read from its GitHub source) composes `805337088 = Cannons +
  AnyRocket` for "guns and rockets, no missiles" — a primary-source-confirmed value worth reusing
  verbatim rather than re-deriving. MOOSE's generic task builders default an omitted `weaponType`
  to `1073741822` ("let the AI pick any weapon") — not a documented DCS constant, just MOOSE's own
  convention, but confirms that value is safe/meaningful.
- **No source anywhere (Hoggit, MOOSE, forum) confirms or denies a helicopter-specific carve-out**
  for any of these tasks or for `weaponType` honouring — every page lists "Airplanes, Helicopters"
  uniformly. Treat as inferred-applicable, not confirmed, for any helicopter (Mi-24P included).
- **`weaponType` mismatch/honouring is flaky by convergent forum report across several different
  airframes/eras** — not one consistent behavior. Reported outcomes: AI refuses to attack at all
  with some values (trial-and-error is the common workaround); AI ignores the stated type and
  fires something else from its loadout anyway; a bad loadout/task combo sometimes needs the
  *loadout* changed, not the script, and was ED-acknowledged as a bug in at least one case.
  **Do not assume a weapon flag is obeyed cleanly** — verify per airframe/weapon pair if it
  matters.
- **ROE (`AI.Option.Air.id.ROE`, `Controller:setOption`) is a precondition separate from the
  attack task itself.** Values (name only; Hoggit's own ROE page did not resolve this session —
  confirmed instead via MOOSE's `OptionROE*` wrapper source): `WEAPON_FREE` (engage any detected
  enemy, prioritising tasking), `OPEN_FIRE_WEAPON_FREE`, `OPEN_FIRE` (engage **only** targets
  assigned in its own tasking — the narrowest ROE documented to let a pushed `AttackUnit` fire),
  `RETURN_FIRE` (only engages a target that fired first), `WEAPON_HOLD` (holds fire always). A
  player-group AI wingman's *default* ROE is not stated anywhere found — don't assume `AttackUnit`
  will fire without setting ROE to at least `OPEN_FIRE` first.
- **A real, specific forum-reported correlation (A-10C II, not confirmed for other airframes)**:
  an "Engage With [a chosen weapon]" command causes a post-attack rejoin failure, while a plain
  unqualified "Engage" (no weapon choice) reportedly does not — i.e. **choosing a weapon and the
  known post-attack rejoin bug may be the same risk, not two independent ones**, at least on this
  engine version for that airframe.
- **`Controller.popTask()`** removes the top queued task (documented one-liner only — what the AI
  does immediately after is not documented). **`Controller.hasTask()`** returns whether the
  controller currently has a task (documented); whether a `true→false` transition reliably means
  "the attack finished" (vs. "the AI gave up") is not stated anywhere — inferred only.
  **`Controller.resetTask()` remains completely undocumented on Hoggit** (linked from related
  pages, content not found) — `setTask`'s known full-queue-wipe behavior (already in this memory)
  is the nearest documented analogue, not a confirmed description of `resetTask` itself.
- **No DCS event named "task complete" exists.** The standard event set
  (`S_EVENT_SHOT`/`SHOOTING_START`/`_END`/`HIT`/`DEAD`/`CRASH`) is the only engine-level signal —
  `S_EVENT_SHOT` (initiator = the attacking unit) for "attack started," `S_EVENT_DEAD`/`CRASH`
  (initiator = the target) for "attack succeeded" is the natural pairing, not independently
  confirmed live for an AI-wingman-fired ATGM specifically (only confirmed live so far for ground
  AAA/gun units and the player's own rockets — see `reference_firing_events_channel.md` and
  `project_damage_and_firing_events.md`).

**A dormant, unrun probe already exists for the authoritative method list**:
`aircraft-layer/dcs-export/petrobrain-api-surface-probe-hook.lua`'s `Controller_methods` step dumps
`world.getPlayer():getGroup():getController()`'s actual metatable — the single cheapest way to
settle "does this build's Controller expose setSpeed/setAltitude at all" without any forum
cross-referencing. It was written 2026-09-29 and has never been flown; no output exists in
`aircraft-layer/research/` or `aircraft-layer/research/logs/`. Worth running in the same sortie as
any future Controller-API probe rather than separately.
