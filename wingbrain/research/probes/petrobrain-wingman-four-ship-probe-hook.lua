--[[
WB-B9 — Single-player DCS World four-ship steering probe.

Set up an air-start Mi-24P flight with four aircraft in a single group named
WB-B9-PROBE. Put the player in slot 1 and name the units WB-B9-1 through
WB-B9-4 in Mission Editor slot order. Use flat, open terrain, a straight
route and a safe cruise altitude. Keep lead on course at about 190 km/h.
Disable other Wingbrain steering and remove any other flight-control probes.

Enable net.allow_dostring_in = { "scripting" } in Saved Games/DCS/Config/autoexec.cfg.
Install this file under Saved Games/DCS/Scripts/Hooks for the test sortie.
Remove it afterward. The hook only arms for the named four-ship setup.

At 10 s it checks the group. At 30 s it gives Three a waypoint 3 km away,
60 degrees right of lead's course, at lead's current altitude and speed.
At 75 s it releases Three's task. Sampling ends at 195 s of model time.
For a separate Four-only run, set TARGET_SLOT to 4 and restart the mission.

Filter dcs.log for WingbrainFourShipProbe. Compare Two and Four with lead
and Three during Three's departure, then observe rejoin. The samples log
DCS world coordinates and velocities, group IDs and horizontal distances
in metres. Confirm the commanded aircraft actually turned before drawing
conclusions. Keep the log for both runs if testing Four separately.
]]

local DCS = require("DCS")

local TARGET_SLOT = 3
local LOG_PREFIX = "WingbrainFourShipProbe"
local SAMPLE_INTERVAL_S = 2

local function logInfo(message)
    log.write(LOG_PREFIX, log.INFO, message)
end

local function runInMission(body)
    local code = [[
local ok, result = pcall(function()
    local player = assert(world.getPlayer(), "no player aircraft")
    local group = player:getGroup()
    assert(group:getName() == "WB-B9-PROBE", "wrong player group")
    assert(player:getName() == "WB-B9-1", "player must be WB-B9-1")
    assert(group:getSize() == 4, "expected four live aircraft")
    local units = {}
    for slot = 1, 4 do
        local unit = assert(Unit.getByName("WB-B9-" .. slot), "missing slot " .. slot)
        assert(unit:isExist() and unit:getGroup():getID() == group:getID(),
            "slot " .. slot .. " is outside the player group")
        units[slot] = unit
    end
    local target = units[]] .. TARGET_SLOT .. [[]
    assert(target and target ~= player, "invalid target")
]] .. body .. [[

end)
return (ok and "OK|" or "ERROR|") .. tostring(result)
]]
    local called, result, success = pcall(net.dostring_in, "scripting", code)
    local ok = called and success ~= false and type(result) == "string"
        and result:sub(1, 3) == "OK|"
    return ok, tostring(result)
end

local CENSUS = [[
    return "group=" .. group:getID() .. " target=" .. target:getName()
]]

local DEPART = [[
    assert(player:inAir() and target:inAir(), "lead and target must be airborne")
    local v = player:getVelocity()
    local speed = math.sqrt(v.x * v.x + v.z * v.z)
    assert(speed >= 30 and speed <= 65, "lead speed outside probe setup")
    local heading = math.atan2(v.z, v.x) + math.rad(60)
    local p = target:getPoint()
    local x = p.x + 3000 * math.cos(heading)
    local z = p.z + 3000 * math.sin(heading)
    local altitude = player:getPoint().y
    target:getController():setTask({
        id = "Mission",
        params = {
            airborne = true,
            route = {
                points = {
                    {
                        x = x,
                        y = z,
                        alt = altitude,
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
    return string.format("%s waypoint x=%.1f z=%.1f alt=%.1f speed=%.1f heading=%.1f",
        target:getName(), x, z, altitude, speed, math.deg(heading) % 360)
]]

local RELEASE = [[
    target:getController():resetTask()
    return target:getName() .. " resetTask"
]]

local SAMPLE = [[
    local function distance(a, b)
        return math.sqrt((a.x - b.x) ^ 2 + (a.z - b.z) ^ 2)
    end
    local leadPoint = player:getPoint()
    local targetPoint = target:getPoint()
    local rows = {}
    for slot, unit in ipairs(units) do
        local p, v = unit:getPoint(), unit:getVelocity()
        rows[slot] = string.format(
            "%d{group=%s x=%.1f y=%.1f z=%.1f vx=%.2f vy=%.2f vz=%.2f lead=%.1f target=%.1f}",
            slot, tostring(unit:getGroup():getID()), p.x, p.y, p.z, v.x, v.y, v.z,
            distance(p, leadPoint), distance(p, targetPoint))
    end
    return table.concat(rows, " ")
]]

local stages = {
    { time = 10, name = "CENSUS", body = CENSUS },
    { time = 30, name = "DEPART", body = DEPART },
    { time = 75, name = "RELEASE", body = RELEASE },
}

local callbacks = {}
local running = false
local startAt, stageIndex, nextSample

function callbacks.onSimulationStart()
    running = TARGET_SLOT == 3 or TARGET_SLOT == 4
    startAt, stageIndex, nextSample = nil, 1, 10
end

function callbacks.onSimulationFrame()
    if not running then
        return
    end
    local now = DCS.getModelTime()
    startAt = startAt or now
    local elapsed = now - startAt

    local stage = stages[stageIndex]
    if stage and elapsed >= stage.time then
        local ok, result = runInMission(stage.body)
        logInfo(string.format("t=%.1f %s %s", elapsed, stage.name, result))
        stageIndex = stageIndex + 1
        if not ok then
            running = false
            return
        end
    end

    if elapsed >= nextSample then
        local _, result = runInMission(SAMPLE)
        logInfo(string.format("t=%.1f SAMPLE %s", elapsed, result))
        nextSample = elapsed + SAMPLE_INTERVAL_S
    end
    if elapsed >= 195 then
        running = false
        logInfo("END")
    end
end

function callbacks.onSimulationStop()
    running = false
end

DCS.setUserCallbacks(callbacks)
