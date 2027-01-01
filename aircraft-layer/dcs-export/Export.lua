--[[
Aircraft Layer -- ownship kinematic-state export.

Deploy: copy this file to `Saved Games\DCS\Scripts\Export.lua` on the
Windows box, and the whole `Saved Games\DCS\Scripts\Petrobrain\` folder
alongside it (see aircraft-layer/WORKFLOW.md). This is the canonical,
version-controlled copy; the deployed copy is not tracked by this repo.

This file is a short loader. Lua 5.1, which DCS runs, allows at most 200
active locals per function, and a file's top level counts as one
function. `dofile("Scripts\\Petrobrain\\<module>.lua")` splits the
feed-specific code into its own files, each with its own 200-local
budget; this file `dofile`s them in dependency order, then defines the
four `LuaExport*` callbacks DCS calls, each dispatching into the modules'
own entry points in a fixed per-frame/5 Hz-gated order -- each ordering
comment lives next to the call it explains, in the composed callbacks
below.

Scope (plans/aircraft-layer/plan.md decision 2): this script is
deliberately dumb. It only ever *pushes* its own ownship kinematic state
(and the other feeds below) to a local collector process over loopback
TCP, plus a small inbound command channel -- all formatting, caching, and
API surface live in the Python collector (aircraft-layer/src/collector/).

Functions used across this file and the `Petrobrain/` modules (see
world-model/research/2026-09-06-aircraft-layer-live-runtime-io.md
findings 1-2 for the recon behind this list -- all documented on the Hoggit
wiki, none require a MissionScripting.lua edit; Export.lua ships with
LuaSocket and an unsanitized `io`/`lfs` environment by default):
  - LoGetSelfData()              -- ownship position + true heading
  - LoGetADIPitchBankYaw()       -- pitch/bank/yaw, radians
  - LoGetAltitudeAboveSeaLevel() -- metres MSL
  - LoGetAltitudeAboveGroundLevel() -- metres AGL
  - LoGetRadarAltimeter()        -- metres + validity flag (not always valid)
  - LoGetIndicatedAirSpeed()     -- m/s IAS
  - LoGetTrueAirSpeed()          -- m/s TAS
  - LoGetModelTime()             -- DCS simulation clock, seconds
  - LoGetWorldObjects()          -- global ground-truth object table (id ->
    {Name, Country, Coalition, LatLongAlt={Lat,Long,Alt}, Heading}),
    body-layer's Tier 3 fallback data source. Confirmed global/unfiltered
    by default in multiplayer (no own-aircraft/coalition filter) -- see
    aircraft-layer/research/2026-09-07-petrovich-perception-export.md
    finding 10.
  - list_indication(HELPERAI_DEVICE_ID) -- Petrovich's own HelperAI
    spotting/classification text (device ID 6, confirmed live, see
    aircraft-layer/research/2026-09-08-pb1-live-spike-results.md finding 1).
    Returns one raw Lua string, a recursive tree of
    "-----...-----\n<name>\n<value-if-any>\nchildren are {...}" blocks --
    pushed here as-is, with zero Lua-side tree parsing (that lives in
    aircraft-layer/src/schema/petrovich_indication.py, the same
    JSON-encoding split every other feed in this file follows).
  - list_indication(WHEEL_INDICATOR_ID) -- Petrovich's AI-Wheel state
    (device ID 10), confirmed live per
    aircraft-layer/research/2026-09-11-SUMMARY-petrovich-control.md: the
    same recursive tree format as list_indication(HELPERAI_DEVICE_ID)
    above, carrying his search state (OBSERV. OFF -> WAITING -> SEARCHING
    -> TRACKING) instead of a classification. A live diagnostic for the
    scan_area task-status console command, not a detection channel.
  - GetDevice(30):performClickableAction(cmd, value) -- drives Petrovich's
    AI Wheel (a *different* verb than the sight's SetCommand), shared by
    his own search effector and the AI-pilot-wheel takeover.
  - GetDevice(0):get_argument_value(arg) -- reads mainpanel cockpit args.
  - GetDevice(55):performClickableAction(3015, 1) -- sets the co-pilot ICS
    power switch ON from the pilot seat (device 55, cmd 3015 =
    CMD_SPU8_O_ICS), confirmed live.
  - LuaExportActivityNextEvent(t) -- required export callback, but NOT a
    throttle on LuaExportAfterNextFrame despite reading that way in some
    documentation: confirmed live that DCS calls this correctly on the
    requested schedule, yet still calls LuaExportAfterNextFrame every
    frame regardless of what this returns. The actual 5 Hz throttle is
    `core`'s own `tick_due`, enforced manually inside LuaExportAfterNextFrame.

NOTE: exact LoGetSelfData() sub-field names (Position.p.x/.y/.z vs. a flat
Position.x/.y/.z, and whether Heading is top-level) are documented but not
independently verified against this project's installed DCS version.
Field access is pcall-guarded so a wrong assumption drops one sample
rather than erroring out of the export callback permanently. The same
applies to LoGetWorldObjects()'s field names.

DEBUG LOGGING: DCS internals here are heavily unverified and this
environment has no console, so debug logging is built in: failures such as
require("socket") silently aborting the whole script's load, or a wrong
LoGetSelfData() shape guess, are only diagnosable after the fact.
Touch `Saved Games\DCS\Scripts\aircraft_layer_debug.flag` (any content,
even empty) to enable; output goes to `Saved Games\DCS\Logs\aircraft_layer_debug.log`.
Checked once at load time, by `core.lua` -- restart the mission after
creating/deleting the flag file.
--]]

-- WIRE-FORMAT VERSION of this script, stamped into the collector's log on
-- every connect so a sortie's data carries the provenance of the script that
-- produced it. Declared here, not in `Petrobrain/core.lua`: it is the one
-- value `core.init` needs, and this loader is the single place to find and
-- bump it.
--
-- Bump this whenever the wire format changes -- a field added, removed, or
-- given a new meaning -- or whenever the deployed file set (this loader or
-- any `Petrobrain/` module) changes: this string is the whole
-- deployment-staleness check, with no per-module stamps. Update
-- EXPECTED_EXPORT_VERSION in `aircraft-layer/src/collector/server.py` in
-- the same commit. The collector compares the two and warns loudly on a
-- mismatch, which is the point: this file is DEPLOYED BY COPYING to Saved
-- Games\DCS\Scripts\, so the running copy can silently lag the repository
-- indefinitely (once, a sortie's data was traced for an hour to a bug
-- already fixed in the repository, because nothing recorded which version
-- of this file had produced it).
local EXPORT_SCRIPT_VERSION = "2027-01-01.1"

local MOD_DIR = lfs.writedir() .. "Scripts\\Petrobrain\\"

-- Loads one `Petrobrain/<name>.lua` module and publishes its returned
-- table as a bare global of the same name -- the standard, simplest
-- cross-module channel for `dofile`-loaded chunks, which share no locals
-- (see `Petrobrain/core.lua`'s own header comment for the full account).
-- A module missing or erroring at load is caught by `pcall` and logged;
-- the caller below skips calling into it rather than aborting the whole
-- script -- one feature module failing does not take down telemetry or
-- any other module. Only `core` failing is fatal to the whole script,
-- checked by its own caller below -- already true of a failed
-- `require("socket.core")` today.
local function load_module(name)
    local ok, result = pcall(dofile, MOD_DIR .. name .. ".lua")
    if not ok then
        -- `core` itself may not exist yet on this call, so this logs by
        -- hand straight to the debug log file rather than calling
        -- `debug_log` -- the same "ship logging upfront" posture this
        -- file's own header states, applied to the one place it is
        -- needed before `core` can provide it. Once `core` exists,
        -- `debug_log` is a plain global and this branch is never taken
        -- again (it is gated on `debug_log == nil`).
        if debug_log ~= nil then
            debug_log("failed to load module " .. name .. ": " .. tostring(result))
        else
            local ok2, f = pcall(io.open, lfs.writedir() .. "Logs\\aircraft_layer_debug.log", "a")
            if ok2 and f ~= nil then
                f:write(os.date("%H:%M:%S") .. " failed to load module "
                    .. name .. ": " .. tostring(result) .. "\n")
                f:close()
            end
        end
        return nil
    end
    _G[name] = result
    return result
end

local core = load_module("core")
if core == nil then
    return -- nothing else can work without it; fail silent+total, same as
           -- a missing require("socket.core") today
end
core.init(EXPORT_SCRIPT_VERSION)

-- Dependency order: every feature module needs `core`, already loaded
-- above; `commands` needs every handler-owning module (`petrovich`,
-- `effectors`, `sight`), so it loads LAST. `flight_desired` loads BEFORE
-- `ai_pilot_wheel`/`flight_control` -- it is only ever *called*
-- (`M.tick`) once every module has loaded, so referencing their own
-- globals from inside `flight_desired.lua` is safe regardless of this
-- order (see that module's own docstring), and the two modules call INTO
-- it. `flight_control` loads after `ai_pilot_wheel` -- it reads that
-- module's `is_parked`/`player_seat` getters, read-only, and must itself
-- exist before `commands` registers its handler. `flight_profile` loads
-- right before `flight_control` -- the law reads `flight_profile.ACTIVE`
-- at call time, so the profile only needs to exist by then, not any
-- earlier. `flight_signals` and `flight_step_aid` are only ever called by
-- `flight_control`, which checks each global for nil, so a failed load
-- costs that module alone; `flight_step_aid` reads its one-shot flag file
-- as it loads. Neither needs a local here: nothing in this file calls
-- them. `flight_law_one` is the same: reached only through
-- `flight_control`'s seam, which checks it has all three functions; a
-- failed load refuses every take. `aircraft` loads first after `core`:
-- the type it resolves decides which aircraft-bound components run.
local aircraft = load_module("aircraft")
local telemetry = load_module("telemetry")
local petrovich = load_module("petrovich")
local sight = load_module("sight")
local flight_desired = load_module("flight_desired")
local ai_pilot_wheel = load_module("ai_pilot_wheel")
local flight_profile = load_module("flight_profile")
load_module("flight_signals")
load_module("flight_step_aid")
load_module("flight_law_one")
-- Testing aid (`debug_api.lua`): before `flight_control`, which reads
-- `debug_api.ENABLED` at its own load; before `commands`, which registers
-- its two ops.
local debug_api = load_module("debug_api")
local flight_control = load_module("flight_control")
local effectors = load_module("effectors")
local ptt_ics = load_module("ptt_ics")
local radio = load_module("radio")
local commands = load_module("commands")

-- Calls `mod[method](...)` only if `mod` loaded -- the one place this
-- guard is written, rather than repeated at every call site below, for
-- the modules whose own load can fail independently of `core`'s.
local function call_if(mod, method, ...)
    if mod == nil then
        return nil
    end
    return mod[method](...)
end

-- Whether this mission's aircraft carries `flag` (BL-18). Components only
-- one aircraft has (the 9K113, ED's AI pilot wheel, Mode 1 flying) run only
-- with their equipment; false until the aircraft is resolved, and when
-- `aircraft` failed to load.
local function equipped(flag)
    return aircraft ~= nil and aircraft.has(flag)
end

function LuaExportStart()
    -- A new mission resolves its aircraft afresh (BL-18: selected at
    -- mission start, held for the mission).
    call_if(aircraft, "on_start")
    local fresh = core.on_start()
    -- A (re)connect means the export script just lost whatever it last
    -- sent -- force a full watched-args snapshot on the next tick rather
    -- than waiting for a value to change (this covers a collector restart,
    -- and the first connect of a new mission equally).
    if fresh then
        call_if(effectors, "force_resend")
        call_if(radio, "force_resend")
        call_if(ptt_ics, "force_resend")
    end
    call_if(commands, "on_start")
end

function LuaExportStop()
    -- Stop order is the reverse of start, though nothing here is
    -- actually order-sensitive on stop since every module's reset is
    -- independent state.
    call_if(sight, "on_stop")
    call_if(flight_control, "on_stop")
    call_if(debug_api, "on_stop")
    call_if(ai_pilot_wheel, "on_stop")
    call_if(flight_desired, "on_stop")
    call_if(petrovich, "on_stop")
    call_if(ptt_ics, "on_stop")
    call_if(effectors, "on_stop")
    call_if(telemetry, "on_stop")
    call_if(commands, "on_stop")
    call_if(aircraft, "on_stop")
    core.on_stop()
end

-- The flight-axes loop runs from `LuaExportBeforeNextFrame`, ED's own
-- documented injection point for an axis-command override -- every frame,
-- unconditionally, same reasoning as every per-frame call inside
-- `LuaExportAfterNextFrame` below (command parse stays in
-- `AfterNextFrame`'s `poll_command_socket`, so a goal lands one frame
-- later, which does not matter against 1 Hz goals).
function LuaExportBeforeNextFrame()
    local t = safe_call(LoGetModelTime)
    if t == nil then
        return
    end
    -- A no-op once this mission's aircraft is known.
    call_if(aircraft, "resolve")
    local mode1 = equipped("flight_mode1")
    if mode1 then
        call_if(flight_control, "run_flight_control", t)
    end
    -- `flight_desired.tick` runs right after `run_flight_control`, every
    -- frame, so the mode-authority derivation and the edge seed/clear/carry
    -- handler see this frame's `fc_mode` the same frame it changed.
    if mode1 or equipped("ai_pilot_wheel") then
        call_if(flight_desired, "tick", t)
    end
end

-- NOT actually a throttle on LuaExportAfterNextFrame -- the documentation
-- reads that way, but DCS was confirmed live to call this on its own
-- schedule (correctly, exactly every EXPORT_INTERVAL_S) yet still call
-- LuaExportAfterNextFrame every frame regardless of what this returns.
-- Kept only because it's a required export callback; the real throttle is
-- `core.tick_due` inside LuaExportAfterNextFrame below.
--
-- Bounded diagnostic logging: logs the requested vs. actual call cadence,
-- capped at ACTIVITY_LOG_LIMIT calls so the log doesn't grow unbounded
-- over a long mission.
local activity_call_count = 0
local ACTIVITY_LOG_LIMIT = 40

function LuaExportActivityNextEvent(t)
    activity_call_count = activity_call_count + 1
    local next_t = t + core.EXPORT_INTERVAL_S
    if activity_call_count <= ACTIVITY_LOG_LIMIT then
        debug_log(
            "ActivityNextEvent #" .. activity_call_count
            .. ": t=" .. tostring(t) .. " -> requested next=" .. tostring(next_t)
        )
    end
    return next_t
end

function LuaExportAfterNextFrame()
    local t = safe_call(LoGetModelTime)
    if t == nil then
        return
    end
    -- Same as in `LuaExportBeforeNextFrame`.
    call_if(aircraft, "resolve")
    local has_9k113 = equipped("9k113")
    local has_wheel = equipped("ai_pilot_wheel")
    local has_mode1 = equipped("flight_mode1")

    -- Command handling runs every frame, ahead of the 5 Hz export throttle
    -- below -- a queued search command, or a long-press release deadline,
    -- must not wait behind the telemetry export cadence.
    call_if(commands, "poll_command_socket", t)
    -- The same reasoning, more sharply. A push-to-talk press that waited
    -- behind the 5 Hz throttle could lose up to 200 ms off the front of an
    -- utterance, on top of the ~140 ms the audio device already costs to
    -- open -- and the front of an utterance is where the verb is ("SCAN
    -- east", "WATCH nearest"). So this reads every frame and sends only on
    -- change: a real trigger produces two lines per press, not a stream.
    call_if(ptt_ics, "push_ptt_state", t, call_if(aircraft, "type_name"), core.wall_time)
    -- Same "every frame, send only on change" reasoning as push_ptt_state
    -- immediately above.
    call_if(ptt_ics, "push_spu8_state", t)
    -- A true no-op unless SLEW_DEBUG is on -- writes to a local file, not
    -- the collector socket, so it runs even before `client` is connected.
    if has_9k113 then
        call_if(sight, "push_slew_trace", t)
    end
    -- The per-frame DCS-slave servo -- must run every frame regardless of
    -- the 5 Hz export throttle below, same reasoning as every other
    -- per-frame call here. `sight_servo_tick` is the hands-off gate (its own
    -- comment in `sight.lua` says why it is a separate function rather
    -- than a check inside either of the two it wraps).
    if has_9k113 then
        call_if(sight, "sight_servo_tick", t)
        -- Petrovich's own per-frame release of a held search-wheel press.
        call_if(petrovich, "release_pending_search", t)
    end
    -- Must run every frame, same reasoning as `sight_servo_tick` above --
    -- the park-rising edge and any open long-hold press need per-frame
    -- timing, not the 5 Hz export cadence. The overlay parse itself does
    -- not live here -- see `update_ai_pilot_wheel_overlay` below, run from
    -- the 5 Hz tick.
    if has_wheel then
        call_if(ai_pilot_wheel, "run_ai_pilot_wheel", t)
    end

    if not core.tick_due(t) then
        return -- called every frame; `core` enforces the 5 Hz export rate
    end

    -- Device 6 (HelperAI) read once here, per 5 Hz tick, and shared by
    -- both consumers that need its dump this tick -- the AI-pilot-wheel
    -- overlay parse immediately below, and `petrovich.push_indication`'s
    -- own consumer further down this function, which reuses this same
    -- local rather than calling `petrovich.get_helperai_indication` a
    -- second time.
    -- The HelperAI device is ED's Petrovich's, present with either of his
    -- Mi-24P systems.
    local helperai_raw = nil
    if petrovich ~= nil and (has_9k113 or has_wheel) then
        helperai_raw = safe_call(petrovich.get_helperai_indication)
    end

    -- The sight-servo status line, same 5 Hz cadence as the telemetry line
    -- below.
    if has_9k113 then
        call_if(sight, "push_sight_servo_state", t)
    end
    -- The overlay parse and the deferred altitude nudge ride this 5 Hz
    -- gate rather than running every frame -- see `run_ai_pilot_wheel`'s
    -- own comment and `update_ai_pilot_wheel_overlay`'s docstring.
    if has_wheel then
        call_if(ai_pilot_wheel, "update_ai_pilot_wheel_overlay", helperai_raw, t)
        call_if(ai_pilot_wheel, "push_ai_pilot_wheel_state", t)
    end
    -- Same 5 Hz cadence as every other per-frame status line above.
    if has_mode1 then
        call_if(flight_control, "push_flight_control_state", t)
    end
    -- Same 5 Hz cadence as every other per-frame status line above.
    if has_mode1 or has_wheel then
        call_if(flight_desired, "push_flight_desired_state", t)
    end

    local connected, fresh = core.ensure_connected(t)
    if not connected then
        return
    end
    if fresh then
        -- Same reasoning as the LuaExportStart call site above.
        call_if(effectors, "force_resend")
        call_if(radio, "force_resend")
        call_if(ptt_ics, "force_resend")
    end

    -- `telemetry.send_ownship` returns `true` only once the ownship line
    -- has actually been sent -- the gate every push below needs, exactly
    -- matching the original single-file version's one shared early
    -- `return` on a missing/incomplete sample or a failed send.
    local ok_to_continue = false
    if telemetry ~= nil then
        ok_to_continue = telemetry.send_ownship(t)
    end
    local radio_seat = nil
    if ok_to_continue and ai_pilot_wheel ~= nil then
        radio_seat = safe_call(ai_pilot_wheel.player_seat)
    end
    call_if(radio, "push_state", radio_seat)
    if not ok_to_continue then
        return
    end

    -- Only depends on `self_data` being non-nil (see `ptt_ics.lua`'s own
    -- header comment), so it runs here unconditionally rather than nested
    -- inside the gate above.
    call_if(ptt_ics, "on_mission_start_tick", t)
    -- Here, after the telemetry send succeeded, so `client` is alive and
    -- `LoGetSelfData` worked (we are actually in the cockpit) -- see that
    -- function's own docstring.
    call_if(effectors, "push_watched_args_state", t)
    -- Same reasoning/placement as push_watched_args_state immediately
    -- above.
    call_if(telemetry, "push_payload_state", t)
    -- LoGetWorldObjects poll, mirroring LoGetSelfData's mechanism exactly
    -- -- same throttle, same socket, same pcall-guarded read. Placed
    -- *after* watched-args/payload (matching the original single-file
    -- order exactly), so a world-objects send failure nulling `client`
    -- never un-sends what those two already sent this tick.
    call_if(telemetry, "send_world_objects", t)

    -- HelperAI (Petrovich detection text) poll, same socket/one-shot-dump
    -- mechanism as the LoGetWorldObjects poll above -- only reached if
    -- the connection is still alive after that send. Reuses `helperai_raw`
    -- (read once, above, this tick) rather than a second device read.
    if has_9k113 or has_wheel then
        call_if(petrovich, "push_indication", t, helperai_raw)
    end
    -- Petrovich AI-Wheel state poll, same throttle/socket/pcall-guard/
    -- one-shot-dump mechanism as the HelperAI poll above.
    if has_9k113 then
        call_if(petrovich, "push_wheel_state", t)
    end
end
