# Player route/waypoint access from DCS (video-game add-on; Mi-24P/Petrovich, single-player)

**Date:** 2026-11-29
**DCS version:** not verified locally this session — no DCS install is reachable from this Mac
dev environment (confirmed: `MissionScripting.lua` not found anywhere under `/`). Scope this claim
to this session only, per `aircraft-layer/CLAUDE.md`'s own session-scoped environment caveat.
**Theatre:** not applicable (no live mission involved)

> **Decision (user, 2026-11-29): the offline Mission Interpreter route is enough.** *"The existing
> mission interpreter route is enough. We just need Petrovich to know the waypoints. No need to
> keep track of which waypoint is next, that is players task. We need waypoint as reference for
> scanning and marks. And as point to fly to. Not yet, though."* No live route channel will be
> built and the drafted probe stays unrun. Follow-up: `[[BL-B143]]` (deferred).

### Question

Context: Petrobrain is a hobby add-on for the DCS World flight-simulation video game (Mi-24P,
"Petrovich"). How can Petrobrain get the player's own flight waypoints (route/flight plan) from
DCS, ideally live, during the flight?

### Already known — not re-investigated

- `mission-interpreter/src/miz/reader.py` (`_parse_route`/`_parse_route_point`) already parses a
  group's route out of the static `.miz` mission table — x/y, alt, alt_type, speed, type, action,
  ETA. This is the **offline, original-mission-file** route. See
  `mission-interpreter/research/2026-09-12-miz-file-structure.md` and
  `...-miz-validation-against-real-sample.md`. **Evidence: reproduced-locally** (existing, tested
  code).
- `aircraft-layer/research/reference/Sim_ControlAPI.md` (shipped DCS `API/Sim_ControlAPI.html`,
  reproduced as markdown in this repo) lists `Export.LoGetRoute` and `Export.LoGetNavigationInfo`
  under the "Ownship" group — gated by `Export.LoIsOwnshipExportAllowed()`. **Evidence:
  documented** (shipped file).
- `aircraft-layer/dcs-export/petrobrain-mission-start-hook.lua` already proves
  `net.dostring_in("scripting", "return env.mission.theatre")` works from a Hook script on this
  project's own machine, with no `MissionScripting.lua` edit — `net.allow_dostring_in = {
  "mission" }` (read: dostring_in **from** mission-scripting-adjacent Hook state **into**
  `"scripting"`) is apparently already permitted by this project's `autoexec.cfg`, or the call
  degrades to `nil` harmlessly either way since the script is written to tolerate failure.
  **Evidence: reproduced-locally** (this project's own shipped, deployed script; see that file's
  own header for the mechanism).

### Findings

**1. Candidate sources, what each returns, coordinate frame**

- **`Export.LoGetRoute()`** — client-side, Export-state (`Export.lua`), ownship-gated. Per a DCS
  forum quote surfaced via web search (title "13790 lua export waypoints"; full thread could not
  be fetched, see Unresolved): signature is `LoGetRoute() -- (args=0, results=table)`, returning a
  table with two parts — `goto_point` (the next waypoint) and `route` (all waypoints of the route,
  or the approach route on arrival/landing). A second forum snippet (thread "223490"/related)
  shows reading `route.goto_point.world_point.{x,y,z}` and a `point_num` field — **DCS native x/y/z
  coordinates, not lat/lon** (contradicts an earlier assumption in this investigation's own brief
  that it might return geo coordinates — no lat/lon field was shown in the one concrete snippet
  found). **Evidence: forum-claim-unverified** — titles/snippets only, full thread text not
  fetched (403, see Unresolved).
- **Aircraft-dependence is the critical unknown, and the evidence leans negative.** A 2017 thread:
  "there is a function (`LoGetRoute()`) in the export.lua to grab nav points but it was bugged
  last time I checked"; another poster: "most people couldn't get it working." A newer bug report
  (thread title "bug report: LoGetRoute returns empty route array if in NAV mode", tested on the
  F-15) says the `route` field comes back empty in NAV mode while `goto_point` still populates. For
  `LoGetNavigationInfo()`, a forum thread titled "export.lua function LoGetNavigationInfo not
  working in the FA-18C" reports it returns no data for that aircraft; another reply says some
  Export.lua-documented calls "only work for old LockOn aircraft," not modern modules. **Evidence:
  forum-claim-unverified**, but convergent across independent threads — this is a real risk, not
  noise. **No forum or doc source anywhere in this search mentions the Mi-24P specifically** for
  either function.
- **Why Mi-24P is a plausible non-starter for these two functions specifically**: this project's
  own `aircraft-layer/research/mi24p-command-surface.md` (reproduced-locally, primary source)
  shows the Mi-24P's only onboard navigation instrument is the **DISS-15** doppler drift/groundspeed
  system — the crew dials path-km, deviation-km and drift corrections by hand (`diss_commands.*`,
  draw args under device `DISS_15`). There is **no onboard waypoint/steerpoint list the pilot
  programs**, unlike the F-15/F-16/A-10C/F/A-18C aircraft the forum threads above are about (all of
  which have a digital nav computer with a "steerpoint" concept `LoGetRoute`'s `goto_point`/`route`
  shape clearly models). Whether `LoGetRoute` is implemented per-aircraft-module (and thus likely
  absent/empty for the Mi-24P) or is a generic engine-level readout of the player Group's assigned
  mission route regardless of cockpit avionics is **not resolved by any source found** — this is
  the single open question a live probe would settle. **Evidence: inferred**, from a documented
  cockpit-surface fact plus a forum pattern, not itself confirmed for the Mi-24P.
- **`DCS.getCurrentMission()`** (Hook state, called `Sim.getCurrentMission()` in the shipped
  reference doc under its older `Sim.*` naming — this project's own Hook scripts already use the
  modern `local DCS = require("DCS")` alias, so `DCS.getCurrentMission()` is the live name).
  Returns "a table with the currently loaded mission" — the same static mission-table shape
  `env.mission` exposes, available directly in Hook state with **no `dostring_in` bridge needed at
  all**. **Evidence: documented** (shipped `Sim_ControlAPI.md`, naming inferred from this
  project's own existing Hook scripts).
- **`env.mission` via `net.dostring_in("scripting", ...)`** — same static mission table, reached
  from a Hook script bridging into the mission-scripting state. Already proven to work by
  `petrobrain-mission-start-hook.lua` for `env.mission.theatre`/`.weather.qnh`; the same pattern
  reads `env.mission.coalition.<side>.country[...].group[...].route.points` — i.e. **exactly the
  structure `mission-interpreter`'s `_parse_route` already parses offline**, just reachable live.
  **Evidence: reproduced-locally** for the mechanism (theatre/qnh fields); **inferred** for route
  specifically (same table, not read by this project's own Hook scripts yet).
- **DISS-15 cockpit args** — the Mi-24P's actual onboard nav-system state (drift angle, path-km
  remaining, deviation-km) is readable the same way every other cockpit gauge in this project is
  read, via `get_argument_value`/draw-arg polling in `Export.lua` (already the mechanism behind
  `GET /watched_args/latest`). This is **not a waypoint list** — it is the crew's manually-dialed
  distance/bearing-deviation to whatever point they last set, which may or may not correspond to a
  mission-editor waypoint at all. **Evidence: inferred**, from the documented command-surface file;
  not itself a route source, included because it is the closest thing to "the player's own
  in-cockpit route state" that genuinely exists on this aircraft.

**2. Freshness — which source reflects what**

- **`env.mission` / `DCS.getCurrentMission()` reflect the mission as loaded at `onSimulationStart`.**
  DCS's in-game Mission Planner/briefing screen edits the route *before* the mission is loaded into
  the simulation (the player edits, then presses Fly) — so it is **plausible but not confirmed by
  any source in this search** that those edits are baked into the mission table these calls read,
  i.e. that Mission Planner edits ARE visible this way. **Evidence: inferred** — no source
  addressed this directly; this is the second concrete thing a live test would settle (edit a
  waypoint in the planner, fly, dump `env.mission`'s route, compare against the original `.miz`).
- **Neither `env.mission` nor `DCS.getCurrentMission()` updates during flight.** Both are read once
  at mission load; nothing in any source found suggests either is live-refreshed as the mission
  runs. A route change made by the player in flight (if the Mi-24P even exposes one — it does not
  have an F10-map "insert waypoint" avionics action the way some Western jets' DTC-style tools do)
  would not appear here.
- **`Export.LoGetRoute()` is the only candidate that is plausibly live/in-flight-fresh** — it is
  polled every export frame like every other `Export.Lo*` call this project already uses, so *if*
  it returns anything for the Mi-24P, it would track whatever the engine currently considers the
  player Group's "next waypoint" in real time. This is exactly why the aircraft-dependence question
  above is the one to settle first — a dead end here has no live fallback.
- **No source anywhere describes a Mi-24P-specific "current/next waypoint index"** exposed to
  scripting. The forum's `goto_point.point_num` field (if it works at all for this aircraft) would
  be the closest thing.

**3. Multiplayer** — out of scope per task; every source above was read with no multiplayer-only
caveat noted beyond the general "server can disable `allow_ownship_export`" flag, which applies
identically in single-player (the setting lives in server/mission options regardless of player
count, and is off by default only on dedicated MP servers run by someone else — a local SP
instance is also its own server, so the flag is whatever the local `options.lua` says. **Evidence:
inferred**, not independently confirmed from an authoritative source this session; the Hoggit page
read described the flags only as "server creator" settings without calling out SP explicitly).

**4. Restrictions**

- `Export.LoGetRoute`/`LoGetNavigationInfo` require `Export.LoIsOwnshipExportAllowed()` to be true
  — this is a mission/server option (`allow_ownship_export`), not a `MissionScripting.lua` edit.
  **Evidence: documented** (shipped `Sim_ControlAPI.md`). This project's `Export.lua` already
  reads other ownship-gated calls (`LoGetSelfData` etc. are listed in the same gated group) so this
  permission is evidently already granted in the project's own test setup, or those existing
  export fields would already be failing — not independently re-verified this session.
- `net.dostring_in` into `"scripting"` needs `net.allow_dostring_in = { "mission" }` in
  `autoexec.cfg` (not `MissionScripting.lua`) — already proven working on this project's machine by
  the mission-start Hook. **No `MissionScripting.lua` desanitization is needed for any candidate
  in this investigation** — a materially better position than some earlier Petrobrain probes
  (line-of-sight, API-surface) that also only needed the `autoexec.cfg` flag, not the sanitized
  `io`/`lfs` removal (that one, per `.claude/agent-memory/investigator/`, is a separate concern for
  probes that need `io`/`lfs` inside the mission-scripting state specifically, not relevant here).
- `DCS.getCurrentMission()` is plain Hook-state API, gated by nothing beyond the Hook script being
  deployed at all.

**5. Recommendation**

**Cheapest reliable path, in order of preference:**

1. **Use the already-built offline parser (`mission-interpreter`'s `_parse_route`) as the
   baseline/fallback route source — it is proven, requires no live DCS access, and needs no new
   code.** It will miss Mission-Planner-before-Fly edits and any in-flight change, but for a
   single-player hobby add-on where missions are mostly author-fixed, this may already be "good
   enough" for the three downstream uses named in the task (voice marks relative to a waypoint
   number, a future fly-to-waypoint mode, mission-phase tracking) — Architect's call, not this
   role's.
2. **If live freshness matters (Mission-Planner edits specifically), read `env.mission`'s route (or
   `DCS.getCurrentMission()`'s) once at `onSimulationStart`**, piggybacking on the exact mechanism
   `petrobrain-mission-start-hook.lua` already uses for `theatre`/`qnh` — this is a small,
   low-risk addition to an already-proven script and needs no new permission. This gets
   Planner-edit freshness (if the inferred behavior above holds) but **still does not update
   in-flight**.
3. **Only reach for `Export.LoGetRoute()`/`LoGetNavigationInfo()` if genuine in-flight route
   tracking is wanted**, and only after a live probe (drafted below) settles whether either
   returns anything for the Mi-24P at all. Given the convergent forum evidence of aircraft-specific
   failures on digital-nav aircraft, budget for "returns nothing useful" as the likely outcome.

**What a live check would settle**, in priority order: (a) does `LoGetRoute()`/
`LoGetNavigationInfo()` return any non-empty table at all for the Mi-24P; (b) if so, is the
coordinate frame DCS x/y/z or lat/lon, and does `point_num`/`goto_point` track sensibly as the
aircraft flies; (c) does a Mission-Planner-edited waypoint appear in `env.mission`'s route read at
`onSimulationStart`, compared against the same group's route in the original `.miz`.

### Reproducible Test

No live DCS access from this session — the following is a **drafted, unrun probe** for the user to
run on the Windows box, following this project's own probe conventions
(`aircraft-layer/dcs-export/Export.probe-commands.lua` style: flag-gated logging to its own file,
`try()`-wrapped calls so a probe never crashes the export state).

File: `aircraft-layer/dcs-export/Export.probe-player-route.lua` (drafted alongside this note, not
deployed or run by this role).

**On Windows:**
1. Copy `aircraft-layer/dcs-export/Export.probe-player-route.lua` to
   `Saved Games\DCS\Scripts\Export.lua` (back up any existing `Export.lua` first — this replaces
   it, same as every other `Export.probe-*.lua` in this directory).
2. Start a single-player Mi-24P mission with at least 2 mission-editor waypoints on the player's
   own route. Fly it briefly, in the air, straight and level (matches this project's existing
   9K113 probe convention of an air start — `[[project_probes_flown_air_start]]`).
3. Fly the mission as authored. **This probe settles (a) and (b) only.** It is an Export-state
   script and cannot read `env.mission`, so question (c) (Mission-Planner edits) needs a separate
   Hook-state dump of the player group's route at `onSimulationStart` (main-loop correction,
   2026-11-29: the original draft claimed the Export probe covered (c); it does not).
4. After landing or ~60s of flight, read back
   `Saved Games\DCS\Logs\aircraft_layer_probe_route.log`.
5. Report back: whether each call returned `OK|...` or `ERROR|...`/`ABSENT`, and the full dumped
   table contents for `LoGetRoute()` and `LoGetNavigationInfo()`.
6. Restore the real `Export.lua` afterward (same discipline as every other probe here).

### Possible Approaches

- **Primary recommendation**: ship the offline `.miz`-parsed route (already built) as the one
  source of truth for the three downstream consumers named in the task, revisit only if the user
  reports Mission-Planner-before-Fly edits or in-flight replanning as something they actually do in
  practice. This avoids building a live channel for a capability (`LoGetRoute` on Mi-24P) that two
  independent forum threads suggest may not exist at all for this aircraft family.
- **Middle fallback**: extend `petrobrain-mission-start-hook.lua` to also read the player group's
  route out of `env.mission` at `onSimulationStart` and forward it over the existing mission-start
  UDP channel (new field, same wire-format-versioning discipline that `qnh`/`atmosphere_type`
  already used) — captures Mission-Planner-before-Fly freshness at near-zero marginal engineering
  cost, still no in-flight update.
- **If in-flight tracking is wanted and the probe confirms `LoGetRoute` works**: add it as a new
  `Export.lua` field/cache/API endpoint, same shape as every other `Export.Lo*` field this project
  already ships (`world_objects`, `petrovich_indication`, etc.) — ordinary extension of the
  existing pipeline, not a new mechanism.
- **If the probe shows `LoGetRoute` empty/broken for the Mi-24P**: there is no other live source
  for "the next waypoint the aircraft is currently flying toward" found in this investigation. The
  DISS-15 cockpit args are the only live Mi-24P-specific nav state and are not a waypoint list —
  any "fly to waypoint N" feature would have to originate the waypoint from the offline/mission-
  start route and never attempt to read back DCS's own idea of "current waypoint," since DCS may
  not expose one for this aircraft.

### Unresolved

- **Full content of 6+ DCS forum threads could not be fetched** (`forum.dcs.world` returned 403 to
  automated fetch for every thread tried this session — consistent with
  `.claude/agent-memory/investigator/forum-dcs-world-fetch.md`, a known, already-recorded
  limitation, not a new gap). Threads worth asking the user to open manually and paste back, if
  more precision than "forum-claim-unverified" is wanted before committing engineering effort:
  - `forum.dcs.world/topic/13790-lua-export-waypoints/` — `LoGetRoute` return-shape discussion.
  - `forum.dcs.world/topic/136637-bug-report-logetroute-returns-empty-route-array-if-in-nav-mode` —
    the F-15 NAV-mode bug report.
  - `forum.dcs.world/topic/378250-export-lua-function-logetnavigationinfo-not-working-in-the-fa-18c`
    — the per-aircraft-module failure report.
  - `forum.dcs.world/topic/223490-how-to-get-waypoint-x-y-for-unit` — the `world_point.{x,y,z}`
    snippet source.
- **Whether `LoGetRoute`/`LoGetNavigationInfo` return anything at all for the Mi-24P** — the
  central unknown, not resolvable without the live probe above.
- **Whether a Mission-Planner-before-Fly edit is baked into `env.mission`/`DCS.getCurrentMission()`
  at `onSimulationStart`**, or whether DCS instead keeps the planner edits in some separate runtime
  structure not visible through either call — not addressed by any source found.
- **Whether `allow_ownship_export` is actually enabled in this project's own test setup** — assumed
  from the fact that other ownship-gated Export calls already work, not independently re-checked
  this session.
- **Single-player-specific behavior of the export-permission flags** — inferred, not confirmed from
  an authoritative source, that the SP case follows the same `options.lua`/mission-options flag as
  a self-hosted server.
