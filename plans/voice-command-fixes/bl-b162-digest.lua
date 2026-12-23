-- BL-B162 gate: the one law's control writes with its stage switches removed equal, bit for
-- bit, the base's writes with every switch on (the shipped profile). DCS World video game
-- add-on; the toy is a crude stand-in for the simulated Mi-24P, sanity only.
-- Each side loads its own law, profile, signals and toy. Run from the repo root:
--   git archive <base> aircraft-layer/dcs-export/Petrobrain aircraft-layer/tests/one_law_toy.lua \
--     | tar -x -C <base_dir>
--   luajit plans/voice-command-fixes/bl-b162-digest.lua "$PWD" <base_dir>
local function side(root)
    local d = root .. "/aircraft-layer/dcs-export/Petrobrain/"
    local P = dofile(d .. "flight_profile.lua").PROFILES["Mi-24P"]
    return {
        P = P,
        S = dofile(d .. "flight_signals.lua"),
        T = dofile(root .. "/aircraft-layer/tests/one_law_toy.lua"),
        L = dofile(d .. "flight_law_one.lua"),
    }
end

local NEW = side(arg[1])
local OLD = side(arg[2])

local function copy(o)
    local c = {}
    for k, v in pairs(o) do c[k] = v end
    return c
end

local function trace(x, plant_opts, goal, duration_s)
    local lines = {}
    local r = x.T.run_case(x.L, x.S, x.P, plant_opts, goal, duration_s, function(p, st, cmd)
        lines[#lines + 1] = string.format("%.12g %.12g %.12g %.12g %.12g %.12g %.12g %.12g",
            cmd.s, cmd.l, cmd.c, cmd.d, p.theta, p.phi, p.h, p.V)
    end)
    return lines, r.handback
end

local failed = 0
local function check(name, plant_opts, goal, duration_s)
    local new_lines, new_hb = trace(NEW, copy(plant_opts), goal, duration_s)
    local old_lines, old_hb = trace(OLD, copy(plant_opts), goal, duration_s)
    local first = nil
    for i = 1, math.max(#new_lines, #old_lines) do
        if new_lines[i] ~= old_lines[i] then first = i; break end
    end
    if first == nil and new_hb == old_hb then
        print(string.format("%-48s bit for bit (%d steps, hb=%s)", name, #new_lines, tostring(new_hb)))
    else
        failed = failed + 1
        print(string.format("%-48s DIFFERS at step %s", name, tostring(first)))
        if first ~= nil then
            print("  new: " .. tostring(new_lines[first]))
            print("  old: " .. tostring(old_lines[first]))
        end
    end
end

local function pw(knots)
    return function(x, _z)
        if x <= knots[1][1] then return knots[1][2] end
        for i = 2, #knots do
            if x <= knots[i][1] then
                local a, b = knots[i - 1], knots[i]
                return a[2] + (b[2] - a[2]) * (x - a[1]) / (b[1] - a[1])
            end
        end
        return knots[#knots][2]
    end
end
local RISE30 = pw({ { 0, 0 }, { 3000, 0 }, { 3300, 30 }, { 6000, 30 } })
local RIDGE150 = pw({ { 0, 0 }, { 3000, 0 }, { 3800, 150 }, { 4600, 0 }, { 7000, 0 } })
local CLIFF80 = pw({ { 0, 80 }, { 3000, 80 }, { 3050, 0 }, { 6000, 0 } })
local FLANK15 = pw({ { 0, 0 }, { 2000, 0 }, { 8000, 900 }, { 11000, 900 } })

local function agl(h)
    return function(st, _p) st.alt_goal_m = h; st.alt_goal_ref = "agl"; return st end
end
local function turn(deg)
    return function(st, p) st.heading_goal_deg = (p.psi + deg) % 360; st.alt_goal_m = p.h; return st end
end
local function speed(kmh)
    return function(st, _p) st.speed_goal_mps = kmh / 3.6; return st end
end
local Y = NEW.T.YAW_FIT

check("hold 200 km/h, 500 m", { v_kmh = 200, c = 0.4, h_m = 500.0 }, nil, 30.0)
check("turn 90 deg at 200 km/h, yaw fit", { v_kmh = 200, c = 0.4, h_m = 500.0, yaw = Y[200] }, turn(90), 40.0)
check("turn -90 deg at 250 km/h, yaw fit", { v_kmh = 250, c = 0.5, h_m = 500.0, yaw = Y[250] }, turn(-90), 40.0)
check("turn 180 deg at 150 km/h, yaw fit", { v_kmh = 150, c = 0.3, h_m = 500.0, yaw = Y[150] }, turn(180), 50.0)
check("speed up 150 to 250 km/h, yaw fit", { v_kmh = 150, c = 0.3, h_m = 500.0, yaw = Y[150] }, speed(250), 40.0)
check("slow 200 to 100 km/h, yaw fit", { v_kmh = 200, c = 0.4, h_m = 500.0, yaw = Y[200] }, speed(100), 40.0)
check("climb 300 m at 275 km/h", { v_kmh = 275, c = 0.62 },
    function(st, p) st.alt_goal_m = p.h + 300; return st end, 40.0)
check("rise 30 m, 100 m AGL, 200 km/h", { ground = RISE30, v_kmh = 200, c = 0.0, h_m = 100 }, agl(100), 100.0)
check("ridge 150 m, 50 m AGL, 120 km/h", { ground = RIDGE150, v_kmh = 120, c = 0.0, h_m = 50 }, agl(50), 150.0)
check("ridge 150 m, 50 m AGL, 200 km/h", { ground = RIDGE150, v_kmh = 200, c = 0.0, h_m = 50 }, agl(50), 100.0)
check("cliff 80 m down, 60 m AGL, 200 km/h", { ground = CLIFF80, v_kmh = 200, c = 0.0, h_m = 60 }, agl(60), 80.0)
check("flank 900 m, 100 m AGL, 100 km/h", { ground = FLANK15, v_kmh = 100, c = 0.0, h_m = 100 }, agl(100), 200.0)
check("flank 900 m, 100 m AGL, 250 km/h, yaw fit",
    { ground = FLANK15, v_kmh = 250, c = 0.0, h_m = 100, yaw = Y[250] }, agl(100), 150.0)

-- Slow flight on the slow toy (the sideslip-at-rest blend acts under 80 km/h).
local function hov(o)
    local t = { v_kmh = 0, h_m = 500, c = 0.4, d = -0.45, slow = {} }
    for k, v in pairs(o) do t[k] = v end
    return t
end
check("slow toy: hold 60 km/h", hov({ v_kmh = 60, c = 0.35 }), speed(60), 30.0)
check("slow toy: 100 to 40 km/h", hov({ v_kmh = 100, c = 0.35 }), speed(40), 40.0)
check("slow toy: hover turn 90 deg", hov({ v_kmh = 0, c = 0.4 }), turn(90), 30.0)
check("slow toy: 40 to 120 km/h", hov({ v_kmh = 40, d = -0.56, c = 0.35 }), speed(120), 40.0)
check("yaw toy: 150 to 50 km/h", { v_kmh = 150, c = 0.3, h_m = 500.0, yaw = Y[150] }, speed(50), 60.0)
check("yaw toy: 120 to 60 km/h, turn 45 deg", { v_kmh = 120, c = 0.3, h_m = 500.0, yaw = Y[150] },
    function(st, p) st.speed_goal_mps = 60 / 3.6; st.heading_goal_deg = (p.psi + 45) % 360; return st end, 60.0)

print(failed == 0 and "ALL BIT FOR BIT" or (failed .. " CASE(S) DIFFER"))
os.exit(failed == 0 and 0 or 1)
