--[[
WB-1 PROBE (attack half): can a script make an AI wingman in the PLAYER's own
group attack one chosen unit with one chosen weapon, and get it back?

Video-game context: Petrobrain is a hobby add-on for the DCS World flight
simulation game. This probe commands a simulated AI wingman against simulated
ground vehicles in a single-player DCS mission; nothing here touches real
hardware.

**This is a probe, not pipeline code.** Deploy by hand to
`Saved Games\DCS\Scripts\Hooks\`, fly, read `dcs.log` (grep
`WingbrainAtkProbe`), then delete it: it places targets and commands the
wingman in every mission it is loaded in.

Background: `wingbrain/research/2026-12-19-wingman-attack-control.md`.

NO MISSION EDITING. Each run places its own hostile group of two BTR-70s,
set to hold fire, on land 4.5-6.5 km from the wingman and towards where the
player is heading, in line of sight. The wingman is ordered onto the farther
one, so hitting the nearer one shows the unit id was not honoured. The group
is removed after the run.

RUNS
  1 ATGM      weaponType AntiTankMissile
  2 ROCKETS   weaponType AnyRocket
  3 CANNON    weaponType Cannons
  4 ANY       no weaponType, the AI chooses
  5 BOMBS     weaponType AnyBomb, which the wingman does not carry
  6 CANCEL    ATGM order, resetTask after 10 s
Each run: SITE (place targets) -> ATTACK (until the target is dead or 120 s)
-> WATCH (45 s with no command: does it rejoin by itself?) -> resetTask ->
REGROUP (until within 600 m of the player, or 75 s). In CANCEL the reset comes
before WATCH.

The first order is given with no rules-of-engagement or knowTarget call, to
learn whether they are needed. If a run has fired nothing after 45 s, ROE
OPEN_FIRE is set; after 75 s, knowTarget is called. Both are logged.

SAMPLE every 2 s: positions, wingman velocity, hasTask, unit states, ammo and
events since the last sample. An accepted call is not an obeyed one: judge by
these. Stage names are also shown on screen.

PREREQUISITES: `Saved Games/DCS/Config/autoexec.cfg` contains
`net.allow_dostring_in = { "scripting" }`; the wingman carries ATGMs and
rockets.
]]

local DCS = require("DCS")

local LOG_PREFIX = "WingbrainAtkProbe"
local TICK_INTERVAL_S = 0.5
local SAMPLE_INTERVAL_S = 2.0
local START_S = 15
local SITE_RETRY_S = 5
local ARM_S = 5
local ROE_AFTER_S = 45
local KNOW_AFTER_S = 75
local ATTACK_TIMEOUT_S = 120
local CANCEL_AFTER_S = 10
local WATCH_S = 45
local REGROUP_DISTANCE_M = 600
local REGROUP_TIMEOUT_S = 75

local RUNS = {
    { label = "ATGM", weaponType = 131072 },
    { label = "ROCKETS", weaponType = 30720 },
    { label = "CANNON", weaponType = 805306368 },
    { label = "ANY" },
    { label = "BOMBS", weaponType = 2147485694 },
    { label = "CANCEL", weaponType = 131072, cancel = true },
}

local function logi(message)
    log.write(LOG_PREFIX, log.INFO, message)
end

local function dostring(code)
    local callOk, result, success = pcall(net.dostring_in, "scripting", code)
    if not callOk then
        return "ERROR|raised: " .. tostring(result)
    end
    if success == false then
        return "ERROR|" .. tostring(result)
    end
    return tostring(result)
end

-- Bridged code shares one persistent mission environment, so the census
-- stores names there and later calls look the live units up again.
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
    local probe = _G.WingbrainAtkProbe
    if probe == nil then error("no census") end
    local wingman = Unit.getByName(probe.wingmanName)
    local player = Unit.getByName(probe.playerName)
    if wingman == nil or player == nil then error("wingman or player gone") end
    local ctrl = wingman:getController()
    local p = wingman:getPoint()
]] .. body)
end

local CENSUS = bridged([[
    local player = world.getPlayer()
    if player == nil then error("no player unit") end
    local wingman
    for _, u in pairs(player:getGroup():getUnits()) do
        if u:getID() ~= player:getID() then wingman = u break end
    end
    if wingman == nil then error("no wingman (flight of one)") end

    local enemySide = player:getCoalition() == coalition.side.RED
        and coalition.side.BLUE or coalition.side.RED
    local enemyCountry
    for _, id in pairs(country.id) do
        if coalition.getCountryCoalition(id) == enemySide then enemyCountry = id break end
    end
    if enemyCountry == nil then error("no country on the enemy side") end

    local probe = {
        playerName = player:getName(),
        wingmanName = wingman:getName(),
        enemyCountry = enemyCountry,
        events = {},
        order = {},
        shots = 0,
    }
    _G.WingbrainAtkProbe = probe

    local kinds = {}
    for _, name in ipairs({ "S_EVENT_SHOT", "S_EVENT_HIT", "S_EVENT_DEAD", "S_EVENT_CRASH",
        "S_EVENT_KILL", "S_EVENT_SHOOTING_START", "S_EVENT_SHOOTING_END" }) do
        if world.event[name] ~= nil then kinds[world.event[name] ] = name:sub(9) end
    end
    local function call(object, method)
        if object == nil then return "nil" end
        local callOk, value = pcall(function() return object[method](object) end)
        return callOk and tostring(value) or "?"
    end
    local handler = {}
    function handler:onEvent(event)
        pcall(function()
            local kind = kinds[event.id]
            if kind == nil then return end
            local by, at = call(event.initiator, "getName"), call(event.target, "getName")
            local ours = by == probe.wingmanName or by:find("WBProbe", 1, true)
                or at:find("WBProbe", 1, true)
            if not ours then return end
            if by == probe.wingmanName and (kind == "SHOT" or kind == "SHOOTING_START") then
                probe.shots = probe.shots + 1
            end
            local weapon = event.weapon_name or call(event.weapon, "getTypeName")
            local key = kind .. " by=" .. by .. " at=" .. at .. " weapon=" .. tostring(weapon)
            if probe.events[key] == nil then
                probe.events[key] = 0
                probe.order[#probe.order + 1] = key
            end
            probe.events[key] = probe.events[key] + 1
        end)
    end
    world.addEventHandler(handler)

    return string.format("player=%s wingman=%s enemyCountry=%s",
        probe.playerName, probe.wingmanName, tostring(enemyCountry))
]])

local function siteCode(run)
    return action(string.format([[
    local run = %d
    local v = player:getVelocity()
    local course = math.atan2(v.z, v.x)
    local function dry(x, z)
        local s = land.getSurfaceType({ x = x, y = z })
        return s == land.SurfaceType.LAND or s == land.SurfaceType.ROAD
    end
    local function visible(x, z)
        return land.isVisible(p, { x = x, y = land.getHeight({ x = x, y = z }) + 3, z = z })
    end
    for step = 0, 12 do
        for _, sign in ipairs({ 1, -1 }) do
            local bearing = course + sign * step * math.rad(7.5)
            local cx, cz = math.cos(bearing), math.sin(bearing)
            for _, dist in ipairs({ 5000, 5500, 6000, 6300, 4500 }) do
                local nx, nz = p.x + dist * cx, p.z + dist * cz
                local fx, fz = nx + 200 * cx, nz + 200 * cz
                if dry(nx, nz) and dry(fx, fz) and visible(nx, nz) and visible(fx, fz) then
                    local name = "WBProbe-" .. run
                    coalition.addGroup(probe.enemyCountry, Group.Category.GROUND, {
                        name = name,
                        task = "Ground Nothing",
                        x = nx,
                        y = nz,
                        units = {
                            { name = name .. "-near", type = "BTR-70", skill = "Average",
                              x = nx, y = nz, heading = 0 },
                            { name = name .. "-target", type = "BTR-70", skill = "Average",
                              x = fx, y = fz, heading = 0 },
                        },
                    })
                    probe.group, probe.near, probe.target = name, name .. "-near", name .. "-target"
                    probe.shots = 0
                    return string.format("placed %%s at %%.0f m, %%.0f deg off course, x=%%.0f z=%%.0f",
                        name, dist, math.deg(sign * step * math.rad(7.5)), nx, nz)
                end
            end
        end
    end
    return "NOSITE"
]], run))
end

local DISARM = action([[
    local group = Group.getByName(probe.group)
    if group == nil then error("target group missing") end
    group:getController():setOption(AI.Option.Ground.id.ROE, AI.Option.Ground.val.ROE.WEAPON_HOLD)
    return "targets hold fire, units=" .. tostring(group:getSize())
]])

local function attackCode(weaponType)
    local weapon = weaponType and string.format("%.0f", weaponType) or "nil"
    return action(string.format([[
    local target = Unit.getByName(probe.target)
    if target == nil then error("target missing") end
    ctrl:pushTask({
        id = "AttackUnit",
        params = { unitId = target:getID(), weaponType = %s },
    })
    return "pushed AttackUnit " .. probe.target .. " unitId=" .. tostring(target:getID())
        .. " weaponType=%s"
]], weapon, weapon))
end

local SET_ROE = action([[
    ctrl:setOption(AI.Option.Air.id.ROE, AI.Option.Air.val.ROE.OPEN_FIRE)
    return "ROE OPEN_FIRE"
]])

local KNOW_TARGET = action([[
    local target = Unit.getByName(probe.target)
    if target == nil then error("target missing") end
    ctrl:knowTarget(target, true, true)
    return "knowTarget " .. probe.target
]])

local RESET = action([[
    ctrl:resetTask()
    return "resetTask"
]])

local CLEANUP = action([[
    local group = probe.group and Group.getByName(probe.group)
    if group ~= nil then group:destroy() end
    probe.group, probe.near, probe.target = nil, nil, nil
    return "targets removed"
]])

-- The hook reads alive=, shots= and dist= back out of this line.
local SAMPLE = action([[
    local q, v = player:getPoint(), wingman:getVelocity()
    local function life(name)
        local u = name and Unit.getByName(name)
        if u == nil or not u:isExist() then return 0 end
        return u:getLife()
    end
    local target = probe.target and Unit.getByName(probe.target)
    local range = -1
    if target ~= nil and target:isExist() then
        local r = target:getPoint()
        range = math.sqrt((r.x - p.x) ^ 2 + (r.z - p.z) ^ 2)
    end
    local ammo = {}
    for _, a in ipairs(wingman:getAmmo() or {}) do
        ammo[#ammo + 1] = tostring(a.desc and a.desc.typeName):gsub("^weapons%.", "") .. "=" .. tostring(a.count)
    end
    local events = {}
    for _, key in ipairs(probe.order) do
        events[#events + 1] = key .. " n=" .. probe.events[key]
    end
    probe.events, probe.order = {}, {}
    return string.format(
        "alive=%d shots=%d dist=%.0f range=%.0f near=%.1f target=%.1f hasTask=%s"
            .. " wingman{x=%.0f,y=%.0f,z=%.0f,vx=%.1f,vy=%.1f,vz=%.1f} player{x=%.0f,y=%.0f,z=%.0f}"
            .. " ammo[%s] events[%s]",
        life(probe.target) >= 1 and 1 or 0, probe.shots,
        math.sqrt((p.x - q.x) ^ 2 + (p.z - q.z) ^ 2), range,
        life(probe.near), life(probe.target), tostring(ctrl:hasTask()),
        p.x, p.y, p.z, v.x, v.y, v.z, q.x, q.y, q.z,
        table.concat(ammo, " "), table.concat(events, "; "))
]])

local probe = {}
local running = false
local startAt, nextTickAt, nextSampleAt
local state, stateAt, runIndex
local censusDone, roeSet, knowSet, siteTriedAt

local function show(text)
    dostring(string.format("trigger.action.outText(%q, 12)", "PROBE: " .. text))
end

function probe.onSimulationStart()
    running = true
    startAt, nextTickAt, nextSampleAt = nil, 0, 0
    state, stateAt, runIndex, censusDone = "CENSUS", 0, 0, false
end

function probe.onSimulationFrame()
    if not running then
        return
    end
    local now = DCS.getModelTime()
    if startAt == nil then
        startAt = now
        logi("=== wingman attack probe start ===")
    end
    if now < nextTickAt then
        return
    end
    nextTickAt = now + TICK_INTERVAL_S
    local t = now - startAt
    local run = RUNS[runIndex]

    local function report(name, result)
        logi(string.format("t=%.1f %s %s: %s", t, run and run.label or "-", name, result))
        return result:sub(1, 3) == "OK|"
    end
    local function enter(newState)
        state, stateAt = newState, t
    end
    local function nextRun()
        runIndex = runIndex + 1
        run = RUNS[runIndex]
        if run == nil then
            running = false
            logi("=== wingman attack probe end ===")
            show("finished, you can quit")
            return
        end
        roeSet, knowSet, siteTriedAt = false, false, -SITE_RETRY_S
        enter("SITE")
    end

    if state == "CENSUS" then
        if t >= START_S then
            if report("CENSUS", dostring(CENSUS)) then
                censusDone = true
                nextRun()
            else
                running = false
                show("stopped, no wingman or no enemy country")
            end
        end
        return
    end

    local sample
    if censusDone and now >= nextSampleAt then
        nextSampleAt = now + SAMPLE_INTERVAL_S
        sample = dostring(SAMPLE)
        if not report("SAMPLE " .. state, sample) then
            running = false
            logi("=== wingman attack probe stopped ===")
            show("stopped, wingman or player gone")
            return
        end
    end
    local alive = sample and sample:match("alive=(%d)")
    local shots = sample and tonumber(sample:match("shots=(%d+)"))
    local dist = sample and tonumber(sample:match("dist=(%d+)"))
    local inState = t - stateAt

    if state == "SITE" then
        if t - siteTriedAt >= SITE_RETRY_S then
            siteTriedAt = t
            local result = dostring(siteCode(runIndex))
            local ok = report("SITE", result)
            if ok and result ~= "OK|NOSITE" then
                enter("ARM")
            else
                show("no clear land ahead, fly towards open land")
            end
        end
    elseif state == "ARM" then
        if inState >= ARM_S then
            report("DISARM", dostring(DISARM))
            report("ATTACK", dostring(attackCode(run.weaponType)))
            show(string.format("run %d of %d: %s", runIndex, #RUNS, run.label))
            enter("ATTACK")
        end
    elseif state == "ATTACK" then
        if run.cancel then
            if inState >= CANCEL_AFTER_S then
                report("RESET", dostring(RESET))
                show("cancelled, watch it rejoin")
                enter("WATCH")
            end
        elseif alive == "0" or inState >= ATTACK_TIMEOUT_S then
            report("RESULT", alive == "0" and "OK|target dead" or "OK|timeout")
            show(alive == "0" and "target dead, does it rejoin?" or "timeout, target alive")
            enter("WATCH")
        elseif shots == 0 and inState >= ROE_AFTER_S and not roeSet then
            roeSet = true
            report("ROE", dostring(SET_ROE))
        elseif shots == 0 and inState >= KNOW_AFTER_S and not knowSet then
            knowSet = true
            report("KNOW", dostring(KNOW_TARGET))
        end
    elseif state == "WATCH" then
        if inState >= WATCH_S then
            report("RESET", dostring(RESET))
            report("CLEANUP", dostring(CLEANUP))
            show("wingman recalled")
            enter("REGROUP")
        end
    elseif state == "REGROUP" then
        if (dist and dist < REGROUP_DISTANCE_M) or inState >= REGROUP_TIMEOUT_S then
            report("REGROUP", dist and dist < REGROUP_DISTANCE_M and "OK|close" or "OK|timeout")
            nextRun()
        end
    end
end

function probe.onSimulationStop()
    running = false
end

DCS.setUserCallbacks(probe)

logi("hook loaded")
