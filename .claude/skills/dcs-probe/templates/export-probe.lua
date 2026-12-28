--[[
PROBE: <question this settles>

Petrobrain is a single-player DCS World video game add-on; nothing here controls real hardware.
Probe, not pipeline code. Replaces the production Export.lua: Petrovich does not work meanwhile.

OUTCOMES   yes: <observation>   no: <observation>   not settled: <observation>
STAGES     see STAGES below; each is announced on screen
NEEDS      petrobrain-probe-messages-hook.lua in Saved Games\DCS\Scripts\Hooks\; <mission setup>
DEPLOY     copy over Saved Games\DCS\Scripts\Export.lua, restart the mission;
           afterwards copy the repository's Export.lua back
CONTROL    Mi-24P pilot intercom trigger: half press = next stage, full press = stop
LOG        Saved Games\DCS\Logs\petrobrain-probe-TOPIC.log
]]

local TOPIC = "TOPIC"
local LOG_PATH = lfs.writedir() .. "Logs\\petrobrain-probe-" .. TOPIC .. ".log"
local MESSAGE_PORT = 7809
local SAMPLE_S = 0.2
local ARG_PILOT_PTT = 738
local HALF_PRESS, FULL_PRESS = 0.3, 0.75

local WATCHED_ARGS = { 1103 }

-- seconds: advance by itself after that time; without it the player's half press advances.
-- start: function run once on entry.
local STAGES = {
    { name = "BASELINE", text = "hands off for 10 s", seconds = 10 },
    { name = "PEDAL", text = "hold full RIGHT pedal, half-press the trigger when steady" },
}
-- Puts back every switch and releases every command the probe touched.
local function cleanup()
end

local logFile, messageSocket
local index, stageAt, nextSampleAt, pressPeak, finished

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
    local ok, err = pcall(cleanup)
    logLine("CLEANUP " .. (ok and "ok" or tostring(err)))
    show(text, 60)
end

local function enter(newIndex, now)
    index, stageAt = newIndex, now
    local stage = STAGES[index]
    if stage == nil then
        finish("finished, you can quit")
        return
    end
    logLine(string.format("STAGE t=%.2f %s", now, stage.name))
    show(string.format("%d/%d: %s", index, #STAGES, stage.text), stage.seconds or 600)
    if stage.start then
        stage.start()
    end
end

-- Returns "half" or "full" once, when the trigger is released.
local function pressed()
    local value = readArg(ARG_PILOT_PTT) or 0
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
    local values = {}
    for _, arg in ipairs(WATCHED_ARGS) do
        values[#values + 1] = string.format("a%d=%s", arg, tostring(readArg(arg)))
    end
    logLine(string.format("SAMPLE t=%.2f %s %s", now, STAGES[index].name, table.concat(values, " ")))
end

local function tick(now)
    if index == nil then
        enter(1, now)
        return
    end
    local press = pressed()
    if press == "full" then
        finish("stopped: full press")
        return
    end
    local stage = STAGES[index]
    if (stage.seconds and now - stageAt >= stage.seconds) or (not stage.seconds and press == "half") then
        enter(index + 1, now)
    elseif now >= nextSampleAt then
        nextSampleAt = now + SAMPLE_S
        sample(now)
    end
end

function LuaExportStart()
    logFile = io.open(LOG_PATH, "a")
    logLine("=== " .. TOPIC .. " " .. os.date("%Y-%m-%d %H:%M:%S"))
    index, nextSampleAt, pressPeak, finished = nil, 0, 0, false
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
        if type(now) == "number" then
            tick(now)
        end
    end)
    if not ok then
        logLine("ERROR " .. tostring(err))
        finish("stopped: script error, see log")
    end
end

function LuaExportStop()
    if not finished then
        pcall(cleanup)
    end
    if messageSocket then
        messageSocket:close()
        messageSocket = nil
    end
    if logFile then
        logFile:close()
        logFile = nil
    end
end
