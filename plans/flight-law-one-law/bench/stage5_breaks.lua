-- BL-B154 Stage 5 (plan 1.27, D16-0, amendment 16): the base table for a 90 deg break, law
-- unchanged. DCS World video game add-on; the toy is a crude stand-in for the simulated Mi-24P,
-- sanity only. A plan-level bench, not the law and not a test. Run from the repo root:
--   luajit plans/flight-law-one-law/bench/stage5_breaks.lua "$PWD"
-- Prints, per break: seconds to the heading band (5 deg), seconds at 35 deg of bank or more, the
-- bank's top, the height's lowest, the speed's lowest and highest, the collective's top, control
-- left's lowest, the largest pitch rate, the rotor RPM's lowest.
local ROOT = arg[1]
local D = ROOT .. "/aircraft-layer/dcs-export/Petrobrain/"
P = dofile(D .. "flight_profile.lua").PROFILES["Mi-24P"]
CFG = P.one_law
L = dofile(D .. "flight_law_one.lua")
S = dofile(D .. "flight_signals.lua")
T = dofile(ROOT .. "/aircraft-layer/tests/one_law_toy.lua")

local function wrap180(d)
    d = d % 360.0
    if d > 180.0 then d = d - 360.0 end
    return d
end

-- `dir` = 1 (left turn, as (de)'s convention: heading decreasing) or -1.
local function break_case(v_kmh, h_m, dir, dur_s)
    local target = nil
    local goal = function(st, p)
        target = (p.psi - dir * 90.0) % 360.0
        st.heading_goal_deg = target
        st.rate_override_deg_s = -dir * 40.0
        st.alt_goal_m = p.h
        return st
    end
    local band_t, bank35_t, bank_max = nil, 0.0, 0.0
    local vmin, vmax, hmin = math.huge, -math.huge, math.huge
    local cmax, qmax, rpm_min = -math.huge, 0.0, math.huge
    local r = T.run_case(L, S, P, { v_kmh = v_kmh, c = 0.4, h_m = h_m }, goal, dur_s,
        function(p, st, cmd)
            if band_t == nil and target ~= nil and math.abs(wrap180(p.psi - target)) <= 5.0 then
                band_t = p.t
            end
            if math.abs(p.phi) >= 35.0 then bank35_t = bank35_t + p.law_dt end
            bank_max = math.max(bank_max, math.abs(p.phi))
            local v = p.V * 3.6
            vmin, vmax = math.min(vmin, v), math.max(vmax, v)
            hmin = math.min(hmin, p.h)
            cmax = math.max(cmax, cmd.c)
            qmax = math.max(qmax, math.abs(p.q))
            rpm_min = math.min(rpm_min, p.rpm)
        end)
    print(string.format(
        "v=%-5d h=%-4d dir=%-5s hb=%-5s band_t=%-7s bank35_t=%6.2f bank_max=%6.2f h_min=%7.2f "
        .. "v_min=%6.1f v_max=%6.1f c_max=%5.2f left_min=%5.2f q_max=%6.2f rpm_min=%5.1f",
        v_kmh, h_m, dir == 1 and "left" or "right", tostring(r.handback), tostring(band_t),
        bank35_t, bank_max, hmin, vmin, vmax, cmax, r.min_left, qmax, rpm_min))
end

for _, v in ipairs({ 100, 150, 200, 250, 280 }) do
    for _, dir in ipairs({ 1, -1 }) do
        break_case(v, 500.0, dir, 30.0)
    end
end
for _, v in ipairs({ 150, 200 }) do
    for _, dir in ipairs({ 1, -1 }) do
        break_case(v, 60.0, dir, 30.0)
    end
end
