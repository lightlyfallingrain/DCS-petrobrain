--[[
PROBE: does DCS's voice chat module tell a Hook when the player holds the two VOIP keys
("Radio trigger - ICS/RADIO (VOIP)", "SA342 Intercom1 PTT / Main PTT (VOIP)") in single player?

Petrobrain is a single-player DCS World video game add-on; nothing here controls real hardware.
Probe, not pipeline code. Reads only; the two wrapped functions are restored on stop.

OUTCOMES   yes: intercom and radio values change on press and back on release, separately
           no: nothing changes while a key is held
           not settled: only one of the keys, or only the press, shows
STAGES     see STAGES below; each is announced on screen
NEEDS      net.allow_dostring_in = { "scripting" } in Saved Games\DCS\Config\autoexec.cfg; both keys bound
DEPLOY     copy to Saved Games\DCS\Scripts\Hooks\, restart DCS; delete afterwards
LOG        Saved Games\DCS\Logs\petrobrain-probe-voip-keys.log
]]

local DCS = require("DCS")

local TOPIC = "voip-keys"
local LOG_PATH = lfs.writedir() .. "Logs\\petrobrain-probe-" .. TOPIC .. ".log"
local TICK_S = 0.05

-- Runs in the mission scripting state. Returns "OK|<value>" or "ERROR|<reason>".
local function bridged(body)
    return [[
local ok, value = pcall(function()
]] .. body .. [[

end)
return (ok and "OK|" or "ERROR|") .. tostring(value)
]]
end

-- key: which value the stage waits for (two presses and releases); seconds: length or timeout.
local STAGES = {
    { name = "IDLE", text = "touch nothing for 8 s", seconds = 8 },
    { name = "ICS", key = "intercom", text = "hold the INTERCOM (VOIP) key 2 s, let go 2 s, do it twice", seconds = 30 },
    { name = "RADIO", key = "radio", text = "hold the RADIO (VOIP) key 2 s, let go 2 s, do it twice", seconds = 30 },
}
local probe = {}
local running = false
local logFile, index, stageAt, nextTickAt
local vc, ui, wrapped, last, idle, changes

local function logLine(text)
    if logFile then
        logFile:write(text .. "\n")
        logFile:flush()
    end
    log.write("PetrobrainProbe", log.INFO, TOPIC .. ": " .. text)
end

local function bridge(code)
    local called, result, success = pcall(net.dostring_in, "scripting", code)
    if not called or success == false then
        return "ERROR|" .. tostring(result)
    end
    return tostring(result)
end

local function show(text, seconds)
    logLine("MESSAGE " .. text)
    local result = bridge(string.format('trigger.action.outText(%q, %d, true) return "OK|"', "PROBE: " .. text, seconds or 20))
    if result:sub(1, 3) ~= "OK|" then
        logLine("on-screen text failed: " .. result)
    end
end

local function finish(text)
    running = false
    show(text, 60)
end

local function enter(newIndex, now, result)
    result = result and (result .. ". ") or ""
    index, stageAt = newIndex, now
    changes = 0
    local stage = STAGES[index]
    if stage == nil then
        finish(result .. "finished, you can quit")
        return
    end
    logLine(string.format("STAGE t=%.1f %s", now, stage.name))
    show(string.format("%s%d/%d: %s", result, index, #STAGES, stage.text), stage.seconds)
end

local function names(tbl)
    local out = {}
    if type(tbl) == "table" then
        for k, v in pairs(tbl) do
            out[#out + 1] = tostring(k) .. ":" .. (type(v) == "number" and tostring(v) or type(v))
        end
    end
    table.sort(out)
    return table.concat(out, " ")
end

local function connect()
    local ok, m = pcall(require, "VoiceChat")
    vc = ok and type(m) == "table" and m or nil
    logLine("VoiceChat " .. (vc and names(vc) or "missing: " .. tostring(m)))
    logLine("RadioHandlers " .. names(vc and vc.RadioHandlers))
    logLine("Singletons " .. names(vc and vc.RadioHandlersSingletons))
    ok, m = pcall(require, "mul_voicechat")
    ui = ok and type(m) == "table" and m or nil
    logLine("mul_voicechat " .. (ui and "found" or "missing: " .. tostring(m)))
    wrapped = {}
    for _, name in ipairs({ "updateRadio", "PushToTalkHighlight" }) do
        local original = ui and ui[name]
        if type(original) == "function" then
            wrapped[name] = original
            ui[name] = function(...)
                local a, b = ...
                logLine(string.format("EVENT t=%.2f %s %s %s", DCS.getModelTime(), name, tostring(a), tostring(b)))
                return original(...)
            end
        end
    end
end

local function disconnect()
    for name, original in pairs(wrapped or {}) do
        ui[name] = original
    end
    wrapped = {}
end

local function call(name, ...)
    if vc == nil or type(vc[name]) ~= "function" then
        return "no " .. name
    end
    local ok, value = pcall(vc[name], ...)
    return ok and value or "error " .. tostring(value)
end

-- "intercom" is one value; "radio" joins every radio's transmit value.
local function read()
    local parts = {}
    local radios = call("getRadioList")
    local handler = vc and vc.RadioHandlers and vc.RadioHandlers.IS_TRANSMITTING
    if type(radios) == "table" and handler ~= nil then
        local numbers = {}
        for key, radio in pairs(radios) do
            local n = type(radio) == "table" and radio.number or key
            if type(n) == "number" then
                numbers[#numbers + 1] = n
            end
        end
        table.sort(numbers)
        for _, n in ipairs(numbers) do
            parts[#parts + 1] = n .. "=" .. tostring(call("getRadioIndication", 0, n, handler))
        end
    else
        parts[1] = "list " .. tostring(radios)
    end
    return { intercom = tostring(call("getIntercomIndication")), radio = table.concat(parts, " ") }
end

local function tick(now)
    if index == nil then
        local unit = DCS.getPlayerUnit()
        if unit ~= nil and unit ~= "" then
            local known, kind = pcall(function() return DCS.getUnitProperty(unit, DCS.UNIT_TYPE) end)
            logLine("AIRCRAFT " .. tostring(known and kind or "unknown"))
            connect()
            local radios = call("getRadioList")
            logLine("RADIOS " .. type(radios))
            if type(radios) == "table" then
                for k, radio in pairs(radios) do
                    logLine("RADIO " .. tostring(k) .. " " .. names(radio))
                end
            end
            enter(1, now)
        end
        return
    end
    local value = read()
    for _, what in ipairs({ "intercom", "radio" }) do
        if last == nil or value[what] ~= last[what] then
            logLine(string.format("CHANGE t=%.2f %s %s", now, what, value[what]))
            if last ~= nil and STAGES[index].key ~= nil then
                show(string.format("DCS reports %s %s (%s)", what,
                    value[what] == idle[what] and "RELEASED" or "PRESSED", value[what]), 10)
                if what == STAGES[index].key then
                    changes = changes + 1
                end
            end
        end
    end
    last = value
    if STAGES[index].key == nil then
        idle = value
    end
    local stage = STAGES[index]
    if (stage.key ~= nil and changes >= 4) or now - stageAt >= stage.seconds then
        logLine(string.format("RESULT %s changes=%d", stage.name, changes))
        local result = nil
        if stage.key ~= nil then
            result = string.format("%s: %s", stage.name, changes >= 4 and "seen, press and release"
                or changes > 0 and "seen only partly" or "nothing seen from DCS")
        end
        enter(index + 1, now, result)
    end
end

function probe.onSimulationStart()
    logFile = io.open(LOG_PATH, "a")
    logLine("=== " .. TOPIC .. " " .. os.date("%Y-%m-%d %H:%M:%S"))
    index, nextTickAt, last, idle = nil, 0, nil, nil
    running = true
end

function probe.onSimulationFrame()
    if not running then
        return
    end
    local now = DCS.getModelTime()
    if now < nextTickAt then
        return
    end
    nextTickAt = now + TICK_S
    local ok, err = pcall(tick, now)
    if not ok then
        logLine("ERROR " .. tostring(err))
        finish("stopped: script error, see log")
    end
end

function probe.onSimulationStop()
    running = false
    pcall(disconnect)
    if logFile then
        logFile:close()
        logFile = nil
    end
end

DCS.setUserCallbacks(probe)
