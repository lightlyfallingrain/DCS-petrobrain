--[[
WB-1 PROBE, third flight: steering an AI wingman in the PLAYER's own group
with a moving waypoint, cancelling it partway, and leaving a hold for a
waypoint.

Video-game context: Petrobrain is a hobby add-on for the DCS World flight
simulation game. This probe commands a simulated AI wingman in a single-
player DCS mission; nothing here touches real hardware.

**This is a probe, not pipeline code.** Deploy by hand to
`Saved Games\DCS\Scripts\Hooks\`, fly, read `dcs.log` (grep
`WingbrainCtrlProbe`), then delete it: it commands the wingman in every
mission it is loaded in.

Results so far and the open questions this one answers:
`wingbrain/research/2026-12-18-wingman-flight-control.md`.

STAGES, in seconds of model time since simulation start. Headings and
altitudes are relative to the player's own at LEG_1.
   10  CENSUS       find player, group and first other unit ("the wingman")
   30  LEG_1        steer 30 deg right, 55 m/s, +50 m
   90  LEG_2        steer 30 deg left, 45 m/s, -50 m
  150  LEG_3        steer straight, 55 m/s, +50 m
  180  CANCEL       resetTask with the point still over 800 m away
  250  HOLD         pushTask Orbit, speed=0
  280  HOLD_TO_WP   setTask waypoint 1.5 km straight ahead, no resetTask first
  350  CLEANUP      resetTask, so the wingman is left uncommanded
  360  END
During the legs the point is put 1.5 km ahead of the wingman again whenever
it is closer than 800 m, checked every 1 s and logged as STEER.
SAMPLE every 2 s from 15 s: position, velocity and Controller:hasTask().

An accepted call is not an obeyed one: judge by the SAMPLE trace.

PREREQUISITE: `Saved Games/DCS/Config/autoexec.cfg` contains
`net.allow_dostring_in = { "scripting" }`.
]]

local DCS = require("DCS")

local LOG_PREFIX = "WingbrainCtrlProbe"
local TICK_INTERVAL_S = 0.5
local SAMPLE_INTERVAL_S = 2.0
local SAMPLE_START_S = 15
local STEER_INTERVAL_S = 1.0
local END_S = 360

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

-- Shared by every waypoint stage. Defined inside the bridged code because
-- the mission environment cannot see this file's locals.
local FLY_TO = [[
    local function flyAhead(heading, speed, alt)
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
                            alt = alt,
                            alt_type = "BARO",
                            type = "Turning Point",
                            action = "Turning Point",
                            speed = speed,
                            speed_locked = true,
                            task = { id = "ComboTask", params = { tasks = {} } },
                        },
                    },
                },
            },
        })
        return x, z, string.format("point x=%.1f z=%.1f hdg=%.0f speed=%.0f alt=%.0f",
            x, z, math.deg(heading) % 360, speed, alt)
    end
]]

local function leg(headingOffsetDeg, speed, altOffset)
    return action(FLY_TO .. string.format([[
    if probe.base == nil then
        local v = player:getVelocity()
        probe.base = { heading = math.atan2(v.z, v.x), alt = player:getPoint().y }
    end
    local steer = {
        heading = probe.base.heading + math.rad(%d),
        speed = %d,
        alt = probe.base.alt + %d,
    }
    local text
    steer.x, steer.z, text = flyAhead(steer.heading, steer.speed, steer.alt)
    probe.steer = steer
    return text
]], headingOffsetDeg, speed, altOffset))
end

local STEER = action(FLY_TO .. [[
    local steer = probe.steer
    if steer == nil then return "idle" end
    local dx, dz = steer.x - p.x, steer.z - p.z
    local dist = math.sqrt(dx * dx + dz * dz)
    if dist >= 800 then return "idle" end
    local text
    steer.x, steer.z, text = flyAhead(steer.heading, steer.speed, steer.alt)
    return string.format("moved at %.0f m: ", dist) .. text
]])

local CANCEL = action([[
    local steer = probe.steer
    probe.steer = nil
    local dist = -1
    if steer ~= nil then
        dist = math.sqrt((steer.x - p.x) ^ 2 + (steer.z - p.z) ^ 2)
    end
    ctrl:resetTask()
    return string.format("resetTask, point still %.0f m away", dist)
]])

local HOLD_TO_WP = action(FLY_TO .. [[
    local v = player:getVelocity()
    local _, _, text = flyAhead(math.atan2(v.z, v.x), 55, p.y + 50)
    return text
]])

local CLEANUP = action([[
    ctrl:resetTask()
    return "resetTask"
]])

local STAGES = {
    { "CENSUS", 10, CENSUS },
    { "LEG_1", 30, leg(30, 55, 50) },
    { "LEG_2", 90, leg(-30, 45, -50) },
    { "LEG_3", 150, leg(0, 55, 50) },
    { "CANCEL", 180, CANCEL },
    { "HOLD", 250, HOLD },
    { "HOLD_TO_WP", 280, HOLD_TO_WP },
    { "CLEANUP", 350, CLEANUP },
}

local probe = {}
local running = false
local startAt, nextTickAt, nextSampleAt, nextSteerAt, stageIndex

function probe.onSimulationStart()
    running = true
    startAt, nextTickAt, nextSampleAt, nextSteerAt, stageIndex = nil, 0, 0, 0, 0
end

function probe.onSimulationFrame()
    if not running then
        return
    end
    -- Model time stands still while paused, so a pause cannot bunch stages.
    local now = DCS.getModelTime()
    if startAt == nil then
        startAt = now
        logi("=== wingman control probe 3 start ===")
    end
    if now < nextTickAt then
        return
    end
    nextTickAt = now + TICK_INTERVAL_S
    local elapsed = now - startAt

    if elapsed > END_S then
        running = false
        logi("=== wingman control probe 3 end ===")
        return
    end

    local stage = STAGES[stageIndex + 1]
    if stage ~= nil and elapsed >= stage[2] then
        stageIndex = stageIndex + 1
        local ok, result = dostring(stage[3])
        logi(string.format("t=%.1f %s: %s %s", elapsed, stage[1], tostring(ok), tostring(result)))
        return
    end
    if now >= nextSteerAt then
        nextSteerAt = now + STEER_INTERVAL_S
        local ok, result = dostring(STEER)
        if not ok or (result ~= "OK|idle" and result ~= "OK|no census") then
            logi(string.format("t=%.1f STEER: %s %s", elapsed, tostring(ok), tostring(result)))
        end
    end
    if elapsed >= SAMPLE_START_S and now >= nextSampleAt then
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
