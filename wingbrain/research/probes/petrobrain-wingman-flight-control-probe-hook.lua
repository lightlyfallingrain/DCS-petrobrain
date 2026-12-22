--[[
WB-1 PROBE, second flight: how an AI wingman in the PLAYER's own group is
released from a hold, and whether it flies a steering waypoint.

Video-game context: Petrobrain is a hobby add-on for the DCS World flight
simulation game. This probe commands a simulated AI wingman in a single-
player DCS mission; nothing here touches real hardware.

**This is a probe, not pipeline code.** Deploy by hand to
`Saved Games\DCS\Scripts\Hooks\`, fly, read `dcs.log` (grep
`WingbrainCtrlProbe`), then delete it: it commands the wingman in every
mission it is loaded in.

First-flight results and the open questions this one answers:
`wingbrain/research/2026-12-18-wingman-flight-control.md`.

STAGES, in seconds of model time since simulation start:
   10  CENSUS       find player, group and first other unit ("the wingman")
   30  HOLD         unit pushTask Orbit, speed=0
   55  POP          popTask -- does ending the hold alone restore formation?
  130  RESET_1      resetTask, skipped when the wingman is back or closing
  200  WAYPOINT     setTask Mission, one point 1.5 km away, 45 deg right of
                    the player's heading, 55 m/s, +50 m
  260  RESET_2      resetTask -- does it restore formation after setTask?
  330  END
SAMPLE every 2 s from 15 s: position, velocity and Controller:hasTask().

HOLD precedes WAYPOINT because setTask clears the task queue, which would
leave popTask nothing to return to.

An accepted call is not an obeyed one: judge by the SAMPLE trace.

PREREQUISITE: `Saved Games/DCS/Config/autoexec.cfg` contains
`net.allow_dostring_in = { "scripting" }`.
]]

local DCS = require("DCS")

local LOG_PREFIX = "WingbrainCtrlProbe"
local TICK_INTERVAL_S = 0.5
local SAMPLE_INTERVAL_S = 2.0
local SAMPLE_START_S = 15
local END_S = 330

local function logi(message)
    log.write(LOG_PREFIX, log.INFO, message)
end

local function dostring(code)
    local callOk, result, success = pcall(net.dostring_in, "scripting", code)
    if not callOk then
        return false, "raised: " .. tostring(result)
    end
    return success ~= false, result
end

-- Bridged code shares one persistent mission environment, so the census
-- stores names there and later stages look the live units up again.
local function bridged(body)
    return [[
local ok, msg = pcall(function()
]] .. body .. [[

end)
return (ok and "OK|" or "ERROR|") .. tostring(msg)
]]
end

local function action(body)
    return bridged([[
    local probe = _G.WingbrainProbe
    if probe == nil then return "no census" end
    local wingman = Unit.getByName(probe.wingmanUnitName)
    local player = Unit.getByName(probe.playerUnitName)
    if wingman == nil or player == nil then return "unit gone" end
    local ctrl = wingman:getController()
    local p = wingman:getPoint()
]] .. body)
end

local CENSUS = bridged([[
    local player = world.getPlayer()
    if player == nil then return "no player unit" end
    local grp = player:getGroup()
    for _, u in pairs(grp:getUnits()) do
        if u:getID() ~= player:getID() then
            _G.WingbrainProbe = {
                playerUnitName = player:getName(),
                wingmanUnitName = u:getName(),
            }
            return "player=" .. player:getName() .. " wingman=" .. u:getName()
                .. " groupId=" .. tostring(grp:getID())
        end
    end
    return "no wingman found (flight of one)"
]])

local SAMPLE = action([[
    local function dump(u, label)
        local q, v = u:getPoint(), u:getVelocity()
        return string.format("%s{x=%.1f,y=%.1f,z=%.1f,vx=%.2f,vy=%.2f,vz=%.2f}",
            label, q.x, q.y, q.z, v.x, v.y, v.z)
    end
    local taskOk, hasTask = pcall(function() return ctrl:hasTask() end)
    return dump(wingman, "wingman") .. " " .. dump(player, "player")
        .. " hasTask=" .. (taskOk and "" or "raised:") .. tostring(hasTask)
]])

local HOLD = action([[
    ctrl:pushTask({
        id = "Orbit",
        params = {
            pattern = AI.Task.OrbitPattern.CIRCLE,
            point = { x = p.x, y = p.z },
            speed = 0,
            altitude = p.y,
        },
    })
    return string.format("pushed Orbit speed=0 x=%.1f z=%.1f alt=%.1f", p.x, p.z, p.y)
]])

local POP = action([[
    ctrl:popTask()
    return "popTask"
]])

local RESET_IF_AWAY = action([[
    local q, v, w = player:getPoint(), player:getVelocity(), wingman:getVelocity()
    local dx, dz = p.x - q.x, p.z - q.z
    local dist = math.sqrt(dx * dx + dz * dz)
    local opening = (dx * (w.x - v.x) + dz * (w.z - v.z)) / math.max(dist, 1)
    local state = string.format("dist=%.0f m opening=%.1f m/s", dist, opening)
    if dist < 400 or opening < -3 then return "skipped, popTask worked: " .. state end
    ctrl:resetTask()
    return "resetTask: " .. state
]])

local WAYPOINT = action([[
    local v = player:getVelocity()
    local heading = math.atan2(v.z, v.x) + math.pi / 4
    local x, z = p.x + 1500 * math.cos(heading), p.z + 1500 * math.sin(heading)
    ctrl:setTask({
        id = "Mission",
        params = {
            airborne = true,
            route = {
                points = {
                    [1] = {
                        x = x,
                        y = z,
                        alt = p.y + 50,
                        alt_type = "BARO",
                        type = "Turning Point",
                        action = "Turning Point",
                        speed = 55,
                        speed_locked = true,
                        task = { id = "ComboTask", params = { tasks = {} } },
                    },
                },
            },
        },
    })
    return string.format("setTask Mission x=%.1f z=%.1f alt=%.1f speed=55", x, z, p.y + 50)
]])

local RESET = action([[
    ctrl:resetTask()
    return "resetTask"
]])

local STAGES = {
    { "CENSUS", 10, CENSUS },
    { "HOLD", 30, HOLD },
    { "POP", 55, POP },
    { "RESET_1", 130, RESET_IF_AWAY },
    { "WAYPOINT", 200, WAYPOINT },
    { "RESET_2", 260, RESET },
}

local probe = {}
local running = false
local startAt, nextTickAt, nextSampleAt, stageIndex

function probe.onSimulationStart()
    running = true
    startAt, nextTickAt, nextSampleAt, stageIndex = nil, 0, 0, 0
end

function probe.onSimulationFrame()
    if not running then
        return
    end
    -- Model time stands still while paused, so a pause cannot bunch stages.
    local now = DCS.getModelTime()
    if startAt == nil then
        startAt = now
        logi("=== wingman control probe 2 start ===")
    end
    if now < nextTickAt then
        return
    end
    nextTickAt = now + TICK_INTERVAL_S
    local elapsed = now - startAt

    if elapsed > END_S then
        running = false
        logi("=== wingman control probe 2 end ===")
        return
    end

    local stage = STAGES[stageIndex + 1]
    if stage ~= nil and elapsed >= stage[2] then
        stageIndex = stageIndex + 1
        local ok, result = dostring(stage[3])
        logi(string.format("t=%.1f %s: %s %s", elapsed, stage[1], tostring(ok), tostring(result)))
    elseif elapsed >= SAMPLE_START_S and now >= nextSampleAt then
        nextSampleAt = now + SAMPLE_INTERVAL_S
        local ok, result = dostring(SAMPLE)
        logi(string.format("t=%.1f SAMPLE: %s %s", elapsed, tostring(ok), tostring(result)))
    end
end

function probe.onSimulationStop()
    running = false
end

DCS.setUserCallbacks(probe)

logi("hook loaded")
