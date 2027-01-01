--[[
Aircraft Layer -- mission-scripting unit-velocity Hook script.

Deploy: copy this file to `Saved Games\DCS\Scripts\Hooks\` on the Windows
box, alongside the other Petrobrain Hook scripts. This is the canonical,
version-controlled copy; the deployed copy is not tracked by this repo,
same discipline as every other Hook-state script.

**An independent Hook script**: it calls the bridge directly every poll
(no persistent mission-scripting-side queue), with its own lifecycle and
rate.

**REQUIRES the `autoexec.cfg` opt-in** -- `net.dostring_in` is gated off
without it (see `aircraft-layer/WORKFLOW.md`). Without the opt-in,
`dostring_in` silently returns `("Invalid state name", false)` every poll
and this script is a no-op -- watch `dcs.log` for `PetrobrainMissionTelemetry`
lines to confirm.

Uses `"scripting"` as the bridge target state: `"mission"`'s `a_do_script`
never actually executes.

**`VELOCITY_CODE` below is a fixed string literal, baked in at authoring
time -- never built from network input, mission data, or any other runtime
value.**

**Sim time is stamped INSIDE the scripting state, via `timer.getTime()` --
never in the Hook via `DCS.getRealTime()`.** `DCS.getRealTime()` is
wall-clock-driven and would make a replayed sortie diverge.
`timer.getTime()` is real, confirmed-available mission-scripting API,
reachable because this snippet runs *inside* that state via `dostring_in`,
not in the Hook.

**Wire format (this script -> collector), UDP, one JSON object per
poll** (matches `aircraft-layer/src/schema/unit_velocity.py`):
    {"payload": "<unit_count>|<dcs_model_time_s>|<entries>", "bridge_call_ms": <float>}
`entries` is `"<unit_name>:<vx>:<vy>:<vz>:<life>:<life0>;..."`,
semicolon-separated -- `dostring_in` can only return one simple scalar
across the Hook/mission-scripting boundary, so `VELOCITY_CODE` packs the
whole poll into one length-framed string. The Hook splits out the optional
`wingman_status` companion for the current AI flight and wraps both strings
in JSON.

**`life`/`life0` (the transport half of the burning emitter) are the two
trailing fields, added to this same loop rather than a new feed**: the
`getVelocity()` loop already runs in-state over every live unit and static
once a second, joined body-side by `unit_name` -- `getLife()`/`getLife0()`
are one more `pcall` per object on the same object reference, not a second
loop or a second bridge round-trip. Either field is the literal string
`"nil"` when the underlying call fails or returns a non-number (same
tri-state discipline `WorldObjectCandidate.heading_true_deg`/`velocity` use
on the body-layer side) -- `schema.unit_velocity.UnitVelocitySample.life`/
`life0` are `None` in that case, never a guessed `0.0`.

`bridge_call_ms` is this Hook's own `os.clock()`-measured wall-time cost of
the `dostring_in` call -- the in-state `O(N)` `getVelocity()` loop's
per-call cost cannot be measured off the Windows box, so any sortie answers
it, logged to `dcs.log` alongside `unit_count` and forwarded to the
collector so it lands in `UnitVelocitySnapshot` too.

Reuses DCS's own shipped JSON encoder (`Scripts\JSON.lua`) and LuaSocket's
`package.path`/`cpath` extension, mirroring every other Hook script in this
project.
--]]

log.write("PetrobrainMissionTelemetry", log.INFO, "Loading - Petrobrain mission telemetry")

package.path = package.path
    .. ";.\\LuaSocket\\?.lua;"
    .. ".\\Scripts\\?.lua;"
    .. ".\\Scripts\\UI\\?.lua;"
package.cpath = package.cpath .. ";.\\LuaSocket\\?.dll;"

local socket = require("socket")
local DCS = require("DCS")

local JSON = loadfile("Scripts\\JSON.lua")()

--: Loopback UDP port `collector.unit_velocity_receiver.DEFAULT_PORT`
--: listens on -- must match exactly. A fifth, distinct loopback port from
--: Export.lua's listener (7790), the overlay Hook's listener (7792),
--: Export.lua's inbound command listener (7793), and the F10 commands
--: Hook's sender (7794).
local UNIT_VELOCITY_PORT = 7795
local UNIT_VELOCITY_HOST = "127.0.0.1"

--: 1 Hz, the same poll rate as the other mission-scripting Hooks.
local POLL_INTERVAL_S = 1.0

--: Enumerates every unit (via `coalition.getGroups`) and static object (via
--: `coalition.getStaticObjects`) across all three coalition sides, reading
--: `Unit:getVelocity()` for each live unit -- statics carry no velocity API
--: and are DCS-immobile by definition, so they're emitted at a fixed zero
--: vector rather than skipped (this also means a static's
--: `apparent_motion` reads `False`, not `None`, on the body-layer side,
--: rather than leaving every static permanently "unknown").
--: `timer.getTime()` is read once and stamped into the returned string --
--: see file header on why this must not be `DCS.getRealTime()`. Joins on
--: `Unit:getName()`, which returns the exact same string `Export.lua`'s
--: `unit_name` field carries (`LoGetWorldObjects`'s own `UnitName`).
--:
--: `lifeFields` reads `getLife()`/`getLife0()` off the same `unit`/`obj`
--: reference the velocity read already has in hand -- one more guarded
--: `pcall` per object, not a second enumeration. Both live units and
--: static objects expose `getLife()`/`getLife0()` (both are DCS `Object`s),
--: confirmed per-unit over this same bridge by the closed probe
--: (`docs/acceptance/2026-09-24-damage-and-firing-probes.md`, flown
--: 2026-09-25). Returns the literal string `"nil"` for either field on any
--: failure (no such call, non-number result) -- never a guessed `0`, so the
--: body-layer parser's `None` means exactly "this poll could not read it".
--: **Defined inside `VELOCITY_CODE` itself, not as a Hook-local function**
--: -- `VELOCITY_CODE` is a string executed via `net.dostring_in("scripting",
--: ...)` in the separate mission-scripting Lua state, which cannot see any
--: function defined in this Hook's own state.
local VELOCITY_CODE = [[
local function lifeFields(obj)
    local lifeOk, life = pcall(function() return obj:getLife() end)
    local life0Ok, life0 = pcall(function() return obj:getLife0() end)
    local lifeStr = (lifeOk and type(life) == "number") and tostring(life) or "nil"
    local life0Str = (life0Ok and type(life0) == "number") and tostring(life0) or "nil"
    return lifeStr .. ":" .. life0Str
end
local function hex(text)
    return (text:gsub(".", function(c) return string.format("%02x", c:byte()) end))
end
local function fuelMass(unit)
    local fraction = unit:getFuel()
    local capacity = unit:getDesc().fuelMassMax
    if type(fraction) ~= "number" or fraction < 0 or type(capacity) ~= "number" or capacity <= 0 then
        return nil
    end
    local fuel = fraction * capacity
    if fuel >= 0 and fuel < math.huge then return fuel end
end
local function ammunition(unit)
    local ammo = unit:getAmmo()
    if type(ammo) ~= "table" then return nil end
    local fields, grouped = {}, {}
    local category = Weapon and Weapon.Category or {}
    for _, entry in pairs(ammo) do
        local count = entry.count
        if type(count) ~= "number" or count < 0 or count > 1000000 or count % 1 ~= 0 then return nil end
        if count > 0 then
            local desc = entry.desc or {}
            local name = desc.displayName
            if type(name) ~= "string" or name == "" then name = desc.typeName end
            if type(name) ~= "string" or #name == 0 or #name > 128
                or name:find("%c") or #fields >= 64 then return nil end
            local amount = ":" .. tostring(count)
            fields[#fields + 1] = hex(name) .. amount
            if category.ROCKET ~= nil and desc.category == category.ROCKET then
                name = "rockets"
            elseif category.BOMB ~= nil and desc.category == category.BOMB then
                name = "bombs"
            end
            grouped[#grouped + 1] = hex(name) .. amount
        end
    end
    return table.concat(fields, ","), table.concat(grouped, ",")
end
local function finite(value)
    return type(value) == "number" and value > -math.huge and value < math.huge
end
local function attitude(unit)
    local pos = unit:getPosition()
    local x, y, z = pos.x, pos.y, pos.z
    if not (finite(x.x) and finite(x.y) and finite(x.z)
        and finite(y.y) and finite(z.y)) then return nil end
    local horizontal = math.sqrt(x.x * x.x + x.z * x.z)
    if not finite(horizontal) or horizontal <= 1e-9
        or (y.y == 0 and z.y == 0) then return nil end
    return math.atan2(x.y, horizontal), math.atan2(-z.y, y.y)
end
local function wingmanStatus()
    local flight = _G.PetrobrainFlight
    if flight == nil or flight.sequence == nil then return "" end
    local records = { tostring(flight.sequence) }
    local grouped = { records[1] }
    local attitudes = { records[1] }
    for number, name in pairs(flight.units) do
        if number <= 16 and #name <= 256 then
            local unit = Unit.getByName(name)
            local eligible, isAI = pcall(function()
                return unit and unit:isExist() and unit:getPlayerName() == nil
            end)
            if eligible and isAI then
                local fuelOk, fuel = pcall(fuelMass, unit)
                local ammoOk, ammo, groups = pcall(ammunition, unit)
                local nameHex = hex(name)
                records[#records + 1] = nameHex .. "|"
                    .. tostring(fuelOk and fuel or "-") .. "|"
                    .. (ammoOk and ammo or "-")
                local attitudeOk, pitch, bank = pcall(attitude, unit)
                if attitudeOk and pitch then
                    attitudes[#attitudes + 1] = nameHex .. "|"
                        .. string.format("%.17g|%.17g", pitch, bank)
                end
                -- Reuse the status row framing with an unused fuel column.
                grouped[#grouped + 1] = nameHex .. "|-|" .. (ammoOk and groups or "-")
            end
        end
    end
    return table.concat(records, "\n") .. ";" .. table.concat(grouped, "\n")
        .. ";" .. (#attitudes > 1 and table.concat(attitudes, "\n") or "")
end
local parts, ids = {}, {}
local idBytes = 0
local function collectId(obj, name)
    if idBytes > 32768 then return end
    local ok, id = pcall(function() return obj:getID() end)
    if ok and type(id) == "number" and id > 0 and id < 2 ^ 53 and id % 1 == 0 then
        local row = hex(name) .. "|" .. string.format("%.0f", id)
        idBytes = idBytes + #row + 1
        ids[#ids + 1] = row
    end
end
local count = 0
for _, coa in pairs({coalition.side.NEUTRAL, coalition.side.RED, coalition.side.BLUE}) do
    for _, grp in ipairs(coalition.getGroups(coa) or {}) do
        for _, unit in ipairs(grp:getUnits() or {}) do
            if unit and unit:isExist() then
                local ok, v = pcall(function() return unit:getVelocity() end)
                if ok and v ~= nil then
                    local name = unit:getName()
                    collectId(unit, name)
                    count = count + 1
                    parts[#parts + 1] = name .. ":" .. tostring(v.x)
                        .. ":" .. tostring(v.y) .. ":" .. tostring(v.z)
                        .. ":" .. lifeFields(unit)
                else
                    local nameOk, name = pcall(function() return unit:getName() end)
                    if nameOk and type(name) == "string" then collectId(unit, name) end
                end
            end
        end
    end
    for _, obj in ipairs(coalition.getStaticObjects(coa) or {}) do
        if obj and obj:isExist() then
            count = count + 1
            local name = obj:getName()
            collectId(obj, name)
            parts[#parts + 1] = name .. ":0:0:0:" .. lifeFields(obj)
        end
    end
end
-- A length prefix keeps the legacy payload independent of the optional companion.
local velocity = tostring(count) .. "|" .. tostring(timer.getTime()) .. "|" .. table.concat(parts, ";")
local ok, status = pcall(wingmanStatus)
return tostring(#velocity) .. "|" .. velocity .. (ok and status ~= "" and status or ";;")
    .. ";" .. (idBytes <= 32768 and table.concat(ids, "\n") or "")
]]

local petrobrainMissionTelemetry = {}

local simulationRunning = false
local nextPollAt = 0
local sendSocket = nil

local function logi(message)
    log.write("PetrobrainMissionTelemetry", log.INFO, message)
end

-- The Hooks' shared `dostring` wrapper shape.
local function dostring(state, code)
    local callOk, result, success = pcall(net.dostring_in, state, code)
    if not callOk then
        return false, "raised: " .. tostring(result)
    end
    return success ~= false, result
end

local function sendPayload(payload, bridgeCallMs, status)
    if sendSocket == nil then
        sendSocket = socket.udp()
    end
    local data = { payload = payload, bridge_call_ms = bridgeCallMs }
    local split = status:find(";", 1, true)
    local groups = split and status:sub(split + 1) or ""
    if split then status = status:sub(1, split - 1) end
    local attitudeSplit = groups:find(";", 1, true)
    if attitudeSplit then
        local attitudeRows = groups:sub(attitudeSplit + 1)
        local idSplit = attitudeRows:find(";", 1, true)
        if idSplit then
            local idRows = attitudeRows:sub(idSplit + 1)
            if idRows ~= "" and #idRows <= 32768 then data.unit_ids = idRows end
            attitudeRows = attitudeRows:sub(1, idSplit - 1)
        end
        if attitudeRows ~= "" and #attitudeRows <= 8192 then
            data.wingman_attitude = attitudeRows
        end
        groups = groups:sub(1, attitudeSplit - 1)
    end
    if status ~= "" and #status <= 8192 then
        data.wingman_status = status
        if groups ~= "" and #groups <= 8192 then data.wingman_ammo_groups = groups end
    end
    local envelope = JSON:encode(data)
    if #envelope > 65507 and data.unit_ids then
        data.unit_ids = nil
        envelope = JSON:encode(data)
    end
    if #envelope > 65507 and data.wingman_attitude then
        data.wingman_attitude = nil
        envelope = JSON:encode(data)
    end
    if #envelope > 65507 and data.wingman_ammo_groups then
        data.wingman_ammo_groups = nil
        envelope = JSON:encode(data)
    end
    if #envelope > 65507 and data.wingman_status then
        data.wingman_status = nil
        envelope = JSON:encode(data)
    end
    local ok, err = sendSocket:sendto(envelope, UNIT_VELOCITY_HOST, UNIT_VELOCITY_PORT)
    if not ok then
        logi("send failed: " .. tostring(err))
    end
end

local function pollAndSend()
    local startClock = os.clock()
    local ok, result = dostring("scripting", VELOCITY_CODE)
    local bridgeCallMs = (os.clock() - startClock) * 1000.0
    if not ok or type(result) ~= "string" then
        logi("velocity poll failed: ok=" .. tostring(ok) .. " result=" .. tostring(result))
        return
    end
    local length, first = result:match("^(%d+)|()")
    local last = length and first + tonumber(length) - 1
    if not last or last > #result then
        logi("velocity poll returned invalid frame")
        return
    end
    local payload = result:sub(first, last)
    -- Self-measurement: log unit_count (the payload's own first field, per
    -- the module docstring) and bridge_call_ms to dcs.log on every poll,
    -- not only on failure, so any sortie flown answers the per-call cost
    -- question.
    local unitCountStr = payload:match("^(%d+)|") or "?"
    logi(
        "velocity poll: unit_count=" .. unitCountStr
            .. " bridge_call_ms=" .. string.format("%.2f", bridgeCallMs)
    )
    sendPayload(payload, bridgeCallMs, result:sub(last + 1))
end

function petrobrainMissionTelemetry.onSimulationStart()
    logi("onSimulationStart")
    simulationRunning = true
    nextPollAt = 0
end

function petrobrainMissionTelemetry.onSimulationFrame()
    if not simulationRunning then
        return
    end
    local now = DCS.getRealTime()
    if now < nextPollAt then
        return
    end
    nextPollAt = now + POLL_INTERVAL_S
    local ok, err = pcall(pollAndSend)
    if not ok then
        logi("poll failed: " .. tostring(err))
    end
end

function petrobrainMissionTelemetry.onSimulationStop()
    logi("onSimulationStop")
    simulationRunning = false
end

DCS.setUserCallbacks(petrobrainMissionTelemetry)

logi("loaded")
