# BL-18 — Gate the Mi-24P specifics: plan

Video game add-on context: Petrobrain is a single-player add-on for the DCS World flight-simulation
video game; the Mi-24P, 9K113 and cockpit arguments below are simulated systems, not real hardware.

Workflow: non-agentic (user request 2026-12-23); verdicts are **self-review**. Branch
`feature/bl-18-aircraft-gating` from `experiment/codex` `e8bf2135`, carrying the decisions commit
from `feature/codex-bl18-decisions` (`5eeec239`, cherry-picked; the Codex branch is untouched).

## Goal

Everything Mi-24P-specific runs only when the player flies the Mi-24P. Any other aircraft gets a
crew member with naked eye and binoculars: no 9K113, no guidance unit, no weapons, no cockpit
switches, no flying. The Mi-24P's behaviour does not change. Adding a second helicopter later means
adding its config, not editing the components.

Non-scope: building a second aircraft; selection during the mission (deferred, `BL-18` decisions);
the 9K113's internal constants.

## Decisions Requiring User Input

- **U1 Answered** (`BL-18` entry): the configuration is selected by aircraft type at mission
  start; mid-mission selection, including after an aircraft change, is deferred.
- **U2 Answered** (`BL-18` entry): one source of truth per aircraft type for Mode 1 parameters,
  cockpit argument and effector mappings, cockpit masks, pilot and copilot positions and available
  equipment; the Mode 1 control law stays common (`[[BL-16]]`).
- **U3 Answered** (user 2026-12-23, "as proposed"): a *shared* function reads every
  aircraft-bound fact from the aircraft's config; a component only one aircraft has keeps its own
  constants and is switched on or off whole. User addition: *"some functionality may be shared
  between helicopters while the arg values change. Eg Mi-8 and Mi-24 share many components."* So
  a cockpit system is shared by default, its arguments mapped per aircraft (see Design).
  Further (user 2026-12-23): QNH sync exists only for Mode 2 on the Mi-24P, so it belongs to
  `ai_pilot_wheel`; Lua rules take an optional aircraft filter, omitted meaning every aircraft.
- **U4 Answered** (user 2026-12-23): an aircraft without a measured mask has **no mask**.
- **U5 Answered** (user 2026-12-23): missing equipment answers bare "Unable.".

## Facts (read 2026-12-23)

- DCS gives the type as `LoGetSelfData().Name = "Mi-24P"`
  (`docs/acceptance/logs-2026-11-24/data_debug.log`, root checkout). Nothing sends it today.
- Lua: `Export.lua` dispatches through `call_if(mod, …)`, which already skips a nil module.
  `flight_profile.lua` has `PROFILES["Mi-24P"]` with `ACTIVE` hard-wired. Mi-24P arguments are
  module locals in `flight_control.lua` (axis arg/cmd/sign table), `ptt_ics.lua` (738/856, SPU-8),
  `ai_pilot_wheel.lua` (seat eye points 3.15/4.65 m, boundary 4.1 m), `sight.lua`, `petrovich.lua`.
- Body: effector registries and sequences are already per aircraft (`config/sequences/mi-24p/`,
  `aircraft_dir_name`), but `effector_engine.AIRCRAFT = "Mi-24P"` is a constant. Cockpit masks are
  keyed by station only (`perception/cockpit_mask.py`). The seat cap on the 9K113 (`body.py`
  `run_once`, `[[BL-B123]]`) is the clamp this plan widens. Seat comes from the AI-pilot wheel's
  `apw_seat`; unknown seat already means "Petrovich is copilot".
- Rules: voice commands are aircraft-neutral; trigger handlers in `config/rules/switches.lua` write
  Mi-24P switches (SAU, SPUU-52) on any aircraft.
- Voice still works on another aircraft: audio-adapter has joystick and key PTT sources besides the
  Mi-24P stick trigger.

## Design

```mermaid
flowchart LR
  DCS["LoGetSelfData().Name"] --> LA["Lua aircraft.lua<br/>resolve once per mission"]
  LA -->|"profile or nil"| LM["Lua components<br/>run if profile lists them"]
  LA -->|"ownship line: type"| COL[collector]
  COL --> BA["body AircraftConfig<br/>latched at mission start"]
  BA --> OPT["optic clamp<br/>no 9k113 → binoculars"]
  BA --> ACT["actions<br/>missing equipment → Unable."]
  BA --> SEQ["procedures run where<br/>their effectors are mapped"]
  BA --> MSK["cockpit mask by aircraft + station"]
  LP["Lua profiles/mi-24p.lua"] -. parity test .- BP["body config/sequences/mi-24p/aircraft.toml"]
```

**One selection, two layers, same key.** Each layer reads the DCS type name and looks up its own
config. Lua owns what Lua touches (Mode 1 parameters, axis and PTT arguments, seat eye points,
which Lua components run); body-layer owns what it touches (equipment for the crew, masks,
effectors, sequences, aircraft rule files). The one fact both state, the equipment list, is held
equal by a parity test, the `test_export_lua_constants_parity.py` precedent.

**Shared function, per-aircraft mapping** (U3). A switch procedure names effectors by their
friendly names (`p_sau_h_channel_off`, `p_spuu_power` …); each aircraft's `effectors.toml` maps a
name to that aircraft's device/cmd/arg, so one procedure serves every aircraft that maps its
names. Seat detection (camera position against eye points) is shared; the eye points are profile
data.

**Rule aircraft filter.** `when.speech(…, handler, { aircraft = { "Mi-24P", "Mi-8MT" } })`, same
for `when.trigger`; omitted = every aircraft. Names are DCS type names, checked at load against the
configured aircraft (an unknown name fails the file loud). On an aircraft outside the filter a
trigger handler does not run; a speech rule still matches and answers "Unable." (U5: understood,
not available). An unfiltered rule naming an effector the current aircraft does not map is a
config error: logged loud, nothing written, and `check_rules.py` reports it per aircraft before
flight. `switches.lua` gets `aircraft = { "Mi-24P" }`.

| Kind | Members |
|---|---|
| Common, no aircraft data | perception (naked eye, binoculars, scan, LOS, light), contacts, groups, callouts, speech, memory, marks, waypoints, briefing, brain; telemetry, world objects, payload; arg read/write and command channels; rules and effector engines; audio and joystick/key PTT |
| Shared, mapped per aircraft | Mode 1 flight (law common; parameters and axis arg/cmd/sign table); cockpit PTT trigger; seat eye points; cockpit masks; switch effectors and their procedures (SAU, SPUU-52, intercom) |
| Mi-24P only, gated whole | `9k113`: sight servo, sight head, boresight, OBSERV/guidance unit, missile run (attack run with missiles), launch, weapons arm/safe; the attack run with guns or rockets is for every aircraft (user 2026-12-23). `ai_pilot_wheel`: ED's AI pilot (mode 2), helper indicator, operator-altimeter QNH sync |

Equipment flags: `9k113`, `ai_pilot_wheel`, `flight_mode1`. Everything else is present exactly
when its mapping is.

**Unknown type** (any `Name` without a config): Lua runs telemetry, the arg channel and commands
only; body-layer gets no equipment, no effector mapping and no mask (U4), and Petrovich scans,
detects, reports, marks and answers questions with naked eye and binoculars.

**Latching.** Lua resolves at the first valid `LoGetSelfData` after `LuaExportStart`; components
stay off until then. Body-layer latches the type from the first ownship line after a mission
(re)start and holds mission-start triggers until it has one. A different type later in the same
mission is logged once and ignored (U1).

## Stages

1. **Aircraft identity.** Lua `aircraft.lua`: resolve, expose `profile()`/`has(equipment)`, reset
   in `LuaExportStart`. Ownship line gains `type` (Lua `FIELD_ORDER`, aircraft-layer schema,
   body `OwnshipState`). Body `AircraftConfig` loaded from `config/sequences/<dir>/aircraft.toml`
   and latched per mission. Behaviour unchanged.
2. **Lua profile.** `Petrobrain/profiles/mi-24p.lua` holds the Mode 1 parameters (moved from
   `flight_profile.lua`), the axis arg/cmd/sign table, PTT arguments, seat eye points and the
   equipment flags. Shared code reads them from the active profile; `Export.lua` skips components
   whose equipment the profile lacks; a take of the controls without `flight_mode1` is refused and
   reported, never flown.
3. **Body gates.** `effector_engine` uses the latched aircraft. The `run_once` sight cap also fires
   without `9k113`. The actions that refuse on the wrong seat also refuse without their equipment
   (U5), and flight takes without `flight_mode1`. AI-pilot-wheel state runs only with its
   equipment, QNH sync included. Masks keyed by aircraft and station (`cockpit_station`), the
   measured tables staying in `perception/cockpit_mask.py` beside their measurement notes (pure
   perception, no config I/O); no mask without one (U4).
4. **Rule aircraft filter.** Optional `aircraft` option on `when.speech`/`when.trigger`, load-time
   name check, dispatch filter, "Unable." for filtered speech; `switches.lua` filtered to the
   Mi-24P. `check_rules.py` dry-runs each aircraft and the unknown one, flagging unmapped effectors.
5. **Parity and docs.** Equipment parity test; rules README and `config/sequences/triggers.md`
   describe the aircraft scope; `BL-18` entry updated.

## State

- Stage 1 done (self-review): Lua `aircraft.lua` + `profiles/mi-24p.lua`, ownship `type`
  (export version 2026-12-23), body `belief/aircraft_config.py` + `aircraft.toml`, runner
  `latch_aircraft`; parity test in `body-layer/tests/test_aircraft_config.py`. Behaviour unchanged.
- Stage 2 done (self-review). User 2026-12-23: move the axis table and seat eye points into the
  profile now ("Now, as planned"). As built: `profiles/mi-24p.lua` holds equipment, `ptt`,
  `intercom` (SPU-8 args, device 55/cmd 3015), `seats`, `mode1_axes`; `flight_control`,
  `ai_pilot_wheel`, `ptt_ics` and `flight_profile` bind them in `configure(profile)`, called by
  `aircraft.lua` (nil until resolved). Mode 1 gains stay in `flight_profile.lua`'s
  `PROFILES[<type>]`, already one table per type; `ACTIVE` is selected by type. `Export.lua` and
  `commands.lua` gate the Mi-24P-only components and ops; a take without a mapping is refused
  ("no_aircraft"). Seat detection stays inside `ai_pilot_wheel` (gated with it); an aircraft
  without the AI-pilot wheel has no seat reading, i.e. Petrovich is copilot.
- Stage 3a done (self-review): effector registries and polled sets load per aircraft directory;
  the poll loop and rule writes use the latched aircraft's (none before the latch or for an
  aircraft without a directory). `effector_engine.AIRCRAFT` removed. A mission start that
  resolves before the aircraft is latched holds `MISSION_START` until the latch
  (`mission_start_awaiting_aircraft`): late, never on the wrong aircraft. The 9K113's ATGM data
  stays the Mi-24P's own (U3).
- Stage 3b done (self-review): `CrewConsole.lacks(flag)` (false until latched); the 9K113 actions,
  weapons arm/safe and takes answer "Unable." (`NO_EQUIPMENT`) without their equipment; the flight
  gate refuses when neither Mode 1 nor the AI-pilot wheel exists; the sight cap also fires without
  the 9K113.
- Stage 3c done (self-review): the AI-pilot wheel readback, goal and speech run only with
  `ai_pilot_wheel` (no seat reading elsewhere: Petrovich copilot). The mission-start QNH sync is
  held until the latch, then dropped without the wheel or kept with its time limit counted from
  the latch.
- Stage 3d done (self-review): stations are "<type>/<seat>"; `mask_for` returns the measured mask
  or `UNMASKED`; the Mi-24P masks apply before the latch (behaviour unchanged). Departure from the
  plan's "data in `aircraft.toml`": the tables stay in Python, so a new aircraft's mask is one
  table entry, not component logic.
- Stage 4 done (self-review): optional last argument `{aircraft = {...}}` on `when.speech`/
  `when.trigger`; names checked at load against `known_aircraft_types()` (a misspelt type is a
  load error for that rule). A filtered speech rule answers "Unable." elsewhere; a filtered trigger
  rule does not run; before the latch neither runs (never the wrong aircraft). `switches.lua` is
  the Mi-24P's. `check_rules.py` dry-runs each configured aircraft and an unconfigured one.
- Stage 5 done: rules README, `triggers.md` (generated), `BL-18` entry.
- Self-review approved (`self-review.md`). User correction 2026-12-23: only `engage` with missiles is refused without the 9K113; guns and rockets keep the attack run on any aircraft (missiles elsewhere need that aircraft's own guidance code).
- Next: user decision on integration into `experiment/codex` without independent review.

## Verification

- Mi-24P unchanged: full body-layer and aircraft-layer suites pass with no expectation edits
  beyond the moved constants.
- Unknown type, new tests: Lua components skipped and take refused; body equipment empty; sight
  capped to binoculars; equipment commands answer "Unable."; no procedure writes a switch;
  detection still runs, unmasked (U4).
- Latching: type before and after mission start, type change mid-mission ignored and logged.
- Parity test; `check_rules.py` per aircraft; Lua syntax and local-order tests.
- No live check agreed. A Mi-8 or UH-1H mission start would show the gate; offered, not required.

## Risks

- Moving Mode 1 parameters and the axis table can silently change flight. Mitigation: values moved
  byte-for-byte; existing Lua flight tests cover them.
- Mission-start triggers wait for the type. If telemetry is late they fire late, never on the
  wrong aircraft.
- Deploy: the new `Petrobrain/profiles/` folder must be copied. The user's script copies the whole
  `Petrobrain/` folder.
