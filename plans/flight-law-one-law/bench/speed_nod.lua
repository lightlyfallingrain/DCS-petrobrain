--[==[
BL-B154 plan amendment 7, bench only (DCS World video game add-on; toy plant,
sanity only). The nose's early nod on a speed-up, as card 4 flew it on
150 -> 250 km/h (2026-12-06): the nose to -7.3 deg at 4 s, back to -5.2 deg at
7 s, then on down as the speed rises.

The candidate is `candidate-amendment7.diff` (same directory): two hunks of
the law, each switched by a `one_law` value so the law as built and the
candidate fly the same file:

    accel_age_s = 0.114    D7-2  the wanted nose is counted from the nose of the
                                 acceleration's own moment (the toy's forward
                                 acceleration is 3 law steps old; the aircraft's
                                 0.11 to 0.16 s, `accel_age_fit.py`)
    speed_trail_s = 1.0    D7-3  the speed correction reads the plan where the
                                 aircraft is expected to be
    speed_lead_s           not chosen: the plan's acceleration read ahead

    BENCH_ROOT=<tree>/aircraft-layer/ ONE_LAW_LUA=<patched law> luajit speed_nod.lua

Prints, per case: the early nod (how far the nose comes back after its first
turning point, inside the first 12 s), the nose's turning points of more than
2 deg (U79's count), how far the plan's speed ran ahead, the lowest nose, how
far past the goal and back, and when the speed was inside 1 km/h for good.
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

-- Turning points of the nose larger than `thr` deg, as the card's reader
-- counts them; returns the count and the list of extremes.
local function reversals(ts, th, thr)
    local ext, dir, cand_i = {}, 0, 1
    for i = 2, #th do
        if dir == 0 then
            if math.abs(th[i] - th[1]) > thr then dir = th[i] > th[1] and 1 or -1; cand_i = i end
        elseif (th[i] - th[cand_i]) * dir > 0 then
            cand_i = i
        elseif (th[cand_i] - th[i]) * dir > thr then
            ext[#ext + 1] = { ts[cand_i], th[cand_i] }
            dir, cand_i = -dir, i
        end
    end
    return #ext, ext
end

local function speed_change(v0, v1, over, dur, trace)
    local ts, th = {}, {}
    local dirn = v1 > v0 and 1 or -1
    local past, back, passed, t_out, ahead, lo = -math.huge, 0.0, false, 0.0, 0.0, math.huge
    local c0 = ({ [150] = 0.0, [200] = 0.0, [250] = 0.2 })[v0] or 0.0
    T.run_case(L, S, with(over), { v_kmh = v0, c = c0, h_m = 500 }, function(st)
        st.speed_goal_mps = v1 / 3.6
        return st
    end, dur, function(p, st)
        ts[#ts + 1], th[#th + 1] = p.t, p.theta
        local e = (p.V * 3.6 - v1) * dirn
        past = math.max(past, e)
        passed = passed or e > 0
        if passed then back = math.max(back, -e) end
        if math.abs(e) > 1.0 then t_out = p.t end
        ahead = math.max(ahead, (st.ref_spd.x - p.V) * 3.6 * dirn)
        lo = math.min(lo, p.theta)
        if trace and #ts % 13 == 0 and p.t < trace then
            print(string.format("  %5.1f s  %6.1f km/h  plan %6.1f  a_f* %5.2f  nose %6.2f  wanted %6.2f", p.t,
                p.V * 3.6, st.ref_spd.x * 3.6, st.dbg_a_f or 0 / 0, p.theta, st.dbg_theta_star or 0 / 0))
        end
    end)
    local n, ext = reversals(ts, th, 2.0)
    -- The early nod: the nose's first turning point in the first 12 s and how
    -- far it comes back before going on (0 when it does not turn).
    local nod, i_lo = 0.0, nil
    for i = 2, #th - 1 do
        if ts[i] > 12.0 then break end
        if not i_lo then
            if (th[i + 1] - th[i]) * dirn > 0.0 and math.abs(th[i] - th[1]) > 0.5 then i_lo = i end
        else
            nod = math.max(nod, (th[i] - th[i_lo]) * dirn)
        end
    end
    local s = {}
    for i = 1, math.min(#ext, 4) do s[#s + 1] = string.format("%.1f at %.1f s", ext[i][2], ext[i][1]) end
    return string.format("early nod %.2f deg; turns over 2 deg: %d (%s); plan ahead %.2f km/h; lowest nose %.2f; past %.2f km/h, "
        .. "back %.2f; inside 1 km/h from %.1f s", nod, n, table.concat(s, ", "), ahead, lo, past, back, t_out)
end

local function case(name, v0, v1, over, trace)
    local dur = math.abs(v1 - v0) / 3.6 / 0.8 + 25.0
    print(string.format("%-34s %d -> %d: %s", name, v0, v1, speed_change(v0, v1, over, dur, trace)))
end

local CHANGES = { { 150, 250 }, { 200, 250 }, { 150, 200 }, { 250, 150 }, { 250, 200 } }
local function run(name, over, trace)
    for i, c in ipairs(CHANGES) do case(name, c[1], c[2], over, i == 1 and trace or nil) end
end

print("== the law as built (150 -> 250 traced)")
run("as built", {}, 14.0)

print("== a gentler onset alone: jerk_speed_mps3 (not chosen)")
for _, j in ipairs({ 0.5, 0.3, 0.2 }) do run(string.format("jerk %.1f m/s^3", j), { jerk_speed_mps3 = j }) end

if os.getenv("ONE_LAW_LUA") then
    print("== the plan's acceleration read ahead: speed_lead_s (not chosen)")
    for _, lead in ipairs({ 0.5, 1.0, 1.5 }) do run(string.format("lead %.1f s", lead), { speed_lead_s = lead }) end

    print("== D7-2 alone: accel_age_s (the toy's true age is 0.114 s)")
    for _, age in ipairs({ 0.114, 0.15, 0.3 }) do run(string.format("age %.3f s", age), { accel_age_s = age }) end

    print("== D7-3 alone: speed_trail_s")
    for _, tr in ipairs({ 0.5, 1.0, 1.5 }) do run(string.format("trail %.1f s", tr), { speed_trail_s = tr }) end

    print("== D7-2 and D7-3 (150 -> 250 traced), then with each number off its value")
    run("age 0.114, trail 1.0", { accel_age_s = 0.114, speed_trail_s = 1.0 }, 14.0)
    for _, v in ipairs({ { 0.0, 1.0 }, { 0.25, 1.0 }, { 0.4, 1.0 }, { 0.114, 0.5 }, { 0.114, 0.75 }, { 0.114, 1.5 },
        { 0.114, 2.0 } }) do
        run(string.format("age %.3f, trail %.2f", v[1], v[2]), { accel_age_s = v[1], speed_trail_s = v[2] })
    end
end
