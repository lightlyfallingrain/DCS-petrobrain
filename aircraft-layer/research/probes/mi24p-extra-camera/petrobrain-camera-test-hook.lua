--[[
Petrobrain camera test: on-screen stages and screenshots. DCS World video game add-on; no real hardware.
Probe, not pipeline code. Installed and removed by camera_test.py. See README.md.
It sends no commands to the aircraft. Needs net.allow_dostring_in = { "scripting" } for the on-screen text.
]]
local DCS = require("DCS")
local PREFIX = "PetrobrainCameraTest"

local STAGES = {
    { name = "WAIT",   seconds = 10, text = "starting" },
    { name = "LOOK",   seconds = 20, text = "do not fire. In front of the sight: a black panel with 4 numbered boxes? Any picture in it?" },
    { name = "MOTION", seconds = 30, text = "do not fire. Turn the helicopter: does any box or picture show the outside view?" },
    { name = "FIRE",   seconds = 30, text = "fire a few gun bursts: does any box or picture appear or change?" },
    { name = "AFTER",  seconds = 20, text = "stop firing: does anything stay, freeze or vanish?" },
    { name = "DONE",   text = "finished, you can quit" },
}

local probe, stageIndex, stageStart, lastTick, shotTaken = {}, nil, 0, 0, false

local function logi(message)
    log.write(PREFIX, log.INFO, message)
end

local function show(text, seconds)
    local code = string.format("trigger.action.outText(%q, %d, true)", "CAMERA TEST: " .. text, seconds)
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
        local ok, err = pcall(DCS.makeScreenShot, "petrobrain-camera-test-" .. stage.name)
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
