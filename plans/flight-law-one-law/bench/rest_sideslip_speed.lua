--[==[
BL-B154 plan amendment 8, bench only (DCS World video game add-on; toy plant,
sanity only). The sideslip at rest as a function of speed (D8-1), the learnt
trim on top of it (D8-2) and the take (D8-3).

The toy's pedal-moved nose (amendment 5) gets a sideslip at rest that follows
the toy's speed (`yaw.rest_of`), and may start with the ball out (`yaw.beta0`).
Both are in the candidate's toy only, so this script needs the candidate:

    BENCH_ROOT=<tree>/aircraft-layer/ ONE_LAW_LUA=<candidate law> TOY_LUA=<candidate toy> \
        luajit rest_sideslip_speed.lua

`candidate-amendment8.diff` is the candidate. The law's function is off when
`beta_rest_a` and `beta_rest_b` are both 0, and the law then flies as built.
--]==]

local ROOT = os.getenv("BENCH_ROOT") or "aircraft-layer/"
local PB = ROOT .. "dcs-export/Petrobrain/"
local P = dofile(PB .. "flight_profile.lua").PROFILES["Mi-24P"]
local L = dofile(os.getenv("ONE_LAW_LUA") or (PB .. "flight_law_one.lua"))
local S = dofile(PB .. "flight_signals.lua")
local T = dofile(os.getenv("TOY_LUA") or (ROOT .. "tests/one_law_toy.lua"))

-- The fit of 1.18 (2): deg, with the speed in km/h.
local FIT_A, FIT_B = 256000.0, -4.3
local FN = { beta_rest_a = FIT_A, beta_rest_b = FIT_B, beta_rest_v_lo_kmh = 150.0, beta_rest_v_hi_kmh = 320.0 }
local OFF = { beta_rest_a = 0.0, beta_rest_b = 0.0, beta_rest_v_lo_kmh = 150.0, beta_rest_v_hi_kmh = 320.0,
    beta_take_mode = "measured" }

local function with(over, more)
    local c = {}
    for k, v in pairs(P.one_law) do c[k] = v end
    for k, v in pairs(over or {}) do c[k] = v end
    for k, v in pairs(more or {}) do c[k] = v end
    local p = {}
    for k, v in pairs(P) do p[k] = v end
    p.one_law = c
    return p
end

local function wrap180(d)
    return (d + 180.0) % 360.0 - 180.0
end

-- The toy's true sideslip at rest: the fit times `scale` plus `shift` deg
-- (1, 0 is an aircraft the function is right for).
local function truth(scale, shift)
    return function(v_kmh)
        local v = math.max(v_kmh, 100.0)
        return scale * (FIT_A / (v * v) + FIT_B) + shift
    end
end

local function yaw(v0, rest_of, beta0)
    local y = {}
    for k, v in pairs(T.YAW_FIT[v0]) do y[k] = v end
    y.rest_of = rest_of
    y.beta0 = beta0
    return y
end

-- One case. `set` gives the goals; the nose is read against `goal_hdg(p)`.
-- Prints the worst nose off the goal once the heading plan is at rest and the
-- bank under 5 deg, the last time it is outside 1 deg, and the largest bank.
local function case(name, over, v0, rest_of, beta0, turn, v1, dur, more)
    local goal, worst, t_out, bank, trim_hi, t_plan = nil, 0.0, 0.0, 0.0, 0.0, nil
    local c0 = ({ [150] = 0.0, [200] = 0.0, [250] = 0.2 })[v0] or 0.0
    local nose0 = nil
    T.run_case(L, S, with(over, more), { v_kmh = v0, c = c0, h_m = 500.0, yaw = yaw(v0, rest_of, beta0) },
        function(st, p)
            nose0 = p.yaw.psi
            goal = (p.yaw.psi + (turn or 0.0)) % 360.0
            if turn ~= nil and turn ~= 0.0 then st.heading_goal_deg = goal end
            if v1 ~= nil then st.speed_goal_mps = v1 / 3.6 end
            return st
        end, dur, function(p, st)
            bank = math.max(bank, math.abs(p.phi))
            trim_hi = math.max(trim_hi, math.abs(st.beta_trim or 0.0))
            local at_rest = math.abs(st.ref_hdg.v) < 0.3 and math.abs(wrap180(st.ref_hdg.x - goal)) < 0.5
            if at_rest and t_plan == nil then t_plan = p.t end
            if at_rest and math.abs(p.phi) < 5.0 then
                local e = wrap180(p.yaw.psi - goal)
                if math.abs(e) > math.abs(worst) then worst = e end
                if math.abs(e) > 1.0 then t_out = p.t end
            end
        end)
    print(string.format("%-58s nose worst %+6.2f deg; outside 1 deg until %5.1f s (plan at rest from %4.1f s); "
        .. "bank most %4.1f deg; trim most %4.2f deg", name, worst, t_out, t_plan or -1.0, bank, trim_hi))
end

local RIGHT = truth(1.0, 0.0)

print("== holds, 60 s: nothing may move (function on; the toy rests where the function says)")
for _, v in ipairs({ 150, 200, 250 }) do
    case(string.format("hold %d km/h, as built", v), OFF, v, RIGHT, nil, nil, nil, 60.0)
    case(string.format("hold %d km/h, D8", v), FN, v, RIGHT, nil, nil, nil, 60.0)
end

print("== a speed change with the heading held")
for _, ch in ipairs({ { 150, 250 }, { 250, 150 }, { 200, 250 }, { 150, 200 }, { 250, 200 } }) do
    local dur = math.abs(ch[2] - ch[1]) / 3.6 / 0.8 + 45.0
    case(string.format("%d -> %d km/h, as built", ch[1], ch[2]), OFF, ch[1], RIGHT, nil, nil, ch[2], dur)
    case(string.format("%d -> %d km/h, D8", ch[1], ch[2]), FN, ch[1], RIGHT, nil, nil, ch[2], dur)
end

print("== card 6 row 4 in kind: a 90 deg turn and 150 -> 250 km/h together")
case("90 deg right + 150 -> 250 km/h, as built", OFF, 150, RIGHT, nil, 90.0, 250, 90.0)
case("90 deg right + 150 -> 250 km/h, D8", FN, 150, RIGHT, nil, 90.0, 250, 90.0)
case("90 deg left + 150 -> 250 km/h, as built", OFF, 150, RIGHT, nil, -90.0, 250, 90.0)
case("90 deg left + 150 -> 250 km/h, D8", FN, 150, RIGHT, nil, -90.0, 250, 90.0)

print("== turns at one speed: nothing may change")
for _, v in ipairs({ 150, 250 }) do
    case(string.format("30 deg right at %d km/h, as built", v), OFF, v, RIGHT, nil, 30.0, nil, 60.0)
    case(string.format("30 deg right at %d km/h, D8", v), FN, v, RIGHT, nil, 30.0, nil, 60.0)
end

print("== the function wrong for this aircraft (the trim's job): 250 -> 150 km/h and 150 -> 250 km/h, D8")
for _, w in ipairs({ { 1.3, 0.0 }, { 0.7, 0.0 }, { 1.0, 1.5 }, { 1.0, -1.5 } }) do
    local name = string.format("true rest = %.1f x fit %+.1f deg", w[1], w[2])
    case(name .. ", 250 -> 150", FN, 250, truth(w[1], w[2]), nil, nil, 150, 80.0)
    case(name .. ", 150 -> 250", FN, 150, truth(w[1], w[2]), nil, nil, 250, 80.0)
end

print("== a take with the ball out (the sideslip at the take is not the sideslip at rest), 70 s hold")
for _, tk in ipairs({ { 150, -5.0 }, { 150, 2.0 }, { 200, 5.4 }, { 250, -1.9 } }) do
    local name = string.format("take at %d km/h with %+.1f deg of sideslip", tk[1], tk[2])
    case(name .. ", as built", OFF, tk[1], RIGHT, tk[2], nil, nil, 70.0)
    case(name .. ", D8, the take measures", FN, tk[1], RIGHT, tk[2], nil, nil, 70.0, { beta_take_mode = "measured" })
    case(name .. ", D8-3", FN, tk[1], RIGHT, tk[2], nil, nil, 70.0)
end
print("== D8-3 with the ball centred at the take on an aircraft the function is wrong for (the take measures)")
case("take at 150 km/h at rest, true rest = fit + 1.5 deg", FN, 150, truth(1.0, 1.5), nil, nil, nil, 60.0)
