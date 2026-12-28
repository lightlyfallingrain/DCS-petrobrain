--[[
PROBE (BL-21 stage 3): which way and how strongly does each Mi-8 control act, and what does the
Mi-8 need to fly level at each speed?

Petrobrain is a single-player DCS World video game add-on; nothing here controls real hardware.
Probe, not pipeline code. Replaces the production Export.lua: Petrovich does not work meanwhile.

TWO PARTS, chosen by how the mission starts:
  GROUND, cold and dark (rotor stopped, so the full collective sweep lifts nothing): writes each axis
    command at a few levels and reads the cockpit argument, fits arg = k * command + b, saves the fit
    beside the log for the air part. Then the camera position in both seats.
  AIR: the player flies level at a speed; the probe records, then nudges each control +-0.05 for 1 s.
    Then climb, descent, slowing, hover and a sink near the hover. Without a saved ground fit it only
    records.

OUTCOMES   yes: every axis fits a line, and the nudges show a matching acceleration
           no: an axis does not follow its command (Mode 1 cannot fly that control)
           not settled: a stage timed out or a nudge was cut short; the log says which
NEEDS      petrobrain-probe-messages-hook.lua in Saved Games\DCS\Scripts\Hooks\; a Mi-8MTV2
DEPLOY     copy over Saved Games\DCS\Scripts\Export.lua, restart the mission;
           afterwards copy the repository's Export.lua back
CONTROL    stick trigger of either seat: half press = skip this step, full press = stop.
           Every write ends by itself on finish, stop, error, skip and guard.
LOG        Saved Games\DCS\Logs\petrobrain-probe-mi8-mode1.log
]]

local TOPIC = "mi8-mode1"
local LOG_PATH = lfs.writedir() .. "Logs\\petrobrain-probe-" .. TOPIC .. ".log"
local FIT_PATH = lfs.writedir() .. "Logs\\petrobrain-probe-" .. TOPIC .. "-axes.txt"
local MESSAGE_PORT = 7809
local PTT_ARGS = { 182, 225 }
local HALF_PRESS, FULL_PRESS = 0.3, 0.75
-- The cockpit arguments change about 25 times a second.
local SAMPLE_S = 0.04
local FLUSH_S = 2.0

local AXES = { "pitch", "roll", "pedals", "collective" }
-- Generic DCS axis commands, as in the player's saved Mi-8 bindings.
local CMD = { pitch = 2001, roll = 2002, pedals = 2003, collective = 2087 }
-- mainpanel_init.lua gauges: stick and pedals -1..1, collective 0..1.
local ARG = { pitch = 180, roll = 181, pedals = 266, collective = 191 }
local ARG_ROTOR, ARG_ENG_L, ARG_ENG_R = 42, 40, 41
local ARG_BALL_L, ARG_BALL_R = 15, 94

-- Ground sweep: command levels, each held LEVEL_S and read over its last READ_S.
local LEVELS = {
    pitch = { -0.5, 0.0, 0.5 }, roll = { -0.5, 0.0, 0.5 }, pedals = { -0.5, 0.0, 0.5 },
    collective = { 1.0, 0.5, 0.0, -0.5, -1.0 },
}
local LEVEL_S, READ_S = 1.5, 0.3
local FIT_MIN_SLOPE, FIT_MAX_ERROR = 0.2, 0.05

-- Air: a control is nudged by this much, in its cockpit argument's units (the collective's run 0..1).
local NUDGE = { pitch = 0.05, roll = 0.05, pedals = 0.05, collective = 0.03 }
local CATCH_S, PULSE_S, RETURN_S = 1.0, 1.0, 0.8
-- The first write may sit off the player's hand position (a trimmed stick). The offset is learnt from
-- the argument during CATCH_S. Further off than CATCH_MAX the nudge stops, and is tried again with the
-- offset it just met (the Mi-24P's pedals land about 0.32 off in flight).
local CATCH_MAX = 0.15
local OFFSET_MAX = 0.6
local MAX_TRIES = 3
local CATCH_RATE_PER_S = 3.0
-- A nudge ends at once outside these.
local GUARD_BANK_DEG, GUARD_NOSE_DEG, GUARD_AGL_M, GUARD_IAS_KMH, GUARD_VS_MPS = 25, 15, 150, 40, 8
-- "Settled" for a level step, held this long before anything is measured.
local SETTLE_S = 3.0
local SETTLE_IAS_KMH, SETTLE_VS_MPS, SETTLE_BANK_DEG = 10, 1.5, 8
local RECORD_S = 8.0

local logFile, messageSocket
local finished, part, stages, index, stageAt, pressPeak
local nextSampleAt, nextFlushAt, state, fit, lastNow
local airOffset = {}

-- ---- Output

local function logLine(text)
    if logFile then
        logFile:write(text .. "\n")
    end
end

local function show(text, seconds)
    logLine("MESSAGE " .. text)
    if messageSocket then
        messageSocket:sendto(string.format("%d|%s", seconds or 20, text), "127.0.0.1", MESSAGE_PORT)
    end
end

local function num(v)
    if type(v) ~= "number" or v ~= v or v == math.huge or v == -math.huge then
        return "nil"
    end
    return string.format("%.5f", v)
end

-- ---- Input

local function call(name)
    local f = _G[name]
    if type(f) ~= "function" then
        return nil
    end
    local ok, a, b, c = pcall(f)
    if ok then
        return a, b, c
    end
    return nil
end

local function readArg(arg)
    local ok, value = pcall(function() return GetDevice(0):get_argument_value(arg) end)
    value = ok and tonumber(value) or nil
    if value ~= value then
        return nil
    end
    return value
end

local function clamp(v, lo, hi)
    return math.max(lo, math.min(hi, v))
end

local function flight()
    local pitch, bank, yaw = call("LoGetADIPitchBankYaw")
    local ias = call("LoGetIndicatedAirSpeed")
    return {
        nose = pitch and math.deg(pitch), bank = bank and math.deg(bank), yaw = yaw and math.deg(yaw),
        ias = ias and ias * 3.6, agl = call("LoGetAltitudeAboveGroundLevel"),
        vs = call("LoGetVerticalVelocity"),
    }
end

-- Returns "half" or "full" once, when the trigger is released.
local function pressed()
    local value = 0
    for _, arg in ipairs(PTT_ARGS) do
        value = math.max(value, readArg(arg) or 0)
    end
    if value >= HALF_PRESS then
        pressPeak = math.max(pressPeak, value)
        return nil
    end
    local peak = pressPeak
    pressPeak = 0
    if peak >= FULL_PRESS then
        return "full"
    end
    return peak >= HALF_PRESS and "half" or nil
end

local function sample(now)
    local f = flight()
    local rate = call("LoGetAngularVelocity") or {}
    local vel = call("LoGetVectorVelocity") or {}
    local acc = call("LoGetAccelerationUnits") or {}
    local own = call("LoGetSelfData") or {}
    local fields = {
        "S t=" .. num(now), "st=" .. tostring(state.name),
        "nose=" .. num(f.nose), "bank=" .. num(f.bank), "yaw=" .. num(f.yaw),
        "wx=" .. num(rate.x), "wy=" .. num(rate.y), "wz=" .. num(rate.z),
        "vn=" .. num(vel.x), "vu=" .. num(vel.y), "ve=" .. num(vel.z),
        "nx=" .. num(acc.x), "ny=" .. num(acc.y), "nz=" .. num(acc.z),
        "ias=" .. num(f.ias), "agl=" .. num(f.agl), "vs=" .. num(f.vs), "hdg=" .. num(own.Heading),
        "aoa=" .. num(call("LoGetAngleOfAttack")), "aoss=" .. num(call("LoGetAngleOfSideSlip")),
        "rotor=" .. num(readArg(ARG_ROTOR)), "engl=" .. num(readArg(ARG_ENG_L)),
        "engr=" .. num(readArg(ARG_ENG_R)),
        "balll=" .. num(readArg(ARG_BALL_L)), "ballr=" .. num(readArg(ARG_BALL_R)),
    }
    for _, axis in ipairs(AXES) do
        fields[#fields + 1] = axis .. "=" .. num(readArg(ARG[axis]))
    end
    fields[#fields + 1] = "write=" .. tostring(state.writeAxis) .. ":" .. num(state.written)
        .. " phase=" .. tostring(state.phase)
    logLine(table.concat(fields, " "))
end

-- ---- Writing a control

local function write(axis, command)
    state.writeAxis, state.written = axis, clamp(command, -1.0, 1.0)
    LoSetCommand(CMD[axis], state.written)
end

local function stopWriting()
    state.writeAxis, state.written, state.phase = nil, nil, nil
end

-- ---- The saved ground fit: one "axis k b" line per axis

local function saveFit()
    local f = io.open(FIT_PATH, "w")
    if not f then
        logLine("FIT not saved")
        return false
    end
    for _, axis in ipairs(AXES) do
        if fit[axis] then
            f:write(string.format("%s %.6f %.6f\n", axis, fit[axis].k, fit[axis].b))
        end
    end
    f:close()
    return true
end

local function loadFit()
    local loaded = {}
    pcall(function()
        for line in io.lines(FIT_PATH) do
            local axis, k, b = line:match("^(%a+) (%-?[%d%.]+) (%-?[%d%.]+)$")
            k, b = tonumber(k), tonumber(b)
            if axis and CMD[axis] and k and b and math.abs(k) >= FIT_MIN_SLOPE then
                loaded[axis] = { k = k, b = b }
            end
        end
    end)
    return loaded
end

-- ---- Ground steps. A step's `run(now, t)` returns true when it is done; `t` is seconds in the step.

local function sweep(axis)
    return function(now, t)
        local levels = LEVELS[axis]
        local i = math.floor(t / LEVEL_S) + 1
        if i > #levels then
            local n, sx, sy, sxx, sxy = 0, 0, 0, 0, 0
            for j, level in ipairs(levels) do
                local r = state.reads[j]
                if r and r.n > 0 then
                    local y = r.sum / r.n
                    logLine(string.format("SWEEP %s command=%.2f arg=%.5f", axis, level, y))
                    n, sx, sy = n + 1, sx + level, sy + y
                    sxx, sxy = sxx + level * level, sxy + level * y
                end
            end
            local d = n * sxx - sx * sx
            if n == #levels and d > 0 then
                local k = (n * sxy - sx * sy) / d
                local b = (sy - k * sx) / n
                local worst = 0
                for j, level in ipairs(levels) do
                    worst = math.max(worst, math.abs(state.reads[j].sum / state.reads[j].n - k * level - b))
                end
                local good = math.abs(k) >= FIT_MIN_SLOPE and worst <= FIT_MAX_ERROR
                logLine(string.format("FIT %s k=%.5f b=%.5f worst=%.5f %s", axis, k, b, worst,
                    good and "ok" or "NOT SETTLED"))
                if good then
                    fit[axis] = { k = k, b = b }
                end
            end
            show(axis .. (fit[axis] and ": measured" or ": did not follow, not measured"), 4)
            return true
        end
        write(axis, levels[i])
        if t - (i - 1) * LEVEL_S >= LEVEL_S - READ_S then
            local value = readArg(ARG[axis])
            if value then
                state.reads[i] = state.reads[i] or { sum = 0, n = 0 }
                state.reads[i].sum, state.reads[i].n = state.reads[i].sum + value, state.reads[i].n + 1
            end
        end
        return false
    end
end

-- Puts the collective where its argument reads lowest.
local function lowerCollective(_, t)
    local f = fit.collective
    if not f then
        return true
    end
    write("collective", f.k > 0 and -1.0 or 1.0)
    return t >= 1.5
end

local function logSeat(label)
    return function(now, t)
        if t < 1.0 or now < (state.seatAt or 0) then
            return false
        end
        state.seatAt = now + 1.0
        local cam, own = call("LoGetCameraPosition") or {}, call("LoGetSelfData") or {}
        local p, o = cam.p or {}, own.Position or {}
        local f = flight()
        logLine(string.format("SEAT %s cam=%s,%s,%s own=%s,%s,%s hdg=%s nose=%s bank=%s", label,
            num(p.x), num(p.y), num(p.z), num(o.x), num(o.y), num(o.z), num(own.Heading),
            num(f.nose), num(f.bank)))
        return t >= 8
    end
end

local GROUND = {
    { name = "HANDS_OFF", text = "hands and feet OFF all controls for 35 s. The probe moves them now",
        run = function(_, t) return t >= 5 end },
    { name = "SWEEP_PITCH", text = "stick moves forward and back. Hands off", run = sweep("pitch") },
    { name = "SWEEP_ROLL", text = "stick moves left and right. Hands off", run = sweep("roll") },
    { name = "SWEEP_PEDALS", text = "pedals move. Feet off", run = sweep("pedals") },
    { name = "SWEEP_COLLECTIVE", text = "collective moves. Hands off", run = sweep("collective") },
    { name = "COLLECTIVE_DOWN", text = "collective goes back down", run = lowerCollective },
    { name = "SEAT_LEFT", text = "controls are yours. Sit in the LEFT seat (key 1), look ahead",
        run = logSeat("left") },
    { name = "SEAT_RIGHT", text = "switch to the RIGHT seat (key 2), look ahead for 15 s",
        run = function(now, t) return t >= 7 and logSeat("right")(now, t - 7) end },
}

-- ---- Air steps

local function levelAt(f, ias, slack)
    return f.ias and f.vs and f.bank and math.abs(f.ias - ias) <= (slack or SETTLE_IAS_KMH)
        and math.abs(f.vs) <= SETTLE_VS_MPS and math.abs(f.bank) <= SETTLE_BANK_DEG
end

-- Holds `ok` for `seconds` without a break.
local function heldFor(now, ok, seconds)
    if not ok then
        state.okSince = nil
        return false
    end
    state.okSince = state.okSince or now
    return now - state.okSince >= seconds
end

local function trim(ias)
    return function(now)
        return heldFor(now, levelAt(flight(), ias), SETTLE_S + RECORD_S)
    end
end

local function guardReason(f)
    if not (f.bank and f.nose and f.agl and f.ias and f.vs) then
        return "no flight data"
    elseif math.abs(f.bank) > GUARD_BANK_DEG then
        return "bank"
    elseif math.abs(f.nose) > GUARD_NOSE_DEG then
        return "nose"
    elseif f.agl < GUARD_AGL_M then
        return "too low"
    elseif f.ias < GUARD_IAS_KMH then
        return "too slow"
    elseif math.abs(f.vs) > GUARD_VS_MPS then
        return "climb or sink"
    end
    return nil
end

local function nudge(axis, ias)
    return function(now)
        if not fit[axis] then
            logLine("NUDGE " .. axis .. " skipped: no ground fit")
            return true
        end
        local f = flight()
        local value = readArg(ARG[axis])
        if not state.nudgeAt then
            if not value or not heldFor(now, levelAt(f, ias) and not guardReason(f), SETTLE_S) then
                return false
            end
            state.nudgeAt, state.base, state.offset, state.writeAt = now, value, airOffset[axis] or 0, now
            state.tries = (state.tries or 0) + 1
            show("hold still: the probe nudges the " .. axis .. " for 4 s", 4)
        end
        local reason = guardReason(f)
        local since = now - state.nudgeAt
        if not reason and since > 0.3 and since < CATCH_S and value and math.abs(value - state.base) > CATCH_MAX then
            airOffset[axis] = clamp(state.offset + state.base - value, -OFFSET_MAX, OFFSET_MAX)
            logLine(string.format("OFFSET %s %.5f", axis, airOffset[axis]))
            stopWriting()
            if state.tries < MAX_TRIES then
                state.nudgeAt, state.okSince = nil, nil
                show("the " .. axis .. " jumped, trying again. Level off, you have the controls", 6)
                return false
            end
            reason = "control was not where expected"
        end
        if reason then
            stopWriting()
            logLine("NUDGE " .. axis .. " cut short: " .. reason)
            show("nudge stopped (" .. reason .. "), you have the controls", 6)
            return true
        end
        local size, target = NUDGE[axis], state.base
        if since < CATCH_S then
            state.phase = "catch"
            -- Learns where the write really lands, so the pulses start from the player's own position.
            if value and since > 0.15 then
                local step = clamp(state.base - value, -1, 1) * CATCH_RATE_PER_S * (now - state.writeAt)
                state.offset = clamp(state.offset + step, -OFFSET_MAX, OFFSET_MAX)
            end
        elseif since < CATCH_S + PULSE_S then
            state.phase, target = "plus", state.base + size
        elseif since < CATCH_S + 2 * PULSE_S then
            state.phase, target = "minus", state.base - size
        elseif since < CATCH_S + 2 * PULSE_S + RETURN_S then
            state.phase = "return"
        else
            stopWriting()
            airOffset[axis] = state.offset
            logLine(string.format("OFFSET %s %.5f", axis, state.offset))
            show(axis .. " done, you have the controls", 4)
            return true
        end
        state.writeAt = now
        write(axis, (target + state.offset - fit[axis].b) / fit[axis].k)
        return false
    end
end

local AIR = {
    { name = "SETUP", text = "autopilot OFF (stick button). Fly level at 150 km/h, above 400 m. "
        .. "Do not use the trimmer during this flight", limit = 180,
        run = function(now)
            local f = flight()
            return heldFor(now, levelAt(f, 150, 20) and f.agl and f.agl > 300, 3)
        end },
}
local function addSpeed(ias)
    AIR[#AIR + 1] = { name = "TRIM_" .. ias, limit = 120, run = trim(ias),
        text = "fly level at " .. ias .. " km/h, hold it steady for 10 s" }
    for _, axis in ipairs(AXES) do
        AIR[#AIR + 1] = { name = "NUDGE_" .. string.upper(axis) .. "_" .. ias, limit = 60, nudges = axis,
            text = "stay level at " .. ias .. " km/h. Next: a small " .. axis .. " nudge",
            run = nudge(axis, ias) }
    end
end
addSpeed(150)
addSpeed(200)
AIR[#AIR + 1] = { name = "TRIM_230", limit = 120, run = trim(230),
    text = "fly level at 230 km/h, hold it steady for 10 s" }
addSpeed(100)
AIR[#AIR + 1] = { name = "CLIMB", limit = 120,
    text = "climb at 120 km/h with full power for 20 s",
    run = function(now)
        local f = flight()
        return heldFor(now, f.ias and f.vs and math.abs(f.ias - 120) <= 15 and f.vs > 3, 20)
    end }
AIR[#AIR + 1] = { name = "DESCENT", limit = 120,
    text = "descend at 120 km/h, sinking 6 to 8 m/s, for 10 s. Stay above 600 m",
    run = function(now)
        local f = flight()
        return heldFor(now, f.ias and f.vs and math.abs(f.ias - 120) <= 15 and f.vs < -5, 10)
    end }
AIR[#AIR + 1] = { name = "SLOWING", limit = 150,
    text = "level at 60 km/h, hold it steady for 10 s", run = trim(60) }
AIR[#AIR + 1] = { name = "HOVER", limit = 180,
    text = "climb above 800 m and hover there, steady for 10 s",
    run = function(now)
        local v, f = call("LoGetVectorVelocity") or {}, flight()
        local ok = v.x and v.z and f.vs and math.sqrt(v.x * v.x + v.z * v.z) < 4 and math.abs(f.vs) < 1.5
        return heldFor(now, ok, SETTLE_S + RECORD_S)
    end }
AIR[#AIR + 1] = { name = "SINK", limit = 120,
    text = "from the hover, lower the collective SLOWLY until it starts to fall away, then recover: "
        .. "nose down, gain speed. Half press to skip",
    run = function(now)
        local f = flight()
        if f.vs and f.vs < -4 then
            state.sank = true
        end
        return heldFor(now, state.sank and f.ias and f.ias > 80 and f.vs and f.vs > -3, 3)
    end }

-- ---- The run

local function finish(text)
    finished = true
    if state then
        stopWriting()
    end
    show(text, 60)
    if logFile then
        logFile:flush()
    end
end

local function enter(newIndex, now)
    index, stageAt = newIndex, now
    local stage = stages[index]
    while stage and stage.nudges and not fit[stage.nudges] do
        logLine("SKIP " .. stage.name .. ": no ground fit")
        index = index + 1
        stage = stages[index]
    end
    if stage == nil then
        if part == "ground" then
            local missing = {}
            for _, axis in ipairs(AXES) do
                if not fit[axis] then
                    missing[#missing + 1] = axis
                end
            end
            local saved = saveFit()
            show(#missing == 0 and "all four controls measured"
                or "not measured: " .. table.concat(missing, ", "), 20)
            finish("ground part finished, you can quit"
                .. (saved and #missing == 0 and ". Next: the air start" or ""))
        else
            finish("air part finished, you can quit")
        end
        return
    end
    state = { name = stage.name, reads = {} }
    logLine(string.format("STAGE t=%.2f %s", now, stage.name))
    show(string.format("%d/%d: %s", index, #stages, stage.text), stage.limit or 20)
end

local function begin(now)
    local f, rotor = flight(), readArg(ARG_ROTOR) or 0
    if f.agl and f.agl > 20 then
        part, stages, fit = "air", AIR, loadFit()
        for _, axis in ipairs(AXES) do
            logLine("USING " .. axis .. " k=" .. num(fit[axis] and fit[axis].k)
                .. " b=" .. num(fit[axis] and fit[axis].b))
        end
        if next(fit) == nil then
            show("no ground measurement found: recording only, no nudges", 20)
        end
    elseif rotor > 0.05 then
        finish("stopped: the rotor is turning. Start cold and dark, or in the air")
        return
    else
        part, stages, fit = "ground", GROUND, {}
    end
    logLine("PART " .. part)
    enter(1, now)
end

local function tick(now)
    -- A paused game keeps the frame callback running with the clock stopped.
    if lastNow and now <= lastNow then
        return
    end
    lastNow = now
    if stages == nil then
        begin(now)
        return
    end
    local stage = stages[index]
    local press = pressed()
    if press == "full" then
        finish("stopped: full press")
        return
    end
    if now >= nextSampleAt then
        nextSampleAt = now + SAMPLE_S
        sample(now)
    end
    if now >= nextFlushAt and logFile then
        nextFlushAt = now + FLUSH_S
        logFile:flush()
    end
    local timedOut = stage.limit and now - stageAt >= stage.limit
    if press == "half" or timedOut then
        logLine("SKIP " .. stage.name .. (timedOut and ": timed out" or ": half press"))
        stopWriting()
        enter(index + 1, now)
    elseif stage.run(now, now - stageAt) then
        logLine("DONE " .. stage.name)
        stopWriting()
        enter(index + 1, now)
    end
end

function LuaExportStart()
    logFile = io.open(LOG_PATH, "a")
    logLine("=== " .. TOPIC .. " " .. os.date("%Y-%m-%d %H:%M:%S"))
    finished, part, stages, index, state, fit, lastNow = false, nil, nil, nil, {}, {}, nil
    nextSampleAt, nextFlushAt, pressPeak, airOffset = 0, 0, 0, {}
    local ok, result = pcall(function() return require("socket.core").udp() end)
    if ok then
        messageSocket = result
    else
        logLine("no on-screen text: " .. tostring(result))
    end
end

function LuaExportBeforeNextFrame()
    if finished then
        return
    end
    local ok, err = pcall(function()
        local now = LoGetModelTime()
        if type(now) == "number" and now > 1.0 then
            tick(now)
        end
    end)
    if not ok then
        logLine("ERROR " .. tostring(err))
        finish("stopped: script error, see log")
    end
end

function LuaExportStop()
    if messageSocket then
        messageSocket:close()
        messageSocket = nil
    end
    if logFile then
        logFile:close()
        logFile = nil
    end
end
