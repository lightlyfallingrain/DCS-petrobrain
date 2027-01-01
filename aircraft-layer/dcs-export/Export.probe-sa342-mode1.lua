--[[
PROBE (BL-22 stage 3): do DCS's Gazelle axis commands move any cockpit control, which argument (if
any) reads that control's position, and what does the SA342M need to fly level, change speed and
climb at each speed, with the PA (autopilot) channels off, as Mode 1 will fly it?

Petrobrain is a single-player DCS World video game add-on; nothing here controls real hardware.
Probe, not pipeline code. Replaces the production Export.lua: Petrovich does not work meanwhile.

The owner's flight knowledge (2026-12-31): the Gazelle is light, small and nimble -- it responds to
controls faster than the Mi-8 or Mi-24P -- and a bit underpowered: rotor rpm sags easily under high
collective, but recovers quickly once the collective comes back down. There is a low-rotor-rpm
warning lamp. Nudges here are smaller and shorter than the Mi-8's, guards tighter, sampling faster,
and the climb step backs the collective off itself at the first sign of a sag.

TWO PARTS. A hot start on the ground flies both in one mission; an air start flies only the second.
  GROUND, engines and rotor running: writes each axis command (2013 pitch, 2014 roll, 2015 pedals,
    2087 collective; for the first three 2001 to 2003 when those move nothing) at a few small levels.
    At each level it reads every argument 0-600 and fits arg = k * command + b to all that moved. The
    named candidates win (gauge args 74/71/266/104, commented out in mainpanel_init.lua; the per-seat
    set 412/413/414/411 pilot and 408/409/410/407 copilot), then the best other argument. Then the
    camera position in both seats.
  AIR, with the PA master/pitch/roll/yaw channels OFF (as Mode 1 will fly): the player holds level
    flight, then induces sideslip for the ball sign, then holds level at a few speeds, then the
    probe nudges whichever control was confirmed to move (an axis with no confirmed argument is
    skipped -- too unsafe to write blind), then one climb where the probe itself raises the
    collective and watches the rotor and the torque.

OUTCOMES   yes: an axis's command moves a readable argument, fits a line, and nudges show a response
           no: an axis's command moved no readable argument in the wide scan -- the air nudge for
               that axis is skipped and logged, not attempted blind
           not settled: a stage timed out or a nudge was cut short; the log says which
NEEDS      petrobrain-probe-messages-hook.lua in Saved Games\DCS\Scripts\Hooks\; an SA342M
DEPLOY     copy over Saved Games\DCS\Scripts\Export.lua, restart the mission;
           afterwards copy the repository's Export.lua back
CONTROL    the SA342 Gyro Test Switch (device 7 AUTOPILOT panel, cockpit arg 198, cmd 3015 -- tests
           the standby gyro only, no flight effect): click it ON then OFF again within 1.5 s to skip
           a step; click it ON and leave it ON past 1.5 s to stop the probe (then switch it back
           off). Every write ends by itself on finish, stop, error, skip and guard, and the climb
           step lowers the collective itself if the rotor sags or the torque nears 100 %.
           The switch has a cover (arg 197): open it before the flight.
LOG        Saved Games\DCS\Logs\petrobrain-probe-sa342-mode1.log
]]

local TOPIC = "sa342-mode1"
local LOG_PATH = lfs.writedir() .. "Logs\\petrobrain-probe-" .. TOPIC .. ".log"
local MESSAGE_PORT = 7809

-- Control: SA342 Gyro Test Switch, device 7 (AUTOPILOT), cmd 3015, arg 198 -- a latching 0/1
-- tumbler with no flight effect (switch-reference.md). It does not spring back, so the probe times
-- how long it has read 1 since the last 0.
local SWITCH_ARG = 198
local SKIP_STOP_S = 1.5

local SAMPLE_S = 0.02 -- 50/s: fast enough to see the onset of a rotor sag, per the owner's note
local FLUSH_S = 2.0

local AXES = { "pitch", "roll", "pedals", "collective" }
-- Saved-binding axis commands (BL-22 roadmap "Mode 1 commands").
local CMD = { pitch = 2013, roll = 2014, pedals = 2015, collective = 2087 }
-- The module calls 2013-2015 "Delta" commands; the common axis commands are tried if they move nothing.
local OTHER_CMD = { pitch = 2001, roll = 2002, pedals = 2003 }
-- Unproven (BL-22 roadmap "Known gaps"; gauge table B.2/B.3): the gauge args are commented out in
-- mainpanel_init.lua, the per-seat set is named in arg_int.lua but read by no shipped cockpit script.
local CANDIDATES = {
    pitch = { gauge = 74, pilot = 412, copilot = 408 },
    roll = { gauge = 71, pilot = 413, copilot = 409 },
    pedals = { gauge = 266, pilot = 414, copilot = 410 },
    collective = { gauge = 104, pilot = 411, copilot = 407 },
}
-- Logged raw every sample; mapping to an axis is unconfirmed (gauge table, point B.3).
local MULTI_ARGS = { 358, 359, 360, 361, 363 }
local TRIM_ARGS = { pitch_trim_p = 399, roll_trim_p = 431, pitch_trim_c = 436, roll_trim_c = 437,
    pedal_trim_p = 448, pedal_trim_c = 449 }

local SCAN_MIN, SCAN_MAX, SCAN_EPS = 0, 600, 0.01
-- Instruments that may follow a control without being one: never taken as a control's position.
local NOT_A_CONTROL = { [14] = true, [15] = true, [16] = true, [20] = true, [24] = true, [26] = true,
    [27] = true, [28] = true, [37] = true, [38] = true, [39] = true, [51] = true, [52] = true, [135] = true }

local ARG_BALL = 20
local ARG_ROTOR, ARG_TURBINE, ARG_TORQUE = 52, 135, 16
-- RLT (301) is lit below 41500 turbine rpm (flight manual), about 369 rotor rpm as the two turn together
-- (43500 and 387 regulated): the likely low-rpm lamp. The climb backs off when it comes on. LIM (12) is
-- not simulated and the alarm lamp (303) means turbine overspeed; the whole panel is logged regardless.
local ARG_RLT, ARG_TORQUE_LAMP = 301, 17
local LOGGED_LAMPS = { 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 17, 300, 301, 302, 303, 320, 321 }
local ARG_PA = { master = 31, pitch = 32, roll = 33, yaw = 34, mode = 35, trim = 60, fault = 8 }

-- Piecewise calibration, physical value <-> gauge argument (2026-12-30 gauge table). The probe only
-- ever reads the argument and wants the physical value back, so these interpolate argument -> physical.
local ROTOR_RPM = { 0, 50, 100, 150, 200, 250, 262, 316.29, 361.05, 387, 400, 450 }
local ROTOR_ARG = { 0.096, 0.191, 0.283, 0.374, 0.461, 0.549, 0.570, 0.665, 0.748, 0.802, 0.811, 0.904 }
local TURBINE_RPM = { 0, 5000, 10000, 15000, 20000, 25000, 29000, 35000, 40000, 43500, 45000, 50000 }
local TURBINE_ARG = { 0.095, 0.181, 0.263, 0.346, 0.424, 0.505, 0.572, 0.665, 0.748, 0.802, 0.828, 0.909 }
local TORQUE_PCT = { 0, 10, 20, 30, 40, 50, 60, 70, 80, 90, 100, 110 }
local TORQUE_ARG = { 0.085, 0.172, 0.253, 0.326, 0.395, 0.466, 0.537, 0.607, 0.676, 0.746, 0.826, 0.908 }

-- 387 rpm is the regulated speed (flight manual). The climb backs off below 361 rpm (93 %); any air
-- stage stops below 340 rpm (88 %, the Mi-8 manual's minimum). Probe thresholds, not Mode 1 values.
local ROTOR_WARN_RPM = 361
local ROTOR_ABORT_RPM = 340
local ROTOR_RECOVER_MARGIN = 20
-- The torque lamp blinks at 95 % and the engine breaks after 8 to 12 s at 100 % (flight manual).
local TORQUE_BACK_OFF_PCT = 92

-- Ground sweep: small levels with the rotor turning, as the Mi-8's (2026-12-29), the collective
-- kept to its lower third until the real bottom end is known -- lighter, so an even smaller margin
-- than the Mi-8's.
local LEVELS = {
    pitch = { -0.12, 0.12, 0.0 }, roll = { -0.12, 0.12, 0.0 }, pedals = { -0.12, 0.12, 0.0 },
    collective = { 0.0, 0.15, 0.3, 0.15, 0.0 },
}
local LEVEL_S, READ_S = 1.5, 0.3
local RUNAWAY_ARG, TORQUE_RISE_PCT = 0.35, 8
local CENTRE_S = 1.0
local FIT_MIN_SLOPE, FIT_MAX_ERROR, FOUND_MAX_ERROR = 0.2, 0.02, 0.005
local COLLECTIVE_BOTTOM_GUESS = 1.0
local COLLECTIVE_DOWN_ARG, COLLECTIVE_WRONG_WAY_ARG, COLLECTIVE_MAX_ARG = 0.05, 0.08, 0.3
local GROUND_LIFT_M, GROUND_TILT_DEG, GROUND_TURN_DEG = 0.4, 4, 10

-- Air: nudges smaller and shorter than the Mi-8's, and guards tighter -- the owner: nimble, fast to
-- respond, a bit underpowered. Command units, since no argument scale is proven yet.
local NUDGE = { pitch = 0.03, roll = 0.03, pedals = 0.04, collective = 0.02 }
local PULSE_S = { pitch = 1.2, roll = 1.2, pedals = 0.6, collective = 0.6 }
local CATCH_S, RETURN_S = 0.8, 0.8
local CATCH_MAX, OFFSET_MAX, CATCH_RATE_PER_S, MAX_TRIES = 0.15, 0.6, 3.0, 3
local GUARD_BANK_DEG, GUARD_NOSE_DEG, GUARD_AGL_M, GUARD_IAS_KMH, GUARD_VS_MPS = 25, 12, 120, 35, 6
local SETTLE_S, SETTLE_IAS_KMH, SETTLE_VS_MPS, SETTLE_BANK_DEG = 3.0, 8, 1.2, 6

local CLIMB_TARGET_ARG, CLIMB_RAISE_PER_S = 0.7, 0.1
local CLIMB_WATCH_S, CLIMB_RECOVER_TIMEOUT_S = 8.0, 15.0

local logFile, messageSocket
local finished, part, stages, index, stageAt
local nextSampleAt, nextFlushAt, state, fit, lastNow
local airOffset = {}
local switchOnSince, switchWasOn
local collectiveBottom, collectiveWritten, ground, waitingForRotor

-- ---- Output

local function logLine(text)
    if logFile then
        logFile:write(text .. "\n")
    end
end

local function show(text, seconds)
    logLine("MESSAGE " .. text)
    if messageSocket then
        messageSocket:sendto(string.format("%d|%s", seconds or 20, text), "127.0.0.1", MESSAGE_PORT)
    end
end

local function num(v)
    if type(v) ~= "number" or v ~= v or v == math.huge or v == -math.huge then
        return "nil"
    end
    return string.format("%.5f", v)
end

-- ---- Input

local function call(name)
    local f = _G[name]
    if type(f) ~= "function" then
        return nil
    end
    local ok, a, b, c = pcall(f)
    if ok then
        return a, b, c
    end
    return nil
end

local function readArg(arg)
    local ok, value = pcall(function() return GetDevice(0):get_argument_value(arg) end)
    value = ok and tonumber(value) or nil
    if value ~= value then
        return nil
    end
    return value
end

local function clamp(v, lo, hi)
    return math.max(lo, math.min(hi, v))
end

local function flight()
    local pitch, bank, yaw = call("LoGetADIPitchBankYaw")
    local ias = call("LoGetIndicatedAirSpeed")
    return {
        nose = pitch and math.deg(pitch), bank = bank and math.deg(bank), yaw = yaw and math.deg(yaw),
        ias = ias and ias * 3.6, agl = call("LoGetAltitudeAboveGroundLevel"),
        vs = call("LoGetVerticalVelocity"),
    }
end

-- "half" once the switch returns to 0 having been 1 for under SKIP_STOP_S; "full" the instant it
-- has been 1 for SKIP_STOP_S or more (it would otherwise stay 1 forever: it does not spring back).
local function switchEvent(now)
    local v = readArg(SWITCH_ARG)
    local on = v ~= nil and v > 0.5
    if on and not switchWasOn then
        switchOnSince = now
    end
    local result = nil
    if on and switchOnSince and now - switchOnSince >= SKIP_STOP_S then
        result = "full"
        switchOnSince = nil
    elseif not on and switchWasOn and switchOnSince then
        result = "half"
        switchOnSince = nil
    elseif not on then
        switchOnSince = nil
    end
    switchWasOn = on
    return result
end

local function invPiecewise(physTable, argTable, argVal)
    if argVal == nil then
        return nil
    end
    local n = #argTable
    if argVal <= argTable[1] then
        return physTable[1]
    end
    if argVal >= argTable[n] then
        return physTable[n]
    end
    for i = 1, n - 1 do
        if argVal >= argTable[i] and argVal <= argTable[i + 1] then
            local span = argTable[i + 1] - argTable[i]
            local t = span ~= 0 and (argVal - argTable[i]) / span or 0
            return physTable[i] + t * (physTable[i + 1] - physTable[i])
        end
    end
    return physTable[n]
end

local function rotorRpm()
    return invPiecewise(ROTOR_RPM, ROTOR_ARG, readArg(ARG_ROTOR))
end

local function turbineRpm()
    return invPiecewise(TURBINE_RPM, TURBINE_ARG, readArg(ARG_TURBINE))
end

local function torquePct()
    return invPiecewise(TORQUE_PCT, TORQUE_ARG, readArg(ARG_TORQUE))
end

local function wideScan()
    local t = {}
    for n = SCAN_MIN, SCAN_MAX do
        t[n] = readArg(n)
    end
    return t
end

local function bestFit(axis)
    local f = fit[axis]
    return f and (f.gauge or f.pilot or f.copilot or f.found)
end

local function sample(now)
    local f = flight()
    local rate = call("LoGetAngularVelocity") or {}
    local vel = call("LoGetVectorVelocity") or {}
    local acc = call("LoGetAccelerationUnits") or {}
    local own = call("LoGetSelfData") or {}
    local fields = {
        "S t=" .. num(now), "st=" .. tostring(state and state.name),
        "nose=" .. num(f.nose), "bank=" .. num(f.bank), "yaw=" .. num(f.yaw),
        "wx=" .. num(rate.x), "wy=" .. num(rate.y), "wz=" .. num(rate.z),
        "vn=" .. num(vel.x), "vu=" .. num(vel.y), "ve=" .. num(vel.z),
        "nx=" .. num(acc.x), "ny=" .. num(acc.y), "nz=" .. num(acc.z),
        "ias=" .. num(f.ias), "agl=" .. num(f.agl), "vs=" .. num(f.vs), "hdg=" .. num(own.Heading),
        "aoa=" .. num(call("LoGetAngleOfAttack")), "aoss=" .. num(call("LoGetAngleOfSideSlip")),
        "ball=" .. num(readArg(ARG_BALL)),
        "rotor_arg=" .. num(readArg(ARG_ROTOR)), "rotor_rpm=" .. num(rotorRpm()),
        "turbine_arg=" .. num(readArg(ARG_TURBINE)), "turbine_rpm=" .. num(turbineRpm()),
        "torque_arg=" .. num(readArg(ARG_TORQUE)), "torque_pct=" .. num(torquePct()),
    }
    for _, arg in ipairs(LOGGED_LAMPS) do
        fields[#fields + 1] = "lamp" .. arg .. "=" .. num(readArg(arg))
    end
    for name, arg in pairs(ARG_PA) do
        fields[#fields + 1] = "pa_" .. name .. "=" .. num(readArg(arg))
    end
    for axis, cands in pairs(CANDIDATES) do
        for role, arg in pairs(cands) do
            fields[#fields + 1] = axis .. "_" .. role .. "=" .. num(readArg(arg))
        end
    end
    for i, arg in ipairs(MULTI_ARGS) do
        fields[#fields + 1] = "multi" .. i .. "(" .. arg .. ")=" .. num(readArg(arg))
    end
    for name, arg in pairs(TRIM_ARGS) do
        fields[#fields + 1] = name .. "=" .. num(readArg(arg))
    end
    fields[#fields + 1] = "write=" .. tostring(state and state.writeAxis) .. ":" .. num(state and state.written)
        .. " phase=" .. tostring(state and state.phase)
    logLine(table.concat(fields, " "))
end

-- ---- Writing a control

local function write(axis, command)
    state.writeAxis, state.written = axis, clamp(command, -1.0, 1.0)
    LoSetCommand(CMD[axis], state.written)
end

-- A control keeps the last written value until the player moves it, so a raised collective is put down.
local function stopWriting()
    if collectiveWritten then
        collectiveWritten = false
        LoSetCommand(CMD.collective, collectiveBottom)
    elseif state and state.collectiveBefore then
        LoSetCommand(CMD.collective, state.collectiveBefore)
        state.collectiveBefore = nil
    end
    if state then
        state.writeAxis, state.written, state.phase = nil, nil, nil
    end
end

-- ---- Ground steps. A step's `run(now, t)` returns true when it is done; `t` is seconds in the step.

local finish

-- 104 follows the lever (flight of 2027-01-01); 411 and 407 stood still at 1.0 and 0.5.
local function leverArg()
    return readArg(CANDIDATES.collective.gauge) or 0
end

local function groundReason()
    local f = flight()
    local lever = leverArg()
    if not (f.agl and f.nose and f.bank and f.yaw) then
        return "no flight data"
    elseif f.agl - ground.agl > GROUND_LIFT_M then
        return "the aircraft lifted"
    elseif math.abs(f.nose - ground.nose) > GROUND_TILT_DEG or math.abs(f.bank - ground.bank) > GROUND_TILT_DEG then
        return "the aircraft tilted"
    elseif math.abs((f.yaw - ground.yaw + 180) % 360 - 180) > GROUND_TURN_DEG then
        return "the aircraft turned"
    elseif lever > COLLECTIVE_MAX_ARG then
        return "collective too high"
    end
    return nil
end

local function fitArg(arg)
    local n, sx, sy, sxx, sxy = #state.commands, 0, 0, 0, 0
    for i, command in ipairs(state.commands) do
        local y = state.scans[i] and state.scans[i][arg]
        if not y then
            return nil
        end
        sx, sy, sxx, sxy = sx + command, sy + y, sxx + command * command, sxy + command * y
    end
    local d = n * sxx - sx * sx
    if d <= 0 then
        return nil
    end
    local k = (n * sxy - sx * sy) / d
    local b, worst = (sy - k * sx) / n, 0
    for i, command in ipairs(state.commands) do
        worst = math.max(worst, math.abs(state.scans[i][arg] - k * command - b))
    end
    return k, b, worst
end

local function roleOf(axis, arg)
    for role, candidate in pairs(CANDIDATES[axis]) do
        if candidate == arg then
            return role
        end
    end
    return "found"
end

local function evaluate(axis)
    local kept = {}
    for arg = SCAN_MIN, SCAN_MAX do
        local role, lowest, highest, values = roleOf(axis, arg), math.huge, -math.huge, {}
        for i in ipairs(state.commands) do
            local y = state.scans[i] and state.scans[i][arg]
            values[i] = num(y)
            lowest, highest = math.min(lowest, y or lowest), math.max(highest, y or highest)
        end
        if role ~= "found" or highest - lowest >= SCAN_EPS then
            local k, b, worst = fitArg(arg)
            local good = k and math.abs(k) >= FIT_MIN_SLOPE
                and worst <= (role == "found" and FOUND_MAX_ERROR or FIT_MAX_ERROR)
                and not (role == "found" and NOT_A_CONTROL[arg])
            logLine(string.format("FIT %s %s(%d) cmd=%d k=%s b=%s worst=%s %s values=%s", axis, role, arg,
                CMD[axis], num(k), num(b), num(worst), good and "ok" or "no", table.concat(values, ",")))
            if good and not (kept[role] and kept[role].worst <= worst) then
                kept[role] = { arg = arg, k = k, b = b, worst = worst }
            end
        end
    end
    return next(kept) and kept or nil
end

-- A command that adds up instead of setting a position would run the control to its stop.
local function runaway(axis)
    for _, arg in pairs(CANDIDATES[axis]) do
        local base, value = state.scanBase[arg], readArg(arg)
        if base and value and math.abs(value - base) > RUNAWAY_ARG then
            return arg
        end
    end
    return nil
end

local function sweep(axis)
    return function(now, t)
        local levels = LEVELS[axis]
        ground = ground or flight()
        -- The player's stick and pedals may rest far from centre: centre them before measuring.
        if axis ~= "collective" then
            if t < CENTRE_S then
                write(axis, 0.0)
                local early = groundReason()
                if early then
                    finish("stopped: " .. early .. ". You have the controls")
                end
                return false
            end
            t = t - CENTRE_S
        end
        if not state.scanBase then
            state.scanBase, state.torqueBase = wideScan(), torquePct() or 0
            logLine("SWEEP " .. axis .. " cmd=" .. CMD[axis])
        end
        local reason = not (state.flipped and t < 1.0) and groundReason()
        if axis == "collective" and collectiveWritten and not state.flipped and (reason == "the aircraft lifted"
            or (t < 1.0 and (leverArg() > COLLECTIVE_WRONG_WAY_ARG
                or (torquePct() or 0) - state.torqueBase > TORQUE_RISE_PCT))) then
            state.flipped, collectiveBottom = true, -collectiveBottom
            write("collective", collectiveBottom)
            logLine("COLLECTIVE bottom is command " .. num(collectiveBottom))
            if not reason or t < 1.0 then
                return false
            end
        end
        if reason then
            finish("stopped: " .. reason .. ". You have the controls")
            return false
        end
        local away = axis ~= "collective" and runaway(axis)
        if away then
            logLine(string.format("RUNAWAY %s cmd=%d arg=%d value=%s", axis, CMD[axis], away, num(readArg(away))))
            write(axis, 0.0)
            show(axis .. ": moved too far, not measured", 4)
            return true
        end
        local i = math.floor(t / LEVEL_S) + 1
        if i > #levels then
            fit[axis] = evaluate(axis)
            show(axis .. (fit[axis] and ": measured" or ": no argument followed"), 4)
            return true
        end
        local command = levels[i]
        if axis == "collective" then
            command = collectiveBottom * (1.0 - command)
            collectiveWritten = true
        end
        state.commands[i] = command
        write(axis, command)
        if not state.scans[i] and t - (i - 1) * LEVEL_S >= LEVEL_S - READ_S then
            state.scans[i] = wideScan()
        end
        return false
    end
end

local function sweepOther(axis)
    local run = sweep(axis)
    return { name = "SWEEP_" .. string.upper(axis) .. "_OTHER", unless = axis,
        text = axis .. ": trying another command. Hands and feet off",
        run = function(now, t)
            if not state.firstCmd then
                state.firstCmd, CMD[axis] = CMD[axis], OTHER_CMD[axis]
            end
            local done = run(now, t)
            if done and not fit[axis] then
                CMD[axis] = state.firstCmd
            end
            return done
        end }
end

local function heldFor(now, ok, seconds)
    if not ok then
        state.okSince = nil
        return false
    end
    state.okSince = state.okSince or now
    return now - state.okSince >= seconds
end

local function paOn()
    local master = readArg(ARG_PA.master)
    return master ~= nil and master > 0.5
end

local function ready(now)
    local down = leverArg() <= COLLECTIVE_DOWN_ARG
    local waiting = (paOn() and "switch the PA (autopilot) master OFF")
        or (not down and "lower the collective fully")
    if waiting and now >= (state.hintAt or 0) then
        state.hintAt = now + 10
        show("waiting: " .. waiting, 10)
    elseif not waiting and state.hintAt then
        state.hintAt = nil
        show("good. Hands and feet OFF: the probe starts in 12 s", 10)
    end
    return heldFor(now, not waiting, 12)
end

local function logSeat(label)
    return function(now, t)
        if t < 1.0 or now < (state.seatAt or 0) then
            return false
        end
        state.seatAt = now + 1.0
        local cam, own = call("LoGetCameraPosition") or {}, call("LoGetSelfData") or {}
        local p, o = cam.p or {}, own.Position or {}
        local f = flight()
        logLine(string.format("SEAT %s cam=%s,%s,%s own=%s,%s,%s hdg=%s nose=%s bank=%s", label,
            num(p.x), num(p.y), num(p.z), num(o.x), num(o.y), num(o.z), num(own.Heading),
            num(f.nose), num(f.bank)))
        return t >= 8
    end
end

local GROUND = {
    { name = "HANDS_OFF", run = ready, must = true,
        text = "parked, PA master OFF, gyro test switch cover OPEN, collective fully DOWN. "
            .. "Then hands and feet OFF: in 12 s the probe moves the controls a little for a while" },
    { name = "SWEEP_PITCH", text = "stick moves forward and back a little. Hands off", run = sweep("pitch") },
    sweepOther("pitch"),
    { name = "SWEEP_ROLL", text = "stick moves left and right a little. Hands off", run = sweep("roll") },
    sweepOther("roll"),
    { name = "SWEEP_PEDALS", text = "pedals move a little. Feet off", run = sweep("pedals") },
    sweepOther("pedals"),
    { name = "SWEEP_COLLECTIVE", text = "collective rises a little and goes back down. Hands off",
        run = sweep("collective") },
    { name = "SEAT_LEFT", text = "controls are yours. Sit in the PILOT seat (key 1), look ahead for 8 s",
        run = logSeat("pilot") },
    { name = "SEAT_RIGHT", text = "switch to the COPILOT seat (key 2), look ahead for 15 s",
        run = function(now, t) return t >= 7 and logSeat("copilot")(now, t - 7) end },
}

-- ---- Air steps

local function levelAt(f, ias, slack)
    return f.ias and f.vs and f.bank and math.abs(f.ias - ias) <= (slack or SETTLE_IAS_KMH)
        and math.abs(f.vs) <= SETTLE_VS_MPS and math.abs(f.bank) <= SETTLE_BANK_DEG
end

local function guardReason(f, minIas)
    minIas = minIas or GUARD_IAS_KMH
    if not (f.bank and f.nose and f.agl and f.ias and f.vs) then
        return "no flight data"
    elseif math.abs(f.bank) > GUARD_BANK_DEG then
        return "bank"
    elseif math.abs(f.nose) > GUARD_NOSE_DEG then
        return "nose"
    elseif f.agl < GUARD_AGL_M then
        return "too low"
    elseif f.ias < minIas then
        return "too slow"
    elseif math.abs(f.vs) > GUARD_VS_MPS then
        return "climb or sink"
    end
    return nil
end

local function nudge(axis, ias)
    return function(now)
        local chosen = bestFit(axis)
        if not chosen then
            logLine("NUDGE " .. axis .. " skipped: no ground fit, too unsafe to write blind")
            return true
        end
        local f = flight()
        local value = readArg(chosen.arg)
        if not state.nudgeAt then
            if not value or not heldFor(now, levelAt(f, ias) and not guardReason(f), SETTLE_S) then
                return false
            end
            state.nudgeAt, state.base, state.offset, state.writeAt = now, value, airOffset[axis] or 0, now
            state.tries = (state.tries or 0) + 1
            local seconds = CATCH_S + 2 * PULSE_S[axis] + RETURN_S
            show(string.format("hold still: the probe nudges the %s for %d s", axis, seconds), seconds)
        end
        local reason = guardReason(f)
        local since = now - state.nudgeAt
        if not reason and since > 0.3 and since < CATCH_S and value and math.abs(value - state.base) > CATCH_MAX then
            airOffset[axis] = clamp(state.offset + state.base - value, -OFFSET_MAX, OFFSET_MAX)
            logLine(string.format("OFFSET %s %.5f", axis, airOffset[axis]))
            stopWriting()
            if state.tries < MAX_TRIES then
                state.nudgeAt, state.okSince = nil, nil
                show("the " .. axis .. " jumped, trying again. Level off, you have the controls", 6)
                return false
            end
            reason = "control was not where expected"
        end
        if reason then
            stopWriting()
            logLine("NUDGE " .. axis .. " cut short: " .. reason)
            show("nudge stopped (" .. reason .. "), you have the controls", 6)
            return true
        end
        local size, target = NUDGE[axis], state.base
        if since < CATCH_S then
            state.phase = "catch"
            if value and since > 0.15 then
                local step = clamp(state.base - value, -1, 1) * CATCH_RATE_PER_S * (now - state.writeAt)
                state.offset = clamp(state.offset + step, -OFFSET_MAX, OFFSET_MAX)
            end
        elseif since < CATCH_S + PULSE_S[axis] then
            state.phase, target = "plus", state.base + size
        elseif since < CATCH_S + 2 * PULSE_S[axis] then
            state.phase, target = "minus", state.base - size
        elseif since < CATCH_S + 2 * PULSE_S[axis] + RETURN_S then
            state.phase = "return"
        else
            stopWriting()
            airOffset[axis] = state.offset
            logLine(string.format("OFFSET %s %.5f", axis, state.offset))
            show(axis .. " done, you have the controls", 4)
            return true
        end
        state.writeAt = now
        write(axis, (target + state.offset - chosen.b) / chosen.k)
        return false
    end
end

local function trim(label, ias)
    return { name = "TRIM_" .. label, limit = 120,
        text = (ias <= 5 and "slow down to a steady hover above 150 m" or ("hold level at " .. ias .. " km/h"))
            .. " for 8 s",
        run = function(now, t)
            local f = flight()
            local minIas = ias <= 5 and 0 or GUARD_IAS_KMH
            if guardReason(f, minIas) then
                state.okSince = nil
                return false
            end
            return heldFor(now, levelAt(f, ias, ias <= 5 and 15 or SETTLE_IAS_KMH), 8)
        end }
end

local function climbRun(now)
    local chosen = bestFit("collective")
    if not chosen then
        logLine("CLIMB skipped: no ground fit for collective")
        return true
    end
    local f, value = flight(), readArg(chosen.arg)
    local function put(arg)
        write("collective", (arg + (airOffset.collective or 0) - chosen.b) / chosen.k)
    end
    if not state.climbAt then
        if not value or not heldFor(now, levelAt(f, 150, 20) and not guardReason(f), SETTLE_S) then
            return false
        end
        state.climbAt, state.base, state.rltBefore = now, value, (readArg(ARG_RLT) or 0) > 0.5
        put(value)
        state.collectiveBefore = state.written
        state.recoveredRpm = math.min(ROTOR_WARN_RPM + ROTOR_RECOVER_MARGIN, (rotorRpm() or ROTOR_RPM[10]) - 3)
        logLine("CLIMB raising collective from arg " .. num(value) .. " toward " .. num(CLIMB_TARGET_ARG))
        show("climbing: the probe raises the collective, then lowers it again. Hold 150 km/h with the stick", 20)
        return false
    end
    local rpm, torque = rotorRpm(), torquePct()
    local rlt = (readArg(ARG_RLT) or 0) > 0.5 and not state.rltBefore
    if not state.recoverAt then
        local reason = (rpm and rpm < ROTOR_WARN_RPM and "rotor low") or (rlt and "RLT lamp on")
            or (torque and torque > TORQUE_BACK_OFF_PCT and "torque high")
            or ((readArg(ARG_TORQUE_LAMP) or 0) > 0.5 and "torque lamp on")
            or (not (f.bank and f.nose) and "no flight data")
            or (math.abs(f.bank) > GUARD_BANK_DEG and "bank") or (math.abs(f.nose) > GUARD_NOSE_DEG and "nose")
        local since = now - state.climbAt
        local target = math.max(state.base, math.min(CLIMB_TARGET_ARG, state.base + CLIMB_RAISE_PER_S * since))
        if target >= CLIMB_TARGET_ARG or target == state.base then
            state.topAt = state.topAt or now
        end
        if not reason and not (state.topAt and now - state.topAt >= CLIMB_WATCH_S) then
            put(target)
            return false
        end
        state.recoverAt = now
        put(state.base)
        logLine(string.format("CLIMB lowering: %s arg=%s rotor_rpm=%s torque_pct=%s rlt=%s", reason or "time",
            num(value), num(rpm), num(torque), tostring(rlt)))
        show("lowering the collective (" .. (reason or "done") .. ")", 6)
        return false
    end
    if rpm and rpm >= state.recoveredRpm and not rlt then
        logLine(string.format("CLIMB rotor at %s rpm %.2f s after lowering", num(rpm), now - state.recoverAt))
        show("climb done, you have the controls", 6)
        return true
    end
    if now - state.recoverAt > CLIMB_RECOVER_TIMEOUT_S then
        finish("stopped: the rotor did not recover, you have the controls")
    end
    return false
end

local AIR = {
    { name = "SETUP", limit = 600,
        text = "PA master/pitch/roll/yaw OFF, fly level near 150 km/h above 300 m",
        run = function(now, t)
            if paOn() then
                if now >= (state.hintAt or 0) then
                    state.hintAt = now + 10
                    show("waiting: switch the PA (autopilot) master OFF", 10)
                end
                return false
            end
            local f = flight()
            return heldFor(now, levelAt(f, 150, 20) and f.agl and f.agl > 250 and not guardReason(f), 3)
        end },
    { name = "SLIP_BALL", limit = 40,
        text = "gently push right pedal to hold a little sideslip for 5 s, centre it, then left pedal the same",
        run = function(now, t) return t >= 20 end },
    trim("150", 150), trim("180", 180), trim("100", 100), trim("50", 50), trim("HOVER", 0),
}
local function addSpeed(ias)
    for _, axis in ipairs(AXES) do
        AIR[#AIR + 1] = { name = "NUDGE_" .. string.upper(axis) .. "_" .. ias, limit = 60, nudges = axis,
            text = "level at " .. ias .. " km/h, ball centred, hold steady. Next: a small " .. axis .. " nudge",
            run = nudge(axis, ias) }
    end
end
addSpeed(100)
addSpeed(150)
addSpeed(180)
AIR[#AIR + 1] = { name = "CLIMB", limit = 120, nudges = "collective",
    text = "level around 150 km/h, above 300 m. The probe raises the collective and watches the rotor and torque",
    run = climbRun }

-- ---- The run

function finish(text)
    finished = true
    if state then
        stopWriting()
    end
    show(text, 60)
    if logFile then
        logFile:flush()
    end
end

local enter
function enter(newIndex, now)
    index, stageAt = newIndex, now
    local stage = stages[index]
    if stage and ((stage.unless and fit[stage.unless]) or (stage.nudges and not fit[stage.nudges])) then
        logLine("SKIP " .. stage.name .. (stage.nudges and ": no ground fit" or ": not needed"))
        return enter(index + 1, now)
    end
    if stage == nil then
        if part == "ground" then
            local missing = {}
            for _, axis in ipairs(AXES) do
                if not fit[axis] then
                    missing[#missing + 1] = axis
                end
            end
            show(#missing == 0 and "all four controls measured. Now the air part"
                or "no argument followed: " .. table.concat(missing, ", ") .. ". Now the air part", 20)
            part, stages = "air", AIR
            logLine("PART air")
            return enter(1, now)
        else
            finish("finished, you can quit")
        end
        return
    end
    state = { name = stage.name, scans = {}, commands = {} }
    logLine(string.format("STAGE t=%.2f %s", now, stage.name))
    show(string.format("%d/%d: %s", index, #stages, stage.text), stage.limit or 20)
end

local function begin(now)
    local f, rotor = flight(), rotorRpm()
    if f.agl and f.agl > 20 then
        part, stages, fit = "air", AIR, {}
        logLine("AIR START: no ground fit yet; axis nudges with no confirmed argument are skipped, not blind")
    elseif rotor and rotor >= ROTOR_WARN_RPM then
        part, stages, fit = "ground", GROUND, {}
    else
        if not waitingForRotor then
            waitingForRotor = true
            show("waiting for the rotor at flight speed. Easiest: a hot start", 60)
        end
        return
    end
    logLine("PART " .. part)
    enter(1, now)
end

local function tick(now)
    -- A paused game keeps the frame callback running with the clock stopped.
    if lastNow and now <= lastNow then
        return
    end
    lastNow = now
    if stages == nil then
        begin(now)
        return
    end
    local stage = stages[index]
    local press = switchEvent(now)
    if press == "full" then
        finish("stopped: the gyro test switch was left ON")
        return
    end
    if now >= nextSampleAt then
        nextSampleAt = now + SAMPLE_S
        sample(now)
    end
    if now >= nextFlushAt and logFile then
        nextFlushAt = now + FLUSH_S
        logFile:flush()
    end
    if part == "air" and stage.name ~= "CLIMB" then
        local rpm = rotorRpm()
        if rpm and rpm < ROTOR_ABORT_RPM then
            finish("stopped: rotor low (" .. num(rpm) .. " rpm), you have the controls")
            return
        end
    end
    local timedOut = stage.limit and now - stageAt >= stage.limit
    if press == "half" and stage.must then
        show("this step cannot be skipped. Leave the switch ON over a second to stop the probe", 6)
    elseif press == "half" or timedOut then
        logLine("SKIP " .. stage.name .. (timedOut and ": timed out" or ": switch click"))
        stopWriting()
        enter(index + 1, now)
    elseif stage.run(now, now - stageAt) and not finished then
        logLine("DONE " .. stage.name)
        stopWriting()
        enter(index + 1, now)
    end
end

function LuaExportStart()
    logFile = io.open(LOG_PATH, "a")
    logLine("=== " .. TOPIC .. " " .. os.date("%Y-%m-%d %H:%M:%S"))
    finished, part, stages, index, state, fit, lastNow = false, nil, nil, nil, {}, {}, nil
    nextSampleAt, nextFlushAt, airOffset = 0, 0, {}
    switchOnSince, switchWasOn = nil, false
    collectiveBottom, collectiveWritten, ground, waitingForRotor = COLLECTIVE_BOTTOM_GUESS, false, nil, false
    local ok, result = pcall(function() return require("socket.core").udp() end)
    if ok then
        messageSocket = result
    else
        logLine("no on-screen text: " .. tostring(result))
    end
end

function LuaExportBeforeNextFrame()
    if finished then
        return
    end
    local ok, err = pcall(function()
        local now = LoGetModelTime()
        if type(now) == "number" and now > 1.0 then
            tick(now)
        end
    end)
    if not ok then
        logLine("ERROR " .. tostring(err))
        finish("stopped: script error, see log")
    end
end

function LuaExportStop()
    if messageSocket then
        messageSocket:close()
        messageSocket = nil
    end
    if logFile then
        logFile:close()
        logFile = nil
    end
end
