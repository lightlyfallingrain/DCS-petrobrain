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
- **U3 Open — reading of U2.** Proposed: a *shared* component (Mode 1 flight, PTT, seat detection,
  cockpit mask, effector sequences) reads every aircraft-bound fact from the aircraft's config. A
  component that exists on one aircraft only (9K113 servo, ED's AI-pilot wheel and helper
  indicator, operator-altimeter QNH sync) keeps its own constants and is switched on or off whole.
  Alternative: move every Mi-24P argument, those components' too, into the config now.
- **U4 Open — eyes on an unknown aircraft.** Naked-eye visibility needs a cockpit mask, which is
  measured per aircraft. Options: (a) use the Mi-24P front-seat mask as a stand-in until that type
  is measured (proposed); (b) no mask, all-round view (hawk-eyed); (c) a generic forward-hemisphere
  mask.
- **U5 Open — refusal wording.** A command whose equipment the aircraft lacks ("observ on",
  "launch", "you have controls" …). Proposed: bare "Unable.", as `[[BL-B123]]` U2 chose for the
  wrong seat. Alternative: "Unable, no 9K113." style.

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
  BA --> SEQ["effector engine + aircraft rule files"]
  BA --> MSK["cockpit mask by aircraft + station"]
  LP["Lua profiles/mi-24p.lua"] -. parity test .- BP["body config/sequences/mi-24p/aircraft.toml"]
```

**One selection, two layers, same key.** Each layer reads the DCS type name and looks up its own
config. Lua owns what Lua touches (Mode 1 parameters, axis and PTT arguments, seat eye points,
which Lua components run); body-layer owns what it touches (equipment for the crew, masks,
effectors, sequences, aircraft rule files). The one fact both state, the equipment list, is held
equal by a parity test, the `test_export_lua_constants_parity.py` precedent.

**Equipment, coarse:** `9k113` (sight servo, OBSERV/guidance unit, missile run, attack run, launch,
weapons arm/safe), `ai_pilot_wheel` (ED's AI pilot, mode 2, helper indicator, seat detection),
`flight_mode1`, `operator_altimeter`, `cockpit_ptt`. No equipment means the component is off.

**Unknown type** (any `Name` without a config): Lua runs telemetry, the arg channel and commands
only; body-layer gets an empty equipment set and no effector registry, and Petrovich scans,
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
   equipment list. Shared code reads them from the active profile; `Export.lua` skips components
   whose equipment the profile lacks; a take of the controls without `flight_mode1` is refused and
   reported, never flown.
3. **Body gates.** `effector_engine` uses the latched aircraft. The `run_once` sight cap also fires
   without `9k113`. The actions that refuse on the wrong seat also refuse without their equipment
   (U5), and flight takes without `flight_mode1`. QNH sync and the AI-pilot-wheel state run only
   with their equipment. Masks keyed by aircraft and station, data in `aircraft.toml`; unknown
   aircraft per U4.
4. **Aircraft rule files.** `config/rules/mi-24p/*.lua` load for every aircraft but their trigger
   handlers fire only for that type; `switches.lua` moves there. `check_rules.py` dry-runs each
   aircraft and the unknown one.
5. **Parity and docs.** Equipment parity test; rules README and `config/sequences/triggers.md`
   describe the aircraft scope; `BL-18` entry updated.

## Verification

- Mi-24P unchanged: full body-layer and aircraft-layer suites pass with no expectation edits
  beyond the moved constants.
- Unknown type, new tests: Lua components skipped and take refused; body equipment empty; sight
  capped to binoculars; equipment commands refuse per U5; no trigger handler writes a switch;
  detection still runs with the U4 mask.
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
