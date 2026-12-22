# WB-1 — Wingman flight-parameter control (attack half excluded)

**Date:** 2026-12-18
**DCS version:** 2.9.32.30490 (probe flight, 2026-12-22, `dcs.log` header)
**Theatre:** Syria (probe flight)

### Probe flight results (three flights, 2026-12-22)

Air start, Mi-24P with one AI wingman in the player's group. Evidence: `dcs.log` position and
velocity samples every 2-3 s; the user saw the same for `popTask`, `resetTask` and the waypoint. These
results take precedence over the documentation findings below.

| Call, on the wingman's unit controller unless noted | Result |
|---|---|
| `setSpeed` +14 m/s, `keep=true` | **No visible effect** in 30 s; it kept formation at about 190 km/h |
| `setAltitude` +100 m BARO, `keep=true` | **Target not reached.** Settled about 24 m above the player instead of 5 m; it had bobbed that high before the call, so cause unproven |
| Group controller `setSpeed` +14 m/s | **No visible effect** on the wingman; no sign of a leak into the hand-flown player aircraft |
| `pushTask` `Orbit`, `speed=0` | **Works.** Left formation at once, under 15 km/h after about 15 s, then held altitude creeping at about 7 km/h: a near hover |
| `pushTask` `Follow`, own group id, over the hold | **Did not rejoin** in 30 s |
| `popTask` during the hold | **Did not release it.** `hasTask` stayed true and it hovered on for 75 s |
| `resetTask` during the hold | **Works.** `hasTask` false within 2 s, moving off after about 10 s, up to 244 km/h; back within 230 m from 3 km in 70 s, with the player turning towards it |
| `setTask` `Mission`, one point 1.5 km away, 55 m/s, +50 m | **Works, from formation.** Turned at once through about 100 deg, on course and at altitude after about 12 s, settled at about 195 km/h after overshooting to 220, passed within 30 m of the point |
| Arrival at that point | **Rejoins by itself.** `hasTask` turned false on arrival, then it turned and climbed after the player without any further call |
| Moving waypoint: `setTask` again, 1.5 km ahead, whenever the point is closer than 800 m | **Works as continuous steering.** Seven moves over three legs; no speed dip or height change at a move in the 2 s samples. Once settled, altitude held within 1 m and heading corrected at each move |
| New heading, speed and altitude mid-steer | **Works.** 60 deg left with -100 m, and 30 deg right with +100 m, each took about 10-15 s; speed settled more slowly |
| `resetTask` with the point still 1.4 km away | **Works.** Turned back at once; from 1.2 km ahead of the player it swung round behind and was still 720 m away, closing, after 70 s |
| `setTask` waypoint straight from a hold | **Works without `resetTask` first.** Moving off after about 5 s, on course after about 20 s, at 200 km/h after 30 s; the task ended at the point and it rejoined |

- **The first steering turn went the long way round:** for a 30 deg right turn from close formation
  at about 115 km/h the wingman turned left through about 330 deg, slowing to about 20 km/h, and
  took about 20 s to come on heading. Avoiding the player, who was close on its right, is a
  possible cause, not a proven one. The later turns, over 1 km from the player,
  were direct.
- `Follow` is not ruled out in general: the target was the wingman's own group and the hold was
  never cancelled.
- `Controller` methods in this build: `setTask`, `pushTask`, `popTask`, `resetTask`, `hasTask`,
  `setCommand`, `setOption`, `setOnOff`, `setSpeed`, `setAltitude`, `knowTarget`,
  `isTargetDetected`, `getDetectedTargets`. There is no heading setter.
- The user noticed no change to the route on the F10 map during the first two flights.

### Question

Context: Petrobrain is a hobby add-on for the DCS World flight-simulation **video game**. Wingbrain
needs to command an **AI wingman that sits in the player's own group** (player is flight lead) —
not a free-standing AI flight — to fly a given speed/heading/altitude while airborne, or fly to a
point and then hold (orbit, or hover for a helicopter) or continue to the next waypoint. Primary
case: Mi-24P helicopter wingman; fixed-wing differences noted where they matter. For each candidate
mechanism: does a player-group wingman accept it; does it leave formation and how does it get back;
how fast it reacts; what it does to the group's (and the player's own) route.

### Already known, not re-investigated

- The mission-scripting bridge (`net.dostring_in("scripting", ...)` from Hook state, polled, gated
  by an existing `autoexec.cfg` opt-in) has been shipping since 2026-09-13 and needs no new
  permission (`aircraft-layer/research/2026-09-22-mission-bridge-already-shipping.md`). Any
  mechanism below reaches the wingman the same way.
- `aircraft-layer/CLAUDE.md`'s BL-16 section documents that DCS's **native AI pilot controller**
  (`AI::Controller::setTask/pushTask/resetTask/setCommand/setOnOff`, `wControl::setAltitudeToGroup`/
  `setSpeedToGroup`) is what flies the Mi-24P when Petrovich (not the player) is at the controls —
  confirmed from the decompiled `CockpitMi24.dll` import table
  (`aircraft-layer/research/2026-11-12-mi24p-cpg-view-gate-investigation.md`). This is **evidence
  that DCS's native engine has group-level altitude/speed setters as a real, used mechanism**, not
  proof that the equivalent Lua scripting calls (`Controller:setSpeed`/`setAltitude`, below) share
  that native implementation — the names are suggestive, not confirmed identical.
- `aircraft-layer/research/2026-11-29-player-route-waypoints.md` investigated the **player's own**
  route/waypoint readback (`Export.LoGetRoute`, `env.mission`), a different question (reading the
  player's plan, not commanding a wingman), decided out of scope for now by the user. Relevant here
  only as the standing reminder that `setTask`/`pushTask` on a `Mission` task explicitly rewrites
  `route.points` — the same structure that note describes being read.
- `forum.dcs.world` blocks automated fetch (403) for every thread tried this session, consistent
  with the already-recorded `.claude/agent-memory/investigator/forum-dcs-world-fetch.md` finding.
  Web search still returned usable quoted snippets for most threads (Google's index, not a direct
  fetch) — cited below as **forum-claim-unverified**, since only a snippet was read, not the full
  thread. Full threads worth the user opening by hand are listed in Unresolved.

### Findings

**Group vs. unit controller — the key complication (a)**

- **Documented, Hoggit wiki (`DCS_func_getController`):** "Ships and ground units can be controlled
  only at the group level. Airplanes and helicopters can be controlled at both a group and unit
  level." This is a general DCS scripting-API fact, not specific to player-occupied groups — but it
  establishes that `Unit:getController()` on the Mi-24P (airplane/helicopter category) is at least
  *meant* to exist and do something independent of the group controller. **Evidence: documented.**
- **Forum-claim-unverified, convergent across independent threads:** per-unit tasking on an
  individual wingman is reported to work for *some* tasks (one reply: "An order given to the unit
  controller of the lead will result in that one unit doing whatever assigned task" —
  `forum.dcs.world/topic/145585`) but to **misbehave for others** — a refueling task given to a
  `Unit` controller (rather than the `Group` controller) reportedly made the wingman RTB instead
  (`forum.dcs.world/topic/374632`), and a `Follow` task applied via `setTask` on one aircraft
  allegedly left its wingman "not following" (`forum.dcs.world/topic/332388`). **No source found
  anywhere is specific to a wingman inside a human player's own group** — every thread found
  describes AI-only flights or a scripted two-ship, which is a materially different case from "one
  slot is a human and does not take tasking." This project's own case is exactly the gap.
- **No source found says whether a player-occupied group's controller applies tasking to its AI
  wingmen only.** The probe flight's group `setSpeed` showed no visible effect on either aircraft.

**Flight-parameter setters**

- **`Controller:setSpeed(speed, keep)` and `Controller:setAltitude(altitude, keep, altType)`** —
  added DCS **2.7.11** (2026-04-08 patch, per a forum post reproducing the patch notes). Signature,
  parameters and one worked example each are on the Hoggit wiki (`DCS_func_setSpeed`,
  `DCS_func_setAltitude`). `keep=false` (or omitted) reverts to the route's speed/altitude at the
  next waypoint; `keep=true` persists through waypoints. `altType` is `"RADIO"` or `"BARO"`.
  **Evidence: documented** for the call shape and semantics; **unverified** for (i) whether it
  applies to a `Unit`-level controller (every example shown uses a `Group` controller — a KC-135
  tanker, a single-name group) and (ii) whether it works for helicopters at all (no source read
  mentions a helicopter). (ii) matters specifically for the Mi-24P primary case.
- **MOOSE wraps the identical call** — `CONTROLLABLE:SetSpeed(Speed, Keep)` and
  `CONTROLLABLE:SetAltitude(Altitude, Keep, AltType)` in
  `Moose Development/Moose/Wrapper/Controllable.lua` are thin wrappers with no special-casing for
  player groups or helicopters visible in the docstring. **Evidence: reproduced from primary
  source** (MOOSE's own GitHub source read directly) for "this is a real, used DCS API, not an
  obscure/removed one" — MOOSE is widely deployed and still carries it. Not evidence about the
  player-group case either, since `CONTROLLABLE` wraps both groups and units generically and MOOSE's
  own doc comments say nothing about the distinction.
- **No direct heading setter exists.** Every source (Hoggit, MOOSE) has `setSpeed`/`setAltitude` but
  no `setHeading`. Heading control is reached only through a task (a `Mission` waypoint ahead on the
  desired bearing, or an `Orbit`), matching the concept note's own sketch (steering waypoint for
  heading, direct setters for speed/altitude). **Evidence: documented by absence** — checked both
  sources specifically for a heading-equivalent and found none.

**Fly-to-a-point and hold (orbit / hover)**

- **`Orbit` task** (added 1.2.4): `pattern` (`Circle`/`Race-Track`/`Anchored` since 2.9.14), `point`,
  `point2` (Race-Track only), `speed`, `altitude`. Omitted `speed` defaults to 1.5× stall speed;
  omitted `point`/`altitude` default to the current waypoint's. **Evidence: documented**
  (`DCS_task_orbit`); also mirrored in `pydcs`'s `OrbitAction` (independent third-party source,
  same shape).
- **Speed = 0 is the standard community recipe for a hover/hold**, repeated independently across at
  least two forum threads (`forum.dcs.world/topic/316476`, `.../topic/64200`) spanning different DCS
  eras. **Evidence: forum-claim-unverified but convergent**, and it is consistent with the task's
  own documented "if speed omitted, fly at 1.5x stall speed" behavior (an explicit `speed=0` is
  presumably accepted the same way any other number would be — not separately confirmed for 0
  specifically by the Hoggit page, which only documents the *omitted* case). **No source
  specifically confirms this for the Mi-24P**, or distinguishes "hover" from "a helicopter flying a
  very tight, very slow circle", which may look different to the crew/player even if the net
  effect is similar. This is exactly the kind of detail only a live flight settles.
- **`AI Set Task` vs. `AI Push Task` differ in starting position** for a triggered Orbit, per one
  ED bug-report thread (`forum.dcs.world/topic/301450`): `setTask` starts the orbit from the
  aircraft's current position; `pushTask` reportedly sent the helicopter back to its start point
  first before orbiting. **Evidence: forum-claim-unverified, single source** — the probe uses
  `pushTask` (queued ahead of the group's resumed route) and this difference is one more reason the
  live log should be checked rather than assumed.

**Returning to formation**

- **`Follow`/`Escort` tasks**, both added 1.2.4, both documented on Hoggit
  (`DCS_task_follow`/`DCS_task_escort`) with the same shape: `groupId` (the group to rejoin),
  `pos` (Vec3 offset — the wiki's own worked example has a bracket/brace typo, corrected here),
  `lastWptIndexFlag`/`lastWptIndex` (when to stop following; **the page warns the AI abandons the
  task immediately if `lastWptIndex` is unset while the flag is true** — `lastWptIndexFlag=false`
  is the safer default for "follow indefinitely"). Escort adds `engagementDistMax` (disengages and
  re-forms if the escorted aircraft gets more than 1.5× this distance away) and `targetTypes`.
  **Evidence: documented** for the shape; **not evidence either way** that pushing this on the
  wingman's own `Unit` controller (rather than the `Group` controller, or rather than the editor's
  built-in "join formation" radio command) is the right way to return a player-group wingman —
  no source read addresses that combination directly.
- **A real, acknowledged ED bug exists for the adjacent case**: after an "Engage With" command, an
  A-10C II wingman reportedly stops responding to a rejoin-formation order at all
  (`forum.dcs.world/topic/383624`, and `.../topic/265156` independently describes a wingman stuck
  circling and refusing to rejoin). **Evidence: forum-claim-unverified, but ED-acknowledged per the
  summary read**, and directly relevant: it says the "how does it get back to formation" question
  is a documented pain point in this engine generally, not just a scripting-API gap. Worth budgeting
  for a rejoin failure as a real outcome, not an edge case, when WB-3 designs its own recovery path.
- **No source anywhere documents what a wingman does by default once a single-point `Mission` task
  (the concept's "dynamic steering waypoint") is exhausted** — orbit in place, continue straight,
  or something else. This is the single biggest unknown for the concept's own sketched mechanism
  but the probe flight shows it returning to formation.

**Splitting a wingman out of the group (asked by WB-1 as one candidate to rule out)**

- **Confirmed not possible at runtime, convergent across multiple threads**: "DCS scripting can't
  join or split groups without spawning a new group" — the only way to give a unit true independent
  group identity is to despawn it and respawn it as its own group, which loses its current
  health/ammo/tasking state (`forum.dcs.world` threads on `addGroup`/MIST `dynAdd`, read via search
  snippets). **Evidence: forum-claim-unverified but convergent and unsurprising** given DCS's
  group-centric data model — consistent with `Group`/`Controller` being the unit of control
  throughout every other source in this investigation. **Recommendation: do not pursue this path.**
  Flight-parameter control of a wingman that stays inside the player's group (via `Unit`-level
  calls/tasks, per above) is the only mechanism worth building on.

**Fixed-wing vs. helicopter**

- No source read anywhere distinguishes fixed-wing from helicopter behavior for `setSpeed`,
  `setAltitude`, `Follow`, or `Escort` — all four are documented as applying to "airplanes and
  helicopters" uniformly. The one place a difference surfaces is `Orbit`'s hover-via-speed=0
  recipe, which is helicopter-specific by construction (a fixed-wing aircraft cannot sensibly orbit
  at zero airspeed; it would presumably fly the pattern at its stall-limited minimum instead,
  unconfirmed). **Evidence: inferred** from the general shape of the documentation, not stated
  explicitly anywhere.

### Reproducible Test

`wingbrain/research/probes/petrobrain-wingman-flight-control-probe-hook.lua` is the third-flight
probe; its header lists the stages. Flown 2026-12-22; to repeat it:

1. Copy it to `Saved Games\DCS\Scripts\Hooks\` and start DCS.
2. Single-player Mi-24P, **air start**, at least 500 m above open terrain, exactly one AI wingman in
   the player's group, no enemies.
3. Fly straight and level by hand at about 150 km/h for 6 minutes, so a released wingman can catch
   up. No wingman radio commands.
4. Keep `dcs.log` (prefix `WingbrainCtrlProbe`), then delete the probe from `Hooks`.

### Possible Approaches

- **Hold:** `Orbit` with `speed=0` on the wingman's unit controller is confirmed for the Mi-24P.
- **Heading, speed and altitude:** a single-point `Mission` waypoint through `setTask` carries all
  three. Do not build on `setSpeed`/`setAltitude` while the wingman is in formation.
- **Continuous steering:** the concept's scheme works as sketched: point 1.5 km ahead, moved when
  closer than 800 m. On arrival the task ends and it heads back to formation. Allow for a slow,
  wide first turn when it leaves close formation towards the player's side.
- **Rejoin:** `resetTask` from a hold or partway to a waypoint; nothing after a completed waypoint.
  Do not use `popTask`. From 1 km or more it takes over a minute, so WB-3 should check that the
  wingman is closing and not assume it is back.

### Unresolved

- **Whether the ED-acknowledged "wingman won't rejoin after Engage With" bug applies here** is a
  question for `[[WB-6]]`; neither probe gives an attack command.
- **Full text of the forum threads cited above was not read** — `forum.dcs.world` returns 403 to
  automated fetch (consistent with the standing agent-memory finding). Worth the user opening by
  hand if more than a search-snippet's worth of confidence is wanted before WB-3 is planned:
  - `forum.dcs.world/topic/374632-lua-task-refueling-but-for-a-unit` — unit-controller RTB report.
  - `forum.dcs.world/topic/332388-bug-of-settask-with-a-dcs-task-follow` — setTask/Follow bug report.
  - `forum.dcs.world/topic/383624-engage-with-command-results-in-wingman-not-responding-to-re-join-formation-command`
    — the acknowledged post-engage rejoin bug.
  - `forum.dcs.world/topic/301450-possible-bug-with-heli-and-orbit-triggered-task` — setTask vs.
    pushTask starting-position difference for a triggered Orbit.
