---
name: project-logetroute-mi24p-aircraft-dependence
description: Export.LoGetRoute/LoGetNavigationInfo are convergently reported broken/aircraft-specific on forums (F-15 NAV mode, FA-18C); no source names the Mi-24P, which has no steerpoint nav computer (DISS-15 instead) — treat Mi-24P support as unconfirmed, probe before building on it
metadata:
  type: project
---

2026-11-29 investigation (`aircraft-layer/research/2026-11-29-player-route-waypoints.md`,
player-route-waypoints question): `Export.LoGetRoute()` / `Export.LoGetNavigationInfo()` are
documented (shipped `Sim_ControlAPI.md`) as ownship-export-gated Export.lua calls that return the
player's "next waypoint" / full route. Forum search (WebSearch snippets; forum.dcs.world itself
403'd every fetch attempt, consistent with `forum-dcs-world-fetch.md`) found convergent
forum-claim-unverified evidence that both are **aircraft-module-dependent and unreliable**: a 2017
report called `LoGetRoute` "bugged," a dedicated bug-report thread shows `LoGetRoute().route` comes
back **empty in NAV mode** (tested on the F-15 — `goto_point` still populates), and a separate
thread reports `LoGetNavigationInfo` returns no data at all for the FA-18C, with a reply generalizing
that some Export.lua-documented calls "only work for old LockOn aircraft."

**No source found anywhere names the Mi-24P** for either function. This project's own
`mi24p-command-surface.md` shows the Mi-24P's only onboard nav instrument is the DISS-15 doppler
drift system (manually dialed path-km/deviation-km, no digital steerpoint list) — unlike every
aircraft named in the forum threads above (F-15/F-16/A-10C/FA-18C all have a steerpoint-style FMS,
which is exactly the shape `goto_point`/`route` models). Whether `LoGetRoute` is a generic
engine-level readout of the player Group's mission route (works regardless of cockpit avionics) or
is implemented per-module (plausibly absent for the Mi-24P) is **unresolved** — this is the thing
a live probe settles, not something to assume either way.

A probe is drafted at `aircraft-layer/dcs-export/Export.probe-player-route.lua` (unrun — no DCS
install reachable this session). Any future investigation touching Mi-24P route/waypoint access
should start from that research note and probe rather than re-searching the same forum threads.

See also [[forum-dcs-world-fetch]] — the same 403 pattern applied here (6 threads, all blocked).
