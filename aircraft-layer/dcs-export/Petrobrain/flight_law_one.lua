--[[
Petrobrain / flight_law_one -- the flight law for mode 1 (design:
`plans/flight-law-one-law/plan.md`, section 1; section numbers below refer
to it). Video game add-on context: this flies the simulated Mi-24P in DCS
World for the player's AI copilot; nothing here controls real hardware.

Reached from `flight_control.lua` through the `flight_law_one` global; it is
the only law, and flies every take. Exposes three functions over its own
state table:

- `init_at_take(measured, limits, command, seed, profile)` -> state
- `update(state, dt, measured, limits, profile)` -> new state (never mutates
  `state`); at most `law_hz`
- `outputs(state, measured, profile)` -> the four controls, law domain
  (pitch + aft, roll + right, collective + up, pedals + right); every frame

The goal fields (`heading_goal_deg`, `turn_mode`, `turn_goal_deg_s`,
`bank_hold_deg`, `rate_override_deg_s`, `alt_goal_m`, `alt_goal_ref`,
`speed_goal_mps`, `h_ref`) are the ones `law_apply_goal` and `law_break_goal`
in `flight_control.lua` read and write.

Inside, controls are the plan's: `s` stick (+ aft), `l` roll stick (+ right),
`c` collective (+ up), `d` pedals (+ LEFT). The cockpit positions come from
the estimator's added signals (`measured.sig`, `flight_signals.lua`,
command domain), boxed and shifted by the measured lag, so they describe the
same instant as the accelerations they are compared with (1.1).

The law: three smooth references (1.2) give the wanted acceleration (1.3),
which is shared out when lift is short (1.4), turned into a wanted attitude
(1.5) and wanted body rates and angular accelerations (1.6); one
incremental solve (1.7) moves stick, roll stick and collective by the
effect matrix, under each control's bounds (1.8), with the stick and pedal
a collective movement is expected to need (1.7a). Pedals at speed are not
solved on yaw acceleration: they move with the collective, the speed
reference and the turn the bank is about to give by what is expected,
toward zero sideslip off rest (a centred ball when the sideslip is
missing), and against yaw the bank does not explain (1.7, "Pedals").

Protections are inputs: the floor (`a_need`), and the three lines that bound
how fast the collective may rise (control left, rotor RPM with the engine
factor, blade stall). The one place this law stops is the hand-back:
`update` sets `handback_reason` and `flight_control.lua` hands back through
its existing `release_take`.

Every boundary value is checked finite where it enters. A missing signal
makes the control that needs it hold for the step: `outputs` returns NaN for
that axis, so the output hold keeps the last write and hands back if it
lasts (1.1, "the non-finite rule"; `output_hold_release_s`).
--]]

local M = {}

local GRAVITY = 9.81
local DEG = 180.0 / math.pi
local RAD = math.pi / 180.0
local NAN = 0.0 / 0.0
-- Where the ball's stand-still count stops: it is only ever compared with
-- `beta_rest_ball_live_s` (at most 1 s), so this only keeps it finite.
local BALL_AGE_CAP_S = 1.0e6

-- `flight_control.lua`'s `law_clamp` passes NaN through; everything here is
-- checked finite before it is clamped.
local function finite(v)
    return type(v) == "number" and v == v and v ~= math.huge and v ~= -math.huge
end

local function clamp(v, lo, hi)
    if v < lo then
        return lo
    elseif v > hi then
        return hi
    end
    return v
end

-- Moves `cur` toward `target` by at most `step` (step >= 0).
local function approach(cur, target, step)
    if target > cur then
        return math.min(target, cur + step)
    end
    return math.max(target, cur - step)
end

local function wrap180(deg)
    return (deg + 180.0) % 360.0 - 180.0
end

local function wrap360(deg)
    return deg % 360.0
end

-- Straight lines between `{x, y}` points, held at the ends.
local function interp(tbl, x)
    if x <= tbl[1][1] then
        return tbl[1][2]
    end
    for i = 2, #tbl do
        local x1, y1 = tbl[i][1], tbl[i][2]
        if x <= x1 then
            local x0, y0 = tbl[i - 1][1], tbl[i - 1][2]
            return y0 + (y1 - y0) * (x - x0) / (x1 - x0)
        end
    end
    return tbl[#tbl][2]
end

local function copy(t)
    local out = {}
    for k, v in pairs(t) do
        out[k] = v
    end
    return out
end

local function sign(v)
    if v > 0.0 then
        return 1.0
    elseif v < 0.0 then
        return -1.0
    end
    return 0.0
end

-- A `measured` field, or nil when it is non-finite or its read is flagged
-- invalid (`read_measured`'s `*_valid`; an absent flag reads as valid).
local function valid(measured, field, flag)
    local v = measured[field]
    if not finite(v) then
        return nil
    end
    if flag ~= nil and measured[flag] == false then
        return nil
    end
    return v
end

local function turn_rate_at_bank(bank_deg, v_t_mps)
    if not finite(bank_deg) or not finite(v_t_mps) or v_t_mps < 1.0 then
        return 0.0
    end
    return GRAVITY * math.tan(clamp(bank_deg, -80.0, 80.0) * RAD) / v_t_mps * DEG
end

-- ---------------------------------------------------------------------
-- State params: named read-only queries over the measured state.
-- ---------------------------------------------------------------------

-- λ for the step: the estimator's `measured.lambda` (25 to 80 km/h of
-- forward ground speed), bounded 0 to 1. Missing or non-finite: 1, the
-- forward content, never a hover that only looks plausible.
function M.lambda_of(measured, cfg)
    local lam = valid(measured, "lambda")
    if lam == nil then
        return 1.0
    end
    return clamp(lam, 0.0, 1.0)
end

-- BL-21 stage 3, point 5: the vortex-ring bound's own speed key. Plain
-- `inp.ias_kmh` (every aircraft lacking `cfg.vrs_speed_source`, i.e. the
-- Mi-24P -- unchanged) or, when an aircraft's `one_law` opts in
-- (`cfg.vrs_speed_source == "horizontal"`), the LOWER of horizontal
-- ground speed (`inp.v_g_f`/`inp.v_g_r`, already resolved by the
-- estimator) and horizontal airspeed (`inp.v_t` with its vertical/sink
-- component `inp.w` removed, `sqrt(max(v_t^2 - w^2, 0))`) -- the lower of
-- the two so a tailwind (fast over the ground, slow through the air)
-- cannot loosen the bound, and a near-vertical descent (true airspeed
-- magnitude close to or below the sink rate, the measured runaway: 116
-- km/h indicated at 36 m/s sink, about 10 km/h horizontal) reads near
-- zero on the airspeed side regardless of what IAS alone would say.
-- Either horizontal component missing (an estimator not yet primed, or
-- a synthetic `inp` with neither -- `M.height_plan_row`'s own
-- ias_kmh-only call) is "the strict bound", `0.0`, never a loosening
-- fallback to IAS.
local function vrs_speed_kmh(inp, cfg)
    if cfg.vrs_speed_source ~= "horizontal" then
        return inp.ias_kmh
    end
    local ground_kmh = nil
    if inp.v_g_f ~= nil and inp.v_g_r ~= nil then
        ground_kmh = math.sqrt(inp.v_g_f * inp.v_g_f + inp.v_g_r * inp.v_g_r) * 3.6
    end
    local air_kmh = nil
    if inp.v_t ~= nil and inp.w ~= nil then
        local air_sq = inp.v_t * inp.v_t - inp.w * inp.w
        air_kmh = math.sqrt(air_sq > 0.0 and air_sq or 0.0) * 3.6
    end
    if ground_kmh ~= nil and air_kmh ~= nil then
        return math.min(ground_kmh, air_kmh)
    end
    return 0.0
end

-- The measured inputs of one step, each a finite number or nil (missing).
local function read_inputs(measured, cfg)
    local sig = type(measured.sig) == "table" and measured.sig or {}
    local ctl = type(sig.ctl) == "table" and sig.ctl or {}
    local inp = {}
    inp.s = finite(ctl.pitch) and ctl.pitch or nil
    inp.l = finite(ctl.roll) and ctl.roll or nil
    inp.c = finite(ctl.collective) and -ctl.collective or nil
    inp.q_dot = finite(sig.q_dot) and sig.q_dot or nil
    inp.p_dot = finite(sig.p_dot) and sig.p_dot or nil
    inp.a_u = finite(sig.a_u_lift) and sig.a_u_lift or nil
    inp.load = finite(sig.load) and sig.load or nil
    inp.aoa = finite(sig.aoa) and sig.aoa or nil
    inp.rpm = finite(sig.rpm) and sig.rpm or nil
    inp.rpm_rate = finite(sig.rpm_rate) and sig.rpm_rate or nil
    inp.eng = finite(sig.eng) and sig.eng or nil
    inp.theta = valid(measured, "pitch_deg", "pitch_valid")
    inp.phi = valid(measured, "bank_deg", "bank_valid")
    inp.phi_bar = valid(measured, "phi_bar") or inp.phi
    inp.psi = valid(measured, "psi_deg")
    inp.q = valid(measured, "q_deg_s", "q_valid")
    inp.p = valid(measured, "p_deg_s", "p_valid")
    inp.r = valid(measured, "r_deg_s", "r_valid")
    inp.psi_dot = valid(measured, "psi_dot_deg_s") or inp.r
    inp.ias = valid(measured, "ias_mps", "ias_valid")
    inp.v_t = valid(measured, "v_t_mps") or inp.ias
    inp.w = valid(measured, "w_mps", "w_valid")
    inp.h = valid(measured, "h_m", "h_valid")
    inp.asl = valid(measured, "asl_m", "asl_valid")
    inp.a_f = valid(measured, "a_f")
    inp.a_r = valid(measured, "a_r")
    inp.ball = valid(measured, "ball")
    -- Sideslip, deg, + with the speed vector right of the nose (1.14 (3)).
    inp.beta = valid(measured, "sideslip_deg", "sideslip_valid")
    if inp.ias ~= nil then
        inp.ias_kmh = inp.ias * 3.6
    end
    -- λ and the ground speeds along and across the nose (m/s); "speed" is
    -- `v_m`, IAS blended toward the forward ground speed as λ falls
    -- (`flight_control.lua`'s `v_m`), IAS while it is missing.
    inp.lam = M.lambda_of(measured, cfg)
    inp.v_g_f = valid(measured, "v_g_f")
    inp.v_g_r = valid(measured, "v_g_r")
    inp.v_m = inp.ias
    if inp.lam < 1.0 and inp.ias ~= nil and inp.v_g_f ~= nil then
        inp.v_m = inp.lam * inp.ias + (1.0 - inp.lam) * inp.v_g_f
    end
    -- BL-21 stage 3, point 5: computed once here (every field it needs is
    -- already resolved above), read by both `height_row` and
    -- `M.handback_check` -- "at every place that decides on" the VRS
    -- bound, planner and handback check alike.
    inp.vrs_speed_kmh = vrs_speed_kmh(inp, cfg)
    return inp
end

-- The load a cell is sized with, g: bounded to the fit's range (1.7); nil
-- when the reading is missing (1 g is never assumed in its place).
function M.load_for_cells(load_g, cfg)
    if not finite(load_g) then
        return nil
    end
    return clamp(load_g, cfg.load_min_g, cfg.load_max_g)
end

-- Stick-to-nose and roll-stick-to-bank cells, deg/s^2 per 1.0 (1.7).
function M.cyclic_cells(v_kmh, load_g, cfg)
    local n = M.load_for_cells(load_g, cfg)
    if n == nil or not finite(v_kmh) then
        return nil, nil
    end
    return interp(cfg.k_v_table, v_kmh) * (cfg.a_p + cfg.b_p * n), cfg.a_r + cfg.b_r * n
end

-- Collective-to-upward-acceleration cell, m/s^2 per 1.0 (1.13): the level
-- cell times cos(bank) * cos(nose), the product not under `lift_cos_min`.
function M.lift_cell(bank_deg, nose_deg, cfg)
    if not finite(bank_deg) or not finite(nose_deg) then
        return nil
    end
    local cosp = math.cos(bank_deg * RAD) * math.cos(nose_deg * RAD)
    if cosp < cfg.lift_cos_min then
        cosp = cfg.lift_cos_min
    end
    return cfg.lift_cell * cosp
end

-- Control left on one axis (1.8): `need` is the control position that would
-- hold the present acceleration at zero and stop the unwanted rate (the rate
-- less the law's own wanted rate) within `t_stop`; `left` is its distance to
-- the nearer stop, 1.0 = half the travel. No sign test.
function M.control_left(u_hat, nu_hat, omega, omega_star, cell, t_stop)
    if not (finite(u_hat) and finite(nu_hat) and finite(omega) and finite(omega_star)
        and finite(cell) and cell > 0.0 and finite(t_stop) and t_stop > 0.0)
    then
        return nil, nil
    end
    local need = u_hat - nu_hat / cell - (omega - omega_star) / (cell * t_stop)
    return 1.0 - math.abs(need), need
end

-- ---------------------------------------------------------------------
-- The collective's lines (1.8, 1.11, 1.12, section 3). Each is a rate, /s,
-- bounded to the pace both ways; the smallest bounds the raise.
-- ---------------------------------------------------------------------

function M.line_left(left, cfg)
    if not (cfg.k_left > 0.0) then
        return cfg.c_pace
    end
    if not finite(left) then
        return 0.0
    end
    return clamp(cfg.k_left * (left - cfg.left_zero), -cfg.c_pace, cfg.c_pace)
end

-- How many times more rotor RPM the same raise costs at this engine RPM; nil
-- when the engine RPM is missing (never the read's stand-in).
function M.engine_factor(eng_pct, cfg)
    if not finite(eng_pct) then
        return nil
    end
    local eng = clamp(eng_pct, cfg.eng_min_pct, cfg.eng_max_pct)
    return 1.0 + clamp((cfg.eng_ref_pct - eng) / cfg.eng_span_pct, 0.0, cfg.f_max - 1.0)
end

-- The rotor RPM line with the engine factor on its raise side. Returns nil
-- when the rotor RPM is missing (the collective does not move that step).
-- A missing rate uses the level alone; a missing engine RPM allows no raise
-- and leaves a lowering as it is.
function M.line_rpm(rpm, rpm_rate, eng, cfg)
    if not finite(rpm) then
        return nil
    end
    local ahead = rpm
    if finite(rpm_rate) then
        ahead = rpm + cfg.t_rpm_s * rpm_rate
    end
    local line = clamp(cfg.k_rpm * (ahead - cfg.rpm_zero_pct), -cfg.c_pace, cfg.c_pace)
    if line > 0.0 then
        local factor = M.engine_factor(eng, cfg)
        if factor == nil then
            return 0.0
        end
        return line / factor
    end
    return line
end

function M.line_stall(ias_kmh, v_stall_line_kmh, cfg)
    if not finite(ias_kmh) or not finite(v_stall_line_kmh) then
        return 0.0
    end
    return clamp(cfg.k_stall * (v_stall_line_kmh - ias_kmh), -cfg.c_pace, cfg.c_pace)
end

-- The right pedal's stop the law reads, law domain: the learnt one when
-- finite, else the profile's seed (the stops-off reading), else nil. The
-- learner is empty until the pedal has once been pinned (card 12 flew a
-- whole flight that way); nil means "no pedal content", never "on its stop".
function M.pedal_stop(measured, profile)
    local learnt = valid(measured, "pedal_ceiling_positive")
    if learnt ~= nil then
        return learnt
    end
    if finite(profile.pedal_ceiling_seed_positive) then
        return profile.pedal_ceiling_seed_positive
    end
    return nil
end

-- Right pedal left, of the full travel: the right stop (`pedal_stop`), read
-- `test` nearer (`ped_stop_test`, a testing aid, 0 to 0.15), less the right
-- pedal now (law domain, + right). nil when either is missing.
function M.pedal_left(stop, ped_right, test)
    if not (finite(stop) and finite(ped_right)) then
        return nil
    end
    local t = 0.0
    if finite(test) then
        t = clamp(test, 0.0, 0.15)
    end
    return stop - t - ped_right
end

-- How far the height is above the bottom of its band, 0 to 1: 1 at the goal
-- and above, 0 at the band's bottom and under; 0 with either missing (no
-- lowering on a height not known).
function M.band_hold(h, goal, limits)
    if not (finite(h) and finite(goal)) then
        return 0.0
    end
    local band = math.max(limits.alt_band_frac * math.abs(goal), limits.alt_band_min_m)
    return clamp((h - (goal - band)) / band, 0.0, 1.0)
end

-- How much of the pedal line's lowering the sink leaves ("keep the descend
-- rate within limit"): 1 while the sink is `ped_sink_fade_mps` or more under
-- the sink bound by speed (`sink_max`, m/s), 0 at the bound. The sink read
-- is the one the collective already set is heading for: the vertical speed
-- plus the lift row's acceleration over the lift lost per m/s of vertical
-- speed (`lift_per_vs`), because the sink keeps growing for seconds after a
-- lowering stops (the toy, read on the sink now: 2.85 m/s against a 2 m/s
-- bound). A missing vertical speed or acceleration leaves nothing.
function M.sink_room(sink_max, w, a_u, ias_kmh, cfg)
    if not (finite(sink_max) and finite(w) and finite(a_u)) then
        return 0.0
    end
    local sink = -w - a_u / math.max(M.lift_per_vs(ias_kmh, cfg), cfg.lift_per_vs_min)
    local fade = cfg.ped_sink_fade_mps
    if not (finite(fade) and fade > 0.0) then
        return (sink < sink_max) and 1.0 or 0.0
    end
    return clamp((sink_max - sink) / fade, 0.0, 1.0)
end

-- Height to spare in a break, 0 (none) to 1 (plenty) -- how much height a
-- break may still give before it must stop sinking. `h` is the height above
-- ground, `w` the vertical speed (negative sinking), `goal` the break's
-- height goal above ground, `sink_room` the pedal line's own function read
-- against the height plan's sink bound by speed, so height is given at no
-- more than the routine sink. The spare ends at the nearer of two lines: the
-- firm line under him (`break_clear_agl_m`, the same formula
-- `floor_in_force`'s break term uses) and `break_loss_max_m` under the
-- height he had. Measured by stopping (`break_arrest_mps2`), not by
-- distance.
--
-- Missing or non-finite `h`, `w`, `goal`, `break_arrest_mps2`,
-- `break_loss_max_m`, or `break_spare` off: 0 (unknown height is never read
-- as height to spare). A non-finite `break_clear_agl_m` leaves the firm
-- line at the floor in force alone (the same fallback `floor_in_force`
-- gets).
function M.break_spare(h, w, goal, sink_room, cfg, limits)
    if not (finite(h) and finite(w) and finite(goal)) then
        return 0.0
    end
    local test = cfg.break_spare
    if finite(test) and test <= 0.0 then
        return 0.0
    end
    local loss, arrest = cfg.break_loss_max_m, cfg.break_arrest_mps2
    if not (finite(loss) and finite(arrest) and arrest > 0.0) then
        return 0.0
    end
    local firm = limits.floor_agl_m
    local clear, dev = cfg.break_clear_agl_m, cfg.deviation_frac
    if finite(clear) and finite(dev) then
        firm = math.max(firm, math.min(clear, goal * (1.0 - dev)))
    end
    local lower = math.max(firm, goal - loss)
    if h <= lower then
        return 0.0
    end
    local need = 0.0
    if w < 0.0 then
        need = (w * w) / (2.0 * (h - lower))
    end
    local s_h = 1.0 - clamp(need / arrest, 0.0, 1.0)
    local room = finite(sink_room) and sink_room or 0.0
    return math.min(s_h, room)
end

-- The pedal line (slow flight only), /s: `k_ped` x (pedal left - the
-- margin), at most the pace up and `hold` x the pace down, the lowering
-- scaled by `room` (`sink_room`); faded out from `pedal_recovery_speed_kmh`
-- to `ped_fade_to_kmh` of IAS, the full pace from there up. The margin is
-- `pedal_ceiling_margin`, or with `floor` (the floor's or the ground's need
-- binding) `ped_margin_floor` bounded 0 to it (the floor may spend the
-- pedal's last margin, never past the stop; non-finite reads the margin). A
-- missing pedal left is no line at all (nil): an unknown stop is not a pedal
-- on its stop.
function M.line_ped(ped_left, ias_kmh, hold, room, cfg, profile, floor)
    if not finite(ped_left) then
        return nil
    end
    local margin = profile.pedal_ceiling_margin
    if floor and finite(cfg.ped_margin_floor) then
        margin = clamp(cfg.ped_margin_floor, 0.0, margin)
    end
    local lo_kmh = profile.pedal_recovery_speed_kmh
    local fade = 1.0
    if finite(ias_kmh) and cfg.ped_fade_to_kmh > lo_kmh then
        fade = clamp((ias_kmh - lo_kmh) / (cfg.ped_fade_to_kmh - lo_kmh), 0.0, 1.0)
    end
    if fade >= 1.0 then
        return cfg.c_pace
    end
    local line = clamp(cfg.k_ped * (ped_left - margin), -cfg.c_pace * clamp(hold, 0.0, 1.0), cfg.c_pace)
    if line < 0.0 then
        line = line * clamp(room, 0.0, 1.0)
    end
    return line + fade * (cfg.c_pace - line)
end

-- Testing aid: the collective's top read `test` lower (0 to 0.4, clamped;
-- non-finite reads as 0, no shortage), the same shape as `ped_stop_test`
-- for the pedal stop. Returns the top itself (1.0 with no test) and the line
-- it is read through, ramping to 0 over the last `top_test_margin` of travel
-- below it so the line, not a hard clip, is what stops the raise.
function M.line_top(c_hat, test, cfg)
    local top = 1.0
    if finite(test) then
        top = 1.0 - clamp(test, 0.0, 0.4)
    end
    if not finite(c_hat) or top >= 1.0 - 1e-9 then
        return cfg.c_pace, top
    end
    -- A fixed 0.05 of travel to ramp over: an internal shape of this
    -- testing aid only, not a value anyone flies with (`lift_short_test`
    -- itself is the one in-flight number).
    return clamp(cfg.c_pace * (top - c_hat) / 0.05, -cfg.c_pace, cfg.c_pace), top
end

-- The collective's rates for the step: `up` (negative: it must come down by
-- at least that much) and `down`, with the name of the line that set `up`.
-- `ped` is the pedal line, nil when there is none. The fourth return is the
-- top `M.collective_ceiling` reads (1.0 with no shortage test), so the
-- ceiling comes down with the same line, not a second number.
function M.collective_rates(left, inp, limits, profile, ped)
    local cfg = profile.one_law
    local v_line = limits.retreating_blade_stall_ias_kmh - profile.retreating_blade_stall_margin_kmh
    local top_line, top = M.line_top(inp.c, cfg.lift_short_test, cfg)
    local lines = {
        pace = cfg.c_pace,
        left = M.line_left(left, cfg),
        rpm = M.line_rpm(inp.rpm, inp.rpm_rate, inp.eng, cfg),
        stall = M.line_stall(inp.ias_kmh, v_line, cfg),
        ped = ped,
        top = top_line,
    }
    if lines.rpm == nil then
        return 0.0, 0.0, "rpm_missing", lines, top
    end
    local up, reason = cfg.c_pace, "pace"
    for _, name in ipairs({ "left", "rpm", "stall", "ped", "top" }) do
        if lines[name] ~= nil and lines[name] < up then
            up, reason = lines[name], name
        end
    end
    return up, cfg.c_pace, reason, lines, top
end

-- Where the collective's ceiling stands for "lift available": the travel
-- stop with every line free, shrinking in proportion as a line closes,
-- coming down ahead of the collective when a line asks it down. `top` is the
-- travel stop itself, 1.0 with no shortage test.
function M.collective_ceiling(c_hat, up_rate, cfg, top)
    if not finite(top) then
        top = 1.0
    end
    if up_rate >= 0.0 then
        return c_hat + (top - c_hat) * up_rate / cfg.c_pace
    end
    return c_hat + up_rate * cfg.t_av_s
end

-- ---------------------------------------------------------------------
-- Actions.
-- ---------------------------------------------------------------------

-- The pace of asked changes (1.2): toward clamp(left / left_pace, pace_min,
-- 1), falling at most `pace_fall_per_s` and recovering at most
-- `pace_recover_per_s`. A missing `left` holds it.
function M.pace_step(pace, left, dt, cfg)
    local target = 1.0
    if cfg.left_pace > 0.0 then
        if not finite(left) then
            return pace
        end
        target = clamp(left / cfg.left_pace, cfg.pace_min, 1.0)
    end
    if target < pace then
        return approach(pace, target, cfg.pace_fall_per_s * dt)
    end
    return approach(pace, target, cfg.pace_recover_per_s * dt)
end

-- The deceleration a reference can reach from rate `v` (its jerk builds it),
-- and the distance it needs to stop from `v` (1.14 (1)): `end_share` x `t_g`
-- of it is the gentle end.
local function stop_distance(v, row, t_g, end_share)
    if v <= 0.0 then
        return 0.0
    end
    local a_b = math.min(row.a_max, math.sqrt(row.j_max * v))
    return v * v / (2.0 * a_b) + v * (end_share * t_g + a_b / (2.0 * row.j_max))
end

-- One step of a smooth reference (1.2, 1.14 (1)). `ref` = {x, v, a}; `e` =
-- goal minus `ref.x` (0 for a goal with a rate and no end value); `row` =
-- {v_lo, v_hi, a_max, j_max}. It brakes by its own stop distance: the rate
-- asked is the largest from which it can still stop in what is left. `pace`
-- (with the heading's `wait`) scales only the change asked for: it is the
-- reference's clock. A row with no finite, positive `a_max` or `j_max`
-- moves nothing.
function M.advance_reference(ref, e, goal_rate, row, dt, pace, end_share)
    if not (finite(row.a_max) and row.a_max > 0.0 and finite(row.j_max) and row.j_max > 0.0) then
        return { x = ref.x, v = ref.v, a = ref.a }
    end
    local v_max = math.max(row.v_hi, -row.v_lo, 0.0)
    local t_g = math.min(row.a_max, math.sqrt(row.j_max * v_max)) / row.j_max
    if not (t_g > 0.0) then
        t_g = row.a_max / row.j_max
    end
    local v_cap = math.max(e >= 0.0 and row.v_hi or -row.v_lo, 0.0)
    local dist = math.abs(e)
    local lo, hi = 0.0, v_cap
    if stop_distance(v_cap, row, t_g, end_share) <= dist then
        lo = v_cap
    else
        for _ = 1, 30 do
            local mid = 0.5 * (lo + hi)
            if stop_distance(mid, row, t_g, end_share) <= dist then
                lo = mid
            else
                hi = mid
            end
        end
    end
    local v_des = sign(e) * lo + goal_rate
    local a_des = clamp((v_des - ref.v) / t_g, -row.a_max, row.a_max)
    local a = ref.a + clamp(a_des - ref.a, -row.j_max * dt * pace, row.j_max * dt * pace)
    local v = ref.v + a * dt * pace
    return { x = ref.x + v * dt * pace, v = v, a = a }
end

-- How much of its clock a reference keeps (heading, speed and height alike:
-- "Everything really, should use look ahead logic"): 1 until it is
-- `wait_from` x `lead` in front of the aircraft the way it is going, 0 at
-- `lead`. One-sided: an aircraft in front of the reference (`ahead`
-- negative) leaves it whole. Nothing of the reference is ever set from a
-- measurement after the take.
function M.wait_factor(ahead, lead, wait_from)
    if not (finite(ahead) and finite(lead) and lead > 0.0 and finite(wait_from) and wait_from < 1.0) then
        return 1.0
    end
    return clamp((lead - ahead) / ((1.0 - wait_from) * lead), 0.0, 1.0)
end

-- `ahead` for `wait_factor`: how far `ref_q` is in front of `meas_q` the way
-- `going` points (`fallback` when `going` is zero). nil `meas_q`: nothing
-- to wait for.
local function ahead_of(ref_q, meas_q, going, fallback, wrap)
    if meas_q == nil then
        return nil
    end
    local dir = sign(going)
    if dir == 0.0 then
        dir = sign(fallback)
    end
    local diff = ref_q - meas_q
    if wrap then
        diff = wrap180(diff)
    end
    return diff * dir
end

-- The low-speed schedule (existing `schedule_gain_min` to
-- `schedule_full_speed_kmh`): gentler acceleration and jerk when slow.
local function schedule(ias_kmh, profile)
    if not finite(ias_kmh) or not (profile.schedule_full_speed_kmh > 0.0) then
        return profile.schedule_gain_min
    end
    local frac = clamp(ias_kmh / profile.schedule_full_speed_kmh, 0.0, 1.0)
    return profile.schedule_gain_min + (1.0 - profile.schedule_gain_min) * frac
end

-- The floor as an input (section 3): the upward acceleration that stops the
-- present sink at the floor line, bounded by the protective cap; zero when
-- not sinking or with the height or sink missing.
function M.floor_need(h_agl, w, floor_line_m, profile)
    if not finite(h_agl) or not finite(w) or not finite(floor_line_m) or w >= 0.0 then
        return 0.0
    end
    local cap = profile.protective_accel_cap_mps2
    local left_h = h_agl - floor_line_m
    if left_h <= 0.0 then
        return cap
    end
    return math.min(cap, w * w / (2.0 * math.max(left_h, 0.01)))
end

-- The floor's lower bound on the wanted upward acceleration (1.14 (1)): the
-- existing downward limit with no need, the need itself once it is as large
-- as a routine level-off's deceleration, a straight line between.
function M.floor_bound(a_need, profile)
    local a_free = profile.a_u_d_down_max_g * GRAVITY
    local a_ref = profile.alt_accel_cap_mps2
    if not (a_ref > 0.0) then
        return a_need
    end
    return a_need - a_free * math.max(0.0, 1.0 - a_need / a_ref)
end

-- ---------------------------------------------------------------------
-- Ground ahead. Pure functions of the present readings; none stores
-- anything. A point is `{d, T}`: metres ahead along the direction of
-- flight, the ground's sea-level height there.
-- ---------------------------------------------------------------------

-- `measured.terrain` (`{along the nose, ground height, right of the nose}`
-- per point) turned onto the direction of flight, `alpha_deg` right of the
-- nose. Returns the track's points (within `half_width` of the track,
-- ahead, nearest first) and every point ahead; nil for anything but a
-- table, or for a grid with any non-finite number in it (the grid is then
-- missing for the step, never read in part).
function M.track_points(terrain, alpha_deg, half_width)
    if type(terrain) ~= "table" or not finite(alpha_deg) or not finite(half_width) then
        return nil
    end
    local ca, sa = math.cos(alpha_deg * RAD), math.sin(alpha_deg * RAD)
    local track, all = {}, {}
    for _, pt in ipairs(terrain) do
        if type(pt) ~= "table" or not (finite(pt[1]) and finite(pt[2]) and finite(pt[3])) then
            return nil
        end
        local d = pt[1] * ca + pt[3] * sa
        local s = pt[3] * ca - pt[1] * sa
        if d > 0.0 then
            all[#all + 1] = { d, pt[2] }
            if math.abs(s) <= half_width then
                track[#track + 1] = { d, pt[2] }
            end
        end
    end
    table.sort(track, function(a, b) return a[1] < b[1] end)
    return track, all
end

-- The ground line: the lowest ground height, `shift` s from now, from which
-- a climb at `v_rise` m/s begun then is over every point ahead `lead` s
-- before he gets there; never under the ground under the track at that
-- moment (`g0` now, then the track's points, straight lines between). It is
-- `law_terrain_w_floor`'s geometry solved for the height instead of the
-- rate, so one function serves the rise and the fall: a hill enters it
-- `height / v_rise` s away (or when it enters the grid), and it falls only
-- when the ground under him falls with nothing ahead holding it up. `points`
-- nearest first (`M.track_points`). nil for any non-finite input or a speed
-- that is not positive: never a stand-in.
function M.ground_line(points, g0, v, shift, v_rise, lead)
    if not (finite(g0) and finite(v) and v > 0.0 and finite(shift) and shift >= 0.0
        and finite(v_rise) and finite(lead))
    then
        return nil
    end
    for _, pt in ipairs(points) do
        if not (finite(pt[1]) and finite(pt[2])) then
            return nil
        end
    end
    local here = g0
    if shift > 0.0 then
        local d_s = v * shift
        local lo_d, lo_t = 0.0, g0
        here = nil
        for _, pt in ipairs(points) do
            if pt[1] >= d_s then
                here = lo_t + (pt[2] - lo_t) * (d_s - lo_d) / math.max(pt[1] - lo_d, 1e-6)
                break
            end
            lo_d, lo_t = pt[1], pt[2]
        end
        here = here or lo_t
    end
    local e = here
    for _, pt in ipairs(points) do
        local tau = pt[1] / v - shift
        if tau > 0.0 then
            local over = pt[2] - v_rise * math.max(tau - lead, 0.0)
            if over > e then
                e = over
            end
        end
    end
    return e
end

-- The 10 % rule on the line: the mode for this step and the frozen ground
-- height of hold (nil in follow). Hold stays while the line is within
-- `band` of the frozen height and no floor need bound on the last step;
-- anything else, a band of 0 or no line, is follow. The way back to hold is
-- `M.ground_release`.
function M.ground_mode(mode, datum, e0, band, need_bound)
    if not (finite(e0) and finite(band) and band > 0.0) then
        return "follow", nil
    end
    if mode == "hold" and finite(datum) and not need_bound and math.abs(e0 - datum) <= band then
        return "hold", datum
    end
    return "follow", nil
end

-- Follow returns to hold when the plan has arrived and the ground is quiet:
-- the plan within `terrain_follow_release_frac` x the band of its goal
-- (`e`), its rate and the line's rate under `terrain_follow_settle_mps`, and
-- the line 1 s ahead within the release band of the line now (`de`).
function M.ground_release(e, plan_v, goal_rate, de, band, profile)
    if not (finite(e) and finite(plan_v) and finite(goal_rate) and finite(de) and finite(band)) then
        return false
    end
    local rel = clamp(profile.terrain_follow_release_frac, 0.0, 1.0) * band
    local settle = profile.terrain_follow_settle_mps
    return math.abs(e) <= rel and math.abs(plan_v) <= settle and math.abs(goal_rate) <= settle
        and math.abs(de) <= rel
end

-- The floor's need ahead, m/s^2: the upward acceleration which, held from
-- now, puts him `clearance` m over each point ahead (the floor line) when he
-- gets there, each point's time taken `lag` s early. Zero while his height
-- and climb already carry him over (a need is real or it is zero), and while
-- he climbs faster than `protective_w_cap_mps`; at most
-- `protective_accel_cap_mps2`. It never reads the goal or the plan. nil for
-- any non-finite input or a speed that is not positive.
function M.need_ahead(points, asl, w, v, clearance, lag, profile)
    if not (finite(asl) and finite(w) and finite(v) and v > 0.0 and finite(clearance) and finite(lag)) then
        return nil
    end
    for _, pt in ipairs(points) do
        if not (finite(pt[1]) and finite(pt[2])) then
            return nil
        end
    end
    if w > profile.protective_w_cap_mps then
        return 0.0
    end
    local need = 0.0
    for _, pt in ipairs(points) do
        if pt[1] > 0.0 then
            local tau = math.max(pt[1] / v - lag, profile.terrain_tau_min_s)
            local a = 2.0 * (pt[2] + clearance - asl - w * tau) / (tau * tau)
            if a > need then
                need = a
            end
        end
    end
    return math.min(profile.protective_accel_cap_mps2, need)
end

-- The speed the ground allows, m/s: the speed at which the plan's own climb
-- (`routine_climb_rate_mps`) follows the steepest line from here to
-- `clearance` m over a point ahead. `false` when no point asks (flat ground
-- or ground below the line: no bound); nil for any non-finite input or a
-- speed that is not positive.
function M.speed_allowed(points, asl, v, clearance, lag, profile)
    if not (finite(asl) and finite(v) and v > 0.0 and finite(clearance) and finite(lag)) then
        return nil
    end
    local gamma = 0.0
    for _, pt in ipairs(points) do
        if not (finite(pt[1]) and finite(pt[2])) then
            return nil
        end
        if pt[1] > 0.0 then
            local slope = (pt[2] + clearance - asl) / math.max(pt[1] - v * lag, v * profile.terrain_tau_min_s)
            if slope > gamma then
                gamma = slope
            end
        end
    end
    if not (gamma > 0.0) then
        return false
    end
    return profile.routine_climb_rate_mps / gamma
end

-- The speed goal flown, never brought under `floor_mps` (`best_climb_kmh`)
-- by ground and never above the goal, so a goal at or under it is not
-- slowed. `allowed` false or nil leaves the goal as it is.
function M.speed_for_ground(speed_goal, allowed, floor_mps)
    if type(allowed) ~= "number" or not finite(allowed) or not finite(floor_mps) then
        return speed_goal
    end
    return math.min(speed_goal, math.max(allowed, floor_mps))
end

-- The stored speed goal (m/s) inside its lower bound to
-- `limits.max_ias_kmh` (the 280 cap), the one copy of the bound;
-- `step_references`, `init_at_take` and `step_bands` read it, so no source
-- of a goal goes round it. The lower bound is 0 km/h; a limit under it wins.
-- Nil for a non-finite goal or bound: no goal, never a number that reads as
-- a speed.
function M.speed_goal_bounded(stored_mps, cfg, limits)
    local lo, hi = 0.0, limits.max_ias_kmh
    if not finite(stored_mps) or not finite(hi) then
        return nil
    end
    return clamp(stored_mps * 3.6, math.min(lo, hi), hi) / 3.6
end

-- The mirror of the speed the ground allows: the speed the ground lifts a
-- slow goal to, m/s, and the lift (0 to 1). `ask` is the climb the ground
-- needs at the commanded speed (m/s); the lift is its excess over `routine`
-- over `span`, and the floor runs from the commanded speed (or
-- `best_climb`, the lower) at no lift to `best_climb` at full lift, so it
-- never lowers a goal and never lifts one past `best_climb`. Any non-finite
-- input or a span that is not positive: lift 0 and the commanded speed.
function M.speed_lift(commanded, ask, best_climb, span, routine)
    if not (finite(commanded) and finite(ask) and finite(best_climb) and finite(span) and span > 0.0
        and finite(routine))
    then
        return commanded, 0.0
    end
    local lift = clamp((ask - routine) / span, 0.0, 1.0)
    local low = math.min(commanded, best_climb)
    return low + (best_climb - low) * lift, lift
end

-- How far the climb's performance end is open at this speed, 0 to 1: 0 at
-- its foot, 1 at `best_climb_kmh` and above (measured ends, card 9c:
-- break-offs at 100 km/h with the collective at its top, none at 138 to
-- 140 km/h; the line between them a first cut). The foot is
-- `climb_open_lo_kmh`. 1 when `best_climb_kmh` is at or under the foot (the
-- off form); 0 (the routine end) for a speed or a bound that is not finite.
function M.climb_open(ias_kmh, cfg)
    local lo, hi = cfg.climb_open_lo_kmh, cfg.best_climb_kmh
    if not (finite(lo) and finite(hi)) then
        return 0.0
    end
    if hi <= lo then
        return 1.0
    end
    if not finite(ias_kmh) then
        return 0.0
    end
    return clamp((ias_kmh - lo) / (hi - lo), 0.0, 1.0)
end

-- ---------------------------------------------------------------------
-- Ground that asks for the performance end: two values, each between a
-- routine end and a performance end, placed every step by a function of its
-- own driver; no state, no mode. They return to the routine end as the
-- driver falls.
-- ---------------------------------------------------------------------

-- The climb the height plan may ask for ground, m/s, and the climb the
-- ground needs (`w_g`): the steepest rise from the ground under him (`g0`)
-- to a track point ahead, each point's time taken `terrain_lead_s` early
-- (never under `terrain_tau_min_s`). It reads the ground only, never the
-- goal or the plan, so flat or falling ground gives 0 and the climb is
-- `routine_climb_rate_mps` (a goal is not terrain). Above that the bound is
-- the ground's need, capped only at `climb_sane_max_mps`, a sane-values
-- ceiling on the quotient (no performance top; the collective's lines and
-- the height clock bound what is flown). A non-finite input or a speed that
-- is not positive gives the routine end and no `w_g`.
function M.ground_climb(points, g0, v, profile)
    local routine = profile.routine_climb_rate_mps
    local top = math.max(profile.one_law.climb_sane_max_mps or routine, routine)
    if type(points) ~= "table" or not (finite(g0) and finite(v) and v > 0.0) then
        return routine, nil
    end
    local w_g = 0.0
    for _, pt in ipairs(points) do
        if not (finite(pt[1]) and finite(pt[2])) then
            return routine, nil
        end
        if pt[1] > 0.0 and pt[2] > g0 then
            local tau = math.max(pt[1] / v - profile.terrain_lead_s, profile.terrain_tau_min_s)
            local w = (pt[2] - g0) / tau
            if w > w_g then
                w_g = w
            end
        end
    end
    return clamp(w_g, routine, top), w_g
end

-- The speed plan's largest deceleration while the ground holds the speed
-- goal flown under the commanded one and under the speed flown, m/s^2: how
-- far the speed flown (`v`) is above the goal flown, over
-- `ground_slow_time_s`, between `speed_accel_cap_mps2` (routine) and
-- `perf_slow_accel_mps2` (performance). Anything non-finite, or a time that
-- is not positive, gives the routine end.
function M.slow_pace(v, goal_flown, cfg)
    local routine = cfg.speed_accel_cap_mps2
    local perf = cfg.perf_slow_accel_mps2
    local t = cfg.ground_slow_time_s
    if not (finite(v) and finite(goal_flown) and finite(perf) and finite(t) and t > 0.0) then
        return routine
    end
    return clamp((v - goal_flown) / t, routine, math.max(perf, routine))
end

-- The floor in force (`F_eff`): the floor, or an AGL goal under it. While
-- the break marker is set (`rate_override_deg_s`) and the height goal is
-- above ground, a break raises it no higher than the nearer of
-- `break_clear_agl_m` and `deviation_frac` under the height he had -- the
-- firm line under a break; both floors hold, since the term only ever
-- raises `f_eff`. A non-finite `break_clear_agl_m` or `deviation_frac`
-- leaves the floor in force without the break term. `cfg` is
-- `profile.one_law`, nil outside a break.
local function floor_in_force(state, limits, cfg)
    local f_eff = limits.floor_agl_m
    if state.alt_goal_ref ~= "baro" and finite(state.alt_goal_m) then
        f_eff = math.min(f_eff, state.alt_goal_m)
    end
    if cfg ~= nil and state.rate_override_deg_s ~= nil
        and state.alt_goal_ref == "agl" and finite(state.alt_goal_m)
    then
        local clear, dev = cfg.break_clear_agl_m, cfg.deviation_frac
        if finite(clear) and finite(dev) then
            f_eff = math.max(f_eff, math.min(clear, state.alt_goal_m * (1.0 - dev)))
        end
    end
    return f_eff
end

-- The floor in force (M3's `F_eff`) less its tolerance (V13).
local function floor_line(state, limits, profile)
    local f_eff = floor_in_force(state, limits, profile.one_law)
    local dip = profile.floor_dip_tolerance_frac
    if not finite(dip) then
        dip = 0.0
    end
    return f_eff * (1.0 - clamp(dip, 0.0, 0.1))
end

-- Sharing when lift is short (1.4): takes the shortage from the three wanted
-- accelerations in proportion to each one's slack, by the one factor `k`
-- that brings the lift needed down to the lift available (bisection; `k` 1
-- when even that is not enough). Only an upward `a_u` gives.
function M.share_lift(a_f, a_r, a_u, n_av, slack)
    local function needed(k)
        local f = a_f * (1.0 - k * slack.f)
        local r = a_r * (1.0 - k * slack.r)
        local u = a_u
        if a_u > 0.0 then
            u = a_u * (1.0 - k * slack.u)
        end
        return math.sqrt((GRAVITY + u) ^ 2 + f * f + r * r) / GRAVITY, f, r, u
    end
    local n0 = needed(0.0)
    if not finite(n_av) or n0 <= n_av then
        return a_f, a_r, a_u, 0.0, n0
    end
    local lo, hi = 0.0, 1.0
    local n1 = needed(1.0)
    if n1 > n_av then
        lo = 1.0
    else
        for _ = 1, 24 do
            local mid = 0.5 * (lo + hi)
            if needed(mid) > n_av then
                lo = mid
            else
                hi = mid
            end
        end
        lo = hi
    end
    local _, f, r, u = needed(lo)
    return f, r, u, lo, n0
end

-- The slack table (1.4), kept in one place: what each wanted acceleration may
-- give when lift is short. `held_*` is how far a held value is off its goal,
-- as a share of `deviation_frac`. A deceleration the ground asks for
-- (`nx.ground_slowing`, with `a_f` the wanted forward acceleration negative)
-- gives nothing, the floor's need bound or not: it is what lends the
-- height. `spare` is height to spare in a break, 0 outside one or with the
-- floor's need binding (`step_wanted` only computes it then).
--
-- While the break marker is set and the floor's need does not bind: height
-- gives first, bank second, speed never. With the floor's or the ground's
-- need binding the rows are the ordinary ones (a protection is an input,
-- not a break rule).
local function slack_targets(nx, inp, a_need_binds, speed_goal, profile, a_f, spare)
    local cfg = profile.one_law
    local t = { f = 1.0, r = 1.0, u = 1.0 }
    local keep_f = nx.ground_slowing and a_f < 0.0
    -- A speed-up gives nothing either while the pedal binds or its line is
    -- the collective's limit, whoever asked for it: more speed is what
    -- gives the pedal its room back, and controllability ranks above the
    -- height's routine share.
    if (nx.pedal_binding or nx.lim_reason == "ped") and a_f > 0.0 then
        keep_f = true
    end
    local in_break = nx.rate_override_deg_s ~= nil
    if a_need_binds then
        t.u = 0.0
        if keep_f then
            t.f = 0.0
        end
        return t
    end
    local band = cfg.deviation_frac
    -- Speed: a change in progress gives (1); a held speed gives the unused
    -- share of its 10 %; a break never gives speed, whether speeding up
    -- toward 200 or holding faster.
    if math.abs(speed_goal - nx.ref_spd.x) > 0.5 then
        t.f = 1.0
    elseif inp.ias ~= nil and speed_goal > 0.0 then
        t.f = 1.0 - clamp(math.abs(inp.ias - speed_goal) / (band * speed_goal), 0.0, 1.0)
    end
    if in_break then
        t.f = 0.0
    end
    -- Height: the same two rows outside a break. In a break, the height's
    -- correction gives first: the spare, plus the unused share of the
    -- ordinary row (a change in progress 1; a held height the unused share
    -- of its 10 %).
    local goal_h = nx.height_goal_frame
    local h_meas = nx.height_meas
    local plan_goal = nx.plan_goal_h
    if finite(plan_goal) and math.abs(plan_goal - nx.ref_h.x) > 2.0 then
        t.u = 1.0
    elseif finite(goal_h) and finite(h_meas) and math.abs(goal_h) > 1.0 then
        t.u = 1.0 - clamp(math.abs(h_meas - goal_h) / (band * math.abs(goal_h)), 0.0, 1.0)
    end
    if in_break then
        local s = finite(spare) and clamp(spare, 0.0, 1.0) or 0.0
        t.u = s + (1.0 - s) * t.u
        t.r = 1.0 - s
    else
        -- Heading: held gives nothing ("Heading I'd like to keep quite
        -- stable"); an ordinary turn in progress gives first.
        local turning = nx.turn_mode or nx.bank_hold_deg ~= nil
            or (finite(nx.heading_goal_deg) and math.abs(wrap180(nx.heading_goal_deg - nx.ref_hdg.x)) > 1.0)
        t.r = turning and 1.0 or 0.0
    end
    if keep_f then
        t.f = 0.0
    end
    return t
end

-- The nose at the moment the measured forward acceleration belongs to: that
-- acceleration is `accel_age_s` old, so the wanted change is added to the
-- nose of that moment, not of this step. The shift is bounded to what the
-- largest asked nose rate gives in that time, so an upset's pitch rate
-- cannot move the wanted nose further. A missing or non-finite pitch rate,
-- or an age of 0, shifts nothing.
function M.nose_then(theta, q, cfg)
    local age = cfg.accel_age_s
    if not (finite(q) and finite(age) and age > 0.0 and finite(cfg.nose_rate_max_deg_s)) then
        return theta
    end
    local most = cfg.nose_rate_max_deg_s * age
    return theta - clamp(q * age, -most, most)
end

-- Wanted attitude from wanted acceleration (1.5), bounded to the limits.
-- Pitch counts from the nose of the acceleration's own moment. The bank
-- reads `phi_bar`, the bank averaged over the estimator's `w_v_s` (0.1 s),
-- and is not shifted (no fault has flown there).
function M.direction(a_f_star, a_r_star, inp, n_hat, bank_limit, cfg)
    local n = math.max(n_hat, cfg.tilt_floor_g)
    local theta_star, phi_star = inp.theta, inp.phi_bar
    if finite(inp.a_f) and inp.theta ~= nil then
        theta_star = M.nose_then(inp.theta, inp.q, cfg) - (a_f_star - inp.a_f) / (GRAVITY * n) * DEG
    end
    if finite(inp.a_r) and inp.phi_bar ~= nil then
        phi_star = inp.phi_bar + (a_r_star - inp.a_r) / (GRAVITY * n) * DEG
    end
    if theta_star ~= nil then
        theta_star = clamp(theta_star, cfg.nose_min_deg, cfg.nose_max_deg)
    end
    if phi_star ~= nil then
        phi_star = clamp(phi_star, -bank_limit, bank_limit)
    end
    return theta_star, phi_star
end

-- BL-21 stage 3: the Mi-8 cyclic's own wanted attitude (plan "Cyclic"),
-- read by the move-and-hold controller (`M.cyclic_hold_step`) INSTEAD of
-- `theta_star`/`phi_star`: those mix the MEASURED attitude with the
-- instantaneous acceleration error (`M.direction`), so they move with
-- the aircraft while a stick move is still being answered -- a settle
-- term or ordinary transient lag then reads as a second wanted-attitude
-- change and provokes another move mid-answer. Bank comes from the
-- heading still (the measured heading error, `inp.psi_s`, never the
-- paced `ref_hdg`) with a lead on the PRESENT measured turn rate; nose
-- from the speed still with a lead on the MEASURED acceleration (`inp.
-- a_f`) around a slowly filtered level attitude (`cyc_lvl_tau`), never
-- from `ref_spd`. `bank_hold_deg` (a literal held bank) and `turn_mode`
-- (a held turn rate) take the same precedence `step_references` gives
-- `ref_hdg` -- bank hold, then turn mode, then a heading goal -- rather
-- than reading `heading_goal_deg`, which is stale while either is
-- active. `turn_share`/the forward-accel share -- the fraction `step_
-- wanted`'s own lift-sharing already left of the turn/forward accel this
-- step (`nx.turn_share`, `nx.dbg_a_f`/`nx.dbg_a_f_want`, both current by
-- the time this runs) -- carry the floor/terrain/climb protections and
-- ground-slowing's own reductions through to the stick without
-- re-deriving lift-sharing here; `speed_goal` is the same (ground-
-- slowing/speed-lift-adjusted) value `step_wanted` itself uses, so those
-- already reach the nose too. Below the measured speed range (`inp.lam`
-- under 1, hover and drift hold) `M.update` does not call this at all --
-- the continuous law flies there unchanged, "no SAU data there".
function M.cyclic_goal(nx, inp, speed_goal, dt, bank_limit, cfg)
    local phi, theta = nil, nil
    if finite(inp.phi_bar) and finite(inp.v_t) and finite(inp.psi_s) then
        local v = math.max(inp.v_t, 10.0)
        local rate_goal = nil
        if finite(nx.bank_hold_deg) then
            phi = nx.bank_hold_deg
        elseif nx.turn_mode then
            rate_goal = nx.turn_goal_deg_s or 0.0
        elseif finite(nx.heading_goal_deg) then
            local rate = GRAVITY * math.tan(inp.phi_bar * RAD) / v * DEG
            local e = wrap180(nx.heading_goal_deg - inp.psi_s)
            rate_goal = cfg.cyc_k_hdg * (e - cfg.cyc_lead_hdg * rate)
        end
        if phi == nil and rate_goal ~= nil then
            phi = math.atan(rate_goal * RAD * v / GRAVITY) * DEG
            phi = clamp(phi, -bank_limit, bank_limit)
        end
        if phi ~= nil then
            local share = clamp(finite(nx.turn_share) and nx.turn_share or 1.0, 0.0, 1.0)
            phi = clamp(share * phi, -bank_limit, bank_limit)
        end
    end
    if finite(inp.theta) and finite(inp.a_f) and finite(inp.v_m) and finite(speed_goal) then
        local pitch_share = 1.0
        if finite(nx.dbg_a_f) and finite(nx.dbg_a_f_want) and math.abs(nx.dbg_a_f_want) > 1e-6 then
            pitch_share = clamp(nx.dbg_a_f / nx.dbg_a_f_want, 0.0, 1.0)
        end
        local lvl = inp.theta + inp.a_f / GRAVITY * DEG
        nx.cyc_lvl = nx.cyc_lvl or lvl
        nx.cyc_lvl = nx.cyc_lvl + (lvl - nx.cyc_lvl) * math.min(1.0, dt / cfg.cyc_lvl_tau)
        local a = pitch_share * clamp(cfg.cyc_k_spd * (speed_goal - inp.v_m - cfg.cyc_lead_spd * inp.a_f),
            -cfg.cyc_a_max, cfg.cyc_a_max)
        theta = clamp(nx.cyc_lvl - a / GRAVITY * DEG, -cfg.cyc_nose, cfg.cyc_nose)
    end
    return theta, phi
end

-- BL-21 stage 3: one axis (pitch or roll) of the Mi-8 cyclic's move-and-
-- hold controller (plan "Cyclic" -- user: "holding the cyclic still...
-- if a correction is needed, then a movement and holding still"). `cyc`
-- = {target_u, fin, t}; nil `want`/`meas`/`rate`/`prev_u`/`ias_kmh` means
-- a signal this needs is missing this step, so nothing here decides a
-- move (the caller treats the axis as missing for the step, same output-
-- hold/hand-back as any other missing signal). `prev_u` is the law's own
-- last written stick, never the measured cockpit position (the write-
-- bias domain differs during the take's fast-pin, `M.update`). `t` is
-- time since the last move was DECIDED, not whether the stick is still
-- physically ramping toward it: at the real `stick_rate_max` a typical
-- move (a few degrees / `K`) completes within one or two steps, so a
-- "still ramping" test would read as "already still" almost every step
-- and never gate anything. Once `t` passes `settle_` with the measured
-- rate under 1 deg/s, `fin` -- the attitude this stick is believed to
-- settle at -- is relearned at the MEASURED attitude, never the wanted
-- one. A new move is issued once `want` and `fin` differ by more than
-- `band_` for `still_`, or sooner by more than `cfg.cyclic_big_band_
-- mult` x that band for 0.4 x `still_` (a much larger difference may
-- interrupt earlier); a move aims straight at `want` (`fin` is set to
-- it, to be relearned at the real settled attitude once the stick holds
-- long enough). `want` is already bounded to a physically sane attitude
-- by `M.cyclic_goal`'s own clamps (the bank limit, `cyc_nose`), so a
-- move is itself bounded by construction -- no separate per-move size
-- cap is needed. Returns the stick position for THIS step only, ramped
-- at most `step_u` toward `target_u`: the one-step-ahead position `M.
-- update`'s solve must pin `s`/`l` to, not the eventual `target_u`.
function M.cyclic_hold_step(cyc, want, meas, rate, prev_u, k_table, ias_kmh, dt, step_u, cfg, band_, still_, settle_)
    if cyc == nil or not (finite(want) and finite(meas) and finite(rate) and finite(prev_u) and finite(ias_kmh)) then
        return nil, cyc
    end
    local nx_cyc = { target_u = cyc.target_u, fin = cyc.fin, t = cyc.t + dt }
    if nx_cyc.t > settle_ and math.abs(rate) < 1.0 then
        nx_cyc.fin = meas
    end
    local e = want - nx_cyc.fin
    local big = cfg.cyclic_big_band_mult
    if (math.abs(e) > band_ and nx_cyc.t > still_) or (math.abs(e) > big * band_ and nx_cyc.t > 0.4 * still_) then
        local K = interp(k_table, ias_kmh)
        nx_cyc.target_u = clamp(prev_u + e / K, -1.0, 1.0)
        nx_cyc.fin = want
        nx_cyc.t = 0.0
    end
    local ramped = clamp(nx_cyc.target_u, prev_u - step_u, prev_u + step_u)
    return clamp(ramped, -1.0, 1.0), nx_cyc
end

-- The bank's lead out of a turn, deg/s: the roll rate that keeps the bank
-- with the heading plan's own change of turn rate, `bank_lead_share` x
-- (V_t / g) x cos^2(bank) x the plan's acceleration x its clock (`wait`) x
-- what the lift sharing left of the turn (`share`). Zero where it would add
-- bank: toward more bank it carried the bank 3.4 to 4.1 deg past its limit
-- on the bench and bought nothing. Nothing measured is differentiated; zero
-- without the bank or the speed.
function M.bank_lead(a_ref, wait, share, phi, v_t, cfg)
    if not (finite(a_ref) and finite(wait) and finite(share) and finite(phi) and finite(v_t)
        and finite(cfg.bank_lead_share))
    then
        return 0.0
    end
    local cosphi = math.cos(clamp(phi, -80.0, 80.0) * RAD)
    local lead = cfg.bank_lead_share * v_t / GRAVITY * cosphi * cosphi * a_ref
        * clamp(wait, 0.0, 1.0) * clamp(share, 0.0, 1.0)
    if lead * phi > 0.0 then
        return 0.0
    end
    return clamp(lead, -cfg.roll_rate_max_deg_s, cfg.roll_rate_max_deg_s)
end

-- Wanted turning (1.6): the asked nose and bank rates, bounded and changing
-- at most at their acceleration bounds; then body rates with the turn
-- kinematics, then the wanted angular acceleration (the correction, with its
-- own larger bound; pitch has its own gain). `phi_lead` (deg/s) is added to
-- the asked bank rate inside its bounds.
function M.wanted_turning(prev, theta_star, phi_star, psi_dot_star, inp, dt, cfg, phi_lead)
    local out = { theta_dot = prev.theta_dot, phi_dot = prev.phi_dot }
    if theta_star ~= nil and inp.theta ~= nil then
        local des = clamp(cfg.k_att * (theta_star - inp.theta), -cfg.nose_rate_max_deg_s, cfg.nose_rate_max_deg_s)
        out.theta_dot = approach(prev.theta_dot, des, cfg.nose_accel_max_deg_s2 * dt)
    end
    if phi_star ~= nil and inp.phi ~= nil then
        local des = clamp(cfg.k_att * (phi_star - inp.phi) + (phi_lead or 0.0),
            -cfg.roll_rate_max_deg_s, cfg.roll_rate_max_deg_s)
        out.phi_dot = approach(prev.phi_dot, des, cfg.roll_accel_max_deg_s2 * dt)
    end
    local phi = (inp.phi or 0.0) * RAD
    local theta = (inp.theta or 0.0) * RAD
    local psi_dot = psi_dot_star or 0.0
    out.q = out.theta_dot * math.cos(phi) + psi_dot * math.sin(phi) * math.cos(theta)
    out.p = out.phi_dot - psi_dot * math.sin(theta)
    out.r = psi_dot * math.cos(phi) * math.cos(theta) - out.theta_dot * math.sin(phi)
    if inp.q ~= nil then
        out.q_dot = clamp(cfg.k_rate_pitch * (out.q - inp.q), -cfg.corr_max_pitch_deg_s2, cfg.corr_max_pitch_deg_s2)
    end
    if inp.p ~= nil then
        out.p_dot = clamp(cfg.k_rate * (out.p - inp.p), -cfg.corr_max_roll_deg_s2, cfg.corr_max_roll_deg_s2)
    end
    return out
end

-- Weighted least squares over the free controls (normal equations, at most
-- 3 by 3, partial pivoting). `rows[i]` = {g = {s=, l=, c=}, e = target, w =
-- weight}. A singular system moves nothing.
local function least_squares(rows, free)
    local n = #free
    local a, b = {}, {}
    for i = 1, n do
        a[i] = {}
        b[i] = 0.0
        for j = 1, n do
            a[i][j] = 0.0
        end
    end
    for _, row in ipairs(rows) do
        for i = 1, n do
            local gi = row.g[free[i]] or 0.0
            b[i] = b[i] + row.w * gi * row.e
            for j = 1, n do
                a[i][j] = a[i][j] + row.w * gi * (row.g[free[j]] or 0.0)
            end
        end
    end
    for col = 1, n do
        local pivot = col
        for r = col + 1, n do
            if math.abs(a[r][col]) > math.abs(a[pivot][col]) then
                pivot = r
            end
        end
        if math.abs(a[pivot][col]) < 1e-12 then
            return nil
        end
        a[col], a[pivot] = a[pivot], a[col]
        b[col], b[pivot] = b[pivot], b[col]
        for r = col + 1, n do
            local f = a[r][col] / a[col][col]
            for c = col, n do
                a[r][c] = a[r][c] - f * a[col][c]
            end
            b[r] = b[r] - f * b[col]
        end
    end
    local x = {}
    for i = n, 1, -1 do
        local sum = b[i]
        for j = i + 1, n do
            sum = sum - a[i][j] * x[j]
        end
        x[i] = sum / a[i][i]
    end
    local out = {}
    for i = 1, n do
        out[free[i]] = finite(x[i]) and x[i] or 0.0
    end
    return out
end

-- The solve (1.7, 1.8): moves the free controls by the effect matrix toward
-- the wanted values; a control that would pass its bound is fixed there and
-- the remaining rows are solved again for the others, at most three passes.
-- `base[u]` is where the control stands (the cockpit, plus anything already
-- added), `lo[u]`/`hi[u]` its bounds for the step. Returns the commands.
function M.solve(rows, controls, base, lo, hi)
    local delta, fixed = {}, {}
    -- A control already pinned to one value (`lo[u]==hi[u]`, the cyclic-hold
    -- callers' way of planning a control exactly) is fixed before the first
    -- pass, not left "free" until its own bound-violation check catches it:
    -- otherwise a *different* control's bound binding in that same first
    -- pass is checked against the pinned control's uninformed, free-roaming
    -- joint-fit value, not its true pinned one (found on review: a
    -- collective rate bound coinciding with a pinned cyclic axis solved to
    -- the wrong end of the collective's own window).
    for _, u in ipairs(controls) do
        if lo[u] == hi[u] then
            delta[u] = lo[u] - base[u]
            fixed[u] = true
        end
    end
    for _ = 1, 3 do
        local free = {}
        for _, u in ipairs(controls) do
            if not fixed[u] then
                free[#free + 1] = u
            end
        end
        if #free == 0 then
            break
        end
        local adjusted = {}
        for i, row in ipairs(rows) do
            local e = row.e
            for u in pairs(fixed) do
                e = e - (row.g[u] or 0.0) * delta[u]
            end
            adjusted[i] = { g = row.g, e = e, w = row.w }
        end
        local sol = least_squares(adjusted, free) or {}
        local violated = false
        for _, u in ipairs(free) do
            delta[u] = sol[u] or 0.0
            local target = base[u] + delta[u]
            if target < lo[u] or target > hi[u] then
                violated = true
                delta[u] = clamp(target, lo[u], hi[u]) - base[u]
                fixed[u] = true
            end
        end
        if not violated then
            break
        end
    end
    local cmd = {}
    for _, u in ipairs(controls) do
        cmd[u] = clamp(base[u] + (delta[u] or 0.0), lo[u], hi[u])
    end
    return cmd
end

-- The state factor of the expected stick (1.7a, 1.13): 1 in level flight at
-- that speed, more when the speed vector comes from above the nose, none at
-- `alpha_span` above the level angle, aft beyond that. nil without an angle
-- of attack (the expectation is missing; the correction still runs).
function M.state_factor(aoa_deg, c_hat, x_c, v_mps, v_kmh, cfg)
    if not (finite(aoa_deg) and finite(c_hat) and finite(x_c) and finite(v_mps) and finite(v_kmh)) then
        return nil
    end
    local alpha = clamp(aoa_deg, -cfg.alpha_bound_deg, cfg.alpha_bound_deg)
    local shift = DEG * cfg.lift_cell * (c_hat - x_c) * cfg.t_h_s / math.max(v_mps, 10.0)
    local alpha_h = alpha - clamp(shift, -cfg.alpha_h_bound_deg, cfg.alpha_h_bound_deg)
    local level = interp(cfg.alpha_level_table, v_kmh)
    return clamp(1.0 + (level - alpha_h) / cfg.alpha_span_deg, cfg.f_state_min, cfg.f_state_max)
end

-- The stick a collective movement is expected to need (1.7a): forward with a
-- raise (aft with a lowering) by `rho_s` x the state factor, a lowering at
-- `d_down` of a raise; at most `expect_share` of the movement and of the
-- collective's pace in the step.
function M.expected_stick(d_x_c, f, v_kmh, dt, cfg)
    if not finite(f) or not finite(d_x_c) or not finite(v_kmh) or d_x_c == 0.0 then
        return 0.0
    end
    local dfac = d_x_c > 0.0 and 1.0 or cfg.d_down
    local amount = -interp(cfg.rho_s_table, v_kmh) * f * dfac * d_x_c
    local bound = math.min(cfg.expect_share * math.abs(d_x_c), cfg.expect_share * cfg.c_pace * dt)
    return clamp(amount, -bound, bound)
end

-- The pedal a collective movement and a speed reference change are expected
-- to need (1.7a): right with a raise by `rho_d` x `rho_d_scale`, left for
-- speeding up by `k_dV`; plan domain (+ left). `rho_d` is `rho_d_table`.
function M.expected_pedal(d_c, d_v_ref_kmh, v_kmh, cfg)
    if not finite(v_kmh) then
        return 0.0
    end
    local amount = 0.0
    local bound = 0.0
    if finite(d_c) then
        amount = amount - interp(cfg.rho_d_table, v_kmh) * cfg.rho_d_scale * d_c
        bound = bound + cfg.expect_share * math.abs(d_c)
    end
    if finite(d_v_ref_kmh) then
        amount = amount + interp(cfg.k_dv_table, v_kmh) * d_v_ref_kmh
        bound = bound + cfg.k_dv_bound_per_kmh * math.abs(d_v_ref_kmh)
    end
    return clamp(amount, -bound, bound)
end

-- The pedal a turn needs, law domain (+ right): the pedal that holds the
-- nose round with the direction of flight, `k_turn` per deg/s of the turn
-- rate the bank will give `turn_ped_lead_s` from now, the bank moving at the
-- law's own wanted roll rate `phi_dot_star`. Read from the bank, which the
-- direction of flight turns with. A position: its change is the movement.
-- nil without the bank or the speed (the term then holds; it is never read
-- as wings level).
function M.turn_pedal(phi, v_t, ias_kmh, phi_dot_star, profile)
    local cfg = profile.one_law
    if not (finite(phi) and finite(v_t) and finite(ias_kmh)) then
        return nil
    end
    local rate = finite(phi_dot_star) and phi_dot_star or 0.0
    local look = clamp(phi + cfg.turn_ped_lead_s * rate, -profile.break_max_bank_deg, profile.break_max_bank_deg)
    local turn = turn_rate_at_bank(look, math.max(v_t, profile.yaw_damp_v_floor_mps))
    local ped = cfg.turn_ped_scale * interp(cfg.k_turn_table, ias_kmh) * turn
    return clamp(ped, -cfg.turn_ped_max, cfg.turn_ped_max)
end

-- The lift lost per m/s of vertical speed, m/s^2 per m/s, at an indicated
-- airspeed in km/h ("That too is really a function of speed, not a table"):
-- a straight line in speed, `lift_per_vs_rotor` +
-- `lift_per_vs_wing_per_kmh` x IAS, bounded to
-- `lift_per_vs_min`..`lift_per_vs_max`. 0 for a missing or non-finite speed:
-- never read at a stand-in speed.
function M.lift_per_vs(ias_kmh, cfg)
    if not finite(ias_kmh) then
        return 0.0
    end
    local loss = cfg.lift_per_vs_rotor + cfg.lift_per_vs_wing_per_kmh * ias_kmh
    if not finite(loss) then
        return 0.0
    end
    return clamp(loss, cfg.lift_per_vs_min, cfg.lift_per_vs_max)
end

-- The sideslip this aircraft rests at, deg, at an indicated airspeed in km/h:
-- `beta_rest_a` / V^2 + `beta_rest_b`, the tail rotor's side thrust carried
-- by the fuselage over the dynamic pressure, less the fin's share. V is
-- taken inside `beta_rest_v_lo_kmh`..`beta_rest_v_hi_kmh`, so the value
-- stays inside what those two speeds give. nil for a missing or non-finite
-- speed (the caller holds the last value; never read at a stand-in speed),
-- as for a non-finite result.
function M.beta_rest_fn(ias_kmh, cfg)
    if not finite(ias_kmh) then
        return nil
    end
    local v = clamp(ias_kmh, cfg.beta_rest_v_lo_kmh, cfg.beta_rest_v_hi_kmh)
    local beta = cfg.beta_rest_a / (v * v) + cfg.beta_rest_b
    if not finite(beta) then
        return nil
    end
    return beta
end

-- Ball per degree of sideslip at an indicated airspeed in km/h:
-- `ball_per_deg_k` x V^2, the ball reading side force over weight and the
-- fuselage's side force per degree going with the dynamic pressure. V is
-- taken inside `beta_rest_v_lo_kmh`..`beta_rest_v_hi_kmh`, as the sideslip
-- function's is. nil for a missing or non-finite speed, and for a
-- `ball_per_deg_k` that is not a positive finite number (the off value: the
-- learner waits for a centred ball).
function M.ball_per_deg(ias_kmh, cfg)
    local k = cfg.ball_per_deg_k
    if not (finite(ias_kmh) and finite(k) and k > 0.0) then
        return nil
    end
    local v = clamp(ias_kmh, cfg.beta_rest_v_lo_kmh, cfg.beta_rest_v_hi_kmh)
    local g = k * v * v
    if not (finite(g) and g > 0.0) then
        return nil
    end
    return g
end

-- The aircraft at rest in yaw on this step: the nose's own turn rate under
-- the settle rate, the ball within `beta_rest_ball` of its centre and the
-- bank under `takeover_level_bank_deg`. With the pedals on the sideslip,
-- level flight too: the height plan's rate `plan_v` and the vertical speed
-- under `beta_rest_vs_mps`, and the collective within `beta_rest_c_still` of
-- its lagged value `x_c`, because the ball centres at a different sideslip
-- for every collective position at 150 km/h. A missing reading is not at
-- rest. `any_ball` drops the ball's centre condition (it still has to be
-- there): the ball-per-degree learner reads the ball's offset instead of
-- waiting for it to centre.
function M.beta_at_rest(inp, profile, limits, plan_v, x_c, any_ball)
    local cfg = profile.one_law
    local rest = inp.psi_dot ~= nil and math.abs(inp.psi_dot) < profile.turn_settle_deg_s
        and inp.ball ~= nil
        and (any_ball or math.abs(inp.ball - profile.ball_centre) < cfg.beta_rest_ball)
        and inp.phi ~= nil and math.abs(inp.phi) < limits.takeover_level_bank_deg
    if rest then
        local vs = cfg.beta_rest_vs_mps
        rest = inp.w ~= nil and math.abs(inp.w) < vs and finite(plan_v) and math.abs(plan_v) < vs
            and inp.c ~= nil and finite(x_c) and math.abs(inp.c - x_c) <= cfg.beta_rest_c_still
    end
    return rest
end

-- How much more than the wanted upward acceleration the lift row asks, as a
-- share of it: the vertical speed changes by the wanted acceleration x
-- `lift_ahead_s` over the time the lift loop takes to answer, and each m/s
-- of it costs `lift_per_vs` of lift, so the row asks for that now rather
-- than after the loss shows. What it adds, the wanted acceleration x this
-- share, is zero in a held climb or descent. A missing or non-finite speed
-- gives 0.
function M.lift_ahead(ias_kmh, cfg)
    if not finite(ias_kmh) then
        return 0.0
    end
    local ahead = cfg.lift_per_vs_scale * M.lift_per_vs(ias_kmh, cfg) * cfg.lift_ahead_s
    if not finite(ahead) then
        return 0.0
    end
    return clamp(ahead, 0.0, cfg.lift_ahead_max)
end

-- The hand-back: the one place this law stops. Returns the reason (nil:
-- none) and the yaw-rate count, in seconds: it grows by the step's time
-- while the yaw rate is beyond the threshold, returns to zero the step it is
-- not, and is left as it is on a step with no yaw rate.
function M.handback_check(count, dt, inp, cfg)
    local reason = nil
    if inp.r ~= nil then
        if math.abs(inp.r) > cfg.handback_yaw_rate_deg_s then
            count = count + dt
        else
            count = 0.0
        end
        if count >= cfg.handback_yaw_rate_s - 1e-6 then
            reason = "handback_yaw"
        end
    end
    -- BL-21 stage 3, point 5: the same VRS speed key `height_row` plans
    -- against (`inp.vrs_speed_kmh`, already resolved by `read_inputs` on
    -- the live path; recomputed here when missing, e.g. a hand-built
    -- `inp` in a test) -- "at every place that decides on" it.
    local hb_key_kmh = inp.vrs_speed_kmh
    if hb_key_kmh == nil then
        hb_key_kmh = vrs_speed_kmh(inp, cfg)
    end
    if hb_key_kmh ~= nil and inp.w ~= nil and hb_key_kmh < cfg.handback_vrs_ias_kmh
        and inp.w < -cfg.handback_vrs_sink_mps
    then
        reason = "handback_vrs"
    end
    if inp.phi ~= nil and math.abs(inp.phi) > cfg.handback_bank_deg then
        reason = "handback_bank"
    end
    if inp.theta ~= nil and math.abs(inp.theta) > cfg.handback_nose_deg then
        reason = "handback_nose"
    end
    return reason, count
end

-- ---------------------------------------------------------------------
-- The "when": rows of the generator by goal and pace (normal, break).
-- ---------------------------------------------------------------------

local function bank_limit_deg(state, limits, profile)
    local limit = limits.max_turn_bank_deg
    if state.rate_override_deg_s ~= nil then
        limit = math.max(limit, profile.break_max_bank_deg)
    end
    if finite(state.bank_hold_deg) then
        limit = math.max(limit, math.min(math.abs(state.bank_hold_deg), profile.break_max_bank_deg))
    end
    return limit
end

local function height_row(inp, limits, profile, g_s)
    local cfg = profile.one_law
    local a_max = profile.alt_accel_cap_mps2 * g_s
    if inp.ias_kmh ~= nil and profile.alt_accel_cap_fast_kmh > profile.schedule_full_speed_kmh then
        local frac = clamp((inp.ias_kmh - profile.schedule_full_speed_kmh)
            / (profile.alt_accel_cap_fast_kmh - profile.schedule_full_speed_kmh), 0.0, 1.0)
        a_max = a_max + frac * (profile.alt_accel_cap_fast_mps2 - profile.alt_accel_cap_mps2)
    end
    local sink = profile.routine_descent_rate_mps
    -- Vortex ring (section 3): the sink bound by the VRS speed key --
    -- plain IAS (every aircraft lacking `cfg.vrs_speed_source`) or the
    -- Mi-8's lower-of-horizontal-ground/-air speed (point 5,
    -- `vrs_speed_kmh`) -- approached at the generator's own acceleration
    -- and jerk. `inp.vrs_speed_kmh` is already resolved on the live path
    -- (`read_inputs`); recomputed here when missing (`M.height_plan_
    -- row`'s own synthetic, `ias_kmh`-only `inp`).
    local key_kmh = inp.vrs_speed_kmh
    if key_kmh == nil then
        key_kmh = vrs_speed_kmh(inp, cfg)
    end
    if key_kmh ~= nil and key_kmh < profile.routine_descent_full_ias_kmh then
        local lo_kmh = limits.vrs_ias_threshold_kmh
        local vrs = limits.vrs_max_descent_mps
        if key_kmh < lo_kmh then
            local frac = clamp(key_kmh / math.max(lo_kmh, 1.0), 0.0, 1.0)
            sink = limits.vrs_tight_max_descent_mps + frac * (vrs - limits.vrs_tight_max_descent_mps)
        else
            local frac = clamp((key_kmh - lo_kmh)
                / math.max(profile.routine_descent_full_ias_kmh - lo_kmh, 1.0), 0.0, 1.0)
            sink = vrs + frac * (sink - vrs)
        end
    end
    return {
        v_lo = -sink, v_hi = profile.routine_climb_rate_mps,
        a_max = a_max, j_max = cfg.jerk_height_mps3 * g_s,
    }
end

-- The height plan's bounds at a speed, outside a step: what the replay tool
-- runs the plan's own generator with ("the plan drawn for the rate held").
function M.height_plan_row(ias_kmh, limits, profile)
    return height_row({ ias_kmh = ias_kmh }, limits, profile, schedule(ias_kmh, profile))
end

-- The one law's own speed cap (`one_law.speed_accel_cap_mps2`). Under
-- 80 km/h it blends by λ toward the profile's `speed_accel_cap_mps2` (the
-- user: "acceleration, use older model as reference"). While the speed-up
-- for control runs (`pedal_binding`) the cap is `yaw_up_accel_mps2` and its
-- jerk and snap are not scheduled down: controllability ranks above the
-- routine profile.
local function speed_row(profile, g_s, lam, speed_up)
    local cfg = profile.one_law
    local cap = cfg.speed_accel_cap_mps2
    if lam < 1.0 then
        cap = lam * cap + (1.0 - lam) * profile.speed_accel_cap_mps2
    end
    if speed_up then
        local up = cfg.yaw_up_accel_mps2
        return {
            v_lo = -math.max(cap * g_s, up), v_hi = math.max(cap * g_s, up),
            a_max = cfg.jerk_speed_mps3, j_max = cfg.snap_speed_mps4,
        }
    end
    local v_max = cap * g_s
    return {
        v_lo = -v_max, v_hi = v_max,
        a_max = cfg.jerk_speed_mps3 * g_s, j_max = cfg.snap_speed_mps4 * g_s,
    }
end

-- The heading plan's bounds. Under 80 km/h each blends by λ toward the hover
-- turn: `hover_yaw_rate_max_deg_s`, slower to the right as right pedal runs
-- short (pedal left over where the pedal line begins to close, never under
-- `pedal_turn_rate_floor_frac`; a missing reading does not slow it),
-- `hover_yaw_accel_deg_s2` and `hover_yaw_jerk_deg_s3`. At rest the forward
-- bounds (the bank's turn and a jerk divided by a speed floored at 1 m/s,
-- 195 deg/s^3) weigh nothing.
local function heading_row(state, inp, limits, profile, g_s)
    local cfg = profile.one_law
    local v_t = math.max(inp.v_t or 1.0, 1.0)
    local is_break = state.rate_override_deg_s ~= nil
    local v_max = turn_rate_at_bank(bank_limit_deg(state, limits, profile), v_t)
    local a_max = profile.heading_accel_cap_deg_s2 * g_s
    if is_break then
        a_max = a_max * profile.break_omega_heading / profile.omega_heading
        if finite(state.rate_override_deg_s) and state.rate_override_deg_s ~= 0.0 then
            v_max = math.min(v_max, math.abs(state.rate_override_deg_s))
        end
    end
    local j_max = cfg.jerk_turn_mps3 / v_t * DEG * g_s
    local lam = inp.lam
    if lam < 1.0 then
        local h = profile.hover_yaw_rate_max_deg_s
        local h_right = h
        local full = profile.pedal_ceiling_margin + cfg.c_pace / cfg.k_ped
        if finite(state.ped_left) and full > 0.0 then
            h_right = h * clamp(state.ped_left / full, profile.pedal_turn_rate_floor_frac, 1.0)
        end
        return {
            v_lo = -(lam * v_max + (1.0 - lam) * h),
            v_hi = lam * v_max + (1.0 - lam) * h_right,
            a_max = lam * a_max + (1.0 - lam) * cfg.hover_yaw_accel_deg_s2,
            j_max = lam * j_max + (1.0 - lam) * cfg.hover_yaw_jerk_deg_s3,
        }
    end
    return {
        v_lo = -v_max, v_hi = v_max,
        a_max = a_max, j_max = j_max,
    }
end

-- The heading plan's bounds outside a step (tests, the replay tool): `state`
-- gives the break, the held bank and `ped_left`; `ias_kmh`, `v_t_mps` and
-- `lam` the speed and λ the row reads.
function M.heading_plan_row(state, ias_kmh, v_t_mps, lam, limits, profile)
    local inp = { ias_kmh = ias_kmh, v_t = v_t_mps, lam = lam }
    return heading_row(state, inp, limits, profile, schedule(ias_kmh, profile))
end

-- The drift hold (`k_drift_hold`): the sideways acceleration that takes the
-- sideways ground speed to its goal, bounded to what `drift_bank_max_deg` of
-- bank gives, so a bad ground speed cannot ask a large bank near the
-- ground. 0 with the sideways ground speed missing. `hover_r` (m/s, +
-- right), when given, is the goal: a hover slide or the spot hold.
function M.drift_hold(v_g_r, profile, v_g_f, beta_use, hover_r)
    if not finite(v_g_r) then
        return 0.0
    end
    -- The drift goal is what the sideslip at rest in use gives at the
    -- forward ground speed; 0 with either missing.
    local goal = 0.0
    if finite(hover_r) then
        goal = hover_r
    elseif finite(v_g_f) and finite(beta_use) then
        goal = v_g_f * math.tan(beta_use * RAD)
    end
    local cap = GRAVITY * math.tan(clamp(profile.one_law.drift_bank_max_deg, 0.0, 30.0) * RAD)
    return clamp(-profile.k_drift_hold * (v_g_r - goal), -cap, cap)
end

-- Hover commands (BL-B144). `state.hover_h` is nil, a slide
-- `{ kind = "move", f = m/s, r = m/s }` (along and across the nose, +
-- forward and right) or the spot `{ kind = "spot", x = m, z = m }` (DCS x
-- north, z east; x nil until he has come to rest after "hold").
-- `state.hover_v` is nil or `{ rate = m/s, + up, stop_m = AGL m or nil }`.
-- Both are goal inputs: the speed plan, the drift hold and the height plan
-- fly them with every bound they already have.

-- The spot hold's ground velocity along and across the nose, m/s: toward
-- the spot at `hover_spot_k` per metre past `hover_spot_deadband_m`, at most
-- `hover_spot_vmax_mps`. 0, 0 inside the dead band or with the spot, the
-- position or the heading missing.
function M.spot_velocity(spot, pos_x, pos_z, psi_deg, cfg)
    if type(spot) ~= "table" or not (finite(spot.x) and finite(spot.z) and finite(pos_x)
        and finite(pos_z) and finite(psi_deg))
    then
        return 0.0, 0.0
    end
    local e_n, e_e = pos_x - spot.x, pos_z - spot.z
    local d = math.sqrt(e_n * e_n + e_e * e_e)
    local past = d - cfg.hover_spot_deadband_m
    if not (past > 0.0) then
        return 0.0, 0.0
    end
    local speed = math.min(cfg.hover_spot_k * past, cfg.hover_spot_vmax_mps)
    local v_n, v_e = -e_n / d * speed, -e_e / d * speed
    local c, s = math.cos(psi_deg * RAD), math.sin(psi_deg * RAD)
    return v_n * c + v_e * s, -v_n * s + v_e * c
end

-- The hover's ground-velocity goal for this step, along and across the
-- nose (m/s), or nil, nil with no hover goal. A slide is bounded to
-- `hover_move_max_kmh`. A spot not yet set is set where the ground speed
-- first reads under `hover_rest_mps` ("hold": where he comes to rest, no
-- braking to the word's point), asking 0, 0 until then.
function M.hover_velocity(state, inp, measured, cfg)
    local h = state.hover_h
    if type(h) ~= "table" then
        return nil, nil, h
    end
    if h.kind == "move" then
        local cap = cfg.hover_move_max_kmh / 3.6
        local f = finite(h.f) and clamp(h.f, -cap, cap) or 0.0
        local r = finite(h.r) and clamp(h.r, -cap, cap) or 0.0
        return f, r, h
    end
    local px = valid(measured, "pos_x", "pos_valid")
    local pz = valid(measured, "pos_z", "pos_valid")
    if not finite(h.x) then
        local f, r = inp.v_g_f, inp.v_g_r
        if finite(f) and finite(r) and math.sqrt(f * f + r * r) < cfg.hover_rest_mps
            and px ~= nil and pz ~= nil
        then
            h = { kind = "spot", x = px, z = pz }
        end
        return 0.0, 0.0, h
    end
    local f, r = M.spot_velocity(h, px, pz, inp.psi, cfg)
    return f, r, h
end

-- How far a reference moving at `v` needs to stop on `row`, the same
-- reckoning `advance_reference` brakes by.
function M.reference_stop_distance(v, row, end_share)
    if not (finite(row.a_max) and row.a_max > 0.0 and finite(row.j_max) and row.j_max > 0.0) then
        return 0.0
    end
    local v_max = math.max(row.v_hi, -row.v_lo, 0.0)
    local t_g = math.min(row.a_max, math.sqrt(row.j_max * v_max)) / row.j_max
    if not (t_g > 0.0) then
        t_g = row.a_max / row.j_max
    end
    return stop_distance(math.abs(v), row, t_g, end_share)
end

-- The height reference/goal to use once a move up or down ends without a
-- height goal of its own (hold, the 15 m stop, a speed over the hover
-- boundary, D14-8, park/unpark). `h_agl` is the height
-- actually reached (AGL); `prior_ref` is `alt_goal_ref` as it stood
-- before the move forced "agl" (nil/"agl"/"baro"). Reverts to the
-- player's own barometric reference, at that height, exactly where the
-- 50 m floor on barometric goals (`floor_agl_m`) would not immediately
-- raise it again; AGL otherwise (no prior barometric reference, no
-- ASL-AGL offset, or the height reached under the floor -- an explicit
-- AGL goal, unlike a barometric one, is allowed to stand under it).
function M.hover_v_end_ref(h_agl, prior_ref, floor_agl_m, offset)
    if prior_ref == "baro" and finite(h_agl) and finite(floor_agl_m) and finite(offset)
        and h_agl >= floor_agl_m
    then
        return "baro", h_agl + offset
    end
    return "agl", h_agl
end

-- A move up or down, one step: the height plan itself moves at the rate
-- (bounded to `hover_vmove_max_mps`; its own bounds, clock and the pedal
-- line still hold it back), and the height goal (AGL) is kept where the
-- plan is, so nothing is left to catch up when the move ends.
--
-- A move down with a stop commits once the plan needs what is left to it
-- to stop (`v.committed`): the goal goes to the stop and the ordinary
-- height shaper (not this function any more, `return 0.0` from here on)
-- brakes the rest of the way. Only actual arrival there -- within
-- `hover_down_arrival_tol_m` of it, not only an exact or lesser read, so
-- sloping ground or a shaper that settles just short cannot miss it --
-- ends the move and sets `hover_end` ("floor"); the commit itself only
-- moves the goal to the stop, never ends anything, so the readback lands
-- at the height actually reached, not up to a stopping distance early.
-- A fresh "move down" seeing `state.hover_v.committed` already true
-- (`law_apply_goal`) drops the stop outright rather than being swallowed
-- by one re-armed at the same height every step.
--
-- With no stop (past it, or never had one) the sink still eases out over
-- the same stopping distance as it nears bare ground (no stop, no ground
-- detection -- just a floor under the goal), and the goal itself never
-- reads under 0.
--
-- `ref_agl` is the plan's height over the ground; `limits`/`offset` feed
-- the height reference reversion at the stop (`M.hover_v_end_ref`).
-- Returns the rate the plan moves at this step (m/s), 0 with no move.
function M.hover_vertical(nx, ref_agl, row, end_share, cfg, limits, offset)
    local v = nx.hover_v
    if type(v) ~= "table" or not finite(ref_agl) then
        return 0.0
    end
    local cap = cfg.hover_vmove_max_mps
    local rate = finite(v.rate) and clamp(v.rate, -cap, cap) or 0.0
    if rate < 0.0 and finite(v.stop_m) then
        if v.committed then
            local tol = finite(cfg.hover_down_arrival_tol_m) and cfg.hover_down_arrival_tol_m or 0.0
            if ref_agl <= v.stop_m + tol then
                local ref, m = M.hover_v_end_ref(v.stop_m, nx.hover_prior_alt_ref,
                    limits.floor_agl_m, offset)
                nx.alt_goal_ref, nx.alt_goal_m = ref, m
                nx.hover_prior_alt_ref = nil
                nx.hover_v = nil
                nx.hover_end = "floor"
                return 0.0
            end
            nx.alt_goal_m = v.stop_m
            return 0.0
        end
        if ref_agl >= v.stop_m and ref_agl - v.stop_m <= M.reference_stop_distance(nx.ref_h.v, row, end_share) then
            nx.hover_v = { rate = v.rate, stop_m = v.stop_m, committed = true }
            nx.alt_goal_m = v.stop_m
            return 0.0
        end
    end
    if rate < 0.0 then
        local ease = M.reference_stop_distance(nx.ref_h.v, row, end_share)
        if ease > 0.0 and ref_agl < ease then
            rate = rate * clamp(ref_agl / ease, 0.0, 1.0)
        end
    end
    nx.alt_goal_m = math.max(ref_agl, 0.0)
    return rate
end

-- The sideslip at rest every reader holds, deg: λ x the sideslip at rest,
-- bounded to `beta_max_deg`, so at λ 1 it is the sideslip at rest and at λ 0
-- the nose (0 deg). Without the blend the learnt rest stands at its 80 km/h
-- value below 80 km/h while the drift hold takes the real sideslip toward
-- zero, and two pedal integrators then balanced with the nose 4 deg to 4.5
-- deg off its goal (card 12, 60 and 40 km/h, measured). Non-finite input
-- gives 0 deg.
function M.beta_rest_used(beta_rest, lam, cfg)
    if not (finite(beta_rest) and finite(lam)) then
        return 0.0
    end
    return clamp(lam * beta_rest, -cfg.beta_max_deg, cfg.beta_max_deg)
end

-- ---------------------------------------------------------------------
-- init_at_take
-- ---------------------------------------------------------------------

-- Shared by the take and the trace: control left on pitch and roll, and the
-- smaller, from the present signals and the wanted rates in `omega_star`.
local function control_left_all(inp, omega_star, cfg)
    local gp, gr = M.cyclic_cells(inp.ias_kmh, inp.load, cfg)
    local left_p = M.control_left(inp.s, inp.q_dot, inp.q, omega_star.q, gp, cfg.t_stop_s)
    local left_r = M.control_left(inp.l, inp.p_dot, inp.p, omega_star.p, gr, cfg.t_stop_s)
    local left = nil
    if left_p ~= nil and left_r ~= nil then
        left = math.min(left_p, left_r)
    end
    return left, left_p, left_r
end

-- `command` is the captured position of every control in the law domain;
-- `outputs` on this state gives it back exactly. The goal fields follow
-- today's take rule (`law_init_at_take`): a bank of `takeover_level_bank_
-- deg` or more is held, a seeded heading is taken as heading, the height is
-- the stopping height, the speed is the one flown; a seed overrides each.
-- References start at the measured value, rate and acceleration, and the
-- wanted rates at the measured rates (an inherited rate is not cut).
function M.init_at_take(measured, limits, command, seed, profile)
    seed = seed or {}
    local cfg = profile.one_law
    local inp = read_inputs(measured, cfg)
    local psi = inp.psi or 0.0
    local bank_for_take = inp.phi_bar or 0.0
    local heading_goal = psi
    local bank_hold = nil
    -- At hover (λ 0) a bank is a sideways slide, not a turn: the heading is
    -- held, however much bank.
    if math.abs(bank_for_take) >= limits.takeover_level_bank_deg and inp.lam > 0.0 then
        bank_hold = bank_for_take
    end
    if finite(seed.heading_deg) then
        heading_goal = seed.heading_deg
        bank_hold = nil
    end
    local h = inp.h or 0.0
    local w = inp.w or 0.0
    local alt_goal = h
    if profile.alt_accel_cap_mps2 > 0.0 then
        alt_goal = h + w * math.abs(w) / (2.0 * profile.alt_accel_cap_mps2)
    end
    local alt_ref = "agl"
    if finite(seed.alt_m) then
        alt_goal = seed.alt_m
        if seed.alt_ref == "B" then
            alt_ref = "baro"
        end
    end
    local ias = inp.v_m or 0.0
    local speed_goal = ias
    if finite(seed.speed_kmh) then
        speed_goal = seed.speed_kmh / 3.6
    end
    -- The goal stored is the bounded one (a take at 290 km/h stores 280);
    -- the speed plan below still starts at the speed flown, so the excess
    -- leaves through its S-curve and nothing jumps.
    speed_goal = M.speed_goal_bounded(speed_goal, cfg, limits) or speed_goal
    local h_frame = h
    if alt_ref == "baro" and inp.asl ~= nil then
        h_frame = inp.asl
    end
    -- The steered heading at the take: the sideslip at rest is the function
    -- of speed plus the trim. Taken at rest (`beta_at_rest`) or with no good
    -- speed, the take measures: the trim is the present sideslip (within the
    -- input's own bound) less the function, and the steered heading is the
    -- nose's. Taken with the ball out, the trim is 0: the function alone
    -- says where the aircraft rests (six level takes measured up to 12.1 deg
    -- from where it then rested, the function within 0.6 deg), so the
    -- heading reference starts at the steered heading, the goal stays the
    -- nose's heading, and the heading plan flies the nose back. No control
    -- moves on the take's step either way. With no good speed the function
    -- is 0 until the first good one (`beta_fn_ok`). With the sideslip
    -- missing the trim is 0 and the first good reading joins at the fade
    -- rate.
    local beta_fn = M.beta_rest_fn(inp.ias_kmh, cfg)
    local beta_fn_ok = beta_fn ~= nil
    beta_fn = beta_fn or 0.0
    local beta_trim, beta_off = 0.0, 0.0
    if inp.beta ~= nil then
        local beta = clamp(inp.beta, -cfg.beta_max_deg, cfg.beta_max_deg)
        -- At the take the height plan's rate is the vertical speed and the
        -- lagged collective is the collective (both set below).
        if not beta_fn_ok or M.beta_at_rest(inp, profile, limits, inp.w, inp.c) then
            beta_trim = beta - beta_fn
        end
        -- The sideslip at rest every reader holds.
        beta_off = beta - M.beta_rest_used(beta_fn + beta_trim, inp.lam, cfg)
    end
    local beta_rest = beta_fn + beta_trim
    local state = {
        kind = "one",
        -- Goal fields, today's names (`law_apply_goal`, `law_break_goal`).
        turn_mode = false,
        turn_goal_deg_s = 0.0,
        bank_hold_deg = bank_hold,
        heading_goal_deg = heading_goal,
        rate_override_deg_s = nil,
        alt_goal_m = alt_goal,
        alt_goal_ref = alt_ref,
        speed_goal_mps = speed_goal,
        h_ref = h,
        tf_mode = "follow",
        tf_offset = 0.0,
        measured_v_t_mps = inp.v_t,
        measured_ias_kmh = inp.ias_kmh,
        in_band_heading = false,
        in_band_altitude = false,
        in_band_speed = false,
        floor_binding = false,
        terrain_binding = false,
        pedal_binding = false,
        climb_commanded = false,
        terrain_return = false,
        -- The three references (1.2), at the measured value, rate and
        -- acceleration.
        ref_spd = { x = ias, v = inp.a_f or 0.0, a = 0.0 },
        ref_h = { x = h_frame, v = w, a = 0.0 },
        ref_h_frame = alt_ref,
        ref_hdg = { x = wrap360(psi + inp.lam * beta_off), v = inp.psi_dot or 0.0, a = 0.0 },
        -- The steered heading's sideslip at rest (the function of speed plus
        -- the trim, 1.18 (3)), the offset in use and the time since a good
        -- sideslip reading (1.14 (3); Co-moving Fields).
        beta_rest = beta_rest,
        beta_fn = beta_fn,
        beta_fn_ok = beta_fn_ok,
        beta_trim = beta_trim,
        beta_off = beta_off,
        beta_age = 0.0,
        beta_rejoin = inp.beta == nil,
        -- The ball's last reading and the seconds since it changed: not live
        -- at the take until the reading first changes.
        ball_seen = inp.ball,
        ball_age = cfg.beta_rest_ball_live_s,
        -- The commands, plan domain; `outputs` gives `command` back.
        cmd = {
            s = command.pitch or 0.0,
            l = command.roll or 0.0,
            c = command.collective or 0.0,
            d = -(command.pedals or 0.0),
        },
        -- BL-21 stage 3: the Mi-8 cyclic's move-and-hold state (per axis,
        -- `M.cyclic_hold_step`), seeded at the take's own captured stick
        -- (the same value `cmd.s`/`cmd.l` take, so the first "move" is
        -- the existing fast write-bias pin holding the write there, not
        -- a second one) and measured attitude; `t` already past every
        -- settle time, so the first step may relearn `fin` or move at
        -- once if the goal already differs. A no-op on any profile
        -- without the Mi-8's hold tables (never read there).
        cyc = {
            s = { target_u = command.pitch or 0.0, fin = inp.theta or 0.0, t = 99.0 },
            l = { target_u = command.roll or 0.0, fin = inp.phi_bar or 0.0, t = 99.0 },
        },
        -- The lagged collective of the expectation, at the measured
        -- collective, so nothing is expected at a take.
        x_c = inp.c or command.collective or 0.0,
        exp_hist = {},
        exp_overlay = 0.0,
        yaw_damp = 0.0,
        -- Wanted rates at the measured ones.
        want = {
            theta_dot = valid(measured, "theta_dot_deg_s") or inp.q or 0.0,
            phi_dot = valid(measured, "phi_dot_deg_s") or inp.p or 0.0,
        },
        omega_star = { q = inp.q or 0.0, p = inp.p or 0.0, r = inp.r or 0.0 },
        slack = { f = 1.0, r = 0.0, u = 1.0 },
        hb_yaw_s = 0.0,
        handback_reason = nil,
        miss = {},
        -- The speed-up for control: its clock, s, and the speed goal it last
        -- saw (a new one stops it).
        yaw_out = 0.0,
        yaw_goal_seen = speed_goal,
    }
    if bank_hold ~= nil then
        state.slack.r = 1.0
    end
    local left = control_left_all(inp, state.omega_star, cfg)
    state.pace = 1.0
    if cfg.left_pace > 0.0 and left ~= nil then
        state.pace = clamp(left / cfg.left_pace, cfg.pace_min, 1.0)
    end
    state.left = left
    -- The yaw damping already in the captured pedals, so the first step adds
    -- only its change (the heading plan's rate is the measured one).
    state.yaw_damp = M.yaw_damping(inp, profile, inp.psi_dot)
    -- Likewise the turn's pedal, for the bank at the take with the roll rate
    -- zero, so a take in a bank moves no pedal for it.
    state.turn_ped = M.turn_pedal(inp.phi, inp.v_t, inp.ias_kmh, 0.0, profile)
    -- And the sideslip pedal's position for the sideslip off rest at the
    -- take, so the first step moves no pedal for it.
    state.slip_p = M.slip_pedal(inp.beta, M.beta_rest_used(beta_rest, inp.lam, cfg), cfg)
    state.ped_left = M.pedal_left(M.pedal_stop(measured, profile), command.pedals or 0.0,
        cfg.ped_stop_test)
    return state
end

-- The sideslip pedal as a position, law domain (+ right): `k_slip_pedal_p` x
-- the sideslip off rest, the sideslip bounded to `beta_max_deg` and the
-- offset again to `beta_max_deg`, so it is at most 0.30 of pedal at the
-- shipped 0.015. nil with the sideslip or the sideslip at rest missing.
function M.slip_pedal(beta, beta_rest, cfg)
    local off = M.slip_off(beta, beta_rest, cfg)
    if off == nil then
        return nil
    end
    return cfg.k_slip_pedal_p * off
end

-- The sideslip off rest the pedals close on, deg: the bounded sideslip less
-- the sideslip at rest, bounded to `beta_max_deg`; nil as for `slip_pedal`.
function M.slip_off(beta, beta_rest, cfg)
    if not finite(beta) or not finite(beta_rest) then
        return nil
    end
    local b = clamp(beta, -cfg.beta_max_deg, cfg.beta_max_deg)
    return clamp(b - beta_rest, -cfg.beta_max_deg, cfg.beta_max_deg)
end

-- Damping of yaw nothing explains (`k_yaw_damp`, as a position whose change
-- is the movement), law domain (+ right). The yaw expected is the bank's
-- turn, blended by λ toward the wanted yaw rate `yaw_star` (deg/s); with
-- `yaw_star` missing, the bank's alone.
function M.yaw_damping(inp, profile, yaw_star)
    if inp.psi_dot == nil or inp.phi == nil then
        return 0.0
    end
    local v_t = math.max(inp.v_t or 0.0, profile.yaw_damp_v_floor_mps)
    local expected = turn_rate_at_bank(inp.phi, v_t)
    local lam = inp.lam or 1.0
    if lam < 1.0 and finite(yaw_star) then
        expected = lam * expected + (1.0 - lam) * yaw_star
    end
    local yaw_e = inp.psi_dot - expected
    return clamp(-profile.k_yaw_damp * yaw_e, -profile.yaw_damp_max, profile.yaw_damp_max)
end

-- ---------------------------------------------------------------------
-- update
-- ---------------------------------------------------------------------

-- The steered heading: the nose's heading plus the sideslip, less the
-- sideslip this aircraft rests at, so the bank steers the direction of
-- flight through the air (never the ground track). The sideslip at rest is
-- the function of speed plus the trim; the function holds its last value
-- while the speed is missing. The trim follows only at rest, at λ 1 and
-- with a good speed: the heading reference at rest, the wings level, and
-- the nose at rest too (its own turn rate under the settle rate and the
-- ball within `beta_rest_ball` of its centre; card 1 measured it following
-- the nose's swing after a roll-out); with the pedals on the sideslip, in
-- level flight with the collective still (the plan's rate and the lagged
-- collective are the last step's, read before this step moves them). A
-- missing turn rate or ball is not "at rest". With the pedals on the
-- sideslip and a ball per degree the ball need not be centred: the trim
-- follows the sideslip at which the ball would be centred, `sideslip -
-- (ball - ball_centre) / g`, bounded to `beta_max_deg`, at most
-- `beta_rest_rate_deg_s`, and only while the ball's reading changed within
-- `beta_rest_ball_live_s` (a ball frozen off centre would run the trim
-- away; measured, a live ball never stood still longer than 0.47 s). The
-- pedals hold the sideslip at rest and this moves the rest toward a fact
-- about the aircraft, so the two do not fight. A missing or non-finite
-- sideslip keeps the last offset for `beta_hold_s`, then fades it to zero
-- (the nose's heading) at `beta_fade_deg_s`; a good reading joins again at
-- that rate. Writes `nx`; nil without a heading.
local function step_steered(nx, inp, dt, limits, profile)
    local cfg = profile.one_law
    if inp.psi == nil then
        nx.dbg_beta_use = M.beta_rest_used(nx.beta_rest, inp.lam, cfg)
        return nil
    end
    local fn = M.beta_rest_fn(inp.ias_kmh, cfg)
    if fn ~= nil then
        if not nx.beta_fn_ok then
            -- The first good speed after a take without one: the trim takes
            -- the function's arrival, so the sum does not step.
            nx.beta_trim = nx.beta_trim - (fn - nx.beta_fn)
            nx.beta_fn_ok = true
        end
        nx.beta_fn = fn
    end
    local beta = nil
    if inp.beta ~= nil then
        beta = clamp(inp.beta, -cfg.beta_max_deg, cfg.beta_max_deg)
    end
    -- Seconds since the ball's reading last changed; a missing ball is not
    -- live, and neither is the first reading after it.
    if inp.ball ~= nil then
        if nx.ball_seen ~= nil and inp.ball ~= nx.ball_seen then
            nx.ball_age = 0.0
        else
            nx.ball_age = math.min(nx.ball_age + dt, BALL_AGE_CAP_S)
        end
        nx.ball_seen = inp.ball
    else
        nx.ball_seen, nx.ball_age = nil, cfg.beta_rest_ball_live_s
    end
    nx.dbg_ball_deg = nil
    local settled = math.abs(nx.ref_hdg.v) < profile.turn_settle_deg_s
    if finite(cfg.ball_per_deg_k) and cfg.ball_per_deg_k > 0.0 then
        local g_ball = M.ball_per_deg(inp.ias_kmh, cfg)
        local live = cfg.beta_rest_ball_live_s <= 0.0 or nx.ball_age < cfg.beta_rest_ball_live_s
        if g_ball ~= nil and beta ~= nil and fn ~= nil and live and settled and inp.lam >= 1.0
            and M.beta_at_rest(inp, profile, limits, nx.ref_h.v, nx.x_c, true)
        then
            local ball_deg = (inp.ball - profile.ball_centre) / g_ball
            local centred = clamp(beta - ball_deg, -cfg.beta_max_deg, cfg.beta_max_deg)
            local k = math.min(1.0, dt / cfg.beta_rest_tau_s)
            local step = cfg.beta_rest_rate_deg_s * dt
            local want = (centred - nx.beta_fn - nx.beta_trim) * k
            nx.beta_trim = nx.beta_trim + clamp(want, -step, step)
            nx.dbg_ball_deg = ball_deg
        end
    elseif beta ~= nil and fn ~= nil and settled and inp.lam >= 1.0
        and M.beta_at_rest(inp, profile, limits, nx.ref_h.v, nx.x_c)
    then
        local k = math.min(1.0, dt / cfg.beta_rest_tau_s)
        nx.beta_trim = nx.beta_trim + (beta - nx.beta_fn - nx.beta_trim) * k
    end
    nx.beta_rest = nx.beta_fn + nx.beta_trim
    nx.dbg_beta_use = M.beta_rest_used(nx.beta_rest, inp.lam, cfg)
    local fade = cfg.beta_fade_deg_s * dt
    if beta ~= nil then
        local target = beta - nx.dbg_beta_use
        if nx.beta_rejoin then
            nx.beta_off = approach(nx.beta_off, target, fade)
            nx.beta_rejoin = nx.beta_off ~= target
        else
            nx.beta_off = target
        end
        nx.beta_age = 0.0
    else
        nx.beta_age = nx.beta_age + dt
        if nx.beta_age > cfg.beta_hold_s then
            nx.beta_off = approach(nx.beta_off, 0.0, fade)
        end
        nx.beta_rejoin = true
    end
    -- Near hover the offset weighs λ: at rest the steered heading is the
    -- nose's.
    if inp.lam < 1.0 then
        return wrap360(inp.psi + inp.lam * nx.beta_off)
    end
    return wrap360(inp.psi + nx.beta_off)
end

-- The ground ahead for the step: what the references and the floor's need
-- read. `g.ok` that there is a ground line: the
-- sea-level height, the radar height and the ground speed all finite and
-- the speed at or over `terrain_min_speed_mps` (otherwise the plan flies the
-- AGL frame against the radar height). A grid that is absent, stale or has
-- a non-finite point leaves only the ground under him (`g0`): plain
-- radar-altitude following. "Ahead" is along the direction of flight: the
-- grid, laid along the nose, is turned by the measured sideslip (the nose
-- itself when the sideslip is missing). Writes the trace fields; stores
-- nothing the next step reads.
local function step_ground(nx, inp, measured, limits, profile)
    local cfg = profile.one_law
    local g = { ok = false }
    nx.dbg_ground, nx.dbg_gline, nx.dbg_grate, nx.dbg_v_allow = nil, nil, nil, nil
    nx.dbg_need_now, nx.dbg_need_ahead, nx.dbg_gpts = nil, nil, nil
    local v = valid(measured, "v_g")
    if inp.asl == nil or inp.h == nil or v == nil or v < profile.terrain_min_speed_mps then
        return g
    end
    g.g0, g.v = inp.asl - inp.h, v
    local alpha = 0.0
    if inp.beta ~= nil then
        alpha = clamp(inp.beta, -cfg.beta_max_deg, cfg.beta_max_deg)
    end
    local track, all = M.track_points(measured.terrain, alpha, profile.terrain_follow_half_width_m)
    g.track, g.all = track or {}, all or {}
    local v_rise = cfg.ground_rise_share * profile.routine_climb_rate_mps
    local lead = profile.terrain_lead_s
    g.ahead_s = cfg.ground_rate_ahead_s
    g.e0 = M.ground_line(g.track, g.g0, v, 0.0, v_rise, lead)
    g.e1 = M.ground_line(g.track, g.g0, v, g.ahead_s, v_rise, lead)
    g.e_near = M.ground_line(g.track, g.g0, v, math.min(g.ahead_s, 1.0), v_rise, lead)
    -- The barometric goal's bound: the same line over the whole grid, with
    -- the plan's full climb.
    g.e_floor = M.ground_line(g.all, g.g0, v, 0.0, profile.routine_climb_rate_mps, lead)
    -- Each point's time is taken `ground_need_lag_s` early for the
    -- collective's pace, more by the engine factor; with the engine RPM
    -- missing, by its largest (the raise is then refused by the RPM line).
    g.lag = cfg.ground_need_lag_s * (M.engine_factor(inp.eng, cfg) or cfg.f_max)
    g.f_eff = floor_in_force(nx, limits, profile.one_law)
    g.ok = g.e0 ~= nil and g.e1 ~= nil and g.e_near ~= nil and g.e_floor ~= nil
        and finite(g.ahead_s) and g.ahead_s > 0.0 and finite(g.lag)
    nx.dbg_ground, nx.dbg_gline, nx.dbg_gpts = g.g0, g.e0, #g.all
    return g
end

-- The references (1.2) and goals for the step: speed, height (in the goal's
-- frame, re-expressed when the frame changes), heading. Each waits by
-- slowing its own clock on its own value: speed, height, and the steered
-- heading. With the ground ahead (`g`): the speed goal flown is bounded by
-- the speed the ground allows, never under `best_climb_kmh`; an AGL goal is
-- flown in sea-level height toward the ground line plus the set height, and
-- the height plan does not wait while its own rate points away from its
-- goal. The plan's climb bound is the climb the ground needs and slowing for
-- ground has its own pace (`nx.ground_slowing`, which the slack table reads
-- in the same step). A goal under `best_climb_kmh` is lifted toward it while
-- the ground asks more than the routine climb at the commanded speed, and
-- the climb bound opens with speed. Writes `nx`; returns the speed goal flown and the
-- three `wait` factors.
local function step_references(nx, inp, dt, limits, profile, g)
    local cfg = profile.one_law
    local g_s = schedule(inp.ias_kmh, profile)
    local pace = nx.pace
    local k_end = cfg.gen_end_share
    local wait_from = cfg.lead_wait_from
    local wait = { spd = 1.0, h = 1.0, hdg = 1.0 }
    -- Speed: the bound (`speed_goal_bounded`) holds the goal wherever it came
    -- from, every step (a goal applied later, a limit changed in flight).
    -- With no goal (non-finite) the speed plan's present value is flown, so
    -- no change is asked.
    local speed_goal = M.speed_goal_bounded(nx.speed_goal_mps, cfg, limits) or nx.ref_spd.x
    -- A hover goal is the speed along the nose, signed ("move back").
    local hover = finite(nx.dbg_hover_f)
    if hover then
        speed_goal = nx.dbg_hover_f
    end
    local commanded = speed_goal
    local perf = g.ok
    nx.ground_slowing = false
    nx.dbg_slow_pace, nx.dbg_perf_v, nx.dbg_climb_top, nx.dbg_perf_h = nil, nil, nil, nil
    nx.dbg_lift_w, nx.dbg_lift, nx.dbg_open = nil, nil, nil
    if g.ok then
        -- The speed the ground allows: the floor's line over every point,
        -- and for an AGL goal the set height's line over the track, the
        -- lower of the two. The set height's line never asks for more height
        -- over the ground ahead than he has over the ground under him: under
        -- the set height it reads only the ground's own rise, so a goal above
        -- him is not ground (card 9: "altitude 900" from 300 m over the sea
        -- must not slow him to 100 km/h).
        local allowed = M.speed_allowed(g.all, inp.asl, g.v,
            g.f_eff * (1.0 - profile.floor_relief_deadband_frac), g.lag, profile)
        if nx.alt_goal_ref ~= "baro" and finite(nx.alt_goal_m) then
            local set = M.speed_allowed(g.track, inp.asl, g.v,
                math.min(nx.alt_goal_m * (1.0 - profile.terrain_follow_deadband_frac), inp.h),
                g.lag, profile)
            if type(set) == "number" and (type(allowed) ~= "number" or set < allowed) then
                allowed = set
            end
        end
        if type(allowed) == "number" then
            nx.dbg_v_allow = allowed
        end
        speed_goal = M.speed_for_ground(speed_goal, allowed, cfg.best_climb_kmh / 3.6)
        -- Never lifted out of a hover goal: he does not leave the spot to
        -- climb (BL-B144, user 2026-11-29).
        if not hover then
            -- The climb the ground needs at the commanded speed (never the
            -- speed flown, so the lift cannot feed itself), over the track
            -- from the ground under him for an AGL goal and over every point
            -- from the floor line; its excess over the routine climb lifts a
            -- goal under `best_climb_kmh` toward it.
            local ask = nil
            local ias = inp.ias
            if ias ~= nil and ias > 0.0 and finite(g.v) and g.v > 0.0 then
                local v_goal = g.v * math.min(1.0, commanded / ias)
                local _, w_floor = M.ground_climb(g.all,
                    inp.asl - g.f_eff * (1.0 - profile.floor_relief_deadband_frac), v_goal, profile)
                local w_track = 0.0
                if nx.alt_goal_ref ~= "baro" and finite(nx.alt_goal_m) then
                    local _, w = M.ground_climb(g.track, g.g0, v_goal, profile)
                    w_track = w
                end
                if w_floor ~= nil and w_track ~= nil then
                    ask = math.max(w_track, w_floor)
                end
            end
            local lift = 0.0
            if ask ~= nil then
                local lifted
                lifted, lift = M.speed_lift(commanded, ask, cfg.best_climb_kmh / 3.6, cfg.lift_span_mps,
                    profile.routine_climb_rate_mps)
                speed_goal = math.max(speed_goal, lifted)
            end
            nx.dbg_lift_w, nx.dbg_lift = ask, lift
        end
    end
    nx.speed_goal_flown_mps = speed_goal
    local s_row = speed_row(profile, g_s, inp.lam, nx.pedal_binding == true)
    if perf then
        -- Slowing for ground has its own pace, while the ground holds the
        -- speed goal flown under the commanded one and under the speed
        -- flown; speeding up keeps the routine pace.
        nx.dbg_perf_v = 0.0
        nx.dbg_slow_pace = cfg.speed_accel_cap_mps2
        if speed_goal < commanded and inp.ias ~= nil and speed_goal < inp.ias then
            nx.ground_slowing = true
            nx.dbg_perf_v = inp.ias - speed_goal
            nx.dbg_slow_pace = M.slow_pace(inp.ias, speed_goal, cfg)
            s_row = copy(s_row)
            s_row.v_lo = -nx.dbg_slow_pace * g_s
        end
    end
    local prev_spd = nx.ref_spd.x
    local e_spd = speed_goal - nx.ref_spd.x
    wait.spd = M.wait_factor(ahead_of(nx.ref_spd.x, inp.v_m, nx.ref_spd.v, e_spd, false),
        cfg.lead_speed_mps, wait_from)
    -- Nor while its own rate points away from its goal. Card 12: stopped
    -- going down after "speed 25", the plan kept that sign under
    -- "speed 100" and never ran again.
    if nx.ref_spd.v * e_spd < 0.0 then
        wait.spd = 1.0
    end
    nx.ref_spd = M.advance_reference(nx.ref_spd, e_spd, 0.0, s_row, dt, pace * wait.spd, k_end)
    nx.d_v_ref_kmh = (nx.ref_spd.x - prev_spd) * 3.6

    -- Height, in the frame wanted: the goal's, except that an AGL goal with a
    -- ground line is flown in sea-level height, compared against the frame
    -- wanted and never against `alt_goal_ref`.
    local offset = nil
    if inp.asl ~= nil and inp.h ~= nil then
        offset = inp.asl - inp.h
    end
    local ground_goal = g.ok and nx.alt_goal_ref ~= "baro" and finite(nx.alt_goal_m)
    local frame_want = ground_goal and "baro" or nx.alt_goal_ref
    if nx.ref_h_frame ~= frame_want and offset ~= nil then
        local ref = copy(nx.ref_h)
        ref.x = frame_want == "baro" and ref.x + offset or ref.x - offset
        nx.ref_h = ref
        nx.ref_h_frame = frame_want
    end
    local h_meas = inp.h
    if nx.ref_h_frame == "baro" then
        h_meas = inp.asl
    end
    local row = height_row(inp, limits, profile, g_s)
    -- A move up or down moves the height plan itself, at its own rate.
    local ref_agl = nx.ref_h.x
    if nx.ref_h_frame == "baro" then
        ref_agl = offset ~= nil and nx.ref_h.x - offset or nil
    end
    local hover_rate = M.hover_vertical(nx, ref_agl, row, k_end, cfg, limits, offset)
    local goal_h = nx.alt_goal_m
    if nx.ref_h_frame ~= nx.alt_goal_ref then
        goal_h = nx.ref_h.x
    end
    -- The plan's own goal and its rate, in the plan's frame; the commanded
    -- goal and height (`height_goal_frame`, `height_meas`) stay what the
    -- held-height slack and `in_band_altitude` read.
    local plan_goal, goal_rate = goal_h, 0.0
    nx.height_goal_frame = goal_h
    nx.height_meas = h_meas
    if ground_goal then
        if perf then
            -- The climb the plan may ask is the climb the ground needs, here
            -- and in the bound on the line's rate; the sink side keeps its
            -- own.
            local climb, w_g = M.ground_climb(g.track, g.g0, g.v, profile)
            -- The performance end opens with speed.
            local open = M.climb_open(inp.ias_kmh, cfg)
            local routine = profile.routine_climb_rate_mps
            climb = routine + (climb - routine) * open
            nx.dbg_open = open
            row = copy(row)
            row.v_hi = climb
            nx.dbg_climb_top, nx.dbg_perf_h = climb, w_g
        end
        -- Hold over a frozen ground height while the line stays within 10 %
        -- of the set height; follow the line otherwise.
        local band = profile.terrain_follow_deadband_frac * nx.alt_goal_m
        local mode, datum = M.ground_mode(nx.tf_mode, nx.ground_ref_asl, g.e0, band,
            nx.floor_binding or nx.terrain_binding)
        if mode == "follow" then
            datum = g.e0
            -- The line's own rate, read `ground_rate_ahead_s` ahead; a fall
            -- no further than 1 s ahead, so he does not start down before a
            -- crest.
            local rate = (g.e1 - g.e0) / g.ahead_s
            if rate < 0.0 then
                rate = math.min((g.e_near - g.e0) / math.min(g.ahead_s, 1.0), 0.0)
            end
            goal_rate = clamp(rate, row.v_lo, row.v_hi)
        end
        plan_goal = datum + nx.alt_goal_m
        if mode == "follow" and M.ground_release(plan_goal - nx.ref_h.x, nx.ref_h.v, goal_rate,
            g.e1 - g.e0, band, profile)
        then
            -- The ground height freezes where the line stands, so the goal
            -- does not move at the change.
            mode = "hold"
        end
        nx.tf_mode, nx.ground_ref_asl = mode, mode == "hold" and datum or nil
        nx.height_goal_frame = nx.alt_goal_m
        nx.height_meas = inp.h
    else
        nx.tf_mode, nx.ground_ref_asl = "follow", nil
        if g.ok and nx.alt_goal_ref == "baro" and nx.ref_h_frame == "baro" and finite(goal_h) then
            -- V2: a barometric goal is bounded below by the line over the
            -- whole grid plus the floor.
            plan_goal = math.max(goal_h, g.e_floor + limits.floor_agl_m)
        end
    end
    nx.plan_goal_h, nx.plan_meas_h = plan_goal, h_meas
    nx.dbg_grate = ground_goal and goal_rate or nil
    goal_rate = goal_rate + hover_rate
    if goal_rate ~= 0.0 then
        -- The plan's own rate plus the ground's stay inside the row both ways.
        row = copy(row)
        row.v_hi = math.max(row.v_hi - math.max(goal_rate, 0.0), 0.0)
        row.v_lo = math.min(row.v_lo - math.min(goal_rate, 0.0), 0.0)
    end
    local e_h = (plan_goal or nx.ref_h.x) - nx.ref_h.x
    -- On the height in the plan's own frame: a clock on the climb rate could
    -- stop for good, the plan's rate never closing on an aircraft flying to
    -- a plan that no longer moves.
    nx.dbg_gap_h = ahead_of(nx.ref_h.x, h_meas, nx.ref_h.v, e_h, false)
    wait.h = M.wait_factor(nx.dbg_gap_h, cfg.lead_height_m, wait_from)
    -- Nor may it wait while its own rate points away from its goal: a plan
    -- stopped while sinking, under an aircraft the floor's need holds up,
    -- would keep that sign and never run again.
    if nx.ref_h.v * e_h < 0.0 then
        wait.h = 1.0
    end
    nx.ref_h = M.advance_reference(nx.ref_h, e_h, goal_rate, row, dt, pace * wait.h, k_end)
    nx.h_ref = nx.ref_h.x
    if nx.ref_h_frame == "baro" and offset ~= nil then
        nx.h_ref = nx.ref_h.x - offset
    end

    -- Heading: a heading goal, a turn (a rate with no end value), or a held
    -- bank (the rate that bank gives at this speed). A held bank ends at λ 0
    -- on the heading reached.
    if nx.bank_hold_deg ~= nil and inp.lam <= 0.0 then
        nx.bank_hold_deg = nil
        nx.heading_goal_deg = nx.ref_hdg.x
    end
    local e, goal_rate = 0.0, 0.0
    if nx.bank_hold_deg ~= nil then
        goal_rate = turn_rate_at_bank(nx.bank_hold_deg, inp.v_t)
    elseif nx.turn_mode then
        goal_rate = nx.turn_goal_deg_s or 0.0
    elseif finite(nx.heading_goal_deg) then
        e = wrap180(nx.heading_goal_deg - nx.ref_hdg.x)
    end
    wait.hdg = M.wait_factor(ahead_of(nx.ref_hdg.x, inp.psi_s, nx.ref_hdg.v, e + goal_rate, true),
        cfg.lead_heading_deg, wait_from)
    if nx.ref_hdg.v * (e + goal_rate) < 0.0 then
        wait.hdg = 1.0
    end
    local ref = M.advance_reference(nx.ref_hdg, e, goal_rate, heading_row(nx, inp, limits, profile, g_s), dt,
        pace * wait.hdg, k_end)
    ref.x = wrap360(ref.x)
    nx.ref_hdg = ref
    nx.dbg_wait, nx.dbg_wait_spd, nx.dbg_wait_h = wait.hdg, wait.spd, wait.h
    if nx.turn_mode and math.abs(nx.turn_goal_deg_s or 0.0) < 1e-6
        and math.abs(ref.v) < profile.turn_settle_deg_s
    then
        nx.turn_mode = false
        nx.heading_goal_deg = ref.x
    end
    return speed_goal, wait
end

-- How far behind an accelerating speed plan the aircraft is expected to be,
-- m/s: the plan's asked acceleration x `speed_trail_s`, the time the nose
-- takes to answer. The speed correction reads the plan that much behind, so
-- an expected lag is not chased ("If the aircraft lags behind the S-curve,
-- do not overcorrect"); the plan's own acceleration is still asked in full.
-- Zero in a hold and at the goal, where the plan's acceleration is zero;
-- zero when it is not finite.
function M.speed_trail(a_plan, cfg)
    local trail_s = cfg.speed_trail_s
    if not (finite(a_plan) and finite(trail_s)) then
        return 0.0
    end
    return trail_s * a_plan
end

-- Wanted acceleration (1.3), the floor as an input and, with the ground
-- ahead, the floor line ahead, the collective's lines (1.8) and sharing
-- (1.4). Writes `nx`; returns the wanted accelerations and the wanted
-- heading rate, which is closed on the steered heading. Each reference's
-- own rate of change is asked only as fast as its clock runs (`wait`).
local function step_wanted(nx, inp, dt, speed_goal, wait, limits, profile, g)
    local cfg = profile.one_law
    local v = inp.v_m or 0.0
    local a_plan = nx.ref_spd.v * wait.spd
    nx.dbg_spd_trail = M.speed_trail(a_plan, cfg)
    local a_f = a_plan + profile.k_speed_error * (nx.ref_spd.x - nx.dbg_spd_trail - v)
    local a_u = nx.ref_h.a * wait.h
    if inp.w ~= nil then
        a_u = a_u + profile.k_vs_error * (nx.ref_h.v - inp.w)
    end
    if finite(nx.plan_meas_h) then
        a_u = a_u + profile.k_alt_error * (nx.ref_h.x - nx.plan_meas_h)
    end
    a_u = clamp(a_u, -profile.a_u_d_down_max_g * GRAVITY, profile.a_u_d_up_max_g * GRAVITY)
    local psi_dot_star = nx.ref_hdg.v * wait.hdg
    if inp.psi_s ~= nil then
        psi_dot_star = psi_dot_star + profile.k_heading_track * wrap180(nx.ref_hdg.x - inp.psi_s)
    end
    -- The wanted yaw rate: what the pedals fly near hover.
    nx.dbg_yaw_star = psi_dot_star
    local a_r = (inp.v_t or inp.ias or 0.0) * psi_dot_star * RAD
    nx.dbg_drift = nil
    if inp.lam < 1.0 then
        -- The turn's sideways acceleration blended by λ toward the drift
        -- hold.
        nx.dbg_drift = M.drift_hold(inp.v_g_r, profile, inp.v_g_f, nx.dbg_beta_use, nx.dbg_hover_r)
        a_r = inp.lam * a_r + (1.0 - inp.lam) * nx.dbg_drift
    end

    -- The floor in force, traced (`ol_floor_f`).
    nx.dbg_floor_f = floor_in_force(nx, limits, cfg)
    local a_need = M.floor_need(inp.h, inp.w, floor_line(nx, limits, profile), profile)
    local need_now, need_ahead = a_need, 0.0
    if g.ok then
        -- The need from the floor line ahead beside the need from the
        -- present sink; the larger, at most the protective cap, enters where
        -- the floor's need always has. Routine and protective never share a
        -- formula: this reads the whole grid and his real height only.
        nx.dbg_need_now = a_need
        need_ahead = M.need_ahead(g.all, inp.asl, inp.w, g.v,
            g.f_eff * (1.0 - profile.floor_relief_deadband_frac), g.lag, profile) or 0.0
        nx.dbg_need_ahead = need_ahead
        a_need = math.min(profile.protective_accel_cap_mps2, math.max(a_need, need_ahead))
    end
    local a_lo = M.floor_bound(a_need, profile)
    local a_need_binds = a_lo > a_u
    nx.terrain_binding = a_need_binds and need_ahead > need_now
    nx.floor_binding = a_need_binds and not nx.terrain_binding
    nx.dbg_a_need = a_need
    if a_need_binds then
        a_u = a_lo
    end

    -- The pedal line. It may bring the collective down only inside the
    -- height's band and only while the sink is under its bound by speed
    -- (the height plan's own). A break reads the same sink-room function.
    local sink_max = -height_row(inp, limits, profile, 1.0).v_lo
    local room = M.sink_room(sink_max, inp.w, inp.a_u, inp.ias_kmh, cfg)
    local hold = M.band_hold(nx.height_meas, nx.height_goal_frame, limits)
    local line_ped = M.line_ped(nx.ped_left, inp.ias_kmh, hold, room, cfg, profile,
        nx.floor_binding or nx.terrain_binding)
    nx.dbg_line_ped = line_ped
    -- Height to spare in a break, read only while the break marker is set
    -- and the floor's need does not bind (the slack table's own row does the
    -- rest). The goal is the break's own height goal above ground; nil (so
    -- `M.break_spare` reads it as missing) when the height goal is not AGL
    -- (a barometric goal spoken mid-break).
    local spare = 0.0
    if nx.rate_override_deg_s ~= nil and not a_need_binds then
        local goal = (nx.alt_goal_ref == "agl") and nx.alt_goal_m or nil
        spare = M.break_spare(inp.h, inp.w, goal, room, cfg, limits)
    end
    nx.dbg_spare = spare
    local up, down, reason, lines, top = M.collective_rates(nx.left, inp, limits, profile, line_ped)
    nx.up_rate, nx.down_rate, nx.lim_reason = up, down, reason
    nx.dbg_lines = lines
    local n_av = nil
    local n_hat = M.load_for_cells(inp.load, cfg)
    local g_lift = M.lift_cell(inp.phi, inp.theta, cfg)
    if n_hat ~= nil and g_lift ~= nil and inp.c ~= nil then
        n_av = n_hat + g_lift * (M.collective_ceiling(inp.c, up, cfg, top) - inp.c) / GRAVITY
    end
    local targets = slack_targets(nx, inp, a_need_binds, speed_goal, profile, a_f, spare)
    nx.dbg_a_f_want = a_f
    local slack = {}
    for _, k in ipairs({ "f", "r", "u" }) do
        slack[k] = approach(nx.slack[k], targets[k], cfg.slack_rate_per_s * dt)
    end
    nx.slack = slack
    local f2, r2, u2, k, n_star = M.share_lift(a_f, a_r, a_u, n_av, slack)
    nx.dbg_share_k, nx.dbg_n_star, nx.dbg_n_av = k, n_star, n_av
    if a_need_binds and u2 < a_lo then
        u2 = a_lo
    end
    -- What the sharing left of the turn, for the bank's lead.
    nx.turn_share = 1.0
    if math.abs(a_r) > 1e-9 then
        psi_dot_star = psi_dot_star * r2 / a_r
        nx.turn_share = clamp(r2 / a_r, 0.0, 1.0)
    end
    nx.dbg_psi_dot_star = psi_dot_star
    nx.dbg_a_f, nx.dbg_a_r, nx.dbg_a_u = f2, r2, u2
    return f2, r2, u2, psi_dot_star
end

-- The pedals' movement for the step before the collective's share is known
-- (plan domain, + left): the expected pedal with the speed reference, the
-- turn's pedal, toward zero sideslip off rest or, with the sideslip missing
-- or its gains both 0, toward a centred ball; against yaw
-- the bank does not explain. The turn's pedal and the sideslip pedal's
-- position are stored and move toward their values at no more than the
-- pedals' own pace, so a value changed in flight is taken off by movement,
-- never as a step; with the sideslip missing the sideslip pedal holds.
-- Under 80 km/h all of that weighs λ, and the rest is the hover yaw loop,
-- `k_yaw_rate_i` /s per deg/s of the wanted yaw rate less the yaw rate;
-- with the yaw rate missing it moves nothing and the pedal axis is missing
-- for the step (the output hold).
local function step_pedal_pre(nx, inp, dt, profile, phi_dot_star)
    local cfg = profile.one_law
    local dd = M.expected_pedal(nil, nx.d_v_ref_kmh, inp.ias_kmh, cfg)
    local turn_ped = M.turn_pedal(inp.phi, inp.v_t, inp.ias_kmh, phi_dot_star, profile)
    nx.dbg_turn_dd = 0.0
    if turn_ped ~= nil then
        local held = nx.turn_ped or turn_ped
        local moved = approach(held, turn_ped, cfg.pedal_rate_max * dt)
        nx.dbg_turn_dd = moved - held
        dd = dd - nx.dbg_turn_dd
        nx.turn_ped = moved
    end
    local use_ball = true
    nx.dbg_slip_dd, nx.dbg_ball_dd = 0.0, 0.0
    local off = M.slip_off(inp.beta, nx.dbg_beta_use, cfg)
    if off ~= nil then
        local slip_p = cfg.k_slip_pedal_p * off
        local held = nx.slip_p or slip_p
        local moved = approach(held, slip_p, cfg.pedal_rate_max * dt)
        nx.dbg_slip_dd = -dt * cfg.k_slip_pedal * off - (moved - held)
        dd = dd + nx.dbg_slip_dd
        nx.slip_p = moved
        use_ball = cfg.k_slip_pedal == 0.0 and cfg.k_slip_pedal_p == 0.0
    end
    if use_ball and inp.ball ~= nil then
        local weight = 1.0
        if inp.load ~= nil and profile.ball_load_full_g > profile.ball_load_zero_g then
            weight = clamp((inp.load - profile.ball_load_zero_g)
                / (profile.ball_load_full_g - profile.ball_load_zero_g), 0.0, 1.0)
        end
        nx.dbg_ball_dd = -dt * cfg.k_ball_pedal * weight * (inp.ball - profile.ball_centre)
        dd = dd + nx.dbg_ball_dd
    end
    local yaw_star = nx.dbg_yaw_star
    if inp.lam < 1.0 then
        local hover = 0.0
        if inp.psi_dot ~= nil and finite(yaw_star) then
            hover = -dt * profile.k_yaw_rate_i * (yaw_star - inp.psi_dot)
        else
            nx.miss.d = true
        end
        dd = inp.lam * dd + (1.0 - inp.lam) * hover
    end
    local damp = M.yaw_damping(inp, profile, yaw_star)
    dd = dd - (damp - nx.yaw_damp)
    nx.yaw_damp = damp
    return dd
end

-- The expected stick with the lagged collective, kept on top of the cockpit
-- reading until the cockpit can show it (`exp_hist`, the stick's written-to-
-- cockpit lag plus its lag steps and half the box).
local function step_expectation(nx, inp, dt, profile)
    local cfg = profile.one_law
    local ds = 0.0
    if inp.c ~= nil then
        local x_c = nx.x_c + (inp.c - nx.x_c) * math.min(1.0, dt / cfg.tau_c_s)
        local f = M.state_factor(inp.aoa, inp.c, x_c, inp.ias, inp.ias_kmh, cfg)
        ds = M.expected_stick(x_c - nx.x_c, f, inp.ias_kmh, dt, cfg)
        nx.x_c = x_c
        nx.dbg_f = f
    end
    local show_s = cfg.stick_cockpit_lag_s
        + (cfg.lag_steps.pitch + 0.5 * (cfg.filter_n - 1)) * dt
    local hist = { { dt = dt, v = ds } }
    local age, total = dt, ds
    for _, item in ipairs(nx.exp_hist) do
        if age + item.dt > show_s + 1e-9 then
            break
        end
        hist[#hist + 1] = item
        age = age + item.dt
        total = total + item.v
    end
    nx.exp_hist = hist
    nx.exp_overlay = total
    nx.dbg_exp_s = ds
end

-- The in-band flags, today's definitions (the status line and the written-
-- step aid read them), and the break's end ("settling clears it").
local function step_bands(nx, inp, limits, profile)
    if inp.psi ~= nil and finite(nx.heading_goal_deg) then
        nx.in_band_heading = not nx.turn_mode and nx.bank_hold_deg == nil
            and math.abs(wrap180(inp.psi - nx.heading_goal_deg)) <= limits.heading_band_deg
    end
    local goal = nx.height_goal_frame
    if finite(goal) and finite(nx.height_meas) then
        local band = math.max(limits.alt_band_frac * math.abs(goal), limits.alt_band_min_m)
        nx.in_band_altitude = math.abs(nx.height_meas - goal) <= band
    end
    -- Speed: against the bounded stored goal, the commanded goal, not the
    -- goal flown for ground; with no goal the flag keeps its value.
    local speed_goal = M.speed_goal_bounded(nx.speed_goal_mps, profile.one_law, limits)
    if inp.v_m ~= nil and speed_goal ~= nil then
        local band = math.max(limits.speed_band_frac * speed_goal, profile.speed_band_min_mps)
        nx.in_band_speed = math.abs(inp.v_m - speed_goal) <= band
    end
    -- The speed-up for control ends at its speed, in band.
    if nx.pedal_binding and nx.in_band_speed then
        nx.pedal_binding = false
    end
    if nx.in_band_heading and nx.rate_override_deg_s ~= nil then
        nx.rate_override_deg_s = nil
    end
    if nx.climb_commanded and nx.in_band_altitude then
        nx.climb_commanded = false
    end
end

-- The speed-up for control: under `pedal_recovery_speed_kmh` of IAS, with
-- the stored speed goal under it and right pedal left at or under
-- `pedal_ceiling_margin`, one of: (a) the nose more than
-- `yaw_out_heading_deg` left of the heading plan and still going away from
-- it; (b) the height under its band and sinking; (c) the floor asking for
-- lift (its need binding, not only positive: `floor_need` is above 0 on any
-- sink); (d) the sink past its bound by speed (the height plan's own; the
-- sink now, not the one the collective is heading for, so the pedal line's
-- own lowering, stopped at the bound, does not set it off). One clock runs
-- while any clause holds, and fires at `yaw_out_s` with only (a) holding, at
-- `yaw_out_fast_s` with (b), (c) or (d) (a "no raise" that costs height is
-- answered at once, less a flicker; non-finite reads `yaw_out_s`). Then the
-- stored speed goal becomes `pedal_recovery_speed_kmh`, once, and
-- `pedal_binding` is set (the status line, and the speed plan's
-- `yaw_up_accel_mps2`); the heading and height goals are not touched. A
-- missing reading makes its own clause false; a missing pedal left (no stop
-- known at all) is no pedal content.
local function step_yaw_out(nx, inp, dt, limits, profile)
    local cfg = profile.one_law
    local recover = profile.pedal_recovery_speed_kmh
    local on = inp.ias_kmh ~= nil and inp.ias_kmh < recover and finite(nx.speed_goal_mps)
        and nx.speed_goal_mps * 3.6 < recover and nx.ped_left ~= nil
        and nx.ped_left <= profile.pedal_ceiling_margin
    local fast, nose_on = false, false
    if on then
        if inp.psi ~= nil and inp.psi_dot ~= nil then
            nose_on = wrap180(inp.psi - nx.ref_hdg.x) < -cfg.yaw_out_heading_deg
                and inp.psi_dot - nx.ref_hdg.v < 0.0
        end
        local low = false
        if finite(nx.height_meas) and finite(nx.height_goal_frame) and inp.w ~= nil then
            low = M.band_hold(nx.height_meas, nx.height_goal_frame, limits) <= 0.0 and inp.w < 0.0
        end
        local floor = nx.floor_binding or nx.terrain_binding
        local sink = false
        if finite(inp.w) then
            sink = -inp.w > -height_row(inp, limits, profile, 1.0).v_lo
        end
        fast = low or floor or sink
        on = nose_on or fast
    end
    if not on then
        nx.yaw_out = 0.0
        return
    end
    -- The smallest threshold among the clauses that hold.
    local after = cfg.yaw_out_s
    if fast and finite(cfg.yaw_out_fast_s) then
        after = nose_on and math.min(after, cfg.yaw_out_fast_s) or cfg.yaw_out_fast_s
    end
    nx.yaw_out = (nx.yaw_out or 0.0) + dt
    if nx.yaw_out >= after - 1e-9 then
        -- Straight ahead, out of any hover goal (D14-8).
        if nx.hover_h ~= nil or nx.hover_v ~= nil then
            if nx.hover_v ~= nil then
                -- The same reference reversion every other end of a move
                -- up/down gets.
                local off = nil
                if finite(inp.asl) and finite(inp.h) then
                    off = inp.asl - inp.h
                end
                local ref, m = M.hover_v_end_ref(nx.alt_goal_m, nx.hover_prior_alt_ref,
                    limits.floor_agl_m, off)
                nx.alt_goal_ref, nx.alt_goal_m = ref, m
                nx.hover_prior_alt_ref = nil
            end
            nx.hover_h, nx.hover_v, nx.hover_end = nil, nil, "pedal"
        end
        nx.speed_goal_mps = recover / 3.6
        nx.yaw_goal_seen = nx.speed_goal_mps
        nx.pedal_binding = true
        nx.speed_up_now = true
        nx.yaw_out = 0.0
    end
end

-- Two separate readings of the right pedal, for two separate jobs; neither
-- ends a move.
--
-- `ped_margin_blocked`: the pedal itself is already pinned at or under
-- `pedal_ceiling_margin`, for a moment (`yaw_out_fast_s`, D14-8's own "not a
-- flicker" debounce) while he is not climbing. A pedal-limited climb holds
-- the pedal at that same margin while it still climbs, so a climb past
-- `pedal_block_climb_mps`, or a move up not yet found stuck (its first
-- seconds), never reads blocked. `param.pedal_margin_blocked()` reads this
-- for the rule's own synchronous refusal before a "move up" is even sent.
--
-- `ped_notice_n`: a move up already running genuinely cannot climb --
-- `lim_reason == "ped"` (the pedal line is binding the collective's own
-- rate) *and* the vertical speed itself is at or under
-- `pedal_block_climb_mps`, not merely a reduced climb (`up_rate` alone
-- cannot tell the two apart: the pedal line binds it to 0 the moment any
-- pedal-limited climb reaches its own steady rate, climbing or not) --
-- continuously for `pedal_block_s` (clear of both the climb's own spool-up,
-- a second or so near 0 while it takes hold, and a flicker). The first time
-- that holds for the move now running, this counts up once (edge-counted
-- the same way `hover_end_n` is, so body-layer sees it once) and the move's
-- own table is marked `notified` so it is never said twice for the same
-- "move up" -- said once, the move itself keeps running, and climbs again
-- by itself if the pedal frees up.
local function step_hover_ped_limit(nx, inp, dt, limits, profile)
    local cfg = profile.one_law
    local climbing_up = type(nx.hover_v) == "table" and finite(nx.hover_v.rate) and nx.hover_v.rate > 0.0
    local no_climb = finite(inp.w) and inp.w <= cfg.pedal_block_climb_mps

    local margin = no_climb and nx.ped_left ~= nil and nx.ped_left <= profile.pedal_ceiling_margin
        and not (climbing_up and nx.hover_v.notified ~= true)
    nx.ped_margin_s = margin and ((nx.ped_margin_s or 0.0) + dt) or 0.0
    nx.ped_margin_blocked = nx.ped_margin_s >= cfg.yaw_out_fast_s

    local stuck = climbing_up and no_climb and nx.lim_reason == "ped"
    nx.ped_block_s = stuck and ((nx.ped_block_s or 0.0) + dt) or 0.0
    if climbing_up and nx.ped_block_s >= cfg.pedal_block_s and nx.hover_v.notified ~= true then
        nx.hover_v = { rate = nx.hover_v.rate, stop_m = nx.hover_v.stop_m, notified = true }
        nx.ped_notice_n = (nx.ped_notice_n or 0) + 1
    end
end

function M.update(state, dt, measured, limits, profile)
    local nx = copy(state)
    if not finite(dt) or dt <= 0.0 then
        return nx
    end
    local cfg = profile.one_law
    local dt_eff = math.min(dt, cfg.step_dt_max_s)
    local inp = read_inputs(measured, cfg)
    nx.miss = {}
    nx.speed_up_now = nil

    -- The hand-back first: nothing else is asked in the step it fires.
    local reason, count = M.handback_check(state.hb_yaw_s or 0.0, dt, inp, cfg)
    nx.hb_yaw_s = count
    if reason ~= nil then
        nx.handback_reason = reason
        return nx
    end
    if inp.ias == nil then
        nx.miss = { s = true, l = true, c = true, d = true }
        return nx
    end
    nx.measured_v_t_mps = inp.v_t
    nx.measured_ias_kmh = inp.ias_kmh
    nx.dbg_lam, nx.dbg_vm = inp.lam, inp.v_m
    -- A new speed goal (the player's) stops the speed-up for control and its
    -- clock (1.25 (4)).
    if nx.speed_goal_mps ~= nx.yaw_goal_seen then
        nx.yaw_out, nx.pedal_binding = 0.0, false
        nx.yaw_goal_seen = nx.speed_goal_mps
    end
    -- Right pedal left, against the pedal the law last wrote (the domain the
    -- learnt stop is in).
    nx.ped_left = M.pedal_left(M.pedal_stop(measured, profile), -state.cmd.d, cfg.ped_stop_test)

    -- Control left from the wanted rates of the last step; then the pace.
    local left, left_p, left_r = control_left_all(inp, nx.omega_star, cfg)
    nx.left, nx.left_p, nx.left_r = left, left_p, left_r
    nx.pace = M.pace_step(nx.pace, left, dt_eff, cfg)

    inp.psi_s = step_steered(nx, inp, dt_eff, limits, profile)
    nx.dbg_psi_s = inp.psi_s
    nx.dbg_hover_f, nx.dbg_hover_r, nx.hover_h = M.hover_velocity(nx, inp, measured, cfg)
    local g = step_ground(nx, inp, measured, limits, profile)
    local speed_goal, wait = step_references(nx, inp, dt_eff, limits, profile, g)
    local a_f, a_r, a_u, psi_dot_star = step_wanted(nx, inp, dt_eff, speed_goal, wait, limits, profile, g)
    step_hover_ped_limit(nx, inp, dt_eff, limits, profile)
    step_yaw_out(nx, inp, dt, limits, profile)
    local n_hat = M.load_for_cells(inp.load, cfg)
    local theta_star, phi_star = M.direction(a_f, a_r, inp, n_hat or 1.0, bank_limit_deg(nx, limits, profile), cfg)
    local phi_lead = M.bank_lead(nx.ref_hdg.a, wait.hdg, nx.turn_share, inp.phi, inp.v_t, cfg)
    nx.dbg_phi_lead = phi_lead
    local turning = M.wanted_turning(nx.want, theta_star, phi_star, psi_dot_star, inp, dt_eff, cfg, phi_lead)
    nx.want = { theta_dot = turning.theta_dot, phi_dot = turning.phi_dot }
    nx.omega_star = { q = turning.q, p = turning.p, r = turning.r }
    nx.dbg_theta_star, nx.dbg_phi_star = theta_star, phi_star
    nx.dbg_q_dot_star, nx.dbg_p_dot_star = turning.q_dot, turning.p_dot

    local dd_pre = step_pedal_pre(nx, inp, dt_eff, profile, turning.phi_dot)
    step_expectation(nx, inp, dt_eff, profile)

    -- The solve (1.7, 1.8): which rows and controls have their signals.
    local gp, gr = M.cyclic_cells(inp.ias_kmh, inp.load, cfg)
    local g_lift = M.lift_cell(inp.phi, inp.theta, cfg)
    local prev = nx.cmd
    local controls, rows = {}, {}
    local base, lo, hi = {}, {}, {}
    local step_s = cfg.stick_rate_max * dt_eff

    -- BL-21 stage 3: the Mi-8 cyclic flies move-and-hold instead of the
    -- continuous solve for `s`/`l` -- gated on the profile carrying both
    -- hold tables (absent on the Mi-24P), the debug-API switch `cyclic_
    -- hold` (1 default for the Mi-8, 0 falls back to this same continuous
    -- law, for comparison in one flight) and the measured speed range
    -- (`inp.lam` at 1: below it is hover/drift hold, "no SAU data
    -- there" -- the continuous law flies unchanged). `s`/`l` lose only
    -- their freedom as CONTROLS (`lo`/`hi` pinned to the one-step-ahead
    -- ramped position, point 1 below); their ROWS stay exactly the free
    -- solve's, so `M.solve`'s existing fixed-control pass folds the now-
    -- known stick move into the lift row's own correction (collective
    -- solved alone) with no new numerical code -- and, since a pinned
    -- control's own row never decides its own delta, the collective
    -- feedforward in `base.s` (`nx.exp_overlay`) and the pedal cross-term
    -- in the roll row (`roll_from_pedal_left * dd_pre`) both already
    -- have zero effect on the pinned result, needing no special case.
    -- `cyc_prev` tracks the true stick/attitude EVERY step, hold active
    -- or not (below, after `new_cmd`), so a switch in flight never jumps
    -- the stick: the hold mechanism always starts from where the
    -- continuous law just was.
    local cyc_prev = nx.cyc or {
        s = { target_u = prev.s, fin = inp.theta or 0.0, t = 0.0 },
        l = { target_u = prev.l, fin = inp.phi_bar or 0.0, t = 0.0 },
    }
    -- Below the measured speed range (`inp.lam` under 1, today or where
    -- the speed goal itself is heading) move-and-hold does not engage at
    -- all, not only once hover is reached: the hold tables and `cyc_k_
    -- spd`'s own lead are fit on sustained forward flight, never a
    -- transition through it toward a hover/slow-flight goal, and a
    -- large one-shot move aimed at that transition's own large, fast-
    -- changing "want" has nothing in the measured range to answer for
    -- it (found on the bench: a 100 -> 0 km/h deceleration this way
    -- pitched up into a hand-back).
    local goal_in_range = not finite(speed_goal) or speed_goal * 3.6 >= profile.lambda_forward_kmh
    local use_hold = cfg.cyclic_hold_table_p ~= nil and cfg.cyclic_hold_table_r ~= nil
        and (cfg.cyclic_hold or 0.0) >= 0.5 and (inp.lam == nil or inp.lam >= 1.0) and goal_in_range
    local theta_want, phi_want = nil, nil
    local ramped_s, ramped_l, new_cyc_s, new_cyc_l = nil, nil, nil, nil
    if use_hold then
        theta_want, phi_want = M.cyclic_goal(nx, inp, speed_goal, dt_eff, bank_limit_deg(nx, limits, profile), cfg)
        ramped_s, new_cyc_s = M.cyclic_hold_step(cyc_prev.s, theta_want, inp.theta, inp.q, prev.s,
            cfg.cyclic_hold_table_p, inp.ias_kmh, dt_eff, step_s, cfg, cfg.band_p, cfg.still_p, cfg.settle_p)
        ramped_l, new_cyc_l = M.cyclic_hold_step(cyc_prev.l, phi_want, inp.phi_bar, inp.p, prev.l,
            cfg.cyclic_hold_table_r, inp.ias_kmh, dt_eff, step_s, cfg, cfg.band_r, cfg.still_r, cfg.settle_r)
    end
    nx.dbg_theta_want, nx.dbg_phi_want = theta_want, phi_want

    if gp ~= nil and inp.s ~= nil and inp.q_dot ~= nil and turning.q_dot ~= nil
        and (not use_hold or ramped_s ~= nil)
    then
        controls[#controls + 1] = "s"
        -- Review (BL-21 stage 3, point c): under the hold, the base the
        -- lift row's own `delta.s` is measured from is the law's own
        -- held command (`prev.s`, `nx.cmd` from last step), not `inp.s`
        -- -- the measured stick argument, which lags a real move (the
        -- bench's own ~0.1 s) and would hand the lift row a wrong
        -- `delta.s` for exactly as long as the argument is still
        -- catching up. The continuous law (not `use_hold`) is
        -- unaffected -- it never pins `s`, so `inp.s` there is still
        -- the right starting point for its own free solve.
        base.s = (use_hold and prev.s or inp.s) + nx.exp_overlay
        if use_hold then
            lo.s, hi.s = ramped_s, ramped_s
        else
            lo.s, hi.s = math.max(-1.0, prev.s - step_s), math.min(1.0, prev.s + step_s)
        end
        rows[#rows + 1] = {
            g = { s = gp, l = cfg.pitch_from_roll_stick, c = 0.0 },
            e = cfg.w_pitch * (turning.q_dot - inp.q_dot),
            w = 1.0 / math.max(left_p or 1.0, cfg.left_weight_floor),
        }
    else
        nx.miss.s = true
    end
    if gr ~= nil and inp.l ~= nil and inp.p_dot ~= nil and turning.p_dot ~= nil
        and (not use_hold or ramped_l ~= nil)
    then
        controls[#controls + 1] = "l"
        base.l = use_hold and prev.l or inp.l
        if use_hold then
            lo.l, hi.l = ramped_l, ramped_l
        else
            lo.l, hi.l = math.max(-1.0, prev.l - step_s), math.min(1.0, prev.l + step_s)
        end
        rows[#rows + 1] = {
            g = { s = cfg.roll_from_stick, l = gr, c = 0.0 },
            e = cfg.w_roll * (turning.p_dot - inp.p_dot) - cfg.roll_from_pedal_left * dd_pre,
            w = 1.0 / math.max(left_r or 1.0, cfg.left_weight_floor),
        }
    else
        nx.miss.l = true
    end
    nx.dbg_lift_ahead = M.lift_ahead(inp.ias_kmh, cfg)
    if g_lift ~= nil and inp.c ~= nil and inp.a_u ~= nil and nx.lim_reason ~= "rpm_missing" then
        controls[#controls + 1] = "c"
        base.c = inp.c
        -- No fixed collective floor: the travel stop and the pace; the
        -- descent is bounded by its goal.
        lo.c = math.max(-1.0, prev.c - nx.down_rate * dt_eff)
        hi.c = math.min(1.0, prev.c + nx.up_rate * dt_eff)
        if hi.c < lo.c then
            hi.c = lo.c
        end
        -- The lift row comes after the turning rows (rank 1 of "Sane values,
        -- always"): a tiny weight, so it is met only with what they leave.
        -- It asks for the lift the vertical speed is about to take as well.
        rows[#rows + 1] = {
            g = { s = cfg.lift_from_stick_per_kmh * inp.ias_kmh, l = 0.0, c = g_lift },
            e = cfg.w_lift * (a_u * (1.0 + nx.dbg_lift_ahead) - inp.a_u),
            w = 1e-4,
        }
    else
        nx.miss.c = true
    end
    local cmd = M.solve(rows, controls, base, lo, hi)
    local new_cmd = {
        s = cmd.s or prev.s,
        l = cmd.l or prev.l,
        c = cmd.c or prev.c,
        d = prev.d,
    }
    -- Pedals: the movements above, and right with a raise by `rho_d`.
    local d_c = new_cmd.c - prev.c
    local dd = dd_pre + M.expected_pedal(d_c, nil, inp.ias_kmh, cfg)
    -- The learnt reachable pedal stops (law domain, + right), from the
    -- output stage; the profile's seeds until it has learnt one.
    local pos_stop = M.pedal_stop(measured, profile) or 1.0
    local neg_stop = valid(measured, "pedal_ceiling_negative") or profile.pedal_ceiling_seed_negative or -1.0
    local step_d = cfg.pedal_rate_max * dt_eff
    local d_lo = math.max(math.min(prev.d, -pos_stop), prev.d - step_d)
    local d_hi = math.min(math.max(prev.d, -neg_stop), prev.d + step_d)
    new_cmd.d = clamp(prev.d + dd, d_lo, d_hi)
    nx.cmd = new_cmd
    nx.dbg_dd = dd

    -- Resync the cyclic-hold state to the stick/attitude just written,
    -- whether or not the hold decided this step's move: this is what
    -- lets `cyclic_hold` flip on mid-flight with no jump (the next hold
    -- step starts from `target_u`/`fin` that already equal the true
    -- stick and attitude, not a stale take-time value).
    nx.cyc = {
        s = new_cyc_s or { target_u = new_cmd.s, fin = inp.theta or cyc_prev.s.fin, t = 0.0 },
        l = new_cyc_l or { target_u = new_cmd.l, fin = inp.phi_bar or cyc_prev.l.fin, t = 0.0 },
    }

    step_bands(nx, inp, limits, profile)
    return nx
end

-- The four controls in the law domain. A control whose signals were missing
-- in the last step is NaN: the output stage keeps its last write and the
-- existing output hold hands back if it lasts.
function M.outputs(state, measured, profile)
    local c = state.cmd
    local miss = state.miss or {}
    return {
        pitch = miss.s and NAN or c.s,
        roll = miss.l and NAN or c.l,
        collective = miss.c and NAN or c.c,
        pedals = miss.d and NAN or -c.d,
    }
end

-- Trace fields, appended to the flight trace line while this law flies:
-- control left (smallest, pitch, roll), pace, the line that bounds the
-- collective and its rate, the three lines, the engine factor, lift needed
-- and available, the share taken, the slack values, the floor's need, the
-- wanted attitude, the wanted body rates (1.8: "written to the trace, so
-- every later replay has it"), the wanted angular accelerations, the
-- expected stick and its state factor, the pedal movement, the yaw-rate
-- count, the hand-back reason; and the references: heading value (deg) and
-- rate (deg/s), the steered heading (deg), the heading clock's `wait`, the
-- sideslip at rest (deg), the speed reference (m/s), the height reference's
-- value (m, in its frame) and rate (m/s), and the speed and height clocks'
-- `wait`; the turn's pedal (law domain, + right) and the bank's lead
-- (deg/s); how far the height plan is in front of the aircraft (m) and the
-- lift row's factor less 1; the expected lag taken off the speed correction
-- (m/s); the sideslip at rest's trim (deg; `ol_beta_rest` is the sum); the
-- ground ahead: the ground under him (m, sea level), the ground line now,
-- the frozen ground height of hold, the line's rate the plan follows (m/s),
-- the mode (`hold`/`follow`), the floor's need from the present sink and
-- from the floor line ahead (m/s^2), the speed the ground allows (m/s; nil:
-- no bound) and the number of grid points ahead; ground that asks for the
-- performance end: the climb the ground needs and the plan's climb bound
-- (m/s), how far the speed flown is above the speed goal flown while
-- slowing for ground and the speed plan's slowing bound (m/s, m/s^2), each
-- nil with no ground line, and the sideslip pedal's
-- position (law domain, + right; nil on the ball); the ball's offset in
-- degrees while the ball-per-degree learner reads it (nil otherwise); the
-- climb the ground asks at the commanded speed (m/s) and the lift (0 to 1),
-- nil with no ground line, and how far the climb's performance end is
-- open (0 to 1), nil with no ground climb; the speed goal flown (m/s), nil before the first step; λ,
-- `v_m` (m/s), right pedal left, the pedal line (/s; nil when there is
-- none), the wanted yaw rate (deg/s), the speed-up's clock (s) and the
-- drift hold's ask (m/s^2; nil at λ 1); the sideslip at rest every reader
-- holds (deg); height to spare in a break, 0 to 1 (`ol_spare`), and the
-- floor in force, m (`ol_floor_f`). BL-21 stage 3, the Mi-8 cyclic (nil on
-- any aircraft/step not using it): `M.cyclic_goal`'s own wanted nose and
-- bank (deg, `ol_cyc_theta_w`/`ol_cyc_phi_w`), and per axis the believed
-- (settled) attitude, the target stick and the time since the last move
-- was decided (s, `ol_cyc_fin_*`/`ol_cyc_u_*`/`ol_cyc_t_*`, `p` pitch `r`
-- roll).
function M.trace_fields(state)
    local function n(v)
        return finite(v) and string.format("%.4f", v) or "nil"
    end
    local lines = state.dbg_lines or {}
    local slack = state.slack or {}
    local om = state.omega_star or {}
    local r_hdg = state.ref_hdg or {}
    local r_spd = state.ref_spd or {}
    local r_h = state.ref_h or {}
    local cyc = state.cyc or {}
    return string.format(
        "ol_left=%s ol_left_p=%s ol_left_r=%s ol_pace=%s ol_lim=%s ol_up=%s "
        .. "ol_line_left=%s ol_line_rpm=%s ol_line_stall=%s "
        .. "ol_n_star=%s ol_n_av=%s ol_share=%s ol_slack_f=%s ol_slack_r=%s ol_slack_u=%s "
        .. "ol_a_need=%s ol_a_f=%s ol_a_r=%s ol_a_u=%s ol_theta_s=%s ol_phi_s=%s "
        .. "ol_q_s=%s ol_p_s=%s ol_r_s=%s ol_qd_s=%s ol_pd_s=%s "
        .. "ol_exp_s=%s ol_exp_ov=%s ol_f=%s ol_dd=%s ol_xc=%s ol_hb_yaw=%s ol_hb=%s "
        .. "ol_ref_hdg=%s ol_ref_hdg_v=%s ol_psi_s=%s ol_wait=%s ol_beta_rest=%s "
        .. "ol_ref_spd=%s ol_ref_h=%s ol_ref_h_v=%s ol_wait_spd=%s ol_wait_h=%s "
        .. "ol_turn_ped=%s ol_phi_lead=%s ol_gap_h=%s ol_lift_ahead=%s ol_spd_trail=%s "
        .. "ol_beta_trim=%s ol_ground=%s ol_gline=%s ol_gdatum=%s ol_grate=%s ol_tf=%s "
        .. "ol_need_now=%s ol_need_ahead=%s ol_v_allow=%s ol_gpts=%s "
        .. "ol_perf_h=%s ol_climb_top=%s ol_perf_v=%s ol_slow_pace=%s ol_slip_p=%s ol_ball_deg=%s "
        .. "ol_lift_w=%s ol_lift=%s ol_open=%s ol_goal_spd=%s "
        .. "ol_lam=%s ol_vm=%s ol_ped_left=%s ol_line_ped=%s ol_yaw_star=%s ol_yaw_out=%s ol_drift=%s "
        .. "ol_beta_use=%s ol_spare=%s ol_floor_f=%s ol_hover_f=%s ol_hover_r=%s ol_hover_v=%s "
        .. "ol_cyc_theta_w=%s ol_cyc_phi_w=%s ol_cyc_fin_p=%s ol_cyc_fin_r=%s "
        .. "ol_cyc_u_p=%s ol_cyc_u_r=%s ol_cyc_t_p=%s ol_cyc_t_r=%s",
        n(state.left), n(state.left_p), n(state.left_r), n(state.pace),
        tostring(state.lim_reason), n(state.up_rate),
        n(lines.left), n(lines.rpm), n(lines.stall),
        n(state.dbg_n_star), n(state.dbg_n_av), n(state.dbg_share_k),
        n(slack.f), n(slack.r), n(slack.u),
        n(state.dbg_a_need), n(state.dbg_a_f), n(state.dbg_a_r), n(state.dbg_a_u),
        n(state.dbg_theta_star), n(state.dbg_phi_star),
        n(om.q), n(om.p), n(om.r), n(state.dbg_q_dot_star), n(state.dbg_p_dot_star),
        n(state.dbg_exp_s), n(state.exp_overlay), n(state.dbg_f), n(state.dbg_dd), n(state.x_c),
        n(state.hb_yaw_s), tostring(state.handback_reason),
        n(r_hdg.x), n(r_hdg.v), n(state.dbg_psi_s), n(state.dbg_wait), n(state.beta_rest),
        n(r_spd.x), n(r_h.x), n(r_h.v), n(state.dbg_wait_spd), n(state.dbg_wait_h),
        n(state.turn_ped), n(state.dbg_phi_lead), n(state.dbg_gap_h), n(state.dbg_lift_ahead),
        n(state.dbg_spd_trail), n(state.beta_trim),
        n(state.dbg_ground), n(state.dbg_gline), n(state.ground_ref_asl), n(state.dbg_grate),
        tostring(state.tf_mode), n(state.dbg_need_now), n(state.dbg_need_ahead), n(state.dbg_v_allow),
        state.dbg_gpts ~= nil and tostring(state.dbg_gpts) or "nil",
        n(state.dbg_perf_h), n(state.dbg_climb_top), n(state.dbg_perf_v), n(state.dbg_slow_pace),
        n(state.slip_p), n(state.dbg_ball_deg),
        n(state.dbg_lift_w), n(state.dbg_lift), n(state.dbg_open), n(state.speed_goal_flown_mps),
        n(state.dbg_lam), n(state.dbg_vm), n(state.ped_left), n(state.dbg_line_ped),
        n(state.dbg_yaw_star), n(state.yaw_out), n(state.dbg_drift),
        n(state.dbg_beta_use), n(state.dbg_spare), n(state.dbg_floor_f),
        n(state.dbg_hover_f), n(state.dbg_hover_r),
        n(type(state.hover_v) == "table" and state.hover_v.rate or nil),
        n(state.dbg_theta_want), n(state.dbg_phi_want),
        n(cyc.s and cyc.s.fin), n(cyc.l and cyc.l.fin),
        n(cyc.s and cyc.s.target_u), n(cyc.l and cyc.l.target_u),
        n(cyc.s and cyc.s.t), n(cyc.l and cyc.l.t))
end

return M
