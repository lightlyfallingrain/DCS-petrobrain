--[==[
BL-B154 plan amendment 4, bench only (DCS World video game add-on; toy plant,
sanity only). Heading changes on the toy with a nose that does not sit on the
speed vector, the way the values flight of 2026-12-05 showed it.

The toy turns its speed vector with the bank and has no yaw of its own. This
script adds a crude nose on top, fitted by eye to that flight and to nothing
else (it is a stand-in, not a model of the aircraft):

    sideslip (speed vector's heading less the nose's) goes, with a 0.7 s lag, to
        rest + t_beta * (turn rate of the speed vector) + k_c * (collective less its 4 s average)
    rest 2 deg (level at 200 km/h: 1.9 to 2.0 deg, measured), t_beta 1.3 s (4.3 deg at
    3.3 deg/s and 8 to 10 deg at 6.2 deg/s, measured), k_c 7 deg per 1.0 (the nose
    4 to 7 deg the other side after the collective came off 0.6 to 1.25, measured).

    BENCH_ROOT=<tree>/aircraft-layer/ ONE_LAW_LUA=<law> TURN_VARIANT=<nil|A|B> \
        luajit turns.lua [v_kmh turn_deg [key=value ...]]

Prints per case: how far the nose and the speed vector's heading went past the
goal, the largest bank, the largest change of the wanted bank in one law step,
the time from which the nose stays within 2 deg, and the nose's swing over the
last 15 s.
--]==]

local ROOT = os.getenv("BENCH_ROOT") or "aircraft-layer/"
local P = dofile(ROOT .. "dcs-export/Petrobrain/flight_profile.lua").PROFILES["Mi-24P"]
local L = dofile(os.getenv("ONE_LAW_LUA") or (ROOT .. "dcs-export/Petrobrain/flight_law_one.lua"))
local S = dofile(ROOT .. "dcs-export/Petrobrain/flight_signals.lua")
local T = dofile(ROOT .. "tests/one_law_toy.lua")

local function wrap180(a) return (a + 180.0) % 360.0 - 180.0 end

local cfg = {}
for k, v in pairs(P.one_law) do cfg[k] = v end
local prof = {}
for k, v in pairs(P) do prof[k] = v end
prof.one_law = cfg
local nose = { rest = 2.0, t_beta = 1.3, k_c = 7.0, lag = 0.7 }
local cases = nil
do
    local v, turn = tonumber(arg[1] or ""), tonumber(arg[2] or "")
    if v and turn then cases = { { v, turn } } end
    for i = 1, #arg do
        local k, val = string.match(arg[i], "^([%w_]+)=([%-%d%.]+)$")
        if k then
            if nose[k] ~= nil then nose[k] = tonumber(val)
            elseif prof[k] ~= nil and cfg[k] == nil then prof[k] = tonumber(val)
            else cfg[k] = tonumber(val) end
        end
    end
end
cases = cases or { { 200, 90 }, { 200, 30 }, { 250, 30 }, { 250, 20 }, { 250, -20 }, { 150, 90 } }

T.LIMITS.max_turn_bank_deg = tonumber(os.getenv("BANK_LIMIT") or "40")

-- The nose on top of the toy.
local base_measured = T.measured
local N = nil
T.measured = function(p, sig, profile)
    local m = base_measured(p, sig, profile)
    if N == nil or N.plant ~= p then
        N = { plant = p, beta = nose.rest, c_slow = p.ck.c, psi_nose = (p.psi - nose.rest) % 360.0, t = p.t }
    end
    local dt = p.t - N.t
    if dt > 0.0 then
        N.c_slow = N.c_slow + (p.ck.c - N.c_slow) * math.min(1.0, dt / 4.0)
        local eq = nose.rest + nose.t_beta * (p.psi_dot or 0.0) + nose.k_c * (p.ck.c - N.c_slow)
        N.beta = N.beta + (eq - N.beta) * math.min(1.0, dt / nose.lag)
        local psi_nose = (p.psi - N.beta) % 360.0
        N.rate = wrap180(psi_nose - N.psi_nose) / dt
        N.psi_nose = psi_nose
        N.t = p.t
    end
    m.psi_deg = N.psi_nose
    m.psi_dot_deg_s = N.rate or 0.0
    m.sideslip_deg = N.beta
    return m
end

print(string.format("variant %s, bank limit %.0f deg", os.getenv("TURN_VARIANT") or "as flown", T.LIMITS.max_turn_bank_deg))
print("km/h  turn | nose past  vector past  bank max  wanted-bank step  within 2 deg from  late swing  height")
for _, case in ipairs(cases) do
    local v, turn = case[1], case[2]
    local goal, dir = nil, turn >= 0 and 1.0 or -1.0
    local past_n, past_v, last_out, jump, prev_phi_s = -1e9, -1e9, 0.0, 0.0, nil
    local lo, hi = 1e9, -1e9
    local h0, hmin, hmax = nil, 1e9, -1e9
    local bank_max = 0.0
    local dur = 60.0
    N = nil
    T.run_case(L, S, prof, { v_kmh = v, c = 0.3, h_m = 500.0 }, function(st, p)
        goal = (st.heading_goal_deg + turn) % 360.0
        st.heading_goal_deg = goal
        st.alt_goal_m = p.h
        h0 = p.h
        return st
    end, dur, function(p, st)
        local en = wrap180(N.psi_nose - goal) * dir
        local ev = wrap180(p.psi - nose.rest - goal) * dir
        past_n, past_v = math.max(past_n, en), math.max(past_v, ev)
        if math.abs(en) > 2.0 then last_out = p.t end
        if p.t > dur - 15.0 then lo, hi = math.min(lo, en), math.max(hi, en) end
        if prev_phi_s ~= nil and st.dbg_phi_star ~= nil then
            jump = math.max(jump, math.abs(st.dbg_phi_star - prev_phi_s))
        end
        prev_phi_s = st.dbg_phi_star
        hmin, hmax = math.min(hmin, p.h - h0), math.max(hmax, p.h - h0)
        bank_max = math.max(bank_max, math.abs(p.phi))
    end)
    print(string.format("%4d %5d | %8.1f  %10.1f  %8.1f  %15.1f  %16.1f  %5.1f to %4.1f  %5.1f to %4.1f",
        v, turn, past_n, past_v, bank_max, jump, last_out, lo, hi, hmin, hmax))
end
