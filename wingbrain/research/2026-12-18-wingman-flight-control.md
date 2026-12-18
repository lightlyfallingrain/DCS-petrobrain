# WB-1 — Wingman flight-parameter control (attack half excluded)

**Date:** 2026-12-18
**DCS version:** not verified locally this session — no DCS install is reachable from this
development environment (this role runs on the Mac/WSL side; DCS runs on the user's Windows
machine, `aircraft-layer/WORKFLOW.md`). Other recent probes in this repo cite `2.9.29.27278`
(`aircraft-layer/dcs-export/Export.probe-commands.lua` header) as the last version exercised; the
`Controller:setSpeed`/`setAltitude` functions this note leans on were added in **2.7.11** per the
Hoggit wiki, well before that, so version drift is not expected to remove them, but **this is
inferred, not confirmed against the user's current install**.
**Theatre:** not applicable — no live mission run this session.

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
- `aircraft-layer/dcs-export/petrobrain-api-surface-probe-hook.lua` already dumps
  `world.getPlayer():getGroup():getController()`'s method table, which would settle exactly which
  `Controller` methods this build exposes. **It was never run — no output exists anywhere in
  `aircraft-layer/research/` or `aircraft-layer/research/logs/`.** This is a gap this investigation
  inherited rather than closed; see Unresolved.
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
- **No source found states or denies that a player-occupied Group's controller ignores tasking for
  the human slot while still applying it to AI wingmen in the same group** — this is the single
  largest unverified assumption underlying the whole investigation, and the probe below tests it
  directly (`ACTION_GROUP_SETSPEED`). **Evidence: inferred** (the only sane reading of "a human
  flies the stick, a script cannot drive their throttle", but never seen stated for DCS specifically
  in any source this session read).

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
  and the probe below is built specifically to surface it.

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

### Mechanism comparison table

| mechanism | accepted by player-group wingman? | leaves formation? | rejoin? | reacts how fast? | route damage? | helicopter-specific notes |
|---|---|---|---|---|---|---|
| `Unit:getController():setSpeed/setAltitude` | documented for aircraft generically; **unverified for a player-group wingman specifically** | no (keeps current task, only the number changes) | n/a — never left | unverified, no source gives a transition time | none claimed — persists only through waypoints per `keep` | not called out either way |
| `Group:getController():setSpeed/setAltitude` on the **player's own group** | unverified whether it reaches wingmen without affecting the human slot — **this is the open question the probe targets directly** | no | n/a | unverified | none claimed | not called out |
| `Orbit` task (`pushTask`, speed>0) | documented generic task; unverified for player-group wingman | yes — leaves the route | needs a separate task (Follow/Escort/resumed Mission) | unverified | likely — pushTask queues ahead of the resumed route/orbit may not simply end | hover approximated by `speed=0`, forum-only, unconfirmed for Mi-24P |
| `Follow`/`Escort` task | documented generic task; unverified for player-group wingman, and ED has an acknowledged adjacent bug (post-engage rejoin failure) | n/a — is itself the "return" mechanism | is the rejoin mechanism | unverified | sets the group id to follow; does not itself touch the group's own `Mission` route | no helicopter-specific note found |
| single-point `Mission` task via `setTask` (the concept's "dynamic steering waypoint") | documented generic task shape; unverified for player-group wingman | yes, and **wipes the existing route/task queue** (documented: `setTask` clears everything) | unknown what the AI does once the one point is reached — the open question this probe targets | unverified | **yes, by design** — matches `[[WB-B1]]`'s accepted-for-now route damage | not called out |
| splitting the wingman into its own group | **not possible at runtime** without despawn/respawn and state loss | — | — | — | — | — |

### Reproducible Test

No live DCS access this session. A self-contained probe Hook script, following this project's own
`aircraft-layer/dcs-export/petrobrain-*-probe-hook.lua` conventions (polled `net.dostring_in`,
`pcall`-wrapped, logs to `dcs.log` with a distinct prefix), is drafted and syntax-checked (both the
outer file and every bridged Lua literal pass `luac5.1 -p`) at:

`wingbrain/research/probes/petrobrain-wingman-flight-control-probe-hook.lua`

It runs, starting 10 s after mission start, in this order (see the file's own header for full
detail): a census of the player's group/wingman, then every ~30 s one action —
`Unit:setSpeed`, `Unit:setAltitude`, `Group:setSpeed` (on the player's own group, the complication
(a) test), `Unit` `Orbit`/hold, `Unit` `Follow` rejoin, single-point `Mission` waypoint ("the
dynamic steering waypoint"), and a second `Follow` rejoin — while sampling both the wingman's and
the player's raw position/velocity every 3 s throughout, to `dcs.log` (prefix
`WingbrainCtrlProbe`).

**Steps for the user to fly this (a test card can be made from this):**

1. Back up any deployed Hook scripts under `Saved Games\DCS\Scripts\Hooks\` (this probe adds a new
   file, it does not replace an existing one — `DCS.setUserCallbacks` only chains cleanly if no
   other Hook script also calls it unconditionally; check for conflicts with existing Petrobrain
   Hook scripts, e.g. `petrobrain-line-of-sight-hook.lua`, before flying both at once).
2. Copy `petrobrain-wingman-flight-control-probe-hook.lua` to `Saved Games\DCS\Scripts\Hooks\`.
3. Start a single-player Mi-24P mission with **at least one AI wingman in the player's own flight**,
   in open airspace, at a safe altitude (≥ 500 m AGL, clear of terrain/other traffic) so the +100 m
   altitude nudge and the orbit have margin. A short multi-waypoint route helps show whether
   `setTask`'s route-wipe is visible on the F10 map.
4. Take off, form up, and fly straight and level for the ~230 s the probe runs (~4 minutes). Do not
   touch wingman-related radio commands yourself during the run, so the log reflects only the
   probe's own actions.
5. **While it runs, watch and note (for the human-observation half the probe cannot capture
   itself):** does the wingman visibly speed up/climb around t=30s/60s; does it peel off into an
   orbit around t=120s; does it return to formation around t=150s; does it turn onto a new heading
   around t=180s and what it does once it gets there; does it return to formation again around
   t=210s. Screenshot the F10 map route before the run and again after t=180s to see whether the
   group's route visibly changed.
6. After the run, read `Saved Games\DCS\Logs\dcs.log`, filter for `WingbrainCtrlProbe`, and bring
   the full filtered log back along with the observation notes from step 5.
7. Delete the probe Hook script afterward.

### Possible Approaches

- **If `Unit`-level `setSpeed`/`setAltitude` works cleanly on a player-group wingman**: this is the
  simplest possible mechanism for the speed/altitude half of WB-3 — two direct calls, no task
  queue, no route disturbance, `keep=true` to persist. Recommended primary mechanism if confirmed.
- **For heading, since no direct setter exists**: the concept's own sketched dynamic steering
  waypoint (`setTask` with one `Mission` point ~1.5 km ahead, refreshed near it) is the only
  documented route, and it is the one the project has already pre-accepted route damage for
  (`[[WB-B1]]`). The probe's `ACTION_UNIT_WAYPOINT` stage is built to show exactly how that plays
  out for a player-group wingman and what the AI does once it reaches the single point — that
  observation is what should decide whether the refresh-at-800m scheme the concept sketches is
  workable or needs the wingman re-told its route afterward.
- **For hold-at-a-point / hover**: `Orbit` with `speed=0` is the only candidate found, is
  forum-sourced only, and is worth confirming specifically for the Mi-24P (helicopters may have
  genuine hover behavior under this task, or may fly a very tight slow circle that looks different
  from a real hover — the probe's continuous position sampling at t=120–150s is built to show
  which).
- **For returning to formation, after either the orbit or the dynamic waypoint**: `Follow` (not
  `Escort`, which adds engagement behavior WB-3 does not need) pushed on the wingman's own `Unit`
  controller, `lastWptIndexFlag=false` so it does not self-abandon. Given the ED-acknowledged
  rejoin-bug adjacent to this (post-"Engage With"), **WB-3's plan should not assume a rejoin command
  always succeeds** — a fallback (re-issue, or escalate to the editor's own formation radio command
  via `setCommand`, not probed here) is worth a line in the plan even before a probe confirms
  whether this specific engine version has the bug for a plain `Follow` push too.
- **If `Group`-level calls on the player's own group turn out to be the only thing that reliably
  reaches the wingman** (i.e. if `Unit`-level control on a player-group wingman turns out to be the
  flaky half, mirroring the `Follow`/refueling forum reports above): WB-3 would need to route every
  command through the group controller instead, accepting that this is a less precise lever (it
  nominally addresses the whole group, though the human slot should not respond to it) — this is
  the branch `ACTION_GROUP_SETSPEED` is built to force a decision on.
- **If `setTask` wiping the route turns out to be worse than the concept anticipated** (e.g. the
  wingman does something undesirable once the one point is reached, rather than just stopping or
  orbiting): the fallback is to always follow the single-point `Mission` task with an explicit next
  task (another point, or a `Follow`/`Orbit`) rather than ever leaving the wingman with an empty
  queue — cheap to add once the probe shows what "empty queue" actually looks like.

### Unresolved

- **The central question — does a player-group wingman actually obey any of these mechanisms, and
  does a `Group`-level call on the player's own group leak into the human slot** — is not
  resolvable without the live probe above. Nothing found in documentation, MOOSE source, or any
  forum snippet addresses this configuration directly; every source either discusses AI-only
  flights or is silent on whether the "one slot is a player" detail matters.
- **`aircraft-layer/dcs-export/petrobrain-api-surface-probe-hook.lua` was never run.** Its
  `Controller_methods` step would give the authoritative list of every method this build's
  `Controller` metatable actually exposes (settling, among other things, whether `setSpeed`/
  `setAltitude` are even present in the user's installed version) in about 10 seconds of flight time
  — cheaper than any other single action available, and a natural thing to run in the same sortie as
  the probe above rather than a separate flight.
- **Whether `Orbit` with `speed=0` produces a true stationary hover for the Mi-24P specifically**,
  versus a slow tight circle — forum-only evidence, not Mi-24P-specific, not reproduced locally.
- **What a wingman does once a single-point `Mission` task's one point is reached** — no source
  addresses this at all; it is the task the probe is built to answer and nothing short of flying it
  will.
- **Whether the ED-acknowledged "wingman won't rejoin after Engage With" bug also affects a plain
  `Follow` task pushed with no preceding attack task** — the adjacent reports are specific to an
  attack command, not to the orbit/waypoint sequence this probe exercises; the probe's two `Follow`
  rejoin stages are the test, but a clean result here would not fully clear WB-6's attack-adjacent
  case later.
- **Full text of the forum threads cited above was not read** — `forum.dcs.world` returns 403 to
  automated fetch (consistent with the standing agent-memory finding). Worth the user opening by
  hand if more than a search-snippet's worth of confidence is wanted before WB-3 is planned:
  - `forum.dcs.world/topic/374632-lua-task-refueling-but-for-a-unit` — unit-controller RTB report.
  - `forum.dcs.world/topic/332388-bug-of-settask-with-a-dcs-task-follow` — setTask/Follow bug report.
  - `forum.dcs.world/topic/383624-engage-with-command-results-in-wingman-not-responding-to-re-join-formation-command`
    — the acknowledged post-engage rejoin bug.
  - `forum.dcs.world/topic/301450-possible-bug-with-heli-and-orbit-triggered-task` — setTask vs.
    pushTask starting-position difference for a triggered Orbit.
- **DCS version actually installed on the user's Windows machine** — not checked this session; the
  2.7.11 floor for `setSpeed`/`setAltitude` should hold for any reasonably current install, but
  this is an assumption, not a read value (`dcs.log`'s own header, or `autoupdate.cfg`, would
  settle it in the same sortie as the probe above).
