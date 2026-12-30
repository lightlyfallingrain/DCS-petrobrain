--[[
PLAYER ROUTE/WAYPOINT PROBE -- not the production export script.

Context: Petrobrain is a hobby add-on for the DCS World flight-simulation
video game (Mi-24P / "Petrovich"). Nothing here controls real hardware.

Self-contained: does NOT connect to the collector and does not need it
running. Only appends to Logs\aircraft_layer_probe_route.log. Deploy by
copying to `Saved Games\DCS\Scripts\Export.lua` (back up the real one first,
same discipline as every other `Export.probe-*.lua` in this directory).

WHY THIS EXISTS. `aircraft-layer/research/2026-11-29-player-route-waypoints.md`
investigates how Petrobrain could read the player's own flight waypoints
(route/flight plan) live. The two candidates this probe settles:

  1. Does `Export.LoGetRoute()` return anything useful for the Mi-24P at all?
     Convergent forum evidence (forum-claim-unverified, see the research
     note) suggests this and `LoGetNavigationInfo()` may be implemented
     per-aircraft-module and could be empty/broken for aircraft without a
     digital steerpoint-style nav computer -- which the Mi-24P is (it has a
     DISS-15 doppler drift system instead, see
     `aircraft-layer/research/mi24p-command-surface.md`). No source found
     mentions the Mi-24P by name for either function.
  2. If `LoGetRoute()` returns a table, what shape is it -- DCS native x/y/z
     or lat/lon, does `goto_point`/`point_num` track sensibly as the aircraft
     flies, and is the `route` array populated or does it go empty the way
     one forum bug report described for the F-15 in NAV mode?

This probe only READS (`Export.LoGetRoute`, `Export.LoGetNavigationInfo`,
`Export.LoIsOwnshipExportAllowed`) -- it issues no commands and writes
nothing to the cockpit.

Stages:
  A  capability census  -- passive, once at start: confirm the functions
                            exist and `LoIsOwnshipExportAllowed()` is true
  B  repeated dump       -- every 2s thereafter: dump both functions' full
                            return tables, deep-walked, so any nested
                            world_point/goto_point/route shape shows up
                            without guessing field names in advance

Delete this file once the research note's open question is settled; do not
let it drift into a second production script.
]]

local LOG_PATH = lfs.writedir() .. "Logs\\aircraft_layer_probe_route.log"

local log_file = nil
local function log(msg)
    if log_file == nil then
        local ok, f = pcall(io.open, LOG_PATH, "a")
        if not ok or f == nil then return end
        log_file = f
    end
    log_file:write(os.date("%H:%M:%S") .. " " .. tostring(msg) .. "\n")
    log_file:flush()
end

-- Never let a probe crash the export state; every DCS call goes through this.
local function try(label, fn, ...)
    local ok, a = pcall(fn, ...)
    if not ok then
        log(string.format("  %-28s ERROR: %s", label, tostring(a)))
        return nil
    end
    return a
end

-- Deep-dump an arbitrary return value (table, nil, scalar) without knowing
-- its shape in advance -- this is the whole point: we do not know whether
-- LoGetRoute's fields are named the way one forum snippet showed, or
-- whether they exist at all for this aircraft.
local MAX_DEPTH = 6
local function dump_value(v, indent, depth, out)
    if depth > MAX_DEPTH then
        out[#out + 1] = indent .. "<max depth reached>"
        return
    end
    local tv = type(v)
    if tv ~= "table" then
        out[#out + 1] = indent .. tostring(v) .. "  (" .. tv .. ")"
        return
    end
    local keys = {}
    for k in pairs(v) do keys[#keys + 1] = k end
    table.sort(keys, function(a, b) return tostring(a) < tostring(b) end)
    if #keys == 0 then
        out[#out + 1] = indent .. "{} (empty table)"
        return
    end
    for _, k in ipairs(keys) do
        local child = v[k]
        if type(child) == "table" then
            out[#out + 1] = indent .. tostring(k) .. ":"
            dump_value(child, indent .. "  ", depth + 1, out)
        else
            out[#out + 1] = indent .. tostring(k) .. " = " .. tostring(child)
                .. "  (" .. type(child) .. ")"
        end
    end
end

local function log_dump(label, v)
    log(label .. " -> type=" .. type(v))
    if v == nil then return end
    local out = {}
    dump_value(v, "    ", 1, out)
    for _, line in ipairs(out) do log(line) end
end

-- ------------------------------------------------------------ stage A
local function stage_a_capability_census()
    log("=========================================================")
    log("PLAYER ROUTE PROBE -- stage A: capability census")
    log("=========================================================")

    local allowed = try("LoIsOwnshipExportAllowed", LoIsOwnshipExportAllowed)
    log("  LoIsOwnshipExportAllowed() -> " .. tostring(allowed))
    if allowed ~= true then
        log("  !! ownship export not allowed -- LoGetRoute/LoGetNavigationInfo")
        log("     will return nothing regardless of aircraft. Fix the server/")
        log("     mission 'allow_ownship_export' option and re-run.")
    end

    for _, name in ipairs({"LoGetRoute", "LoGetNavigationInfo",
                           "LoGetSelfData", "LoGetPlayerPlaneId"}) do
        log(string.format("  %-28s %s", name, type(_G[name])))
    end

    local planeId = try("LoGetPlayerPlaneId", LoGetPlayerPlaneId)
    log("  LoGetPlayerPlaneId() -> " .. tostring(planeId))
    local self = try("LoGetSelfData", LoGetSelfData)
    if type(self) == "table" then
        log("  LoGetSelfData().Name -> " .. tostring(self.Name))
    end
end

-- ------------------------------------------------------------ stage B
local function stage_b_dump(t)
    log("--------------------------------------------------------- t=" .. tostring(t))
    local route = try("LoGetRoute", LoGetRoute)
    log_dump("LoGetRoute()", route)
    local nav = try("LoGetNavigationInfo", LoGetNavigationInfo)
    log_dump("LoGetNavigationInfo()", nav)
end

-- ------------------------------------------------------------ driver
local started = false
local t0 = nil
local last_dump_t = nil
local DUMP_INTERVAL_S = 2.0

function LuaExportStart()
    log("")
    log("PLAYER ROUTE PROBE: started")
    stage_a_capability_census()
    started = true
end

function LuaExportStop()
    log("PLAYER ROUTE PROBE: stopped.")
    if log_file then log_file:close() log_file = nil end
end

function LuaExportActivityNextEvent(t)
    return t + 1.0
end

function LuaExportAfterNextFrame()
    if not started then return end
    local t = try("LoGetModelTime", LoGetModelTime)
    if type(t) ~= "number" then return end
    if t0 == nil then t0 = t end

    if last_dump_t == nil or (t - last_dump_t) >= DUMP_INTERVAL_S then
        last_dump_t = t
        stage_b_dump(t)
    end
end
