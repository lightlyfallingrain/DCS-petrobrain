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
    2087 collective) at a few small levels. For each level it reads every argument 0-600, not only
    the candidates (gauge args 74/71/266/104, commented out in mainpanel_init.lua; the named
    per-seat set 412/413/414/411 pilot and 408/409/410/407 copilot), and keeps whichever argument(s)
    moved with the command; then fits arg = k * command + b to each. Then the camera position in
    both seats.
  AIR, with the PA master/pitch/roll/yaw channels OFF (as Mode 1 will fly): the player holds level
    flight, then induces sideslip for the ball sign, then holds level at a few speeds, then the
    probe nudges whichever control was confirmed to move (an axis with no confirmed argument is
    skipped -- too unsafe to write blind), then one climb where the probe itself raises the
    collective and watches the rotor.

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
           step lowers the collective itself if the rotor sags.
LOG        Saved Games\DCS\Logs\petrobrain-probe-sa342-mode1.log
]]

local TOPIC = "sa342-mode1"
local LOG_PATH = lfs.writedir() .. "Logs\\petrobrain-probe-" .. TOPIC .. ".log"
local MESSAGE_PORT = 7809
local DEBUG = false -- true also logs every wide-scan argument that did NOT move, not only the ones that did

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

local ARG_BALL = 20
local ARG_ROTOR, ARG_TURBINE, ARG_TORQUE = 52, 135, 16
-- Which lamp is the low-rotor-rpm warning is not known from the module: TA_LIM (12, alarm panel
-- "limiter") and Voyant_ALARME (303, master alarm) are the candidates. The climb backs off when
-- either comes on (off -> on during the climb, so a lamp already lit at its start does not count).
-- The whole alarm panel (1-13), torque limit lamp (17) and master alarm are logged every sample, so
-- the flight shows which one follows the rotor.
local ROTOR_LAMP_CANDIDATES = { 12, 303 }
local LOGGED_LAMPS = { 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 17, 303 }
local ARG_PA = { master = 31, pitch = 32, roll = 33, yaw = 34, mode = 35, trim = 60, fault = 8 }

-- Piecewise calibration, physical value <-> gauge argument (2026-12-30 gauge table). The probe only
-- ever reads the argument and wants the physical value back, so these interpolate argument -> physical.
local ROTOR_RPM = { 0, 50, 100, 150, 200, 250, 262, 316.29, 361.05, 387, 400, 450 }
local ROTOR_ARG = { 0.096, 0.191, 0.283, 0.374, 0.461, 0.549, 0.570, 0.665, 0.748, 0.802, 0.811, 0.904 }
local TURBINE_RPM = { 0, 5000, 10000, 15000, 20000, 25000, 29000, 35000, 40000, 43500, 45000, 50000 }
local TURBINE_ARG = { 0.095, 0.181, 0.263, 0.346, 0.424, 0.505, 0.572, 0.665, 0.748, 0.802, 0.828, 0.909 }
local TORQUE_PCT = { 0, 10, 20, 30, 40, 50, 60, 70, 80, 90, 100, 110 }
local TORQUE_ARG = { 0.085, 0.172, 0.253, 0.326, 0.395, 0.466, 0.537, 0.607, 0.676, 0.746, 0.826, 0.908 }

-- 387 rpm is taken as nominal (the gauge table's calibration point between 361.05 and 400). The
-- climb backs off below 361.05 rpm (93 %), the next calibration point down; any air stage stops
-- below 340 rpm (88 %, the Mi-8's manual minimum). Probe thresholds, not Mode 1 design values.
local ROTOR_WARN_RPM = 361
local ROTOR_ABORT_RPM = 340
local ROTOR_RECOVER_MARGIN = 20

-- Ground sweep: small levels with the rotor turning, as the Mi-8's (2026-12-29), the collective
-- kept to its lower third until the real bottom end is known -- lighter, so an even smaller margin
-- than the Mi-8's.
local LEVELS = {
    pitch = { -0.12, 0.12, 0.0 }, roll = { -0.12, 0.12, 0.0 }, pedals = { -0.12, 0.12, 0.0 },
    collective = { 0.0, 0.15, 0.3, 0.15, 0.0 },
}
local LEVEL_S, READ_S = 1.5, 0.3
local FIT_MIN_SLOPE, FIT_MAX_ERROR = 0.2, 0.02
local COLLECTIVE_BOTTOM_GUESS = 1.0
local COLLECTIVE_DOWN_ARG, COLLECTIVE_WRONG_WAY_ARG, COLLECTIVE_MAX_ARG = 0.05, 0.08, 0.3
local GROUND_LIFT_M, GROUND_TILT_DEG, GROUND_TURN_DEG = 0.4, 3, 5

-- Air: nudges smaller and shorter than the Mi-8's, and guards tighter -- the owner: nimble, fast to
-- respond, a bit underpowered. Command units, since no argument scale is proven yet.
local NUDGE = { pitch = 0.03, roll = 0.03, pedals = 0.04, collective = 0.02 }
local PULSE_S = { pitch = 1.2, roll = 1.2, pedals = 0.6, collective = 0.6 }
local CATCH_S, RETURN_S = 0.8, 0.8
local CATCH_MAX, OFFSET_MAX, CATCH_RATE_PER_S, MAX_TRIES = 0.15, 0.6, 3.0, 3
local GUARD_BANK_DEG, GUARD_NOSE_DEG, GUARD_AGL_M, GUARD_IAS_KMH, GUARD_VS_MPS = 25, 12, 120, 35, 6
local SETTLE_S, SETTLE_IAS_KMH, SETTLE_VS_MPS, SETTLE_BANK_DEG = 3.0, 8, 1.2, 6

local CLIMB_TARGET_ARG = 0.7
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
    return f and (f.gauge or f.pilot or f.copilot)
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
    end
    if state then
        state.writeAxis, state.written, state.phase = nil, nil, nil
    end
end

-- ---- Ground steps. A step's `run(now, t)` returns true when it is done; `t` is seconds in the step.

local finish

local function groundReason()
    local f = flight()
    local lever = readArg(CANDIDATES.collective.gauge)
    if not (f.agl and f.nose and f.bank and f.yaw) then
        return "no flight data"
    elseif f.agl - ground.agl > GROUND_LIFT_M then
        return "the aircraft lifted"
    elseif math.abs(f.nose - ground.nose) > GROUND_TILT_DEG or math.abs(f.bank - ground.bank) > GROUND_TILT_DEG then
        return "the aircraft tilted"
    elseif math.abs((f.yaw - ground.yaw + 180) % 360 - 180) > GROUND_TURN_DEG then
        return "the aircraft turned"
    elseif lever and lever > COLLECTIVE_MAX_ARG then
        return "collective too high"
    end
    return nil
end

local function sweep(axis)
    return function(now, t)
        local levels = LEVELS[axis]
        ground = ground or flight()
        local cands = CANDIDATES[axis]
        if t < 0.02 and not state.scanBase then
            state.scanBase = wideScan()
        end
        local leverCand = readArg(cands.gauge)
        if axis == "collective" and collectiveWritten and not state.flipped and t < 1.0
            and leverCand and leverCand > COLLECTIVE_WRONG_WAY_ARG then
            state.flipped, collectiveBottom = true, -collectiveBottom
            write("collective", collectiveBottom)
            logLine("COLLECTIVE bottom is command " .. num(collectiveBottom))
            return false
        end
        local reason = not (state.flipped and t < 1.0) and groundReason()
        if reason then
            finish("stopped: " .. reason .. ". You have the controls")
            return false
        end
        local i = math.floor(t / LEVEL_S) + 1
        if i > #levels then
            for role, arg in pairs(cands) do
                local n, sx, sy, sxx, sxy = 0, 0, 0, 0, 0
                for j, level in ipairs(levels) do
                    local r = state.reads[role] and state.reads[role][j]
                    local cmdLevel = state.commands[j] or level
                    if r and r.n > 0 then
                        local y = r.sum / r.n
                        logLine(string.format("SWEEP %s %s(%d) command=%.2f arg=%.5f", axis, role, arg, cmdLevel, y))
                        n, sx, sy = n + 1, sx + cmdLevel, sy + y
                        sxx, sxy = sxx + cmdLevel * cmdLevel, sxy + cmdLevel * y
                    end
                end
                local d = n * sxx - sx * sx
                if n == #levels and d > 0 then
                    local k = (n * sxy - sx * sy) / d
                    local b = (sy - k * sx) / n
                    local worst = 0
                    for j in ipairs(levels) do
                        local cmdLevel = state.commands[j]
                        worst = math.max(worst, math.abs(state.reads[role][j].sum / state.reads[role][j].n - k * cmdLevel - b))
                    end
                    local good = math.abs(k) >= FIT_MIN_SLOPE and worst <= FIT_MAX_ERROR
                    logLine(string.format("FIT %s %s(%d) k=%.5f b=%.5f worst=%.5f %s", axis, role, arg, k, b, worst,
                        good and "ok" or "NOT SETTLED"))
                    if good then
                        fit[axis] = fit[axis] or {}
                        fit[axis][role] = { arg = arg, k = k, b = b }
                    end
                end
            end
            local after = wideScan()
            if state.scanBase then
                for n = SCAN_MIN, SCAN_MAX do
                    local a, c = state.scanBase[n], after[n]
                    if a and c and math.abs(c - a) >= SCAN_EPS then
                        logLine(string.format("WIDESCAN %s arg=%d base=%.5f end=%.5f diff=%.5f", axis, n, a, c, c - a))
                    elseif DEBUG and a and c then
                        logLine(string.format("WIDESCAN %s arg=%d unchanged %.5f", axis, n, a))
                    end
                end
            end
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
        if t - (i - 1) * LEVEL_S >= LEVEL_S - READ_S then
            for role, arg in pairs(cands) do
                local value = readArg(arg)
                if value then
                    state.reads[role] = state.reads[role] or {}
                    state.reads[role][i] = state.reads[role][i] or { sum = 0, n = 0 }
                    state.reads[role][i].sum = state.reads[role][i].sum + value
                    state.reads[role][i].n = state.reads[role][i].n + 1
                end
            end
        end
        return false
    end
end

local function heldFor(now, ok, seconds)
    if not ok then
        state.okSince = nil
        return false
    end
    state.okSince = state.okSince or now
    return now - state.okSince >= seconds
end

local function ready(now)
    local lever = readArg(CANDIDATES.collective.gauge)
    local down = lever == nil or lever <= COLLECTIVE_DOWN_ARG
    if not down and now >= (state.hintAt or 0) then
        state.hintAt = now + 10
        show("waiting: lower the collective fully", 10)
    end
    return heldFor(now, down, 12)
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
        text = "wheel brake ON, PA master OFF, collective fully DOWN. Then hands and feet OFF: in 12 s the "
            .. "probe moves the controls a little for a while" },
    { name = "SWEEP_PITCH", text = "stick moves forward and back a little. Hands off", run = sweep("pitch") },
    { name = "SWEEP_ROLL", text = "stick moves left and right a little. Hands off", run = sweep("roll") },
    { name = "SWEEP_PEDALS", text = "pedals move a little. Feet off", run = sweep("pedals") },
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

local function paOn()
    local master = readArg(ARG_PA.master)
    return master ~= nil and master > 0.5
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
    return { name = "TRIM_" .. label, limit = 90,
        text = (ias <= 5 and "hold a steady hover" or ("hold level at " .. ias .. " km/h")) .. " for 8 s",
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

local function climbRun(now, t)
    local chosen = bestFit("collective")
    if not chosen then
        logLine("CLIMB skipped: no ground fit for collective")
        return true
    end
    local f = flight()
    if not state.climbing then
        if not heldFor(now, levelAt(f, 150, 20) and not guardReason(f), SETTLE_S) then
            return false
        end
        state.climbing, state.base = true, readArg(chosen.arg) or chosen.b
        state.lampsAtStart = {}
        for _, arg in ipairs(ROTOR_LAMP_CANDIDATES) do
            local v = readArg(arg)
            state.lampsAtStart[arg] = v ~= nil and v > 0.5
        end
        write("collective", (CLIMB_TARGET_ARG - chosen.b) / chosen.k)
        logLine("CLIMB raising collective toward arg " .. num(CLIMB_TARGET_ARG))
        show("climbing: the probe holds the collective up for up to " .. CLIMB_WATCH_S .. " s, and backs off "
            .. "itself if the rotor sags", 20)
        return false
    end
    local rpm, lit = rotorRpm(), nil
    for _, arg in ipairs(ROTOR_LAMP_CANDIDATES) do
        local v = readArg(arg)
        if v ~= nil and v > 0.5 and not state.lampsAtStart[arg] then
            lit = arg
        end
    end
    if not state.recovering then
        if (rpm and rpm < ROTOR_WARN_RPM) or lit then
            state.recovering, state.recoverAt = true, now
            write("collective", (state.base - chosen.b) / chosen.k)
            logLine(string.format("ROTOR_GUARD t=%.2f rotor_rpm=%s lamp_lit=%s -- lowering collective",
                now, num(rpm), tostring(lit)))
            show("rotor low: the probe is lowering the collective", 10)
            return false
        end
        if t >= CLIMB_WATCH_S then
            stopWriting()
            logLine(string.format("CLIMB done, no rotor sag seen in %.0f s", CLIMB_WATCH_S))
            return true
        end
        return false
    end
    if rpm and rpm >= ROTOR_WARN_RPM + ROTOR_RECOVER_MARGIN and not lit then
        logLine(string.format("ROTOR_GUARD recovered after %.2f s", now - state.recoverAt))
        stopWriting()
        return true
    end
    if now - state.recoverAt > CLIMB_RECOVER_TIMEOUT_S then
        logLine("ROTOR_GUARD did not recover in time, stopping the probe")
        finish("stopped: rotor did not recover, you have the controls")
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
    trim("HOVER", 0), trim("50", 50), trim("100", 100), trim("150", 150), trim("200", 200),
}
local function addSpeed(ias)
    for _, axis in ipairs(AXES) do
        AIR[#AIR + 1] = { name = "NUDGE_" .. string.upper(axis) .. "_" .. ias, limit = 60, nudges = axis,
            text = "level at " .. ias .. " km/h, ball centred, hold steady. Next: a small " .. axis .. " nudge",
            run = nudge(axis, ias) }
    end
end
addSpeed(150)
addSpeed(200)
addSpeed(100)
AIR[#AIR + 1] = { name = "CLIMB", limit = 40, nudges = "collective",
    text = "level around 150 km/h, above 300 m. The probe raises the collective and watches the rotor",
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

local function enter(newIndex, now)
    index, stageAt = newIndex, now
    local stage = stages[index]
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
    state = { name = stage.name, reads = {}, commands = {} }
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
