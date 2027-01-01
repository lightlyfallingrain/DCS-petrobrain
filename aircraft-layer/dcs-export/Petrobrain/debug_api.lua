--[[
Petrobrain / debug_api -- a testing aid, not normal-flight behaviour.
Video game add-on context: the simulated Mi-24P in DCS World; nothing
here controls real hardware.

The user asked for: *"Aircraft and/or body layer to expose API for
debugging, when command line arg is present. Allow sending control
commands to direct - heading, alt, speed - change rates - individiual
control movemnets Read back - telemetry - contorl postions - whatever
else is needed"*; it may take the controls *"When debug flag is on and a
mission has started (mission time >1s)"*.

Off unless `Scripts\aircraft_layer_debug_api.flag` exists when this
module loads (checked once, not spent: it stays on for every mission
while the file is there). Without it every entry point is a no-op and
the two ops below are refused.

Three things, all reached through the collector's `--debug-api`
endpoints:

- **Flight trace forwarding** (`forward_trace`): every estimator-step
  trace line `flight_control.lua` formats also goes to the collector as
  `{"ft": "<line>"}`, so the trace can be read over the LAN instead of
  only from the Windows log file.
- **`debug_pulse` op**: one control (`pitch`/`roll`/`pedals`/
  `collective`) offset by `offset` for `hold_s`, added on top of what
  the law writes, after its output stage -- the law keeps flying
  underneath and does not know. Only while Petrovich has the controls
  in mode 1 (this is called only from that write path) and only from
  mission time 1 s. Ends early, for good, below `min_agl_m` (default
  100 m; the caller's own guard against its own mistakes, not a cap the
  user set). A new pulse replaces the running one. The written value is
  still clamped to the control's travel by `write_outputs`.
  **Departs on purpose** from body-layer's "no LAN message carries a
  flight-axis value" invariant: the user asked for single control
  movements, and only behind this flag.
- **`debug_hold` op** (hand-flown items such as "stick held", a raise
  "over about 4 s"): one control written at an absolute `value` (-1..1)
  for `hold_s`, reached from where it stands in a straight line over
  `ramp_s`; the law's output on that control is ignored meanwhile. Holds
  on different controls run side by side; a new hold on a held control
  starts from where the old one stood. When it ends the law has that
  control again. Same mission-time and floor rules as a pulse; the floor
  ends every hold and the pulse at once. `debug_release` ends them all.
  **Hand-back ramp**: a hold, a floor stop and a release all hand back
  over `release_s` (default 1 s): the written value moves from where the
  hold left it to the law's own output of each frame in a straight line,
  then the law has the control alone (an instant hand-back jumps to the
  law's wound-up output and jolts the aircraft, twice into an upset in
  flight).
- **`debug_profile` op**: sets one existing numeric key of
  `flight_profile.ACTIVE` (the law's gains, rates and limits) to a
  finite number, for experiments; `{"reset": true}` restores every
  changed key. Changed keys are restored at `LuaExportStop` too, so a
  change never outlives the mission it was made in. A key `one_law__NAME`
  sets `NAME` in the one law's own block: only the names in
  `ONE_LAW_KEYS`, each inside its bounds; and the names in
  `ONE_LAW_SHARED_KEYS`, which are the profile's own top-level values,
  bounded the same way.

Every op answers on the collector feed as `{"dbg_ack": "<text>"}` so the
caller can see whether it was taken and why not.
--]]

local M = {}

local PULSE_AXES = { pitch = true, roll = true, pedals = true, collective = true }
local MIN_MISSION_T_S = 1.0
local DEFAULT_MIN_AGL_M = 100.0
local MAX_HOLD_S = 60.0
local DEFAULT_RELEASE_S = 1.0

local function finite(v)
    return type(v) == "number" and v == v and v ~= math.huge and v ~= -math.huge
end

local enabled_ok, enabled_check = pcall(function()
    local f = io.open(lfs.writedir() .. "Scripts\\aircraft_layer_debug_api.flag", "r")
    if f == nil then
        return false
    end
    f:close()
    return true
end)
M.ENABLED = enabled_ok and enabled_check == true

local pulse = nil          -- { axis, offset, until_t, min_agl_m }
-- axis -> { to, ramp_s, hold_s, min_agl_m, release_s, from, start_t, until_t,
--           current, release_t0, held }
-- (`from`/`start_t`/`until_t` set on the first law frame that applies it)
local holds = {}
local profile_saved = {}   -- key -> original value, for reset

local function send_line(line)
    if client == nil then
        return
    end
    local ok, err = client:send(line .. "\n")
    if not ok then
        debug_log("debug-api send failed: " .. tostring(err))
        client:close()
        client = nil
    end
end

local function ack(text)
    send_line('{"dbg_ack":' .. json_escape_string(text) .. '}')
    debug_log("debug-api: " .. text)
end

function M.forward_trace(line)
    if not M.ENABLED then
        return
    end
    send_line('{"ft":' .. json_escape_string(line) .. '}')
end

function M.handle_pulse_command(data, t)
    if not M.ENABLED then
        return
    end
    local axis = extract_json_string_field(data, "axis")
    local offset = extract_json_number_field(data, "offset")
    local hold_s = extract_json_number_field(data, "hold_s")
    local min_agl_m = extract_json_number_field(data, "min_agl_m")
    if min_agl_m == nil then
        min_agl_m = DEFAULT_MIN_AGL_M
    end
    if not finite(t) or t < MIN_MISSION_T_S then
        ack("pulse refused: mission time under 1 s")
        return
    end
    if axis == nil or not PULSE_AXES[axis] then
        ack("pulse refused: axis must be pitch, roll, pedals or collective")
        return
    end
    if not finite(offset) or offset < -2.0 or offset > 2.0 then
        ack("pulse refused: offset must be a number from -2 to 2")
        return
    end
    if not finite(hold_s) or hold_s <= 0.0 or hold_s > MAX_HOLD_S then
        ack("pulse refused: hold_s must be over 0 and at most 60")
        return
    end
    if not finite(min_agl_m) or min_agl_m < 0.0 then
        ack("pulse refused: min_agl_m must be a number, 0 or more")
        return
    end
    pulse = { axis = axis, offset = offset, until_t = t + hold_s, min_agl_m = min_agl_m }
    ack(string.format("pulse taken: %s %+.3f for %.2f s at t=%.3f, ends below %.0f m AGL",
        axis, offset, hold_s, t, min_agl_m))
end

-- Called from `flight_control.lua`'s mode-1 write path, every live law
-- frame, after the law's output stage. Returns axis, offset while a
-- pulse runs, else nil.
function M.pulse_offset(t, agl_m)
    if not M.ENABLED or pulse == nil then
        return nil
    end
    if not finite(t) or t >= pulse.until_t then
        ack(string.format("pulse ended: %s at t=%.3f", pulse.axis, t or -1))
        pulse = nil
        return nil
    end
    if finite(agl_m) and agl_m < pulse.min_agl_m then
        ack(string.format("pulse ended early: %.0f m AGL is under %.0f m at t=%.3f",
            agl_m, pulse.min_agl_m, t))
        pulse = nil
        return nil
    end
    return pulse.axis, pulse.offset
end

function M.handle_hold_command(data, t)
    if not M.ENABLED then
        return
    end
    local axis = extract_json_string_field(data, "axis")
    local value = extract_json_number_field(data, "value")
    local ramp_s = extract_json_number_field(data, "ramp_s") or 0.0
    local hold_s = extract_json_number_field(data, "hold_s")
    local min_agl_m = extract_json_number_field(data, "min_agl_m") or DEFAULT_MIN_AGL_M
    local release_s = extract_json_number_field(data, "release_s") or DEFAULT_RELEASE_S
    if not finite(t) or t < MIN_MISSION_T_S then
        ack("hold refused: mission time under 1 s")
        return
    end
    if axis == nil or not PULSE_AXES[axis] then
        ack("hold refused: axis must be pitch, roll, pedals or collective")
        return
    end
    if not finite(value) or value < -1.0 or value > 1.0 then
        ack("hold refused: value must be a number from -1 to 1")
        return
    end
    if not finite(ramp_s) or ramp_s < 0.0 or ramp_s > 30.0 then
        ack("hold refused: ramp_s must be 0 to 30")
        return
    end
    if not finite(hold_s) or hold_s <= 0.0 or hold_s > MAX_HOLD_S then
        ack("hold refused: hold_s must be over 0 and at most 60")
        return
    end
    if not finite(min_agl_m) or min_agl_m < 0.0 then
        ack("hold refused: min_agl_m must be a number, 0 or more")
        return
    end
    if not finite(release_s) or release_s < 0.0 or release_s > 10.0 then
        ack("hold refused: release_s must be 0 to 10")
        return
    end
    local old = holds[axis]
    holds[axis] = {
        to = value, ramp_s = ramp_s, hold_s = hold_s, min_agl_m = min_agl_m,
        release_s = release_s,
        from = old ~= nil and old.current or nil,
    }
    ack(string.format("hold taken: %s to %+.3f over %.2f s, for %.2f s, at t=%.3f, ends below %.0f m AGL",
        axis, value, ramp_s, hold_s, t, min_agl_m))
end

function M.handle_release_command(_data, t)
    if not M.ENABLED then
        return
    end
    local n = 0
    for _, h in pairs(holds) do
        n = n + 1
        h.release_now = true
    end
    local had_pulse = pulse ~= nil
    pulse = nil
    ack(string.format("released: %d holds handing back%s at t=%.3f", n, had_pulse and ", the pulse ended" or "", t or -1))
end

-- Called from `flight_control.lua`'s mode-1 write path every live law
-- frame, after the law's output stage: holds replace their control's
-- command, then the pulse is added. Mutates `command`.
function M.apply(t, agl_m, command)
    if not M.ENABLED then
        return
    end
    if not finite(t) then
        return
    end
    local floor = nil
    for _, h in pairs(holds) do
        if floor == nil or h.min_agl_m > floor then floor = h.min_agl_m end
    end
    if pulse ~= nil and (floor == nil or pulse.min_agl_m > floor) then floor = pulse.min_agl_m end
    if floor ~= nil and finite(agl_m) and agl_m < floor then
        ack(string.format("all ended early: %.0f m AGL is under %.0f m at t=%.3f, handing back", agl_m, floor, t))
        for _, h in pairs(holds) do
            h.release_now = true
            h.min_agl_m = 0.0
        end
        pulse = nil
    end
    for axis, h in pairs(holds) do
        if h.start_t == nil then
            h.start_t = t
            h.until_t = t + h.hold_s
            if h.from == nil then
                h.from = command[axis]
            end
            if not finite(h.from) then
                h.from = h.to
            end
        end
        if h.release_t0 == nil and (h.release_now or t >= h.until_t) then
            h.release_t0 = t
            h.held = h.current or h.from
            h.min_agl_m = 0.0
        end
        if h.release_t0 ~= nil then
            local k = 1.0
            if h.release_s > 0.0 then
                k = (t - h.release_t0) / h.release_s
            end
            if k >= 1.0 or not finite(command[axis]) then
                ack(string.format("hold ended: %s at t=%.3f, back to the law", axis, t))
                holds[axis] = nil
            else
                h.current = h.held + (command[axis] - h.held) * k
                command[axis] = h.current
            end
        else
            local k = 1.0
            if h.ramp_s > 0.0 then
                k = math.min(1.0, (t - h.start_t) / h.ramp_s)
            end
            h.current = h.from + (h.to - h.from) * k
            command[axis] = h.current
        end
    end
    local axis, off = M.pulse_offset(t, agl_m)
    if axis ~= nil and finite(command[axis]) and finite(off) then
        command[axis] = command[axis] + off
    end
end

-- For the trace: the held controls as `axis:value;...`, or nil.
function M.hold_state()
    local parts = {}
    for _, axis in ipairs({ "pitch", "roll", "pedals", "collective" }) do
        local h = holds[axis]
        if h ~= nil and h.current ~= nil then
            parts[#parts + 1] = string.format("%s:%.3f", axis, h.current)
        end
    end
    if #parts == 0 then
        return nil
    end
    return table.concat(parts, ";")
end

-- For the trace: the running pulse, or nil.
function M.pulse_state()
    if pulse == nil then
        return nil, nil
    end
    return pulse.axis, pulse.offset
end

-- The one law's settings (`profile.one_law`) that may be set in flight with
-- a key `one_law__NAME`: only these, each inside its sane range
-- (`plans/flight-law-one-law/plan.md`). `k_ball_pedal`'s range is a first
-- cut; the pedals' own 0.8 /s bound applies on top. `turn_ped_scale`,
-- `bank_lead_share`, `lift_per_vs_scale`, `accel_age_s` and
-- `speed_trail_s` reach 0, which is off; `speed_accel_cap_mps2` tops out
-- at 1.4. A card changes `accel_age_s` and `speed_trail_s` only in a hold.
local ONE_LAW_KEYS = {
    k_rate_pitch = { 1.0, 2.5 },
    k_rate = { 2.0, 6.0 },
    stick_rate_max = { 1.0, 2.0 },
    w_pitch = { 0.3, 1.5 },
    w_roll = { 0.3, 1.5 },
    gen_end_share = { 1.0, 4.0 },
    lead_wait_from = { 0.5, 0.9 },
    k_ball_pedal = { 0.1, 1.0 },
    rho_d_scale = { 0.5, 2.0 },
    beta_rest_tau_s = { 3.0, 10.0 },
    turn_ped_scale = { 0.0, 1.5 },
    turn_ped_lead_s = { 0.0, 1.5 },
    bank_lead_share = { 0.0, 1.5 },
    beta_rest_ball = { 0.005, 0.05 },
    -- BL-21 stage 3: raised from 1.4 to 2.4 for the Mi-8's own pace (the
    -- Mi-24P's carried default, 1.4, is still inside the range).
    speed_accel_cap_mps2 = { 0.5, 2.4 },
    lead_height_m = { 2.0, 10.0 },
    lift_per_vs_scale = { 0.0, 2.0 },
    lift_ahead_s = { 0.0, 0.8 },
    accel_age_s = { 0.0, 0.4 },
    speed_trail_s = { 0.0, 2.0 },
    -- Ground ahead: its three values.
    ground_rise_share = { 0.25, 1.0 },
    ground_rate_ahead_s = { 0.5, 4.0 },
    ground_need_lag_s = { 0.0, 2.0 },
    -- Ground toward the performance end: its slowing pace and time; the
    -- pedals' two gains (both 0 is the ball loop).
    -- `climb_sane_max_mps` is a sane-values ceiling, not a value to fly
    -- with, so it is not here.
    -- Widened to 3.5 by BL-21 stage 3: the Mi-8MT's own shipped 3.0 (the
    -- user's ~8 s per 50 km/h pace, point 4/9) is above the Mi-24P-fitted
    -- 2.5 ceiling.
    perf_slow_accel_mps2 = { 0.8, 3.5 },
    ground_slow_time_s = { 5.0, 20.0 },
    -- The start out of the hover; a profile without the value refuses it.
    hover_out_accel_mps2 = { 0.8, 3.0 },
    run_out_accel_mps2 = { 1.0, 3.5 },
    -- Firm slowing; the same. The end's value only softens it: over about
    -- 1.2 the jerk limit shapes the end.
    slow_run_accel_mps2 = { 0.8, 3.5 },
    slow_end_accel_mps2 = { 0.5, 1.7 },
    -- How fast a speed run is shed when the order turns round; the same.
    speed_turn_jerk_mps3 = { 1.0, 3.0 },
    -- The climb kept while the speed comes first; the same.
    speed_first_climb_mps = { 0.5, 3.0 },
    -- How far ahead of the speed flown the ground is read; the same.
    ground_speed_ahead_s = { 0.0, 20.0 },
    -- The sink a slowing may have over its bound by speed; the same.
    sink_speed_tol_mps = { 0.0, 1.0 },
    k_slip_pedal = { 0.0, 0.03 },
    k_slip_pedal_p = { 0.0, 0.03 },
    -- The best-climb speed (the slowest the ground holds him to) and the
    -- lift's span, each in its in-flight range.
    best_climb_kmh = { 60.0, 150.0 },
    lift_span_mps = { 0.5, 4.0 },
    -- Slow flight: the pedal line, the speed-up for control, the hover
    -- turn's acceleration, and the testing aid `ped_stop_test` (the right
    -- stop read nearer than learnt; a take sets it back to 0).
    k_ped = { 2.0, 8.0 },
    ped_fade_to_kmh = { 70.0, 100.0 },
    yaw_out_s = { 0.5, 2.0 },
    yaw_out_heading_deg = { 3.0, 10.0 },
    yaw_up_accel_mps2 = { 1.0, 2.5 },
    hover_yaw_accel_deg_s2 = { 2.0, 8.0 },
    ped_stop_test = { 0.0, 0.15 },
    -- The fast clauses' time and the pedal margin the floor may spend.
    yaw_out_fast_s = { 0.0, 1.0 },
    ped_margin_floor = { 0.0, 0.05 },
    -- Breaks: the break's own clearance, loss, arrest and spare switch,
    -- and the testing aid `lift_short_test` (the collective's top read
    -- lower, provoking a power shortage; a take sets it back to 0).
    break_clear_agl_m = { 50.0, 200.0 },
    break_loss_max_m = { 50.0, 200.0 },
    break_arrest_mps2 = { 0.5, 3.0 },
    break_spare = { 0, 1 },
    lift_short_test = { 0.0, 0.4 },
    -- The torque line; a profile without one refuses both. `k_tq` tops out
    -- before the gauge's 0.2 s lag makes the collective hunt.
    tq_zero_pct = { 80.0, 99.0 },
    k_tq = { 0.01, 0.06 },
}

-- The values the one law reads from the profile's own top level that a
-- card sets in flight. The height row's climb:
-- `one_law__routine_climb_rate_mps` names `profile.routine_climb_rate_mps`.
-- It is one number with several readers: the height plan's climb, the
-- ground line and the floor's line, the speed the ground allows and the
-- routine end of the climb bound all move with it. Bounds, a first cut:
-- 4 m/s is half the shipped 8; 15 m/s is above the 8.5 to 10.5 m/s flown
-- (sortie 10) and under `climb_sane_max_mps` 25.
local ONE_LAW_SHARED_KEYS = {
    routine_climb_rate_mps = { 4.0, 15.0 },
    -- The height row's sink from `routine_descent_full_ias_kmh` up.
    routine_descent_rate_mps = { 3.0, 10.0 },
    -- The hover yaw loop and drift hold, which the one law reads near
    -- hover. Bounds, first cuts: a third to three times the shipped 0.03
    -- and 0.3.
    k_yaw_rate_i = { 0.01, 0.09 },
    k_drift_hold = { 0.1, 0.9 },
}

-- The table and field a profile key names: `one_law__NAME` is
-- `profile.one_law.NAME`, any other key the profile's own field.
local function profile_slot(profile, key)
    local sub = string.match(key, "^one_law__([%a_][%w_]*)$")
    if sub ~= nil then
        if ONE_LAW_SHARED_KEYS[sub] ~= nil then
            return profile, sub, ONE_LAW_SHARED_KEYS[sub]
        end
        return profile.one_law, sub, ONE_LAW_KEYS[sub]
    end
    return profile, key
end

local function restore_profile()
    local profile = flight_profile ~= nil and flight_profile.ACTIVE or nil
    if profile == nil then
        profile_saved = {}
        return 0
    end
    local n = 0
    for key, value in pairs(profile_saved) do
        local tbl, field = profile_slot(profile, key)
        if tbl ~= nil then
            tbl[field] = value
        end
        n = n + 1
    end
    profile_saved = {}
    return n
end

function M.handle_profile_command(data, t)
    if not M.ENABLED then
        return
    end
    if string.find(data, '"reset"%s*:%s*true') then
        local n = restore_profile()
        ack(string.format("profile reset: %d keys restored", n))
        return
    end
    local key = extract_json_string_field(data, "key")
    local value = extract_json_number_field(data, "value")
    local profile = flight_profile ~= nil and flight_profile.ACTIVE or nil
    if profile == nil then
        ack("profile refused: no flight profile loaded")
        return
    end
    if key == nil or not string.match(key, "^[%a_][%w_]*$") then
        ack("profile refused: key must be a plain name")
        return
    end
    local tbl, field, bounds = profile_slot(profile, key)
    if field ~= key then
        if tbl == nil or bounds == nil then
            ack("profile refused: " .. key .. " is not a settable one-law setting")
            return
        end
        if not finite(value) or value < bounds[1] or value > bounds[2] then
            ack(string.format("profile refused: %s must be from %s to %s",
                key, tostring(bounds[1]), tostring(bounds[2])))
            return
        end
    end
    if type(tbl[field]) ~= "number" then
        ack("profile refused: " .. key .. " is not a number setting of the active profile")
        return
    end
    if not finite(value) then
        ack("profile refused: value must be a finite number")
        return
    end
    if profile_saved[key] == nil then
        profile_saved[key] = tbl[field]
    end
    local old = tbl[field]
    tbl[field] = value
    ack(string.format("profile set: %s %s -> %s at t=%.3f (original %s)",
        key, tostring(old), tostring(value), t or -1, tostring(profile_saved[key])))
end

-- `LuaExportStop`: nothing outlives its mission.
function M.on_stop()
    pulse = nil
    holds = {}
    restore_profile()
end

return M
