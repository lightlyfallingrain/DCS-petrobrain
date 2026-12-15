--[==[
BL-B154 plan amendment 5, bench only (DCS World video game add-on; toy plant,
sanity only). Heading changes on the toy with a nose that the PEDALS move.

`turns.lua` (amendment 4) put a stand-in nose on the toy that no control
moved. This script puts a small yaw model there instead, fitted to card 1's
flight of 2026-12-05 by replaying the measured ground track, pedals and
collective and comparing the nose (`yaw_fit.py`, same directory):

    beta   = speed vector's heading less the nose's            deg
    r_dot  = N_b * (beta - rest) - N_r * r
             + N_d * (pedal_right - pedal_0) - kap * N_d * (c - c_0)   deg/s^2
    nose' = r
    ball   = ball_centre + k_ball * (beta - rest)

    200 km/h: N_r 1.5 /s, N_b 1.0 /s^2, N_d 35 deg/s^2 per 1.0, kap 0.40
              (nose within 0.34 deg rms over 320 s, 0.48 deg on the held-out part)
    250 km/h: N_r 2.0 /s, N_b 1.0 /s^2, N_d 35, kap 0.50 (0.46 / 0.34 deg rms)
    k_ball 0.022 per deg at 200 km/h, 0.039 at 250 km/h (measured, same flight)

The toy's own heading is the speed vector's. The law reads the nose's heading
and rate, the sideslip and the ball, and its written pedals move the nose.

    BENCH_ROOT=<tree>/aircraft-layer/ ONE_LAW_LUA=<law> BANK_LIMIT=30 \
        luajit pedal_lead.lua [v_kmh turn_deg [key=value ...]]

The candidate of amendment 5 is `candidate-amendment5.diff` (same directory),
applied to a scratch copy of the law and named in ONE_LAW_LUA; its values are
given on the command line, as the plan's bench table was made:

    k_turn_per_kmh=0.00022 turn_ped_lead_s=0.5      D5-1
    bank_lead_share=1.0                             D5-2
    beta_rest_ball=0.01                             D5-3
    rho_d_scale=1.7                                 D5-4 (0.40 over 0.24 at 200 km/h)

Each `key=value` must be its own argument. `key=value` sets a `one_law` profile value, a top-level profile value, or a
yaw-model value (n_r, n_b, n_d, kap, rest, k_ball). `kick=<deg>` instead of a
turn: the nose is put that far off at 5 s and the law holds its heading.

Prints per case: how far the heading plan, the speed vector and the nose went
past the goal; the nose's largest error from 10 s and from 20 s after the
roll-out (bank under 5 deg, within 15 deg of the goal); swings counted after the roll-out (times the
nose's error changes sign with more than 0.3 deg between); the largest pedal
movement from the start and its largest rate; the largest bank; height.
`BENCH_TRACE=1` prints one line a second.
--]==]

local ROOT = os.getenv("BENCH_ROOT") or "aircraft-layer/"
local P = dofile(ROOT .. "dcs-export/Petrobrain/flight_profile.lua").PROFILES["Mi-24P"]
local L = dofile(os.getenv("ONE_LAW_LUA") or (ROOT .. "dcs-export/Petrobrain/flight_law_one.lua"))
local S = dofile(ROOT .. "dcs-export/Petrobrain/flight_signals.lua")
local T = dofile(ROOT .. "tests/one_law_toy.lua")

local function wrap180(a) return (a + 180.0) % 360.0 - 180.0 end

local YAW = {
    [200] = { n_r = 1.5, n_b = 1.0, n_d = 35.0, kap = 0.40, rest = 2.0, k_ball = 0.022 },
    [250] = { n_r = 2.0, n_b = 1.0, n_d = 35.0, kap = 0.50, rest = 0.0, k_ball = 0.039 },
}
YAW[150] = { n_r = 1.1, n_b = 1.0, n_d = 35.0, kap = 0.40, rest = 2.0, k_ball = 0.015 } -- inferred, not flown

local cfg = {}
for k, v in pairs(P.one_law) do cfg[k] = v end
local prof = {}
for k, v in pairs(P) do prof[k] = v end
prof.one_law = cfg
local over = {}
local kick = nil
local cases = nil
do
    local v, turn = tonumber(arg[1] or ""), tonumber(arg[2] or "")
    if v and turn then cases = { { v, turn } } end
    for i = 1, #arg do
        local k, val = string.match(arg[i], "^([%w_]+)=([%-%d%.]+)$")
        if k == "kick" then kick = tonumber(val)
        elseif k and YAW[200][k] ~= nil then over[k] = tonumber(val)
        elseif k and prof[k] ~= nil and cfg[k] == nil then prof[k] = tonumber(val)
        elseif k then cfg[k] = tonumber(val) end
    end
end
-- `k_turn_per_kmh=<x>`: the turn's expected pedal as a line through zero
-- (a candidate law reads `k_turn_table`; the built law ignores it).
if cfg.k_turn_per_kmh ~= nil then
    local k = cfg.k_turn_per_kmh
    cfg.k_turn_table = { { 50.0, 50.0 * k }, { 300.0, 300.0 * k } }
    cfg.turn_ped_max = cfg.turn_ped_max or 0.5
end
cases = cases or { { 200, 90 }, { 200, -90 }, { 200, 30 }, { 200, 20 }, { 250, 90 }, { 250, -90 },
    { 250, 30 }, { 250, 20 }, { 150, 90 } }

if kick and not (tonumber(arg[1] or "") and tonumber(arg[2] or "")) then
    cases = { { 200, 0 }, { 250, 0 } }
end

T.LIMITS.max_turn_bank_deg = tonumber(os.getenv("BANK_LIMIT") or "30")

local N, CUR = nil, nil
local base_measured = T.measured
T.measured = function(p, sig, profile)
    local m = base_measured(p, sig, profile)
    if N == nil then
        -- The nose starts at rest on the speed vector, before the take reads it.
        local y = CUR
        N = { y = y, psi = (p.psi - y.rest) % 360.0, r = 0.0, beta = y.rest, d0 = -p.ck.d, c0 = p.ck.c }
    end
    m.psi_deg = N.psi
    m.psi_dot_deg_s = N.r
    m.r_deg_s = N.r
    m.sideslip_deg, m.sideslip_valid = N.beta, true
    m.ball = profile.ball_centre + N.y.k_ball * (N.beta - N.y.rest)
    return m
end

local function step_yaw(p, dt)
    local y = N.y
    N.beta = wrap180(p.psi - N.psi)
    local r_dot = y.n_b * (N.beta - y.rest) - y.n_r * N.r
        + y.n_d * ((-p.ck.d) - N.d0) - y.kap * y.n_d * (p.ck.c - N.c0)
    N.r = N.r + r_dot * dt
    N.psi = (N.psi + N.r * dt) % 360.0
    N.beta = wrap180(p.psi - N.psi)
end

print(string.format("law %s, bank limit %.0f deg%s", os.getenv("ONE_LAW_LUA") or "as built",
    T.LIMITS.max_turn_bank_deg, kick and string.format(", nose kicked %.1f deg at 5 s", kick) or ""))
print("km/h  turn | plan past  vector past  nose past | nose +10 s  +20 s  swings | pedal max  rate max | bank max | height")
for _, case in ipairs(cases) do
    local v, turn = case[1], case[2]
    if kick then turn = 0 end
    local y = {}
    for k, val in pairs(YAW[v] or YAW[200]) do y[k] = over[k] or val end
    local goal, dir = nil, turn >= 0 and 1.0 or -1.0
    local past_p, past_v, past_n = -1e9, -1e9, -1e9
    local h0, hmin, hmax = nil, 1e9, -1e9
    local t_roll, banked, e10, e20 = nil, false, 0.0, 0.0
    local swings, last_sign, ped_max, ped_rate, prev_d = 0, 0, 0.0, 0.0, nil
    local kicked = false
    local bank_max = 0.0
    local dur = 75.0
    N, CUR = nil, y
    T.run_case(L, S, prof, { v_kmh = v, c = 0.3, h_m = 500.0 }, function(st, p)
        goal = (st.heading_goal_deg + turn) % 360.0
        st.heading_goal_deg = goal
        st.alt_goal_m = p.h
        h0 = p.h
        return st
    end, dur, function(p, st, cmd)
        step_yaw(p, p.law_dt)
        if kick and not kicked and p.t >= 5.0 then
            N.psi = (N.psi + kick) % 360.0
            kicked = true
            t_roll = p.t
        end
        local en = wrap180(N.psi - goal) * dir
        local ev = wrap180(p.psi - y.rest - goal) * dir
        local ep = wrap180(st.ref_hdg.x - goal) * dir
        past_p, past_v, past_n = math.max(past_p, ep), math.max(past_v, ev), math.max(past_n, en)
        if math.abs(p.phi) > 10.0 then banked = true end
        if banked and t_roll == nil and math.abs(p.phi) < 5.0 and math.abs(wrap180(goal - p.psi + y.rest)) < 15.0 then
            t_roll = p.t
        end
        if t_roll ~= nil then
            if p.t >= t_roll + 10.0 then e10 = math.max(e10, math.abs(en)) end
            if p.t >= t_roll + 20.0 then e20 = math.max(e20, math.abs(en)) end
            local s = en > 0.3 and 1 or (en < -0.3 and -1 or 0)
            if s ~= 0 and s ~= last_sign then
                if last_sign ~= 0 then swings = swings + 1 end
                last_sign = s
            end
        end
        bank_max = math.max(bank_max, math.abs(p.phi))
        ped_max = math.max(ped_max, math.abs(-cmd.d - N.d0))
        if prev_d ~= nil then ped_rate = math.max(ped_rate, math.abs(cmd.d - prev_d) / p.law_dt) end
        prev_d = cmd.d
        hmin, hmax = math.min(hmin, p.h - h0), math.max(hmax, p.h - h0)
        if os.getenv("BENCH_TRACE") and math.floor(p.t / 1.0) ~= math.floor((p.t - p.law_dt) / 1.0) then
            print(string.format("  t %5.1f plan %6.2f vec %6.2f nose %6.2f bank %6.2f want %6.2f beta %5.2f rest %5.2f"
                .. " ball %6.3f ped %6.3f coll %5.2f", p.t, ep, ev, en, p.phi, st.dbg_phi_star or 0.0, N.beta,
                st.beta_rest or 0.0, T.measured(p, {}, prof).ball, -cmd.d - N.d0, p.ck.c))
        end
    end)
    print(string.format("%4d %5d | %9.1f  %11.1f  %9.1f | %9.1f  %5.1f  %6d | %9.2f  %8.2f | %8.1f | %5.1f to %4.1f",
        v, turn, past_p, past_v, past_n, e10, e20, swings, ped_max, ped_rate, bank_max, hmin, hmax))
end
