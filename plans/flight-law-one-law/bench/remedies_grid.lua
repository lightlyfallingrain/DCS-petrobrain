--[[
BL-B154 Stage 1, bench only (DCS World video game add-on; the "aircraft" is the
toy plant of `aircraft-layer/tests/one_law_toy.lua`, sanity only).

Scratch grid for `plans/flight-law-one-law/bench-stage1-remedies.md`: the two
named remedies together, `stick_rate_max` (/s) by `w_pitch`, against the bench
cases of plan section 6. Changes no committed constant: every setting is an
override of a copy of the profile.

Run from the repo root:
    luajit plans/flight-law-one-law/bench/remedies_grid.lua [rates] [weights]
e.g. `luajit ... "1.5,2.0" "1.0,0.6"`. Output: one tab-separated line per
setting and case.
--]]

local ROOT = "aircraft-layer/"
P = dofile(ROOT .. "dcs-export/Petrobrain/flight_profile.lua").PROFILES["Mi-24P"]
CFG = P.one_law
L = dofile(os.getenv("ONE_LAW_LUA") or (ROOT .. "dcs-export/Petrobrain/flight_law_one.lua"))
S = dofile(ROOT .. "dcs-export/Petrobrain/flight_signals.lua")
T = dofile(ROOT .. "tests/one_law_toy.lua")

local function with_cfg(over)
    local c = {}
    for k, v in pairs(CFG) do c[k] = v end
    for k, v in pairs(over) do c[k] = v end
    local p = {}
    for k, v in pairs(P) do p[k] = v end
    p.one_law = c
    return p
end

local function list(arg_s, default)
    local out = {}
    for tok in string.gmatch(arg_s or default, "[^,]+") do out[#out + 1] = tonumber(tok) end
    return out
end

local RATES = list(arg[1], "1.5,1.75,2.0,2.5")
local WEIGHTS = list(arg[2], "1.0,0.8,0.7,0.6,0.5")
local EXTRA = {}
if arg[3] then
    for k, v in string.gmatch(arg[3], "([%w_]+)=([%-%d%.]+)") do EXTRA[k] = tonumber(v) end
end

-- One run; returns the numbers every row prints. `tail_s`: the window at the
-- end over which the swing of the nose rate and the collective is read.
local function run(profile, plant, goal, duration, tail_s)
    tail_s = tail_s or 5.0
    local late_td, c_lo, c_hi, s_lo, s_hi = 0.0, math.huge, -math.huge, math.huge, -math.huge
    local q_lo, q_hi = math.huge, -math.huge
    local r = T.run_case(L, S, profile, plant, goal, duration, function(p, st, cmd)
        if p.t > duration - tail_s then
            late_td = math.max(late_td, math.abs(p.theta_dot or 0.0))
            c_lo, c_hi = math.min(c_lo, p.ck.c), math.max(c_hi, p.ck.c)
            s_lo, s_hi = math.min(s_lo, p.ck.s), math.max(s_hi, p.ck.s)
            q_lo, q_hi = math.min(q_lo, p.q), math.max(q_hi, p.q)
        end
    end)
    local p = r.plant
    return {
        hb = r.handback, hb_t = r.handback_t, left = r.min_left,
        nose_lo = p.max.theta_min, nose_hi = p.max.theta, q_max = p.max.q_abs,
        bank = p.max.bank_abs, c_max = p.max.c, c_rate = r.max_c_rate,
        s_rate = r.max_s_rate, phi_dot = r.max_phi_dot_star,
        late = late_td, c_swing = c_hi - c_lo, c_lo = c_lo, c_hi = c_hi, s_swing = s_hi - s_lo,
        q_swing = q_hi - q_lo,
    }
end

local function f(v, fmt)
    if v == nil then return "-" end
    if type(v) ~= "number" then return tostring(v) end
    if v ~= v or v == math.huge or v == -math.huge then return "-" end
    return string.format(fmt or "%.2f", v)
end

local function row(rate, w, name, res, verdict)
    print(table.concat({
        f(rate), f(w), name, verdict,
        "hb=" .. tostring(res.hb) .. (res.hb and ("@" .. f(res.hb_t, "%.1f")) or ""),
        "left=" .. f(res.left), "nose=" .. f(res.nose_lo, "%.1f") .. ".." .. f(res.nose_hi, "%.1f"),
        "qmax=" .. f(res.q_max, "%.1f"), "late=" .. f(res.late), "qsw=" .. f(res.q_swing),
        "bank=" .. f(res.bank, "%.1f"), "cmax=" .. f(res.c_max), "crate=" .. f(res.c_rate),
        "srate=" .. f(res.s_rate), "csw=" .. f(res.c_lo) .. ".." .. f(res.c_hi),
        "ssw=" .. f(res.s_swing, "%.3f"),
    }, "\t"))
end

local MEAS = { rate = 1.0 / 1.04, at_c = 0.92 }
local INF = { rate = 1.0 / 0.65, at_c = 0.96 }

local function pitch_plant(growth_s, q0, measured_path, extra)
    local pl = { v_kmh = 250, c = 0.5, sigma_const = 1.0 / growth_s, q_deg_s = q0 }
    if not measured_path then
        pl.delay_s, pl.act_tau_s = 0.024, 0.001
    end
    for k, v in pairs(extra or {}) do pl[k] = v end
    return pl
end

local function p1(g) return { v_kmh = 200, c = 0.40, growth = g } end
local function p1_goal(st, p)
    st.heading_goal_deg = (p.psi + 90) % 360
    st.rate_override_deg_s = 40.0
    st.alt_goal_m = p.h
    return st
end
local function p2(g, scale) return { v_kmh = 275, c = 0.62, growth = g, true_scale = scale } end
local function climb_goal(st, p) st.alt_goal_m = p.h + 300; return st end
local function p3(g)
    return { v_kmh = 258, c = 1.0, s = 0.42, s_ref = 0.0, c_ref = 0.3, nose_deg = -19,
        w_mps = -8.0, n0 = 1.2, growth = g,
        c_hist = function(i) return math.max(0.3, 1.0 - 0.07 * (i - 1)) end }
end

local function ok(b) return b and "pass" or "FAIL" end

for _, rate in ipairs(RATES) do
    for _, w in ipairs(WEIGHTS) do
        local over = { stick_rate_max = rate, w_pitch = w }
        for k, v in pairs(EXTRA) do over[k] = v end
        local prof = with_cfg(over)
        local r

        -- (o1) as the plan words it, and on the toy's measured delay path.
        r = run(prof, pitch_plant(0.4, 1.0, false), nil, 15.0)
        row(rate, w, "o1 0.4s 1dps plan-delay", r, ok(r.hb == nil and r.nose_hi - r.nose_lo < 5.0))
        for _, case in ipairs({ { 1.04, 1.0 }, { 1.04, 5.0 }, { 0.65, 1.0 }, { 0.65, 5.0 }, { 0.4, 1.0 } }) do
            r = run(prof, pitch_plant(case[1], case[2], true), nil, 15.0)
            row(rate, w, string.format("o1m %.2fs %ddps meas-delay", case[1], case[2]), r,
                ok(r.hb == nil and r.late < 0.5))
        end

        -- (o2)
        r = run(prof, { v_kmh = 250, c = 0.5, sigma_const = 2.5, delay_s = 0.024, act_tau_s = 0.001 },
            climb_goal, 30.0)
        row(rate, w, "o2 climb+expected", r, ok(r.hb == nil and r.nose_hi - r.nose_lo < 5.0 and r.c_rate <= 0.4 + 1e-9))

        -- (o4) P1 to P3 on both settings.
        for name, g in pairs({ meas = MEAS, inf = INF }) do
            r = run(prof, p1(g), p1_goal, 20.0)
            row(rate, w, "o4 P1 " .. name, r, ok(r.hb == nil and r.left > 0.4 and r.nose_lo >= -20 and r.nose_hi <= 20))
            r = run(prof, p2(g), climb_goal, 30.0)
            row(rate, w, "o4 P2 " .. name, r, ok(r.hb == nil and r.left > 0.4 and r.nose_lo >= -20 and r.nose_hi <= 20))
            r = run(prof, p3(g), nil, 15.0)
            row(rate, w, "o4 P3 " .. name, r, ok(r.hb == nil))
        end

        -- (o5) at 0.7 and 1.6: hold, climb, and the break of P1 (measured).
        for _, sc in ipairs({ 0.7, 1.6 }) do
            r = run(prof, { v_kmh = 250, c = 0.5, q_deg_s = 3.0, true_scale = sc }, nil, 20.0)
            row(rate, w, string.format("o5 %.1f hold", sc), r, ok(r.hb == nil and r.late < 0.5))
            -- 60 s: a 300 m climb at 8 m/s levels off at about 40 s, and the
            -- level-off itself must not be read as a wobble.
            r = run(prof, p2(nil, sc), climb_goal, 60.0)
            row(rate, w, string.format("o5 %.1f climb", sc), r, ok(r.hb == nil and r.late < 0.5))
            local pl = p1(MEAS)
            pl.true_scale = sc
            r = run(prof, pl, p1_goal, 20.0)
            row(rate, w, string.format("o5 %.1f break", sc), r, ok(r.hb == nil))
        end

        -- (o5) at 1.6 with the damping the same fit carries (-1.4 /s; Stage 0,
        -- 1.4 g: 110 to 117 deg/s^2 with -1.2 to -1.6 /s). Recorded, not a gate.
        r = run(prof, { v_kmh = 250, c = 0.5, q_deg_s = 3.0, true_scale = 1.6, sigma_const = -1.4 }, nil, 20.0)
        row(rate, w, "o5 1.6 hold, damped -1.4/s", r, ok(r.hb == nil and r.late < 0.5))

        -- (u) roll-ins.
        for _, v in ipairs({ 150, 200 }) do
            for _, bank in ipairs({ 20, 40 }) do
                r = run(prof, { v_kmh = v, c = 0.3 }, function(st, p)
                    st.heading_goal_deg = (p.psi + 120) % 360
                    if bank == 40 then st.rate_override_deg_s = 40.0 end
                    st.alt_goal_m = p.h
                    return st
                end, 12.0)
                row(rate, w, string.format("u %d km/h to %d deg", v, bank), r,
                    ok(r.hb == nil and r.bank < bank + 3.0 and r.c_rate <= 0.4 + 1e-9 and r.phi_dot <= 20.0 + 1e-9))
            end
        end
    end
end
