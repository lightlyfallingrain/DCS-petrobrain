# WB-1 — Wingman control recon: what DCS lets a script command an AI wingman to do

- [~] **WB-1 — Find out how a script can set an AI wingman's speed, heading and altitude while it
  flies, and how it can make the wingman engage one given unit, with a given weapon if possible.
  Reconnaissance only: findings to `wingbrain/research/`, probes allowed, no pipeline code.**
  #status/in-progress **2026-12-18 (`[[X-T33]]`): parallel track on Windows, when the user picks it.** Filed 2026-11-19 from `docs/concept/wingbrain.md`, "Prerequisites". An
  investigator task.

  **2026-12-19: both halves researched; two probe flights pending.** Attack findings:
  `wingbrain/research/2026-12-19-wingman-attack-control.md`. `AttackUnit` targets one unit by id,
  pushed on the wingman's own unit controller, and detects its target by itself. It needs the
  rules of engagement set to `OPEN_FIRE` (fire only at the assigned target). `weaponType` takes
  `Weapon.flag` values (ATGM 131072, rockets 30720). Forum reports say it is honoured
  inconsistently on other airframes, and that choosing a weapon may be what triggers the known
  rejoin-after-attack bug. `FireAtPoint` is ground and ship only. No event marks a task as done, so
  the report back to the pilot comes from shot/hit/dead events. Probe:
  `wingbrain/research/probes/petrobrain-wingman-attack-control-probe-hook.lua` (ATGM, rockets,
  then a deliberately wrong weapon, each followed by cancel and rejoin). **Fly the two probes in
  separate missions, not together.** Both command the same wingman during the same 30–240 s
  window, so together their effects mix. Both time from mission start, so use an **air start**
  with the wingman already in formation.

  **2026-12-18: flight half researched, waiting on a probe flight.**
  Findings: `wingbrain/research/2026-12-18-wingman-flight-control.md`. `Controller:setSpeed` and
  `setAltitude` are documented (DCS 2.7.11+). No script call sets heading directly: heading needs a
  task, either a `Mission` steering waypoint or an `Orbit`. `setTask` wipes the route and
  `pushTask` does not. A wingman cannot be split out of the player's group at runtime. **Unsettled:**
  whether any of this works on an AI wingman *inside the player's own group*, because every source
  describes AI-only flights. The drafted probe
  (`wingbrain/research/probes/petrobrain-wingman-flight-control-probe-hook.lua`, about 4 minutes
  with one AI wingman) settles that; fly it in the same mission as the never-run
  `aircraft-layer/dcs-export/petrobrain-api-surface-probe-hook.lua`.

  **Moved here from `[[X-B41]]` on 2026-11-19**, when wingbrain got its own roadmap. X-B41 asked
  the same question in general terms (*"investigation into how and what we can command DCS AI
  wingman units to do"*, user, 2026-11-17); this entry adds the concept's two concrete goals. It
  takes a new ID because an ID belongs to one directory's sequence.

  ## Flight parameter control

  > *"Goal: find a way to control wingman speed, heading, altitude dynamically via lua."*
  >
  > *"Either by writing some parameter that DCS AI then flies or likely by using a dynamic waypoint
  > to set these parameters. If dynamic waypoint, then something like this:*
  > *- insert steering waypoint as next waypoint*
  > *- set it 1.5 km away in desired heading -> heading control*
  > *- set desired altitude and speed*
  > *- when waypoint closer than some limit (800m?) reset it to 1.5 km away*
  > *- when desired params change (or there is need to correct AI wingman drifting, update the
  >   waypoint"*

  Answer, for each candidate mechanism: does a wingman in the player's group accept it, does it
  leave formation and come back to it, how fast it reacts, and what it does to the group's route.
  Also: how to hold at a point (orbit, or hover for a helicopter), which `[[WB-3]]` needs.

  ## Attack control

  > *"Goal: find a way to set target and engage it from lua."*
  >
  > *"We need to find a way to specify which target AI engages and command engagement. - if
  > possible, what weapon to use. I have no idea how this can be done, needs investigation."*

  Answer: can the wingman be told to attack one unit by its DCS id, can the weapon be chosen, and
  how much of *how* it attacks (direction, altitude, number of passes) a script can set. The
  concept expects the last to be mostly out of reach.

  ## Already known, to start from

  - The mission-scripting bridge exists and has shipped since 2026-09-13: `net.dostring_in` from
    a hook script, polled at 1 Hz by the F10 command hook
    (`aircraft-layer/research/2026-09-22-mission-bridge-already-shipping.md`). Commands to a
    wingman's controller would go the same way.
  - `[[WB-3]]` needs the flight half only; `[[WB-6]]` needs the attack half. Either can be
    reported first.
