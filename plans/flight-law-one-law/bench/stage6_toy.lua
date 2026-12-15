-- BL-B154 Stage 6 (plan 1.23, 2026-12-08): the 250 to 280 km/h cases on the toy plant.
-- DCS World video game add-on; the toy is a crude stand-in for the simulated Mi-24P, sanity only.
-- A plan-level bench, not the law and not a test. Run from the repo root:
--   luajit plans/flight-law-one-law/bench/stage6_toy.lua "$PWD"
-- Prints, per case and per growth setting of test (o4): hand-back, speed range, the speed goal
-- flown and stored, height change, the nose's largest move from its start, the largest pitch
-- rate, the collective's range and fastest written rate, control left's lowest, the vertical
-- speed's range, the rotor's lowest, the time the speed first read 281 km/h or less, the
-- largest nose rate asked, and `in_band_speed` at the end.
local ROOT = arg[1]
local D = ROOT .. "/aircraft-layer/dcs-export/Petrobrain/"
P = dofile(D .. "flight_profile.lua").PROFILES["Mi-24P"]
CFG = P.one_law
L = dofile(D .. "flight_law_one.lua")
S = dofile(D .. "flight_signals.lua")
T = dofile(ROOT .. "/aircraft-layer/tests/one_law_toy.lua")

local SETTINGS = {
    measured = { rate = 1.0 / 1.04, at_c = 0.92 },
    inferred = { rate = 1.0 / 0.65, at_c = 0.96 },
}

local function run(name, opts, goal, dur)
    for _, sname in ipairs({ "measured", "inferred" }) do
        local o = {}
        for k, v in pairs(opts) do o[k] = v end
        o.growth = SETTINGS[sname]
        local vmin, vmax, hmin, hmax = math.huge, -math.huge, math.huge, -math.huge
        local th0, dth, cmin, t280, goalmax, stall_min = nil, 0.0, math.huge, nil, -math.huge, math.huge
        local qmax, wmax, wmin, rpm_min = 0.0, -math.huge, math.huge, math.huge
        local h0
        local r = T.run_case(L, S, P, o, goal, dur, function(p, st, cmd)
            local v = p.V * 3.6
            h0 = h0 or p.h
            th0 = th0 or p.theta
            vmin, vmax = math.min(vmin, v), math.max(vmax, v)
            hmin, hmax = math.min(hmin, p.h - h0), math.max(hmax, p.h - h0)
            dth = math.max(dth, math.abs(p.theta - th0))
            cmin = math.min(cmin, cmd.c)
            qmax = math.max(qmax, math.abs(p.q))
            wmax, wmin = math.max(wmax, p.w), math.min(wmin, p.w)
            rpm_min = math.min(rpm_min, p.rpm)
            if st.speed_goal_flown_mps then goalmax = math.max(goalmax, st.speed_goal_flown_mps * 3.6) end
            if t280 == nil and v <= 281.0 then t280 = p.t end
            local lines = st.dbg_lines
            if type(lines) == "table" and lines.stall then stall_min = math.min(stall_min, lines.stall) end
        end)
        local p = r.plant
        print(string.format(
            "%-26s %-8s hb=%s V %.1f..%.1f end %.1f | goal flown max %.1f stored %.1f | dh %.1f..%.1f end %.1f | nose move %.2f q %.2f | c %.2f..%.2f rate %.2f | left %.2f | w %.1f..%.1f | rpm %.1f | t<=281 %s | nose rate asked %.2f | band %s",
            name, sname, tostring(r.handback), vmin, vmax, p.V * 3.6, goalmax, r.state.speed_goal_mps * 3.6,
            hmin, hmax, p.h - h0, dth, qmax, cmin, p.max.c, r.max_c_rate, r.min_left, wmin, wmax, rpm_min,
            tostring(t280), r.max_theta_dot_star, tostring(r.state.in_band_speed)))
    end
end


local C = { [200] = 0.37, [250] = 0.50, [260] = 0.55, [270] = 0.60, [280] = 0.66 }
for _, v in ipairs({ 260, 270, 280 }) do
    run("hold " .. v .. ", 60 s", { v_kmh = v, c = C[v] }, nil, 60.0)
end
run("take at 290 level", { v_kmh = 290, c = 0.70 }, nil, 40.0)
run("take at 300 level", { v_kmh = 300, c = 0.75 }, nil, 40.0)
run("take at 290, c 0.90", { v_kmh = 290, c = 0.90 }, nil, 40.0)
for _, v in ipairs({ 200, 250, 260, 270, 280 }) do
    run(v .. ": altitude +100", { v_kmh = v, c = C[v] }, function(st, p) st.alt_goal_m = p.h + 100; return st end, 60.0)
    run(v .. ": altitude -100", { v_kmh = v, c = C[v] }, function(st, p) st.alt_goal_m = p.h - 100; return st end, 60.0)
end
run("270: altitude +20", { v_kmh = 270, c = 0.60 }, function(st, p) st.alt_goal_m = p.h + 20; return st end, 40.0)
run("280: altitude -300", { v_kmh = 280, c = 0.66 }, function(st, p) st.alt_goal_m = p.h - 300; return st end, 80.0)
run("250 -> speed 280", { v_kmh = 250, c = 0.50 }, function(st, p) st.speed_goal_mps = 280 / 3.6; return st end, 60.0)
run("250 -> speed 290 stored", { v_kmh = 250, c = 0.50 }, function(st, p) st.speed_goal_mps = 290 / 3.6; return st end, 60.0)
run("280 -> speed 250", { v_kmh = 280, c = 0.66 }, function(st, p) st.speed_goal_mps = 250 / 3.6; return st end, 60.0)
run("270: 90 deg turn", { v_kmh = 270, c = 0.60 }, function(st, p) st.heading_goal_deg = (p.psi + 90) % 360; return st end, 60.0)
