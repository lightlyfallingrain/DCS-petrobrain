--[[
Aircraft Layer -- mission-start signal Hook script.

Deploy: copy this file to `Saved Games\DCS\Scripts\Hooks\` on the Windows
box (see aircraft-layer/WORKFLOW.md). This is the canonical, version-
controlled copy; the deployed copy is not tracked by this repo, same
discipline as Export.lua and the other Hook scripts.

Registers `onSimulationStart`, increments a local sequence counter, attempts
to read the live mission's `theatre` string over the
`net.dostring_in("scripting", ...)` bridge, and sends one UDP datagram to
`collector.mission_start_receiver.MissionStartReceiver`, port 7799.

The hook sends the start immediately and retries the WB-2 flight census
once a second until the player's unit exists. A late collector can request
both records with `{"op":"mission_state"}` on the existing loopback command
listener. Replies carry `replay=true` and the original mission sequence.
`onSimulationStop` sends a `stop` message. Both carry the mission start's
`sequence`, so body-layer can tell which mission they belong to
(`plans/wb-2-lifecycle/plan.md`).

**WB-3 wingman commands** (`plans/wb-3-flight-control/plan.md`). While a
mission runs, this script also listens on loopback port 7807 for wingman
goals from the collector, applies each new goal once through a fixed
bridged chunk (only range-checked integers spliced, and for `attack` the
checked target name through `%q`), moves fly steering
points once a second of model time, and resets a wingman whose goal has not
been resent for `GOAL_RELEASE_S` of real time. Inbound, one JSON object per datagram
(`collector.command_sender.WingmanSender`):
    {"op": "wingman", "sequence": <int>, "number": <int>, "goal_id": <int>,
     "kind": "fly"|"fly_to"|"hold"|"hold_position"|"rejoin"|"attack",
     "heading_deg", "speed_kmh", "altitude_m": <int>, "ref": "agl"|"msl",
     "x", "z": <int>, "target": "<unit name>", "weapons": ["atgm", ...]}
`heading_deg` (grid) is `fly` only; `x`/`z` are `fly_to`, and `hold` when
not holding where it is; speed, altitude and ref are `fly` and `fly_to`;
`target` and `weapons` are `attack` (WB-6, `plans/wb-6-attack/plan.md`).
A command for another `sequence` is dropped.

**WB-B12 recovery guidance.** `recover_to` and `rendezvous` use the
`fly_to` fields. The first keeps a continuing search course and the
second installs a terminal orbit. A `follow` with `visual_required`
keeps independent guidance when the reference is unavailable.
`signal_flare` takes a flight number, sequence, goal ID and color. It
presents a one-shot effect separately from the aircraft's flight task.

**BL-B182 on-screen text** (`body-layer/ROADMAP/BL-B182.md`). The same
listener takes `{"op": "message", "text": "<string>"}`
(`collector.command_sender.WingmanSender.send_message`) and shows it once
with `trigger.action.outText` for `MESSAGE_SECONDS`. `text` is checked
(1..`MAX_MESSAGE_BYTES` bytes, no control characters) and spliced only
through `%q`; at most one message is shown per frame.

**`theatre` resolution is read-only and best-effort.** `net.dostring_in
("scripting", "return env.mission.theatre")` is the hard-coded expression
run -- never built from network input, mission data, or any other runtime
value, same posture as every other `dostring_in` call in this codebase. If
the call fails, raises, or returns something other than a string, `theatre`
is sent as `null` rather than blocking the rest of the signal -- body-layer
treats a `null` theatre as "no new theatre information this (re)start", per
`aircraft-layer/src/schema/mission_start.py`'s own docstring, not a parse
failure.

**Wire format (this script -> collector), UDP, one JSON object per
datagram** (matches `aircraft-layer/src/schema/mission_start.py`):
    {"sequence": <int>, "theatre": "<string>"|null,
     "qnh": <number>|null, "atmosphere_type": <int>|null,
     "mission_path": "<string>"|null, "temp_mission_path": "<string>"|null}
    {"kind": "roster", "sequence": <int>, "payload": "<census string>"}
    {"kind": "stop", "sequence": <int>}
(`roster`/`stop` match `aircraft-layer/src/schema/flight_roster.py`.)

Reuses DCS's own shipped JSON encoder (`Scripts\JSON.lua`) and LuaSocket's
`package.path`/`cpath` extension, same approach as every other Hook script
in this directory.

**`qnh`/`atmosphere_type` added by `BL-B118`** (`plans/
bl16-qnh-mission-start/plan.md`) -- read the same best-effort,
`net.dostring_in` way as `theatre`, mirroring `resolveTheatre()` exactly.
`qnh` (`env.mission.weather.qnh`, mmHg) is what body-layer's operator-
altimeter sync loop drives the cockpit toward; `atmosphere_type`
(`env.mission.weather.atmosphere_type`) rides beside it purely for the
record, in case a dynamic-weather mission's `qnh` turns out not to be
meaningful -- neither field is special-cased here.

**`mission_path`/`temp_mission_path` added by BL-15 Stage 2**
(`plans/bl15-mission-start/plan-stage2.md`, Stage 4), read the same
best-effort, `pcall`/`nil`-on-failure way: `mission_path` is
`DCS.getMissionFilename()`, made **absolute** via `lfs.currentdir()`
(the Stage 0 probe confirmed it is returned relative to DCS's working
directory, e.g. `.\Mods\aircraft\...`, in all 5 of 5 starts probed --
`aircraft-layer/research/2026-12-04-mission-file-at-mission-start.md`);
`temp_mission_path` is `lfs.tempdir() .. "tempMission.miz"`, the exact
path the same probe confirmed DCS flies from. The collector reads the
content from `temp_mission_path` and computes the reuse key from
`mission_path`'s file (falling back to the temp copy's own entries if
that path is unusable) -- see `collector.mission_file`'s module
docstring for the split.
--]]

log.write("PetrobrainMissionStart", log.INFO, "Loading - Petrobrain mission start")

package.path = package.path
    .. ";.\\LuaSocket\\?.lua;"
    .. ".\\Scripts\\?.lua;"
    .. ".\\Scripts\\UI\\?.lua;"
package.cpath = package.cpath .. ";.\\LuaSocket\\?.dll;"

local socket = require("socket")
local DCS = require("DCS")

local JSON = loadfile("Scripts\\JSON.lua")()

--: WB-2 flight census: `<player_name>\t<unit_id>` on the first line, then
--: `<unit_name>\t<type>\t<human>\t<number>\t<unit_id>` per other unit.
--: The last field is optional and comes from `Unit:getID()`. `human` is `1` when
--: `getPlayerName()` names a player; `number` is the unit's position in the
--: group, its flight number. `WAIT` while there is no player unit yet. A
--: fixed string literal, never built from runtime values. The collector
--: parses it (`schema.flight_roster`).
--:
--: WB-3: it also stores the AI members' unit names by flight number in the
--: scripting state (`_G.PetrobrainFlight.units`), so a wingman command
--: names a number, never a unit name. The separate lead map includes
--: humans and is only used as a steering reference.
local CENSUS_CODE = [[
local player = world.getPlayer()
if player == nil then return "WAIT" end
local grp = player:getGroup()
if grp == nil then return "WAIT" end
local playerName = player:getName()
local function withUnitId(line, unit)
    local ok, id = pcall(function() return unit:getID() end)
    if ok and type(id) == "number" and id > 0 and id < 2 ^ 53 and id % 1 == 0 then
        return line .. "\t" .. string.format("%.0f", id)
    end
    return line
end
local lines = { withUnitId(playerName, player) }
local units, leadNames, roster = {}, {}, {}
for number, u in ipairs(grp:getUnits() or {}) do
    if u and u:isExist() then
        local name = u:getName()
        leadNames[number] = name
        if name ~= playerName then
            local nameOk, pname = pcall(function() return u:getPlayerName() end)
            local human = (nameOk and pname ~= nil) and "1" or "0"
            if human == "0" then units[number] = name end
            local line = name .. "\t" .. tostring(u:getTypeName()) .. "\t" .. human .. "\t" .. tostring(number)
            lines[#lines + 1] = withUnitId(line, u)
            roster[#roster + 1] = { name = name, human = human == "1", line = line }
        end
    end
end
_G.PetrobrainFlight = {
    units = units, playerName = playerName, steer = {}, sequence = petrobrainSequence,
    groupId = grp:getID(), roster = roster, withUnitId = withUnitId, leadNames = leadNames,
    signalFlares = {},
}
return table.concat(lines, "\n")
]]

--: Read only. Original rows preserve the numbers used by the steering map.
local LIVE_ROSTER_CODE = [[
local flight = _G.PetrobrainFlight
if not flight then return "" end
local player = world.getPlayer()
local playerLine = flight.playerName
if player and player:getName() == flight.playerName then
    playerLine = flight.withUnitId(playerLine, player)
end
local lines = { playerLine }
for _, member in ipairs(flight.roster) do
    local unit = Unit.getByName(member.name)
    if unit and unit:isExist() and unit:getLife() > 0
        and (member.human or unit:getPlayerName() == nil) then
        lines[#lines + 1] = flight.withUnitId(member.line, unit)
    end
end
return table.concat(lines, "\n")
]]

--: WB-3 wingman goals (`plans/wb-3-flight-control/plan.md`). Every bridged
--: chunk below is a fixed literal; `string.format` splices only integers
--: this script has already range-checked. A goal chunk returns `OK|<kind>`
--: or `ERR|<reason>` and never raises into the bridge.
--:
--: `MISSION_FN` is WB-1's proven one-point `Mission` task; `alt_type`
--: `RADIO` is above ground, `BARO` above sea level.
local MISSION_FN = [[
local function finite(value)
    return type(value) == "number" and value > -math.huge and value < math.huge
end

local function mission(ctrl, x, z, speed, alt, agl, tasks)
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
                        alt_type = (agl == 1) and "RADIO" or "BARO",
                        type = "Turning Point",
                        action = "Turning Point",
                        speed = speed,
                        speed_locked = true,
                        task = { id = "ComboTask", params = { tasks = tasks or {} } },
                    },
                },
            },
        },
    })
end
]]

--: Opens every goal chunk: finds the wingman by flight number (`%d`, the
--: one splice) and defines the category clamps. Helicopter: 40-320 km/h,
--: 10-3000 m above ground, at most 6000 m above sea level. Aircraft:
--: 200-1100 km/h, 50-12000 m above ground, at most 15000 m above sea level.
local GOAL_PRELUDE = MISSION_FN .. [[
local f = _G.PetrobrainFlight
if f == nil then error("no census", 0) end
local n = %d
local u = Unit.getByName(f.units[n] or "")
if u == nil or not u:isExist() or u:getPlayerName() ~= nil then error("unit gone", 0) end
local ctrl = u:getController()
local p = u:getPoint()
local desc = u:getDesc() or {}
local heli = desc.category == Unit.Category.HELICOPTER
local function clamp(v, lo, hi)
    if v < lo then return lo elseif v > hi then return hi end
    return v
end
local function speedMps(kmh)
    if heli then return clamp(kmh, 40, 320) / 3.6 end
    return clamp(kmh, 200, 1100) / 3.6
end
local function altitude(m, agl)
    if agl == 1 then
        if heli then return clamp(m, 10, 3000) end
        return clamp(m, 50, 12000)
    end
    if heli then return clamp(m, 0, 6000) end
    return clamp(m, 0, 15000)
end
local previousSteer = f.steer[n]
]]

--: Splices: grid heading deg, speed km/h, altitude m, agl 0/1. The steering
--: point goes 1.5 km ahead; `STEER_CODE` moves it.
local FLY_BODY = [[
local h = math.rad(%d)
local agl = %d
local s = { h = h, speed = speedMps(%d), alt = altitude(%d, agl), agl = agl }
s.x, s.z = p.x + 1500 * math.cos(h), p.z + 1500 * math.sin(h)
mission(ctrl, s.x, s.z, s.speed, s.alt, s.agl)
f.steer[n] = s
return "fly"
]]

--: Splices: x, z, speed km/h, altitude m, agl 0/1. DCS ends the task at
--: the point and the wingman rejoins by itself (WB-1); body-layer decides
--: whether it holds there instead.
local FLY_TO_BODY = [[
local agl = %d
mission(ctrl, %d, %d, speedMps(%d), altitude(%d, agl), agl)
return "fly_to"
]]

--: Pass through the search point. Keep the continuing waypoint under
--: the lease so DCS does not end the independent task at the cue.
local RECOVER_TO_BODY = [[
local agl, x, z = %d, %d, %d
local speed, alt = speedMps(%d), altitude(%d, agl)
if not u:inAir() or not p or not finite(p.x) or not finite(p.z) then
    error("bad recovery state", 0)
end
local dx, dz = x - p.x, z - p.z
if dx * dx + dz * dz < 1 then
    local attitude = u:getPosition()
    local ahead = attitude and attitude.x
    if not ahead or not finite(ahead.x) or not finite(ahead.z)
        or ahead.x * ahead.x + ahead.z * ahead.z < 0.01 then
        error("bad recovery heading", 0)
    end
    dx, dz = ahead.x, ahead.z
end
local h = math.atan2(dz, dx)
local s = { h = h, speed = speed, alt = alt, agl = agl }
s.x, s.z = x + 1500 * math.cos(h), z + 1500 * math.sin(h)
mission(ctrl, s.x, s.z, s.speed, s.alt, s.agl)
f.steer[n] = s
return "recover_to"
]]

local RENDEZVOUS_BODY = [[
local agl, x, z = %d, %d, %d
local speed, alt = speedMps(%d), altitude(%d, agl)
if not u:inAir() then error("unit on ground", 0) end
local point = { x = x, y = z }
local orbit = {
    pattern = AI.Task.OrbitPattern.CIRCLE,
    point = point,
    speed = speed,
}
-- An omitted orbit altitude inherits the waypoint's altitude reference.
if agl == 0 then orbit.altitude = alt end
mission(ctrl, x, z, speed, alt, agl, {
    { id = "Orbit", enabled = true, auto = false, number = 1, params = orbit },
})
f.steer[n] = nil
return "rendezvous"
]]

--: Independent of steering. Record an attempted presentation before
--: invoking the effect so a lost acknowledgement cannot launch twice.
local SIGNAL_FLARE_CODE = MISSION_FN .. [[
local f = _G.PetrobrainFlight
if not f or f.sequence ~= %d then return "ERR|wrong mission" end
local n, request, color = %d, %d, %d
local player = world.getPlayer()
if not player or player:getName() ~= f.playerName then return "ERR|no active flight" end
local name = f.leadNames[n]
local u = name and Unit.getByName(name)
if not u or not u:isExist() or not u:inAir() or u:getLife() <= 0 then
    return "ERR|unit unavailable"
end
local group = u:getGroup()
local aircraft = u:getTypeName()
local capable = aircraft == "Mi-24P" or aircraft == "Mi-24V" or aircraft == "Mi-8MT"
    or aircraft == "Mi-8MTV2" or aircraft == "Mi-8MTV-2"
if not group or group:getID() ~= f.groupId or not capable
    or (name ~= f.playerName and u:getPlayerName() ~= nil) then
    return "ERR|signal flare unavailable"
end
local attempts = f.signalFlares[n]
if not attempts then
    attempts = { count = 0 }
    f.signalFlares[n] = attempts
end
if attempts[request] then return "OK|already attempted" end
if attempts.count >= 8 then return "ERR|no signal flares" end
local p = u:getPoint()
local show = trigger and trigger.action and trigger.action.signalFlare
if type(show) ~= "function" or not p or not finite(p.x) or not finite(p.y) or not finite(p.z) then
    return "ERR|no signal flare position or effect"
end
attempts[request], attempts.count = true, attempts.count + 1
local ok = pcall(show, p, color, 0)
return ok and "OK|signal_flare" or "ERR|presentation failed"
]]

--: Splices: has_point 0/1, x, z. WB-1's hold: `Orbit` at speed 0 hovers a
--: helicopter; an aircraft circles at its own default speed. Reset first
--: so holds do not stack.
local HOLD_BODY = [[
local x, z = p.x, p.z
if %d == 1 then x, z = %d, %d end
local params = { pattern = AI.Task.OrbitPattern.CIRCLE, point = { x = x, y = z }, altitude = p.y }
if heli then params.speed = 0 end
ctrl:resetTask()
ctrl:pushTask({ id = "Orbit", params = params })
return "hold"
]]

local HOLD_POSITION_BODY = [[
if not u:inAir() then error("unit on ground", 0) end
local v = u:getVelocity()
if not p or not v or not finite(p.x) or not finite(p.y) or not finite(p.z)
    or not finite(v.x) or not finite(v.z) then
    error("bad hold position sample", 0)
end
local kmh = 3.6 * math.sqrt(v.x * v.x + v.z * v.z)
if not finite(kmh) then error("bad hold position speed", 0) end
local speed = speedMps(kmh)
local alt = altitude(p.y, 0)
mission(ctrl, p.x, p.z, speed, alt, 0, {
    {
        id = "Orbit", enabled = true, auto = false, number = 1,
        params = {
            pattern = AI.Task.OrbitPattern.CIRCLE,
            point = { x = p.x, y = p.z },
            altitude = alt, speed = speed,
        },
    },
})
f.steer[n] = nil
return "hold_position"
]]

--: WB-6 attack (`plans/wb-6-attack/plan.md`). Splices: the target's unit
--: name (`%q`, checked by `buildGoal`), then up to three weapon indices into
--: `FLAGS` in preference order, 0 for none. One weapon is used alone; of
--: several, the first the wingman carries, else the first. `weaponType`
--: values and "no `weaponType` is dropped" were flown 2026-12-22; the
--: `getAmmo` classification is documented, not flown. Reset first so
--: attacks do not stack.
local ATTACK_BODY = [[
local FLAGS = { 131072, 805306368, 30720 }
local t = Unit.getByName(%q)
if t == nil or not t:isExist() then error("no target", 0) end
if t:getCoalition() == u:getCoalition() then error("friendly target", 0) end
local order = { %d, %d, %d }
local pick = order[1]
if order[2] ~= 0 then
    local carried = {}
    local aam = Weapon.MissileCategory and Weapon.MissileCategory.AAM
    for _, a in ipairs(u:getAmmo() or {}) do
        local d = a.desc or {}
        if (a.count or 0) > 0 then
            if d.category == Weapon.Category.MISSILE and (aam == nil or d.missileCategory ~= aam) then
                carried[1] = true
            elseif d.category == Weapon.Category.SHELL then
                carried[2] = true
            elseif d.category == Weapon.Category.ROCKET then
                carried[3] = true
            end
        end
    end
    for _, w in ipairs(order) do
        if w ~= 0 and carried[w] then pick = w break end
    end
end
ctrl:resetTask()
ctrl:pushTask({ id = "AttackUnit", params = { unitId = t:getID(), weaponType = FLAGS[pick] } })
return "attack " .. tostring(FLAGS[pick])
]]

--: Splices: mission sequence, helicopter code, airplane code. Zero means
--: the name is unavailable for that category. Keep group options outside
--: wingman task state so applying one preserves any active wingman goal.
local FORMATION_CODE = [[
local ok, msg = pcall(function()
    local f = _G.PetrobrainFlight
    local player = world.getPlayer()
    local grp = player and player:getGroup()
    if not f or f.sequence ~= %d or not grp or grp:getID() ~= f.groupId then
        error("no current census group", 0)
    end
    local category = grp:getCategory()
    local code = 0
    if category == Group.Category.HELICOPTER then code = %d end
    if category == Group.Category.AIRPLANE then code = %d end
    if code == 0 then error("formation unavailable for this category", 0) end
    grp:getController():setOption(AI.Option.Air.id.FORMATION, code)
    return "formation requested"
end)
return (ok and "OK|" or "ERR|") .. tostring(msg)
]]

--: Default spacing in DCS's packed formation enum. Each row orders
--: helicopter and airplane codes, using zero for unavailable combinations.
local FORMATIONS = {
    ["line abreast"] = {0, 65537},
    trail = {0, 131073},
    wedge = {524288, 196609},
    ["echelon right"] = {589826, 262145},
    ["echelon left"] = {590082, 327681},
    ["finger four"] = {0, 393217},
    ["spread four"] = {0, 458753},
    ["front right"] = {655361, 0},
    ["front left"] = {655617, 0},
    column = {720896, 0},
}

--: No splice. `resetTask` sends the wingman back to formation (WB-1).
local REJOIN_BODY = [[
ctrl:resetTask()
return "rejoin"
]]

--: A lease carries a fixed leader-local offset. The steering tick resolves
--: both identities afresh and releases the active task if the geometry is lost.
local FOLLOW_BODY = [[
local heliCode, airplaneCode = %d, %d
local guarded = %d == 1
if (heli and heliCode == 0) or (not heli and airplaneCode == 0) then
    if not guarded then ctrl:resetTask() end
    error("formation unavailable for this category", 0)
end
local leader, leadSlot, leadId = %d, %d, %.0f
f.steer[n] = {
    leader = leader ~= 0 and leader or nil,
    leadSlot = leadSlot ~= 0 and leadSlot or nil,
    leadId = leadId ~= 0 and leadId or nil,
    forward = %d, right = %d, up = %d, heli = heli, following = true, guarded = guarded,
    active = %d == 1
        or (previousSteer ~= nil and (not previousSteer.following or previousSteer.active)),
}
return "follow"
]]

local FOLLOW_FN = [[
local function aircraftName(f, id)
    local now = timer.getTime()
    -- Share one lookup across missing leases and retry after late activation.
    if not f.aircraftLookupAt or now >= f.aircraftLookupAt then
        f.aircraftLookupAt, f.aircraftNames = now + 5, {}
        for _, side in ipairs({coalition.side.NEUTRAL, coalition.side.RED, coalition.side.BLUE}) do
            for _, category in ipairs({Group.Category.AIRPLANE, Group.Category.HELICOPTER}) do
                for _, group in ipairs(coalition.getGroups(side, category) or {}) do
                    local ok, units = pcall(function()
                        if group:isExist() then return group:getUnits() end
                    end)
                    if ok then
                        for _, unit in ipairs(units or {}) do
                            local available, unitId, unitName = pcall(function()
                                if unit:isExist() then return unit:getID(), unit:getName() end
                            end)
                            if available and unitId and unitName then
                                f.aircraftNames[unitId] = unitName
                            end
                        end
                    end
                end
            end
        end
    end
    return f.aircraftNames[id]
end
local function follow(f, u, s)
    local name
    if s.leadId then
        name = s.leadName or aircraftName(f, s.leadId)
    elseif s.leadSlot then
        name = f.leadNames[s.leadSlot]
    else
        name = s.leader == 1 and f.playerName or f.units[s.leader]
    end
    local lead = name and Unit.getByName(name)
    local leadGroup = lead and lead:isExist() and lead:getGroup()
    local group = u:getGroup()
    if s.leadId then
        if not leadGroup or lead:getID() ~= s.leadId then
            s.leadName = nil
            return false
        end
        s.leadName = name
    end
    if not leadGroup or not group or group:getID() ~= f.groupId
        or (not s.leadId and leadGroup:getID() ~= f.groupId)
        or name == u:getName() or not lead:inAir() or not u:inAir() then
        return false
    end
    local orientation = lead:getPosition()
    local ahead = orientation and orientation.x
    local velocity, p, lp = lead:getVelocity(), u:getPoint(), lead:getPoint()
    if not ahead or not velocity or not p or not lp then return false end
    local values = {ahead.x, ahead.z, velocity.x, velocity.z, p.x, p.z, lp.x, lp.y, lp.z}
    for i = 1, 9 do
        if not finite(values[i]) then return false end
    end
    local minSpeed = s.heli and 40 / 3.6 or 200 / 3.6
    local maxSpeed = s.heli and 320 / 3.6 or 1100 / 3.6
    local leadSpeed = math.sqrt(velocity.x * velocity.x + velocity.z * velocity.z)
    local norm = math.sqrt(ahead.x * ahead.x + ahead.z * ahead.z)
    if norm < 0.1 or leadSpeed < minSpeed or leadSpeed > maxSpeed then return false end
    local fx, fz = ahead.x / norm, ahead.z / norm
    local tx = lp.x + s.forward * fx - s.right * fz
    local tz = lp.z + s.forward * fz + s.right * fx
    local dx, dz = tx - p.x, tz - p.z
    local errorDistance = math.sqrt(dx * dx + dz * dz)
    local gain = math.min(0.2, 20 / math.max(errorDistance, 1))
    local vx, vz = velocity.x + gain * dx, velocity.z + gain * dz
    local requested = math.sqrt(vx * vx + vz * vz)
    if not finite(requested) then return false end
    local hx, hz = fx, fz
    if requested >= 1 then hx, hz = vx / requested, vz / requested end
    local speed = math.max(minSpeed, math.min(maxSpeed, requested))
    local ceiling = s.heli and 6000 or 15000
    local alt = math.max(0, math.min(ceiling, lp.y + s.up))
    local x, z = p.x + 1500 * hx, p.z + 1500 * hz
    local terrainFloor
    if s.leadSlot or s.leadId then
        local slotGround = land.getHeight({x = tx, y = tz})
        local waypointGround = land.getHeight({x = x, y = z})
        if not finite(slotGround) or not finite(waypointGround) then return false end
        terrainFloor = math.max(slotGround, waypointGround) + (s.heli and 10 or 50)
        if terrainFloor > ceiling then return false end
        alt = math.max(alt, terrainFloor)
    end
    if not s.x or (terrainFloor and s.alt < terrainFloor)
        or (s.x - p.x)^2 + (s.z - p.z)^2 < 800^2
        or (s.hx - hx)^2 + (s.hz - hz)^2 >= 0.02
        or math.abs(s.speed - speed) >= 3 or math.abs(s.alt - alt) >= 20 then
        mission(u:getController(), x, z, speed, alt, 0)
        s.x, s.z, s.hx, s.hz = x, z, hx, hz
        s.speed, s.alt, s.active = speed, alt, true
    end
    return true
end
]]

--: Only leases confirmed active by the hook may move waypoints. The
--: caller prefixes a list of the corresponding validated flight numbers.
local STEER_CODE = MISSION_FN .. FOLLOW_FN .. [[
local function steerCourse(u, s)
    local p = u:getPoint()
    if not p or not finite(p.x) or not finite(p.z) then return false end
    local dx, dz = s.x - p.x, s.z - p.z
    if dx * dx + dz * dz >= 800 * 800 then return false end
    local x, z = p.x + 1500 * math.cos(s.h), p.z + 1500 * math.sin(s.h)
    mission(u:getController(), x, z, s.speed, s.alt, s.agl)
    s.x, s.z = x, z
    return true
end

local function keepIndependentCourse(u, s)
    if s.course then return steerCourse(u, s.course) end
    local p, v, attitude = u:getPoint(), u:getVelocity(), u:getPosition()
    local ahead = attitude and attitude.x
    if not u:inAir() or not p or not v or not ahead or not finite(p.x)
        or not finite(p.y) or not finite(p.z) or not finite(v.x) or not finite(v.z)
        or not finite(ahead.x) or not finite(ahead.z) then
        return false
    end
    local speed = math.sqrt(v.x * v.x + v.z * v.z)
    local h
    if speed >= 1 then
        h = math.atan2(v.z, v.x)
    elseif ahead.x * ahead.x + ahead.z * ahead.z >= 0.01 then
        h = math.atan2(ahead.z, ahead.x)
    else
        return false
    end
    speed = math.max(s.heli and 40 / 3.6 or 200 / 3.6, math.min(s.heli and 320 / 3.6 or 1100 / 3.6, speed))
    local ground = land.getHeight({x = p.x, y = p.z})
    if not finite(ground) then return false end
    local alt = math.max(s.heli and 10 or 50, math.min(s.heli and 3000 or 12000, p.y - ground))
    local x, z = p.x + 1500 * math.cos(h), p.z + 1500 * math.sin(h)
    mission(u:getController(), x, z, speed, alt, 1)
    s.course = {x = x, z = z, h = h, speed = speed, alt = alt, agl = 1}
    s.x = nil
    return true
end

local f = _G.PetrobrainFlight
if f == nil then return "OK|0" end
local moved = 0
for _, n in ipairs(active) do
    local s = f.steer[n]
    if s ~= nil then
        local u = Unit.getByName(f.units[n] or "")
        if u == nil or not u:isExist() or u:getPlayerName() ~= nil then
            f.steer[n] = nil
        elseif s.following then
            local ok, available = pcall(follow, f, u, s)
            if ok and available then
                s.course = nil
            elseif s.guarded then
                pcall(keepIndependentCourse, u, s)
            elseif s.active then
                local released = pcall(function() u:getController():resetTask() end)
                if released then
                    s.active, s.x = false, nil
                end
            end
        elseif steerCourse(u, s) then
            moved = moved + 1
        end
    end
end
return "OK|" .. moved
]]

--: A missing unit has no task to release. Clear its steering record too.
local RELEASE_CODE = [[
local f = _G.PetrobrainFlight
if f == nil then return "OK|rejoin" end
local n = %d
local u = Unit.getByName(f.units[n] or "")
if u and u:isExist() and u:getPlayerName() == nil then u:getController():resetTask() end
f.steer[n] = nil
return "OK|rejoin"
]]

local function goalChunk(number, body, keepSteerUntilApplied)
    return "local ok, msg = pcall(function()\n"
        .. string.format(GOAL_PRELUDE, number)
        .. (keepSteerUntilApplied and "" or "f.steer[n] = nil\n")
        .. body
        .. "\nend)\nreturn (ok and \"OK|\" or \"ERR|\") .. tostring(msg)\n"
end

--: Census retry interval, wall clock: model time stands still in the
--: briefing, where the census already answers.
local CENSUS_RETRY_S = 1.0
local RECOVERY_INTERVAL_S = 1.0

--: Loopback UDP port `collector.mission_start_receiver.DEFAULT_PORT`
--: listens on -- must match exactly.
local MISSION_START_PORT = 7799
local MISSION_START_HOST = "127.0.0.1"

--: WB-3 wingman command listener (collector -> this script):
--: `collector.command_sender.WINGMAN_DEFAULT_PORT`. Bound to loopback only,
--: never `"*"`, and only while a mission runs.
local WINGMAN_LISTEN_HOST = "127.0.0.1"
local WINGMAN_LISTEN_PORT = 7807
local MAX_WINGMAN_DATAGRAMS_PER_FRAME = 20

--: Model-time cadence of the steering check and the release check.
local STEER_INTERVAL_S = 1.0
--: A goal body-layer has not resent for this long is released: the wingman
--: goes back to formation rather than flying a heading for ever. Real time,
--: the clock body-layer resends on, so time acceleration cannot release a
--: goal that is still being resent. A released goal is forgotten: if
--: body-layer resends it after all, it is applied again.
local GOAL_RELEASE_S = 10.0

--: Input bounds for an inbound command. Out-of-range values are clamped
--: (the bridged chunk clamps again by category); a wrong type drops it.
local MAX_FLIGHT_NUMBER = 16
local MAX_GOAL_ID = 2147483647
local MAX_SPEED_KMH = 2000
local MAX_ALTITUDE_M = 20000
local MAX_COORD_ABS_M = 2000000
local MAX_TARGET_BYTES = 128
--: BL-B182: `schema.screen_message.MAX_TEXT_BYTES` -- must match.
local MAX_MESSAGE_BYTES = 256
--: How long `trigger.action.outText` shows a message, seconds.
local MESSAGE_SECONDS = 30
--: Index into `ATTACK_BODY`'s `FLAGS`.
local WEAPON_INDEX = { atgm = 1, cannon = 2, rockets = 3 }

local petrobrainMissionStart = {}

local sequence = 0
local sendSocket = nil
local censusPending = false
local nextCensusAt = 0
local censusWaitLogged = false
local missionStart = nil
local rosterCategory = nil
local nextRecoveryAt = 0
local listenSocket = nil
--: Per flight number: `{ goalId, kind, lastSeen }` of the goal last applied;
--: `lastSeen` is real time (`DCS.getRealTime`).
local goals = {}
local nextSteerAt = 0

local function logi(message)
    log.write("PetrobrainMissionStart", log.INFO, message)
end

--: The Hooks' shared `dostring` wrapper shape: `ok` is true only if the bridge call itself did not raise AND
--: `dostring_in`'s own success flag was not explicitly `false`.
local function dostring(state, code)
    local callOk, result, success = pcall(net.dostring_in, state, code)
    if not callOk then
        return false, "raised: " .. tostring(result)
    end
    return success ~= false, result
end

--: Best-effort read of the live mission's theatre string. Returns `nil`
--: (never raises) on any failure -- the mission-start signal must still be
--: sent even if theatre resolution does not work this firing.
local function resolveTheatre()
    local ok, result = dostring("scripting", "return env.mission.theatre")
    if ok and type(result) == "string" and result ~= "" then
        return result
    end
    return nil
end

--: `BL-B118` -- best-effort read of the live mission's QNH (mmHg),
--: mirroring `resolveTheatre()` exactly. Returns `nil` (never raises) on
--: any failure or non-number result.
local function resolveQnh()
    local ok, result = dostring("scripting", "return env.mission.weather.qnh")
    if ok and type(result) == "number" then
        return result
    end
    return nil
end

--: `BL-B118` -- same shape as `resolveQnh()`, for `env.mission.
--: weather.atmosphere_type`, carried for the record only.
local function resolveAtmosphereType()
    local ok, result = dostring("scripting", "return env.mission.weather.atmosphere_type")
    if ok and type(result) == "number" then
        return result
    end
    return nil
end

--: BL-15 Stage 2 (`plans/bl15-mission-start/plan-stage2.md`, Stage 4) --
--: best-effort absolute path of the original mission file.
--: `DCS.getMissionFilename()` is confirmed by the Stage 0 probe to return
--: a path relative to DCS's working directory (e.g. `.\Mods\aircraft\
--: ...`) in every start probed, mixing `\`/`/` separators -- made
--: absolute here via `lfs.currentdir()` so the collector (a separate
--: process, possibly not started from DCS's own working directory) can
--: open it without guessing. Returns `nil` (never raises) on any
--: failure, or if the returned path is already absolute (a drive letter
--: prefix), unchanged.
local function resolveMissionPath()
    local ok, filename = pcall(function() return DCS.getMissionFilename() end)
    if not ok or type(filename) ~= "string" or filename == "" then
        return nil
    end
    if filename:match("^%a:[\\/]") then
        return filename
    end
    local curOk, curDir = pcall(lfs.currentdir)
    if not curOk or type(curDir) ~= "string" or curDir == "" then
        return nil
    end
    local relative = filename:gsub("^%.[\\/]+", "")
    return curDir .. "\\" .. relative
end

--: BL-15 Stage 2 -- the temp copy DCS actually flies from, confirmed by
--: the Stage 0 probe to be exactly `lfs.tempdir() .. "tempMission.miz"`,
--: present at both `onMissionLoadBegin` and `onSimulationStart`. Returns
--: `nil` (never raises) only if `lfs.tempdir()` itself fails -- this
--: does not check the file exists; that is the collector's job when it
--: reads it.
local function resolveTempMissionPath()
    local ok, tempDir = pcall(lfs.tempdir)
    if not ok or type(tempDir) ~= "string" or tempDir == "" then
        return nil
    end
    return tempDir .. "tempMission.miz"
end

local function send(seq, message)
    if sendSocket == nil then
        sendSocket = socket.udp()
    end
    local ok, err = sendSocket:sendto(JSON:encode(message), MISSION_START_HOST, MISSION_START_PORT)
    if not ok then
        logi("send failed for sequence=" .. tostring(seq) .. ": " .. tostring(err))
    end
end

local function replayMissionState(now)
    if missionStart == nil or now < nextRecoveryAt then return end
    nextRecoveryAt = now + RECOVERY_INTERVAL_S
    local replay = { replay = true }
    for key, value in pairs(missionStart) do replay[key] = value end
    send(sequence, replay)
    if censusPending then return end
    local ok, roster = dostring("scripting", LIVE_ROSTER_CODE)
    if ok and type(roster) == "string" and roster ~= "" then
        send(sequence, {
            kind = "roster", sequence = sequence, payload = roster,
            category = rosterCategory, replay = true,
        })
    end
end

--: One census attempt. Sends the roster and returns true once the player
--: unit exists; returns false to retry.
local function tryCensus()
    local ok, result = dostring("scripting", "local petrobrainSequence = " .. tostring(sequence) .. "\n" .. CENSUS_CODE)
    if not ok or type(result) ~= "string" or result == "WAIT" or result == "" then
        if not censusWaitLogged then
            censusWaitLogged = true
            logi("census waiting: ok=" .. tostring(ok) .. " result=" .. tostring(result))
        end
        return false
    end
    local _, category = dostring("scripting", [[
        local player = world.getPlayer()
        local group = player and player:getGroup()
        if not group or group:getID() ~= _G.PetrobrainFlight.groupId then return "" end
        local category = group:getCategory()
        if category == Group.Category.HELICOPTER then return "helicopter" end
        if category == Group.Category.AIRPLANE then return "airplane" end
        return ""
    ]])
    rosterCategory = (category == "helicopter" or category == "airplane") and category or nil
    send(sequence, {
        kind = "roster", sequence = sequence, payload = result,
        category = rosterCategory,
    })
    logi("census sent sequence=" .. tostring(sequence) .. " lines=" .. tostring(select(2, result:gsub("\n", "")) + 1))
    return true
end

--: Integer in `[lo, hi]` or `nil` for anything else (wrong type, NaN,
--: infinity, fraction): a malformed command is dropped, not guessed at.
local function strictInt(value, lo, hi)
    if type(value) ~= "number" or value ~= value or value ~= math.floor(value) then
        return nil
    end
    if value < lo or value > hi then
        return nil
    end
    return value
end

--: Number clamped to `[lo, hi]` and rounded, or `nil` for a non-number,
--: NaN or infinity.
local function clampedInt(value, lo, hi)
    if type(value) ~= "number" or value ~= value or value == math.huge or value == -math.huge then
        return nil
    end
    if value < lo then value = lo elseif value > hi then value = hi end
    return math.floor(value + 0.5)
end

local function refFlag(ref)
    if ref == "agl" then return 1 elseif ref == "msl" then return 0 end
    return nil
end

--: `ATTACK_BODY`'s weapon splices: three indices, 0 padded, or `nil` for
--: anything but a list of 1-3 distinct known weapon names.
local function weaponOrder(weapons)
    if type(weapons) ~= "table" then return nil end
    local count = 0
    for _ in pairs(weapons) do count = count + 1 end
    if count < 1 or count > 3 or count ~= #weapons then return nil end
    local order, seen = { 0, 0, 0 }, {}
    for i = 1, count do
        local index = WEAPON_INDEX[weapons[i]]
        if index == nil or seen[index] then return nil end
        seen[index] = true
        order[i] = index
    end
    return order
end

--: The bridged chunk for one decoded command, or `nil` and a reason.
local function buildGoal(number, decoded, current)
    local kind = decoded.kind
    if kind == "follow" then
        local forward = strictInt(decoded.forward_m, -3000, 3000)
        local right = strictInt(decoded.right_m, -3000, 3000)
        if forward == nil or right == nil then return nil, "bad follow offset" end
        if decoded.visual_required ~= nil and type(decoded.visual_required) ~= "boolean" then
            return nil, "bad follow visual guard"
        end
        local leader, leadSlot, leadId, up = 0, 0, 0, 0
        local heliCode, airplaneCode = 1, 1
        if decoded.lead_slot ~= nil or decoded.lead_unit_id ~= nil then
            if decoded.leader ~= nil or decoded.formation ~= nil
                or (decoded.lead_slot ~= nil and decoded.lead_unit_id ~= nil) then
                return nil, "ambiguous follow lead"
            end
            if decoded.lead_slot ~= nil then
                leadSlot = strictInt(decoded.lead_slot, 1, MAX_FLIGHT_NUMBER)
                if leadSlot == nil or leadSlot == number then return nil, "bad follow slot" end
            else
                leadId = strictInt(decoded.lead_unit_id, 1, 2 ^ 53 - 1)
                if leadId == nil then return nil, "bad follow unit ID" end
            end
            up = strictInt(decoded.up_m, -3000, 3000)
            if up == nil then return nil, "bad vertical follow offset" end
        else
            leader = strictInt(decoded.leader, 1, 3)
            local shape = FORMATIONS[decoded.formation]
            if not ((leader == 1 and (number == 2 or number == 3))
                or (leader == 3 and number == 4)) or shape == nil or decoded.up_m ~= nil then
                return nil, "bad follow slot"
            end
            heliCode, airplaneCode = shape[1], shape[2]
        end
        local replace = current and current.kind ~= "rejoin" and current.kind ~= "follow"
        return goalChunk(number, string.format(FOLLOW_BODY, heliCode, airplaneCode,
            decoded.visual_required and 1 or 0, leader, leadSlot, leadId,
            forward, right, up, replace and 1 or 0), decoded.visual_required)
    end
    if kind == "attack" then
        local target = decoded.target
        if type(target) ~= "string" or #target < 1 or #target > MAX_TARGET_BYTES
            or target:find("%c") then
            return nil, "bad target"
        end
        local order = weaponOrder(decoded.weapons)
        if order == nil then return nil, "bad weapons" end
        return goalChunk(number, string.format(ATTACK_BODY, target, order[1], order[2], order[3]))
    end
    if kind == "rejoin" then
        return goalChunk(number, REJOIN_BODY)
    end
    if kind == "hold_position" then
        return goalChunk(number, HOLD_POSITION_BODY, true)
    end
    if kind == "hold" then
        if decoded.x == nil and decoded.z == nil then
            return goalChunk(number, string.format(HOLD_BODY, 0, 0, 0))
        end
        local x = clampedInt(decoded.x, -MAX_COORD_ABS_M, MAX_COORD_ABS_M)
        local z = clampedInt(decoded.z, -MAX_COORD_ABS_M, MAX_COORD_ABS_M)
        if x == nil or z == nil then return nil, "bad hold point" end
        return goalChunk(number, string.format(HOLD_BODY, 1, x, z))
    end
    local speed = clampedInt(decoded.speed_kmh, 0, MAX_SPEED_KMH)
    local alt = clampedInt(decoded.altitude_m, 0, MAX_ALTITUDE_M)
    local agl = refFlag(decoded.ref)
    if speed == nil or alt == nil or agl == nil then
        return nil, "bad speed, altitude or ref"
    end
    if kind == "fly" then
        local heading = clampedInt(decoded.heading_deg, 0, 359)
        if heading == nil then return nil, "bad heading" end
        return goalChunk(number, string.format(FLY_BODY, heading, agl, speed, alt))
    end
    if kind == "fly_to" or kind == "recover_to" or kind == "rendezvous" then
        local x = clampedInt(decoded.x, -MAX_COORD_ABS_M, MAX_COORD_ABS_M)
        local z = clampedInt(decoded.z, -MAX_COORD_ABS_M, MAX_COORD_ABS_M)
        if x == nil or z == nil then return nil, "bad point" end
        local body = kind == "recover_to" and RECOVER_TO_BODY
            or kind == "rendezvous" and RENDEZVOUS_BODY or FLY_TO_BODY
        return goalChunk(number, string.format(body, agl, x, z, speed, alt), kind ~= "fly_to")
    end
    return nil, "unknown kind"
end

--: Applies one command unless it belongs to another mission or repeats the
--: goal already applied, in which case it only refreshes the release clock.
--: `now` is real time.
local function applyWingman(decoded, now)
    if decoded.sequence ~= sequence then
        return
    end
    local number = strictInt(decoded.number, 1, MAX_FLIGHT_NUMBER)
    local goalId = strictInt(decoded.goal_id, 0, MAX_GOAL_ID)
    if number == nil or goalId == nil then
        return
    end
    local current = goals[number]
    if current ~= nil and current.goalId == goalId and not current.releasing then
        current.lastSeen = now
        return
    end
    local chunk, reason = buildGoal(number, decoded, current)
    if chunk == nil then
        logi("wingman " .. tostring(number) .. " goal " .. tostring(goalId) .. " dropped: " .. reason)
        return
    end
    local ok, result = dostring("scripting", chunk)
    logi("wingman " .. tostring(number) .. " goal " .. tostring(goalId) .. ": " .. tostring(ok) .. " " .. tostring(result))
    -- These goals earn a lease only after the scripting state installs them.
    if (decoded.kind == "follow" or decoded.kind == "hold_position"
        or decoded.kind == "recover_to" or decoded.kind == "rendezvous")
        and (not ok or result ~= "OK|" .. decoded.kind) then
        return
    end
    -- A failed replacement leaves a pending release responsible for the old task.
    if current and current.releasing and (not ok or type(result) ~= "string" or result:sub(1, 3) ~= "OK|") then
        return
    end
    goals[number] = { goalId = goalId, kind = decoded.kind, lastSeen = now }
end

local SIGNAL_FLARE_COLORS = { green = 0, red = 1, white = 2, yellow = 3 }

local function showSignalFlare(decoded)
    if decoded.sequence ~= sequence then return end
    local number = strictInt(decoded.number, 1, MAX_FLIGHT_NUMBER)
    local request = strictInt(decoded.goal_id, 0, MAX_GOAL_ID)
    local color = SIGNAL_FLARE_COLORS[decoded.color]
    if number == nil or request == nil or color == nil then return end
    local ok, result = dostring("scripting", string.format(SIGNAL_FLARE_CODE, sequence, number, request, color))
    logi("signal flare " .. tostring(number) .. " request " .. tostring(request) .. ": "
        .. tostring(ok) .. " " .. tostring(result))
end

--: BL-B182: shows one checked text message; a bad one is dropped.
local function showMessage(text)
    if type(text) ~= "string" or #text < 1 or #text > MAX_MESSAGE_BYTES
        or text:find("%c") then
        logi("message dropped: bad text")
        return
    end
    local ok, result = dostring("scripting",
        string.format("trigger.action.outText(%q, %d)", text, MESSAGE_SECONDS))
    logi("message shown: " .. tostring(ok) .. " " .. tostring(result))
end

--: Drains pending commands; per flight number only the last one this frame
--: is applied, with the last formation and independent one-shot effects.
--: `now` is real time.
local function pollWingmanCommands(now)
    if listenSocket == nil then
        return
    end
    local latest = {}
    local formation = nil
    local messages = {}
    local flares = {}
    local recoveryRequested = false
    for _ = 1, MAX_WINGMAN_DATAGRAMS_PER_FRAME do
        local data = listenSocket:receivefrom()
        if data == nil then
            break
        end
        local decodeOk, decoded = pcall(function() return JSON:decode(data) end)
        if decodeOk and type(decoded) == "table" and decoded.op == "wingman" then
            if decoded.kind == "formation" then
                if decoded.sequence == sequence and decoded.number == nil and decoded.goal_id == nil then
                    formation = FORMATIONS[decoded.formation] or formation
                end
            elseif decoded.kind == "signal_flare" then
                flares[#flares + 1] = decoded
            else
                local number = strictInt(decoded.number, 1, MAX_FLIGHT_NUMBER)
                if number ~= nil then
                    latest[number] = decoded
                end
            end
        elseif decodeOk and type(decoded) == "table" and decoded.op == "message" then
            messages[#messages + 1] = decoded
        elseif decodeOk and type(decoded) == "table" and decoded.op == "mission_state" then
            recoveryRequested = true
        end
    end
    for _, decoded in pairs(latest) do
        applyWingman(decoded, now)
    end
    if formation ~= nil then
        local chunk = string.format(FORMATION_CODE, sequence, formation[1], formation[2])
        local ok, result = dostring("scripting", chunk)
        logi("flight formation: " .. tostring(ok) .. " " .. tostring(result))
    end
    for _, message in ipairs(messages) do
        showMessage(message.text)
    end
    for _, flare in ipairs(flares) do
        showSignalFlare(flare)
    end
    if recoveryRequested then replayMissionState(now) end
end

--: Once a second of model time: release goals body-layer stopped resending
--: for `GOAL_RELEASE_S` of real time, then move steering points.
local function steerAndRelease(modelNow, realNow)
    if modelNow < nextSteerAt then
        return
    end
    nextSteerAt = modelNow + STEER_INTERVAL_S
    local active = {}
    for number, goal in pairs(goals) do
        if goal.kind ~= "rejoin" and realNow - goal.lastSeen >= GOAL_RELEASE_S then
            goal.releasing = true
            local ok, result = dostring("scripting", string.format(RELEASE_CODE, number))
            if ok and result == "OK|rejoin" then
                goals[number] = nil
                logi("wingman " .. tostring(number) .. " released")
            else
                logi("wingman " .. tostring(number) .. " release failed: " .. tostring(result))
            end
        elseif goal.kind == "fly" or goal.kind == "follow" or goal.kind == "recover_to" then
            active[#active + 1] = tostring(number)
        end
    end
    if #active > 0 then
        local chunk = "local active = {" .. table.concat(active, ",") .. "}\n" .. STEER_CODE
        local ok, result = dostring("scripting", chunk)
        if not ok or type(result) ~= "string" or result:sub(1, 3) ~= "OK|" then
            logi("steer failed: " .. tostring(ok) .. " " .. tostring(result))
        end
    end
end

local function openListener()
    if listenSocket ~= nil then
        return
    end
    local sock = socket.udp()
    local ok, err = sock:setsockname(WINGMAN_LISTEN_HOST, WINGMAN_LISTEN_PORT)
    if ok then
        sock:settimeout(0)
        listenSocket = sock
        logi("wingman listener bound on " .. WINGMAN_LISTEN_HOST .. ":" .. tostring(WINGMAN_LISTEN_PORT))
    else
        logi("failed to bind wingman listener: " .. tostring(err))
    end
end

local function closeListener()
    if listenSocket ~= nil then
        listenSocket:close()
        listenSocket = nil
    end
end

local function wingmanFrame()
    local realNow = DCS.getRealTime()
    pollWingmanCommands(realNow)
    steerAndRelease(DCS.getModelTime(), realNow)
end

function petrobrainMissionStart.onSimulationFrame()
    local wingmanOk, wingmanErr = pcall(wingmanFrame)
    if not wingmanOk then
        logi("wingman frame failed: " .. tostring(wingmanErr))
    end
    if not censusPending then
        return
    end
    local now = DCS.getRealTime()
    if now < nextCensusAt then
        return
    end
    nextCensusAt = now + CENSUS_RETRY_S
    local ok, done = pcall(tryCensus)
    if not ok then
        logi("census failed: " .. tostring(done))
    elseif done then
        censusPending = false
    end
end

function petrobrainMissionStart.onSimulationStop()
    censusPending = false
    missionStart = nil
    rosterCategory = nil
    goals = {}
    closeListener()
    logi("onSimulationStop sequence=" .. tostring(sequence))
    local ok, err = pcall(send, sequence, { kind = "stop", sequence = sequence })
    if not ok then
        logi("stop send failed: " .. tostring(err))
    end
end

function petrobrainMissionStart.onSimulationStart()
    sequence = sequence + 1
    local theatreOk, theatre = pcall(resolveTheatre)
    local resolvedTheatre = theatreOk and theatre or nil
    local qnhOk, qnh = pcall(resolveQnh)
    local resolvedQnh = qnhOk and qnh or nil
    local atmosphereOk, atmosphereType = pcall(resolveAtmosphereType)
    local resolvedAtmosphereType = atmosphereOk and atmosphereType or nil
    local missionPathOk, missionPath = pcall(resolveMissionPath)
    local resolvedMissionPath = missionPathOk and missionPath or nil
    local tempMissionPathOk, tempMissionPath = pcall(resolveTempMissionPath)
    local resolvedTempMissionPath = tempMissionPathOk and tempMissionPath or nil
    logi(
        "onSimulationStart sequence=" .. tostring(sequence)
            .. " theatre=" .. tostring(resolvedTheatre)
            .. " qnh=" .. tostring(resolvedQnh)
            .. " atmosphere_type=" .. tostring(resolvedAtmosphereType)
            .. " mission_path=" .. tostring(resolvedMissionPath)
            .. " temp_mission_path=" .. tostring(resolvedTempMissionPath)
    )
    missionStart = {
        sequence = sequence,
        theatre = resolvedTheatre,
        qnh = resolvedQnh,
        atmosphere_type = resolvedAtmosphereType,
        mission_path = resolvedMissionPath,
        temp_mission_path = resolvedTempMissionPath,
    }
    rosterCategory = nil
    nextRecoveryAt = 0
    censusPending = true
    censusWaitLogged = false
    nextCensusAt = 0
    goals = {}
    nextSteerAt = 0
    local listenOk, listenErr = pcall(openListener)
    if not listenOk then
        logi("wingman listener failed: " .. tostring(listenErr))
    end
    -- Body-layer can send its startup message as soon as it sees this event.
    local ok, err = pcall(send, sequence, missionStart)
    if not ok then
        logi("sendMissionStart failed: " .. tostring(err))
    end
end

DCS.setUserCallbacks(petrobrainMissionStart)

logi("loaded")
