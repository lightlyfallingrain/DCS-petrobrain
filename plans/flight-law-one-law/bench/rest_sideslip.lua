--[==[
BL-B154 plan amendment 7, bench only (DCS World video game add-on; toy plant,
sanity only). The nose's heading at 150 km/h, where the aircraft rests at
7.3 deg of sideslip (card 4, 2026-12-06) and the sideslip at rest was bounded
to 3 deg.

No law change is needed to try D7-1: `beta_rest_max_deg` is a `one_law` value,
and D7-1 is that value at the sideslip's own bound. The toy's nose is the
pedal-moved one of amendment 5 (`T.YAW_FIT[150]`, not fitted at 150 km/h: its
rest is set to 7.3 deg here and nothing else is changed).

    BENCH_ROOT=<tree>/aircraft-layer/ luajit rest_sideslip.lua

Prints, per case: where the nose rests against the goal 40 s after a 30 deg
turn; and, for a sideslip at rest that starts wrong (as after a speed change),
how long until the nose is inside 1 deg of the goal for good.
--]==]

local ROOT = os.getenv("BENCH_ROOT") or "aircraft-layer/"
local PB = ROOT .. "dcs-export/Petrobrain/"
local P = dofile(PB .. "flight_profile.lua").PROFILES["Mi-24P"]
local L = dofile(os.getenv("ONE_LAW_LUA") or (PB .. "flight_law_one.lua"))
local S = dofile(PB .. "flight_signals.lua")
local T = dofile(os.getenv("TOY_LUA") or (ROOT .. "tests/one_law_toy.lua"))

local function with(over)
    local c = {}
    for k, v in pairs(P.one_law) do c[k] = v end
    for k, v in pairs(over or {}) do c[k] = v end
    local p = {}
    for k, v in pairs(P) do p[k] = v end
    p.one_law = c
    return p
end

local function wrap180(d)
    return (d + 180.0) % 360.0 - 180.0
end

local function yaw(rest)
    local y = {}
    for k, v in pairs(T.YAW_FIT[150]) do y[k] = v end
    y.rest = rest
    return y
end

-- A turn of `turn` deg from rest; `start_rest` (deg) overrides the sideslip
-- at rest the take gave, as a speed change leaves it.
local function case(name, bound, rest, turn, start_rest)
    local goal, t_out, last, learnt = nil, 0.0, 0.0, 0.0
    T.run_case(L, S, with({ beta_rest_max_deg = bound }), { v_kmh = 150, c = 0.0, h_m = 500.0, yaw = yaw(rest) },
        function(st, p)
            goal = (p.yaw.psi + turn) % 360.0
            st.heading_goal_deg = goal
            if start_rest ~= nil then st.beta_rest = start_rest end
            return st
        end, 70.0, function(p, st)
            last = wrap180(p.yaw.psi - goal)
            learnt = st.beta_rest
            if math.abs(last) > 1.0 then t_out = p.t end
        end)
    print(string.format("%-46s nose %+5.2f deg off the goal at 70 s; inside 1 deg from %4.1f s; rest learnt %5.2f deg",
        name, last, t_out, learnt))
end

print("== a 30 deg turn at 150 km/h, the aircraft resting at 7.3 deg of sideslip")
case("bound 3 deg (as built)", 3.0, 7.3, 30.0)
case("bound 3 deg (as built), turn the other way", 3.0, 7.3, -30.0)
case("D7-1: the sideslip's own bound, 20 deg", 20.0, 7.3, 30.0)
case("D7-1, turn the other way", 20.0, 7.3, -30.0)
print("== the same at the rest sideslips flown at 200 and 250 km/h (nothing may change)")
for _, rest in ipairs({ 1.7, 0.0 }) do
    case(string.format("bound 3 deg, rest %.1f deg", rest), 3.0, rest, 30.0)
    case(string.format("D7-1, rest %.1f deg", rest), 20.0, rest, 30.0)
end
print("== D7-1, no turn, the sideslip at rest starting wrong (as a speed change leaves it)")
for _, s0 in ipairs({ 3.0, 0.0, 12.0 }) do
    case(string.format("starts at %.0f deg, true 7.3 deg", s0), 20.0, 7.3, 0.0, s0)
end
