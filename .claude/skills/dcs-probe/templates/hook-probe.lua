--[[
PROBE: <question this settles>

Petrobrain is a single-player DCS World video game add-on; nothing here controls real hardware.
Probe, not pipeline code.

OUTCOMES   yes: <observation>   no: <observation>   not settled: <observation>
STAGES     see STAGES below; each is announced on screen
NEEDS      net.allow_dostring_in = { "scripting" } in Saved Games\DCS\Config\autoexec.cfg; <mission setup>
DEPLOY     copy to Saved Games\DCS\Scripts\Hooks\, restart DCS; delete afterwards
LOG        Saved Games\DCS\Logs\petrobrain-probe-TOPIC.log
]]

local DCS = require("DCS")

local TOPIC = "TOPIC"
local LOG_PATH = lfs.writedir() .. "Logs\\petrobrain-probe-" .. TOPIC .. ".log"
local TICK_S = 0.5
local SAMPLE_S = 2.0

-- Runs in the mission scripting state. Returns "OK|<value>" or "ERROR|<reason>".
local function bridged(body)
    return [[
local ok, value = pcall(function()
]] .. body .. [[

end)
return (ok and "OK|" or "ERROR|") .. tostring(value)
]]
end

local SAMPLE = bridged([[
    local unit = world.getPlayer()
    if unit == nil then error("no player unit") end
    local p, v = unit:getPoint(), unit:getVelocity()
    return string.format("x=%.0f y=%.0f z=%.0f vx=%.1f vy=%.1f vz=%.1f", p.x, p.y, p.z, v.x, v.y, v.z)
]])

local ABOVE_300 = bridged([[
    local p = world.getPlayer():getPoint()
    return p.y - land.getHeight({ x = p.x, y = p.z }) > 300
]])

-- text: the instruction shown. seconds: length, or the timeout when `done` is set.
-- start: code run once on entry. done: code that returns true when the stage is complete.
local STAGES = {
    { name = "CLIMB", text = "climb above 300 m", seconds = 120, done = ABOVE_300 },
    { name = "LEVEL", text = "fly straight and level for 20 s", seconds = 20 },
}
-- Code that undoes whatever the probe changed (remove spawned groups, reset AI tasks), or nil.
local CLEANUP = nil

local probe = {}
local running = false
local logFile, index, stageAt, nextTickAt, nextSampleAt, doneTurn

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

local function show(text, seconds)
    logLine("MESSAGE " .. text)
    local result = bridge(string.format('trigger.action.outText(%q, %d, true) return "OK|"', "PROBE: " .. text, seconds or 20))
    if result:sub(1, 3) ~= "OK|" then
        logLine("on-screen text failed: " .. result)
    end
end

local function finish(text)
    running = false
    if CLEANUP then
        logLine("CLEANUP " .. bridge(CLEANUP))
    end
    show(text, 60)
end

local function enter(newIndex, now)
    index, stageAt = newIndex, now
    local stage = STAGES[index]
    if stage == nil then
        finish("finished, you can quit")
        return
    end
    logLine(string.format("STAGE t=%.1f %s", now, stage.name))
    show(string.format("%d/%d: %s", index, #STAGES, stage.text), stage.seconds)
    if stage.start then
        local result = bridge(stage.start)
        logLine("START " .. result)
        if result:sub(1, 3) ~= "OK|" then
            finish("stopped: " .. stage.name .. " could not start")
        end
    end
end

-- At most one measuring bridge call per tick.
local function tick(now)
    if index == nil then
        local unit = DCS.getPlayerUnit()
        if unit ~= nil and unit ~= "" then
            enter(1, now)
        end
        return
    end
    local stage = STAGES[index]
    if now - stageAt >= stage.seconds then
        if stage.done then
            logLine("TIMEOUT " .. stage.name)
        end
        enter(index + 1, now)
        return
    end
    doneTurn = not doneTurn
    if stage.done and doneTurn then
        local result = bridge(stage.done)
        if result == "OK|true" then
            logLine(string.format("DONE t=%.1f %s", now, stage.name))
            enter(index + 1, now)
        elseif result ~= "OK|false" then
            logLine("CHECK " .. result)
        end
    elseif now >= nextSampleAt then
        nextSampleAt = now + SAMPLE_S
        logLine(string.format("SAMPLE t=%.1f %s %s", now, stage.name, bridge(SAMPLE)))
    end
end

function probe.onSimulationStart()
    logFile = io.open(LOG_PATH, "a")
    logLine("=== " .. TOPIC .. " " .. os.date("%Y-%m-%d %H:%M:%S"))
    index, nextTickAt, nextSampleAt, doneTurn = nil, 0, 0, false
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
    running = false
    if logFile then
        logFile:close()
        logFile = nil
    end
end

DCS.setUserCallbacks(probe)
