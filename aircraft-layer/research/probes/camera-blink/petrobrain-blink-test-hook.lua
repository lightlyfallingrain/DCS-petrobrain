--[[
Petrobrain camera blink test. DCS World video game add-on; no real hardware.
Probe, not pipeline code. Installed and removed by blink_test.py. See README.md.
Turns the player's view away for a few frames, takes a screenshot and puts the view back. Sends view commands only.
Needs net.allow_dostring_in = { "scripting" } for the on-screen text.
]]
local DCS = require("DCS")
local PREFIX = "PetrobrainBlinkTest"
local EVENT_AT = 5         -- seconds into a stage
local SETTLE_FRAMES = 60   -- frames measured before and after an event
local NARROW_FOV = 10      -- degrees, LoForceCamera only
local ARRIVED_DEG = 5      -- the view counts as turned, or as back, within this angle
local GIVE_UP_FRAMES = 90
local FREE_CAMERA, COCKPIT = 16, 7 -- LoSetCommand numbers from the game's Export.lua: F11 and F1

-- hold: frames (or seconds) the view stays turned once it has arrived; the screenshot is requested on arrival.
-- force: use LoForceCamera instead of the free camera.
local STAGES = {
    { name = "WAIT",   length = 10, text = "round 2 starting. F1 cockpit view, look ahead, hold your head still" },
    { name = "FREE",   length = 14, seconds = 2, text = "in 5 s an outside view to the left for 2 s. Does it come back? If stuck, press F1" },
    { name = "FREE1",  length = 12, frames = 1, text = "same, 1 frame, in 5 s. How visible?" },
    { name = "FREE2",  length = 12, frames = 2, text = "same, 2 frames, in 5 s. How visible?" },
    { name = "FREE4",  length = 12, frames = 4, text = "same, 4 frames, in 5 s. How visible?" },
    { name = "FREE8",  length = 12, frames = 8, text = "same, 8 frames, in 5 s. How visible?" },
    { name = "FORCE",  length = 14, seconds = 2, force = true, text = "other method, zoomed, for 2 s, in 5 s. If stuck, press F1" },
    { name = "FORCE4", length = 14, frames = 4, force = true, text = "other method, 4 frames, in 5 s. If stuck, press F1" },
    { name = "DONE",   text = "finished, you can quit" },
}

local probe = {}
local stageIndex, stageStart, finished, event, lastReal, history

local function logi(message)
    log.write(PREFIX, log.INFO, message)
end

local function show(text, seconds)
    local code = string.format("trigger.action.outText(%q, %d, true)", "BLINK TEST: " .. text, seconds)
    local ok, result, success = pcall(net.dostring_in, "scripting", code)
    if not ok or success == false then
        logi("on-screen text failed: " .. tostring(result))
    end
end

local function copy(cam)
    local result = {}
    for _, axis in ipairs({ "x", "y", "z", "p" }) do
        result[axis] = { x = cam[axis].x, y = cam[axis].y, z = cam[axis].z }
    end
    return result
end

-- Level view 90 degrees to the left of the current one, 3 m further left, so that the fuselage is out of the way.
local function turned_left(cam)
    local fx, fz = -cam.z.x, -cam.z.z
    local length = math.sqrt(fx * fx + fz * fz)
    if length < 0.1 then
        error("view is tilted too far to turn")
    end
    fx, fz = fx / length, fz / length
    return {
        x = { x = fx, y = 0, z = fz },
        y = { x = 0, y = 1, z = 0 },
        z = { x = -fz, y = 0, z = fx },
        p = { x = cam.p.x + 3 * fx, y = cam.p.y, z = cam.p.z + 3 * fz },
    }
end

local function angle_and_distance(a, b)
    local dot = a.x.x * b.x.x + a.x.y * b.x.y + a.x.z * b.x.z
    local dx, dy, dz = a.p.x - b.p.x, a.p.y - b.p.y, a.p.z - b.p.z
    return math.deg(math.acos(math.max(-1, math.min(1, dot)))), math.sqrt(dx * dx + dy * dy + dz * dz)
end

local function aim()
    if event.stage.force then
        Export.LoForceCamera({ name = "CameraFree", id = 0, pos = event.away, fov = NARROW_FOV, valid_pos = true })
    else
        Export.LoSetCameraPosition(event.away)
    end
end

local function put_back()
    if event.away then
        Export.LoSetCommand(COCKPIT)
    end
end

local function start_event(stage, real)
    event = { stage = stage, start = real, frame = 0, before = history, after = {}, phase = "arriving" }
    event.home = copy(Export.LoGetCameraPosition())
    event.away = turned_left(event.home)
    if not stage.force then
        Export.LoSetCommand(FREE_CAMERA)
    end
    aim()
end

local function highest(values)
    local result = 0
    for _, value in ipairs(values) do
        result = math.max(result, value)
    end
    return result
end

local function run_event(real, frame_ms)
    local stage = event.stage
    event.frame = event.frame + 1
    event.after[#event.after + 1] = frame_ms
    local camera = Export.LoGetCameraPosition()
    if event.phase == "arriving" then
        local angle, distance = angle_and_distance(event.away, camera)
        if angle <= ARRIVED_DEG then
            logi(string.format("%s arrived after %d frames, %.2f m off", stage.name, event.frame, distance))
            event.phase, event.arrived, event.arrived_frame = "holding", real, event.frame
            DCS.makeScreenShot("petrobrain-blink-test-r2-" .. stage.name)
        elseif event.frame >= GIVE_UP_FRAMES then
            logi(string.format("%s never arrived, %.1f deg and %.2f m off", stage.name, angle, distance))
            event.phase, event.returned, event.returned_frame = "returning", real, event.frame
            put_back()
            return
        end
    elseif event.phase == "holding" then
        if (stage.seconds and real - event.arrived >= stage.seconds)
            or (stage.frames and event.frame - event.arrived_frame >= stage.frames) then
            event.phase, event.returned, event.returned_frame = "returning", real, event.frame
            put_back()
            return
        end
    else
        local angle, distance = angle_and_distance(event.home, camera)
        if not event.back and angle <= ARRIVED_DEG then
            event.back = true
            logi(string.format("%s back after %d frames, %.0f ms after the start, %.1f deg and %.2f m off",
                stage.name, event.frame - event.returned_frame, (real - event.start) * 1000, angle, distance))
        end
        if event.frame - event.returned_frame >= SETTLE_FRAMES then
            logi(string.format("%s %s; longest frame before %.0f ms, during and after %.0f ms", stage.name,
                event.back and "done" or string.format("NOT BACK, %.1f deg off", angle),
                highest(event.before), highest(event.after)))
            event = nil
        end
        return
    end
    aim()
end

local function guarded(action, ...)
    local ok, err = pcall(action, ...)
    if not ok then
        logi("failed: " .. tostring(err))
        if event then
            pcall(put_back)
            event = nil
        end
    end
end

local function reset()
    stageIndex, stageStart, finished, event, lastReal, history = nil, 0, false, nil, nil, {}
end
reset()

local function enter(index, now)
    stageIndex, stageStart, finished = index, now, false
    local stage = STAGES[index]
    if stage.force and not Export.LoForceCamera then
        logi("stage " .. stage.name .. " skipped, LoForceCamera not available")
        return enter(index + 1, now)
    end
    logi("stage " .. stage.name)
    show(string.format("%d of %d, %s", index, #STAGES, stage.text), stage.length or 30)
end

function probe.onSimulationStart()
    reset()
    for _, name in ipairs({ "LoGetCameraPosition", "LoSetCameraPosition", "LoSetCommand", "LoForceCamera" }) do
        logi(name .. ": " .. type(Export and Export[name]))
    end
end

function probe.onSimulationFrame()
    if finished == nil then
        return
    end
    local now, real = DCS.getModelTime(), DCS.getRealTime()
    local frame_ms = lastReal and (real - lastReal) * 1000 or 0
    lastReal = real
    if event then
        return guarded(run_event, real, frame_ms)
    end
    history[#history + 1] = frame_ms
    if #history > SETTLE_FRAMES then
        table.remove(history, 1)
    end
    if stageIndex == nil then
        local unit = DCS.getPlayerUnit()
        if unit ~= nil and unit ~= "" then
            if DCS.isMultiplayer() then
                logi("multiplayer, test not run")
                finished = nil
                return
            end
            enter(1, now)
        end
        return
    end
    local stage = STAGES[stageIndex]
    local elapsed = now - stageStart
    if (stage.frames or stage.seconds) and not finished and elapsed >= EVENT_AT then
        finished = true
        guarded(start_event, stage, real)
    elseif stage.length and elapsed >= stage.length then
        enter(stageIndex + 1, now)
    end
end

function probe.onSimulationStop()
    reset()
    finished = nil
end

DCS.setUserCallbacks(probe)
logi("hook loaded")
