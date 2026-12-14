-- BL-B154 Stage 5 (plan 1.27 (5), (cl), amendment 16): the digest. DCS World video game add-on;
-- the toy is a crude stand-in for the simulated Mi-24P, sanity only. Loads the base commit's own
-- `flight_law_one.lua` (`90443027`, this amendment's dispatched base) alongside the one in the
-- working tree, runs an identical batch of toy cases through both, and diffs every step's
-- output. "Every case with no break in it is bit for bit. Cases with a break that change are
-- listed with their difference." Run from the repo root:
--   luajit plans/flight-law-one-law/bench/stage5_digest.lua "$PWD" <base_copy_path>
-- where <base_copy_path> is a checked-out copy of flight_law_one.lua at 90443027, e.g.:
--   git show 90443027:aircraft-layer/dcs-export/Petrobrain/flight_law_one.lua > /tmp/base.lua
--   luajit plans/flight-law-one-law/bench/stage5_digest.lua "$PWD" /tmp/base.lua
local ROOT = arg[1]
local BASE_PATH = arg[2]
local D = ROOT .. "/aircraft-layer/dcs-export/Petrobrain/"
P = dofile(D .. "flight_profile.lua").PROFILES["Mi-24P"]
CFG = P.one_law
S = dofile(D .. "flight_signals.lua")
T = dofile(ROOT .. "/aircraft-layer/tests/one_law_toy.lua")
LIMITS = T.LIMITS

local L_NEW = dofile(D .. "flight_law_one.lua")
local L_OLD = dofile(BASE_PATH)

-- Every case prints a fixed-precision string per step; the digest is "every string equal".
local function trace(L, plant_opts, goal, duration_s)
    local lines = {}
    local r = T.run_case(L, S, P, plant_opts, goal, duration_s, function(p, st, cmd)
        lines[#lines + 1] = string.format(
            "%.9f %.9f %.9f %.9f %.9f %.9f %.9f",
            cmd.s, cmd.l, cmd.c, cmd.d, p.theta, p.phi, p.h)
    end)
    return lines, r.handback
end

local function copy_opts(o)
    local c = {}
    for k, v in pairs(o) do c[k] = v end
    return c
end

local function check(name, plant_opts, goal, duration_s)
    local new_lines, new_hb = trace(L_NEW, copy_opts(plant_opts), goal, duration_s)
    local old_lines, old_hb = trace(L_OLD, copy_opts(plant_opts), goal, duration_s)
    local n = math.max(#new_lines, #old_lines)
    local first_diff = nil
    for i = 1, n do
        if new_lines[i] ~= old_lines[i] then
            first_diff = i
            break
        end
    end
    if first_diff == nil and new_hb == old_hb then
        print(string.format("%-45s bit for bit (%d steps, hb=%s)", name, #new_lines, tostring(new_hb)))
    else
        print(string.format("%-45s DIFFERS at step %s (new hb=%s, old hb=%s)",
            name, tostring(first_diff), tostring(new_hb), tostring(old_hb)))
        if first_diff ~= nil then
            print("  new: " .. tostring(new_lines[first_diff]))
            print("  old: " .. tostring(old_lines[first_diff]))
        end
    end
end

-- Cases with no break in it.
check("hold 200 km/h, 500 m, 30 s", { v_kmh = 200, c = 0.4, h_m = 500.0 }, nil, 30.0)
check("hold 250 km/h, 500 m, 30 s", { v_kmh = 250, c = 0.5, h_m = 500.0 }, nil, 30.0)
check("hold 280 km/h, 500 m, 30 s", { v_kmh = 280, c = 0.66, h_m = 500.0 }, nil, 30.0)
check("ordinary turn 90 deg at 200 km/h", { v_kmh = 200, c = 0.4, h_m = 500.0 }, 20.0 and (
    function(st, p) st.heading_goal_deg = (p.psi + 90) % 360; st.alt_goal_m = p.h; return st end
), 30.0)
check("climb from level at 275 km/h", { v_kmh = 275, c = 0.62 },
    function(st, p) st.alt_goal_m = p.h + 300; return st end, 30.0)
check("speed up 150 to 250 km/h", { v_kmh = 150, c = 0.3 },
    function(st, p) st.speed_goal_mps = 250.0 / 3.6; return st end, 40.0)

-- Cases with a break (expected to differ: D16-1 to D16-5 all change break behaviour).
local function brk(dir)
    return function(st, p)
        st.heading_goal_deg = (p.psi - dir * 90.0) % 360.0
        st.rate_override_deg_s = -dir * 40.0
        st.alt_goal_m = p.h
        return st
    end
end
check("40 deg break left at 200 km/h, 500 m", { v_kmh = 200, c = 0.4, h_m = 500.0 }, brk(1), 30.0)
check("40 deg break right at 200 km/h, 500 m", { v_kmh = 200, c = 0.4, h_m = 500.0 }, brk(-1), 30.0)
check("40 deg break left at 250 km/h, 500 m", { v_kmh = 250, c = 0.5, h_m = 500.0 }, brk(1), 30.0)
check("40 deg break left at 60 m (low break)", { v_kmh = 200, c = 0.4, h_m = 60.0 }, brk(1), 40.0)
