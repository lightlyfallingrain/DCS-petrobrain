--[[
BL-B154, bench only (DCS World video game add-on). The smooth-change
generator of plan 1.2 alone (no aircraft, no toy): the committed
`advance_reference` beside a candidate braking profile, for
`plans/flight-law-one-law/bench-stage1-remedies.md`. Changes nothing committed.

    luajit plans/flight-law-one-law/bench/generator.lua

Rows are the law's own at 200 km/h (`height_row`, `speed_row`, `heading_row`
in `flight_law_one.lua`, constants from `flight_profile.lua`). For each change:
the furthest the reference goes, how far past the goal that is, the time to
come within 2 % of the change and stay, and the largest rate, acceleration and
jerk met.

The candidate changes one line, `v_des`. The committed line is the speed from
which a stop is possible at `a_max` applied at once:
    v_des = sqrt(2 * a_max * |e|)
The candidate is the largest speed from which the generator itself can stop
inside |e|: its acceleration builds at `j_max` (so the deceleration it can
reach from speed v is a_b = min(a_max, sqrt(j_max * v))), and its rate follows
`v_des` with the lag `t_a`:
    d(v) = v^2 / (2 * a_b) + v * (lag_share * t_a + a_b / (2 * j_max))
    v_des = the v with d(v) = |e|        (d is monotonic; 30 halvings)
Near the goal d(v) is close to v times a time, so `v_des` falls in proportion
to |e| and the end is a plain exponential, where the square root has an
infinite slope.
--]]

local ROOT = "aircraft-layer/"
local P = dofile(ROOT .. "dcs-export/Petrobrain/flight_profile.lua").PROFILES["Mi-24P"]
local L = dofile(ROOT .. "dcs-export/Petrobrain/flight_law_one.lua")
local CFG = P.one_law
local DEG = 180.0 / math.pi
local DT = 0.038

local function clamp(v, lo, hi) return math.max(lo, math.min(hi, v)) end
local function sign(v) return v > 0 and 1.0 or (v < 0 and -1.0 or 0.0) end

local LAG_SHARE = tonumber(arg[1] or "4.0")
-- "own": the candidate's `t_a` is the generator's own time, a_b(v_max) / j_max
-- (how long its jerk needs to build the deceleration it can reach), in place
-- of 1 / omega. "omega": the committed 1 / omega.
local T_A_MODE = arg[2] or "own"

local function stop_distance(v, row)
    local a_b = math.min(row.a_max, math.sqrt(row.j_max * v))
    if a_b <= 0.0 then return 0.0 end
    return v * v / (2.0 * a_b) + v * (LAG_SHARE * row.t_a + a_b / (2.0 * row.j_max))
end

local function candidate(ref, e, goal_rate, row, dt, pace)
    local dist = math.abs(e)
    local v_cap = e >= 0 and row.v_hi or -row.v_lo
    local lo, hi = 0.0, v_cap
    if stop_distance(v_cap, row) <= dist then
        lo = v_cap
    else
        for _ = 1, 30 do
            local mid = 0.5 * (lo + hi)
            if stop_distance(mid, row) <= dist then lo = mid else hi = mid end
        end
    end
    local v_des = sign(e) * lo + goal_rate
    local a_des = clamp((v_des - ref.v) / row.t_a, -row.a_max, row.a_max)
    local a = ref.a + clamp(a_des - ref.a, -row.j_max * dt * pace, row.j_max * dt * pace)
    local v = ref.v + a * dt * pace
    return { x = ref.x + v * dt * pace, v = v, a = a }
end

local V = 200.0 / 3.6
local function bank_rate(bank) return 9.81 * math.tan(bank / DEG) / V * DEG end
local alt_a = P.alt_accel_cap_fast_mps2 -- at 200 km/h (`alt_accel_cap_fast_kmh`)
local ROWS = {
    { "height +100 m", "m", 100.0,
        { v_lo = -P.routine_descent_rate_mps, v_hi = P.routine_climb_rate_mps, a_max = alt_a,
            j_max = CFG.jerk_height_mps3, t_a = 1.0 / P.omega_alt } },
    { "height +30 m", "m", 30.0,
        { v_lo = -P.routine_descent_rate_mps, v_hi = P.routine_climb_rate_mps, a_max = alt_a,
            j_max = CFG.jerk_height_mps3, t_a = 1.0 / P.omega_alt } },
    { "speed +100 km/h", "km/h", 100.0 / 3.6,
        { v_lo = -P.speed_accel_cap_mps2, v_hi = P.speed_accel_cap_mps2, a_max = CFG.jerk_speed_mps3,
            j_max = CFG.snap_speed_mps4, t_a = 1.0 / P.omega_speed }, 3.6 },
    { "heading 30 deg", "deg", 30.0,
        { v_lo = -bank_rate(20), v_hi = bank_rate(20), a_max = P.heading_accel_cap_deg_s2,
            j_max = CFG.jerk_turn_mps3 / V * DEG, t_a = 1.0 / P.omega_heading } },
    { "heading 90 deg", "deg", 90.0,
        { v_lo = -bank_rate(20), v_hi = bank_rate(20), a_max = P.heading_accel_cap_deg_s2,
            j_max = CFG.jerk_turn_mps3 / V * DEG, t_a = 1.0 / P.omega_heading } },
    { "break 90 deg", "deg", 90.0,
        { v_lo = -bank_rate(40), v_hi = bank_rate(40),
            a_max = P.heading_accel_cap_deg_s2 * P.break_omega_heading / P.omega_heading,
            j_max = CFG.jerk_turn_mps3 / V * DEG, t_a = 1.0 / P.break_omega_heading } },
    { "break 30 deg", "deg", 30.0,
        { v_lo = -bank_rate(40), v_hi = bank_rate(40),
            a_max = P.heading_accel_cap_deg_s2 * P.break_omega_heading / P.omega_heading,
            j_max = CFG.jerk_turn_mps3 / V * DEG, t_a = 1.0 / P.break_omega_heading } },
}

local function fly(step, goal, row, duration)
    local ref = { x = 0.0, v = 0.0, a = 0.0 }
    local peak, settle, v_max, a_max, j_max, at38 = 0.0, 0.0, 0.0, 0.0, 0.0, 0.0
    local reach = nil
    local t = 0.0
    while t < duration do
        local nx = step(ref, goal - ref.x, 0.0, row, DT, 1.0)
        j_max = math.max(j_max, math.abs(nx.a - ref.a) / DT)
        ref = nx
        t = t + DT
        peak = math.max(peak, ref.x)
        v_max, a_max = math.max(v_max, math.abs(ref.v)), math.max(a_max, math.abs(ref.a))
        if math.abs(ref.x - goal) > 0.02 * goal then settle = t end
        if reach == nil and ref.x >= 0.98 * goal then reach = t end
        if t >= 38.0 and t < 38.0 + DT then at38 = math.abs(ref.v) end
    end
    return peak, settle, v_max, a_max, j_max, reach, at38
end

print(string.format("lag share %.2f, t_a %s", LAG_SHARE, T_A_MODE))
print("change\tgenerator\tfurthest\tpast the goal\tfirst within 2 % (s)\twithin 2 % for good (s)\trate at 38 s\tlargest rate\tlargest accel\tlargest jerk")
for _, r in ipairs(ROWS) do
    local name, unit, goal, row, scale = r[1], r[2], r[3], r[4], r[5] or 1.0
    for _, g in ipairs({ { "committed", L.advance_reference }, { "candidate", candidate } }) do
        local use = row
        if g[1] == "candidate" and T_A_MODE == "own" then
            use = {}
            for k, v in pairs(row) do use[k] = v end
            use.t_a = math.min(row.a_max, math.sqrt(row.j_max * row.v_hi)) / row.j_max
        end
        local peak, settle, v_max, a_max, j_max, reach, at38 = fly(g[2], goal, use, 120.0)
        print(string.format("%s\t%s\t%.1f %s\t%.1f %s (%.0f %%)\t%.1f\t%.1f\t%.2f %s/s\t%.2f\t%.2f\t%.2f",
            name, g[1], peak * scale, unit, (peak - goal) * scale, unit, 100.0 * (peak - goal) / goal,
            reach or -1, settle, at38 * scale, unit, v_max * scale, a_max * scale, j_max * scale))
    end
end
