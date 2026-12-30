--[[
Deploy to Saved Games/DCS/Scripts/Hooks. The mission bridge requires the
autoexec.cfg opt-in documented in aircraft-layer/WORKFLOW.md.

The handler captures event-time observations. The collector owns emitter
retention. PB_ACTIVE_FIRING_UNITS is updated immediately so the LOS hook
can prioritize firing units under its sightline cap.

See schema.firing.FiringEventBatch and collector.firing_records for the
two UDP payload contracts.
--]]

log.write("PetrobrainFiringEvents", log.INFO, "Loading - Petrobrain firing events")

package.path = package.path
    .. ";.\\LuaSocket\\?.lua;"
    .. ".\\Scripts\\?.lua;"
    .. ".\\Scripts\\UI\\?.lua;"
package.cpath = package.cpath .. ";.\\LuaSocket\\?.dll;"

local socket = require("socket")
local DCS = require("DCS")

local JSON = loadfile("Scripts\\JSON.lua")()

-- Must match collector.firing_receiver.DEFAULT_PORT.
local FIRING_SEND_HOST = "127.0.0.1"
local FIRING_SEND_PORT = 7798

local POLL_INTERVAL_S = 1.0

-- Register once per mission scripting state.
local EVENT_REGISTER_CODE = [[
if not PB_FIRING_HANDLER_REGISTERED then
    PB_FIRING_EVENT_QUEUE = {}
    PB_ACTIVE_FIRING_UNITS = PB_ACTIVE_FIRING_UNITS or {}
    -- Own-weapon sequence keys are independent of DCS object IDs.
    PB_OWN_WEAPONS = PB_OWN_WEAPONS or {}
    PB_OWN_WEAPON_SEQ = PB_OWN_WEAPON_SEQ or 0
    PB_OWN_WEAPON_QUEUE = PB_OWN_WEAPON_QUEUE or {}
    local eventNames = {}
    for name, id in pairs(world.event) do
        eventNames[id] = name
    end
    local ALLOWED_KINDS = {
        S_EVENT_SHOOTING_START = true,
        S_EVENT_SHOOTING_END = true,
        S_EVENT_SHOT = true,
        S_EVENT_DEAD = true,
        S_EVENT_CRASH = true,
    }
    local function safeName(obj)
        if obj == nil then return nil end
        local ok, n = pcall(function() return obj:getName() end)
        if ok and n ~= nil then return tostring(n) end
        return nil
    end
    local function targetsOwnship(target)
        if target == nil then return false end
        local okP, player = pcall(world.getPlayer)
        if not okP or player == nil then return false end
        local playerName = safeName(player)
        local targetName = safeName(target)
        if playerName == nil or targetName == nil then return false end
        return playerName == targetName
    end
    local function initiatorPosition(initiator)
        if initiator == nil then return nil, nil end
        local okPos, pos = pcall(function() return initiator:getPosition() end)
        if not okPos or pos == nil or pos.p == nil then return nil, nil end
        return pos.p.x, pos.p.z
    end
    local function isPlayerShot(initiator)
        if initiator == nil then return false end
        local okP, player = pcall(world.getPlayer)
        if not okP or player == nil then return false end
        local playerName = safeName(player)
        local initName = safeName(initiator)
        if playerName == nil or initName == nil then return false end
        return playerName == initName
    end
    -- Reserve the wire delimiters and bound the weapon name.
    local function sanitizeTypeName(raw)
        if raw == nil then return "nil" end
        local s = tostring(raw)
        if #s > 48 then s = s:sub(1, 48) end
        s = s:gsub("[:;|]", "_")
        return s
    end
    local records, bursts, shots, recentBursts = {}, {}, {}, {}
    local sequence = 0
    local outcomeGrace = 10
    local bubbleRadiusSquared = 10000 * 10000 -- Same radius as the LOS hook.

    local function id(obj)
        local ok, value = pcall(function() return obj:getID() end)
        if ok then return tonumber(value) end
    end

    local function weaponKey(weapon)
        -- Weapon objects expose a runtime ID through the handle's id_ field.
        local ok, value = pcall(function() return weapon.id_ end)
        if ok and tonumber(value) then return tonumber(value) end
        return weapon
    end

    local function point(obj)
        local ok, value = pcall(function() return obj:getPoint() end)
        if ok then return value end
    end

    local function weaponIsShell(weapon)
        local ok, desc = pcall(function() return weapon:getDesc() end)
        return ok and type(desc) == "table" and Weapon and Weapon.Category
            and desc.category == Weapon.Category.SHELL
    end

    local function objectClass(obj)
        local ok, desc = pcall(function() return obj:getDesc() end)
        if not ok or type(desc) ~= "table" then return nil end
        local a = desc.attributes or {}
        if a.Air or a.Planes or a.Helicopters then return "aircraft" end
        if a.Ships then return "ship" end
        if a.Infantry then return "infantry" end
        if a.AAA then return "AAA" end
        if a.SAM or a["SAM elements"] then return "SAM" end
        if a["Armored vehicles"] or a.Tanks or a.IFV or a.APC then return "armor" end
        if a["Ground Units"] then return "ground" end
        local okCategory, category = pcall(function() return obj:getCategory() end)
        if okCategory and Object and Object.Category and category == Object.Category.UNIT then
            local unitCategory = Unit.Category
            if desc.category == unitCategory.AIRPLANE or desc.category == unitCategory.HELICOPTER then
                return "aircraft"
            end
            if desc.category == unitCategory.SHIP then return "ship" end
            if desc.category == unitCategory.GROUND_UNIT then return "ground" end
        end
    end

    local function inBubble(p, player)
        if not p or not player then return false end
        local dx, dz = p.x - player.x, p.z - player.z
        return dx * dx + dz * dz <= bubbleRadiusSquared
    end

    local function weaponName(event)
        local name = event.weapon_name
        if type(name) ~= "string" then
            local ok, value = pcall(function() return event.weapon:getTypeName() end)
            if ok then name = value end
        end
        if type(name) == "string" then
            -- Encode bytes to keep DCS names independent of wire delimiters.
            return (name:sub(1, 128):gsub(".", function(c)
                return string.format("%02x", string.byte(c))
            end))
        end
    end

    local function enqueue(kind, record, t)
        records[#records + 1] = kind .. ":" .. record.seq .. ":" .. tostring(t)
    end

    local function finish(record, t)
        if record and not record.ended then
            record.ended = t
            if record.seq then enqueue("E", record, t) end
        end
    end

    local function start(event, kind, initiator)
        local target = event.target
        if not target and event.weapon and kind == "S_EVENT_SHOT" then
            local ok, value = pcall(function() return event.weapon:getTarget() end)
            if ok then target = value end
        end
        local t = event.time
        if kind == "S_EVENT_SHOOTING_START" then
            local previous = bursts[initiator]
            if previous then
                finish(previous, t)
                recentBursts[#recentBursts + 1] = previous
                bursts[initiator] = nil
            end
        end
        local pos, targetPos = point(event.initiator), point(target)
        local ok, player = pcall(world.getPlayer)
        local playerPos = ok and point(player)
        local targetId = id(target)
        local record = {target = targetId, initiator = initiator, started = t}
        if kind == "S_EVENT_SHOOTING_START" then
            -- Excluded bursts can still make a later hit ambiguous.
            bursts[initiator] = record
        end
        if not inBubble(pos, playerPos) and not inBubble(targetPos, playerPos) then return end
        sequence = sequence + 1
        record.seq = sequence
        local parts = {
            "S", sequence, t, initiator, objectClass(event.initiator) or "",
            pos and pos.x or "", pos and pos.z or "", targetId or "",
            objectClass(target) or "", targetPos and targetPos.x or "",
            targetPos and targetPos.z or "", weaponName(event) or "",
        }
        records[#records + 1] = table.concat(parts, ":")
        if kind == "S_EVENT_SHOT" then
            -- Without a handle the launch has no observable end.
            local weaponId = weaponKey(event.weapon)
            if weaponId then
                finish(shots[weaponId], t)
                record.weapon = event.weapon
                shots[weaponId] = record
            end
        end
    end

    local function trackFiring(event, kind)
        local initiator = id(event.initiator)
        if kind == "S_EVENT_HIT" then
            local weaponId = weaponKey(event.weapon)
            local targetId = id(event.target)
            local record = weaponId and shots[weaponId]
            if record and initiator and record.initiator ~= initiator then return end
            if not record and initiator and (not event.weapon or weaponIsShell(event.weapon)) then
                local function compatible(burst)
                    return burst and burst.initiator == initiator
                        and event.time >= burst.started
                        and (not burst.target or burst.target == targetId)
                        and (not burst.ended or event.time <= burst.ended + outcomeGrace)
                end
                local burst = bursts[initiator]
                if compatible(burst) then record = burst end
                for _, recent in ipairs(recentBursts) do
                    if compatible(recent) then
                        if record then return end -- Ambiguous burst attribution.
                        record = recent
                    end
                end
            end
            if record and record.seq and not record.hit then
                record.hit = true
                enqueue("H", record, event.time)
            end
        elseif initiator then
            if kind == "S_EVENT_SHOT" or kind == "S_EVENT_SHOOTING_START" then
                start(event, kind, initiator)
            else
                finish(bursts[initiator], event.time)
            end
        end
    end

    PB_DRAIN_FIRING_RECORDS = function(now)
        for weaponId, record in pairs(shots) do
            if not record.ended then
                local ok, exists = pcall(function() return record.weapon:isExist() end)
                if not ok or not exists then
                    finish(record, now)
                    record.weapon = nil
                end
            end
            if record.ended and now > record.ended + outcomeGrace then
                shots[weaponId] = nil
            end
        end
        for initiator, record in pairs(bursts) do
            if record.ended and now > record.ended + outcomeGrace then
                bursts[initiator] = nil
            end
        end
        local recent = {}
        for _, record in ipairs(recentBursts) do
            if now <= record.ended + outcomeGrace then
                recent[#recent + 1] = record
            end
        end
        recentBursts = recent
        local payload = table.concat(records, ";")
        records = {}
        return payload
    end

    local handler = {}
    function handler:onEvent(event)
        if event == nil or event.id == nil then return end
        local kind = eventNames[event.id]
        if type(event.time) ~= "number" then return end
        if kind == "S_EVENT_HIT" then
            trackFiring(event, kind)
            return
        end
        if kind == nil or not ALLOWED_KINDS[kind] then return end
        trackFiring(event, kind)
        local initName = safeName(event.initiator)
        if initName == nil then return end

        if kind == "S_EVENT_SHOOTING_START" then
            PB_ACTIVE_FIRING_UNITS[initName] = true
        elseif kind == "S_EVENT_SHOOTING_END"
            or kind == "S_EVENT_DEAD"
            or kind == "S_EVENT_CRASH" then
            PB_ACTIVE_FIRING_UNITS[initName] = nil
        end

        local ownship01 = "0"
        if kind == "S_EVENT_SHOOTING_START" and targetsOwnship(event.target) then
            ownship01 = "1"
        end
        local xStr, zStr = "nil", "nil"
        if kind == "S_EVENT_SHOT" then
            local x, z = initiatorPosition(event.initiator)
            if x ~= nil and z ~= nil then
                xStr, zStr = tostring(x), tostring(z)
            end
        end

        PB_FIRING_EVENT_QUEUE[#PB_FIRING_EVENT_QUEUE + 1] = kind
            .. ":" .. tostring(event.time)
            .. ":" .. initName
            .. ":" .. ownship01
            .. ":" .. xStr
            .. ":" .. zStr

        -- Guard each weapon field independently to preserve partial observations.
        if kind == "S_EVENT_SHOT" and isPlayerShot(event.initiator) then
            PB_OWN_WEAPON_SEQ = PB_OWN_WEAPON_SEQ + 1
            local seq = PB_OWN_WEAPON_SEQ
            local weapon = event.weapon
            local existsOk, exists = pcall(function()
                return weapon ~= nil and weapon:isExist()
            end)
            exists = existsOk and exists == true
            local typeOk, typeName = pcall(function() return weapon:getTypeName() end)
            if not typeOk then typeName = nil end
            local category, guidance = nil, nil
            local descOk, desc = pcall(function() return weapon:getDesc() end)
            if descOk and type(desc) == "table" then
                category = desc.category
                guidance = desc.guidance
            end
            if exists then
                -- Match the collector ledger cap by evicting the oldest launch.
                local count = 0
                local oldestSeq, oldestAt = nil, nil
                for s, w in pairs(PB_OWN_WEAPONS) do
                    count = count + 1
                    if oldestAt == nil or w.at < oldestAt then
                        oldestSeq, oldestAt = s, w.at
                    end
                end
                if count >= 8 and oldestSeq ~= nil then
                    PB_OWN_WEAPONS[oldestSeq] = nil
                end
                PB_OWN_WEAPONS[seq] = { weapon = weapon, at = event.time }
            end
            local categoryStr = category ~= nil and tostring(category) or "nil"
            local guidanceStr = guidance ~= nil and tostring(guidance) or "nil"
            local existsStr = exists and "1" or "0"
            PB_OWN_WEAPON_QUEUE[#PB_OWN_WEAPON_QUEUE + 1] = "OWN_SHOT"
                .. ":" .. tostring(event.time)
                .. ":" .. tostring(seq)
                .. ":" .. sanitizeTypeName(typeName)
                .. ":" .. categoryStr
                .. ":" .. guidanceStr
                .. ":" .. existsStr
        end
    end
    world.addEventHandler(handler)
    PB_FIRING_HANDLER_REGISTERED = true
    return "registered"
end
return "already-registered"
]]

-- Sample the mission clock independently of the event drain.
local EVENT_POLL_CODE = [[
local queue = PB_FIRING_EVENT_QUEUE or {}
local out = {}
for i = 1, #queue do out[i] = queue[i] end
PB_FIRING_EVENT_QUEUE = {}
-- A weapon handle can raise after it disappears.
local ownOut = {}
local ownQueue = PB_OWN_WEAPON_QUEUE or {}
for i = 1, #ownQueue do ownOut[#ownOut + 1] = ownQueue[i] end
PB_OWN_WEAPON_QUEUE = {}
local stillTracked = {}
for seq, entry in pairs(PB_OWN_WEAPONS or {}) do
    local okExist, stillExists = pcall(function() return entry.weapon:isExist() end)
    if okExist and stillExists == true then
        stillTracked[seq] = entry
    else
        ownOut[#ownOut + 1] = "OWN_GONE:" .. tostring(timer.getTime()) .. ":" .. tostring(seq)
    end
end
PB_OWN_WEAPONS = stillTracked
local now = timer.getTime()
local payload = tostring(#out) .. "|" .. tostring(now) .. "|"
    .. table.concat(out, ";") .. "|" .. table.concat(ownOut, ";")
local absOk, absTime = pcall(timer.getAbsTime)
local dateOk, date = pcall(function() return env.mission.date end)
local clockStr = "unavailable"
if absOk and dateOk and type(date) == "table"
    and date.Year ~= nil and date.Month ~= nil and date.Day ~= nil then
    clockStr = tostring(absTime) .. "|" .. tostring(date.Year)
        .. "|" .. tostring(date.Month) .. "|" .. tostring(date.Day)
end
local firingRecords = PB_DRAIN_FIRING_RECORDS and PB_DRAIN_FIRING_RECORDS(now) or ""
return payload .. "\1" .. clockStr .. "\1" .. firingRecords
]]

local petrobrainFiringEvents = {}

local simulationRunning = false
local nextPollAt = 0
local registered = false
local sendSocket = nil
local missionSequence = 0
local mission = ""

local function logi(message)
    log.write("PetrobrainFiringEvents", log.INFO, message)
end

local function dostring(state, code)
    local callOk, result, success = pcall(net.dostring_in, state, code)
    if not callOk then
        return false, "raised: " .. tostring(result)
    end
    return success ~= false, result
end

local function tryRegister()
    local ok, result = dostring("scripting", EVENT_REGISTER_CODE)
    logi("register: ok=" .. tostring(ok) .. " result=" .. tostring(result))
    if ok and type(result) == "string" then
        registered = true
    end
end

local function sendEnvelope(envelope)
    if sendSocket == nil then
        sendSocket = socket.udp()
    end
    local encoded = JSON:encode(envelope)
    local ok, err = sendSocket:sendto(encoded, FIRING_SEND_HOST, FIRING_SEND_PORT)
    if not ok then
        logi("send failed: " .. tostring(err))
    end
end

local function pollAndSend()
    local startClock = os.clock()
    local ok, result = dostring("scripting", EVENT_POLL_CODE)
    local bridgeCallMs = (os.clock() - startClock) * 1000.0
    if not ok or type(result) ~= "string" then
        logi("event poll failed: ok=" .. tostring(ok) .. " result=" .. tostring(result))
        return
    end
    local firingPayload, clockPayload, records = result:match("^([^\1]*)\1([^\1]*)\1(.*)$")
    if firingPayload == nil then return end
    local modelTime = tonumber(firingPayload:match("^%d+|([^|]+)|"))
    if modelTime == nil then return end

    -- Bound each UDP datagram without truncating records from busy polls.
    local chunk, bytes = {}, 0
    for record in records:gmatch("[^;]+") do
        if bytes + #record > 8000 then
            sendEnvelope({ firing_records = table.concat(chunk, ";"), model_time_s = modelTime, mission = mission })
            chunk, bytes = {}, 0
        end
        chunk[#chunk + 1] = record
        bytes = bytes + #record + 1
    end
    sendEnvelope({
        firing_records = table.concat(chunk, ";"),
        model_time_s = modelTime,
        mission = mission,
        poll_complete = true,
    })
    sendEnvelope({ payload = firingPayload, bridge_call_ms = bridgeCallMs, mission_clock = clockPayload })
end

function petrobrainFiringEvents.onSimulationStart()
    logi("onSimulationStart")
    missionSequence = missionSequence + 1
    mission = tostring(os.time()) .. ":" .. tostring(DCS.getRealTime()) .. ":" .. missionSequence
    simulationRunning = true
    registered = false
    nextPollAt = 0
end

function petrobrainFiringEvents.onSimulationFrame()
    if not simulationRunning then
        return
    end
    local now = DCS.getRealTime()
    if now < nextPollAt then
        return
    end
    nextPollAt = now + POLL_INTERVAL_S
    if not registered then
        local ok, err = pcall(tryRegister)
        if not ok then
            logi("register raised: " .. tostring(err))
        end
    end
    local ok, err = pcall(pollAndSend)
    if not ok then
        logi("poll failed: " .. tostring(err))
    end
end

function petrobrainFiringEvents.onSimulationStop()
    logi("onSimulationStop")
    simulationRunning = false
    registered = false
end

DCS.setUserCallbacks(petrobrainFiringEvents)

logi("loaded")
