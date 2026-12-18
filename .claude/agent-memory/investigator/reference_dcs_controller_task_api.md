---
name: reference_dcs_controller_task_api
description: DCS scripting Controller/Task API facts for commanding AI units (group vs unit control, setSpeed/setAltitude, Orbit/Follow/Escort/Mission tasks, no runtime group split) — gathered for WB-1, reusable for any future AI-wingman or AI-tasking investigation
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

**A dormant, unrun probe already exists for the authoritative method list**:
`aircraft-layer/dcs-export/petrobrain-api-surface-probe-hook.lua`'s `Controller_methods` step dumps
`world.getPlayer():getGroup():getController()`'s actual metatable — the single cheapest way to
settle "does this build's Controller expose setSpeed/setAltitude at all" without any forum
cross-referencing. It was written 2026-09-29 and has never been flown; no output exists in
`aircraft-layer/research/` or `aircraft-layer/research/logs/`. Worth running in the same sortie as
any future Controller-API probe rather than separately.
