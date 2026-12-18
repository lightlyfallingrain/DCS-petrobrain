--[[
WB-1 PROBE (flight-parameter half only): what actually happens when a script
commands an AI wingman in the PLAYER's own group.

Video-game context: Petrobrain is a hobby add-on for the DCS World flight
simulation game. This probe commands a simulated AI wingman in a single-
player DCS mission; nothing here touches real hardware.

**This is a probe, not pipeline code.** Deploy by hand to
`Saved Games\DCS\Scripts\Hooks\`, fly the mission described below, then read
`dcs.log` back (grep for `WingbrainCtrlProbe`). Delete it afterward.

WHY THIS EXISTS. `wingbrain/ROADMAP/WB-1.md`'s flight-parameter half asks how
a script can set an AI wingman's speed/heading/altitude while it flies, and
how it holds at a point or rejoins formation. The investigator role found
documented and forum evidence for several candidate mechanisms (Hoggit wiki
`Controller:setSpeed`/`setAltitude`, `Follow`/`Orbit`/`Mission` tasks) but no
evidence specific to a wingman that sits in the PLAYER's own group, which is
the one case this project actually has. This probe runs the candidates
against a live player-group wingman and logs what happened, so a human (or a
later session) can read the log and settle WB-1 instead of inferring from
forum threads about other setups (AI-only flights, scripted two-ships).

MECHANISM. Same bridge this project already ships on:
`net.dostring_in("scripting", code)` from Hook state, gated by this
project's existing `autoexec.cfg` opt-in (`net.allow_dostring_in`), polled
every TICK_INTERVAL_S seconds from `onSimulationFrame`. Bridged code runs in
the SAME persistent mission-scripting Lua environment across calls (as
`petrobrain-line-of-sight-hook.lua`'s accumulating probe state already
relies on) -- so the census stage stashes the wingman's unit name and the
player's group id in a global table (`_G.WingbrainProbe`), and every later
stage re-resolves live objects from those names/ids rather than holding a
stale reference.

STAGES, each gated on seconds-since-simulation-start (see STAGES table):
  10s   CENSUS                 -- find player unit, player group, the first
                                  non-ownship unit in that group ("the
                                  wingman"); log names/ids.
  15s.. SAMPLE (every 3s)      -- log wingman + player raw position/velocity
                                  vectors, continuously, for the whole run.
                                  Heading/speed/altitude are derived from
                                  these afterward (keeps this file's math
                                  surface small).
  30s   ACTION_UNIT_SETSPEED   -- wingman UNIT controller :setSpeed(keep=true)
  60s   ACTION_UNIT_SETALT     -- wingman UNIT controller :setAltitude(keep=true,"BARO")
  90s   ACTION_GROUP_SETSPEED  -- player's own GROUP controller :setSpeed --
                                  tests whether a group-level call on a
                                  player-occupied group reaches the wingman
                                  at all, and whether it visibly affects the
                                  player's own aircraft (it should not, since
                                  a human flies it, but that is exactly the
                                  thing to confirm rather than assume).
  120s  ACTION_UNIT_ORBIT_HOLD -- wingman UNIT controller pushTask Orbit,
                                  pattern=CIRCLE, speed=0, at the wingman's
                                  OWN current point/altitude -- the
                                  hold-at-a-point / helicopter-hover
                                  candidate.
  150s  ACTION_UNIT_FOLLOW_1   -- wingman UNIT controller pushTask Follow,
                                  groupId = player's group id -- does a
                                  Follow task pushed on the UNIT (not the
                                  group) return it to formation after the
                                  orbit/hold.
  180s  ACTION_UNIT_WAYPOINT   -- wingman UNIT controller setTask Mission
                                  with ONE point, 1.5 km ahead on the
                                  wingman's current heading, at a nudged
                                  speed/altitude -- the concept's sketched
                                  "dynamic steering waypoint".
  210s  ACTION_UNIT_FOLLOW_2   -- same Follow task again, to see whether it
                                  recovers formation after the waypoint
                                  excursion too.
  230s  END                    -- stop sampling, log end marker.

Every action is wrapped in pcall and logs OK|<detail> or ERROR|<detail> for
the call itself. Whether the call *worked* (wingman actually changed speed/
alt/heading, actually orbited, actually rejoined) is a SAMPLE question, not
an ACTION question -- read the position/velocity trace, not just the call's
own return value, which only proves the call was accepted, not obeyed.

TEST VALUES. Chosen to be observable against normal Mi-24P cruise, not
chosen as a production control law (the project's "sane values, always" rule
governs code that flies Petrovich/wingmen in normal operation -- this is a
one-off investigator probe, run once, by hand, to find out what DCS does).
Fly at a safe altitude and in open airspace (see step list) so the orbit and
the +100 m altitude nudge both have margin.

PREREQUISITE: `Saved Games/DCS/Config/autoexec.cfg` must already contain
`net.allow_dostring_in = { "scripting" }` or equivalent -- already present on
this project's test machine (same precondition as every other Hook-state
probe in `aircraft-layer/dcs-export/`).

THROTTLE: one bridge call per 0.5 s. These are a handful of table/Controller
calls, not engine work. Output is prefixed `WingbrainCtrlProbe`.
]]

local DCS = require("DCS")

local LOG_PREFIX = "WingbrainCtrlProbe"
local START_DELAY_S = 10.0
local TICK_INTERVAL_S = 0.5
local SAMPLE_INTERVAL_S = 3.0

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

-- Every bridged snippet returns a single "OK|..." or "ERROR|..." string so
-- the outer Hook never has to parse Lua values back out of dostring_in.

local CENSUS = [[
local ok, msg = pcall(function()
    local playerUnit = world.getPlayer()
    if playerUnit == nil then return "no player unit" end
    local grp = playerUnit:getGroup()
    if grp == nil then return "player unit has no group" end
    local playerId = playerUnit:getID()
    local wingman = nil
    for _, u in pairs(grp:getUnits()) do
        if u:getID() ~= playerId then
            wingman = u
            break
        end
    end
    if wingman == nil then return "no wingman found (flight of one)" end
    _G.WingbrainProbe = {
        playerUnitName = playerUnit:getName(),
        wingmanUnitName = wingman:getName(),
        groupId = grp:getID(),
        groupName = grp:getName(),
    }
    return string.format(
        "player=%s wingman=%s groupId=%s groupName=%s",
        _G.WingbrainProbe.playerUnitName,
        _G.WingbrainProbe.wingmanUnitName,
        tostring(_G.WingbrainProbe.groupId),
        _G.WingbrainProbe.groupName
    )
end)
if not ok then return "ERROR|" .. tostring(msg) end
return "OK|" .. tostring(msg)
]]

local SAMPLE = [[
local ok, msg = pcall(function()
    if _G.WingbrainProbe == nil then return "no census yet" end
    local wingman = Unit.getByName(_G.WingbrainProbe.wingmanUnitName)
    local player = Unit.getByName(_G.WingbrainProbe.playerUnitName)
    local function dump(u, label)
        if u == nil or not u:isExist() then return label .. "=gone" end
        local p = u:getPoint()
        local v = u:getVelocity()
        return string.format(
            "%s{x=%.1f,y=%.1f,z=%.1f,vx=%.2f,vy=%.2f,vz=%.2f}",
            label, p.x, p.y, p.z, v.x, v.y, v.z
        )
    end
    return dump(wingman, "wingman") .. " " .. dump(player, "player")
end)
if not ok then return "ERROR|" .. tostring(msg) end
return "OK|" .. tostring(msg)
]]

local ACTION_UNIT_SETSPEED = [[
local ok, msg = pcall(function()
    local wingman = Unit.getByName(_G.WingbrainProbe.wingmanUnitName)
    if wingman == nil then return "wingman gone" end
    local v = wingman:getVelocity()
    local currentSpeed = math.sqrt(v.x * v.x + v.y * v.y + v.z * v.z)
    local targetSpeed = currentSpeed + 14.0 -- ~+50 km/h, observable, still a sane Mi-24P delta
    wingman:getController():setSpeed(targetSpeed, true)
    return string.format("set unit controller speed %.1f -> %.1f m/s (keep=true)", currentSpeed, targetSpeed)
end)
if not ok then return "ERROR|" .. tostring(msg) end
return "OK|" .. tostring(msg)
]]

local ACTION_UNIT_SETALT = [[
local ok, msg = pcall(function()
    local wingman = Unit.getByName(_G.WingbrainProbe.wingmanUnitName)
    if wingman == nil then return "wingman gone" end
    local p = wingman:getPoint()
    local targetAlt = p.y + 100.0 -- +100 m, observable, bounded
    wingman:getController():setAltitude(targetAlt, true, "BARO")
    return string.format("set unit controller altitude %.1f -> %.1f m BARO (keep=true)", p.y, targetAlt)
end)
if not ok then return "ERROR|" .. tostring(msg) end
return "OK|" .. tostring(msg)
]]

local ACTION_GROUP_SETSPEED = [[
local ok, msg = pcall(function()
    local playerUnit = Unit.getByName(_G.WingbrainProbe.playerUnitName)
    if playerUnit == nil then return "player gone" end
    local grp = playerUnit:getGroup()
    if grp == nil then return "no group" end
    local v = playerUnit:getVelocity()
    local currentSpeed = math.sqrt(v.x * v.x + v.y * v.y + v.z * v.z)
    local targetSpeed = currentSpeed + 14.0
    grp:getController():setSpeed(targetSpeed, true)
    return string.format("set GROUP controller speed %.1f -> %.1f m/s (keep=true)", currentSpeed, targetSpeed)
end)
if not ok then return "ERROR|" .. tostring(msg) end
return "OK|" .. tostring(msg)
]]

local ACTION_UNIT_ORBIT_HOLD = [[
local ok, msg = pcall(function()
    local wingman = Unit.getByName(_G.WingbrainProbe.wingmanUnitName)
    if wingman == nil then return "wingman gone" end
    local p = wingman:getPoint()
    local task = {
        id = "Orbit",
        params = {
            pattern = AI.Task.OrbitPattern.CIRCLE,
            point = { x = p.x, y = p.z },
            speed = 0,
            altitude = p.y,
        },
    }
    wingman:getController():pushTask(task)
    return string.format("pushed unit Orbit/CIRCLE speed=0 at x=%.1f z=%.1f alt=%.1f", p.x, p.z, p.y)
end)
if not ok then return "ERROR|" .. tostring(msg) end
return "OK|" .. tostring(msg)
]]

-- Shared by both rejoin stages.
local function followTaskCode(label)
    return string.format(
        [[
local ok, msg = pcall(function()
    local wingman = Unit.getByName(_G.WingbrainProbe.wingmanUnitName)
    if wingman == nil then return "wingman gone" end
    local task = {
        id = "Follow",
        params = {
            groupId = _G.WingbrainProbe.groupId,
            pos = { x = -50, y = 0, z = 30 },
            lastWptIndexFlag = false,
        },
    }
    wingman:getController():pushTask(task)
    return "%s pushed unit Follow groupId=" .. tostring(_G.WingbrainProbe.groupId)
end)
if not ok then return "ERROR|" .. tostring(msg) end
return "OK|" .. tostring(msg)
]],
        label
    )
end

local ACTION_UNIT_WAYPOINT = [[
local ok, msg = pcall(function()
    local wingman = Unit.getByName(_G.WingbrainProbe.wingmanUnitName)
    if wingman == nil then return "wingman gone" end
    local p = wingman:getPoint()
    local v = wingman:getVelocity()
    local heading = math.atan2(v.z, v.x)
    local speed = math.sqrt(v.x * v.x + v.y * v.y + v.z * v.z)
    if speed < 1.0 then
        heading = 0.0
        speed = 30.0
    end
    local distance = 1500.0 -- 1.5 km, the concept's own sketched steering distance
    local targetX = p.x + distance * math.cos(heading)
    local targetZ = p.z + distance * math.sin(heading)
    local task = {
        id = "Mission",
        params = {
            airborne = true,
            route = {
                points = {
                    [1] = {
                        x = targetX,
                        y = targetZ,
                        alt = p.y + 50.0,
                        alt_type = "BARO",
                        type = "Turning Point",
                        action = "Fly Over Point",
                        speed = speed,
                        speed_locked = true,
                    },
                },
            },
        },
    }
    wingman:getController():setTask(task)
    return string.format(
        "setTask single-point Mission heading=%.2frad dist=%.0fm target x=%.1f z=%.1f alt=%.1f speed=%.1f",
        heading, distance, targetX, targetZ, p.y + 50.0, speed
    )
end)
if not ok then return "ERROR|" .. tostring(msg) end
return "OK|" .. tostring(msg)
]]

-- { label, delaySeconds, code, isSample }
local STAGES = {
    { "CENSUS", 10, CENSUS, false },
    { "ACTION_UNIT_SETSPEED", 30, ACTION_UNIT_SETSPEED, false },
    { "ACTION_UNIT_SETALT", 60, ACTION_UNIT_SETALT, false },
    { "ACTION_GROUP_SETSPEED", 90, ACTION_GROUP_SETSPEED, false },
    { "ACTION_UNIT_ORBIT_HOLD", 120, ACTION_UNIT_ORBIT_HOLD, false },
    { "ACTION_UNIT_FOLLOW_1", 150, followTaskCode("rejoin-1"), false },
    { "ACTION_UNIT_WAYPOINT", 180, ACTION_UNIT_WAYPOINT, false },
    { "ACTION_UNIT_FOLLOW_2", 210, followTaskCode("rejoin-2"), false },
}

local wingbrainCtrlProbe = {}
local simulationRunning = false
local startAt = nil
local nextTickAt = 0
local nextSampleAt = 0
local stageIndex = 0
local SAMPLE_END_S = 230

function wingbrainCtrlProbe.onSimulationStart()
    simulationRunning = true
    startAt = nil
    stageIndex = 0
    logi("loaded, will run the wingman-control probe " .. START_DELAY_S .. "s after sim start")
end

function wingbrainCtrlProbe.onSimulationFrame()
    if not simulationRunning then
        return
    end
    local now = DCS.getRealTime()
    if startAt == nil then
        startAt = now
        logi("=== wingman control probe start ===")
    end
    local elapsed = now - startAt
    if now < nextTickAt then
        return
    end
    nextTickAt = now + TICK_INTERVAL_S

    -- Continuous background sampling, independent of the action sequence.
    if elapsed >= 15 and elapsed <= SAMPLE_END_S and now >= nextSampleAt then
        nextSampleAt = now + SAMPLE_INTERVAL_S
        local ok, result = dostring(SAMPLE)
        logi(string.format("t=%.1f SAMPLE: %s %s", elapsed, tostring(ok), tostring(result)))
    end

    if stageIndex >= #STAGES then
        if elapsed > SAMPLE_END_S and stageIndex == #STAGES then
            stageIndex = stageIndex + 1
            logi("=== wingman control probe end ===")
        end
        return
    end

    local nextStage = STAGES[stageIndex + 1]
    if elapsed >= nextStage[2] then
        stageIndex = stageIndex + 1
        local ok, result = dostring(nextStage[3])
        logi(string.format("t=%.1f %s: %s %s", elapsed, nextStage[1], tostring(ok), tostring(result)))
    end
end

function wingbrainCtrlProbe.onSimulationStop()
    simulationRunning = false
    stageIndex = 0
end

DCS.setUserCallbacks(wingbrainCtrlProbe)

logi("hook loaded")
