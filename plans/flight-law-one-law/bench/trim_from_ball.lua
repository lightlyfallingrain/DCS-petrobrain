-- Bench for plan 1.20 (8), amendment 10a: a law (ONE_LAW_LUA, default the repo one) on the repo toy (AIRCRAFT_LAYER).
-- With the candidate of candidate-amendment10a.diff applied to a copy. New keys are set here, not in the profile.
local W = (os.getenv("AIRCRAFT_LAYER") or "aircraft-layer") .. "/"
P0 = dofile(W .. "dcs-export/Petrobrain/flight_profile.lua").PROFILES["Mi-24P"]
CFG = P0.one_law
L = dofile(os.getenv("ONE_LAW_LUA") or (W .. "dcs-export/Petrobrain/flight_law_one.lua"))
S = dofile(W .. "dcs-export/Petrobrain/flight_signals.lua")
T = dofile(W .. "tests/one_law_toy.lua")

local function with_cfg(over)
    local c = {}
    for k, v in pairs(CFG) do c[k] = v end
    for k, v in pairs(over) do c[k] = v end
    local p = {}
    for k, v in pairs(P0) do p[k] = v end
    p.one_law = c
    return p
end

local BASE = { ball_per_deg_k = 5.8e-7, beta_rest_rate_deg_s = 0.5, beta_rest_ball_live_s = 0.6 }
local function cfg_of(over)
    local c = {}
    for k, v in pairs(BASE) do c[k] = v end
    for k, v in pairs(over or {}) do c[k] = v end
    return with_cfg(c)
end
local wrap = function(a) return (a + 180.0) % 360.0 - 180.0 end

local function rest7(label, kmh, rest, turn, start_rest, yaw_over, over, secs)
    local P = cfg_of(over)
    local y = {}
    for k, v in pairs(T.YAW_FIT[kmh]) do y[k] = v end
    y.rest = rest
    for k, v in pairs(yaw_over or {}) do y[k] = v end
    local goal, last, t_out, learnt = nil, 0.0, 0.0, 0.0
    local t_learnt, ball_late, swing, rest_rate = nil, 0.0, 0.0, 0.0
    local prev_rest, hist = nil, {}
    local r = T.run_case(L, S, P, { v_kmh = kmh, c = 0.0, h_m = 500.0, yaw = y }, function(st, p)
        goal = (p.yaw.psi + turn) % 360.0
        st.heading_goal_deg = goal
        if start_rest ~= nil then
            st.beta_trim = start_rest - st.beta_fn
            st.beta_rest = start_rest
        end
        return st
    end, secs or 70.0, function(p, st)
        last = wrap(p.yaw.psi - goal)
        learnt = st.beta_rest
        if math.abs(last) > 1.0 then t_out = p.t end
        if math.abs(st.beta_rest - p.yaw.rest) > 0.5 then t_learnt = p.t end
        if p.t > (secs or 70.0) - 10.0 then
            ball_late = math.max(ball_late, math.abs(p.yaw.k_ball * (p.yaw.beta - p.yaw.rest)))
        end
        if prev_rest ~= nil then
            rest_rate = math.max(rest_rate, math.abs(st.beta_rest - prev_rest) / P.one_law.step_dt_max_s)
        end
        prev_rest = st.beta_rest
        hist[#hist + 1] = { p.t, last }
        local lo, hi = math.huge, -math.huge
        for i = #hist, 1, -1 do
            if p.t - hist[i][1] > 10.0 then break end
            lo, hi = math.min(lo, hist[i][2]), math.max(hi, hist[i][2])
        end
        swing = math.max(swing, hi - lo)
    end)
    io.write(string.format(
        "%-44s nose_end %+5.2f t_in %5.1f learnt %6.3f (true %4.1f) within 0.5 from %5.1f s ball_end %.4f nose10s %4.1f hb=%s\n",
        label, last, t_out, learnt, y.rest, t_learnt or 0.0, ball_late, swing, tostring(r.handback)))
end

local OFF = { ball_per_deg_k = 0 }
local OLD = { slip_pedals = 0 }
print("-- (aq) at 150 km/h, toy k_ball 0.015; law g = 5.8e-7 x 150^2 = 0.01305")
rest7("as built (amendment 10), start 3.0", 150, 7.3, 0.0, 3.0, nil, OFF)
rest7("law of 1.19 (slip_pedals 0), start 3.0", 150, 7.3, 0.0, 3.0, nil, OLD)
rest7("law of 1.19 (slip_pedals 0), start 0.0", 150, 7.3, 0.0, 0.0, nil, OLD)
rest7("10a, start 3.0", 150, 7.3, 0.0, 3.0)
rest7("10a, start 0.0", 150, 7.3, 0.0, 0.0)
rest7("10a, start 3.0, no rate bound", 150, 7.3, 0.0, 3.0, nil, { beta_rest_rate_deg_s = 100.0 })
rest7("10a, start 0.0, no rate bound", 150, 7.3, 0.0, 0.0, nil, { beta_rest_rate_deg_s = 100.0 })
rest7("10a, start 3.0, rate 0.5", 150, 7.3, 0.0, 3.0, nil, { beta_rest_rate_deg_s = 0.5 })
rest7("10a, start 0.0, rate 0.5", 150, 7.3, 0.0, 0.0, nil, { beta_rest_rate_deg_s = 0.5 })
print("-- (ap) turns of 30 deg")
for _, rest in ipairs({ 7.3, 1.7, 0.0 }) do
    for _, turn in ipairs({ 30.0, -30.0 }) do
        rest7(string.format("10a, rest %.1f turn %+.0f", rest, turn), 150, rest, turn, nil)
    end
end
print("-- the aircraft's ball per degree against the law's 0.01305 (150 km/h, start 3.0)")
for _, kb in ipairs({ 0.0041, 0.0082, 0.011, 0.024, 0.04, 0.065 }) do
    rest7(string.format("10a, toy k_ball %.4f (x %.2f)", kb, kb / 0.01305), 150, 7.3, 0.0, 3.0, { k_ball = kb })
    rest7("   same, no rate bound", 150, 7.3, 0.0, 3.0, { k_ball = kb }, { beta_rest_rate_deg_s = 100.0 })
end
print("-- 200 and 250 km/h, start 4.3 deg wrong (law g 0.0232, 0.0363; toy 0.022, 0.039)")
rest7("as built, 200 km/h rest 1.7 start 6.0", 200, 1.7, 0.0, 6.0, nil, OFF)
rest7("10a, 200 km/h rest 1.7 start 6.0", 200, 1.7, 0.0, 6.0)
rest7("10a, 250 km/h rest 0.0 start 4.3", 250, 0.0, 0.0, 4.3)

-- The collective cycle of (bl): does the trim move in climbs and descents?
local function cyc(label, v_kmh, over, kb, bc, level_gate_off)
    local P = cfg_of(over)
    if level_gate_off then P.one_law.beta_rest_vs_mps = 1.0e9; P.one_law.beta_rest_c_still = 1.0e9 end
    local y = {}
    for k, v in pairs(T.YAW_FIT[v_kmh]) do y[k] = v end
    y.rest_of = function(v) local s = math.max(v, 150.0); return 256000.0 / (s * s) - 4.3 end
    if kb ~= nil then y.k_ball = kb end
    y.ball_c = bc
    local c0 = ({ [150] = 0.0, [200] = 0.0, [250] = 0.3 })[v_kmh]
    local h0, goal, hist = nil, nil, {}
    local worst, swing, ball, t_lo, t_hi = 0.0, 0.0, 0.0, math.huge, -math.huge
    local r = T.run_case(L, S, P, { v_kmh = v_kmh, c = c0, h_m = 500.0, yaw = y },
        function(st, p)
            goal, h0 = p.yaw.psi, p.h
            return st
        end, 80.0, function(p, st, cmd)
            st.alt_goal_m = h0 + ((math.floor(p.t / 10.0) % 2 == 1) and 40.0 or 0.0)
            local e = wrap(p.yaw.psi - goal)
            worst = math.max(worst, math.abs(e))
            hist[#hist + 1] = { p.t, e }
            local lo, hi = math.huge, -math.huge
            for i = #hist, 1, -1 do
                if p.t - hist[i][1] > 10.0 then break end
                lo, hi = math.min(lo, hist[i][2]), math.max(hi, hist[i][2])
            end
            swing = math.max(swing, hi - lo)
            local m = T.measured(p, S.new(), P)
            ball = math.max(ball, math.abs(m.ball - P.ball_centre))
            t_lo, t_hi = math.min(t_lo, st.beta_trim), math.max(t_hi, st.beta_trim)
        end)
    io.write(string.format("%-58s nose worst %4.1f nose10s %4.1f ball_max %.3f trim %+.2f..%+.2f hb=%s\n",
        label, worst, swing, ball, t_lo, t_hi, tostring(r.handback)))
end
print("-- (bl) collective cycle, 40 m up and back every 10 s, card 8's ball")
cyc("150 as built (amendment 10)", 150, OFF, 0.0082, 0.058)
cyc("150 10a", 150, nil, 0.0082, 0.058)
cyc("150 10a WITHOUT D10-7's level gate (counterfactual)", 150, nil, 0.0082, 0.058, true)
cyc("200 10a", 200, nil, 0.022, 0.048)
cyc("250 10a", 250, nil, nil, nil)

-- One-step loop: a ball that stands still off its centre while the pedals hold the sideslip at rest.
local function frozen(label, over, secs)
    local P = cfg_of(over)
    local sig = { ctl = { pitch = 0.05, roll = -0.02, collective = -0.40, pedals = 0.10 }, q_dot = 0.0, p_dot = 0.0,
        r_dot = 0.0, a_u_lift = 0.0, load = 1.0, aoa = -0.7, rpm = 95.0, rpm_rate = 0.0, eng = 92.0 }
    local function m(beta, ball)
        return { pitch_deg = -0.7, bank_deg = 0.0, psi_deg = 10.0, ias_mps = 150.0 / 3.6, v_t_mps = 150.0 / 3.6,
            w_mps = 0.0, h_m = 500.0, asl_m = 600.0, asl_valid = true, ias_valid = true, bank_valid = true,
            p_deg_s = 0.0, q_deg_s = 0.0, r_deg_s = 0.0, a_f = 0.0, a_r = 0.0, a_u = 0.0, theta_dot_deg_s = 0.0,
            phi_dot_deg_s = 0.0, psi_dot_deg_s = 0.0, phi_bar = 0.0, ball = ball, sig = sig,
            sideslip_deg = beta, sideslip_valid = true }
    end
    local st = L.init_at_take(m(7.08, P.ball_centre), T.LIMITS, { pitch = 0.05, roll = -0.02, collective = 0.40, pedals = 0.10 }, nil, P)
    local t0 = st.beta_trim
    local n = math.floor(secs / 0.038)
    for i = 1, n do
        -- the pedals hold the sideslip at the law's rest; the ball stands at 0.125 (card 8), with one live
        -- step first so the reading has been seen to change.
        local ball = (i == 1) and (P.ball_centre + 0.094) or (P.ball_centre + 0.095)
        st = L.update(st, 0.038, m(st.beta_rest, ball), T.LIMITS, P)
    end
    io.write(string.format("%-58s trim moved %+.3f deg in %.0f s\n", label, st.beta_trim - t0, secs))
end
print("-- a ball standing still 0.095 off centre (card 8: 9.5 s, 27 s), the sideslip held at rest")
frozen("10a, 27 s", nil, 27.0)
frozen("10a without the live check, 27 s", { beta_rest_ball_live_s = 0.0 }, 27.0)
frozen("10a without live check or rate bound, 27 s", { beta_rest_ball_live_s = 0.0, beta_rest_rate_deg_s = 100.0 }, 27.0)
