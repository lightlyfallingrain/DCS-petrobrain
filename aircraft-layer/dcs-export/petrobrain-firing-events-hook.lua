--[[
Deploy to Saved Games/DCS/Scripts/Hooks. The mission bridge requires the
autoexec.cfg opt-in documented in aircraft-layer/WORKFLOW.md.

The handler captures event-time observations. The collector owns emitter
retention. PB_ACTIVE_FIRING_UNITS is updated immediately so the LOS hook
can prioritize firing units under its sightline cap.

See schema.firing.FiringEventBatch for the UDP payload contract.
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
    -- Our own in-flight weapon objects, kept across polls in this same
    -- scripting state (file header's own "one set of globals across calls"
    -- note). `PB_OWN_WEAPON_SEQ` is a monotonically increasing counter,
    -- never a DCS object id -- the wire-local key
    -- `OwnWeaponLedger`/`OwnWeaponTracker` (collector and body-layer sides)
    -- key every own-weapon entry by.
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
    local handler = {}
    function handler:onEvent(event)
        if event == nil or event.id == nil then return end
        local kind = eventNames[event.id]
        if kind == nil or not ALLOWED_KINDS[kind] then return end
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
local payload = tostring(#out) .. "|" .. tostring(timer.getTime()) .. "|"
    .. table.concat(out, ";") .. "|" .. table.concat(ownOut, ";")
local absOk, absTime = pcall(timer.getAbsTime)
local dateOk, date = pcall(function() return env.mission.date end)
local clockStr = "unavailable"
if absOk and dateOk and type(date) == "table"
    and date.Year ~= nil and date.Month ~= nil and date.Day ~= nil then
    clockStr = tostring(absTime) .. "|" .. tostring(date.Year)
        .. "|" .. tostring(date.Month) .. "|" .. tostring(date.Day)
end
return payload .. "\1" .. clockStr
]]

local petrobrainFiringEvents = {}

local simulationRunning = false
local nextPollAt = 0
local registered = false
local sendSocket = nil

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

local function sendPayload(payload, bridgeCallMs, missionClock)
    if sendSocket == nil then
        sendSocket = socket.udp()
    end
    local envelope = { payload = payload, bridge_call_ms = bridgeCallMs }
    if missionClock ~= nil and missionClock ~= "" then
        envelope.mission_clock = missionClock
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
    -- Older payloads may omit the separate mission clock.
    local firingPayload, clockPayload = result:match("^(.*)\1(.*)$")
    if firingPayload == nil then
        firingPayload = result
        clockPayload = ""
    end
    local count = firingPayload:match("^(%d+)|") or "?"
    if count ~= "0" and count ~= "?" then
        logi("firing events poll: n=" .. count .. " bridge_call_ms=" .. string.format("%.2f", bridgeCallMs))
    end
    sendPayload(firingPayload, bridgeCallMs, clockPayload)
end

function petrobrainFiringEvents.onSimulationStart()
    logi("onSimulationStart")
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
