--[==[
BL-B154 plan amendment 6, bench only (DCS World video game add-on; toy plant,
sanity only). Height changes on the toy once it loses lift to its own vertical
speed, as the simulated Mi-24P does (0.50 m/s^2 per m/s at 200 km/h, read from
card 2's flight of 2026-12-05 by `lift_per_vs_fit.py`, same directory).

The candidate of amendment 6 is `candidate-amendment6.diff` (same directory):
one hunk for the toy (`zw`, off unless given) and four for the law, each
switched by a `one_law` value so the law as built and the candidate fly the
same file:

    no_collective_floor = true      D6-1  no fixed collective floor
    lead_height_m = 5.0             D6-2  the height plan waits on height
    lift_per_vs = 0.5, lift_ahead_s = 0.4   D6-3  the lift the vertical speed takes
    sink_line = true                U83's option, not recommended (changes nothing here)

    BENCH_ROOT=<tree>/aircraft-layer/ ONE_LAW_LUA=<patched law> TOY_LUA=<patched toy> \
        luajit height_retime.lua

Prints, per case: achieved over asked upward acceleration and how late; how far
past the goal and back through it; the furthest the plan ran ahead; when the
height was inside 2 m for good; the lowest value of the height clock; the
collective's range and fastest movement; the largest vertical speed.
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

local function height_change(change, plant, profile, dur)
    local ts, ws, asked = {}, {}, {}
    local goal, past, back, behind, t_out, wait_min = nil, -math.huge, 0.0, 0.0, 0.0, 1.0
    local dir = change > 0 and 1 or -1
    local passed, c_lo, c_hi, w_max = false, math.huge, -math.huge, 0.0
    plant.h_m = plant.h_m or 500
    local r = T.run_case(L, S, profile, plant, function(st, p)
        goal = p.h + change
        st.alt_goal_m = goal
        return st
    end, dur or 60.0, function(p, st, cmd)
        ts[#ts + 1], ws[#ws + 1], asked[#asked + 1] = p.t, p.w, st.dbg_a_u
        local e = (p.h - goal) * dir
        past = math.max(past, e)
        passed = passed or e > 0
        if passed then back = math.max(back, -e) end
        behind = math.max(behind, (st.ref_h.x - p.h) * dir)
        if math.abs(e) > 2.0 then t_out = p.t end
        wait_min = math.min(wait_min, st.dbg_wait_h or 1.0)
        c_lo, c_hi = math.min(c_lo, cmd.c), math.max(c_hi, cmd.c)
        w_max = math.max(w_max, p.w * dir)
    end)
    local n, acc = #ts, {}
    for i = 1, n do
        local a, b = math.max(1, i - 10), math.min(n, i + 10)
        acc[i] = (ws[b] - ws[a]) / (ts[b] - ts[a])
    end
    local best = { math.huge, 0, 0 }
    for lag = 0, 39 do
        local sxy, sxx = 0.0, 0.0
        for i = lag + 1, n do sxy = sxy + asked[i - lag] * acc[i]; sxx = sxx + asked[i - lag] ^ 2 end
        local g, res = sxy / sxx, 0.0
        for i = lag + 1, n do res = res + (acc[i] - g * asked[i - lag]) ^ 2 end
        if res < best[1] then best = { res, lag, g } end
    end
    return string.format(
        "delivery %.2f at %.2f s; past %5.2f m, back %4.2f m; plan ahead %5.2f m; inside 2 m from %5.1f s; "
        .. "clock >= %.2f; collective %.2f to %.2f, fastest %.2f /s; vertical speed %.2f m/s%s",
        best[3], best[2] * 0.038, past, back, behind, t_out, wait_min, c_lo, c_hi, r.max_c_rate, w_max,
        r.handback and ("; HAND-BACK " .. tostring(r.handback)) or "")
end

local function case(name, change, plant, over, dur)
    plant.v_kmh = plant.v_kmh or 200
    plant.c = plant.c or 0.0
    print(string.format("%-44s %+5d m: %s", name, change, height_change(change, plant, with(over), dur)))
end

local CAND = { no_collective_floor = true, lead_height_m = 5.0, lift_per_vs = 0.5, lift_ahead_s = 0.4 }
local function cand(extra)
    local c = {}
    for k, v in pairs(CAND) do c[k] = v end
    for k, v in pairs(extra or {}) do c[k] = v end
    return c
end

print("== the law as built, by the lift the toy loses per m/s of vertical speed (0 = the toy before amendment 6)")
for _, zw in ipairs({ 0.0, 0.3, 0.5, 0.7 }) do
    for _, ch in ipairs({ 100, -100, 27 }) do
        case(string.format("as built, toy %.1f /s", zw), ch, { zw = zw }, {})
    end
end

print("== D6-3 alone (floor off): the look-ahead time, toy 0.5 /s")
for _, tz in ipairs({ 0.2, 0.3, 0.4, 0.5, 0.6, 0.8 }) do
    for _, ch in ipairs({ 100, -100 }) do
        case(string.format("lift_ahead_s %.1f", tz), ch, { zw = 0.5 },
            { no_collective_floor = true, lift_per_vs = 0.5, lift_ahead_s = tz })
    end
end

print("== the candidate, when the aircraft's true value is not the 0.5 /s assumed")
for _, zw in ipairs({ 0.0, 0.3, 0.5, 0.7, 0.9 }) do
    for _, ch in ipairs({ 100, -100, 27, -27 }) do
        case(string.format("candidate, toy %.1f /s", zw), ch, { zw = zw }, cand())
    end
end

print("== the candidate at other speeds (toy 0.5 /s at every speed: not measured)")
for _, v in ipairs({ 150, 200, 250 }) do
    for _, ch in ipairs({ 100, -100, 27, -27, 300, -300 }) do
        case("candidate, " .. v .. " km/h", ch, { zw = 0.5, v_kmh = v, c = v == 250 and 0.3 or 0.0 }, cand(), 80.0)
    end
end

print("== the aircraft cannot give the plan's rate: D6-2 against the clock on the rate")
for _, zw in ipairs({ 0.5, 0.7 }) do
    case("climb from collective 0.55, clock on rate", 100, { zw = zw, c = 0.55 },
        { no_collective_floor = true, lift_per_vs = 0.5, lift_ahead_s = 0.4 }, 90.0)
    for _, lead in ipairs({ 3.0, 5.0, 8.0 }) do
        case(string.format("climb from collective 0.55, lead %.0f m", lead), 100, { zw = zw, c = 0.55 },
            cand({ lead_height_m = lead }), 90.0)
    end
    case("descent, the -0.5 floor kept, clock on rate", -100, { zw = zw },
        { lift_per_vs = 0.5, lift_ahead_s = 0.4 }, 90.0)
    case("descent, the -0.5 floor kept, lead 5 m", -100, { zw = zw },
        { lead_height_m = 5.0, lift_per_vs = 0.5, lift_ahead_s = 0.4 }, 90.0)
end

print("== D6-1, the floor gone: what bounds the collective and the sink (toy 0.3 and 0.5 /s)")
for _, zw in ipairs({ 0.3, 0.5 }) do
    for _, line in ipairs({ false, true }) do
        local over = cand({ sink_line = line })
        local tag = line and "with U83's line" or "candidate"
        case(tag .. ": 300 m descent", -300, { zw = zw }, over, 70.0)
        case(tag .. ": down 100 m from a climb of 8 m/s", -100, { zw = zw, w_mps = 8.0 }, over, 60.0)
        case(tag .. ": a take sinking 12 m/s, hold", 0.001, { zw = zw, w_mps = -12.0 }, over, 40.0)
        case(tag .. ": a take 60 m above, sinking 6 m/s", -60, { zw = zw, w_mps = -6.0 }, over, 40.0)
    end
end
