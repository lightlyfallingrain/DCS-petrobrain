--[[
Petrobrain extra-view test: on-screen stages and screenshots. DCS World video game add-on; no real hardware.
Probe, not pipeline code. Installed and removed by view_test.py. See README.md.
It sends no commands to the aircraft. Needs net.allow_dostring_in = { "scripting" } for the on-screen text.
]]
local DCS = require("DCS")
local PREFIX = "PetrobrainViewTest"

local STAGES = {
    { name = "WAIT",   seconds = 10, text = "starting" },
    { name = "LOOK",   seconds = 20, text = "look straight ahead and hold. Is the middle view turned left or right?" },
    { name = "HEAD",   seconds = 30, text = "look 45 degrees left and hold. Does the MAIN view turn? Which small views stay still?" },
    { name = "ZOOM",   seconds = 30, text = "look ahead, zoom in and hold. Does the MAIN view zoom? Do the small ones?" },
    { name = "MOVE",   seconds = 20, text = "move your head sideways and hold. Which small views stay still?" },
    { name = "TURN",   seconds = 30, text = "look ahead and turn the helicopter. Do the small views turn with it?" },
    { name = "DONE",   text = "finished, you can quit" },
}

local probe, stageIndex, stageStart, lastTick, shotTaken = {}, nil, 0, 0, false

local function logi(message)
    log.write(PREFIX, log.INFO, message)
end

local function show(text, seconds)
    local code = string.format("trigger.action.outText(%q, %d, true)", "VIEW TEST: " .. text, seconds)
    local ok, result, success = pcall(net.dostring_in, "scripting", code)
    if not ok or success == false then
        logi("on-screen text failed: " .. tostring(result))
    end
end

local function enter(index, now)
    stageIndex, stageStart, shotTaken = index, now, false
    local stage = STAGES[index]
    logi("stage " .. stage.name)
    show(string.format("%d of %d, %s", index, #STAGES, stage.text), stage.seconds or 30)
end

function probe.onSimulationStart()
    stageIndex, lastTick = nil, 0
end

function probe.onSimulationFrame()
    local now = DCS.getModelTime()
    if now - lastTick < 0.5 then
        return
    end
    lastTick = now
    if stageIndex == nil then
        local unit = DCS.getPlayerUnit()
        if unit ~= nil and unit ~= "" then
            enter(1, now)
        end
        return
    end
    local stage = STAGES[stageIndex]
    if stage.seconds == nil then
        return
    end
    local elapsed = now - stageStart
    if not shotTaken and stage.name ~= "WAIT" and elapsed >= stage.seconds / 2 then
        shotTaken = true
        local ok, err = pcall(DCS.makeScreenShot, "petrobrain-view-test-r3-" .. stage.name)
        logi("screenshot " .. stage.name .. (ok and " requested" or " failed: " .. tostring(err)))
    end
    if elapsed >= stage.seconds then
        enter(stageIndex + 1, now)
    end
end

function probe.onSimulationStop()
    stageIndex, lastTick = nil, 0
end

DCS.setUserCallbacks(probe)
logi("hook loaded")
