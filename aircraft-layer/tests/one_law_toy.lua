--[[
BL-B154 Stage 1 toy plant (`plans/flight-law-one-law/plan.md`, section 6,
"Toy plant": sanity only, the user's rule; it gets the coupled raise and an
unstable nose term so the tests have something to hold; no tuning on it).
Video game add-on context: a crude stand-in for the simulated Mi-24P of DCS
World, used only by `tests/test_flight_law_one_lua.py`.

What it is, and every choice in it (implementation-stage1.md lists them):

- A point mass with attitude. Load `n` (g, along the body's up axis) is the
  load at the start plus the lift cell (6.5 m/s^2 per 1.0, 1.13) times the
  collective moved since. Upward acceleration g*(n*cos(bank)*cos(nose) - 1);
  forward g*(sin(level nose at this speed) - n*sin(nose)), so the nose of the
  level angle-of-attack table holds a speed and a lower nose speeds up;
  sideways n*g*sin(bank), turning the heading in a coordinated turn.
- Pitch: the law's own stick cell (speed and load) times `true_scale`, the
  roll stick's cross cell, the raise's own nose-up (23 deg/s^2 per 1.0 at
  275 km/h, measured; scaled by `rho_s` below 275) arriving 0.3 s after the
  collective, and an unstable term on the pitch rate the turn does not
  explain: zero with the collective at 0.6 and below, growing in a straight
  line to the setting's growth rate at its collective, continued on that line
  (test (o4): 1/1.04 s at 0.92, measured; 1/0.65 s at 0.96, inferred), or one
  growth rate at every collective (`sigma_const`, tests (o1) to (o3)). No
  other pitch damping ("the measured pitch-up and nothing more").
- Roll: the law's roll cell, its stick and pedal cross cells, and a roll
  damping of 2.5 /s (measured 2.2 to 3.3 /s, Stage 0).
- Controls: written -> transport delay (`delay_s`, default one law step) ->
  first-order lag (`act_tau_s`, 0.09 s, Stage 0) -> cockpit position (what the
  estimator reads) -> effect on the airframe `effect_steps` law steps later
  (2 stick, 1 collective, 2 roll stick, 0 pedals, 1.13). Optionally the
  stick's rate is held to a change of `stick_accel` /s^2 (test (o3)).
- The start state is held: the load, the trim stick (`s_ref`) and the
  collective the raise's nose-up counts from (`c_ref`) are those of the start
  unless given; the estimator is primed on the frozen start state.
- Rotor RPM by collective, steady 96 % low to 89.3 % at 0.86 and 87 % at the
  top (Stage 0, measured shape), reached with a 1 s lag. Engines 92 % (`eng`).
- Optional, off by default, for test (aa) only (plan 1.14, `bench/turns.lua`):
  a nose that does not sit on the speed vector. The toy's heading is the
  speed vector's; the nose is that less a sideslip which goes, with a lag
  `lag` s, to `rest` + `t_beta` x the speed vector's turn rate + `k_c` x the
  collective less its 4 s average (deg; fitted by eye to the 2026-12-05
  flight and nothing else). The law then reads the nose's heading and rate,
  and the sideslip unless `beta_mode` says it is "missing", "nan", or
  missing from `drop_at` s on.
- Optional, off by default, for the amendment 5 tests (plan 1.15 (2),
  `bench/pedal_lead.lua`): a nose that the PEDALS move, fitted to card 1's
  flight of 2026-12-05 (`bench/yaw_fit.py`; the nose within 0.34 to 0.48 deg
  rms). beta = the speed vector's heading less the nose's; r_dot = n_b x
  (beta - rest) - n_r x r + n_d x (pedals right - at the start) - kap x n_d x
  (collective - at the start); the ball is the profile's centre + k_ball x
  (beta - rest). `T.YAW_FIT` holds the fitted values by km/h. The law reads
  the nose's heading and rate, the sideslip and the ball. Two more options
  on it, both off by default (plan 1.18 (3), D8-4): `rest_of(km/h)` makes
  `rest` follow the toy's speed every step (an aircraft whose sideslip at
  rest moves with its speed), and `beta0` starts the sideslip there instead
  of at `rest`, with the pedals out by what holds it (the ball out at a take).
  One more, off by default (plan 1.20 (2b), test (bl)): `ball_c`, ball per
  1.0 of collective above the start's, so the ball centres at a sideslip
  that moves with the collective by -`ball_c` / `k_ball` deg per 1.0 (card
  8 at 150 km/h: 0.058, so 7.1 deg per 1.0 with `k_ball` 0.0082; at 200
  km/h 2.2 deg per 1.0; at 250 km/h nothing).
- BL-21 stage 2f, point 1, off by default: `settle = { d_p, h_p, d_r, h_r }`
  (1/s, 1/s^2), the Mi-8's own measured settle-to-attitude on pitch/roll
  rate (third flight, "A held stick settles at an attitude, not at a
  rate", `rate' = a*stick + d*rate + h*attitude change`) -- an ADDITIONAL
  term on `q_dot`/`p_dot`, `d*(the toy's own rate, deg/s) + h*(the
  attitude's own change from the take, deg)`; `d`/`h` are unit-invariant
  per radian-vs-degree (both linear in the angle), so no RAD/DEG factor
  is needed to use them against the toy's degree-valued state. Sanity
  only, same as the rest of this plant: never read by the law itself
  (plan point 1, "`d`/`h` never enter the law").
- The ground of card 8b row 10 as recorded (plan 1.20 (5), test (bg)),
  `T.CARD8B_ROW10`: DCS's own sea-level ground height under the flown track
  every 50 m from t 262 s to the crest (`m_alt - m_agl` against the distance
  flown, `bench/ground_perf.py`'s `CARD8B`), as `{distance m, height m}`
  knots; a test lays it along the toy's track north.
- Optional, off by default, for test (ai) (plan 1.15 (4), D5-6): lift that
  falls with the rotor RPM, `rpm_lift` = { g_per_pct = g of load lost per %
  of rotor RPM under the start's }. From 1.14 (2): at 250 km/h a collective
  0.72 higher gave about 0.1 g where the lift cell predicts 0.43 g, with the
  rotor from 95.4 % to 89.3 %, so (0.43 - 0.1) / 6.1 = 0.054 g per %.
- Lift lost to the vertical speed (plan 1.16 (2), D6-4): `lift_per_vs` m/s^2
  of upward acceleration per m/s of vertical speed, taken off the upward
  acceleration. Fitted on card 2's two height changes and card 1's climb
  (0.50, 0.50, 0.54 at 200 km/h, `bench/lift_per_vs_fit.py`): the rotor bites
  less with the air coming at the disc from above. One number at every speed
  and both ways; on by default at 0.5, so every bench case flies with it; 0 is
  the toy before amendment 6.
- Ground (plan 1.19 (5), amendment 9), off by default: `ground(x, z)` is the
  ground's sea-level height under a world point (x north, z east, m; the toy
  starts at 0, 0). With it the toy keeps its position, its height is a
  sea-level height (`h_m` at the start is the height above the ground there),
  the radar height is that less the ground under it, and the law is handed a
  `measured.terrain` built the way `run_active_frame` builds it: a grid laid
  every `grid.every_s` (1 s) along the nose at the position `grid.age_s`
  (1.5 s) earlier, the point beneath and rows every `step_m` (200 m) to
  `reach_m` (1000 m) at columns 0 and +-`half_m` (200 m) (body-layer's
  `compose_terrain_grid`), projected each step against the present position
  and nose. Before the first grid the toy is taken to have flown straight.
- A speed that lends height when it slows (plan 1.19 (5)), off by default:
  `lend` (share, 1 = energy kept) adds `lift_per_vs` x V x the deceleration /
  g to the upward acceleration, so a steady deceleration `a` adds V a / g to
  the climb the toy holds (the bench's own form: 0.8 m/s^2 at 250 km/h is
  5.7 m/s of climb).
- Optional, off by default (the Gazelle): `true_lift_cell`, the plant's own
  m/s^2 per 1.0 of collective in place of the profile's; `torque` = { at_0,
  per_arg (% at the collective argument 0, and per 1.0 of it; the argument is
  (collective + 1) / 2), lag_s, gauge_err (% the gauge reads over the truth),
  lamp_pct, blink_s, steady_pct (the lamp, by the true torque: lit for the
  first half of every `blink_s` from `lamp_pct`, steady from `steady_pct`),
  lamp_from_s, lamp_to_s (lit by force, blinking), missing_from_s (the gauge
  gives no reading from there) }.
- The horizontal ground speed is handed over as `v_g` (the toy's speed) in
  every case; without `ground` the radar height is `h` and the sea-level height
  `h` + 100 as before, so the ground under it is flat (the sea). So are, since
  amendment 14, its parts along and across the nose (`v_g_f` the speed, `v_g_r`
  0) and lambda from `v_g_f` as `flight_control.lua`'s `law_lambda` makes it
  (1 at 80 km/h and up): a harness without them reads as forward flight.
- Slow flight (plan 1.25 (6), amendment 14), off by default: `slow` = { wind_n,
  wind_e (m/s, steady), stop (the right pedal's real stop, + right; 0.678, the
  stops off), n_d (deg/s^2 per 1.0 of pedal, 35 as `T.YAW_FIT`), n_r (/s, 0.5),
  kap (right pedal per 1.0 of collective, 0.37: `rho_d_table` at 50 km/h), n_b
  (deg/s^2 per deg of sideslip, 1.0), fin_kmh (the tail's effect is full at
  this IAS and falls in a straight line to none at rest, 60), side_drag (/s,
  0.1), relief (right pedal the fin takes off the tail rotor at its full
  effect, 0.25: the pedal gets room back with speed), learnt (false: the law is
  handed no learnt stop at all, as `flight_control.lua`'s learner before the
  pedal has once been pinned; plan 1.26 (4); the plant keeps `stop`) }. Under the first point of `alpha_level_table` (50 km/h) the level
  nose falls in a straight line to 0 at rest, so it acts as drag both ways.
  The toy then keeps a ground velocity apart from its heading, which is the
  nose's: the air is the ground velocity less the wind, IAS the air along the
  nose (never under 0), the sideslip its angle off the nose; the bank pushes
  sideways and the side drag resists; the pedals and the collective's torque
  turn the nose (the right pedal that holds it at the start, `d`, less `kap` x
  the collective moved, less the fin's `relief`), the fin turns it toward
  the air by its effect, and
  the pedal cannot pass `stop`. No growth term (`sigma_const` 0 unless
  given). Two tables by km/h of air along the nose replace `relief` and the
  level collective that does not move with speed: `need_d` (the right pedal
  that holds the nose at the level collective) and `need_c` (that collective);
  the start's pedal and collective are read from them unless given.
  `accel_c`: more of that collective per m/s^2 of speeding up and m/s of
  speed (the power it takes). `brake_c`: as much less per m/s^2 of slowing
  (`accel_c` unless given).
  The law is handed lambda, the ground speeds, the nose's heading and
  rate, the sideslip and `stop` as the learnt right stop (unless `learnt` is
  false).
--]]

local T = {}

local G = 9.81
local RAD = math.pi / 180.0
local DEG = 180.0 / math.pi

local function interp(tbl, x)
    if x <= tbl[1][1] then return tbl[1][2] end
    for i = 2, #tbl do
        if x <= tbl[i][1] then
            local x0, y0, x1, y1 = tbl[i - 1][1], tbl[i - 1][2], tbl[i][1], tbl[i][2]
            return y0 + (y1 - y0) * (x - x0) / (x1 - x0)
        end
    end
    return tbl[#tbl][2]
end

-- The level nose in slow flight, deg: the table from its first point up,
-- a straight line to 0 at rest under it.
function T.slow_level(cfg, u_kmh)
    local first = cfg.alpha_level_table[1]
    if u_kmh >= first[1] then
        return interp(cfg.alpha_level_table, u_kmh)
    end
    -- A table starting at 0 km/h (the Mi-8's own) has no lower speed to
    -- extrapolate a line through the origin toward -- hold the first point
    -- flat instead of dividing by `first[1] == 0.0` (nan/inf, reached only
    -- when the air itself runs backward, which a deceleration-to-hover
    -- case can transiently do).
    if first[1] == 0.0 then
        return first[2]
    end
    return first[2] * u_kmh / first[1]
end

-- The air along and across the nose in slow flight, m/s.
function T.slow_air(p)
    local sl = p.slow
    local an, ae = p.vn - sl.wind_n, p.ve - sl.wind_e
    local c, s = math.cos(p.psi * RAD), math.sin(p.psi * RAD)
    return an * c + ae * s, -an * s + ae * c
end

local RPM_BY_C = { { -1.0, 96.5 }, { 0.1, 96.0 }, { 0.37, 95.3 }, { 0.61, 94.6 }, { 0.86, 89.3 }, { 1.0, 87.0 } }

-- BL-21 stage 2f review, point 3: two SEPARATE single-flight curves, not
-- one merged table (the second flight's own collective ran 0.05 to 0.13
-- higher than the first's at every speed, "a heavier aircraft would
-- explain it" -- the two are not one aircraft's one curve).
--
-- Flight 1 (bare aircraft, "Level trim"/"Power"): 0.03 descending at 115
-- km/h -> 99.6 %, 0.30 level at 103 km/h -> 97.0 %, 0.60 level at 232
-- km/h -> 95.7 %, 0.75 fast level -> 94.0 %, 0.80 climbing -> 91 % (the
-- rotor was still falling through 94 to 91, so this is the low end of
-- that fall, not a fully steady read), 1.0 full collective -> 84.6 %
-- (below the 88 % floor -- the whole reason `rpm_zero_pct` is raised to
-- 90 for this aircraft).
local RPM_BY_C_MI8_FLIGHT1 = {
    { 0.03, 99.6 }, { 0.30, 97.0 }, { 0.60, 95.7 }, { 0.75, 94.0 },
    { 0.80, 91.0 }, { 1.0, 84.6 },
}

-- Flight 2 (SAU pitch/roll on, "Second flight"): the level-trim table's
-- own six points, by increasing collective -- 0.41 at 103 km/h -> 97.0 %,
-- 0.44 at 153 -> 96.8 %, 0.47 at 63 -> 96.7 %, 0.55 at 202 -> 96.2 %, 0.66
-- at the hover -> 95.8 %, 0.71 at 233 -> 95.3 % -- plus the climb point:
-- 0.92 held steady for 10 s -> 90.7 %, climbing 12 m/s at 120 km/h.
local RPM_BY_C_MI8_FLIGHT2 = {
    { 0.41, 97.0 }, { 0.44, 96.8 }, { 0.47, 96.7 }, { 0.55, 96.2 },
    { 0.66, 95.8 }, { 0.71, 95.3 }, { 0.92, 90.7 },
}

-- The pedal-moved nose fitted to card 1 (plan 1.15 (2)): n_r /s, n_b deg/s^2
-- per deg, n_d deg/s^2 per 1.0 of pedal, kap pedal per 1.0 of collective,
-- rest deg (the sideslip at rest), k_ball ball per deg. 200 and 250 km/h
-- fitted; 150 km/h inferred, not flown (`bench/pedal_lead.lua`).
T.YAW_FIT = {
    [150] = { n_r = 1.1, n_b = 1.0, n_d = 35.0, kap = 0.40, rest = 2.0, k_ball = 0.015 },
    [200] = { n_r = 1.5, n_b = 1.0, n_d = 35.0, kap = 0.40, rest = 2.0, k_ball = 0.022 },
    [250] = { n_r = 2.0, n_b = 1.0, n_d = 35.0, kap = 0.50, rest = 0.0, k_ball = 0.039 },
}

-- Card 8b row 10's ground (see the header), {distance m, sea-level height m}.
T.CARD8B_ROW10 = {
    { 0, 393.3 }, { 51, 402.2 }, { 102, 411.7 }, { 151, 421.1 }, { 200, 429.5 }, { 252, 437.9 },
    { 302, 444.4 }, { 351, 449.3 }, { 400, 454.8 }, { 452, 459.1 }, { 501, 460.4 }, { 550, 453.8 },
    { 602, 447.4 }, { 651, 445.2 }, { 702, 444.9 }, { 751, 443.7 }, { 800, 438.9 }, { 851, 436.1 },
    { 901, 432.8 }, { 952, 427.9 }, { 1001, 423.4 }, { 1051, 419.3 }, { 1101, 417.0 },
    { 1151, 418.1 }, { 1201, 419.1 }, { 1251, 411.5 }, { 1301, 401.9 }, { 1351, 392.3 },
    { 1401, 404.9 }, { 1451, 419.5 }, { 1503, 434.5 }, { 1552, 443.4 }, { 1602, 451.3 },
    { 1651, 449.6 }, { 1702, 439.4 }, { 1751, 433.5 }, { 1800, 427.3 }, { 1852, 426.4 },
    { 1901, 429.4 }, { 1950, 432.4 }, { 2003, 441.4 }, { 2051, 451.4 }, { 2103, 462.2 },
    { 2151, 484.2 }, { 2202, 511.2 }, { 2251, 511.6 }, { 2302, 509.7 }, { 2350, 509.0 },
    { 2401, 508.4 }, { 2451, 503.0 }, { 2501, 498.8 }, { 2550, 515.9 }, { 2602, 528.5 },
    { 2650, 538.8 }, { 2702, 551.7 }, { 2751, 541.5 }, { 2802, 536.4 }, { 2852, 544.0 },
    { 2902, 556.1 }, { 2951, 566.1 }, { 3000, 577.0 }, { 3052, 590.0 }, { 3102, 592.9 },
    { 3152, 587.7 }, { 3200, 583.6 }, { 3252, 590.1 }, { 3301, 596.2 }, { 3351, 602.8 },
    { 3401, 609.4 }, { 3451, 613.2 }, { 3501, 622.5 }, { 3552, 631.2 }, { 3602, 629.9 },
    { 3652, 644.0 }, { 3702, 666.0 }, { 3752, 684.3 }, { 3802, 703.5 }, { 3851, 722.8 },
    { 3902, 746.5 }, { 3951, 763.5 }, { 4002, 784.2 }, { 4051, 801.4 }, { 4101, 817.8 },
    { 4150, 829.2 }, { 4202, 839.3 }, { 4252, 848.6 }, { 4302, 860.2 }, { 4352, 867.8 },
    { 4402, 879.1 }, { 4451, 887.3 }, { 4502, 888.4 }, { 4552, 877.6 }, { 4602, 865.7 },
}

-- `opts`: v_kmh, h_m, nose_deg (default the level nose), bank_deg, w_mps,
-- c (collective at the start), s, l, d (cockpit at the start), c_ref (the
-- collective the raise's nose-up is counted from; default `c`), growth
-- = { rate = 1/s, at_c = collective }, true_scale, delay_s, act_tau_s,
-- stick_accel, q_deg_s, cfg (the profile's `one_law`), law_dt, lift_per_vs, eng (%),
-- ground, grid, lend (amendment 9; see the header), settle (see the
-- header), true_gp_table/true_gr_table (the plant's own measured stick-gain
-- by speed, km/h -> deg/s^2, in place of the profile's own cells), rpm_by_c
-- (the collective -> RPM table, default `RPM_BY_C`; pass
-- `T.RPM_BY_C_MI8_FLIGHT1` or `T.RPM_BY_C_MI8_FLIGHT2` for the Mi-8, never
-- one table for both)
-- (m/s^2 per m/s), nose = {
-- rest, t_beta, k_c, lag, beta_mode, drop_at } (off when nil), limits (the
-- case's limits; default `T.LIMITS`).
function T.new(opts)
    local cfg = opts.cfg
    local p = {
        cfg = cfg,
        law_dt = opts.law_dt or 0.038,
        lift_per_vs = opts.lift_per_vs or 0.5,
        V = (opts.v_kmh or 200.0) / 3.6,
        h = opts.h_m or 1000.0,
        w = opts.w_mps or 0.0,
        psi = opts.psi_deg or 0.0,
        phi = opts.bank_deg or 0.0,
        q = opts.q_deg_s or 0.0,
        p = 0.0,
        growth = opts.growth or { rate = 1.0 / 1.04, at_c = 0.92 },
        -- A growth rate at every collective (tests (o1) to (o3)), 1/s.
        sigma_const = opts.sigma_const,
        true_scale = opts.true_scale or 1.0,
        delay_s = opts.delay_s or 0.038,
        act_tau_s = opts.act_tau_s or 0.09,
        effect_steps = opts.effect_steps or { s = 2, l = 2, c = 1, d = 0 },
        stick_accel = opts.stick_accel,
        stick_rate = 0.0,
        t = 0.0,
        steps = 0,
    }
    p.theta = opts.nose_deg or interp(cfg.alpha_level_table, p.V * 3.6)
    local c = opts.c or 0.4
    if opts.c == nil and opts.slow ~= nil and opts.slow.need_c ~= nil then
        c = interp(opts.slow.need_c, p.V * 3.6)
    end
    p.ck = { s = opts.s or 0.0, l = opts.l or 0.0, c = c, d = opts.d or 0.0 }
    p.ref = { s = opts.s_ref or p.ck.s, l = p.ck.l, c = opts.c_ref or c, d = p.ck.d }
    p.n0 = opts.n0 or 1.0 / (math.cos(p.phi * RAD) * math.cos(p.theta * RAD))
    p.c0 = c
    -- The angle of attack reads the level table's value in the start state.
    local gamma = math.atan2(p.w, p.V) * DEG
    p.alpha_off = interp(cfg.alpha_level_table, p.V * 3.6) - (p.theta - gamma)
    p.rpm_by_c = opts.rpm_by_c or RPM_BY_C
    p.rpm = interp(p.rpm_by_c, c)
    p.rpm0 = p.rpm
    p.rpm_lift = opts.rpm_lift
    -- Engines 92 % unless `eng` holds them elsewhere (amendment 2a's 78.5 %).
    p.eng = opts.eng or 92.0
    -- Histories, newest first: written commands (transport delay), cockpit
    -- positions (effect delay), collective (the raise's nose-up, 0.3 s).
    p.written = {}
    p.ck_hist = {}
    p.c_hist = {}
    local hist_c = opts.c_hist or c
    for i = 1, 40 do
        p.ck_hist[i] = { s = p.ck.s, l = p.ck.l, c = p.ck.c, d = p.ck.d }
        p.c_hist[i] = type(hist_c) == "function" and hist_c(i) or hist_c
    end
    p.acc = { f = 0.0, r = 0.0, u = 0.0 }
    p.acc_hist = {}
    p.max = { q_abs = 0.0, theta = p.theta, theta_min = p.theta, bank_abs = math.abs(p.phi), c = c,
        c_rate = 0.0, s_rate = 0.0, r_abs = 0.0 }
    if opts.nose ~= nil then
        local nose = opts.nose
        p.nose = {
            rest = nose.rest, t_beta = nose.t_beta, k_c = nose.k_c, lag = nose.lag,
            beta_mode = nose.beta_mode, drop_at = nose.drop_at,
            beta = nose.rest, c_slow = c, rate = 0.0,
        }
        p.nose.psi = (p.psi - nose.rest) % 360.0
    end
    if opts.slow ~= nil then
        local o = opts.slow
        p.slow = {
            wind_n = o.wind_n or 0.0, wind_e = o.wind_e or 0.0, stop = o.stop or 0.678,
            n_d = o.n_d or 35.0, n_r = o.n_r or 0.5, kap = o.kap or 0.37, n_b = o.n_b or 1.0,
            fin_kmh = o.fin_kmh or 60.0, side_drag = o.side_drag or 0.1, relief = o.relief or 0.25,
            learnt = o.learnt ~= false, need_d = o.need_d, need_c = o.need_c,
            accel_c = o.accel_c or 0.0, brake_c = o.brake_c or o.accel_c or 0.0,
        }
        if p.slow.need_d ~= nil and opts.d == nil then
            p.ck.d = -interp(p.slow.need_d, p.V * 3.6)
            p.ref.d = p.ck.d
            for i = 1, 40 do p.ck_hist[i].d = p.ck.d end
        end
        -- The start's speed is the ground speed along the nose.
        p.vn = p.V * math.cos(p.psi * RAD)
        p.ve = p.V * math.sin(p.psi * RAD)
        p.r = 0.0
        p.sigma_const = opts.sigma_const or 0.0
        p.V = math.max(T.slow_air(p), 0.0)
        -- The pedal that holds the nose at the start, with the fin's share.
        p.slow.d0 = -p.ck.d + math.max(0.0, math.min(1.0, p.V * 3.6 / p.slow.fin_kmh)) * p.slow.relief
        p.theta = opts.nose_deg or T.slow_level(cfg, p.V * 3.6)
        p.n0 = opts.n0 or 1.0 / (math.cos(p.phi * RAD) * math.cos(p.theta * RAD))
        p.alpha_off = interp(cfg.alpha_level_table, p.V * 3.6)
            - (p.theta - math.atan2(p.w, math.max(p.V, 0.1)) * DEG)
        p.max.theta, p.max.theta_min = p.theta, p.theta
    end
    if opts.ground ~= nil then
        local g = opts.grid or {}
        p.ground = opts.ground
        p.x, p.z = 0.0, 0.0
        p.h = (opts.h_m or 1000.0) + opts.ground(0.0, 0.0)
        p.grid = {
            reach_m = g.reach_m or 1000.0, step_m = g.step_m or 200.0, half_m = g.half_m or 200.0,
            every_s = g.every_s or 1.0, age_s = g.age_s or 1.5,
        }
        p.poses = {}
        p.grid_pts = nil
        p.grid_t = 0.0
    end
    p.lend = opts.lend
    if opts.settle ~= nil then
        p.settle = opts.settle
        p.settle_theta0, p.settle_phi0 = p.theta, p.phi
    end
    -- BL-21 stage 3, bench only: the still-stick flight's own slow,
    -- uncorrected bank drift ("Bank drifted from -3 deg and settled at
    -- -9.4 deg... nothing corrected it", about 6 deg in 20 s) -- an
    -- unforced relaxation of `phi` toward the take's own bank plus
    -- `drift.bank_deg`, time constant `drift.tau_s` (default 5.0, chosen
    -- so 1-e^(-20/5) = 0.98 of 6 deg is in by 20 s). Off by default.
    if opts.drift ~= nil then
        p.drift = { bank_deg = opts.drift.bank_deg or 0.0, tau_s = opts.drift.tau_s or 5.0, phi0 = p.phi }
    end
    -- The plant's own stick-to-rate gain, km/h -> deg/s^2, in place of the
    -- profile's (`true_scale` only reaches pitch, and only as a single
    -- scalar): a measured mismatch between what the aircraft actually does
    -- and what the law's profile models it as.
    p.true_lift_cell = opts.true_lift_cell
    if opts.torque ~= nil then
        p.torque = {}
        for k, v in pairs(opts.torque) do p.torque[k] = v end
        p.torque.now = T.torque_at(p.torque, c)
    end
    p.true_gp_table = opts.true_gp_table
    p.true_gr_table = opts.true_gr_table
    if opts.yaw ~= nil then
        local y = {}
        for k, v in pairs(opts.yaw) do y[k] = v end
        if y.rest_of ~= nil then y.rest = y.rest_of(p.V * 3.6) end
        local b0 = y.beta0 or y.rest
        y.psi = (p.psi - b0) % 360.0
        y.r = 0.0
        y.beta = b0
        -- The pedals at the start hold the nose at `b0`: no yaw acceleration.
        y.d0 = -p.ck.d + y.n_b * (b0 - y.rest) / y.n_d
        y.c0 = c
        p.yaw = y
    end
    if p.ground ~= nil then
        -- The first grid: laid from where a straight-flying toy was `age_s` ago.
        local back = p.V * p.grid.age_s
        local r = T.nose_psi(p) * RAD
        T.lay_grid(p, p.x - back * math.cos(p.psi * RAD), p.z - back * math.sin(p.psi * RAD), r)
    end
    return p
end

-- The steady torque, %, at collective `c`.
function T.torque_at(tq, c)
    return tq.at_0 + tq.per_arg * (c + 1.0) / 2.0
end

local function step_torque(p, dt)
    local tq = p.torque
    if tq == nil then return end
    tq.now = tq.now + (T.torque_at(tq, p.ck.c) - tq.now) * (1.0 - math.exp(-dt / tq.lag_s))
end

-- What the torque gauge and the lamp show: percent (nil: no reading), 0 or 1.
local function torque_shown(p)
    local tq = p.torque
    local pct = tq.now + (tq.gauge_err or 0.0)
    if tq.missing_from_s ~= nil and p.t >= tq.missing_from_s then pct = nil end
    local forced = tq.lamp_from_s ~= nil and p.t >= tq.lamp_from_s and p.t < tq.lamp_to_s
    local lit = tq.now >= tq.steady_pct
        or ((forced or tq.now >= tq.lamp_pct) and p.t % tq.blink_s < 0.5 * tq.blink_s)
    return pct, lit and 1.0 or 0.0
end

-- The nose's heading, deg: the speed vector's unless a nose option is on.
function T.nose_psi(p)
    if p.yaw ~= nil then return p.yaw.psi end
    if p.nose ~= nil then return p.nose.psi end
    return p.psi
end

-- body-layer's `compose_terrain_grid` at (x, z) along nose heading `r` (rad),
-- answered with the toy's ground.
function T.lay_grid(p, x, z, r)
    local g = p.grid
    local nx, nz = math.cos(r), math.sin(r)
    local rx, rz = -math.sin(r), math.cos(r)
    local pts = { { x, z, p.ground(x, z) } }
    local rows = math.floor(g.reach_m / g.step_m + 0.5)
    for row = 1, rows do
        local d = row * g.step_m
        for _, off in ipairs({ 0.0, -g.half_m, g.half_m }) do
            local px, pz = x + d * nx + off * rx, z + d * nz + off * rz
            pts[#pts + 1] = { px, pz, p.ground(px, pz) }
        end
    end
    p.grid_pts = pts
end

-- The height above the ground under the toy, m.
function T.agl(p)
    if p.ground == nil then return p.h end
    return p.h - p.ground(p.x, p.z)
end

local function wrap180(deg)
    return (deg + 180.0) % 360.0 - 180.0
end

-- The optional nose after one law step `dt` (see the header).
local function step_nose(p, dt)
    local n = p.nose
    n.c_slow = n.c_slow + (p.ck.c - n.c_slow) * math.min(1.0, dt / 4.0)
    local eq = n.rest + n.t_beta * (p.psi_dot or 0.0) + n.k_c * (p.ck.c - n.c_slow)
    n.beta = n.beta + (eq - n.beta) * math.min(1.0, dt / n.lag)
    local psi = (p.psi - n.beta) % 360.0
    n.rate = wrap180(psi - n.psi) / dt
    n.psi = psi
end

-- The pedal-moved nose after one law step `dt` (see the header).
local function step_yaw(p, dt)
    local y = p.yaw
    if y.rest_of ~= nil then y.rest = y.rest_of(p.V * 3.6) end
    y.beta = wrap180(p.psi - y.psi)
    local r_dot = y.n_b * (y.beta - y.rest) - y.n_r * y.r
        + y.n_d * ((-p.ck.d) - y.d0) - y.kap * y.n_d * (p.ck.c - y.c0)
    y.r = y.r + r_dot * dt
    y.psi = (y.psi + y.r * dt) % 360.0
    y.beta = wrap180(p.psi - y.psi)
end

local function sigma(p, c)
    if p.sigma_const ~= nil then return p.sigma_const end
    if c <= 0.6 then return 0.0 end
    return p.growth.rate * (c - 0.6) / (p.growth.at_c - 0.6)
end

-- The law's own cells, at the true load, times `true_scale` for the stick --
-- or, when `true_gp_table`/`true_gr_table` are set, the plant's own measured
-- gain by speed instead, bypassing the profile entirely (a per-speed
-- mismatch, not a single scalar).
local function cells(p, n)
    local cfg = p.cfg
    local nb = math.max(cfg.load_min_g, math.min(cfg.load_max_g, n))
    local v_kmh = p.V * 3.6
    local gp
    if p.true_gp_table ~= nil then
        gp = interp(p.true_gp_table, v_kmh)
    else
        gp = interp(cfg.k_v_table, v_kmh) * (cfg.a_p + cfg.b_p * nb) * p.true_scale
    end
    local gr
    if p.true_gr_table ~= nil then
        gr = interp(p.true_gr_table, v_kmh)
    else
        gr = cfg.a_r + cfg.b_r * nb
    end
    return gp, gr
end

-- One law step of the plant, after `written` (plan domain: s, l, c, d) was
-- written at its start (nil: hold what was written before).
local step_slow

function T.step(p, written)
    if p.slow ~= nil then
        return step_slow(p, written)
    end
    local cfg = p.cfg
    local dt = p.law_dt
    table.insert(p.written, 1, { t = p.t, cmd = written })
    -- The written command the actuator sees now: the newest at least
    -- `delay_s` old.
    local seen = nil
    for i = 1, #p.written do
        if p.t - p.written[i].t >= p.delay_s - 1e-9 then
            seen = p.written[i].cmd
            break
        end
    end
    while #p.written > 60 do table.remove(p.written) end
    local sub = 4
    local h = dt / sub
    for _ = 1, sub do
        if seen ~= nil then
            local k = math.min(1.0, h / p.act_tau_s)
            for _, ax in ipairs({ "l", "c", "d" }) do
                p.ck[ax] = p.ck[ax] + (seen[ax] - p.ck[ax]) * k
            end
            local want_rate = (seen.s - p.ck.s) * k / h
            if p.stick_accel ~= nil then
                local dr = want_rate - p.stick_rate
                local lim = p.stick_accel * h
                if dr > lim then dr = lim elseif dr < -lim then dr = -lim end
                p.stick_rate = p.stick_rate + dr
            else
                p.stick_rate = want_rate
            end
            p.ck.s = p.ck.s + p.stick_rate * h
        end
        -- Effect positions: the cockpit `effect_steps` law steps ago.
        local ef = p.effect_steps
        local se = p.ck_hist[ef.s + 1].s
        local le = p.ck_hist[ef.l + 1].l
        local ce = p.ck_hist[ef.c + 1].c
        local de = p.ck_hist[ef.d + 1].d
        local c_nose = p.c_hist[8] -- 0.3 s at 0.038 s steps
        local n = p.n0 + (p.true_lift_cell or cfg.lift_cell) / G * (ce - p.c0)
        if p.rpm_lift ~= nil then
            n = n - p.rpm_lift.g_per_pct * (p.rpm0 - p.rpm)
        end
        local gp, gr = cells(p, n)
        local cosphi, sinphi = math.cos(p.phi * RAD), math.sin(p.phi * RAD)
        local costh, sinth = math.cos(p.theta * RAD), math.sin(p.theta * RAD)
        local a_r = n * G * sinphi
        local psi_dot = a_r / math.max(p.V, 5.0) * DEG
        local q_kin = psi_dot * costh * sinphi
        local k_cn = 23.0 * interp(cfg.rho_s_table, p.V * 3.6) / 0.37
        local q_dot = gp * (se - p.ref.s) + cfg.pitch_from_roll_stick * (le - p.ref.l)
            + k_cn * (c_nose - p.ref.c) + sigma(p, ce) * (p.q - q_kin)
        local p_kin = -psi_dot * sinth
        local p_dot = gr * (le - p.ref.l) + cfg.roll_from_stick * (se - p.ref.s)
            + cfg.roll_from_pedal_left * (de - p.ref.d) - 2.5 * (p.p - p_kin)
        if p.settle ~= nil then
            q_dot = q_dot + p.settle.d_p * p.q + p.settle.h_p * (p.theta - p.settle_theta0)
            p_dot = p_dot + p.settle.d_r * p.p + p.settle.h_r * (p.phi - p.settle_phi0)
        end
        local theta_dot = (p.q - psi_dot * costh * sinphi) / math.max(cosphi, 0.05)
        local phi_dot = p.p + psi_dot * sinth
        if p.drift ~= nil then
            phi_dot = phi_dot + (p.drift.phi0 + p.drift.bank_deg - p.phi) / p.drift.tau_s
        end
        local a_u = G * (n * cosphi * costh - 1.0) - p.lift_per_vs * p.w
        local theta_lvl = interp(cfg.alpha_level_table, p.V * 3.6)
        local a_f = G * (math.sin(theta_lvl * RAD) - n * sinth)
        if p.lend ~= nil and a_f < 0.0 then
            a_u = a_u + p.lend * p.lift_per_vs * p.V * (-a_f) / G
        end
        p.q = p.q + q_dot * h
        p.p = p.p + p_dot * h
        p.theta = p.theta + theta_dot * h
        p.phi = p.phi + phi_dot * h
        if p.ground ~= nil then
            p.x = p.x + p.V * math.cos(p.psi * RAD) * h
            p.z = p.z + p.V * math.sin(p.psi * RAD) * h
        end
        p.psi = (p.psi + psi_dot * h) % 360.0
        p.V = math.max(5.0, p.V + a_f * h)
        p.w = p.w + a_u * h
        p.h = p.h + p.w * h
        p.n = n
        p.acc = { f = a_f, r = a_r, u = a_u }
        p.psi_dot, p.theta_dot, p.phi_dot = psi_dot, theta_dot, phi_dot
        p.r = psi_dot * costh * cosphi - theta_dot * sinphi
        p.q_dot_true = q_dot
        local rpm_target = interp(p.rpm_by_c, ce)
        p.rpm = p.rpm + (rpm_target - p.rpm) * math.min(1.0, h / 1.0)
    end
    step_torque(p, dt)
    p.t = p.t + dt
    p.steps = p.steps + 1
    if p.nose ~= nil then
        step_nose(p, dt)
    end
    if p.yaw ~= nil then
        step_yaw(p, dt)
    end
    if p.ground ~= nil then
        table.insert(p.poses, 1, { t = p.t, x = p.x, z = p.z, psi = T.nose_psi(p) })
        while #p.poses > 2 and p.poses[#p.poses - 1].t < p.t - p.grid.age_s - 1.0 do
            table.remove(p.poses)
        end
        if p.t - p.grid_t >= p.grid.every_s - 1e-9 then
            p.grid_t = p.t
            local pose = p.poses[#p.poses]
            for _, q in ipairs(p.poses) do
                if p.t - q.t >= p.grid.age_s - 1e-9 then
                    pose = q
                    break
                end
            end
            T.lay_grid(p, pose.x, pose.z, pose.psi * RAD)
        end
    end
    table.insert(p.ck_hist, 1, { s = p.ck.s, l = p.ck.l, c = p.ck.c, d = p.ck.d })
    table.remove(p.ck_hist)
    table.insert(p.c_hist, 1, p.ck.c)
    table.remove(p.c_hist)
    table.insert(p.acc_hist, 1, p.acc)
    while #p.acc_hist > 3 do table.remove(p.acc_hist) end
    local m = p.max
    m.q_abs = math.max(m.q_abs, math.abs(p.q))
    m.theta = math.max(m.theta, p.theta)
    m.theta_min = math.min(m.theta_min, p.theta)
    m.bank_abs = math.max(m.bank_abs, math.abs(p.phi))
    m.c = math.max(m.c, p.ck.c)
    m.r_abs = math.max(m.r_abs, math.abs(p.r or 0.0))
end

-- One law step of the slow-flight plant (see the header).
step_slow = function(p, written)
    local cfg = p.cfg
    local sl = p.slow
    local dt = p.law_dt
    table.insert(p.written, 1, { t = p.t, cmd = written })
    local seen = nil
    for i = 1, #p.written do
        if p.t - p.written[i].t >= p.delay_s - 1e-9 then
            seen = p.written[i].cmd
            break
        end
    end
    while #p.written > 60 do table.remove(p.written) end
    local sub = 4
    local h = dt / sub
    for _ = 1, sub do
        if seen ~= nil then
            local k = math.min(1.0, h / p.act_tau_s)
            for _, ax in ipairs({ "s", "l", "c", "d" }) do
                p.ck[ax] = p.ck[ax] + (seen[ax] - p.ck[ax]) * k
            end
            if -p.ck.d > sl.stop then p.ck.d = -sl.stop end
            if p.ck.d > sl.stop then p.ck.d = sl.stop end
        end
        local ef = p.effect_steps
        local se = p.ck_hist[ef.s + 1].s
        local le = p.ck_hist[ef.l + 1].l
        local ce = p.ck_hist[ef.c + 1].c
        local de = p.ck_hist[ef.d + 1].d
        local c_nose = p.c_hist[8]
        local u, v = T.slow_air(p)
        local c_level = p.c0
        if sl.need_c ~= nil then c_level = interp(sl.need_c, math.max(u, 0.0) * 3.6) end
        local per = p.acc.f > 0.0 and sl.accel_c or sl.brake_c
        c_level = c_level + per * p.acc.f * math.max(u, 0.0)
        local n = p.n0 + (p.true_lift_cell or cfg.lift_cell) / G * (ce - c_level)
        p.V = math.max(u, 0.0)
        local gp, gr = cells(p, n)
        local cosphi, sinphi = math.cos(p.phi * RAD), math.sin(p.phi * RAD)
        local costh, sinth = math.cos(p.theta * RAD), math.sin(p.theta * RAD)
        local r = p.r or 0.0
        local q_kin = r * costh * sinphi
        local k_cn = 23.0 * interp(cfg.rho_s_table, p.V * 3.6) / 0.37
        local q_dot = gp * (se - p.ref.s) + cfg.pitch_from_roll_stick * (le - p.ref.l)
            + k_cn * (c_nose - p.ref.c) + sigma(p, ce) * (p.q - q_kin)
        local p_kin = -r * sinth
        local p_dot = gr * (le - p.ref.l) + cfg.roll_from_stick * (se - p.ref.s)
            + cfg.roll_from_pedal_left * (de - p.ref.d) - 2.5 * (p.p - p_kin)
        local theta_dot = (p.q - r * costh * sinphi) / math.max(cosphi, 0.05)
        local phi_dot = p.p + r * sinth
        local a_f = G * (math.sin(T.slow_level(cfg, u * 3.6) * RAD) - n * sinth)
        local a_r = n * G * sinphi - sl.side_drag * v
        local a_u = G * (n * cosphi * costh - 1.0) - p.lift_per_vs * p.w
        local beta = (u * u + v * v > 0.01) and math.atan2(v, u) * DEG or 0.0
        local fin = math.max(0.0, math.min(1.0, p.V * 3.6 / sl.fin_kmh))
        local spare = (-de) - sl.d0 + fin * sl.relief
        if sl.need_d ~= nil then spare = (-de) - interp(sl.need_d, p.V * 3.6) end
        local r_dot = sl.n_d * spare - sl.kap * sl.n_d * (ce - c_level)
            - sl.n_r * r + fin * sl.n_b * beta
        local c, s = math.cos(p.psi * RAD), math.sin(p.psi * RAD)
        p.vn = p.vn + (a_f * c - a_r * s) * h
        p.ve = p.ve + (a_f * s + a_r * c) * h
        p.x = (p.x or 0.0) + p.vn * h
        p.z = (p.z or 0.0) + p.ve * h
        p.q = p.q + q_dot * h
        p.p = p.p + p_dot * h
        p.theta = p.theta + theta_dot * h
        p.phi = p.phi + phi_dot * h
        p.r = r + r_dot * h
        p.psi = (p.psi + r * h) % 360.0
        p.w = p.w + a_u * h
        p.h = p.h + p.w * h
        p.n = n
        p.beta = beta
        p.acc = { f = a_f, r = a_r, u = a_u }
        p.psi_dot, p.theta_dot, p.phi_dot = r, theta_dot, phi_dot
        p.q_dot_true = q_dot
        local rpm_target = interp(p.rpm_by_c, ce)
        p.rpm = p.rpm + (rpm_target - p.rpm) * math.min(1.0, h / 1.0)
    end
    local u = T.slow_air(p)
    p.V = math.max(u, 0.0)
    step_torque(p, dt)
    p.t = p.t + dt
    p.steps = p.steps + 1
    if p.ground ~= nil then
        table.insert(p.poses, 1, { t = p.t, x = p.x, z = p.z, psi = p.psi })
        while #p.poses > 2 and p.poses[#p.poses - 1].t < p.t - p.grid.age_s - 1.0 do
            table.remove(p.poses)
        end
        if p.t - p.grid_t >= p.grid.every_s - 1e-9 then
            p.grid_t = p.t
            local pose = p.poses[#p.poses]
            for _, q in ipairs(p.poses) do
                if p.t - q.t >= p.grid.age_s - 1e-9 then
                    pose = q
                    break
                end
            end
            T.lay_grid(p, pose.x, pose.z, pose.psi * RAD)
        end
    end
    table.insert(p.ck_hist, 1, { s = p.ck.s, l = p.ck.l, c = p.ck.c, d = p.ck.d })
    table.remove(p.ck_hist)
    table.insert(p.c_hist, 1, p.ck.c)
    table.remove(p.c_hist)
    table.insert(p.acc_hist, 1, p.acc)
    while #p.acc_hist > 3 do table.remove(p.acc_hist) end
    local m = p.max
    m.q_abs = math.max(m.q_abs, math.abs(p.q))
    m.theta = math.max(m.theta, p.theta)
    m.theta_min = math.min(m.theta_min, p.theta)
    m.bank_abs = math.max(m.bank_abs, math.abs(p.phi))
    m.c = math.max(m.c, p.ck.c)
    m.r_abs = math.max(m.r_abs, math.abs(p.r or 0.0))
end

-- The ground speed along and across the nose, m/s: the toy's speed and 0,
-- or in slow flight its ground velocity turned onto the nose.
function T.ground_speeds(p)
    if p.slow == nil then
        return p.V, 0.0
    end
    local c, s = math.cos(p.psi * RAD), math.sin(p.psi * RAD)
    return p.vn * c + p.ve * s, -p.vn * s + p.ve * c
end

-- `flight_control.lua`'s `law_lambda` on the forward ground speed.
function T.lambda(v_g_f, profile)
    local span = profile.lambda_forward_kmh - profile.lambda_hover_kmh
    if span <= 0.0 then return 1.0 end
    return math.max(0.0, math.min(1.0, (v_g_f * 3.6 - profile.lambda_hover_kmh) / span))
end

-- What the estimator would read this step (`read_estimator_raw`'s fields).
function T.raw(p)
    local gamma = math.atan2(p.w, p.V) * DEG
    local torque_pct, torque_lamp = nil, nil
    if p.torque ~= nil then torque_pct, torque_lamp = torque_shown(p) end
    return {
        torque_pct = torque_pct, torque_lamp = torque_lamp,
        ang_ok = true, p_deg_s = p.p, q_deg_s = p.q, r_deg_s = p.r or 0.0, vec_u = p.w,
        accel_units_y = p.n or p.n0, aoa = p.theta - gamma + p.alpha_off,
        rotor_rpm_pct = p.rpm, rotor_rpm_valid = true,
        engine_rpm_pct = p.eng, engine_rpm_valid = true,
        ctl_pitch = p.ck.s, ctl_roll = p.ck.l, ctl_collective = -p.ck.c, ctl_pedals = -p.ck.d,
    }
end

-- What `read_measured` and the estimator merge hand the law this step.
function T.measured(p, sig, profile)
    local acc = p.acc_hist[3] or p.acc
    local m = {
        pitch_deg = p.theta, bank_deg = p.phi, psi_deg = p.psi,
        ias_mps = p.V, v_t_mps = p.V, w_mps = p.w, h_m = p.h, asl_m = p.h + 100.0,
        asl_valid = true, ias_valid = true, bank_valid = true,
        p_deg_s = p.p, q_deg_s = p.q, r_deg_s = p.r or 0.0,
        a_f = acc.f, a_r = acc.r, a_u = acc.u,
        theta_dot_deg_s = p.theta_dot or 0.0, phi_dot_deg_s = p.phi_dot or 0.0,
        psi_dot_deg_s = p.psi_dot or 0.0, phi_bar = p.phi,
        ball = profile.ball_centre, sig = sig, v_g = p.V,
    }
    m.v_g_f, m.v_g_r = T.ground_speeds(p)
    m.pos_x, m.pos_z, m.pos_valid = p.x, p.z, p.x ~= nil
    m.lambda = T.lambda(m.v_g_f, profile)
    if p.slow ~= nil then
        local u, v = T.slow_air(p)
        m.v_t_mps = math.sqrt(u * u + v * v)
        m.v_g = math.sqrt(p.vn * p.vn + p.ve * p.ve)
        m.r_deg_s = p.r or 0.0
        m.sideslip_deg, m.sideslip_valid = p.beta or 0.0, true
        if p.slow.learnt then
            m.pedal_ceiling_positive = p.slow.stop
        end
    end
    local n = p.nose
    if n ~= nil then
        m.psi_deg = n.psi
        m.psi_dot_deg_s = n.rate
        local mode = n.beta_mode
        if n.drop_at ~= nil and p.t >= n.drop_at then
            mode = "missing"
        end
        if mode == "missing" then
            m.sideslip_valid = false
        elseif mode == "nan" then
            m.sideslip_deg, m.sideslip_valid = 0.0 / 0.0, true
        else
            m.sideslip_deg, m.sideslip_valid = n.beta, true
        end
    end
    local y = p.yaw
    if y ~= nil then
        m.psi_deg = y.psi
        m.psi_dot_deg_s = y.r
        m.r_deg_s = y.r
        m.sideslip_deg, m.sideslip_valid = y.beta, true
        m.ball = profile.ball_centre + y.k_ball * (y.beta - y.rest)
        if y.ball_c ~= nil then
            m.ball = m.ball + y.ball_c * (p.ck.c - y.c0)
        end
    end
    if p.ground ~= nil then
        m.asl_m = p.h
        m.h_m = T.agl(p)
        -- `run_active_frame`'s projection: {along the nose, ground height,
        -- to the right of the nose}, against the present position and nose.
        local r = m.psi_deg * RAD
        local nx, nz = math.cos(r), math.sin(r)
        local terrain = {}
        for _, pt in ipairs(p.grid_pts) do
            local dx, dz = pt[1] - p.x, pt[2] - p.z
            terrain[#terrain + 1] = { dx * nx + dz * nz, pt[3], dz * nx - dx * nz }
        end
        m.terrain = terrain
    end
    return m
end

-- `flight_control.lua`'s startup `fc_limits`, the values a bench case flies.
T.LIMITS = {
    takeover_level_bank_deg = 5.0, floor_agl_m = 50.0, max_ias_kmh = 280.0,
    max_turn_bank_deg = 20.0, speed_band_frac = 0.10, alt_band_frac = 0.10,
    alt_band_min_m = 10.0, heading_band_deg = 5.0,
    retreating_blade_stall_ias_kmh = 335.0, vrs_ias_threshold_kmh = 50.0,
    vrs_max_descent_mps = 4.0, vrs_tight_max_descent_mps = 2.0,
}

-- One bench case: the plant at its start state, the estimator's signals
-- primed on it for `prime_steps` steps (plant frozen), a take, `goal(state,
-- plant)` applied to the take's state, then `duration_s` of the law flying
-- the plant (`plant_opts.seed`: the take's seed, nil none). Returns what the
-- tests read. `L`, `S` are the law and signals
-- modules, `profile` the whole profile.
function T.run_case(L, S, profile, plant_opts, goal, duration_s, on_step)
    local cfg = profile.one_law
    plant_opts.cfg = cfg
    local limits = plant_opts.limits or T.LIMITS
    local p = T.new(plant_opts)
    local sig = S.new()
    local t = 0.0
    for _ = 1, 12 do
        S.sample(sig, t, T.raw(p), cfg)
        t = t + p.law_dt
    end
    local measured = T.measured(p, sig, profile)
    local command = { pitch = p.ck.s, roll = p.ck.l, collective = p.ck.c, pedals = -p.ck.d }
    local state = L.init_at_take(measured, limits, command, plant_opts.seed, profile)
    if goal ~= nil then
        state = goal(state, p)
    end
    local out = L.outputs(state, measured, profile)
    local res = {
        min_left = math.huge, handback = nil, handback_t = nil, max_c_rate = 0.0,
        max_s_rate = 0.0, max_l_rate = 0.0, max_d_rate = 0.0, max_phi_dot_star = 0.0,
        max_theta_dot_star = 0.0, max_cmd_c = -math.huge, steps = 0, max_out_step = 0.0,
    }
    local prev = { s = out.pitch, l = out.roll, c = out.collective, d = -out.pedals }
    local written = prev
    local n = math.floor(duration_s / p.law_dt + 0.5)
    for _ = 1, n do
        T.step(p, written)
        S.sample(sig, t, T.raw(p), cfg)
        t = t + p.law_dt
        measured = T.measured(p, sig, profile)
        state = L.update(state, p.law_dt, measured, limits, profile)
        res.steps = res.steps + 1
        if state.handback_reason ~= nil then
            res.handback, res.handback_t = state.handback_reason, p.t
            break
        end
        out = L.outputs(state, measured, profile)
        local cmd = {
            s = out.pitch == out.pitch and out.pitch or prev.s,
            l = out.roll == out.roll and out.roll or prev.l,
            c = out.collective == out.collective and out.collective or prev.c,
            d = out.pedals == out.pedals and -out.pedals or prev.d,
        }
        res.max_c_rate = math.max(res.max_c_rate, math.abs(cmd.c - prev.c) / p.law_dt)
        res.max_s_rate = math.max(res.max_s_rate, math.abs(cmd.s - prev.s) / p.law_dt)
        res.max_l_rate = math.max(res.max_l_rate, math.abs(cmd.l - prev.l) / p.law_dt)
        res.max_d_rate = math.max(res.max_d_rate, math.abs(cmd.d - prev.d) / p.law_dt)
        res.max_cmd_c = math.max(res.max_cmd_c, cmd.c)
        if state.left ~= nil then
            res.min_left = math.min(res.min_left, state.left)
        end
        res.max_phi_dot_star = math.max(res.max_phi_dot_star, math.abs(state.want.phi_dot))
        res.max_theta_dot_star = math.max(res.max_theta_dot_star, math.abs(state.want.theta_dot))
        if on_step ~= nil then
            on_step(p, state, cmd)
        end
        prev = cmd
        written = cmd
    end
    res.plant = p
    res.state = state
    return res
end

-- BL-21 stage 2f review, point 3: the Mi-8's own two single-flight
-- collective->RPM curves (see their own comments above), for `T.new`'s
-- `rpm_by_c` option.
T.RPM_BY_C_MI8_FLIGHT1 = RPM_BY_C_MI8_FLIGHT1
T.RPM_BY_C_MI8_FLIGHT2 = RPM_BY_C_MI8_FLIGHT2

return T
