--[[
PROBE: can a Hook record the player's view every 60 s together with everything needed to interpret
the picture (time, place, attitude, camera, fog)? Data source for BL-B187 (view strips for rain,
whiteout and light by direction).

Petrobrain is a single-player DCS World video game add-on; nothing here controls real hardware.
Probe, not pipeline code. It only reads state and takes screenshots; it moves no controls or view.

OUTCOMES
  yes:          every 60 s one screenshot appears in ScreenShots\ and one "shot" line in the sidecar
                with "file" set and camera, aircraft and fog filled in.
  no:           "file" stays null (DCS.makeScreenShot ignored) or the camera stays null.
  not settled:  "fov_deg" is null: no field-of-view getter is known (BL-B187 open question 1). The
                session line lists every Export/DCS function whose name mentions camera, view, zoom,
                fov or screen, so a getter can be spotted for a later round.

CAPTURE   DCS.makeScreenShot saves the whole frame; Lua cannot crop an image. Each line carries the
          wanted band as fractions of the frame (full width, 20 % high, centred vertically).
          aircraft-layer/research/probes/view-capture/crop_band.py cuts it out afterwards.
FILES     Saved Games\DCS\ScreenShots\<YYYY-MM-DD_HH-MM-SS>.<DCS screenshot format>  (real-world time)
          Saved Games\DCS\ScreenShots\petrobrain-view-capture-<session start>.jsonl
          One "session" line per mission start, then one "shot" line per picture.
STAGES    one: fly normally. Runs until the mission ends. The interval runs on mission time, so pause
          stops it and time acceleration shortens it.
COST      one screenshot hitch per minute: about 30 ms, the first about 200 ms
          (aircraft-layer/research/probes/camera-blink/README.md).
NEEDS     net.allow_dostring_in = { "scripting" } in Saved Games\DCS\Config\autoexec.cfg
DEPLOY    copy to Saved Games\DCS\Scripts\Hooks\, restart DCS; delete afterwards
LOG       Saved Games\DCS\Logs\petrobrain-probe-view-capture.log

Units: positions in metres, DCS map frame (x north, y up, z east); angles in degrees; model time in s.
Camera angles come from LoGetCameraPosition's matrix (x forward, y up, z right); the raw matrix is
kept beside them.
]]

local DCS = require("DCS")

local TOPIC = "view-capture"
local LOG_PATH = lfs.writedir() .. "Logs\\petrobrain-probe-" .. TOPIC .. ".log"
local SHOT_DIR = lfs.writedir() .. "ScreenShots\\"
local TICK_S = 1.0
local INTERVAL_S = 60.0
local RESOLVE_TIMEOUT_S = 10.0
-- Wanted capture area, fractions of the frame from its top-left corner.
local BAND = { x = 0.0, y = 0.4, w = 1.0, h = 0.2 }
local API_PATTERNS = { "camera", "view", "zoom", "fov", "screen" }

-- JSON encoder, shared with the mission scripting state so both sides write the same format.
-- A table { __raw = "<json>" } is inserted verbatim. Keys are sorted; NaN and inf become null.
local ENCODER = [[
local function enc(v, depth)
    depth = depth or 0
    local t = type(v)
    if t == "nil" then return "null" end
    if t == "boolean" then return tostring(v) end
    if t == "number" then
        if v ~= v or v == math.huge or v == -math.huge then return "null" end
        if v == math.floor(v) and math.abs(v) < 1e15 then return string.format("%d", v) end
        return string.format("%.10g", v)
    end
    if t == "string" then
        local escaped = v:gsub('[%c"\\]', function(c)
            if c == '"' then return '\\"' end
            if c == "\\" then return "\\\\" end
            return string.format("\\u%04x", c:byte())
        end)
        return '"' .. escaped .. '"'
    end
    if t == "table" then
        if type(v.__raw) == "string" then return v.__raw end
        if depth > 6 then return '"<too deep>"' end
        local count = 0
        for _ in pairs(v) do count = count + 1 end
        if count > 0 and count == #v then
            local parts = {}
            for i = 1, #v do parts[i] = enc(v[i], depth + 1) end
            return "[" .. table.concat(parts, ",") .. "]"
        end
        local keys = {}
        for k in pairs(v) do keys[#keys + 1] = tostring(k) end
        table.sort(keys)
        local parts = {}
        for _, k in ipairs(keys) do
            local value = v[k]
            if value == nil then value = v[tonumber(k)] end
            parts[#parts + 1] = enc(k) .. ":" .. enc(value, depth + 1)
        end
        return "{" .. table.concat(parts, ",") .. "}"
    end
    return '"<' .. t .. '>"'
end
]]
local enc = loadstring(ENCODER .. "return enc")()
local JSON_NULL = { __raw = "null" }

-- Runs in the mission scripting state. Returns "OK|<json>" or "ERROR|<reason>".
local function bridged(body)
    return ENCODER .. [[
local ok, value = pcall(function()
]] .. body .. [[

end)
return (ok and "OK|" or "ERROR|") .. tostring(value)
]]
end

local SESSION = bridged([[
    local m = env.mission
    local w = m.weather or {}
    return enc({
        theatre = m.theatre,
        date = m.date,
        start_time_s = m.start_time,
        weather_fog = w.fog,
        weather_fog2 = w.fog2,
        weather_enable_fog = w.enable_fog,
        weather_visibility = w.visibility,
    })
]])

local FOG = bridged([[
    return enc({
        thickness_m = world.weather.getFogThickness(),
        visibility_m = world.weather.getFogVisibilityDistance(),
    })
]])

local probe = {}
local running = false
local logFile, sidecar, session, pending, shots, nextTickAt, nextShotAt, lastName

local function logLine(text)
    if logFile then
        logFile:write(text .. "\n")
        logFile:flush()
    end
    log.write("PetrobrainProbe", log.INFO, TOPIC .. ": " .. text)
end

local function bridge(code)
    local called, result, success = pcall(net.dostring_in, "scripting", code)
    if not called or success == false then
        return "ERROR|" .. tostring(result)
    end
    return tostring(result)
end

-- Bridge reply as an embeddable JSON value, or an error object.
local function bridgedJson(code)
    local result = bridge(code)
    local raw = result:match("^OK|(.*)$")
    if raw and raw:match("^{.*}$") then
        return { __raw = raw }, raw
    end
    logLine("BRIDGE " .. result)
    return { error = result }, nil
end

local function show(text, seconds)
    logLine("MESSAGE " .. text)
    local result = bridge(string.format('trigger.action.outText(%q, %d, true) return "OK|"', "PROBE: " .. text, seconds or 20))
    if result:sub(1, 3) ~= "OK|" then
        logLine("on-screen text failed: " .. result)
    end
end

local function writeRecord(record)
    if sidecar then
        sidecar:write(enc(record) .. "\n")
        sidecar:flush()
    end
end

local function finish(text)
    running = false
    show(text, 30)
end

local function deg(rad)
    return type(rad) == "number" and math.deg(rad) or nil
end

local function vec(v)
    return type(v) == "table" and { x = v.x, y = v.y, z = v.z } or nil
end

local function wrap360(angle)
    return angle and angle % 360 or nil
end

local function cameraRecord(selfPosition)
    local ok, cam = pcall(Export.LoGetCameraPosition)
    if not ok or type(cam) ~= "table" or type(cam.x) ~= "table" or type(cam.p) ~= "table" then
        return { error = tostring(ok and cam or "LoGetCameraPosition failed") }
    end
    local fwd, up, right = cam.x, cam.y, cam.z
    local record = {
        position_m = vec(cam.p),
        heading_deg = wrap360(math.deg(math.atan2(fwd.z, fwd.x))),
        pitch_deg = math.deg(math.asin(math.max(-1, math.min(1, fwd.y)))),
        roll_deg = math.deg(math.atan2(-right.y, up.y)),
        matrix = { x = vec(fwd), y = vec(up), z = vec(right), p = vec(cam.p) },
        fov_deg = JSON_NULL,
    }
    if selfPosition then
        local dx, dy, dz = cam.p.x - selfPosition.x, cam.p.y - selfPosition.y, cam.p.z - selfPosition.z
        record.offset_from_aircraft_m = math.sqrt(dx * dx + dy * dy + dz * dz)
    end
    return record
end

local function aircraftRecord()
    local ok, me = pcall(Export.LoGetSelfData)
    if not ok or type(me) ~= "table" then
        return nil, nil
    end
    local lla = me.LatLongAlt or {}
    return {
        type = me.Name,
        unit_name = me.UnitName,
        position_m = vec(me.Position),
        lat_deg = lla.Lat,
        lon_deg = lla.Long,
        alt_msl_m = lla.Alt,
        heading_deg = wrap360(deg(me.Heading)),
        pitch_deg = deg(me.Pitch),
        bank_deg = deg(me.Bank),
    }, me.Position
end

-- Names of Export and DCS functions that might expose camera, view or zoom state.
local function apiCandidates()
    local found = {}
    for label, tbl in pairs({ Export = Export, DCS = DCS }) do
        local names = {}
        local ok = pcall(function()
            for key in pairs(tbl) do
                local lower = tostring(key):lower()
                for _, pattern in ipairs(API_PATTERNS) do
                    if lower:find(pattern, 1, true) then
                        names[#names + 1] = tostring(key)
                        break
                    end
                end
            end
        end)
        table.sort(names)
        found[label] = ok and names or "not iterable"
    end
    return found
end

local function startSession(now)
    local sessionJson, raw = bridgedJson(SESSION)
    session = { raw = raw }
    if raw then
        local decoded = {}
        decoded.theatre = raw:match('"theatre":"([^"]*)"')
        decoded.date = raw:match('"date":(%b{})')
        session.theatre, session.date = decoded.theatre, decoded.date
    end
    local stamp = os.date("%Y-%m-%d_%H-%M-%S")
    sidecar = io.open(SHOT_DIR .. "petrobrain-view-capture-" .. stamp .. ".jsonl", "a")
    if sidecar == nil then
        logLine("cannot open sidecar in " .. SHOT_DIR)
        finish("stopped: cannot write to the ScreenShots folder")
        return
    end
    writeRecord({
        kind = "session",
        real_time = os.date("%Y-%m-%dT%H:%M:%S"),
        model_time_s = now,
        interval_s = INTERVAL_S,
        band = BAND,
        mission = sessionJson,
        mission_start_time_s = Export.LoGetMissionStartTime and Export.LoGetMissionStartTime() or nil,
        api_candidates = apiCandidates(),
    })
    logLine(string.format("SESSION t=%.1f %s", now, tostring(raw)))
    nextShotAt = now + INTERVAL_S
    show("1/1: fly as you like. A picture every 60 s until the mission ends. To stop: quit, delete the hook", 20)
end

local function takeShot(now)
    if type(DCS.makeScreenShot) ~= "function" then
        finish("stopped: screenshots not available")
        return
    end
    local aircraft, selfPosition = aircraftRecord()
    local missionStart = Export.LoGetMissionStartTime and Export.LoGetMissionStartTime() or nil
    local name = os.date("%Y-%m-%d_%H-%M-%S")
    shots = shots + 1
    if name == lastName then
        name = name .. "_" .. shots -- time acceleration can fit two shots in one real second
    end
    lastName = name
    local record = {
        kind = "shot",
        n = shots,
        requested_name = name,
        real_time = os.date("%Y-%m-%dT%H:%M:%S"),
        band = BAND,
        mission = {
            model_time_s = now,
            time_of_day_s = missionStart and (missionStart + now) % 86400 or nil,
            date = session.date and { __raw = session.date } or JSON_NULL,
            theatre = session.theatre,
        },
        aircraft = aircraft or JSON_NULL,
        camera = cameraRecord(selfPosition),
        fog = (bridgedJson(FOG)),
        paused = DCS.getPause and (DCS.getPause() == true) or JSON_NULL,
    }
    DCS.makeScreenShot(name)
    pending = { record = record, at = now }
    logLine(string.format("SHOT t=%.1f n=%d %s", now, shots, name))
end

-- Screenshot file named <name>.<ext>, or nil while DCS has not written it yet.
local function findShot(name)
    for file in lfs.dir(SHOT_DIR) do
        if file:sub(1, #name + 1) == name .. "." then
            local attr = lfs.attributes(SHOT_DIR .. file)
            return file, attr and attr.size or nil
        end
    end
    return nil
end

local function resolvePending(now, force)
    local record = pending.record
    local file, size = findShot(record.requested_name)
    if file == nil and not force and now - pending.at < RESOLVE_TIMEOUT_S then
        return
    end
    record.file, record.file_bytes = file, size
    writeRecord(record)
    pending = nil
    logLine(string.format("RESOLVED t=%.1f n=%d file=%s bytes=%s", now, record.n, tostring(file), tostring(size)))
    if file then
        show(string.format("picture %d saved", record.n), 5)
    elseif not force then
        show(string.format("picture %d not found, still trying every 60 s", record.n), 10)
    end
end

local function tick(now)
    if session == nil then
        local unit = DCS.getPlayerUnit()
        if unit ~= nil and unit ~= "" then
            startSession(now)
        end
        return
    end
    if pending then
        resolvePending(now, false)
        return
    end
    if now >= nextShotAt then
        nextShotAt = nextShotAt + INTERVAL_S
        takeShot(now)
    end
end

function probe.onSimulationStart()
    logFile = io.open(LOG_PATH, "a")
    logLine(string.format("=== %s %s interval=%.0fs band=x%.2f y%.2f w%.2f h%.2f",
        TOPIC, os.date("%Y-%m-%d %H:%M:%S"), INTERVAL_S, BAND.x, BAND.y, BAND.w, BAND.h))
    session, pending, shots, nextTickAt, nextShotAt = nil, nil, 0, 0, math.huge
    running = true
end

function probe.onSimulationFrame()
    if not running then
        return
    end
    local now = DCS.getModelTime()
    if now < nextTickAt then
        return
    end
    nextTickAt = now + TICK_S
    local ok, err = pcall(tick, now)
    if not ok then
        logLine("ERROR " .. tostring(err))
        finish("stopped: script error, see log")
    end
end

function probe.onSimulationStop()
    if pending then
        pcall(resolvePending, DCS.getModelTime(), true)
    end
    running = false
    if sidecar then
        pcall(sidecar.close, sidecar)
    end
    if logFile then
        pcall(logFile.close, logFile)
    end
    sidecar, logFile = nil, nil
end

DCS.setUserCallbacks(probe)
