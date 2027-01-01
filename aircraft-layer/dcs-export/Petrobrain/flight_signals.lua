--[[
Petrobrain / flight_signals -- the signals the shared estimator gains for
the one law (`plans/flight-law-one-law/plan.md`, sections 1.1 and 5).
Video game add-on context: the simulated Mi-24P in DCS World; nothing
here controls real hardware.

Called by `flight_control.lua`'s `est_sample` on every estimator step
(`law_hz`, every mode), on a state table that lives in `fc_est.sig` and
is dropped by `est_reset` (a model-time gap, a stop, a reset), so every
signal starts again from "missing". The one law reads them; they are also
in the flight trace.

Every value here is either a finite number or `nil` ("missing for this
step"). A non-finite input is stored as missing where it enters, so a box
or a difference that would span it is missing too -- never a plausible
default (1.1, "the non-finite rule"; root `CLAUDE.md`, "Sane values,
always").

Signals (`sig.*` after `M.sample`), `cfg` being `flight_profile.ACTIVE.
one_law` and `n` its `filter_n`:
- `q_dot`, `p_dot`, `r_dot`: body pitch, roll and yaw acceleration, deg/s^2
  -- the body rates' change over `n` steps.
- `a_u_lift`: the lift row's acceleration, m/s^2 -- the vertical velocity's
  change over `n` steps.
- `ctl.pitch|roll|collective|pedals`: the control positions in the command
  domain, mean of `n` steps, taken `cfg.lag_steps[axis]` steps back.
- `load`: body-up acceleration in g, mean of `cfg.load_box_n` steps.
- `aoa`: angle of attack as `LoGetAngleOfAttack` gives it, mean of `n`.
- `rpm`, `eng`: rotor RPM % and the lower engine's RPM %, mean of `n`;
  missing whenever the read is invalid, so the read's stand-in value is
  never used.
- `rpm_rate`: the boxed rotor RPM's change over `cfg.rpm_rate_window_s`,
  % per second, bounded to +-`cfg.rpm_rate_bound_pct_s`; missing with less
  than the window of unbroken samples.
- `torque`: engine torque %, mean of `n`; `tq_lit`: the torque limit lamp,
  held lit for `cfg.tq_lamp_hold_s` after the last step it was seen lit, so
  its blinking reads as one steady warning. Only with a torque line
  (`cfg.k_tq`).
--]]

local M = {}

-- The torque lamp reads 0 (dark) to 1 (lit).
local TQ_LAMP_LIT = 0.5

-- Steps kept per signal. Larger than the longest look-back in the
-- profile's ranges: the RPM rate's 0.6 s top at 30 Hz needs 19 boxed
-- samples; a lag of 4 with a box of 6 needs 10.
local HIST_CAPACITY = 32

local function finite(v)
    return type(v) == "number" and v == v and v ~= math.huge and v ~= -math.huge
end

local function hist_new()
    return { t = {}, v = {}, head = 0, count = 0 }
end

-- Missing is stored as `false`, so the array has no holes.
local function hist_push(h, t, v)
    h.head = (h.head % HIST_CAPACITY) + 1
    h.t[h.head] = t
    if finite(v) then
        h.v[h.head] = v
    else
        h.v[h.head] = false
    end
    if h.count < HIST_CAPACITY then
        h.count = h.count + 1
    end
end

-- The sample `back` steps before the newest (0 is the newest): its time,
-- and its value or nil.
local function hist_at(h, back)
    if back < 0 or back >= h.count then
        return nil, nil
    end
    local idx = ((h.head - 1 - back) % HIST_CAPACITY) + 1
    local v = h.v[idx]
    if v == false then
        return h.t[idx], nil
    end
    return h.t[idx], v
end

-- Mean of the `n` samples ending `back` steps before the newest; nil if
-- any of them is missing or there are not enough.
local function hist_box(h, n, back)
    if not finite(n) or n < 1 or not finite(back) or back < 0 then
        return nil
    end
    local sum = 0.0
    for k = back, back + n - 1 do
        local _, v = hist_at(h, k)
        if v == nil then
            return nil
        end
        sum = sum + v
    end
    return sum / n
end

-- Change per second over the `n` steps before the newest; nil if any
-- sample in the span is missing or the span has no time.
local function hist_diff(h, n)
    if not finite(n) or n < 1 then
        return nil
    end
    local t0, v0 = hist_at(h, 0)
    local tn, vn = hist_at(h, n)
    if v0 == nil or vn == nil then
        return nil
    end
    for k = 1, n - 1 do
        local _, v = hist_at(h, k)
        if v == nil then
            return nil
        end
    end
    local span = t0 - tn
    if not (span > 0.0) then
        return nil
    end
    return (v0 - vn) / span
end

-- Change per second from the newest sample back to the newest one at
-- least `window_s` older; nil if no sample is that old or one in between
-- is missing. Bounded to +-`bound`.
local function hist_rate_over(h, window_s, bound)
    if not finite(window_s) or window_s <= 0.0 or not finite(bound) or bound < 0.0 then
        return nil
    end
    local t0, v0 = hist_at(h, 0)
    if v0 == nil then
        return nil
    end
    for back = 1, h.count - 1 do
        local tb, vb = hist_at(h, back)
        if vb == nil then
            return nil
        end
        local span = t0 - tb
        if span >= window_s then
            local rate = (v0 - vb) / span
            if rate > bound then
                return bound
            elseif rate < -bound then
                return -bound
            end
            return rate
        end
    end
    return nil
end

local CONTROL_AXES = { "pitch", "roll", "collective", "pedals" }

function M.new()
    local sig = {
        hist = {
            q = hist_new(), p = hist_new(), r = hist_new(),
            vu = hist_new(), load = hist_new(), aoa = hist_new(),
            rpm = hist_new(), rpm_box = hist_new(), eng = hist_new(),
            torque = hist_new(),
            ctl = {},
        },
        ctl = {},
    }
    for _, axis in ipairs(CONTROL_AXES) do
        sig.hist.ctl[axis] = hist_new()
    end
    return sig
end

-- One estimator step. `raw` is `read_estimator_raw`'s table: body rates
-- `p_deg_s`/`q_deg_s`/`r_deg_s` (with `ang_ok`), `vec_u`, `ctl_<axis>`,
-- `accel_units_y`, `aoa`, `rotor_rpm_pct`/`rotor_rpm_valid`,
-- `engine_rpm_pct`/`engine_rpm_valid`, and with a torque gauge
-- `torque_pct`/`torque_lamp`. With no `cfg` (a profile without
-- the `one_law` block) nothing is computed and every signal is missing.
function M.sample(sig, t, raw, cfg)
    local h = sig.hist
    local ang_ok = raw.ang_ok == true
    hist_push(h.q, t, ang_ok and raw.q_deg_s or nil)
    hist_push(h.p, t, ang_ok and raw.p_deg_s or nil)
    hist_push(h.r, t, ang_ok and raw.r_deg_s or nil)
    hist_push(h.vu, t, raw.vec_u)
    hist_push(h.load, t, raw.accel_units_y)
    hist_push(h.aoa, t, raw.aoa)
    hist_push(h.rpm, t, raw.rotor_rpm_valid == true and raw.rotor_rpm_pct or nil)
    hist_push(h.eng, t, raw.engine_rpm_valid == true and raw.engine_rpm_pct or nil)
    for _, axis in ipairs(CONTROL_AXES) do
        hist_push(h.ctl[axis], t, raw["ctl_" .. axis])
    end

    if type(cfg) ~= "table" then
        sig.q_dot, sig.p_dot, sig.r_dot, sig.a_u_lift = nil, nil, nil, nil
        sig.load, sig.aoa, sig.rpm, sig.eng, sig.rpm_rate = nil, nil, nil, nil, nil
        sig.torque, sig.tq_lit = nil, nil
        sig.ctl = {}
        return
    end
    local n = cfg.filter_n
    sig.q_dot = hist_diff(h.q, n)
    sig.p_dot = hist_diff(h.p, n)
    sig.r_dot = hist_diff(h.r, n)
    sig.a_u_lift = hist_diff(h.vu, n)
    sig.load = hist_box(h.load, cfg.load_box_n, 0)
    sig.aoa = hist_box(h.aoa, n, 0)
    sig.eng = hist_box(h.eng, n, 0)
    sig.rpm = hist_box(h.rpm, n, 0)
    hist_push(h.rpm_box, t, sig.rpm)
    sig.rpm_rate = hist_rate_over(h.rpm_box, cfg.rpm_rate_window_s, cfg.rpm_rate_bound_pct_s)
    if finite(cfg.k_tq) then
        hist_push(h.torque, t, raw.torque_pct)
        sig.torque = hist_box(h.torque, n, 0)
        if finite(raw.torque_lamp) and raw.torque_lamp > TQ_LAMP_LIT then
            sig.tq_lit_t = t
        end
        sig.tq_lit = sig.tq_lit_t ~= nil and finite(cfg.tq_lamp_hold_s)
            and t - sig.tq_lit_t <= cfg.tq_lamp_hold_s
    end
    local lags = type(cfg.lag_steps) == "table" and cfg.lag_steps or {}
    local ctl = {}
    for _, axis in ipairs(CONTROL_AXES) do
        ctl[axis] = hist_box(h.ctl[axis], n, lags[axis])
    end
    sig.ctl = ctl
end

-- Exported for the real-Lua test suite (`tests/test_flight_signals_lua.py`).
M.HIST_CAPACITY = HIST_CAPACITY
M.hist_new = hist_new
M.hist_push = hist_push
M.hist_at = hist_at
M.hist_box = hist_box
M.hist_diff = hist_diff
M.hist_rate_over = hist_rate_over

return M
