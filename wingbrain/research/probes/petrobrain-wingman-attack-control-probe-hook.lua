--[[
WB-1 PROBE (attack-control half): what actually happens when a script tells
an AI wingman in the PLAYER's own group to attack one chosen unit with one
chosen weapon.

Video-game context: Petrobrain is a hobby add-on for the DCS World flight
simulation game. This probe commands a simulated AI wingman to attack a
simulated hostile ground unit in a single-player DCS mission; every object,
weapon and event named below is a simulated game system. Nothing here
touches real hardware.

**This is a probe, not pipeline code.** Deploy by hand to
`Saved Games\DCS\Scripts\Hooks\`, fly the mission described below, then read
`dcs.log` back (grep for `WingbrainAtkProbe`). Delete it afterward.

WHY THIS EXISTS. `wingbrain/ROADMAP/WB-1.md`'s attack-control half and
WB-6 ask whether a script can make a player-group wingman attack one
specific unit (by DCS id) and whether the weapon used can be chosen. The
investigator role found documented task shapes (`AttackUnit`, ROE options,
`Controller.knowTarget`) and forum leads, but no source specific to a
player-group wingman or to this airframe's ATGM/rocket pair. This probe runs
the candidate mechanism against a live player-group wingman and a live
hostile unit and logs what happened. Full findings and citations:
`wingbrain/research/2026-12-19-wingman-attack-control.md`.

MECHANISM. Same bridge the flight-control probe and this project's shipped
Hook scripts use: `net.dostring_in("scripting", code)` from Hook state,
gated by the existing `autoexec.cfg` opt-in, polled every TICK_INTERVAL_S
from `onSimulationFrame`. Bridged code runs in the SAME persistent
mission-scripting Lua environment across calls, so census state and a live
event queue are stashed in `_G.WingbrainAtkProbe` and re-read every stage
rather than held as a stale closure.

CHAINING WITH THE FLIGHT-CONTROL PROBE. This file calls
`DCS.setUserCallbacks` with its OWN table (`wingbrainAtkProbe`), under a
different variable name than `petrobrain-wingman-flight-control-probe-hook.lua`'s
`wingbrainCtrlProbe`. Hoggit's own wording for `DCS.setUserCallbacks` is
"adds the functions defined in the table" (not "sets"/"replaces"), and this
project already deploys multiple Hook scripts side by side in production
(the LOS and firing-events Hooks), each calling it independently -- so this
is EXPECTED to be additive, not confirmed by any source that discusses two
Hook files calling it at once. If both probes are flown in the same sortie,
watch `dcs.log` for either probe's own log prefix (`WingbrainCtrlProbe` /
`WingbrainAtkProbe`) going silent partway through -- that is the tell for a
real conflict, which this file's distinct naming is deliberately set up to
make visible rather than hidden.

STAGES, gated on seconds-since-simulation-start (see STAGES table):
  10s   CENSUS              -- find player unit/group, the wingman (first
                               non-ownship unit in the player's group), and
                               the nearest hostile GROUND unit to the player
                               (any coalition other than the player's, any
                               group whose category is GROUND); log
                               id/name/type/distance for all of them.
  20s   KNOW_TARGET         -- wingman's UNIT controller :knowTarget(target,
                               true, true) -- the user's own explicitly
                               granted no-omniscience exception, handing the
                               AI the target id directly rather than relying
                               on in-sim detection.
  25s   SET_ROE_OPEN_FIRE   -- wingman's UNIT controller :setOption(ROE,
                               OPEN_FIRE) -- narrowest ROE documented to let
                               a tasked AttackUnit fire, without also
                               licensing the wingman to engage anything else
                               it detects (see research note section 3).
  30s   ATTACK_ATGM         -- wingman's UNIT controller pushTask AttackUnit
                               on the first hostile target, weaponType =
                               AntiTankMissile (131072), expend="One",
                               attackQtyLimit=true, attackQty=1,
                               groupAttack=false.
  35s.. SAMPLE (every 3s)   -- wingman/player position+velocity, plus a
                               drain of any queued SHOT/HIT/DEAD/CRASH event
                               for the wingman or its target, logged as they
                               arrive (registered once, at CENSUS time).
  90s   CANCEL_1            -- wingman's UNIT controller :popTask() -- end
                               whatever is left of the ATGM attack.
  95s   FOLLOW_1            -- wingman's UNIT controller pushTask Follow,
                               groupId = player's group id -- the rejoin
                               candidate, same shape as the flight-control
                               probe's own Follow stage.
  120s  ATTACK_ROCKETS      -- re-knowTarget + re-set ROE + pushTask
                               AttackUnit on the SECOND hostile target (or
                               the same one if only one exists -- logged
                               either way), weaponType = AnyRocket (30720).
                               Compares weapon-choice behavior and rejoin
                               outcome against the ATGM run.
  150s  CANCEL_2            -- popTask again.
  155s  FOLLOW_2            -- Follow again, to see whether rejoin recovers
                               after the rocket run too.
  180s  ATTACK_MISMATCH     -- re-knowTarget + re-set ROE + pushTask
                               AttackUnit on whichever target is still alive,
                               weaponType = AnyBomb (2147485694) -- a flag
                               the Mi-24P's loadout cannot satisfy, to
                               observe the mismatch behavior directly rather
                               than infer it from other-airframe forum
                               reports.
  210s  CANCEL_3            -- popTask again.
  215s  FOLLOW_3            -- Follow a third time.
  240s  END                 -- stop sampling, log end marker.

Every action is wrapped in pcall and logs OK|<detail> or ERROR|<detail> for
the call itself. Whether the call *worked* (wingman actually turned toward
the target, actually fired, actually hit/missed, actually rejoined) is an
EVENT/SAMPLE question, not an ACTION question -- read the event trail and
position trace, not just the call's own return value, which only proves the
call was accepted, not obeyed.

TEST VALUES. One attack per weapon class, one cancel/rejoin cycle each --
chosen to be observable in one sortie, not chosen as a production control
law. The project's "sane values, always" rule governs code that flies
Petrovich/wingmen in NORMAL operation; this is a one-off investigator probe,
run once, by hand, specifically to find out what DCS does, including when
asked to do something deliberately ill-suited (the mismatch run).

PREREQUISITE: `Saved Games/DCS/Config/autoexec.cfg` must already contain
`net.allow_dostring_in = { "scripting" }` or equivalent -- same precondition
as every other Hook-state probe in this project.

MISSION PREREQUISITE: at least one AI wingman in the player's own flight,
carrying BOTH ATGMs and rockets, and at least one (ideally two or more)
hostile GROUND unit within a few kilometres, with no hostile air defence
capable of shooting the wingman or player down -- this probe tests attack-
task mechanics, not survivability.

THROTTLE: one bridge call per 0.5 s. These are a handful of table/Controller
calls and event-queue drains, not engine work. Output is prefixed
`WingbrainAtkProbe`.
]]

local DCS = require("DCS")

local LOG_PREFIX = "WingbrainAtkProbe"
local START_DELAY_S = 10.0
local TICK_INTERVAL_S = 0.5
local SAMPLE_INTERVAL_S = 3.0
local SAMPLE_END_S = 240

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

-- Weapon.flag values, read from the Hoggit DCS_enum_weapon_flag page
-- (research note section 2) -- named here instead of inline numbers so the
-- probe's own log lines double-check the composition.
local FLAG_ANTI_TANK_MISSILE = 131072
local FLAG_ANY_ROCKET = 30720
local FLAG_ANY_BOMB = 2147485694 -- deliberately mismatching this airframe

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

    -- Nearest hostile GROUND unit to the player, any coalition other than
    -- the player's own.
    local playerCoalition = playerUnit:getCoalition()
    local playerPos = playerUnit:getPoint()
    local targets = {}
    for _, coal in pairs({coalition.side.RED, coalition.side.BLUE, coalition.side.NEUTRAL}) do
        if coal ~= playerCoalition then
            for _, g in pairs(coalition.getGroups(coal, Group.Category.GROUND) or {}) do
                if g:isExist() then
                    for _, u in pairs(g:getUnits()) do
                        if u:isExist() and u:getLife() > 0 then
                            local p = u:getPoint()
                            local dx, dz = p.x - playerPos.x, p.z - playerPos.z
                            local dist = math.sqrt(dx * dx + dz * dz)
                            table.insert(targets, {unit = u, dist = dist})
                        end
                    end
                end
            end
        end
    end
    table.sort(targets, function(a, b) return a.dist < b.dist end)
    if #targets == 0 then return "no hostile ground unit found" end

    _G.WingbrainAtkProbe = {
        playerUnitName = playerUnit:getName(),
        wingmanUnitName = wingman:getName(),
        groupId = grp:getID(),
        groupName = grp:getName(),
        targetAName = targets[1].unit:getName(),
        targetBName = (targets[2] and targets[2].unit:getName()) or targets[1].unit:getName(),
        events = {},
    }

    if not _G.WingbrainAtkProbeHandlerRegistered then
        _G.WingbrainAtkProbeHandlerRegistered = true
        local handler = {}
        function handler:onEvent(event)
            local ok2, err = pcall(function()
                local kindName = "UNKNOWN"
                for name, id in pairs(world.event) do
                    if id == event.id then
                        kindName = name
                        break
                    end
                end
                local interesting = {
                    [world.event.S_EVENT_SHOT] = true,
                    [world.event.S_EVENT_HIT] = true,
                    [world.event.S_EVENT_DEAD] = true,
                    [world.event.S_EVENT_CRASH] = true,
                }
                if not interesting[event.id] then return end
                local initiatorName = (event.initiator and event.initiator.getName and event.initiator:getName()) or "nil"
                local targetName = (event.target and event.target.getName and event.target:getName()) or "nil"
                local weaponName = (event.weapon and event.weapon.getTypeName and event.weapon:getTypeName()) or "nil"
                table.insert(_G.WingbrainAtkProbe.events, string.format(
                    "%s initiator=%s target=%s weapon=%s t=%.1f",
                    kindName, initiatorName, targetName, weaponName, event.time or -1
                ))
            end)
            if not ok2 then
                table.insert(_G.WingbrainAtkProbe.events, "EVENT_HANDLER_ERROR|" .. tostring(err))
            end
        end
        world.addEventHandler(handler)
    end

    return string.format(
        "player=%s wingman=%s groupId=%s targetA=%s(dist=%.0fm) targetB=%s",
        _G.WingbrainAtkProbe.playerUnitName,
        _G.WingbrainAtkProbe.wingmanUnitName,
        tostring(_G.WingbrainAtkProbe.groupId),
        _G.WingbrainAtkProbe.targetAName, targets[1].dist,
        _G.WingbrainAtkProbe.targetBName
    )
end)
if not ok then return "ERROR|" .. tostring(msg) end
return "OK|" .. tostring(msg)
]]

local SAMPLE = [[
local ok, msg = pcall(function()
    if _G.WingbrainAtkProbe == nil then return "no census yet" end
    local wingman = Unit.getByName(_G.WingbrainAtkProbe.wingmanUnitName)
    local function dump(u, label)
        if u == nil or not u:isExist() then return label .. "=gone" end
        local p = u:getPoint()
        return string.format("%s{x=%.1f,y=%.1f,z=%.1f,life=%s}", label, p.x, p.y, p.z, tostring(u:getLife()))
    end
    local parts = { dump(wingman, "wingman") }
    local targetA = Unit.getByName(_G.WingbrainAtkProbe.targetAName)
    local targetB = Unit.getByName(_G.WingbrainAtkProbe.targetBName)
    table.insert(parts, dump(targetA, "targetA"))
    table.insert(parts, dump(targetB, "targetB"))

    local events = _G.WingbrainAtkProbe.events or {}
    local drained = {}
    for _, e in ipairs(events) do
        table.insert(drained, e)
    end
    _G.WingbrainAtkProbe.events = {}
    local eventsStr = "none"
    if #drained > 0 then
        eventsStr = "[" .. table.concat(drained, " | ") .. "]"
    end
    return table.concat(parts, " ") .. " events=" .. eventsStr
end)
if not ok then return "ERROR|" .. tostring(msg) end
return "OK|" .. tostring(msg)
]]

local function knowTargetCode(targetField)
    return string.format(
        [[
local ok, msg = pcall(function()
    local wingman = Unit.getByName(_G.WingbrainAtkProbe.wingmanUnitName)
    if wingman == nil then return "wingman gone" end
    local target = Unit.getByName(_G.WingbrainAtkProbe.%s)
    if target == nil then return "target gone" end
    wingman:getController():knowTarget(target, true, true)
    return "knowTarget(" .. target:getName() .. ") on wingman unit controller"
end)
if not ok then return "ERROR|" .. tostring(msg) end
return "OK|" .. tostring(msg)
]],
        targetField
    )
end

local SET_ROE_OPEN_FIRE = [[
local ok, msg = pcall(function()
    local wingman = Unit.getByName(_G.WingbrainAtkProbe.wingmanUnitName)
    if wingman == nil then return "wingman gone" end
    wingman:getController():setOption(AI.Option.Air.id.ROE, AI.Option.Air.val.ROE.OPEN_FIRE)
    return "set wingman unit controller ROE = OPEN_FIRE"
end)
if not ok then return "ERROR|" .. tostring(msg) end
return "OK|" .. tostring(msg)
]]

local function attackUnitCode(targetField, weaponFlag, weaponLabel)
    return string.format(
        [[
local ok, msg = pcall(function()
    local wingman = Unit.getByName(_G.WingbrainAtkProbe.wingmanUnitName)
    if wingman == nil then return "wingman gone" end
    local target = Unit.getByName(_G.WingbrainAtkProbe.%s)
    if target == nil or not target:isExist() then return "target gone" end
    local task = {
        id = "AttackUnit",
        params = {
            unitId = target:getID(),
            weaponType = %d,
            expend = AI.Task.WeaponExpend.ONE,
            attackQtyLimit = true,
            attackQty = 1,
            groupAttack = false,
        },
    }
    wingman:getController():pushTask(task)
    return string.format(
        "pushed AttackUnit target=%%s unitId=%%s weaponType=%s(%d)",
        target:getName(), tostring(target:getID())
    )
end)
if not ok then return "ERROR|" .. tostring(msg) end
return "OK|" .. tostring(msg)
]],
        targetField, weaponFlag, weaponLabel, weaponFlag
    )
end

local CANCEL = [[
local ok, msg = pcall(function()
    local wingman = Unit.getByName(_G.WingbrainAtkProbe.wingmanUnitName)
    if wingman == nil then return "wingman gone" end
    local had = wingman:getController():hasTask()
    wingman:getController():popTask()
    return string.format("popTask (hadTask=%s before pop)", tostring(had))
end)
if not ok then return "ERROR|" .. tostring(msg) end
return "OK|" .. tostring(msg)
]]

local function followTaskCode(label)
    return string.format(
        [[
local ok, msg = pcall(function()
    local wingman = Unit.getByName(_G.WingbrainAtkProbe.wingmanUnitName)
    if wingman == nil then return "wingman gone" end
    local task = {
        id = "Follow",
        params = {
            groupId = _G.WingbrainAtkProbe.groupId,
            pos = { x = -50, y = 0, z = 30 },
            lastWptIndexFlag = false,
        },
    }
    wingman:getController():pushTask(task)
    return "%s pushed unit Follow groupId=" .. tostring(_G.WingbrainAtkProbe.groupId)
end)
if not ok then return "ERROR|" .. tostring(msg) end
return "OK|" .. tostring(msg)
]],
        label
    )
end

-- { label, delaySeconds, code }
local STAGES = {
    { "CENSUS", 10, CENSUS },
    { "KNOW_TARGET_A", 20, knowTargetCode("targetAName") },
    { "SET_ROE_OPEN_FIRE_1", 25, SET_ROE_OPEN_FIRE },
    { "ATTACK_ATGM", 30, attackUnitCode("targetAName", FLAG_ANTI_TANK_MISSILE, "AntiTankMissile") },
    { "CANCEL_1", 90, CANCEL },
    { "FOLLOW_1", 95, followTaskCode("rejoin-1") },
    { "KNOW_TARGET_B", 118, knowTargetCode("targetBName") },
    { "SET_ROE_OPEN_FIRE_2", 119, SET_ROE_OPEN_FIRE },
    { "ATTACK_ROCKETS", 120, attackUnitCode("targetBName", FLAG_ANY_ROCKET, "AnyRocket") },
    { "CANCEL_2", 150, CANCEL },
    { "FOLLOW_2", 155, followTaskCode("rejoin-2") },
    { "KNOW_TARGET_MISMATCH", 178, knowTargetCode("targetAName") },
    { "SET_ROE_OPEN_FIRE_3", 179, SET_ROE_OPEN_FIRE },
    { "ATTACK_MISMATCH", 180, attackUnitCode("targetAName", FLAG_ANY_BOMB, "AnyBomb_mismatch") },
    { "CANCEL_3", 210, CANCEL },
    { "FOLLOW_3", 215, followTaskCode("rejoin-3") },
}

local wingbrainAtkProbe = {}
local simulationRunning = false
local startAt = nil
local nextTickAt = 0
local nextSampleAt = 0
local stageIndex = 0

function wingbrainAtkProbe.onSimulationStart()
    simulationRunning = true
    startAt = nil
    stageIndex = 0
    logi("loaded, will run the wingman-attack-control probe " .. START_DELAY_S .. "s after sim start")
end

function wingbrainAtkProbe.onSimulationFrame()
    if not simulationRunning then
        return
    end
    local now = DCS.getRealTime()
    if startAt == nil then
        startAt = now
        logi("=== wingman attack-control probe start ===")
    end
    local elapsed = now - startAt
    if now < nextTickAt then
        return
    end
    nextTickAt = now + TICK_INTERVAL_S

    -- Continuous background sampling (position + drained event queue),
    -- independent of the action sequence.
    if elapsed >= 15 and elapsed <= SAMPLE_END_S and now >= nextSampleAt then
        nextSampleAt = now + SAMPLE_INTERVAL_S
        local ok, result = dostring(SAMPLE)
        logi(string.format("t=%.1f SAMPLE: %s %s", elapsed, tostring(ok), tostring(result)))
    end

    if stageIndex >= #STAGES then
        if elapsed > SAMPLE_END_S and stageIndex == #STAGES then
            stageIndex = stageIndex + 1
            logi("=== wingman attack-control probe end ===")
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

function wingbrainAtkProbe.onSimulationStop()
    simulationRunning = false
    stageIndex = 0
end

DCS.setUserCallbacks(wingbrainAtkProbe)

logi("hook loaded")
