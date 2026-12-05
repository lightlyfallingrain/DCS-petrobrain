--[[
BL-B154 Stage 1, bench only (DCS World video game add-on; toy plant, sanity
only). Margins of one setting of the pitch loop, for
`plans/flight-law-one-law/bench-stage1-remedies.md`. Overrides a copy of the
profile; changes no committed constant.

    luajit plans/flight-law-one-law/bench/margins.lua "stick_rate_max=1.5 w_pitch=1.0 k_rate=4"

Prints, on the toy's measured delay path (one step, 0.09 s lag, 2 steps):
- the window of the stick's true effect (times the assumed) that holds, on a
  neutral nose and on the measured 1.04 s growth;
- the fastest growth time held after a 1 deg/s and a 5 deg/s nose kick;
- what a 5 deg/s kick does on a neutral nose (largest nose movement, time to
  settle inside 0.2 deg/s);
- (u)'s bank overshoot and (t)-like stick use on a break roll-in.
"Holds" = no hand-back and the nose rate under 0.5 deg/s over the last 5 s.
--]]

local ROOT = "aircraft-layer/"
P = dofile(ROOT .. "dcs-export/Petrobrain/flight_profile.lua").PROFILES["Mi-24P"]
CFG = P.one_law
L = dofile(os.getenv("ONE_LAW_LUA") or (ROOT .. "dcs-export/Petrobrain/flight_law_one.lua"))
S = dofile(ROOT .. "dcs-export/Petrobrain/flight_signals.lua")
T = dofile(ROOT .. "tests/one_law_toy.lua")

local over = {}
for k, v in string.gmatch(arg[1] or "", "([%w_]+)=([%-%d%.]+)") do over[k] = tonumber(v) end
local c = {}
for k, v in pairs(CFG) do c[k] = v end
for k, v in pairs(over) do c[k] = v end
local prof = {}
for k, v in pairs(P) do prof[k] = v end
prof.one_law = c

local function holds(plant, duration)
    local late = 0.0
    local r = T.run_case(L, S, prof, plant, nil, duration, function(p)
        if p.t > duration - 5.0 then late = math.max(late, math.abs(p.theta_dot or 0.0)) end
    end)
    return r.handback == nil and late < 0.5, r
end

local function window(sigma_const)
    local lo, hi = nil, nil
    for i = 3, 30 do
        local sc = i / 10.0
        if holds({ v_kmh = 250, c = 0.5, q_deg_s = 3.0, true_scale = sc, sigma_const = sigma_const }, 20.0) then
            lo = lo or sc
            hi = sc
        elseif lo ~= nil then
            break
        end
    end
    return lo, hi
end

local function fastest(q0, plan_delay)
    local best = nil
    for _, g in ipairs({ 1.04, 0.9, 0.8, 0.7, 0.65, 0.6, 0.55, 0.5, 0.45, 0.4, 0.35, 0.3 }) do
        local pl = { v_kmh = 250, c = 0.5, sigma_const = 1.0 / g, q_deg_s = q0 }
        if plan_delay then pl.delay_s, pl.act_tau_s = 0.024, 0.001 end
        if holds(pl, 15.0) then best = g else break end
    end
    return best
end

local function fmt(v) return v and string.format("%.2f", v) or "none" end

local lo, hi = window(nil)
print("setting", arg[1] or "(committed)")
print("true-effect window, neutral nose", fmt(lo) .. " to " .. fmt(hi))
lo, hi = window(1.0 / 1.04)
print("true-effect window, 1.04 s growth", fmt(lo) .. " to " .. fmt(hi))
print("fastest growth held, 1 deg/s kick, measured delay (s)", fmt(fastest(1.0, false)))
print("fastest growth held, 5 deg/s kick, measured delay (s)", fmt(fastest(5.0, false)))
print("fastest growth held, 1 deg/s kick, plan's 0.10 s delay (s)", fmt(fastest(1.0, true)))

-- A 5 deg/s kick on a neutral nose.
do
    local theta0, dev, settle = nil, 0.0, 0.0
    T.run_case(L, S, prof, { v_kmh = 250, c = 0.5, q_deg_s = 5.0 }, nil, 15.0, function(p)
        theta0 = theta0 or p.theta
        dev = math.max(dev, math.abs(p.theta - theta0))
        if math.abs(p.theta_dot or 0.0) > 0.2 then settle = p.t end
    end)
    print("5 deg/s kick, neutral nose: largest nose movement (deg), settled by (s)", fmt(dev), fmt(settle))
end

-- Roll-ins: bank overshoot and the largest stick rates.
for _, case in ipairs({ { 150, 20 }, { 150, 40 }, { 200, 20 }, { 200, 40 } }) do
    local v, bank = case[1], case[2]
    local t_bank = nil
    local r = T.run_case(L, S, prof, { v_kmh = v, c = 0.3 }, function(st, p)
        st.heading_goal_deg = (p.psi + 120) % 360
        if bank == 40 then st.rate_override_deg_s = 40.0 end
        st.alt_goal_m = p.h
        return st
    end, 12.0, function(p)
        if t_bank == nil and math.abs(p.phi) >= 0.9 * bank then t_bank = p.t end
    end)
    print(string.format("roll-in %d km/h to %d deg: bank max (deg), time to 90 %% (s), roll stick max (/s)", v, bank),
        fmt(r.plant.max.bank_abs), fmt(t_bank), fmt(r.max_l_rate))
end
