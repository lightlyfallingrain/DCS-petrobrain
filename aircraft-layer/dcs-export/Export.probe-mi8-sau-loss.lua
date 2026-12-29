--[[
PROBE (BL-21 stage 3): which cockpit argument shows that the Mi-8's SAU has lost its power?

Petrobrain is a single-player DCS World video game add-on; nothing here controls real hardware.
Probe, not pipeline code. Replaces the production Export.lua: Petrovich does not work meanwhile.
It only reads; it never moves a control or a switch.

OUTCOMES   yes: argument 783 (lamp SAU pitch/roll ON) goes from lit to dark and comes back
           no: 783 does not change; the log lists every argument that did
           not settled: 783 was dark at the start (SAU not on, or not the right lamp)
STAGES     see STAGES below; each is announced on screen
NEEDS      petrobrain-probe-messages-hook.lua in Saved Games\DCS\Scripts\Hooks\; Mi-8MTV2, hot start
DEPLOY     copy over Saved Games\DCS\Scripts\Export.lua, restart the mission;
           afterwards copy the repository's Export.lua back
CONTROL    stick trigger of either seat: half press = next stage, full press = stop
LOG        Saved Games\DCS\Logs\petrobrain-probe-mi8-sau-loss.log
]]

local TOPIC = "mi8-sau-loss"
local LOG_PATH = lfs.writedir() .. "Logs\\petrobrain-probe-" .. TOPIC .. ".log"
local MESSAGE_PORT = 7809
local PTT_ARGS = { 182, 225 }
local HALF_PRESS, FULL_PRESS = 0.3, 0.75
local SAMPLE_S = 0.5
local ARG_LAMP = 783
local LIT = 0.05
-- Lamps of the SAU panel, its ON button, IN-4 needles, 36 V transformer switch, autopilot breakers.
local WATCHED_ARGS = { 781, 782, 783, 784, 785, 138, 870, 122, 123, 124, 125, 149, 620, 621, 622, 42 }
local LAST_ARG = 1000
-- An argument counts as changed when its range in one snapshot lies clear of the other's by this much.
local CHANGED = 0.02

-- snap: every argument is read twice a second during the stage and kept as a range under that name.
local STAGES = {
    { name = "READY", text = "press SAU pitch/roll ON, check it is lit. Then half-press the trigger" },
    { name = "BEFORE", text = "measuring for 5 s, touch nothing", seconds = 5, snap = "before" },
    { name = "TRIP", text = "take the SAU's power away the way you did before (inverters). Half-press when it is off" },
    { name = "AFTER", text = "measuring for 5 s, touch nothing", seconds = 5, snap = "after" },
    { name = "RESTORE", text = "inverters back on, SAU pitch/roll ON again. Half-press when it is lit" },
    { name = "AGAIN", text = "measuring for 5 s, touch nothing", seconds = 5, snap = "again" },
}

local logFile, messageSocket
local index, stageAt, nextSampleAt, pressPeak, finished, snaps, lastNow

local function logLine(text)
    if logFile then
        logFile:write(text .. "\n")
        logFile:flush()
    end
end

local function show(text, seconds)
    logLine("MESSAGE " .. text)
    if messageSocket then
        messageSocket:sendto(string.format("%d|%s", seconds or 20, text), "127.0.0.1", MESSAGE_PORT)
    end
end

local function readArg(arg)
    local ok, value = pcall(function() return GetDevice(0):get_argument_value(arg) end)
    return ok and tonumber(value) or nil
end

local function finish(text)
    finished = true
    show(text, 60)
end

local function lampRange(name)
    return snaps[name] and snaps[name][ARG_LAMP]
end

local function result()
    for arg = 1, LAST_ARG do
        local a, b, c = snaps.before[arg], snaps.after[arg], snaps.again[arg]
        if a and b and c and (b.lo - a.hi > CHANGED or a.lo - b.hi > CHANGED) then
            logLine(string.format("CHANGED %d before=%.3f..%.3f after=%.3f..%.3f again=%.3f..%.3f",
                arg, a.lo, a.hi, b.lo, b.hi, c.lo, c.hi))
        end
    end
    local a, b, c = lampRange("before"), lampRange("after"), lampRange("again")
    local text
    if not (a and b and c) then
        text = "no: the lamp could not be read"
    elseif a.lo <= LIT then
        text = "not settled: the SAU lamp was dark at the start"
    elseif b.hi > LIT then
        text = "no: the lamp stayed lit without power"
    elseif c.lo <= LIT then
        text = "yes: the lamp went dark with the power (it did not come back on)"
    else
        text = "yes: the lamp follows the SAU's power"
    end
    show(text, 20)
    finish("finished, you can quit")
end

local function enter(newIndex, now)
    index, stageAt, nextSampleAt = newIndex, now, now
    local stage = STAGES[index]
    if stage == nil then
        for _, name in ipairs({ "before", "after", "again" }) do
            if not snaps[name] then
                finish("stopped: a measurement is missing")
                return
            end
        end
        result()
        return
    end
    logLine(string.format("STAGE t=%.2f %s", now, stage.name))
    show(string.format("%d/%d: %s", index, #STAGES, stage.text), stage.seconds or 600)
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
    local stage, values = STAGES[index], {}
    for _, arg in ipairs(WATCHED_ARGS) do
        values[#values + 1] = string.format("a%d=%s", arg, tostring(readArg(arg)))
    end
    logLine(string.format("SAMPLE t=%.2f %s %s", now, stage.name, table.concat(values, " ")))
    if stage.snap then
        local snap = snaps[stage.snap] or {}
        snaps[stage.snap] = snap
        for arg = 1, LAST_ARG do
            local value = readArg(arg)
            if value then
                local range = snap[arg]
                if range then
                    range.lo, range.hi = math.min(range.lo, value), math.max(range.hi, value)
                else
                    snap[arg] = { lo = value, hi = value }
                end
            end
        end
    end
end

local function tick(now)
    -- A paused game keeps the frame callback running with the clock stopped.
    if lastNow and now <= lastNow then
        return
    end
    lastNow = now
    if index == nil then
        enter(1, now)
        return
    end
    local press = pressed()
    if press == "full" then
        finish("stopped: full press")
        return
    end
    if now >= nextSampleAt then
        nextSampleAt = now + SAMPLE_S
        sample(now)
    end
    local stage = STAGES[index]
    if (stage.seconds and now - stageAt >= stage.seconds) or (not stage.seconds and press == "half") then
        enter(index + 1, now)
    end
end

function LuaExportStart()
    logFile = io.open(LOG_PATH, "a")
    logLine("=== " .. TOPIC .. " " .. os.date("%Y-%m-%d %H:%M:%S"))
    index, nextSampleAt, pressPeak, finished, snaps, lastNow = nil, 0, 0, false, {}, nil
    local ok, result_ = pcall(function() return require("socket.core").udp() end)
    if ok then
        messageSocket = result_
    else
        logLine("no on-screen text: " .. tostring(result_))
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
