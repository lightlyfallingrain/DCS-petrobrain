--[[
Petrobrain / flight_control -- mode 1 (unparked, raw axes): Petrovich
holds the cyclic/collective/pedal axes from where the pilot left them,
overpowering the player's physical stick with a per-frame write
(`LoSetCommand` 2001/2002/2003/2087), the same mechanism the 9K113 sight
override uses (`sight.lua`'s `SERVO_WOBBLE`). One of the `dofile`-loaded
module chunks `Export.lua` (the loader) composes, own 200-local budget.

The law itself is `flight_law_one.lua`, reached through the
`flight_law_one` global; this file is its frame: take, hand-back, park,
lease, goals, the measured state and estimator, the terrain relay and the
output stage. The goal lives in `flight_desired`'s own `desired` table,
applied here by comparing its per-part stamps against what this module
last applied (`apply_desired_changes_to_law`, `law_apply_goal`, pure over
an explicit state table). Output is the law's command through the
per-frame write stage (rate-limit, saturate, the always-on wobble,
`LoSetCommand`); a take's first frame writes the captured controls back
exactly (the output is continuous at take, bit-exact).

Depends on `core` (loaded first, `safe_call`/`debug_log`/the JSON
extract helpers) and, read-only, `ai_pilot_wheel.is_parked`/`stick_park_
raw`/`player_seat` -- never writes into that module's own state. If
`ai_pilot_wheel` itself failed to load, `is_parked()` is unknown and this
module never takes: a park/unpark edge can only be detected by comparing
against a known previous state, so "unknown" is treated the same as "stay
off", never as a licence to assume unparked. The unpark-take seed comes
from `flight_desired.get()` (`build_take_seed`), itself seeded from the
overlay by `flight_desired.lua`'s own `reseed_from_overlay` at the
earlier off->m2 edge.

**Capture source** (`aircraft-layer/research/2026-11-18-bl16-m0-flight-
axes-findings.md`): controls are read and written from whichever seat the
player is in. A voice take reads the player's own seat
(`ai_pilot_wheel.player_seat`) first whenever that seat's set reads live.
Otherwise (unknown seat, or a player's seat that reads idle before an
explicit handover -- the camera seat's arg set can be all zero while the
other seat holds the live inputs) it captures whichever seat's args are
actually non-zero, falling back to the last steady (non-cross-faded) set
if both are. An unpark take captures the pilot set from the last frame
`stick_park_raw()` read fully stowed, tracked continuously while `armed`,
since the two arg sets have already begun a ~1.5 s cross-fade by the time
`is_parked()`'s own edge fires.

**The Mi-24P arg/cmd/sign table below.** 1100-1103/1110-1113 are
read-only cockpit animation args (not a write channel); `LoSetCommand`
2001/2002/2003/2087 are the control-function channel for pitch/roll/
pedal/collective, confirmed against the user's own DCS binding file
(mechanism: probe `Export.probe-control-command-hold.lua` v2). Measured
in flight (`aircraft-layer/research/2026-11-18-bl16-m0-flight-axes-
findings.md`): the pedal write works at `SIGN.pedals = -1.0`, scale 1 --
command 2003 = `-arg 1103` holds the arg exactly at the commanded value,
arg 1103 reads the full -1..+1 range, and its step response is
first-order (not rate-limited): τ ≈ 0.25 s with the pedal damper on (≈ 0.2
s off), 98-99% settled by 1 s; the adjustable stops do not limit the
write. Command 2004 does NOT move the collective (it is `Throttle
(Collective)`, the engine throttle); the real id is 2087
(`iCommandPlaneCollective`), `SIGN.collective = -1.0`, scale 1, same
shape as pedal (command = `-arg 1102`). Collective's step-response lag
and VS behaviour are unmeasured; it is enabled by user direction. Once a
write stops, the arg holds Petrovich's last-commanded value until the
player physically moves that control (measured for collective; pitch/
roll/pedals unmeasured) -- the pilot matches his controls at a release,
so `request_release` just stops calling `write_outputs()`; it never
writes a last value or reads the physical stick.
--]]

local M = {}

-- Cockpit draw args per seat: pitch, roll, collective, pedals (read
-- only -- these track the *physical* controls, they are never written).
-- Copied verbatim from the scaffold probe's `SEAT_ARGS` rather than
-- re-guessed.
-- Values per aircraft in `profiles/<type>.lua` `mode1_axes` (BL-18), bound
-- by `configure` below, like every axis-mapping local up to it; `nil`
-- until then, so nothing is read or written on an unmapped aircraft.
local SEAT_ARGS = nil

-- Slip-ball ADI draw args per seat (read-only, same class as `SEAT_ARGS`
-- above -- a gauge, never written). Sourced from `DCS-Skunkworks/dcs-bios`
-- (`aircraft-layer/research/2026-11-20-slip-ball-recon.md` finding (b)),
-- not cross-checked against this project's own installed tree. The pilot's
-- feeds the estimator and the status line, the operator's the latter only.
local SLIP_BALL_ARGS = nil
-- The gauge's direction in the law's terms: + with + sideslip (`mode1_axes.
-- slip_ball_sign`, 1 when absent). The law teaches its rest sideslip from
-- the ball, so a reversed gauge runs the pedals away.
local SLIP_BALL_SIGN = 1.0

-- DCS control functions (`Scripts/Export.lua`, `iCommandPlane*`) -- the
-- actual write channel, confirmed against the user's own DCS binding
-- file for all four axes (module header). 2004 ("Throttle (Collective)",
-- the engine throttle) is deliberately not here -- it does nothing to the
-- flight-control collective axis; 2087 (`iCommandPlaneCollective`) is the
-- real one.
local CMD = nil

-- command = SIGN * captured-arg. pedals and collective = -1.0 are measured
-- (module header); pitch = 1.0 is stick aft/nose up (see `LAW_DIR`); roll
-- is unmeasured.
local SIGN = nil

-- command = AXIS_SCALE[axis] * captured-arg + AXIS_OFFSET[axis] -- the
-- affine form every `SIGN`-mapped arg->command conversion actually uses
-- (BL-21 stage 3, point 2): `SIGN` alone is a ±1 multiplier with no
-- offset, which cannot express the Mi-8 collective's `argument = -0.5 *
-- command + 0.5` (so `command = -2 * argument + 1`). `configure` below
-- defaults `AXIS_SCALE[axis]` to `SIGN[axis]` and `AXIS_OFFSET[axis]` to
-- `0.0` per axis when a profile has no `mode1_axes.scale`/`.offset`
-- entry for it -- the Mi-24P's profile has neither, so every axis here
-- reduces to the old `SIGN[axis] * arg` exactly, bit-for-bit. Every site
-- that used to read `SIGN[axis] * arg` (capture, the estimator's
-- measured-control read, the write-bias learner, the pedal-ceiling
-- gate) reads `AXIS_SCALE[axis] * arg + AXIS_OFFSET[axis]` instead.
local AXIS_SCALE = nil
local AXIS_OFFSET = nil

-- True once every enabled axis's pilot/operator seat args are the same
-- number (`configure`); `nil` until a complete `mode1_axes` is
-- configured, same lifecycle as `AXIS_SCALE`/`AXIS_OFFSET`.
local SAME_SEAT_ARGS = nil

-- The law's own axis directions, against the command domain above:
-- `law value = LAW_DIR[axis] * command`, and back again on output
-- (`LAW_DIR` is +-1, its own inverse). The law reasons in physical terms
-- -- **collective: positive = more lift**; **pedals: positive = right**;
-- **pitch: positive = nose up**. Command 2087 runs the other way for the
-- collective: `SIGN.collective = -1` and arg 1102 positive is collective
-- up (+0.89 against VS), so a positive command is collective DOWN; without
-- this conversion every collective term has the wrong sign (the lever goes
-- to full up while the law asks to descend). Pitch agrees with the law:
-- arg 1100/command 2001 positive is stick AFT/nose UP (measured in
-- flight; the opposite sign is positive feedback and pitches the nose
-- straight down), so `LAW_DIR.pitch = 1.0`. Pedals agree (command positive
-- = right); roll is +1.
local LAW_DIR = nil

-- Per-axis enable flags, each axis gated on its own measurement (module
-- header). Collective is enabled by user direction with its lag/VS response
-- unmeasured. An unmapped/unmeasured axis is left entirely with the player
-- (safe), never written with a guessed sign/scale.
local FC_AXES_ENABLED = nil

-- `UNPARK_TAKE_ENABLED` -- while off, an unpark from `armed` always refuses
-- (`fc_refuse_cause = "disabled"`) and the player keeps the stick. A flag
-- so a live regression can be switched off without a redeploy.
local UNPARK_TAKE_ENABLED = true

-- An arg reading at or above this is "fully stowed" -- the threshold
-- the unpark-take capture tracks against (M0-J, flight 9), distinct
-- from `ai_pilot_wheel`'s own, lower `AI_PILOT_PARK_THRESHOLD` (0.9)
-- that decides `is_parked()` itself. The two arg sets are already
-- cross-fading for ~1.5 s by the time the lower threshold's edge fires,
-- so capturing at the edge reads a partly-faded pilot set; this
-- threshold is deliberately close to fully stowed (1.0) so the tracked
-- capture is taken well before the fade starts. Behaviour-affecting (set
-- too low, it reproduces flight 9's mid-fade capture) but this subproject
-- has no `tuning.py`-equivalent loader -- would want the X-T26 mechanism.
local STOWED_THRESHOLD = 0.99

-- Below this, a seat's summed axis magnitude reads as "centred/idle",
-- not "live" -- the voice-take capture rule (M0-J, flight 9) uses it to
-- tell a genuinely-flown seat from one reading exact/near-zero because
-- nobody has requested control there yet. Behaviour-affecting (it picks
-- the seat a take copies from) but this subproject has no
-- `tuning.py`-equivalent loader -- would want the X-T26 mechanism.
local LIVE_SEAT_ZERO_EPS = 0.01

-- The 9K113's own invisibility bound (`sight.lua`'s `SERVO_WOBBLE`): every
-- flight-axis write carries this from the first frame, unconditionally.
-- Behaviour-affecting (a visible twitch would be a real defect) but this
-- subproject has no `tuning.py`-equivalent loader.
local FLIGHT_WOBBLE = 0.001

-- A pause (or a huge frame-time jump, e.g. a mission load stall) freezes
-- everything except the wobble write itself.
local DT_CAP = 2.0

-- No low-IAS envelope release and no commanded-speed floor, by user
-- choice ("remove the limit. Any speed."): what protects low speed is the
-- law's own gain schedule and the envelope guards (RPM floor, blade stall,
-- VRS, the AGL floor).

-- Hard-coded startup defaults, overwritten by the first lease's own
-- `limits` -- these only matter for the handful of frames before
-- body-layer's first send, and are deliberately conservative.
local fc_limits = {
    takeover_level_bank_deg = 5.0,
    -- THE floor ("one floor is better, use 50 m"): `F_eff = min(this, AGL
    -- goal)`, derived every law step.
    floor_agl_m = 50.0,
    max_ias_kmh = 280.0,
    on_ground_agl_threshold_m = 10.0,
    arm_lease_s = 3.0,
    -- A take with no lease for this long hands back ("if connection to
    -- body layer is lost (for more than ~5 s), hand back immediately").
    -- Body-layer does not send it, so this default is the value in flight.
    link_lost_handback_s = 5.0,
    -- Startup defaults only, deliberately conservative/narrow until
    -- body-layer's own first send; `belief.flight_control.
    -- flight_control_limits` carries the real (tunable) values. No bank or
    -- climb-rate limit: the limit comes from available power.
    max_turn_bank_deg = 20.0,
    speed_band_frac = 0.10,
    alt_band_frac = 0.10,
    alt_band_min_m = 10.0,
    turn_rate_band_frac = 0.10,
    heading_band_deg = 5.0,
    -- Same "conservative startup default, body-layer's own `tuning.py`
    -- carries the real value" posture. The stall IAS is based on the DCS
    -- V_NE table -- see body-layer `belief.flight_control.
    -- RETREATING_BLADE_STALL_IAS_KMH`'s own docstring for the
    -- altitude/weight reasoning behind 335.0.
    retreating_blade_stall_ias_kmh = 335.0,
    vrs_ias_threshold_kmh = 50.0,
    vrs_max_descent_mps = 4.0,
    -- The VRS cap's ceiling at 0 km/h; the one law's rises from it to
    -- `vrs_max_descent_mps` at `vrs_ias_threshold_kmh`.
    vrs_tight_max_descent_mps = 2.0,
}

-- `limits` fields this module actually reads, with the hard ceilings
-- `Export.lua` checks a received value against before ever trusting it
-- (body-layer's own API layer validates too, but this module does not
-- trust that alone).
local FC_LIMIT_BOUNDS = {
    takeover_level_bank_deg = { lo = 0.0, hi = 90.0 },
    floor_agl_m = { lo = 0.0, hi = 2000.0 },
    max_ias_kmh = { lo = 0.0, hi = 500.0 },
    on_ground_agl_threshold_m = { lo = 0.0, hi = 100.0 },
    -- This limit IS a safety margin (the park-then-unpark escape window
    -- for a dead Petrobrain), not a flight-behaviour tuning knob like
    -- every other entry here -- it gets its own tight ceiling rather than
    -- the generous 60 s sanity bound, so any accepted message can widen
    -- the 3 s default by at most ~3x, never to a full minute. Must match
    -- body-layer's own `tuning.py` `ARM_LEASE_S` `hi` bound exactly, or a
    -- legitimate user override there would be silently rejected
    -- whole-message at this layer instead of applied.
    arm_lease_s = { lo = 0.0, hi = 10.0 },
    link_lost_handback_s = { lo = 2.0, hi = 30.0 },
    -- No bank or climb-rate entry: not on the wire at all, so a stale
    -- sender's value finds nothing here to accept.
    max_turn_bank_deg = { lo = 0.0, hi = 60.0 },
    speed_band_frac = { lo = 0.0, hi = 1.0 },
    alt_band_frac = { lo = 0.0, hi = 1.0 },
    alt_band_min_m = { lo = 0.0, hi = 100.0 },
    turn_rate_band_frac = { lo = 0.0, hi = 1.0 },
    heading_band_deg = { lo = 0.0, hi = 90.0 },
    -- Mode-1 batch additions, same hard-ceiling posture as the M2 ones
    -- above.
    retreating_blade_stall_ias_kmh = { lo = 0.0, hi = 500.0 },
    vrs_ias_threshold_kmh = { lo = 0.0, hi = 200.0 },
    vrs_max_descent_mps = { lo = 0.0, hi = 50.0 },
    vrs_tight_max_descent_mps = { lo = 0.0, hi = 50.0 },
}

-- Every gain/time-constant the law functions read is a `profile` field
-- (`flight_profile.lua`'s `PROFILES["Mi-24P"]`), whose header carries
-- what each one is owed/unmeasured against. `GRAVITY_MPS2` stays a plain
-- local (physics, not a tunable gain).
local GRAVITY_MPS2 = 9.81
-- Rotor/stall margins and the pedal-bias gains live in
-- `flight_profile.lua`; the RPM-floor/stall *thresholds* themselves are
-- wire-carried in `limits` (body-layer's `tuning.py`, a different
-- mechanism from this profile).

-- Rotor RPM proxy. "dummy": a fixed stand-in value. "arg_proxy": reads the
-- live cockpit draw arg (`aircraft-layer/research/2026-11-19-mi24p-
-- readable-args-recon.md`) via the same `GetDevice(0):get_argument_value`
-- used for other draw-arg reads in this codebase. One flag flips the
-- source; nothing else in the law changes. Calibration
-- (`aircraft-layer/research/2026-11-27-mi24p-rotor-engine-limits.md`):
-- "gauge % = arg x 110" fit all six of the user's three reference-state
-- readings (engine and rotor) within 1.1% -- the dial's top mark is 110%,
-- not 100%.
local ROTOR_RPM_SOURCE = "arg_proxy" -- "dummy" | "arg_proxy"
local ROTOR_RPM_ARG_PILOT = nil
local ROTOR_RPM_DUMMY_PCT = 90.0
local ROTOR_RPM_ARG_SCALE_MAX_PCT = nil
-- For a dial that is not linear: `{argument, percent}` points in place of
-- the scale above, straight lines between them (`mode1_axes.
-- rotor_rpm_table`/`engine_rpm_table`); `nil` with a linear dial.
local ROTOR_RPM_TABLE = nil
local ENGINE_RPM_TABLE = nil

-- A usable calibration: two or more points of finite numbers, arguments
-- rising.
local function is_gauge_table(points)
    if type(points) ~= "table" or #points < 2 then
        return false
    end
    local last = -math.huge
    for _, p in ipairs(points) do
        local arg, value = p[1], p[2]
        if type(arg) ~= "number" or type(value) ~= "number" or not (arg > last)
            or arg == math.huge or value ~= value or math.abs(value) == math.huge then
            return false
        end
        last = arg
    end
    return true
end

-- A gauge argument's value: through `points` (held at the ends), or
-- `raw * scale` without them.
local function gauge_value(raw, points, scale)
    if points == nil then
        return raw * scale
    end
    if raw <= points[1][1] then
        return points[1][2]
    end
    for i = 2, #points do
        local x1, y1 = points[i][1], points[i][2]
        if raw <= x1 then
            local x0, y0 = points[i - 1][1], points[i - 1][2]
            return y0 + (y1 - y0) * (raw - x0) / (x1 - x0)
        end
    end
    return points[#points][2]
end

local function read_rotor_rpm_pct()
    if ROTOR_RPM_SOURCE == "dummy" then
        return ROTOR_RPM_DUMMY_PCT, true
    end
    local raw = safe_call(function() return GetDevice(0):get_argument_value(ROTOR_RPM_ARG_PILOT) end)
    if type(raw) ~= "number" or raw ~= raw or math.abs(raw) == math.huge then
        return ROTOR_RPM_DUMMY_PCT, false
    end
    return gauge_value(raw, ROTOR_RPM_TABLE, ROTOR_RPM_ARG_SCALE_MAX_PCT), true
end

-- Engine RPM, not rotor RPM, gates the collective-rate schedule: the two
-- move oppositely (a fast descent reads engine ~74%, rotor ~100%), so a
-- rotor-RPM gate would allow a fast increase exactly when the engines are
-- spooled down. Same "dummy"/"arg_proxy" shape as `read_rotor_rpm_pct`
-- above, same calibration. Pilot args 40/41 (left/right engine); operator
-- cross-reference 838/839 is read only for the flight trace
-- (format_trace_line below), not by this function.
local ENGINE_RPM_SOURCE = "arg_proxy" -- "dummy" | "arg_proxy"
local ENGINE_RPM_ARG_PILOT_L = nil
local ENGINE_RPM_ARG_PILOT_R = nil
-- The dummy value is chosen at/above `flight_profile.lua`'s own
-- `spooled_rpm_pct` (97.0) so the schedule, even if accidentally read
-- while on "dummy", always resolves to "engines already spooled up" --
-- never narrower than today's behaviour.
local ENGINE_RPM_DUMMY_PCT = 100.0
local ENGINE_RPM_ARG_SCALE_MAX_PCT = nil -- calibrated, same scale as rotor's

-- BL-21 stage 3, point 6: the SAU pitch/roll ON lamp's own draw
-- argument (`lamp_AP_pitch_roll_on`, ED's `Devices_specs/MainPanel/
-- lamps.lua`; 783 on the Mi-8, confirmed from the cockpit -- lit
-- exactly when the SAU pitch and bank channels are on). Optional:
-- `nil` for every aircraft that does not set `mode1_axes.sau_loss_arg`
-- (the Mi-24P -- SAU pitch and bank there have no off switch to lose,
-- so there is nothing to monitor), in which case `check_sau_loss`
-- below is always a no-op and `check_unpark_preconditions` never
-- refuses on it.
local SAU_LOSS_ARG = nil
-- The lamp's own brightness knob, logged alongside it (BL-21 stage 2f
-- review, point 7) when the profile names one; `nil` on an aircraft
-- without the lamp, same posture as `SAU_LOSS_ARG`.
local SAU_BRIGHTNESS_ARG = nil
-- The lamp's brightness knob (argument 870) is probably a float scale,
-- so above-zero (allowing for floating-point noise) counts as lit, not
-- only a full reading.
local SAU_LAMP_LIT_EPSILON = 0.01
-- How long the lamp must read continuously dark before it is trusted as
-- a genuine SAU power loss rather than a flicker.
local SAU_LAMP_DARK_HANDBACK_S = 0.5

-- The lamp's raw reading, or `nil` for "no lamp on this aircraft" and
-- for a failed/NaN `get_argument_value` alike -- the one read both
-- `check_unpark_preconditions` (the take-time refusal, P6) and
-- `check_sau_loss` (the live debounce) share, defined this early so
-- the take-time check below can call it.
local function read_sau_lamp_raw()
    if SAU_LOSS_ARG == nil then
        return nil
    end
    local raw = safe_call(function() return GetDevice(0):get_argument_value(SAU_LOSS_ARG) end)
    if type(raw) ~= "number" or raw ~= raw then
        return nil
    end
    return raw
end

-- The torque gauge and its limit lamp (`mode1_axes.torque_arg`,
-- `torque_table`, `torque_lamp_arg`) as `{ arg, points, lamp_arg }`; `nil`
-- on an aircraft without them, and nothing is read.
local TORQUE = nil
-- How far under the dial's lowest point, in argument units, still reads as
-- the needle at rest; further down is a gauge that is not running, whose
-- "no torque" would let the collective rise.
local TORQUE_REST_TOLERANCE = 0.01

-- Torque in percent and the lamp's raw reading, each `nil` when missing.
local function read_torque()
    local raw = safe_call(function() return GetDevice(0):get_argument_value(TORQUE.arg) end)
    local pct = nil
    if type(raw) == "number" and raw == raw and math.abs(raw) ~= math.huge
        and raw >= TORQUE.points[1][1] - TORQUE_REST_TOLERANCE
    then
        pct = gauge_value(raw, TORQUE.points, nil)
    end
    local lamp = nil
    if TORQUE.lamp_arg ~= nil then
        lamp = safe_call(function() return GetDevice(0):get_argument_value(TORQUE.lamp_arg) end)
    end
    return pct, lamp
end

-- The autopilot's master switch (`mode1_axes.ap_master`: the `device` and
-- `command` that set it to 1 on / 0 off, the `argument` that shows it), for
-- an aircraft whose autopilot must be off while Petrovich flies; `nil`
-- elsewhere, and nothing of this step runs. He never writes an axis while
-- the switch reads on.
local AP_MASTER = nil
-- - `wait_s`: a switch still not off after this long has failed: a take is
--   refused, a flying Petrovich hands back. One frame counts for at most
--   `wait_frame_s`, for a long frame gives the switch no chance to move.
-- - `late_s`: a take not through this long after its request's own `until`
--   is refused, because body-layer says "Unable" soon after
--   (`HANDOVER_ACK_TIMEOUT_S`; `test_flight_authority.py` pins the margin).
-- - `rewrite_s`: a switch that does not follow is written again this often.
-- - `restore_s`: the restore ends this long after its first write.
local AP_TIMES = {
    wait_s = 0.5, wait_frame_s = 0.1, late_s = 0.25, rewrite_s = 1.0, restore_s = 3.0,
}

-- `was_on`: it was on at this take, so a hand-back owes the restore.
-- `wait_t`, `waited_s`: the last frame of the present wait for "off" and the
-- time it has counted. `until_t`: the take request's deadline. `off_t`: the
-- last write off that has not shown yet.
-- `restore`: the restore owed or running, `{ cause, first_t, last_t }`.
local fc_ap = {}

-- Whether the switch reads on; `nil` when the reading is missing.
local function ap_reads_on()
    local raw = safe_call(function() return GetDevice(0):get_argument_value(AP_MASTER.argument) end)
    if type(raw) ~= "number" or raw ~= raw then
        return nil
    end
    return raw >= 0.5
end

local function ap_write(value)
    safe_call(function()
        GetDevice(AP_MASTER.device):performClickableAction(AP_MASTER.command, value)
    end)
end

-- Switches it off unless the last write is still on its way.
local function ap_switch_off(t)
    if fc_ap.off_t == nil or t - fc_ap.off_t >= AP_TIMES.rewrite_s then
        fc_ap.off_t = t
        ap_write(0.0)
    end
end

-- Called on every frame the switch does not read off: whether it has had its
-- time. A paused frame (the same `t`) adds nothing.
local function ap_waited(t)
    if fc_ap.wait_t == nil then
        fc_ap.waited_s = 0.0
    else
        fc_ap.waited_s = fc_ap.waited_s + math.min(t - fc_ap.wait_t, AP_TIMES.wait_frame_s)
    end
    fc_ap.wait_t = t
    return fc_ap.waited_s >= AP_TIMES.wait_s - 1e-6
end

-- Called every frame of a take before any control is captured: "ready" once
-- the switch reads off, "wait", or the cause of a refusal ("pa_on", "late").
-- A missing reading is not off.
local function ap_take_gate(t)
    -- A restore that has not shown yet passes its debt to this take.
    if fc_ap.restore ~= nil then
        fc_ap.restore = nil
        fc_ap.was_on = true
    end
    if fc_ap.until_t ~= nil and t > fc_ap.until_t + AP_TIMES.late_s then
        return "late"
    end
    local on = ap_reads_on()
    if on == false then
        fc_ap.wait_t, fc_ap.off_t = nil, nil
        return "ready"
    end
    if on then
        fc_ap.was_on = true
        ap_switch_off(t)
    end
    return ap_waited(t) and "pa_on" or "wait"
end

-- While he flies: "on" while the switch reads on (the player's own doing),
-- switching it off again, "stuck" once it does not go off, else `nil`.
local function ap_on_in_flight(t)
    if ap_reads_on() then
        ap_switch_off(t)
        return ap_waited(t) and "stuck" or "on"
    end
    fc_ap.wait_t, fc_ap.off_t = nil, nil
    return nil
end

-- The one place that decides when an owed restore starts, asked every frame
-- until it says yes; `restore_s` counts from the first write, not from the
-- hand-back. `cause` is why Mode 1 ended, never "handback_pa": a switch that
-- would not go off is written on again at once (`ap_end_frame`).
local function ap_restore_may_start(cause, t)
    return true
end

-- Binds this aircraft's Mode 1 axis mapping from its profile
-- (`profiles/<type>.lua` `mode1_axes`), called by `aircraft.lua` on
-- resolve and reset (BL-18). Without one every axis-mapping local is
-- `nil`: a take is refused (`check_unpark_preconditions`, "no_aircraft")
-- and `run_flight_control` does nothing.
local function configure(profile)
    local ax = profile ~= nil and profile.mode1_axes or nil
    if type(ax) ~= "table" then
        ax = {}
    end
    local engine = ax.engine_rpm_args or {}
    SEAT_ARGS = ax.seat_args
    SLIP_BALL_ARGS = ax.slip_ball_args
    SLIP_BALL_SIGN = ax.slip_ball_sign or 1.0
    CMD = ax.cmd
    SIGN = ax.sign
    LAW_DIR = ax.law_dir
    FC_AXES_ENABLED = ax.axes_enabled
    ROTOR_RPM_ARG_PILOT = ax.rotor_rpm_arg
    ROTOR_RPM_ARG_SCALE_MAX_PCT = ax.rpm_arg_scale_max_pct
    ENGINE_RPM_ARG_PILOT_L = engine.left
    -- One engine: its one gauge is both sides.
    ENGINE_RPM_ARG_PILOT_R = engine.right or engine.left
    ENGINE_RPM_ARG_SCALE_MAX_PCT = ax.rpm_arg_scale_max_pct
    ROTOR_RPM_TABLE = ax.rotor_rpm_table
    ENGINE_RPM_TABLE = ax.engine_rpm_table
    AP_MASTER = ax.ap_master
    fc_ap = {}
    TORQUE = nil
    if ax.torque_arg ~= nil then
        TORQUE = { arg = ax.torque_arg, points = ax.torque_table, lamp_arg = ax.torque_lamp_arg }
    end
    local function calibrated(points, scale)
        if points == nil then
            return scale ~= nil
        end
        return is_gauge_table(points)
    end
    if SEAT_ARGS == nil or SLIP_BALL_ARGS == nil or CMD == nil or SIGN == nil
        or LAW_DIR == nil or FC_AXES_ENABLED == nil or ROTOR_RPM_ARG_PILOT == nil
        or ENGINE_RPM_ARG_PILOT_L == nil or ENGINE_RPM_ARG_PILOT_R == nil
        or not calibrated(ROTOR_RPM_TABLE, ROTOR_RPM_ARG_SCALE_MAX_PCT)
        or not calibrated(ENGINE_RPM_TABLE, ENGINE_RPM_ARG_SCALE_MAX_PCT)
        or (TORQUE ~= nil and not is_gauge_table(TORQUE.points))
        or (AP_MASTER ~= nil and (AP_MASTER.device == nil or AP_MASTER.command == nil
            or AP_MASTER.argument == nil)) then
        if profile ~= nil and profile.mode1_axes ~= nil then
            debug_log("flight_control: incomplete mode1_axes in the "
                .. tostring(profile.type) .. " profile; Mode 1 off")
        end
        SEAT_ARGS, SLIP_BALL_ARGS, CMD, SIGN, LAW_DIR, FC_AXES_ENABLED = nil, nil, nil, nil, nil, nil
        AXIS_SCALE, AXIS_OFFSET = nil, nil
        SAME_SEAT_ARGS = nil
        ROTOR_RPM_ARG_PILOT, ROTOR_RPM_ARG_SCALE_MAX_PCT = nil, nil
        ENGINE_RPM_ARG_PILOT_L, ENGINE_RPM_ARG_PILOT_R, ENGINE_RPM_ARG_SCALE_MAX_PCT = nil, nil, nil
        ROTOR_RPM_TABLE, ENGINE_RPM_TABLE = nil, nil
        TORQUE = nil
        AP_MASTER = nil
        SAU_LOSS_ARG = nil
        SAU_BRIGHTNESS_ARG = nil
        return
    end
    -- `AXIS_SCALE`/`AXIS_OFFSET` (point 2): per axis, the profile's own
    -- `mode1_axes.scale`/`.offset` entry when present, else `SIGN[axis]`/
    -- `0.0` -- the Mi-24P's profile has neither table, so every axis here
    -- is exactly `SIGN[axis]`/`0.0`, unchanged.
    local scale_tbl = type(ax.scale) == "table" and ax.scale or {}
    local offset_tbl = type(ax.offset) == "table" and ax.offset or {}
    AXIS_SCALE, AXIS_OFFSET = {}, {}
    for axis, s in pairs(SIGN) do
        AXIS_SCALE[axis] = scale_tbl[axis] or s
        AXIS_OFFSET[axis] = offset_tbl[axis] or 0.0
    end
    -- True when every enabled axis's pilot/operator cockpit args are the
    -- literal same read (the Mi-8: one physical control set) -- "both
    -- seats read live" is then the same read sampled twice, never a real
    -- cross-fade. The Mi-24P's distinct per-seat args keep this `false`.
    SAME_SEAT_ARGS = true
    for axis, enabled in pairs(FC_AXES_ENABLED) do
        if enabled and SEAT_ARGS.pilot[axis] ~= SEAT_ARGS.operator[axis] then
            SAME_SEAT_ARGS = false
            break
        end
    end
    -- BL-21 stage 3, point 6: optional, so unset (the Mi-24P's profile)
    -- is simply `nil` -- never required alongside the axis-mapping
    -- fields above.
    SAU_LOSS_ARG = ax.sau_loss_arg
    -- BL-21 stage 2f review, point 7: optional, logged alongside the
    -- lamp itself when present; `nil` on the Mi-24P's profile (no
    -- `sau_loss_brightness_arg` field there).
    SAU_BRIGHTNESS_ARG = ax.sau_loss_brightness_arg
end

local function read_engine_rpm_pct()
    if ENGINE_RPM_SOURCE == "dummy" then
        return ENGINE_RPM_DUMMY_PCT, true
    end
    local raw_l = safe_call(function() return GetDevice(0):get_argument_value(ENGINE_RPM_ARG_PILOT_L) end)
    local raw_r = safe_call(function() return GetDevice(0):get_argument_value(ENGINE_RPM_ARG_PILOT_R) end)
    if type(raw_l) ~= "number" or raw_l ~= raw_l or math.abs(raw_l) == math.huge
        or type(raw_r) ~= "number" or raw_r ~= raw_r or math.abs(raw_r) == math.huge
    then
        return ENGINE_RPM_DUMMY_PCT, false
    end
    -- "the lower of the two" (correction box) -- the engine further from
    -- normal output is the one that matters for the gate.
    return gauge_value(math.min(raw_l, raw_r), ENGINE_RPM_TABLE, ENGINE_RPM_ARG_SCALE_MAX_PCT), true
end


-- Output-stage rate limit (axis units per second) -- a defensive cap
-- on how fast any written axis value may move frame to frame, on top
-- of whatever the law's own integrators already produce; not itself
-- behaviour the pilot would tune (it only guards against a shaper bug
-- producing a jump), so kept generous.
local OUTPUT_RATE_LIMIT_PER_S = 4.0


-- Mode-1 law state, nil whenever `fc_mode` is not "active" (created at
-- `law_init_at_take`, discarded on release/self-release/park). A plain
-- table, not the module's own flat locals: every function below that
-- reads/writes it takes it as an explicit parameter and returns a new
-- one, so the toy-plant tests can drive it with no DCS mock at all.
local fc_law = nil

-- The DCS model time (never wall clock) the law's step last actually ran,
-- so the step is gated to `profile.law_hz` the same way the estimator is,
-- with its own `dt` = time since its own last run rather than a per-frame
-- `dt`. `nil` means "due immediately" -- set there by every site that
-- resets `fc_law` to `nil` (a stale value from a previous active session
-- must never seed a later step's `dt` across a take/release/park/stop/
-- reset boundary) and at `law_init_at_take` itself (the take frame seeds
-- `fc_law` directly and never steps the law, so the first ordinary frame
-- after a take must see "due immediately").
local fc_law_last_update_t = nil

-- `true` for exactly one frame: the previous frame wanted to step the law
-- (it was due) but deferred because the estimator step ran that same
-- frame. Without this, a caller whose own step size sits at or above
-- `1/profile.law_hz` (the coarse-stepped tests, and in principle a DCS
-- session running at or below `law_hz` frames/second) would see the law
-- due on EVERY call and the estimator due on every call too, so the
-- defer-on-collision rule would defer forever and starve the law.
-- Deferring **at most once in a row** keeps the "never the same frame"
-- guarantee for the realistic 140 Hz case (where a collision is rare and
-- one deferral always finds a free frame before the next is due) while
-- guaranteeing the law is never starved under a coarser step.
local fc_law_deferred_last_frame = false

-- The fresh terrain grid, parsed from the `flight_lease`'s own `terrain`
-- field. Lives OUTSIDE `fc_law`, like the estimator: it is received and
-- projected in every mode, never reset by an ordinary mode change, only by
-- `on_stop`/`reset(epoch)`. `points` is a list of `{x, z, h}` triples
-- (world coordinates, as sent -- re-projected against the CURRENT position
-- every law step, so age only shortens the reach, never bends the
-- geometry); `received_t` is the DCS model time this grid's `seq` was
-- parsed, for `terrain_max_age_s` staleness.
local fc_terrain = { seq = nil, points = {}, received_t = nil }

-- The cap on the relayed grid, matching the Hook's own `MAX_TERRAIN_POINTS`
-- (`petrobrain-line-of-sight-hook.lua`) and `schema.line_of_sight.
-- MAX_TERRAIN_POINTS`. Not behaviour: the default geometry (16 points)
-- never reaches it; this only truncates an over-count string from an
-- unauthenticated `POST /command/flight_lease`, the same way the Hook's
-- own `_applyTerrainPoints` truncates `n`.
local TERRAIN_RELAY_MAX_POINTS = 32
-- The magnitude bound on `x`/`z`: a sufficiently long all-digit string is
-- a valid decimal literal under the relay's own wire regex but overflows
-- IEEE-754 double parsing to `+-math.huge`, which an `h == h` finite check
-- alone does not catch (`+-inf` passes it). Same value the channel's
-- other direction (`terrain_points`/`probe_points` request validation)
-- uses.
local TERRAIN_RELAY_COORD_ABS_MAX = 2000000

-- Parses `"<seq>|x,z,h;x,z,h;..."` into `{x, z, h}` triples. A malformed
-- string, or one whose `seq` does not advance, leaves `fc_terrain`
-- unchanged -- the grid simply ages out via `terrain_max_age_s` if
-- nothing fresher ever arrives.
local function parse_terrain_relay(raw, t)
    if type(raw) ~= "string" or raw == "" then
        return
    end
    local seq_str, rest = raw:match("^(%-?%d+)|(.*)$")
    if seq_str == nil then
        return
    end
    local seq = tonumber(seq_str)
    if seq == nil or seq ~= seq or seq == fc_terrain.seq then
        return
    end
    local points = {}
    for entry in rest:gmatch("[^;]+") do
        -- Truncate rather than carry an over-count string unbounded --
        -- stop collecting once the cap is reached (`break`, not
        -- `return`: `seq`/`fc_terrain` below are still assigned from
        -- whatever this entry's `seq` was, just with the point list
        -- capped).
        if #points >= TERRAIN_RELAY_MAX_POINTS then
            break
        end
        local x_str, z_str, h_str = entry:match("^([^,]+),([^,]+),([^,]+)$")
        if x_str ~= nil then
            local x, z, h = tonumber(x_str), tonumber(z_str), tonumber(h_str)
            -- A point with any non-finite coordinate or height, or one
            -- outside the magnitude bounds (`|h| < 1e5`,
            -- `TERRAIN_RELAY_COORD_ABS_MAX`), is dropped, never carried
            -- as a plausible-looking value.
            if x ~= nil and x == x and math.abs(x) < TERRAIN_RELAY_COORD_ABS_MAX
                and z ~= nil and z == z and math.abs(z) < TERRAIN_RELAY_COORD_ABS_MAX
                and h ~= nil and h == h and math.abs(h) < 1e5
            then
                points[#points + 1] = { x, z, h }
            end
        end
    end
    fc_terrain = { seq = seq, points = points, received_t = t }
end

-- Diagnostic-only call counters, never read by any `law_*`/`est_*`
-- function and never sent on any wire. `M.debug_scheduling_counts` below
-- exports them so `test_flight_control_lua.py`'s own scheduling test can
-- observe the real decision `run_flight_control`/`run_active_frame` made
-- each actual frame, rather than inferring it from a wire-level side
-- effect.
local fc_debug_estimator_sample_count = 0
local fc_debug_law_update_count = 0

local function law_wrap360(deg)
    local r = deg % 360.0
    if r < 0 then r = r + 360.0 end
    return r
end

local function law_clamp(v, lo, hi)
    if v < lo then return lo end
    if v > hi then return hi end
    return v
end

-- The non-finite guard the pedal-ceiling fields need wherever they cross
-- from `fc_pedal_ceiling`/`fc_write_bias` (module state, learnt online)
-- into `measured`/the law -- every float that crosses a boundary is
-- checked for finite where it enters.
local function law_is_finite(v)
    return type(v) == "number" and v == v and v ~= math.huge and v ~= -math.huge
end

-- A Lua-edited profile number, or `fallback` when it is missing or
-- non-finite. No loader exists outside body-layer.
local function law_profile_num(v, fallback)
    if law_is_finite(v) then
        return v
    end
    return fallback
end

-- The hover/forward blend, from a ground-speed component `v_g_mps` -- 0
-- at/below `profile.lambda_hover_kmh`, 1 at/above
-- `profile.lambda_forward_kmh`, linear between. A non-finite or missing
-- input returns 1.0 -- the forward law, never a plausible-looking hover.
-- `est_sample` passes `v_g_f` (forward only -- see its call site).
local function law_lambda(v_g_mps, profile)
    if type(v_g_mps) ~= "number" or v_g_mps ~= v_g_mps
        or v_g_mps == math.huge or v_g_mps == -math.huge
    then
        return 1.0
    end
    local span = profile.lambda_forward_kmh - profile.lambda_hover_kmh
    if span <= 0.0 then
        return 1.0
    end
    local v_g_kmh = v_g_mps * 3.6
    local frac = (v_g_kmh - profile.lambda_hover_kmh) / span
    return law_clamp(frac, 0.0, 1.0)
end

-- Turn rate (deg/s) for a coordinated turn at `bank_deg`, at true
-- airspeed `v_t_mps` -- `g*tan(bank)/V`, converted from rad/s to deg/s.
-- Guards a near-zero/absent airspeed (returns 0 -- "no rate" is the
-- safe default, never a division blow-up).
local function law_turn_rate_at_bank(bank_deg, v_t_mps)
    if type(v_t_mps) ~= "number" or v_t_mps < 1.0 then
        return 0.0
    end
    local rate_rad_s = GRAVITY_MPS2 * math.tan(math.rad(bank_deg)) / v_t_mps
    return math.deg(rate_rad_s)
end

-- Stopping height, `h + w*|w|/(2*A_v)`, in AGL: a climb levels off where
-- it naturally stops, rather than reversing back to the height at capture.
local function law_stopping_height(h, w, max_accel_mps2)
    if max_accel_mps2 <= 0.0 then
        return h
    end
    return h + w * math.abs(w) / (2.0 * max_accel_mps2)
end

-- The height reference as an AGL. In HOLD `h_ref` is a height above the
-- frozen ground datum; `tf_offset` is the last step's datum drift.
local function law_h_ref_agl(state)
    if state.tf_mode == "hold" then
        return state.h_ref - law_profile_num(state.tf_offset, 0.0)
    end
    return state.h_ref
end

--[[ `law_apply_goal(state, goal, limits, profile)` -- one-shot goal
application, called once when a goal is applied or a take/unpark-take
happens (never re-applied every frame -- that would re-trigger
`level_off`'s own turn-mode request every poll and undo the internal
settle-to-heading transition below). `goal` fields mirror the wire's own
shape (`heading_deg`/`turn`/`alt_m`/`alt_ref`/`ias_kmh`, any subset
present). Returns a new state; never mutates `state` in place (every
`law_*` function in this module follows that convention, so the toy-
plant tests can hold a reference to the state before a call and compare
it against the state after). `profile` is accepted for signature
consistency with the other `law_*` functions but not read directly. ]]--
local function law_apply_goal(state, goal, limits, profile)
    local next_state = {}
    for k, v in pairs(state) do next_state[k] = v end
    local h_ref_agl = law_h_ref_agl(state)

    if goal.turn ~= nil then
        next_state.turn_mode = true
        -- A heading-type command (this one included) is the only thing
        -- that ends a held bank; unconditional, the same way `apply_set`'s
        -- own wire branches clear it.
        next_state.bank_hold_deg = nil
        -- "A rate belongs to the command that set it" -- a continuous
        -- turn is a new command too, so any override still standing from
        -- an earlier break is cleared here, the same way an ordinary
        -- heading command clears it below.
        next_state.rate_override_deg_s = nil
        if goal.turn == 0 then
            next_state.turn_goal_deg_s = 0.0
        else
            local sign = goal.turn > 0 and 1.0 or -1.0
            next_state.turn_goal_deg_s =
                sign * law_turn_rate_at_bank(limits.max_turn_bank_deg, state.measured_v_t_mps or 0.0)
        end
    end
    if goal.heading_deg ~= nil then
        next_state.turn_mode = false
        -- Same as the `goal.turn` branch above.
        next_state.bank_hold_deg = nil
        next_state.heading_goal_deg = goal.heading_deg
        -- `goal.turn_rate_deg_s` is the break's own signed rate override,
        -- carried on this same message (never alone: a rate with no
        -- heading target is meaningless). `nil` (every ordinary heading
        -- command) clears any override still standing from an earlier
        -- break -- "a rate belongs to the command that set it".
        next_state.rate_override_deg_s = goal.turn_rate_deg_s
    end
    if goal.alt_m ~= nil then
        next_state.alt_goal_m = goal.alt_m
        -- M3 Co-moving: "an ordinary command flies ordinarily" -- a new
        -- altitude goal clears any standing terrain-return ease-down,
        -- the same unconditional-clear shape `bank_hold_deg`/`rate_
        -- override_deg_s` already get from a heading-type command.
        next_state.terrain_return = false
        -- Marks "a commanded climb toward a higher goal is in progress"
        -- -- the one signal that distinguishes a fresh altitude command
        -- (which the pedal-margin limit may graze) from simply
        -- holding/recovering an UNCHANGED goal (which must always keep
        -- full authority). Cleared once `in_band_altitude` is reached, the
        -- same edge `terrain_return` clears on.
        --
        -- Derived from the goal's own direction, never set
        -- unconditionally: a critically-damped shaper's braking phase
        -- (`-2*zeta*omega*w_ref`) goes positive WHILE DESCENDING, to arrest
        -- the sink before a lower goal is reached, and a flag left true
        -- through a commanded descent would snap `h_ref` to the measured
        -- height whenever that braking coincided with a low-speed pedal
        -- cap, erasing the shaper's own position error each time (a slow
        -- first-order creep toward the goal). `state.h_ref` stands in for
        -- the current height (`measured` is not available here), correct
        -- for an AGL goal (`state.h_ref` is always AGL-denominated). A
        -- barometric goal cannot be compared against an AGL `h_ref`
        -- without the ASL-AGL offset, unavailable here, so it keeps the
        -- always-true behaviour rather than guessing a direction from
        -- mismatched units.
        local effective_alt_ref = goal.alt_ref or state.alt_goal_ref or "agl"
        if effective_alt_ref == "agl" then
            next_state.climb_commanded = goal.alt_m > h_ref_agl
        else
            next_state.climb_commanded = true
        end
        -- Item 6 (Co-moving): a new altitude goal starts in FOLLOW, with
        -- `h_ref` back in the AGL frame.
        if state.tf_mode == "hold" then
            next_state.h_ref = h_ref_agl
        end
        next_state.tf_mode = "follow"
        next_state.ground_ref_asl = nil
        next_state.tf_offset = 0.0
    end
    if goal.alt_ref ~= nil then
        next_state.alt_goal_ref = goal.alt_ref
    end
    if goal.ias_kmh ~= nil then
        next_state.speed_goal_mps = goal.ias_kmh / 3.6
        -- A speed is the slide's own channel: it ends a slide or a spot.
        next_state.hover_h = nil
        -- A resulting speed goal above the hover boundary (`lambda_hover_
        -- kmh` -- the law's own version of the rule file's `HOVER_MAX_
        -- KMH`, the same "hover" line) also ends a move up/down, keeping
        -- about the height he has (the same reference reversion every
        -- other end gets); at or below it the move stands.
        if type(state.hover_v) == "table" and goal.ias_kmh > profile.lambda_hover_kmh then
            local ref, m = flight_law_one.hover_v_end_ref(state.alt_goal_m, state.hover_prior_alt_ref,
                limits.floor_agl_m, goal.asl_agl_offset)
            next_state.alt_goal_ref, next_state.alt_goal_m = ref, m
            next_state.hover_prior_alt_ref = nil
            next_state.hover_v = nil
            -- Rides the same per-step writeback as every other end
            -- (`hover_v ~= nil or hover_end ~= nil`), so the reverted
            -- reference above actually reaches `flight_desired` -- a
            -- command's own channel-clear, not an unprompted one, but
            -- the mechanism carrying it to the wire is the same.
            next_state.hover_end = "speed"
        end
    end
    if goal.alt_m ~= nil then
        -- A height is the move up or down's own channel.
        next_state.hover_v = nil
        next_state.hover_prior_alt_ref = nil
    end
    -- Hover commands (BL-B144). Directions are on the nose: forward and
    -- right positive.
    local HOVER_DIR = { forward = { 1, 0 }, back = { -1, 0 }, right = { 0, 1 }, left = { 0, -1 } }
    if goal.hover_h == "hold" then
        -- Come to rest and keep that spot; a continuous turn stops too.
        next_state.hover_h = { kind = "spot" }
        if next_state.turn_mode then
            next_state.turn_goal_deg_s = 0.0
        end
    elseif HOVER_DIR[goal.hover_h] ~= nil and type(goal.hover_kmh) == "number" then
        local dir, v = HOVER_DIR[goal.hover_h], goal.hover_kmh / 3.6
        next_state.hover_h = { kind = "move", f = dir[1] * v, r = dir[2] * v }
    end
    if goal.hover_v_set then
        if (goal.hover_v == "up" or goal.hover_v == "down") and type(goal.hover_mps) == "number" then
            if state.hover_v == nil then
                -- Remembers the reference he had before this move forces
                -- "agl" below, only on a fresh start -- never clobbered
                -- by a repeat/replace mid-move.
                next_state.hover_prior_alt_ref = state.alt_goal_ref
            end
            -- Flown on the height over the ground, from where the height
            -- plan is.
            next_state.alt_goal_m = h_ref_agl
            next_state.alt_goal_ref = "agl"
            next_state.terrain_return = false
            next_state.climb_commanded = goal.hover_v == "up"
            if state.tf_mode == "hold" then
                next_state.h_ref = h_ref_agl
            end
            next_state.tf_mode = "follow"
            next_state.ground_ref_asl = nil
            next_state.tf_offset = 0.0
            local stop_m = goal.hover_stop_m
            if goal.hover_v == "down" and law_is_finite(stop_m) then
                local committed = type(state.hover_v) == "table" and state.hover_v.committed == true
                local margin = profile.one_law.hover_down_bypass_margin_m
                if committed or (law_is_finite(h_ref_agl) and law_is_finite(margin)
                    and h_ref_agl <= stop_m + margin)
                then
                    -- The stop has already begun, or he is already within
                    -- the bypass margin of it -- a fresh "move down" from
                    -- here is his own call to go on past it, not a
                    -- re-armed stop.
                    stop_m = nil
                end
            end
            next_state.hover_v = {
                rate = (goal.hover_v == "up" and 1.0 or -1.0) * goal.hover_mps,
                stop_m = stop_m,
            }
            -- Each accepted move gets its own full time to climb before he
            -- says he cannot.
            next_state.ped_block_s = 0.0
        else
            -- Ended ("hold"): the height goal stays where the plan is --
            -- the player's own barometric reference comes back there if
            -- he had one and the floor allows it.
            if type(state.hover_v) == "table" then
                local ref, m = flight_law_one.hover_v_end_ref(h_ref_agl, state.hover_prior_alt_ref,
                    limits.floor_agl_m, goal.asl_agl_offset)
                next_state.alt_goal_ref, next_state.alt_goal_m = ref, m
                -- Rides the per-step writeback, same reasoning as the
                -- speed-goal branch above.
                next_state.hover_end = "hold"
            end
            next_state.hover_prior_alt_ref = nil
            next_state.hover_v = nil
        end
    end
    return next_state
end

-- A break is three ordinary goals set at once. `goal` carries the heading
-- and the turn rate; this returns a copy with the other two parts added,
-- each only if `goal` does not already have it:
-- - the height he has now (the height reference as an AGL), never under the
--   floor in force. Without that floor a break called during a dip under it
--   would lower it, since `law_altitude_shaper` takes `min(floor, AGL goal)`;
-- - the speed goal: the standing speed goal, raised to
--   `break_speed_goal_kmh` when it is lower. `ias_now` (km/h, optional) is
--   read only when there is **no** standing speed goal at all
--   (`state.speed_goal_mps` not finite), giving
--   `max(break_speed_goal_kmh, ias_now)`.
-- A non-finite input leaves that part out and the standing goal stands. Here
-- and not in body-layer: a height measured there is 1-3 s old. Pure.
local function law_break_goal(state, goal, limits, profile, ias_now)
    local out = {}
    for k, v in pairs(goal) do out[k] = v end
    if out.alt_m == nil then
        local h_agl, floor_m = law_h_ref_agl(state), limits.floor_agl_m
        local finite = law_is_finite(h_agl) and law_is_finite(floor_m)
        if finite and state.alt_goal_ref == "agl" then
            finite = law_is_finite(state.alt_goal_m)
            floor_m = finite and math.min(floor_m, state.alt_goal_m) or nil
        end
        if finite then
            out.alt_m = math.max(h_agl, floor_m)
            out.alt_ref = "agl"
        end
    end
    local speed_kmh = profile.break_speed_goal_kmh
    if out.ias_kmh == nil and law_is_finite(speed_kmh) and speed_kmh > 0.0 then
        if law_is_finite(state.speed_goal_mps) then
            if state.speed_goal_mps * 3.6 < speed_kmh then
                out.ias_kmh = speed_kmh
            end
        elseif law_is_finite(ias_now) then
            out.ias_kmh = math.max(speed_kmh, ias_now)
        end
    end
    return out
end

-- The law does not need to run every frame ("30Hz would be plenty...
-- interleave calculations so that not everything is calculated in a
-- single frame"). Cheap pre-check, same shape as `est_due` above: due once
-- `law_hz` seconds (DCS model time, never wall clock) have passed since
-- the law last stepped. `last_t == nil` means due immediately -- the state
-- right after a fresh `law_init_at_take` (which never steps the law
-- itself, bit-exact) or after any `fc_law = nil` reset (every such site
-- also clears `fc_law_last_update_t`, next to `fc_law`).
local function law_due(t, last_t, profile)
    return last_t == nil or (t - last_t) >= (1.0 / profile.law_hz)
end


-- The affine-mapped command value for one axis of a raw captured-arg
-- table (`fc_captured`-shaped); `0.0` when that axis was never captured
-- (any axis with its `FC_AXES_ENABLED` flag off) -- internal law state
-- still needs a number for every axis even when nothing will ever be
-- written for it.
local function axis_command(values, axis)
    local v = values[axis]
    if v == nil then
        return 0.0
    end
    return AXIS_SCALE[axis] * v + AXIS_OFFSET[axis]
end

-- Command domain <-> law domain (`LAW_DIR`, its own comment). The same
-- function both ways, since every `LAW_DIR` entry is +-1. A take's
-- `law_init_at_take` receives `law_domain(command)`; every write sends
-- `law_domain(law_outputs(...))` -- so the take stays bit-exact (the
-- two flips cancel) while the law's own collective terms point the
-- right way.
local function law_domain(values)
    local out = {}
    for axis, v in pairs(values) do
        out[axis] = (LAW_DIR[axis] or 1.0) * v
    end
    return out
end

-- Mode-1 own state. `fc_mode`: "off" | "taking" | "active" | "armed".
local fc_mode = "off"
local fc_take_seq = nil
local fc_pending_take_seq = nil
local fc_take_origin = nil
local fc_arm_last_t = nil

-- Which `desired` stamp (the wire request `seq` that last wrote that part,
-- or `flight_desired`'s own internal-write floor) this module has already
-- applied into `fc_law`. `apply_desired_changes_to_law` below compares
-- `flight_desired.get()`'s own stamps against these every active frame and
-- applies only the parts that changed. `nil` means "nothing applied yet
-- this activation" (cleared on every mode change away from active, same
-- as `fc_last_command`).
local fc_applied_stamp_hdg = nil
local fc_applied_stamp_alt = nil
local fc_applied_stamp_spd = nil
-- The hover part's two stamps (BL-B144): the slide or spot, and the move
-- up or down. Cleared at the same sites as the three above.
local fc_applied_stamp_hover = { h = nil, v = nil }
-- The stamp of the height a break itself wrote (`law_break_goal`'s
-- `alt_m`), so the roll-out re-aim (below) only replaces a height goal
-- still the break's own -- a height spoken during the break (a newer
-- stamp) is left alone. Cleared everywhere `fc_applied_stamp_alt` is
-- (take, every `fc_law = nil`, the two stamp resets), and the moment the
-- break itself ends.
local fc_break_stamp_alt = nil

-- The park/unpark edge tracker for the off->armed self-arm clause --
-- `fc_was_parked` is `is_parked()`'s own raw value from the previous
-- frame, physical state only, never reset by `on_stop`/`reset` (a
-- body-layer restart does not change whether the player is actually
-- parked). `fc_off_armable_since_edge` is the derived "may self-arm from
-- off" window: set true only on a genuine rising edge (`not fc_was_parked
-- and is_parked`) while `fc_mode == "off"`, so a lease that only becomes
-- fresh a few frames after the edge still gets to arm (the ordinary
-- "every park gives him the overlay" case), and cleared on unpark and by
-- `on_stop`/`reset` -- after `reset(epoch)` while parked, armed is
-- cleared and nothing re-arms it until the next park edge. A
-- level-triggered check would re-arm the instant a fresh lease arrived,
-- with no unpark/re-park in between.
local fc_was_parked = nil
local fc_off_armable_since_edge = false
local fc_release_reason = nil
local fc_refuse_cause = nil
local fc_takeover_mode = nil

-- The body-layer process-start reset's own generation counter, echoed on
-- every status line so body-layer can confirm this exact epoch landed.
-- Only ever written by `reset()` below.
local fc_reset_epoch = nil

-- The frozen, captured raw per-axis values (`fc_captured.pitch` etc).
local fc_captured = {}
-- Which capture branch produced `fc_captured` (`resolve_capture_values`'
-- own `source`, or the unpark path's) -- diagnostic only, read by the
-- take's own trace-gated debug line.
local fc_capture_source = nil
-- The seat `fc_captured` was read from ("pilot"/"operator", nil when
-- unknown) -- the measured-control fallback while neither set reads live
-- (`active_read_seat`). Not the camera seat: the player can sit in the
-- operator seat with the operator set reading 0 throughout while the
-- pilot set carries both the capture and the write.
local fc_capture_seat = nil

-- Per-axis write bias, command domain: `written = intended + bias`, so the
-- actual axis lands where the law means it to. An axis takes part once it
-- is listed in `flight_profile`'s `write_bias_seed` OR `write_bias_fast_
-- axes` -- the pedals, whose write lands a near-constant 0.32 left of the
-- command in flight (cause in DCS unknown), take part on the Mi-24P via
-- the former; the Mi-8's pitch/roll take part via the latter (a
-- per-flight trim, fast-fitted at every take -- see `write_bias_fast_
-- axes` below). Seeded from `write_bias_seed` on first use (`0.0` for an
-- axis with no seed entry), learnt online while active; kept across
-- takes **except** for a `write_bias_fast_axes` member, reset to its
-- seed at every take (the player may have re-trimmed between takes, so
-- last take's learnt value is not assumed to still be right). Cleared
-- entirely only by `on_stop` (mission stop/restart, and `reset(epoch)`,
-- which reuses it).
local fc_write_bias = {}
-- Per-axis "written value steady since" anchor for the ordinary slow
-- learner and `pedal_ceiling_gate`: `{value, t}`, re-anchored whenever
-- the written value leaves `write_bias_settle_band` of it. Cleared at
-- every take. Not read for a `write_bias_fast_axes` member, which never
-- goes through this learner at all.
local fc_write_bias_anchor = {}
-- `write_bias_fast_axes` members only: the bias value actually baked
-- into the write (`command_for` below adds this, not the latest `fc_
-- write_bias[axis]`, to its output) -- committed only together with a
-- real stick movement, or on its own once the learnt value has drifted
-- from it by more than `write_bias_fast_commit_eps`. Between
-- movements the write is therefore exactly as still as the law's own
-- output, the estimator's continuous small updates notwithstanding.
-- Seeded together with `fc_write_bias` at every take; cleared entirely
-- only where that is.
local fc_write_bias_fast_committed = {}
-- `write_bias_fast_axes` members only: the law's own raw (pre-bias)
-- output last frame, to detect a real movement (`command_for` below) --
-- the law's intent changing, not the bias commit itself moving the
-- write.
local fc_write_bias_fast_last_raw = {}

-- `write_bias_fast_axes` members only: the DCS model time of the current
-- take, and which of those axes still have their write pinned at the
-- take's own capture (`true` while pinned, cleared once the hold
-- duration passes -- `fast_write_bias` below keeps estimating either
-- way). Reset at every take; nothing here for an axis outside `write_
-- bias_fast_axes` (the Mi-24P's empty/absent table, so this stays an
-- empty no-op there).
local fc_write_bias_fast_take_t = nil
local fc_write_bias_fast_pending = {}
-- The write held at the take's own capture while an axis is pending,
-- command domain (`command_for` below writes this verbatim). Set once
-- at the take, from `fc_captured` via `axis_command`.
local fc_write_bias_fast_pin = {}
-- Per-axis estimator state for `fast_write_bias`, command domain: `lag`
-- (a running first-order-lag filter of the actually-written command,
-- seeded from the take's own pin -- the captured argument's command-
-- domain equivalent) and `diff` (a lightly smoothed `lag - measured
-- argument`, `nil` until the first usable reading).
local fc_write_bias_fast_samples = {}

-- The live-corrected pedal ceiling, `{ positive, negative }`,
-- physical/post-bias command domain (the same domain `p_meas = SIGN.pedals
-- * arg` lives in -- both are measured off the arg). Seeded lazily from
-- `profile.pedal_ceiling_seed_positive`/`_negative` (the stops-off probe
-- reading) the first time either is read; learnt online from the observed
-- pin while active, kept across takes -- the physical stop is a property
-- of the aircraft/mission, not the take, so (unlike
-- `fc_write_bias_anchor`) this is NOT cleared there. Cleared only by
-- `on_stop`/`reset(epoch)`, the same sites `fc_write_bias` itself is.
local fc_pedal_ceiling = {}

-- Capture snapshots -- never consulted as an active control source, only
-- snapshotted at a take.
--
-- The pilot set from the last frame `armed` saw `stick_park_raw() >=
-- STOWED_THRESHOLD` -- the unpark-take's own capture source, tracked
-- continuously while armed (reset to `nil` on entering `armed` fresh and
-- on leaving it, so a stale snapshot from a previous park session never
-- survives into the next one).
local fc_last_stowed_pilot_capture = nil

-- The most recent captured values read while exactly one seat's axis
-- magnitude was live and the other read idle -- the voice-take capture
-- rule's fallback for a cross-fade in progress (both seats live at
-- once). Tracked every frame regardless of `fc_mode`, since a take can
-- be commanded on any frame.
local fc_last_steady_values = nil
-- Which seat `fc_last_steady_values` came from.
local fc_last_steady_seat = nil
-- This frame's arg-set state, set by `update_live_seat_tracking`:
-- "pilot"/"operator" (exactly that set reads live), "both" (a cross-fade:
-- at a seat change or an unpark DCS moves the controls from one set to
-- the other over ~1.5 s) or "none".
local fc_live_state = "none"
-- The measured-control source last named in the debug log while active
-- (testing aid, `read_measured`).
local fc_ctl_source_logged = nil

local fc_wobble_parity = false
local fc_last_frame_t = nil

-- The last *pre-wobble* command written per axis (`pitch`/`roll`/
-- `pedals`/`collective`), used both to rate-limit a fresh law output
-- (`OUTPUT_RATE_LIMIT_PER_S`) and to re-issue an unchanged write on a
-- paused/huge-jump frame without re-running the law. Reset to `nil` on
-- every mode change away from active (a stale previous session's command
-- must not seed a later rate limit).
local fc_last_command = nil

-- Seconds each axis has had a non-finite target in a row (live frames
-- only), so a held output releases the take (`output_hold_axis`). Cleared
-- at every take.
local fc_output_hold_s = {}

local function read_axis(seat, axis)
    local arg = SEAT_ARGS[seat][axis]
    return safe_call(function() return GetDevice(0):get_argument_value(arg) end)
end

-- Testing aid: the actual cockpit axis args of both seats, as trace text,
-- so a control that went somewhere other than where the command says can
-- be seen. Read only when the flight-trace flag is on; never consulted by
-- the law.
local function trace_axis_args()
    local parts = {}
    for _, seat in ipairs({ "pilot", "operator" }) do
        for _, axis in ipairs({ "pitch", "roll", "collective", "pedals" }) do
            local v = read_axis(seat, axis)
            parts[#parts + 1] = "a" .. SEAT_ARGS[seat][axis] .. "="
                .. ((type(v) == "number") and string.format("%.4f", v) or "nil")
        end
    end
    return table.concat(parts, " ")
end

-- Sum of |value| across every *enabled* axis for one seat -- the "which
-- seat is actually being touched" signal: the live seat shows non-zero
-- deflection, the idle one centred/zero.
local function axis_magnitude(seat)
    local total = 0.0
    for axis, enabled in pairs(FC_AXES_ENABLED) do
        if enabled then
            local v = read_axis(seat, axis)
            if type(v) == "number" and v == v then
                total = total + math.abs(v)
            end
        end
    end
    return total
end

-- Reads every enabled axis from one seat's arg set. `nil` on any read
-- failure (NaN or a failed `get_argument_value`) -- the caller decides
-- what that means (stay "taking" and retry, or refuse the unpark take).
local function capture_from_seat(seat)
    local values = {}
    for axis, enabled in pairs(FC_AXES_ENABLED) do
        if enabled then
            local v = read_axis(seat, axis)
            if type(v) ~= "number" or v ~= v then
                return nil
            end
            values[axis] = v
        end
    end
    return values
end

-- Updates `fc_last_steady_values` -- called every frame regardless of
-- `fc_mode` (a take can land on any frame, so the "last steady" snapshot
-- must already be current by then). A seat is "steady" exactly when its
-- own magnitude reads live and the other seat's reads idle -- during an
-- actual cross-fade both read live at once, and this function leaves the
-- previous snapshot alone rather than overwriting it with a now-ambiguous
-- read.
local function update_live_seat_tracking()
    local mag_pilot = axis_magnitude("pilot")
    -- With `SAME_SEAT_ARGS`, `axis_magnitude("operator")` would read the
    -- same cockpit args a second time -- treat the single set as
    -- "pilot" whenever live, never the "both"/ambiguous branches below.
    if SAME_SEAT_ARGS then
        if mag_pilot > LIVE_SEAT_ZERO_EPS then
            fc_last_steady_values = capture_from_seat("pilot")
            fc_last_steady_seat = "pilot"
            fc_live_state = "pilot"
        else
            fc_live_state = "none"
        end
        return
    end
    local mag_operator = axis_magnitude("operator")
    local pilot_live = mag_pilot > LIVE_SEAT_ZERO_EPS
    local operator_live = mag_operator > LIVE_SEAT_ZERO_EPS
    if pilot_live and not operator_live then
        fc_last_steady_values = capture_from_seat("pilot")
        fc_last_steady_seat = "pilot"
        fc_live_state = "pilot"
    elseif operator_live and not pilot_live then
        fc_last_steady_values = capture_from_seat("operator")
        fc_last_steady_seat = "operator"
        fc_live_state = "operator"
    elseif pilot_live then
        fc_live_state = "both"
    else
        fc_live_state = "none"
    end
end

-- The set the measured controls come from while active (BL-B160): the
-- live set, so a seat change during a take is followed rather than the
-- take's capture seat being read on after DCS has moved the controls to
-- the other set; nil during a cross-fade, when neither set alone shows
-- where the axis is (card 12, 2026-12-14: through two swaps the sum of
-- both sets tracked the write within 0.015 on average while either set
-- alone was off by up to 0.4, and the law, building on the faded set,
-- drove the stick to it); the capture seat when neither reads live.
local function active_read_seat()
    if fc_live_state == "pilot" or fc_live_state == "operator" then
        return fc_live_state
    end
    if fc_live_state == "both" then
        return nil
    end
    return fc_capture_seat or "pilot"
end

-- The voice-take capture rule. **The player's own seat comes first**:
-- when `ai_pilot_wheel.player_seat()` knows the seat and that seat's set
-- reads live, it is captured fresh on this frame -- never the other seat,
-- never the last-steady snapshot. Otherwise (unknown seat, or a player's
-- seat that reads idle: the player sits there without having requested
-- control, so that set holds no inputs and capturing it would write
-- zeros), captures whichever seat currently reads live and the other
-- idle; if both read live at once (a cross-fade in progress), uses the
-- last steady snapshot instead of either set's current, partly-faded
-- values; if neither has ever been steady, falls back to the
-- higher-magnitude seat so a take is never refused outright on this
-- account. Returns `values, source, seat`; `source` names the branch
-- taken, for the take's own debug line; `seat` is the set the values came
-- from (the write-bias learner reads it back).
--
-- `SAME_SEAT_ARGS` needs no special case here: `mag_pilot`/`mag_operator`
-- are then always equal, so the chain falls through to `fc_last_steady_
-- values` or the magnitude tie-break -- never the stale/zero result a
-- real cross-fade would need guarding against.
local function resolve_capture_values()
    local seat = nil
    if ai_pilot_wheel ~= nil and ai_pilot_wheel.player_seat ~= nil then
        seat = safe_call(ai_pilot_wheel.player_seat)
    end
    if (seat == "pilot" or seat == "operator") and axis_magnitude(seat) > LIVE_SEAT_ZERO_EPS then
        return capture_from_seat(seat), "player_seat_" .. seat, seat
    end
    local mag_pilot = axis_magnitude("pilot")
    local mag_operator = axis_magnitude("operator")
    local pilot_live = mag_pilot > LIVE_SEAT_ZERO_EPS
    local operator_live = mag_operator > LIVE_SEAT_ZERO_EPS
    if pilot_live and not operator_live then
        return capture_from_seat("pilot"), "live_pilot", "pilot"
    end
    if operator_live and not pilot_live then
        return capture_from_seat("operator"), "live_operator", "operator"
    end
    if fc_last_steady_values ~= nil then
        return fc_last_steady_values, "last_steady", fc_last_steady_seat
    end
    if mag_operator > mag_pilot then
        return capture_from_seat("operator"), "larger_operator", "operator"
    end
    return capture_from_seat("pilot"), "larger_pilot", "pilot"
end

-- The takeover-mode pick, snapshotted once at take (never recomputed --
-- there is no shaper to keep it current against).
local function snapshot_takeover_mode()
    local _, bank_rad = safe_call(LoGetADIPitchBankYaw)
    if type(bank_rad) ~= "number" then
        return nil
    end
    local bank_deg = math.abs(math.deg(bank_rad))
    if bank_deg < fc_limits.takeover_level_bank_deg then
        return "heading"
    end
    return "turn"
end

-- The take preconditions, checked here because body-layer is a second
-- away: AGL (on-ground floor), no NaN, a law to fly. A take is accepted at
-- any airspeed. Returns `true` or `false, cause`. A failed read fails safe
-- (towards "refuse"): an unreadable AGL reads as "on ground" (cannot
-- confirm altitude, so assume none).
local function check_unpark_preconditions()
    -- No Mode 1 on this aircraft (BL-18): no axis mapping, or no flight
    -- profile for its type.
    if CMD == nil or type(flight_profile) ~= "table" or type(flight_profile.ACTIVE) ~= "table" then
        return false, "no_aircraft"
    end
    local agl = safe_call(LoGetAltitudeAboveGroundLevel)
    if type(agl) ~= "number" or agl ~= agl then
        return false, "on_ground"
    end
    if agl <= fc_limits.on_ground_agl_threshold_m then
        return false, "on_ground"
    end
    -- With no law to fly (the module did not load, or the profile has no
    -- `one_law` block) the take is refused before any control is captured;
    -- there is no second law to fall back to.
    if type(flight_law_one) ~= "table"
        or type(flight_law_one.init_at_take) ~= "function"
        or type(flight_law_one.update) ~= "function"
        or type(flight_law_one.outputs) ~= "function"
        or type(flight_profile.ACTIVE.one_law) ~= "table"
    then
        return false, "no_law"
    end
    -- BL-21 stage 3, point 6 (P6): if the SAU is already off (the lamp
    -- reads dark) at the moment of a take attempt, refuse through this
    -- same path rather than take and immediately hand back. A missing
    -- reading is not a loss -- it never refuses a take, same posture as
    -- the live debounce below.
    local sau_raw = read_sau_lamp_raw()
    if sau_raw ~= nil and sau_raw <= SAU_LAMP_LIT_EPSILON then
        return false, "sau_off"
    end
    return true, nil
end

-- The per-frame envelope check -- run only while `fc_mode == "active"`. A
-- failed read is `"nan"`; `"dead"` is reserved for `LoGetSelfData()`
-- itself coming back empty, the established "ownship not healthy" signal
-- this codebase's telemetry feed relies on (`telemetry.lua`'s own
-- `ok_to_continue` gate) -- the closest proxy available to a real
-- weight-on-wheels/death sensor, which does not exist anywhere in this
-- codebase.
--
-- Takes `measured` -- `read_measured()`'s own result for this frame --
-- instead of reading `LoGetSelfData`/`LoGetIndicatedAirSpeed`/
-- `LoGetADIPitchBankYaw` a second time. `measured.self_data_ok`/
-- `ias_valid`/`bank_valid` are `read_measured`'s own liveness/NaN flags
-- from *before* its fail-soft zeroing -- using `measured.ias_mps`/
-- `bank_deg` directly would silently swallow a bad read as a stale zero
-- instead of this function's own distinct "nan" cause.
--
-- No low-IAS release: "dead"/"nan" are the only release causes here; the
-- rotor envelope, retreating-blade-stall margin and VRS cap are the
-- protection under load, and the gain schedule keeps a slow command
-- gentle rather than refused.
local function check_envelope(t, measured)
    if not measured.self_data_ok then
        return false, "dead"
    end
    if not measured.ias_valid or not measured.bank_valid then
        return false, "nan"
    end
    return true, nil
end

-- BL-21 stage 3, point 6: `nil` while the SAU pitch/roll lamp reads lit
-- or has not yet been seen dark; the model time it was first seen dark,
-- continuously, otherwise. A missing reading (no lamp to monitor on
-- this aircraft, or a failed/NaN `get_argument_value`) leaves this
-- unchanged either way -- "a missing reading is not a loss", never
-- counted as evidence for or against.
local fc_sau_dark_since_t = nil

-- `true` once the lamp has read continuously dark for
-- `SAU_LAMP_DARK_HANDBACK_S`; `false` otherwise, including "no lamp to
-- monitor on this aircraft" and "the reading is missing this frame" (a
-- brief flicker never reaches the debounce and so never hands back).
local function check_sau_loss(t)
    local raw = read_sau_lamp_raw()
    if raw == nil then
        return false
    end
    if raw > SAU_LAMP_LIT_EPSILON then
        fc_sau_dark_since_t = nil
        return false
    end
    if fc_sau_dark_since_t == nil then
        fc_sau_dark_since_t = t
    end
    return (t - fc_sau_dark_since_t) >= SAU_LAMP_DARK_HANDBACK_S
end

-- Per-axis value-change (always on, from the first write), clamped to the
-- `LoSetCommand` range. `command` is already in the sign-mapped domain
-- (`law_outputs`'s own output, or `fc_last_command` re-issued unchanged on
-- a pause/huge-jump frame, `dt=nil`) -- no `SIGN` multiply here; the law
-- applies it once, at capture (`axis_command`), and carries it through
-- every state field. One flicker parity flip shared by every axis this
-- frame, same reasoning as `sight.lua`'s own `sight_flicker_parity`.
-- A non-finite target holds the previous written value (none yet: the
-- axis is not written): `law_clamp` passes NaN through, so it would
-- otherwise reach `LoSetCommand`. How long it has held is counted on live
-- frames (`dt` given) and reset by the first finite target; a paused or
-- take frame leaves the count alone.
local function write_outputs(command, dt)
    fc_wobble_parity = not fc_wobble_parity
    local wobble_sign = 1.0
    if fc_wobble_parity then wobble_sign = -1.0 end
    local d = FLIGHT_WOBBLE * wobble_sign
    local new_last = {}
    for axis, enabled in pairs(FC_AXES_ENABLED) do
        local target = command[axis]
        local prev = fc_last_command and fc_last_command[axis]
        local held = target ~= nil and not law_is_finite(target)
        if dt ~= nil and dt > 0.0 then
            if held then
                fc_output_hold_s[axis] = (fc_output_hold_s[axis] or 0.0) + dt
            else
                fc_output_hold_s[axis] = nil
            end
        end
        if held then
            target = prev
        end
        if target ~= nil then
            local limited = target
            if prev ~= nil and dt ~= nil and dt > 0.0 then
                local max_delta = OUTPUT_RATE_LIMIT_PER_S * dt
                if limited - prev > max_delta then
                    limited = prev + max_delta
                elseif limited - prev < -max_delta then
                    limited = prev - max_delta
                end
            end
            limited = law_clamp(limited, -1.0, 1.0)
            new_last[axis] = limited
            if enabled then
                local value = limited + d
                if value > 1.0 then value = 1.0 end
                if value < -1.0 then value = -1.0 end
                safe_call(function() LoSetCommand(CMD[axis], value) end)
            end
        end
    end
    fc_last_command = new_last
end

-- An axis held for a non-finite target longer than
-- `output_hold_release_s` releases the take, instead of holding it while
-- the status reads "active". Returns the first such axis, or nil.
local function output_hold_axis(profile)
    local limit = law_profile_num(profile.output_hold_release_s, 1.0)
    for axis, held_s in pairs(fc_output_hold_s) do
        if held_s > limit then
            return axis
        end
    end
    return nil
end

-- Current telemetry, gathered once per active frame and handed to every
-- `law_*` function identically. Every reader fails soft to 0.0/the
-- previous value's own domain default on a bad read -- a control law that
-- stalls on a single missing sample is worse than one that briefly runs
-- on a stale zero (the envelope check, run separately, is what actually
-- stops the override on real trouble).
--
-- `self_data_ok`/`ias_valid`/`bank_valid` are kept alongside the fail-soft
-- values for `check_envelope`'s own use -- recorded *before* `ias_mps` is
-- zeroed below, since the law's own "stale zero is fine" tolerance and the
-- envelope's own "a bad read means release" are different policies over
-- the same read. `bank_deg` needs no separate capture: a non-finite
-- `bank_rad` stays non-finite through `math.deg` and `bank_valid` (finite,
-- not only a number) releases the envelope on it.
--
-- Every other numeric read is `law_is_finite`-checked (NaN and +-inf) and
-- falls soft like a missing one.
local function read_measured()
    local pitch_rad, bank_rad = safe_call(LoGetADIPitchBankYaw)
    local bank_valid = law_is_finite(bank_rad)
    local pitch_deg = law_is_finite(pitch_rad) and math.deg(pitch_rad) or 0.0
    local bank_deg = (type(bank_rad) == "number") and math.deg(bank_rad) or 0.0
    local self_data = safe_call(LoGetSelfData)
    local self_data_ok = type(self_data) == "table"
    local psi_deg = 0.0
    if self_data_ok and law_is_finite(self_data.Heading) then
        psi_deg = law_wrap360(math.deg(self_data.Heading))
    end
    -- World x/z position, needed to project `fc_terrain`'s own
    -- world-coordinate points into along-nose distance each
    -- `run_active_frame` call. `pos_valid = false` (never a fabricated
    -- `0, 0`) disarms the look-ahead the same way `asl_valid = false` does.
    local pos_valid = self_data_ok and type(self_data.Position) == "table"
        and law_is_finite(self_data.Position.x) and law_is_finite(self_data.Position.z)
    local pos_x = pos_valid and self_data.Position.x or 0.0
    local pos_z = pos_valid and self_data.Position.z or 0.0
    -- `law_is_finite` (NaN AND +-inf) plus a non-negative floor -- the
    -- law's VRS guard reads this value directly (`ias_kmh`), and the one
    -- IAS reading feeding a safety cap must itself be sane near zero, not
    -- only non-NaN.
    local ias_mps = safe_call(LoGetIndicatedAirSpeed)
    local ias_valid = law_is_finite(ias_mps) and ias_mps >= 0.0
    if not ias_valid then ias_mps = 0.0 end
    local v_t_mps = safe_call(LoGetTrueAirSpeed)
    if not law_is_finite(v_t_mps) then v_t_mps = ias_mps end
    local w_mps = safe_call(LoGetVerticalVelocity)
    local w_valid = law_is_finite(w_mps)
    if not w_valid then w_mps = 0.0 end
    local agl = safe_call(LoGetAltitudeAboveGroundLevel)
    local radar_dist, radar_valid = safe_call(LoGetRadarAltimeter)
    local h_m = agl
    if radar_valid and law_is_finite(radar_dist) then h_m = radar_dist end
    local h_valid = law_is_finite(h_m)
    if not h_valid then h_m = 0.0 end
    -- `asl_valid` tells the law whether `asl_m` is a genuine ASL read this
    -- frame or the AGL fallback below -- the look-ahead needs the real
    -- datum and must not run against a value that is silently the wrong
    -- one (a failed ASL read falls back to AGL, the wrong frame for
    -- comparing against `land.getHeight`'s ASL-referenced terrain heights).
    local asl_m = safe_call(LoGetAltitudeAboveSeaLevel)
    local asl_valid = law_is_finite(asl_m)
    if not asl_valid then asl_m = h_m end
    local ang = safe_call(LoGetAngularVelocity)
    local p_deg_s, q_deg_s, r_deg_s = 0.0, 0.0, 0.0
    if type(ang) == "table" then
        -- Measured (`aircraft-layer/research/2026-11-18-bl16-m0-flight-
        -- axes-findings.md`): x is roll rate (+correlates with d(bank)/
        -- dt directly), z is pitch rate (+correlates with d(pitch)/
        -- dt), y is yaw rate "positive when heading decreases" -- so
        -- the heading-rate sign is the negative of the raw y reading.
        if law_is_finite(ang.x) then p_deg_s = math.deg(ang.x) end
        if law_is_finite(ang.z) then q_deg_s = math.deg(ang.z) end
        if law_is_finite(ang.y) then r_deg_s = -math.deg(ang.y) end
    end
    -- The rotor RPM seam. `rotor_rpm_valid = false` (a failed `arg_proxy`
    -- read) does not release the envelope -- it fails soft to the dummy
    -- value, same posture as every other `read_measured()` field.
    local rotor_rpm_pct, rotor_rpm_valid = read_rotor_rpm_pct()
    -- Read every active frame, same cadence as the rotor-RPM read above
    -- (same fail-soft posture as every other field here).
    local engine_rpm_pct, engine_rpm_valid = read_engine_rpm_pct()
    -- Sideslip, deg, + with the speed vector right of the nose (the
    -- trace's `aoss`). Non-finite is missing, never "no sideslip".
    local sideslip_deg = safe_call(LoGetAngleOfSideSlip)
    local sideslip_valid = law_is_finite(sideslip_deg)
    if not sideslip_valid then sideslip_deg = nil end
    return {
        pitch_deg = pitch_deg,
        bank_deg = bank_deg,
        psi_deg = psi_deg,
        ias_mps = ias_mps,
        v_t_mps = v_t_mps,
        w_mps = w_mps,
        h_m = h_m,
        asl_m = asl_m,
        asl_valid = asl_valid,
        pos_x = pos_x,
        pos_z = pos_z,
        pos_valid = pos_valid,
        p_deg_s = p_deg_s,
        q_deg_s = q_deg_s,
        r_deg_s = r_deg_s,
        self_data_ok = self_data_ok,
        ias_valid = ias_valid,
        bank_valid = bank_valid,
        rotor_rpm_pct = rotor_rpm_pct,
        rotor_rpm_valid = rotor_rpm_valid,
        engine_rpm_pct = engine_rpm_pct,
        engine_rpm_valid = engine_rpm_valid,
        -- `FC_AXES_ENABLED` is a module-level local the law's own pure
        -- functions never read directly, so it rides in on `measured`,
        -- the same way every other config-derived fact this loop needs
        -- reaches the law.
        collective_enabled = FC_AXES_ENABLED.collective,
        -- Which of the fail-soft zeros above were real reads; the law
        -- treats a `false` as a missing signal.
        pitch_valid = law_is_finite(pitch_rad),
        w_valid = w_valid,
        h_valid = h_valid,
        p_valid = type(ang) == "table" and law_is_finite(ang.x),
        q_valid = type(ang) == "table" and law_is_finite(ang.z),
        r_valid = type(ang) == "table" and law_is_finite(ang.y),
        sideslip_deg = sideslip_deg,
        sideslip_valid = sideslip_valid,
    }
end

-- ============================================================
-- The estimator. Runs every frame, in every mode (warm at a take), gated
-- internally to `profile.law_hz` on DCS model time (never wall clock --
-- DCS may be paused by the user). Lives OUTSIDE `fc_law` -- reset by a
-- model-time gap, `on_stop`/`reset`, and the first sample, never by a mode
-- change.
--
-- **Mutates its own state table in place, unlike `law_*`'s "always
-- return a new state" convention** -- a deliberate departure: the ring
-- buffers below are fixed-size, preallocated arrays, and a `law_*`-style
-- full copy every tick would itself be the O(window) allocation this
-- design exists to avoid (never a per-frame `table.insert`). Tests call
-- `est_sample`/`est_ring_*` repeatedly on one state table and read the
-- fields back after each call.
-- ============================================================

-- Ring capacity: generous headroom over any window this profile uses
-- (`w_v_s`/`w_a_s`/`w_a2_s`/`w_b` are all <= 0.2 s; at `law_hz` = 30 that
-- is <= 6 samples) -- fixed, never resized, so a later profile change
-- within this bound needs no code change.
local EST_RING_CAPACITY = 64

-- `est_ring_push`'s own `rt = t - ring.t0` would grow unboundedly across a
-- long session -- the least-squares denominator `n*sum_t2 - sum_t*sum_t`
-- is mathematically shift-invariant, but the two terms being subtracted
-- both grow as `O((n*rt)^2)` while the true difference stays
-- `O(n*window_s^2)`, so floating-point cancellation error in the slope
-- grows with session length. Periodically re-basing `rt` back to a small
-- value keeps that error bounded indefinitely -- see the long-run test
-- (`test_flight_control_estimator.py`, `TestRingRebasing`) this interval
-- is sized against.
local EST_RING_REBASE_INTERVAL_S = 600.0

-- A fixed-size ring buffer of (t, value) samples plus the incremental
-- least-squares sums (sum_t, sum_t2, sum_v, sum_tv) that let
-- `est_ring_slope`/`est_ring_mean` read the current window's slope/
-- mean in O(1), without ever refitting over the stored samples.
local function est_ring_new()
    local t_arr, v_arr = {}, {}
    for i = 1, EST_RING_CAPACITY do
        t_arr[i] = 0.0
        v_arr[i] = 0.0
    end
    return {
        t = t_arr, v = v_arr, head = 0, count = 0,
        sum_t = 0.0, sum_t2 = 0.0, sum_v = 0.0, sum_tv = 0.0, t0 = nil,
    }
end

-- Re-primes a ring from empty -- used on a `dt > DT_CAP` gap, the first
-- sample ever, and `on_stop`/`reset` ("a stall must never produce an
-- acceleration spike").
local function est_ring_reset(ring)
    ring.head = 0
    ring.count = 0
    ring.sum_t = 0.0
    ring.sum_t2 = 0.0
    ring.sum_v = 0.0
    ring.sum_tv = 0.0
    ring.t0 = nil
end

-- Shifts every live sample's own stored `rt` by `-shift` and recomputes
-- the incremental least-squares sums directly from those samples (at most
-- `EST_RING_CAPACITY`, in practice a handful) rather than carrying the
-- cancellation error forward -- the one place this ring ever revisits
-- stored samples instead of only adding/evicting at the edges.
-- `sum_v`/`count`/`head`/the stored `v` values are untouched -- a time
-- shift, never a value change.
local function est_ring_rebase(ring, shift)
    ring.sum_t, ring.sum_t2, ring.sum_tv = 0.0, 0.0, 0.0
    for back = 0, ring.count - 1 do
        local idx = ((ring.head - back - 1) % EST_RING_CAPACITY) + 1
        local new_t = ring.t[idx] - shift
        ring.t[idx] = new_t
        ring.sum_t = ring.sum_t + new_t
        ring.sum_t2 = ring.sum_t2 + new_t * new_t
        ring.sum_tv = ring.sum_tv + new_t * ring.v[idx]
    end
    ring.t0 = ring.t0 + shift
end

-- Pushes one (t, value) sample and evicts whatever has aged out of
-- `window_s`, updating the incremental sums in O(1) amortized (add the
-- newest sample, subtract each sample that ages out this call -- never a
-- refit over the stored window). `ring.t0` rebases timestamps to the
-- ring's first sample since the last reset AND periodically thereafter
-- (`EST_RING_REBASE_INTERVAL_S`), keeping `rt` bounded to at most one
-- interval's worth and the slope's cancellation error bounded for the
-- life of a session.
local function est_ring_push(ring, t, value, window_s)
    if ring.t0 == nil then
        ring.t0 = t
    end
    local rt = t - ring.t0
    if rt > EST_RING_REBASE_INTERVAL_S then
        est_ring_rebase(ring, rt)
        rt = t - ring.t0
    end
    ring.head = (ring.head % EST_RING_CAPACITY) + 1
    ring.t[ring.head] = rt
    ring.v[ring.head] = value
    ring.count = math.min(ring.count + 1, EST_RING_CAPACITY)
    ring.sum_t = ring.sum_t + rt
    ring.sum_t2 = ring.sum_t2 + rt * rt
    ring.sum_v = ring.sum_v + value
    ring.sum_tv = ring.sum_tv + rt * value

    while ring.count > 1 do
        -- The oldest live sample sits `count - 1` slots behind `head`
        -- (`head` itself, 0 back, is the newest): index =
        -- `((head - 1 - (count - 1)) % CAPACITY) + 1`, i.e.
        -- `((head - count) % CAPACITY) + 1`.
        local oldest_idx = ((ring.head - ring.count) % EST_RING_CAPACITY) + 1
        local oldest_t = ring.t[oldest_idx]
        if rt - oldest_t <= window_s then
            break
        end
        ring.sum_t = ring.sum_t - oldest_t
        ring.sum_t2 = ring.sum_t2 - oldest_t * oldest_t
        ring.sum_v = ring.sum_v - ring.v[oldest_idx]
        ring.sum_tv = ring.sum_tv - oldest_t * ring.v[oldest_idx]
        ring.count = ring.count - 1
    end
end

-- Least-squares slope (dv/dt) of the ring's current window -- 0.0 with
-- fewer than 2 samples or a degenerate (zero-span) window.
local function est_ring_slope(ring)
    if ring.count < 2 then
        return 0.0
    end
    local n = ring.count
    local denom = n * ring.sum_t2 - ring.sum_t * ring.sum_t
    if denom == 0.0 then
        return 0.0
    end
    return (n * ring.sum_tv - ring.sum_t * ring.sum_v) / denom
end

-- Running mean of the ring's current window -- 0.0 with no samples.
local function est_ring_mean(ring)
    if ring.count < 1 then
        return 0.0
    end
    return ring.sum_v / ring.count
end

-- A ring with fewer than two samples, or two samples sharing the identical
-- timestamp (`est_ring_slope`'s own `denom == 0.0` guard -- seen live as
-- `v` reading precisely 0.000 on all three axes for one sample, mid-flight,
-- while the raw `LoGetVectorVelocity` channel stayed smooth), is not "the
-- velocity/acceleration is zero" -- it is "not known yet". Deliberately
-- **not** a full-window-span check: that turns the gradual least-squares
-- warm-up (converging smoothly from sample 2 onward) into a worse,
-- single-step jump once the span threshold is crossed. Only the genuinely
-- degenerate (duplicate-timestamp) case is withheld here; the ordinary
-- short-window convergence at a reset/mission start is left to the
-- least-squares fit itself, which damps it (total lag about 0.15-0.2 s,
-- an accepted warm-up).
local function est_ring_primed(ring)
    if ring.count < 2 then
        return false
    end
    local n = ring.count
    local denom = n * ring.sum_t2 - ring.sum_t * ring.sum_t
    return denom ~= 0.0
end

local function est_ring_update_slope(ring, t, value, window_s)
    est_ring_push(ring, t, value, window_s)
    return est_ring_slope(ring)
end

local function est_ring_update_mean(ring, t, value, window_s)
    est_ring_push(ring, t, value, window_s)
    return est_ring_mean(ring)
end

-- Standard kinematic Euler-rate transform from body rates (deg/s,
-- `p`/`q`/`r` already in the project's own roll/pitch/yaw convention --
-- `read_measured()`'s own `p_deg_s`/`q_deg_s`/`r_deg_s`) and attitude
-- (deg) -- the rates an attitude indicator would show, as opposed to the
-- body rates a rate gyro reads, which differ whenever the aircraft is
-- banked (a steady 60 deg bank turn reads `q ~= psi_dot*sin(phi)` in body
-- rates, `~= 0` in Euler rates -- `TestEulerRateTransform` pins exactly
-- this). The `cos(theta)` division (near-vertical pitch) is guarded the
-- same fail-soft way the rest of this module guards divisions -- returns
-- `0.0` for `psi_dot` rather than a NaN/inf blow-up.
local function est_euler_rates(p_deg_s, q_deg_s, r_deg_s, phi_deg, theta_deg)
    local p = math.rad(p_deg_s)
    local q = math.rad(q_deg_s)
    local r = math.rad(r_deg_s)
    local phi = math.rad(phi_deg)
    local theta = math.rad(theta_deg)
    local cos_theta = math.cos(theta)
    local tan_theta = math.tan(theta)
    local phi_dot = p + q * math.sin(phi) * tan_theta + r * math.cos(phi) * tan_theta
    local theta_dot = q * math.cos(phi) - r * math.sin(phi)
    local psi_dot = 0.0
    if math.abs(cos_theta) > 1e-3 then
        psi_dot = (q * math.sin(phi) + r * math.cos(phi)) / cos_theta
    end
    return math.deg(phi_dot), math.deg(theta_dot), math.deg(psi_dot)
end

-- Module-level estimator state -- lives for the whole Lua session, not
-- reset by a mode change (it runs in every mode). `est_reset` (below)
-- is the only thing that re-primes it.
local fc_est = {
    sample_t = nil,
    last_law_t = nil,
    rings = {
        pos_n = est_ring_new(), pos_u = est_ring_new(), pos_e = est_ring_new(),
        vec_n = est_ring_new(), vec_u = est_ring_new(), vec_e = est_ring_new(),
        acc1_n = est_ring_new(), acc1_u = est_ring_new(), acc1_e = est_ring_new(),
        acc2_n = est_ring_new(), acc2_u = est_ring_new(), acc2_e = est_ring_new(),
        ball = est_ring_new(),
        -- The averaged bank, same window as the velocity rings (`w_v_s`,
        -- reused rather than inventing a second time constant).
        bank = est_ring_new(),
    },
    v = { n = 0.0, u = 0.0, e = 0.0 },
    v_unselected = { n = 0.0, u = 0.0, e = 0.0 },
    a = { n = 0.0, u = 0.0, e = 0.0, f = 0.0, r = 0.0 },
    euler = { phi_dot = 0.0, theta_dot = 0.0, psi_dot = 0.0 },
    ball = 0.0,
    phi_bar = 0.0,
    v_g = 0.0, v_g_f = 0.0, v_g_r = 0.0,
    lambda = 0.0,
    -- The law must not feed un-primed values: `true` once both the
    -- velocity and acceleration rings have a real (non-degenerate)
    -- window, set at the end of `est_sample`. `run_active_frame` reads
    -- this before stepping the law.
    primed = false,
}

-- Re-primes every ring and derived field -- `dt > DT_CAP` (pause,
-- stall), `on_stop`/`reset`, and the first sample ever (Co-moving
-- Fields: "estimator ring buffers and running averages... re-primed
-- from the current sample; next `a` is finite and near zero").
local function est_reset(est)
    est.sample_t = nil
    est.last_law_t = nil
    for _, ring in pairs(est.rings) do
        est_ring_reset(ring)
    end
    est.v = { n = 0.0, u = 0.0, e = 0.0 }
    est.v_unselected = { n = 0.0, u = 0.0, e = 0.0 }
    est.a = { n = 0.0, u = 0.0, e = 0.0, f = 0.0, r = 0.0 }
    est.euler = { phi_dot = 0.0, theta_dot = 0.0, psi_dot = 0.0 }
    est.ball = 0.0
    est.phi_bar = 0.0
    est.v_g = 0.0
    est.v_g_f = 0.0
    est.v_g_r = 0.0
    -- `nil` (never a fabricated `0.0`, which would read as "hover" the
    -- instant the estimator reset). Every `law_*` function reads
    -- `measured.lambda or 1.0` (the forward law) until the estimator
    -- primes and this is overwritten.
    est.lambda = nil
    est.primed = false
    -- The added signals start again from "missing".
    est.sig = nil
end

-- Cheap pre-check, no `LoGet*` reads -- the caller (`run_flight_control`)
-- calls this BEFORE `read_estimator_raw` so an off-due frame (most of
-- them, at ~140 Hz DCS frames against `law_hz`'s 30) never even builds the
-- raw-reading table: gate the read, not only the use.
local function est_due(est, t, profile)
    return est.last_law_t == nil or (t - est.last_law_t) >= (1.0 / profile.law_hz)
end

-- Separate from `core.lua`'s own `aircraft_layer_debug.flag`/`DEBUG` -- a
-- distinct flag for this per-frame trace (`aircraft_layer_flight_debug.
-- flag` -> `aircraft_layer_flight_trace.log`), checked far more often than
-- the general debug log. Wrapped in a bare `pcall` (not `core.lua`'s own
-- `safe_call` global -- this line runs at module-load time, before
-- `safe_call` is guaranteed to exist as a global in every harness that
-- loads this file whole, e.g. the toy-plant suite, which never mocks a
-- single DCS/cross-module global by design) so a test harness with no
-- `lfs` global never crashes at load time -- `lfs` always exists inside a
-- real DCS process. `pcall` only catches an error raised *inside* the
-- function it is given, and `lfs.writedir()` is evaluated as part of
-- building that function's body here, not as a bare top-level
-- expression, so the index-of-nil error (if any) happens inside the
-- pcall, not before it. Checked once at load time, not per-frame, same
-- posture as `DEBUG`.
local flight_trace_ok, flight_trace_check = pcall(function()
    local f = io.open(lfs.writedir() .. "Scripts\\aircraft_layer_flight_debug.flag", "r")
    if f == nil then
        return false
    end
    f:close()
    return true
end)
local FLIGHT_TRACE_ENABLED = flight_trace_ok and flight_trace_check == true
-- Debug API (`debug_api.lua`, testing aid): its flag turns the trace on
-- too, so the trace can be read over the LAN; the log file is still
-- written only with the trace flag above.
local FLIGHT_TRACE_FILE = FLIGHT_TRACE_ENABLED
if debug_api ~= nil and debug_api.ENABLED == true then
    FLIGHT_TRACE_ENABLED = true
end


local flight_trace_file = nil

local function flight_trace_log(line)
    if not FLIGHT_TRACE_ENABLED then
        return
    end
    if debug_api ~= nil then
        safe_call(function() debug_api.forward_trace(line) end)
    end
    if not FLIGHT_TRACE_FILE then
        return
    end
    if flight_trace_file == nil then
        local ok, f = pcall(io.open, lfs.writedir() .. "Logs\\aircraft_layer_flight_trace.log", "a")
        if not ok or f == nil then
            return
        end
        flight_trace_file = f
    end
    flight_trace_file:write(line .. "\n")
    flight_trace_file:flush()
end

-- Every `LoGet*` read the estimator needs for one step -- called only when
-- `est_due` says a step is actually due, so an off-due frame costs
-- nothing here. `velocity_source` decides whether the vector-velocity
-- getter is read at all; the trace flag (`FLIGHT_TRACE_ENABLED`, a
-- module-level local) decides whether the *other* source, and the
-- logged-only channels, are read too -- the unselected source and the
-- logged-only channels must not cost a read when nobody logs them.
local function read_estimator_raw(t, velocity_source)
    local self_data = safe_call(LoGetSelfData)
    local pos_n, pos_u, pos_e = 0.0, 0.0, 0.0
    local psi_deg = 0.0
    -- When the aircraft is destroyed, `LoGetVectorVelocity` turns `nil`
    -- and a few frames later `LoGetSelfData` stops returning a valid
    -- `Position` too; the `0.0, 0.0, 0.0` fallback above fed into the
    -- position ring as if it were a real sample would read, against real
    -- accumulated position, as a multi-million-m/s^2 "velocity".
    -- `pos_valid` lets `est_sample` tell "no information this frame"
    -- apart from "the aircraft is genuinely at the origin".
    local pos_valid = false
    if type(self_data) == "table" then
        if type(self_data.Position) == "table" then
            local p = self_data.Position
            if law_is_finite(p.x) and law_is_finite(p.y) and law_is_finite(p.z) then
                pos_n, pos_u, pos_e = p.x, p.y, p.z
                pos_valid = true
            end
        end
        if law_is_finite(self_data.Heading) then
            psi_deg = law_wrap360(math.deg(self_data.Heading))
        end
    end
    local pitch_rad, bank_rad = safe_call(LoGetADIPitchBankYaw)
    local theta_deg = law_is_finite(pitch_rad) and math.deg(pitch_rad) or 0.0
    local phi_deg = law_is_finite(bank_rad) and math.deg(bank_rad) or 0.0
    local ang = safe_call(LoGetAngularVelocity)
    local p_deg_s, q_deg_s, r_deg_s = 0.0, 0.0, 0.0
    if type(ang) == "table" then
        if law_is_finite(ang.x) then p_deg_s = math.deg(ang.x) end
        if law_is_finite(ang.z) then q_deg_s = math.deg(ang.z) end
        if law_is_finite(ang.y) then r_deg_s = -math.deg(ang.y) end
    end
    local ball_raw = safe_call(function() return GetDevice(0):get_argument_value(SLIP_BALL_ARGS.pilot) end)
    if law_is_finite(ball_raw) then
        ball_raw = SLIP_BALL_SIGN * ball_raw
    else
        ball_raw = nil
    end

    local raw = {
        pos_n = pos_n, pos_u = pos_u, pos_e = pos_e, pos_valid = pos_valid,
        psi_deg = psi_deg, phi_deg = phi_deg, theta_deg = theta_deg,
        p_deg_s = p_deg_s, q_deg_s = q_deg_s, r_deg_s = r_deg_s,
        ball_raw = ball_raw,
        vec_n = nil, vec_u = nil, vec_e = nil,
    }

    if velocity_source == "vector" or FLIGHT_TRACE_ENABLED then
        local vv = safe_call(LoGetVectorVelocity)
        -- All three or none: `est_sample` takes the vector once `vec_n`
        -- is set and pushes `vec_u`/`vec_e` into ring sums, where a nil
        -- raises and a NaN stays until the estimator next resets.
        if type(vv) == "table" and law_is_finite(vv.x) and law_is_finite(vv.y)
            and law_is_finite(vv.z)
        then
            raw.vec_n, raw.vec_u, raw.vec_e = vv.x, vv.y, vv.z
        end
    end

    -- The inputs of the estimator's added signals (`flight_signals.lua`),
    -- read every step in every mode. `LoGetAccelerationUnits`'s return
    -- shape is undocumented (`Sim_ControlAPI.md` lists the name with no
    -- args/results); read defensively, expecting an `{x,y,z}` table -- a
    -- wrong guess shows up as a missing signal, never a crash. The RPM
    -- reads carry their validity, so a stand-in value is never a sample.
    -- The control positions are the live set (`active_read_seat`), in
    -- the command domain (`AXIS_SCALE[axis] * arg + AXIS_OFFSET[axis]`,
    -- `SIGN[axis]`/`0.0` on every axis with no affine override),
    -- comparable with what is written.
    raw.ang_ok = type(ang) == "table"
    local accel_units = safe_call(LoGetAccelerationUnits)
    if type(accel_units) == "table" then
        raw.accel_units_x = accel_units.x
        raw.accel_units_y = accel_units.y
        raw.accel_units_z = accel_units.z
    end
    raw.aoa = safe_call(LoGetAngleOfAttack)
    raw.rotor_rpm_pct, raw.rotor_rpm_valid = read_rotor_rpm_pct()
    raw.engine_rpm_pct, raw.engine_rpm_valid = read_engine_rpm_pct()
    if TORQUE ~= nil then
        raw.torque_pct, raw.torque_lamp = read_torque()
    end
    -- While active the seat follows the live set; during a cross-fade
    -- the axis is where it was last written (pre-wobble, minus the write
    -- bias: the same command domain as the affine read above), since
    -- neither set shows it.
    local ctl_seat = fc_last_steady_seat or "pilot"
    if fc_mode == "active" then
        ctl_seat = active_read_seat()
    end
    for _, axis in ipairs({ "pitch", "roll", "collective", "pedals" }) do
        if ctl_seat ~= nil then
            local arg = read_axis(ctl_seat, axis)
            if law_is_finite(arg) then
                raw["ctl_" .. axis] = AXIS_SCALE[axis] * arg + AXIS_OFFSET[axis]
            end
        else
            local written = fc_last_command and fc_last_command[axis]
            if law_is_finite(written) then
                raw["ctl_" .. axis] = written - (fc_write_bias[axis] or 0.0)
            end
        end
    end
    -- Testing aid: one line whenever the measured-control source changes
    -- during a take (live set, or "fade"). Same flag as the flight trace.
    local ctl_source = nil
    if fc_mode == "active" then
        ctl_source = ctl_seat or "fade"
        if FLIGHT_TRACE_ENABLED and ctl_source ~= fc_ctl_source_logged then
            debug_log(string.format(
                "flight measured controls from %s capture_seat=%s ctl p=%s r=%s c=%s y=%s args %s",
                ctl_source, tostring(fc_capture_seat),
                tostring(raw.ctl_pitch), tostring(raw.ctl_roll),
                tostring(raw.ctl_collective), tostring(raw.ctl_pedals),
                trace_axis_args()))
        end
    end
    fc_ctl_source_logged = ctl_source

    -- Logged only, trace-gated: nothing reads these but the trace.
    if FLIGHT_TRACE_ENABLED then
        raw.aoss = safe_call(LoGetAngleOfSideSlip)
        -- The raw engine/rotor args (40, 41, 42 and 838/839/845), beside
        -- the calibrated reads, for calibration from the flight trace.
        raw.eng_rpm_40 = safe_call(function() return GetDevice(0):get_argument_value(40) end)
        raw.eng_rpm_41 = safe_call(function() return GetDevice(0):get_argument_value(41) end)
        raw.eng_rpm_838 = safe_call(function() return GetDevice(0):get_argument_value(838) end)
        raw.eng_rpm_839 = safe_call(function() return GetDevice(0):get_argument_value(839) end)
        raw.rotor_rpm_42 = safe_call(function() return GetDevice(0):get_argument_value(42) end)
        raw.rotor_rpm_845 = safe_call(function() return GetDevice(0):get_argument_value(845) end)
        -- What a hand-flown flight needs and the law's own fields leave
        -- `nil` while off.
        raw.m_ias = safe_call(LoGetIndicatedAirSpeed)
        raw.m_tas = safe_call(LoGetTrueAirSpeed)
        raw.m_agl = safe_call(LoGetAltitudeAboveGroundLevel)
    end

    return raw
end

-- One flight-trace line. `law`/`last_command` are `nil` whenever `fc_mode
-- ~= "active"` (no take yet this session) -- every such field prints
-- `"nil"` via `tostring` rather than erroring.
-- `out_pitch`/`out_roll`/`out_pedals`/`out_collective` are `last_command`
-- (`fc_last_command`, write/command domain -- what `write_outputs` is
-- about to send to `LoSetCommand`, before the per-frame wobble), never the
-- law domain; `out_pitch` positive is nose UP (arg 1100,
-- `SIGN.pitch = 1.0`).
local function format_trace_line(t, est, raw, law, mode, last_command)
    local l = law or {}
    local c = last_command or {}
    -- The tools read fields by name, not by position. Fields: the
    -- estimator, the raw reads, the written command (`out_*`), the learnt
    -- pedal stops and the goal fields the one law's state carries.
    local line = string.format(
        "t=%.3f v_n=%.3f v_u=%.3f v_e=%.3f a_f=%.4f a_r=%.4f a_u=%.4f vg=%.3f vgf=%.3f vgr=%.3f "
        .. "phidot=%.3f thetadot=%.3f psidot=%.3f ball=%.4f lambda=%.3f "
        .. "vec_n=%s vec_u=%s vec_e=%s au_x=%s au_y=%s au_z=%s aoa=%s aoss=%s "
        .. "mode=%s bank=%.3f pitch=%.3f "
        .. "out_pitch=%s out_roll=%s out_pedals=%s out_collective=%s "
        .. "phi_bar=%.3f bank_hold=%s eng40=%s eng41=%s eng838=%s eng839=%s rot42=%s rot845=%s "
        .. "h_ref=%s p_ceil+=%s p_ceil-=%s pedal_binding=%s terrain_return=%s "
        .. "floor_binding=%s ias=%s terrain_binding=%s "
        .. "alt_goal_m=%s alt_ref=%s speed_goal=%s tf_mode=%s tf_offset=%s",
        t, est.v.n, est.v.u, est.v.e, est.a.f, est.a.r, est.a.u, est.v_g, est.v_g_f, est.v_g_r,
        est.euler.phi_dot, est.euler.theta_dot, est.euler.psi_dot, est.ball, est.lambda,
        tostring(raw.vec_n), tostring(raw.vec_u), tostring(raw.vec_e),
        tostring(raw.accel_units_x), tostring(raw.accel_units_y), tostring(raw.accel_units_z),
        tostring(raw.aoa), tostring(raw.aoss),
        tostring(mode), raw.phi_deg, raw.theta_deg,
        tostring(c.pitch), tostring(c.roll), tostring(c.pedals), tostring(c.collective),
        est.phi_bar, tostring(l.bank_hold_deg),
        tostring(raw.eng_rpm_40), tostring(raw.eng_rpm_41),
        tostring(raw.eng_rpm_838), tostring(raw.eng_rpm_839),
        tostring(raw.rotor_rpm_42), tostring(raw.rotor_rpm_845),
        tostring(l.h_ref),
        -- The two learnt pedal stops, read off module state directly (same
        -- posture `trace_write_bias` has for `fc_write_bias`).
        tostring(fc_pedal_ceiling.positive), tostring(fc_pedal_ceiling.negative),
        tostring(l.pedal_binding), tostring(l.terrain_return), tostring(l.floor_binding),
        tostring(l.measured_ias_kmh), tostring(l.terrain_binding),
        tostring(l.alt_goal_m), tostring(l.alt_goal_ref), tostring(l.speed_goal_mps),
        tostring(l.tf_mode), tostring(l.tf_offset))
    -- `law=one` while he flies (`nil` with none; older logs also say
    -- `rules`), the last frame's dt and the frames since the previous line
    -- (the frame rate), the measured speeds and heights, body rates
    -- (deg/s, `pb` roll, `qb` pitch, `rb` yaw, heading-increasing
    -- positive), the cockpit position of the seat being flown in the
    -- command domain (`ck_*`, beside the written `out_*` above), the
    -- estimator's added signals (`flight_signals.lua`), and the
    -- written-step aid's phase, axis and step. A missing or non-finite
    -- value prints `nil`.
    local function num(v)
        return law_is_finite(v) and string.format("%.4f", v) or "nil"
    end
    local sig = est.sig or {}
    local ctl = sig.ctl or {}
    local sa_phase, sa_axis, sa_off = "nil", "nil", "nil"
    if law ~= nil and flight_step_aid ~= nil and flight_step_aid.trace_fields ~= nil then
        sa_phase, sa_axis, sa_off = flight_step_aid.trace_fields()
    end
    local ang_ok = raw.ang_ok == true
    line = line .. " " .. string.format(
        "law=%s fdt=%s nfr=%s m_ias=%s m_tas=%s m_agl=%s m_alt=%s psi=%s pb=%s qb=%s rb=%s "
        .. "ck_p=%s ck_r=%s ck_c=%s ck_y=%s "
        .. "qd=%s pd=%s rd=%s au_lift=%s n_hat=%s aoa_hat=%s "
        .. "cf_p=%s cf_r=%s cf_c=%s cf_y=%s rpm=%s rpm_rate=%s eng=%s "
        .. "sa=%s sa_axis=%s sa_off=%s",
        law ~= nil and "one" or "nil", num(est.frame_dt), tostring(est.trace_frames),
        num(raw.m_ias), num(raw.m_tas), num(raw.m_agl),
        raw.pos_valid and num(raw.pos_u) or "nil", num(raw.psi_deg),
        ang_ok and num(raw.p_deg_s) or "nil", ang_ok and num(raw.q_deg_s) or "nil",
        ang_ok and num(raw.r_deg_s) or "nil",
        num(raw.ctl_pitch), num(raw.ctl_roll), num(raw.ctl_collective), num(raw.ctl_pedals),
        num(sig.q_dot), num(sig.p_dot), num(sig.r_dot), num(sig.a_u_lift),
        num(sig.load), num(sig.aoa),
        num(ctl.pitch), num(ctl.roll), num(ctl.collective), num(ctl.pedals),
        num(sig.rpm), num(sig.rpm_rate), num(sig.eng),
        tostring(sa_phase), tostring(sa_axis), tostring(sa_off))
    -- Appended at the END while the one law flies: its own fields
    -- (`flight_law_one.trace_fields`).
    if law ~= nil and flight_law_one ~= nil
        and type(flight_law_one.trace_fields) == "function"
    then
        local ok, fields = pcall(flight_law_one.trace_fields, law)
        if ok and type(fields) == "string" then
            line = line .. " " .. fields
        end
    end
    -- BL-21 stage 2f review, point 7: the SAU lamp's own raw reading and
    -- its brightness knob, appended ONLY for an aircraft whose profile
    -- names `sau_loss_arg` (the Mi-8) -- the Mi-24P's line (no such
    -- field) is unchanged, byte for byte, from before this.
    if SAU_LOSS_ARG ~= nil then
        local bright = SAU_BRIGHTNESS_ARG ~= nil
            and safe_call(function() return GetDevice(0):get_argument_value(SAU_BRIGHTNESS_ARG) end)
            or nil
        line = line .. " " .. string.format(
            "sau_lamp=%s sau_bright=%s", num(read_sau_lamp_raw()), num(bright))
    end
    -- The same rule for the torque gauge: its read, its lamp, the boxed
    -- value and latched lamp the law uses, and the law's torque line.
    if TORQUE ~= nil then
        line = line .. " " .. string.format(
            "tq=%s tq_lamp=%s tq_hat=%s tq_lit=%s ol_line_tq=%s",
            num(raw.torque_pct), num(raw.torque_lamp), num(sig.torque), tostring(sig.tq_lit),
            num(l.dbg_lines and l.dbg_lines.torque))
    end
    if AP_MASTER ~= nil then
        line = line .. " ap_master=" .. tostring(ap_reads_on())
    end
    return line
end

-- Runs one estimator step. `raw` is `read_estimator_raw`'s own table --
-- this function makes no `LoGet*` call of its own. Mutates `est` in place
-- (header above) and returns whether a step actually ran -- `false` only
-- when the reset/priming branch itself decided there is nothing yet to
-- compute from (never in practice, since the caller only invokes this
-- when `est_due` already said yes, but kept as an honest return value).
local function est_sample(est, t, raw, profile)
    local dt_since_last = nil
    if est.sample_t ~= nil then
        dt_since_last = t - est.sample_t
    end
    -- Reset/priming: a pause/stall gap, a clock that went backwards, or
    -- the very first sample re-primes every ring from here rather than
    -- differencing across the gap -- "a stall must never produce an
    -- acceleration spike."
    if dt_since_last == nil or dt_since_last > DT_CAP or dt_since_last < 0 then
        est_reset(est)
    end
    est.sample_t = t
    est.last_law_t = t

    local selected_n, selected_u, selected_e
    if profile.velocity_source == "vector" and raw.vec_n ~= nil then
        selected_n = est_ring_update_mean(est.rings.vec_n, t, raw.vec_n, profile.w_v_s)
        selected_u = est_ring_update_mean(est.rings.vec_u, t, raw.vec_u, profile.w_v_s)
        selected_e = est_ring_update_mean(est.rings.vec_e, t, raw.vec_e, profile.w_v_s)
        if FLIGHT_TRACE_ENABLED and raw.pos_valid ~= false then
            est.v_unselected.n = est_ring_update_slope(est.rings.pos_n, t, raw.pos_n, profile.w_v_s)
            est.v_unselected.u = est_ring_update_slope(est.rings.pos_u, t, raw.pos_u, profile.w_v_s)
            est.v_unselected.e = est_ring_update_slope(est.rings.pos_e, t, raw.pos_e, profile.w_v_s)
        end
    elseif raw.pos_valid == false then
        -- `LoGetSelfData` failing (aircraft destroyed/unloaded) must
        -- never push its `0.0, 0.0, 0.0` fallback into a ring that holds
        -- real position history -- that reads as a multi-million-m/s^2
        -- `a_f` once the aircraft is gone. Hold `est.v` and skip the ring
        -- entirely (same posture as the duplicate-timestamp case below,
        -- one level earlier: "not known this frame", not "the position is
        -- exactly zero").
        selected_n, selected_u, selected_e = est.v.n, est.v.u, est.v.e
    else
        -- Push first, then only accept the slope once the ring has
        -- actually spanned `w_v_s` -- two samples a frame apart (just
        -- re-primed, or mission start) or two samples sharing one
        -- timestamp (`est_ring_slope`'s own `denom == 0.0` guard) both
        -- give a slope of 0.0 that is not a measured "velocity is zero",
        -- it is "not known yet". Holding `est.v` at its last value instead
        -- of overwriting it with that 0.0 keeps a lone bad/degenerate
        -- sample from reading as a real velocity discontinuity one `w_a_s`
        -- window later.
        est_ring_push(est.rings.pos_n, t, raw.pos_n, profile.w_v_s)
        est_ring_push(est.rings.pos_u, t, raw.pos_u, profile.w_v_s)
        est_ring_push(est.rings.pos_e, t, raw.pos_e, profile.w_v_s)
        if est_ring_primed(est.rings.pos_n) then
            selected_n = est_ring_slope(est.rings.pos_n)
            selected_u = est_ring_slope(est.rings.pos_u)
            selected_e = est_ring_slope(est.rings.pos_e)
        elseif raw.vec_n ~= nil then
            -- While the position ring is still priming (mission start, or
            -- just after a reset), holding at the last value is right for
            -- a *resumed* estimator but wrong for the very first one --
            -- there is no last value, so held-at-0 reads as a fabricated
            -- velocity and the first real sample a step later becomes an
            -- acceleration spike (350-700 m/s^2 at t=0).
            -- `LoGetVectorVelocity` needs no differentiation and bridges
            -- exactly this gap when it is being read this frame (trace on,
            -- or `velocity_source == "vector"`). Still falls through to
            -- held-at-last when it is not (trace off, default profile): a
            -- narrower, documented residual rather than a silent one.
            selected_n, selected_u, selected_e = raw.vec_n, raw.vec_u, raw.vec_e
        else
            selected_n, selected_u, selected_e = est.v.n, est.v.u, est.v.e
        end
        if FLIGHT_TRACE_ENABLED and raw.vec_n ~= nil then
            est.v_unselected.n = est_ring_update_mean(est.rings.vec_n, t, raw.vec_n, profile.w_v_s)
            est.v_unselected.u = est_ring_update_mean(est.rings.vec_u, t, raw.vec_u, profile.w_v_s)
            est.v_unselected.e = est_ring_update_mean(est.rings.vec_e, t, raw.vec_e, profile.w_v_s)
        end
    end
    est.v.n = selected_n
    est.v.u = selected_u
    est.v.e = selected_e

    est.v_g = math.sqrt(est.v.n * est.v.n + est.v.e * est.v.e)
    local psi_rad = math.rad(raw.psi_deg)
    local sin_psi, cos_psi = math.sin(psi_rad), math.cos(psi_rad)
    est.v_g_f = est.v.n * cos_psi + est.v.e * sin_psi
    est.v_g_r = -est.v.n * sin_psi + est.v.e * cos_psi

    -- Acceleration: least-squares slope of `v` over `w_a_s`, then one
    -- more running mean over `w_a2_s`. `a_u` is the slope of `v_u`
    -- directly -- no gravity, no body frame, so it reads zero in a level
    -- turn exactly as the altimeter says. Same "withhold until primed"
    -- guard as the position-velocity ring above, one stage further down:
    -- the acceleration ring needs its own span before its slope is
    -- trusted (e.g. right after `est_reset`, where it starts over empty).
    est_ring_push(est.rings.acc1_n, t, est.v.n, profile.w_a_s)
    est_ring_push(est.rings.acc1_u, t, est.v.u, profile.w_a_s)
    est_ring_push(est.rings.acc1_e, t, est.v.e, profile.w_a_s)
    local accel_ring_primed = est_ring_primed(est.rings.acc1_n)
    if accel_ring_primed then
        local a1_n = est_ring_slope(est.rings.acc1_n)
        local a1_u = est_ring_slope(est.rings.acc1_u)
        local a1_e = est_ring_slope(est.rings.acc1_e)
        est.a.n = est_ring_update_mean(est.rings.acc2_n, t, a1_n, profile.w_a2_s)
        est.a.u = est_ring_update_mean(est.rings.acc2_u, t, a1_u, profile.w_a2_s)
        est.a.e = est_ring_update_mean(est.rings.acc2_e, t, a1_e, profile.w_a2_s)
    end
    est.a.f = est.a.n * cos_psi + est.a.e * sin_psi
    est.a.r = -est.a.n * sin_psi + est.a.e * cos_psi

    -- The averaged bank (`raw.phi_deg`), same running-mean mechanism every
    -- other smoothed channel here uses, reusing `w_v_s`.
    est.phi_bar = est_ring_update_mean(est.rings.bank, t, raw.phi_deg, profile.w_v_s)
    -- "Primed" once the acceleration ring itself has a real window; that
    -- implies the velocity ring upstream primed too (the acceleration
    -- ring is pushed from `est.v`, never raw position/vector samples
    -- directly), so this one flag covers both.
    est.primed = accel_ring_primed

    local phi_dot, theta_dot, psi_dot = est_euler_rates(
        raw.p_deg_s, raw.q_deg_s, raw.r_deg_s, raw.phi_deg, raw.theta_deg)
    est.euler.phi_dot = phi_dot
    est.euler.theta_dot = theta_dot
    est.euler.psi_dot = psi_dot

    est.ball = est_ring_update_mean(est.rings.ball, t, raw.ball_raw or profile.ball_centre, profile.w_b)

    -- The hover/forward blend, from the profile's own
    -- `lambda_hover_kmh`/`lambda_forward_kmh` breakpoints, on `est.v_g_f`
    -- (forward ground speed only), not `est.v_g` (the full vector): a
    -- sideways slide can keep total ground speed above 76 km/h while the
    -- aircraft slides backwards, so lambda would never leave 1.0 and the
    -- hover yaw-rate loop/all-speed damper would never engage in the one
    -- case that needs them. A reversed-flight `v_g_f` is negative, so
    -- `law_lambda`'s own clamp floors lambda at 0 (full hover law) rather
    -- than letting a negative speed read as "fast forward."
    est.lambda = law_lambda(est.v_g_f, profile)

    -- The one law's signals (`flight_signals.lua`, its header lists
    -- them). Nothing above reads them, so a missing or failing module
    -- costs those signals only.
    if flight_signals ~= nil then
        safe_call(function()
            if est.sig == nil then
                est.sig = flight_signals.new()
            end
            flight_signals.sample(est.sig, t, raw, profile.one_law)
        end)
    end

    return true
end

-- `heading_ref_to_true`/`heading_ref_from_true` -- thin call-throughs to
-- `flight_desired.lua`'s own conversion (that module owns `HEADING_REF`,
-- section 1: "Lua owns the choice"). A missing `flight_desired` (load
-- failure) or a missing/non-finite input is a no-op pass-through --
-- never a reason to crash the law.
local function heading_ref_to_true(ref_heading_deg, measured_true_deg)
    if flight_desired == nil or type(ref_heading_deg) ~= "number" then
        return ref_heading_deg
    end
    local converted = safe_call(
        function() return flight_desired.to_true_heading(ref_heading_deg, measured_true_deg) end)
    if type(converted) ~= "number" then
        return ref_heading_deg
    end
    return converted
end

local function heading_ref_from_true(true_heading_deg, measured_true_deg)
    if flight_desired == nil or type(true_heading_deg) ~= "number" then
        return true_heading_deg
    end
    local converted = safe_call(
        function() return flight_desired.from_true_heading(true_heading_deg, measured_true_deg) end)
    if type(converted) ~= "number" then
        return true_heading_deg
    end
    return converted
end

-- A break's roll-out, a pure function over an explicit state table (no
-- module local, same posture as every other `law_*` function in this
-- file). The goal becomes the stopping height above ground -- the take's
-- own formula (`law_stopping_height`), never under the floor in force --
-- so the plan levels off where the sink he has stops rather than climbing
-- back to the entry height; the speed goal stands, untouched here.
-- Carried by `law_apply_goal`, the same mechanism an ordinary altitude
-- command uses, so the height plan itself is kept, only its goal moves.
-- Missing or non-finite `h` or `w`: no height is written, the goal stands
-- (`state` returned unchanged). The caller decides WHEN to call this (the
-- "still the break's own" check, `fc_break_stamp_alt ==
-- fc_applied_stamp_alt`) and writes the result to `flight_desired`; this
-- function only computes the goal.
local function law_break_roll_out(state, measured, limits, profile)
    local h, w = measured.h_m, measured.w_mps
    if not (law_is_finite(h) and law_is_finite(w)) then
        return state
    end
    local stopping = law_stopping_height(h, w, profile.alt_accel_cap_mps2)
    local floor_m = limits.floor_agl_m
    local alt_m = law_is_finite(floor_m) and math.max(stopping, floor_m) or stopping
    return law_apply_goal(state, { alt_m = alt_m, alt_ref = "agl" }, limits, profile)
end

-- The seam's own call to `law_break_roll_out` above: gated on "still the
-- break's own" (`fc_break_stamp_alt` still equals `fc_applied_stamp_alt`,
-- i.e. no height was spoken during the break). Writes the result to both `fc_law` and
-- `flight_desired`, in the same frame, stamp taken as applied; clears
-- `fc_break_stamp_alt` either way, since the break is ending regardless
-- of whether the re-aim itself fires.
local function seam_break_roll_out(measured)
    if fc_law == nil then
        return
    end
    local still_ours = fc_break_stamp_alt ~= nil and fc_break_stamp_alt == fc_applied_stamp_alt
    fc_break_stamp_alt = nil
    if not still_ours then
        return
    end
    local next_state = law_break_roll_out(fc_law, measured, fc_limits, flight_profile.ACTIVE)
    if next_state.alt_goal_m == fc_law.alt_goal_m then
        return
    end
    fc_law = next_state
    safe_call(function()
        flight_desired.write_internal({ alt_m = fc_law.alt_goal_m, alt_ref = "agl" })
    end)
    local written = safe_call(flight_desired.get)
    if type(written) == "table" then
        fc_applied_stamp_alt = written.stamp_alt
    end
end

-- Mode 1 applies desired by stamp. Called once every active, non-paused,
-- non-just-took frame (`run_active_frame` below): reads
-- `flight_desired.get()` and applies, via `law_apply_goal`, only the parts
-- whose stamp changed since this module last applied them -- "latest
-- wins" by construction, since a newer numbered request always carries a
-- higher stamp than whatever this module last saw. `measured_true_deg` is
-- this frame's own measured heading (`read_measured()`'s `psi_deg`),
-- reused rather than re-read, for the heading-reference conversion.
-- `ias_now_kmh` is the break's speed-goal fallback; `measured` (full)
-- feeds the break's roll-out (`h_m`/`w_mps`).
local function apply_desired_changes_to_law(measured_true_deg, ias_now_kmh, measured)
    if flight_desired == nil or fc_law == nil then
        return
    end
    local desired = safe_call(flight_desired.get)
    if type(desired) ~= "table" then
        return
    end
    local goal = {}
    local changed = false
    if desired.stamp_hdg ~= fc_applied_stamp_hdg then
        fc_applied_stamp_hdg = desired.stamp_hdg
        changed = true
        if desired.hdg_mode == "turn" then
            goal.turn = (desired.turn_dir == nil) and 0 or desired.turn_dir
        elseif desired.hdg_mode == "heading" and type(desired.heading_deg) == "number" then
            goal.heading_deg = heading_ref_to_true(desired.heading_deg, measured_true_deg)
            goal.turn_rate_deg_s = desired.turn_rate_deg_s
        end
    end
    if desired.stamp_alt ~= fc_applied_stamp_alt then
        fc_applied_stamp_alt = desired.stamp_alt
        if type(desired.alt_m) == "number" then
            changed = true
            goal.alt_m = desired.alt_m
            goal.alt_ref = desired.alt_ref
        end
    end
    if desired.stamp_spd ~= fc_applied_stamp_spd then
        fc_applied_stamp_spd = desired.stamp_spd
        if type(desired.ias_kmh) == "number" then
            changed = true
            goal.ias_kmh = desired.ias_kmh
        end
    end
    -- The hover part (BL-B144): a slide or "hold", and a move up or down
    -- (or its end, `hover_v` nil with its stamp new).
    if desired.stamp_hover_h ~= fc_applied_stamp_hover.h then
        fc_applied_stamp_hover.h = desired.stamp_hover_h
        if type(desired.hover_h) == "string" then
            changed = true
            goal.hover_h = desired.hover_h
            goal.hover_kmh = desired.hover_kmh
        end
    end
    if desired.stamp_hover_v ~= fc_applied_stamp_hover.v then
        fc_applied_stamp_hover.v = desired.stamp_hover_v
        if desired.stamp_hover_v ~= nil then
            changed = true
            goal.hover_v_set = true
            goal.hover_v = desired.hover_v
            goal.hover_mps = desired.hover_mps
            goal.hover_stop_m = desired.hover_stop_m
        end
    end
    if not changed then
        return
    end
    -- This frame's own ASL-AGL offset, read only by the hover channel's
    -- own ending logic in `law_apply_goal` (a move's barometric reference
    -- reversion, a resulting speed goal above the hover boundary) --
    -- harmless on every other goal, which never reads it.
    if law_is_finite(measured.h_m) and measured.h_valid ~= false
        and law_is_finite(measured.asl_m) and measured.asl_valid ~= false
    then
        goal.asl_agl_offset = measured.asl_m - measured.h_m
    end
    -- A break (the one goal with a turn rate) brings a height and a speed
    -- goal of its own (`law_break_goal`). They are written to the desired
    -- state on the same frame, so "speed up", "descend 30" and a park/unpark
    -- step from what he flies, and their stamps are taken as applied here, so
    -- the next frame does not apply them again.
    if goal.turn_rate_deg_s ~= nil then
        local full = law_break_goal(fc_law, goal, fc_limits, flight_profile.ACTIVE, ias_now_kmh)
        local added_alt = goal.alt_m == nil and full.alt_m ~= nil
        local added_spd = goal.ias_kmh == nil and full.ias_kmh ~= nil
        goal = full
        if added_alt or added_spd then
            safe_call(function()
                flight_desired.write_internal({
                    alt_m = added_alt and full.alt_m or nil,
                    alt_ref = added_alt and full.alt_ref or nil,
                    ias_kmh = added_spd and full.ias_kmh or nil,
                })
            end)
            local written = safe_call(flight_desired.get)
            if type(written) == "table" then
                if added_alt then
                    fc_applied_stamp_alt = written.stamp_alt
                    -- The height the break itself wrote; a break called
                    -- during a break takes the height he has now the same
                    -- way, never climbing back to an earlier one.
                    fc_break_stamp_alt = written.stamp_alt
                end
                if added_spd then fc_applied_stamp_spd = written.stamp_spd end
            end
        end
    end
    -- A heading or turn command ends a standing break the same way the
    -- in-band settle does (below) -- unless this same command is itself a
    -- break (`goal.turn_rate_deg_s` set), which takes the height he has
    -- now via the branch above instead. Read before `law_apply_goal`
    -- clears `rate_override_deg_s`.
    local break_ending_by_command = fc_law.rate_override_deg_s ~= nil
        and (goal.turn ~= nil or goal.heading_deg ~= nil) and goal.turn_rate_deg_s == nil
    fc_law = law_apply_goal(fc_law, goal, fc_limits, flight_profile.ACTIVE)
    if break_ending_by_command then
        seam_break_roll_out(measured)
    end
end

-- The take seed, built from `flight_desired.get()`. Two shapes:
--
-- - **Unpark** (`fc_take_origin == "unpark"`): carries every part
--   `desired` holds, converted to true heading, speed clamped to
--   `fc_limits` since mode 1 cannot fly every value mode 2 can hold --
--   `desired` itself stays exact, only the seed is clamped. A standing
--   break (`turn_rate_deg_s`/`turn_style ~= "normal"`) is layered on top
--   by the caller via a second `law_apply_goal`, since `law_init_at_take`
--   has no rate-override field of its own.
-- - **Voice take**: the ordinary bank-based/stopping-height/measured
--   defaults (`law_init_at_take`'s own fallback, `seed` fields left `nil`)
--   for every part, **except** one `desired` stamped strictly after this
--   take's own `seq` (`take_seq`) -- a command given in the same breath as
--   "you have controls" survives the seed.
local function build_take_seed(measured_true_deg)
    if flight_desired == nil then
        return nil
    end
    local desired = safe_call(flight_desired.get)
    if type(desired) ~= "table" then
        return nil
    end
    local seed = {}
    if fc_take_origin == "unpark" then
        if desired.hdg_mode == "heading" and type(desired.heading_deg) == "number" then
            seed.heading_deg = heading_ref_to_true(desired.heading_deg, measured_true_deg)
        end
        if type(desired.alt_m) == "number" then
            -- No floor clamp: a mode-2 height is carried as given, no jump
            -- at the unpark ("allow player to command any altitude and
            -- then accept it"). `F_eff` follows the carried goal the very
            -- next step, the same way it follows any other altitude goal.
            seed.alt_m = desired.alt_m
            seed.alt_ref = (desired.alt_ref == "baro") and "B" or "R"
        end
        if type(desired.ias_kmh) == "number" then
            -- Only the ceiling clamp, mirroring `belief.flight_control.
            -- clamp_speed`'s own `[0, max_ias_kmh]` range; no lower bound.
            seed.speed_kmh = desired.ias_kmh
            if seed.speed_kmh > fc_limits.max_ias_kmh then
                seed.speed_kmh = fc_limits.max_ias_kmh
            end
        end
        return seed, desired
    end
    local take_seq = fc_take_seq
    if take_seq == nil then
        return seed, desired
    end
    if desired.stamp_hdg ~= nil and desired.stamp_hdg > take_seq
        and desired.hdg_mode == "heading" and type(desired.heading_deg) == "number"
    then
        seed.heading_deg = heading_ref_to_true(desired.heading_deg, measured_true_deg)
    end
    if desired.stamp_alt ~= nil and desired.stamp_alt > take_seq
        and type(desired.alt_m) == "number"
    then
        seed.alt_m = desired.alt_m
        seed.alt_ref = (desired.alt_ref == "baro") and "B" or "R"
    end
    if desired.stamp_spd ~= nil and desired.stamp_spd > take_seq
        and type(desired.ias_kmh) == "number"
    then
        seed.speed_kmh = desired.ias_kmh
    end
    return seed, desired
end

-- `handle_flight_lease_command`'s own bounds check (`limits` travels only
-- on the unnumbered lease) -- every field present in `data`'s own
-- `limits`-shaped top level is bounds-checked against `FC_LIMIT_BOUNDS`;
-- an out-of-bounds value rejects the WHOLE message (never a partial
-- apply), a field the message omits keeps its previous value rather than
-- reverting to the startup default. Returns `true` on success (and has
-- already applied `fc_limits`), `false` on a rejected message (and has
-- applied nothing).
local function apply_limits_bounds_checked(data, log_label)
    local new_limits = {}
    for key, bound in pairs(FC_LIMIT_BOUNDS) do
        local v = extract_json_number_field(data, key)
        if v ~= nil then
            if v < bound.lo or v > bound.hi then
                debug_log("rejecting " .. log_label .. " message: limits." .. key .. " out of bounds")
                return false
            end
            new_limits[key] = v
        end
    end
    for key, v in pairs(new_limits) do
        fc_limits[key] = v
    end
    return true
end

-- `{"op":"flight_lease","epoch":E,"limits":{...}}`, unnumbered (no `seq`,
-- never rejected as stale) and sent every poll while body-layer is up --
-- refreshes `fc_arm_last_t` (the self-arm freshness clock,
-- `run_flight_control`'s own self-arm branches above) and carries the
-- `limits` block, the only wire message on this module that does (the
-- numbered `flight` op carries goal/handover fields only). `epoch` is
-- accepted but not gated on -- carried so a gate can be added without a
-- wire reshape.
local function handle_flight_lease_command(data, t)
    -- An out-of-bounds `limits` field rejects the WHOLE message, including
    -- the freshness refresh below -- a malformed lease must not be allowed
    -- to keep the self-arm window open regardless of what it actually
    -- asked for.
    if not apply_limits_bounds_checked(data, "flight_lease") then
        return
    end
    -- The `terrain` relay field is validated on its own -- a
    -- bad/absent/empty one drops terrain only, never the lease or its
    -- limits (the whole-message-reject posture above is deliberately NOT
    -- extended to this field).
    parse_terrain_relay(extract_json_raw_string_field(data, "terrain", 4096), t)
    fc_arm_last_t = t
end

-- Called from `flight_desired.handle_flight_command`'s own `kind ==
-- "take"` branch. Returns one of: `"accepted_active"` (already flying
-- mode 1, idempotent -- acked immediately), `"pending"` (off -> taking,
-- not yet resolved -- the caller defers the ack until
-- `flight_desired.tick` sees this module report `active`), or
-- `{refused = <reason>}` (a closed-vocabulary reason, acked immediately,
-- nothing changed).
-- `until_t` is the request's own deadline.
local function request_take(seq, t, until_t)
    if fc_mode == "active" then
        fc_take_seq = seq
        return "accepted_active"
    end
    if fc_mode == "taking" then
        -- The first request's seq stays: a goal accepted since is this
        -- take's (`build_take_seed`).
        fc_ap.until_t = until_t
        return "pending"
    end
    if fc_mode ~= "off" then
        -- `armed` (flying mode 2) -- "you have controls" said while he
        -- already has them through the overlay does not fit this table;
        -- body-layer's own gate is expected to catch this first ("Unable,
        -- AI overlay."), this is the defensive fallback.
        return { refused = "wrong_mode" }
    end
    -- A voice take re-checks its preconditions itself, reusing
    -- `check_unpark_preconditions` (the same function the unpark-take
    -- branch below calls). A refusal changes nothing (`fc_mode` stays
    -- `off`) -- an unable never writes the desired state.
    -- `fc_refuse_cause` keeps the specific diagnostic (`"on_ground"`) on
    -- the status line even though the ack itself always says the
    -- closed-vocabulary `"precondition"`.
    local ok, cause = check_unpark_preconditions()
    if not ok then
        fc_release_reason = "refused"
        fc_refuse_cause = cause
        return { refused = "precondition" }
    end
    fc_mode = "taking"
    fc_ap.until_t, fc_ap.wait_t = until_t, nil
    fc_pending_take_seq = seq
    fc_take_origin = "voice"
    return "pending"
end

-- `kind == "release"`'s own call-through. Returns `"accepted"` or
-- `{refused = <reason>}`.
local function request_release(seq)
    if fc_mode == "armed" then
        return { refused = "wrong_mode" }
    end
    if fc_mode ~= "active" and fc_mode ~= "taking" then
        return { refused = "not_flying" }
    end
    fc_mode = "off"
    fc_captured = {}
    fc_release_reason = "stop"
    fc_refuse_cause = nil
    fc_pending_take_seq = nil
    fc_take_seq = nil
    -- Same "no stale leak across a session boundary" reasoning as
    -- `on_stop`/the self-arm branches below.
    fc_last_stowed_pilot_capture = nil
    fc_law = nil
    fc_law_last_update_t = nil
    fc_law_deferred_last_frame = false
    fc_last_command = nil
    fc_applied_stamp_hdg = nil
    fc_applied_stamp_alt = nil
    fc_applied_stamp_spd = nil
    fc_applied_stamp_hover = { h = nil, v = nil }
    fc_break_stamp_alt = nil
    return "accepted"
end

-- One learning step of the write bias for `axis` (`fc_write_bias`'s own
-- comment). Observes `written - p_meas`, where `written` is last frame's
-- pre-wobble command (`fc_last_command`) and `p_meas = AXIS_SCALE[axis]
-- * arg + AXIS_OFFSET[axis]` is where the axis actually is, in the
-- command domain, on the live set (`active_read_seat`; never during a
-- cross-fade). Learns only once the written value has stayed within
-- `write_bias_settle_band` for `write_bias_settle_s` (longer than the
-- pedal's own ~0.25 s lag), so a moving command's lag is never mistaken
-- for an offset; never at a saturated write or arg, where the offset
-- relation cannot show. Slow (`write_bias_tau_s`, seconds) and bounded
-- (`write_bias_bound`). Never called for a `write_bias_fast_axes` member
-- (`fast_write_bias` below is that axis's whole estimator, pin and all).
local function learn_write_bias(axis, b, t, dt, profile)
    local written = fc_last_command and fc_last_command[axis]
    if written == nil then
        return b
    end
    local anchor = fc_write_bias_anchor[axis]
    if anchor == nil or math.abs(written - anchor.value) > profile.write_bias_settle_band then
        fc_write_bias_anchor[axis] = { value = written, t = t }
        return b
    end
    if (t - anchor.t) < profile.write_bias_settle_s or math.abs(written) >= 0.999 then
        return b
    end
    local seat = active_read_seat()
    if seat == nil then
        return b
    end
    local arg = read_axis(seat, axis)
    if type(arg) ~= "number" or arg ~= arg or math.abs(arg) >= 0.999 then
        return b
    end
    local observed = written - (AXIS_SCALE[axis] * arg + AXIS_OFFSET[axis])
    local k = math.min(1.0, dt / profile.write_bias_tau_s)
    return law_clamp(b + k * (observed - b), -profile.write_bias_bound, profile.write_bias_bound)
end

-- A `write_bias_fast_axes` member's own trim estimator (BL-21 stage 3):
-- the measured argument tracks `written` (`fc_last_command`, what is
-- actually sent, after rate limit, clamp and commit) through a first-
-- order lag of time constant `FAST_BIAS_TAU_S` (both real flights' own
-- fit), offset from it by the trim, a constant for the whole take:
--   p_arg(t) = lag(written)(t) - trim
-- where `lag` starts from the take's own captured argument
-- (`fc_write_bias_fast_pin`, the same value `p_arg` itself starts at, by
-- construction). `samples.lag` runs that identical filter on `written`
-- alone, from the same start, every frame of the take, pinned or not --
-- so `samples.lag - p_arg = trim * (1 - exp(-elapsed/tau))` exactly,
-- for ANY `written` history, including one this very estimator fed
-- back into (a later bias this function itself chose does not corrupt
-- an earlier or later estimate: `lag` and the real argument answer to
-- the identical signal, and their difference stays the trim regardless
-- -- bench, `test_a_live_committed_bias_does_not_corrupt_its_own_
-- estimate`). Dividing by that factor recovers the trim directly; the
-- numerator is lightly smoothed first (`FAST_BIAS_SMOOTH_TAU_S`), since
-- dividing amplifies whatever noise is left in it, and the factor
-- itself is computed `FAST_BIAS_FACTOR_LEAD_S` ahead of the take and
-- floored (`FAST_BIAS_FACTOR_FLOOR`) -- the take's own real instant is
-- never exactly the frame this estimator first learns of it (both real
-- flights read already part-settled on the very first active-stretch
-- sample), so treating `elapsed_take` as an underestimate, not an exact
-- value, keeps that early uncertainty from being inverted into a wild
-- one-sample estimate. A missing/saturated/cross-fade reading simply
-- skips this frame's update; `lag` still runs (it needs no argument
-- reading).
--
-- Returns the current estimate, or `nil` before a single usable reading
-- has arrived this take. `command_for` below hands back
-- (`handback_trim`) once the magnitude really exceeds `write_bias_bound`
-- -- covers a stick rate-limited over a long, genuinely mechanical
-- distance (never settling near the take's own small, real trims) --
-- and otherwise commits the estimate, pinned or not: a real mid-flight
-- trim change is absorbed by the same continuous tracking, not caught
-- by a separate check.
local FAST_BIAS_TAU_S = 0.1
local FAST_BIAS_SMOOTH_TAU_S = 0.05
local FAST_BIAS_FACTOR_LEAD_S = 0.02
local FAST_BIAS_FACTOR_FLOOR = 0.15
local function fast_write_bias(axis, t, dt, profile)
    if fc_write_bias_fast_take_t == nil then
        return nil
    end
    local samples = fc_write_bias_fast_samples[axis]
    if samples == nil then
        return nil
    end
    local written = fc_last_command and fc_last_command[axis]
    if written ~= nil then
        local k = math.min(1.0, dt / FAST_BIAS_TAU_S)
        samples.lag = samples.lag + k * (written - samples.lag)
    end
    local seat = active_read_seat()
    local arg = seat and read_axis(seat, axis)
    if type(arg) == "number" and arg == arg and math.abs(arg) < 0.999 then
        local p_arg = AXIS_SCALE[axis] * arg + AXIS_OFFSET[axis]
        local diff = samples.lag - p_arg
        if samples.diff == nil then
            samples.diff = diff
        else
            local ks = math.min(1.0, dt / FAST_BIAS_SMOOTH_TAU_S)
            samples.diff = samples.diff + ks * (diff - samples.diff)
        end
    end
    if samples.diff == nil then
        return nil
    end
    local elapsed_take = t - fc_write_bias_fast_take_t
    local factor = 1.0 - math.exp(-(elapsed_take + FAST_BIAS_FACTOR_LEAD_S) / FAST_BIAS_TAU_S)
    return samples.diff / math.max(factor, FAST_BIAS_FACTOR_FLOOR)
end

-- The "at the real stop?" gate that decides whether this frame's pedal
-- sample updates the live-corrected ceiling (`fc_pedal_ceiling`) rather
-- than the ordinary write bias. `p_meas`, `intended` (the law's pedal,
-- pre-bias) and `fc_pedal_ceiling` are all law domain (see
-- `law_pedal_margin`), so no bias term belongs here.
--
-- Evidence of a pin: the pedal must be short of what the law intends,
-- outward, by more than `write_bias_settle_band` -- commanded more than he
-- got. Near the belief alone is not a stop: a steady unpinned pedal just
-- under it would walk the belief down.
--
-- Reuses `fc_write_bias_anchor`'s own settle mechanism against the SAME
-- anchor key (one anchor per axis is enough since the two learners are
-- mutually exclusive per frame).
local function pedal_ceiling_gate(p_meas, intended, t, profile)
    local ceiling_positive = fc_pedal_ceiling.positive
        or profile.pedal_ceiling_seed_positive
    local ceiling_negative = fc_pedal_ceiling.negative
        or profile.pedal_ceiling_seed_negative
    local ceiling = p_meas >= 0.0 and ceiling_positive or math.abs(ceiling_negative)
    if math.abs(p_meas) < (ceiling - profile.pedal_ceiling_margin) then
        return false
    end
    if not law_is_finite(intended) then
        return false
    end
    local shortfall = intended - p_meas
    if p_meas < 0.0 then
        shortfall = -shortfall
    end
    if shortfall <= profile.write_bias_settle_band then
        return false
    end
    local written = fc_last_command and fc_last_command.pedals
    if written == nil then
        return false
    end
    local anchor = fc_write_bias_anchor.pedals
    if anchor == nil or math.abs(written - anchor.value) > profile.write_bias_settle_band then
        fc_write_bias_anchor.pedals = { value = written, t = t }
        return false
    end
    return (t - anchor.t) >= profile.write_bias_settle_s
end

-- One learning step of the live-corrected pedal ceiling: bounded EMA
-- toward the observed physical pin `p_meas`, same shape `learn_write_
-- bias` already uses for the write-bias relation, slower (`pedal_
-- ceiling_tau_s` vs `write_bias_tau_s`) and bounded separately (`pedal_
-- ceiling_bound_lo`/`_hi`). Mutates `fc_pedal_ceiling` directly (module
-- state, same posture as `fc_write_bias` itself).
local function learn_pedal_ceiling(p_meas, dt, profile)
    local k = math.min(1.0, dt / profile.pedal_ceiling_tau_s)
    if p_meas >= 0.0 then
        local cur = fc_pedal_ceiling.positive
        or profile.pedal_ceiling_seed_positive
        fc_pedal_ceiling.positive = law_clamp(
            cur + k * (p_meas - cur),
            profile.pedal_ceiling_bound_lo, profile.pedal_ceiling_bound_hi)
    else
        local cur = math.abs(fc_pedal_ceiling.negative or profile.pedal_ceiling_seed_negative)
        local mag = math.abs(p_meas)
        fc_pedal_ceiling.negative = -law_clamp(
            cur + k * (mag - cur),
            profile.pedal_ceiling_bound_lo, profile.pedal_ceiling_bound_hi)
    end
end

-- The command actually written for a law output: the law's intended axis
-- positions (`law_outputs`, law domain) mapped to the command domain
-- (`law_domain`), plus the per-axis write bias. The law's own limits
-- (`pedal_limit_*`) therefore bound the *intended* position, not the
-- biased write; `write_outputs` still clamps the write to +-1. On a take
-- frame (`learn` false) the bias is applied but not learnt, so the first
-- write is `captured + bias` and the axis stays where it was.
--
-- The `pedals` axis is special-cased: a sample claimed by
-- `pedal_ceiling_gate` above updates the live ceiling instead of the
-- ordinary bias -- a non-saturated pin short of the physical stop must
-- never be misread as a write-bias drift.
--
-- A `write_bias_fast_axes` member still pending writes its take-time pin
-- (`fc_write_bias_fast_pin`) instead of `law output + bias`, decided
-- from `pending` as it stood at the *start* of this call -- so the frame
-- the hold duration (`write_bias_fast_hold_s`) passes still writes the
-- pin; the next frame is the first to write `law output + bias` with
-- it. `fast_write_bias` itself keeps estimating every frame regardless
-- of `pinned` -- the pin only ever controls what gets WRITTEN, never
-- whether the estimate runs.
--
-- An axis takes part when it has a `write_bias_seed` entry (the Mi-24P's
-- pedals) OR is a `write_bias_fast_axes` member (the Mi-8's pitch/roll)
-- -- the union, over the fixed four-axis list, rather than `pairs(seeds)`
-- alone, so a fast-only axis (no seed entry at all) is still visited.
-- For the Mi-24P (no `write_bias_fast_axes` table) this is exactly the
-- old `pairs(seeds)` iteration.
--
-- A `write_bias_fast_axes` member does NOT add the latest estimate to
-- the write every frame -- `fc_write_bias_fast_committed` holds the
-- value actually baked in, updated only when the law's own raw output
-- (pre-bias) actually moves this frame, or the estimate has drifted
-- from what is committed by more than `write_bias_fast_commit_eps` (a
-- trim change worth a movement of its own even with nothing else to
-- carry it). Between movements the write is therefore exactly as still
-- as the law's own held output. Any other axis (the Mi-24P's pedals) is
-- untouched: `fast_axes[axis]` is false, so it falls straight to the
-- original `command[axis] + b` every frame.
--
-- A fast axis hands back (`handback_trim`) the frame its estimate's
-- magnitude exceeds `write_bias_bound` -- a stick rate-limited over a
-- long, genuinely mechanical distance, never settling near the take's
-- own real trims -- without committing that estimate; the write stays
-- whatever it already was (the pin, if still pinned; otherwise the last
-- good commit), jolt-free.
local function command_for(law_out, t, dt, learn)
    local profile = flight_profile.ACTIVE
    local command = law_domain(law_out)
    local seeds = profile.write_bias_seed
    if type(seeds) ~= "table" then
        seeds = {}
    end
    local fast_axes = profile.write_bias_fast_axes
    if type(fast_axes) ~= "table" then
        fast_axes = {}
    end
    local commit_eps = profile.write_bias_fast_commit_eps or 0.01
    local hold_s = law_profile_num(profile.write_bias_fast_hold_s, 0.3)
    local trim_handback = nil
    for _, axis in ipairs({ "pitch", "roll", "pedals", "collective" }) do
        if command[axis] ~= nil and (seeds[axis] ~= nil or fast_axes[axis]) then
            local b = fc_write_bias[axis]
            if b == nil then
                b = seeds[axis] or 0.0
            end
            local pinned = fast_axes[axis] and fc_write_bias_fast_pending[axis]
            if learn and dt ~= nil and dt > 0.0 then
                local claimed_by_ceiling = false
                if axis == "pedals" then
                    local seat = active_read_seat()
                    local arg = seat and read_axis(seat, "pedals")
                    if type(arg) == "number" and arg == arg and math.abs(arg) < 0.999 then
                        local p_meas = AXIS_SCALE.pedals * arg + AXIS_OFFSET.pedals
                        if pedal_ceiling_gate(p_meas, command.pedals, t, profile) then
                            learn_pedal_ceiling(p_meas, dt, profile)
                            claimed_by_ceiling = true
                        end
                    end
                end
                if not claimed_by_ceiling then
                    if fast_axes[axis] then
                        local estimate = fast_write_bias(axis, t, dt, profile)
                        if estimate ~= nil then
                            if math.abs(estimate) > profile.write_bias_bound then
                                trim_handback = "handback_trim"
                            else
                                b = estimate
                            end
                        end
                        if pinned and (t - fc_write_bias_fast_take_t) >= hold_s then
                            fc_write_bias_fast_pending[axis] = nil
                        end
                    else
                        b = learn_write_bias(axis, b, t, dt, profile)
                    end
                end
            end
            fc_write_bias[axis] = b
            if pinned then
                command[axis] = fc_write_bias_fast_pin[axis]
                -- The pin's own written value already carries whatever
                -- `fast_write_bias` has estimated so far (`fc_write_
                -- bias_fast_pin` is fixed at the take, never this `b`)
                -- -- hold `committed` at `b` and drop `last_raw` so the
                -- first frame after unpinning always counts as a
                -- "movement" (releasing the pin IS the first real write
                -- of `law output + bias`, same posture as the comment
                -- above).
                fc_write_bias_fast_committed[axis] = b
                fc_write_bias_fast_last_raw[axis] = nil
            elseif fast_axes[axis] then
                local raw = command[axis]
                local last_raw = fc_write_bias_fast_last_raw[axis]
                local committed = fc_write_bias_fast_committed[axis]
                local moved = last_raw == nil or math.abs(raw - last_raw) > 1e-9
                if committed == nil or moved or math.abs(b - committed) > commit_eps then
                    committed = b
                end
                fc_write_bias_fast_committed[axis] = committed
                fc_write_bias_fast_last_raw[axis] = raw
                command[axis] = raw + committed
            else
                command[axis] = command[axis] + b
            end
        end
    end
    return command, trim_handback
end

-- Testing aid: the current write bias per axis, as trace text (same
-- flag as the flight trace).
local function trace_write_bias()
    local parts = {}
    for _, axis in ipairs({ "pitch", "roll", "collective", "pedals" }) do
        local b = fc_write_bias[axis]
        if b ~= nil then
            parts[#parts + 1] = "bias_" .. axis .. "=" .. string.format("%.4f", b)
        end
    end
    return table.concat(parts, " ")
end

-- Lua's own self-release mid-take, with its cause on the status line
-- (`fc_release_reason`; `flight_desired`'s `derive_cause` turns it into
-- `fd_mode_cause`, on which body-layer speaks "You have controls!").
-- Shared by the envelope check and the held-output check.
local function release_take(reason)
    fc_mode = "off"
    fc_captured = {}
    fc_release_reason = reason
    fc_refuse_cause = nil
    fc_law = nil
    fc_break_stamp_alt = nil
    fc_law_last_update_t = nil
    fc_law_deferred_last_frame = false
    fc_last_command = nil
    fc_output_hold_s = {}
end

-- The output half of an "active" frame -- shared by the ordinary per-frame
-- path below and by a fresh take/unpark-take transition, which must write
-- from the very first frame it is active (the output is continuous at
-- take, bit-exact), never wait for the next call to `run_flight_control`.
--
-- `estimator_due_this_frame` is `run_flight_control`'s own `est_due`
-- result for this same frame -- the ordinary (non-`just_took`) path below
-- uses it only to decide whether the law's step (`flight_law_one.update`)
-- may run this frame; the `just_took`/paused branches never step the law.
local function run_active_frame(t, dt, just_took, estimator_due_this_frame)
    -- A take frame is past `ap_take_gate` already.
    local ap_on = AP_MASTER ~= nil and not just_took and ap_on_in_flight(t)
    if not just_took and (dt <= 0 or dt > DT_CAP) then
        -- Paused frame (or a huge jump): rewrite unchanged with wobble,
        -- freezing every shaper reference and integrator.
        -- `fc_last_command` is re-issued verbatim (`dt=nil` so
        -- `write_outputs` applies no rate limit -- there is nothing to
        -- limit against, the value is unchanged by construction), `fc_law`
        -- untouched. A frame that just transitioned into "active" is never
        -- treated as paused -- `dt` there measures time since the last
        -- frame `run_flight_control` ran at all, which says nothing about
        -- this take.
        if not ap_on then
            write_outputs(fc_last_command, nil)
        end
        return
    end
    local measured = read_measured()
    -- The estimator's own output, merged onto `measured` so the law
    -- (which only ever reads `measured`, never the module-level `fc_est`
    -- directly) sees it. `nil` here (never a fabricated zero) is the law's
    -- cue that the estimator has not primed yet: it reads such an input
    -- as missing.
    if fc_est.primed then
        measured.a_f = fc_est.a.f
        measured.a_r = fc_est.a.r
        measured.a_u = fc_est.a.u
        measured.phi_dot_deg_s = fc_est.euler.phi_dot
        measured.theta_dot_deg_s = fc_est.euler.theta_dot
        measured.psi_dot_deg_s = fc_est.euler.psi_dot
        measured.ball = fc_est.ball
        -- The averaged bank at a take: a raw single frame can flip a
        -- wobbly 5-6 deg bank across the 5 deg line.
        measured.phi_bar = fc_est.phi_bar
        -- The hover/forward blend and the ground-speed components every
        -- regime-aware `law_*` function reads (`measured.lambda or 1.0` is
        -- each one's own "not primed yet" fallback).
        measured.lambda = fc_est.lambda
        measured.v_g = fc_est.v_g
        measured.v_g_f = fc_est.v_g_f
        measured.v_g_r = fc_est.v_g_r
        -- The estimator's added signals (`flight_signals.lua`), read only
        -- by the one law.
        measured.sig = fc_est.sig
    end
    -- `fc_pedal_ceiling`/`fc_write_bias.pedals`'s own merge into
    -- `measured`, the same spot `measured.lambda` is, so the law stays
    -- pure (reads only `measured`, never these module locals directly).
    -- Set unconditionally, NOT gated on `fc_est.primed` above. The learnt
    -- ceiling is empty until the pedal has once been pinned, so the
    -- profile's seed stands in here, the same expression
    -- `pedal_ceiling_gate` uses. The trace's `p_ceil+` still reads the
    -- learner itself.
    measured.pedal_ceiling_positive = fc_pedal_ceiling.positive
        or flight_profile.ACTIVE.pedal_ceiling_seed_positive
    measured.pedal_ceiling_negative = fc_pedal_ceiling.negative
        or flight_profile.ACTIVE.pedal_ceiling_seed_negative
    measured.write_bias_pedals = fc_write_bias.pedals
    -- Project the fresh grid into `{d, T}` (along-nose distance,
    -- bare-ground ASL height) pairs, against the CURRENT position and
    -- heading (never the position at compose time): age then only
    -- shortens the reach, it never bends the geometry. `nil` (never an
    -- empty table) when stale, absent, or `asl_valid`/`pos_valid` is
    -- false, so the law stays pure and the toy plant can feed
    -- `measured.terrain` directly.
    --
    -- Only the law's step (gated to `law_hz`, ~30 Hz) ever reads this, but
    -- `run_active_frame` itself runs every DCS frame (~140 Hz), so the
    -- projection is gated on the SAME `law_due` test the step uses below:
    -- the grid is always fresh on the frame that consumes it and skipped
    -- (`measured.terrain` stays `nil`) on every frame that doesn't.
    measured.terrain = nil
    if fc_terrain.received_t ~= nil and measured.asl_valid and measured.pos_valid
        and (t - fc_terrain.received_t) <= flight_profile.ACTIVE.terrain_max_age_s
        and law_due(t, fc_law_last_update_t, flight_profile.ACTIVE)
    then
        local heading_rad = math.rad(measured.psi_deg)
        local nose_x, nose_z = math.cos(heading_rad), math.sin(heading_rad)
        local terrain = {}
        -- The third element is the lateral offset from the nose line
        -- (right positive), so the routine early climb reads only the
        -- ground on the track.
        for _, point in ipairs(fc_terrain.points) do
            local dx = point[1] - measured.pos_x
            local dz = point[2] - measured.pos_z
            local d = dx * nose_x + dz * nose_z
            terrain[#terrain + 1] = { d, point[3], dz * nose_x - dx * nose_z }
        end
        measured.terrain = terrain
    end
    local ok, reason = check_envelope(t, measured)
    if not ok then
        release_take(reason)
        return
    end
    -- BL-21 stage 3, point 6: a no-op for every aircraft without
    -- `SAU_LOSS_ARG` (the Mi-24P). `flight_desired.lua`'s own
    -- `HANDBACK_REASONS` must list `sau_lost` (stage 2f review, item 8
    -- fixed a miss here: it fell through to the silent `release` until
    -- then) for the existing callout path to speak it; no Python
    -- change either way, since `decide_flight_speech` is cause-name
    -- agnostic.
    if check_sau_loss(t) then
        release_take("sau_lost")
        return
    end
    -- No write, and the law waits: its next step is a fresh start, and
    -- where the controls went meanwhile says nothing about the write bias.
    if ap_on then
        if ap_on == "stuck" then
            -- On again whatever it was at the take: nobody steers, and a
            -- late write off may still land.
            fc_ap.was_on = true
            release_take("handback_pa")
            return
        end
        fc_law_last_update_t = nil
        fc_write_bias_anchor = {}
        return
    end
    if just_took then
        fc_output_hold_s = {}
        local command = {
            pitch = axis_command(fc_captured, "pitch"),
            roll = axis_command(fc_captured, "roll"),
            pedals = axis_command(fc_captured, "pedals"),
            collective = axis_command(fc_captured, "collective"),
        }
        -- The seed comes from `flight_desired`'s own `desired` table
        -- (`build_take_seed` above): an unpark carries `desired` verbatim,
        -- a voice take only the parts stamped after this take's own seq.
        local seed, desired_at_take = build_take_seed(measured.psi_deg)
        -- Every take is the one law's; a take with no law to fly was
        -- refused by `check_unpark_preconditions`.
        local one_cfg = flight_profile.ACTIVE.one_law
        -- The testing aid `one_law.ped_stop_test` never outlives a take.
        if type(one_cfg) == "table" and type(one_cfg.ped_stop_test) == "number" then
            one_cfg.ped_stop_test = 0.0
        end
        -- The testing aid `one_law.lift_short_test` never outlives a take
        -- either.
        if type(one_cfg) == "table" and type(one_cfg.lift_short_test) == "number" then
            one_cfg.lift_short_test = 0.0
        end
        fc_law = flight_law_one.init_at_take(
            measured, fc_limits, law_domain(command), seed, flight_profile.ACTIVE)
        -- Testing aid: the written-step aid starts its sequence again on
        -- every take of an armed session.
        if flight_step_aid ~= nil then
            safe_call(flight_step_aid.on_take)
        end
        fc_write_bias_anchor = {}
        fc_write_bias_fast_committed = {}
        fc_write_bias_fast_last_raw = {}
        -- A `write_bias_fast_axes` member is re-estimated afresh at
        -- every take, never carried from the last one -- the player may
        -- have re-trimmed in between. Resetting its bias to the seed
        -- keeps this take's write bit-exact-at-capture until the
        -- estimator below has something real to replace it with; the
        -- pin is the same write (`command[axis]`, already `axis_
        -- command(fc_captured, axis)`), and `samples.lag` starts there
        -- too -- the real argument's own command-domain equivalent at
        -- the take, by construction (`axis_command`'s own comment).
        local fast_axes = flight_profile.ACTIVE.write_bias_fast_axes
        fc_write_bias_fast_take_t = t
        fc_write_bias_fast_pending = {}
        fc_write_bias_fast_pin = {}
        fc_write_bias_fast_samples = {}
        if type(fast_axes) == "table" then
            local fast_seeds = flight_profile.ACTIVE.write_bias_seed
            for axis in pairs(fast_axes) do
                fc_write_bias[axis] = (type(fast_seeds) == "table" and fast_seeds[axis]) or 0.0
                fc_write_bias_fast_pending[axis] = true
                fc_write_bias_fast_pin[axis] = command[axis]
                fc_write_bias_fast_samples[axis] = { lag = command[axis] }
            end
        end
        -- Testing aid: one line per take -- which seat the player is in,
        -- which capture branch ran, what it captured, the command written,
        -- and both seats' raw args on this frame. Same flag as the flight
        -- trace.
        if FLIGHT_TRACE_ENABLED then
            local seat = nil
            if ai_pilot_wheel ~= nil and ai_pilot_wheel.player_seat ~= nil then
                seat = safe_call(ai_pilot_wheel.player_seat)
            end
            debug_log(string.format(
                "flight take t=%.3f origin=%s player_seat=%s source=%s "
                .. "captured p=%s r=%s c=%s y=%s command p=%s r=%s c=%s y=%s args %s",
                t,
                tostring(fc_take_origin), tostring(seat), tostring(fc_capture_source),
                tostring(fc_captured.pitch), tostring(fc_captured.roll),
                tostring(fc_captured.collective), tostring(fc_captured.pedals),
                tostring(command.pitch), tostring(command.roll),
                tostring(command.collective), tostring(command.pedals),
                trace_axis_args()))
        end
        -- The take frame seeds `fc_law` directly and never steps the law
        -- (bit-exact-at-take) -- the first ordinary frame after this one
        -- must see "due immediately", never a stale time left over from a
        -- previous active session.
        fc_law_last_update_t = nil
        fc_law_deferred_last_frame = false
        -- A standing break carried into the unpark (`desired.turn_
        -- rate_deg_s`/`turn_style`) has no field of its own on `law_
        -- init_at_take`'s seed -- layered on top via an ordinary `law_
        -- apply_goal` call, the same mechanism a live break command
        -- uses, so the rate override it sets up is identical either way.
        if fc_take_origin == "unpark" and type(desired_at_take) == "table"
            and desired_at_take.turn_rate_deg_s ~= nil
            and desired_at_take.turn_style ~= "normal"
            and seed.heading_deg ~= nil
        then
            fc_law = law_apply_goal(fc_law, {
                heading_deg = seed.heading_deg,
                turn_rate_deg_s = desired_at_take.turn_rate_deg_s,
            }, fc_limits, flight_profile.ACTIVE)
        end
        -- This take's own law state already reflects every part of
        -- `desired` the seed above considered -- record those stamps
        -- now so the very next frame's `apply_desired_changes_to_law`
        -- does not immediately re-apply the thing it was just seeded
        -- with (it would be a no-op in value, but would also clobber
        -- the just-seeded rate override above).
        if type(desired_at_take) == "table" then
            fc_applied_stamp_hdg = desired_at_take.stamp_hdg
            -- A turn or a break given since a voice take was asked for is
            -- not in the seed: the next frame applies it like any other.
            -- One from before (a release and a take within one frame leave
            -- the old goals standing) stays as applied.
            if fc_take_origin ~= "unpark" and fc_take_seq ~= nil
                and desired_at_take.stamp_hdg ~= nil and desired_at_take.stamp_hdg > fc_take_seq
                and (desired_at_take.hdg_mode ~= "heading"
                or desired_at_take.turn_rate_deg_s ~= nil)
            then
                fc_applied_stamp_hdg = nil
            end
            fc_applied_stamp_alt = desired_at_take.stamp_alt
            fc_applied_stamp_spd = desired_at_take.stamp_spd
            -- A take never starts a hover goal (mode changes clear them).
            fc_applied_stamp_hover = { h = desired_at_take.stamp_hover_h, v = desired_at_take.stamp_hover_v }
        end
        -- A fresh take never carries a break's own height stamp forward.
        fc_break_stamp_alt = nil
        write_outputs(command_for(flight_law_one.outputs(
            fc_law, measured, flight_profile.ACTIVE), t, dt, false), nil)
        return
    end
    -- The IAS fallback, read only when there is no stored speed goal at
    -- all.
    apply_desired_changes_to_law(measured.psi_deg,
        measured.ias_valid and measured.ias_mps * 3.6 or nil,
        measured)
    -- The law must not feed un-primed values: if the estimator is not
    -- primed, the law holds its last outputs and does not act on
    -- derivatives. Only reachable in the first fraction of a second after
    -- a mission start/reset (the estimator runs in every mode, so it is
    -- warm long before an ordinary take) -- the shapers/integrators stay
    -- frozen this frame; the law's outputs are still written.
    if not fc_est.primed then
        local pre_command, pre_trim_handback = command_for(flight_law_one.outputs(
            fc_law, measured, flight_profile.ACTIVE), t, dt, true)
        if pre_trim_handback ~= nil then
            release_take(pre_trim_handback)
            return
        end
        write_outputs(pre_command, dt)
        if output_hold_axis(flight_profile.ACTIVE) ~= nil then
            release_take("output_hold")
        end
        return
    end
    -- The law's step (`flight_law_one.update`) runs only when due at
    -- `profile.law_hz`, with its own `dt` = time since it last ran (DCS
    -- model time, never a per-frame `dt`) -- deferred one frame on any
    -- frame the estimator step also ran (`estimator_due_this_frame`), so
    -- the two most expensive pieces of this module land on different
    -- frames at the realistic ~140 Hz DCS rate (`test_flight_control_lua.
    -- py`'s own scheduling test: zero collisions over a simulated second).
    -- **The deferral itself only ever lasts one frame**
    -- (`fc_law_deferred_last_frame`, its own declaration comment) -- at a
    -- caller step size at or above `1/profile.law_hz` both would be due on
    -- every single call, and deferring unconditionally would starve the
    -- law. `flight_law_one.outputs` below still runs and writes every
    -- frame regardless: the per-frame axis write the DCS export hook
    -- requires (`LuaExportBeforeNextFrame`) stays every frame.
    local law_is_due = law_due(t, fc_law_last_update_t, flight_profile.ACTIVE)
    if law_is_due and estimator_due_this_frame and not fc_law_deferred_last_frame then
        -- Collision: both are due this frame, and the law has not
        -- already given way once in a row -- defer the law one frame
        -- rather than let it run alongside the estimator step.
        fc_law_deferred_last_frame = true
    elseif law_is_due then
        fc_law_deferred_last_frame = false
        -- No integrator step on a resume frame beyond the DT_CAP rule:
        -- every site that sets `fc_law`/`fc_law_last_update_t` to `nil`
        -- prevents a *stale* value surviving a take/release/park/stop/
        -- reset boundary -- this guard covers the remaining gap, a
        -- model-time jump (DCS paused/resumed, or a mission-time
        -- discontinuity) landing on an already-active session, where the
        -- top-level `dt > DT_CAP` branch above caught the jump itself
        -- (freezing everything that frame, including
        -- `fc_law_last_update_t`) -- the frame right AFTER it has a small,
        -- ordinary frame `dt`, but `t - fc_law_last_update_t` would still
        -- span the whole gap. Falls back to this frame's own small `dt`,
        -- the same "treat it as a fresh start" posture
        -- `fc_law_last_update_t == nil` gets.
        local law_dt = dt
        if fc_law_last_update_t ~= nil and (t - fc_law_last_update_t) <= DT_CAP then
            law_dt = t - fc_law_last_update_t
        end
        local prev_turn_mode = fc_law.turn_mode
        local prev_rate_override = fc_law.rate_override_deg_s
        local prev_bank_hold = fc_law.bank_hold_deg
        fc_law = flight_law_one.update(fc_law, law_dt, measured, fc_limits, flight_profile.ACTIVE)
        fc_law_last_update_t = t
        fc_debug_law_update_count = fc_debug_law_update_count + 1
        -- The one law's hand-back, in the same step, through the existing
        -- release and its urgent line.
        if fc_law.handback_reason ~= nil then
            release_take(fc_law.handback_reason)
            return
        end
        -- A move up or down moves the height plan: the desired state
        -- follows it every step (the status, a later "climb ..." step and a
        -- park carry the height actually planned), and a hover goal the
        -- law ended itself (the move down's stop, the speed-up for
        -- control) ends there too. The stamps written are taken as
        -- applied.
        if (fc_law.hover_v ~= nil or fc_law.hover_end ~= nil) and flight_desired ~= nil then
            local cause = fc_law.hover_end
            if cause ~= nil then
                local next_law = {}
                for k, v in pairs(fc_law) do next_law[k] = v end
                next_law.hover_end = nil
                fc_law = next_law
            end
            safe_call(function()
                flight_desired.write_internal({
                    hover_end = cause,
                    alt_m = law_is_finite(fc_law.alt_goal_m) and fc_law.alt_goal_m or nil,
                    alt_ref = fc_law.alt_goal_ref,
                })
            end)
            local written = safe_call(flight_desired.get)
            if type(written) == "table" then
                fc_applied_stamp_alt = written.stamp_alt
                fc_applied_stamp_hover = { h = written.stamp_hover_h, v = written.stamp_hover_v }
            end
        end
        -- The one law's speed-up for control changed the stored speed
        -- goal this step. The same value goes to the desired state in the
        -- same frame (the status, the readback and an unpark carry it),
        -- its stamp taken as applied so the next frame does not apply it
        -- back.
        if fc_law.speed_up_now and flight_desired ~= nil
            and law_is_finite(fc_law.speed_goal_mps)
        then
            safe_call(function()
                flight_desired.write_internal({ ias_kmh = fc_law.speed_goal_mps * 3.6 })
            end)
            local written = safe_call(flight_desired.get)
            if type(written) == "table" then
                fc_applied_stamp_spd = written.stamp_spd
            end
        end
        -- The roll-out settle (turn -> heading) and the break settle (the
        -- rate override clearing) each write the settled heading back
        -- into `desired`, converted into `HEADING_REF`'s own reference, so
        -- a later unpark (or the status line) reports what the law
        -- actually settled on rather than a stale pre-settle value.
        -- Guarded on `flight_desired` existing, same posture as every
        -- other cross-module call in this file.
        if flight_desired ~= nil then
            if prev_turn_mode and not fc_law.turn_mode then
                safe_call(function()
                    flight_desired.write_internal({
                        heading_deg = heading_ref_from_true(fc_law.heading_goal_deg, measured.psi_deg),
                    })
                end)
            elseif prev_rate_override ~= nil and fc_law.rate_override_deg_s == nil then
                safe_call(function()
                    flight_desired.write_internal({
                        heading_deg = heading_ref_from_true(fc_law.heading_goal_deg, measured.psi_deg),
                        clear_turn_rate = true,
                    })
                end)
                -- The break's own roll-out, the heading settled in band
                -- (never at a hand-back or a park, since this branch only
                -- runs while the law keeps flying); `seam_break_roll_out`
                -- itself gates on the one law.
                seam_break_roll_out(measured)
            -- A held bank ending at lambda = 0 writes the settled heading
            -- back the same way, so a later unpark (or the status line)
            -- sees "heading", never a stale "bank" mode (`write_internal`'s
            -- own heading branch also clears `bank_hold_deg`).
            elseif prev_bank_hold ~= nil and fc_law.bank_hold_deg == nil then
                safe_call(function()
                    flight_desired.write_internal({
                        heading_deg = heading_ref_from_true(fc_law.heading_goal_deg, measured.psi_deg),
                    })
                end)
            end
        end
    end
    local command, trim_handback = command_for(flight_law_one.outputs(
        fc_law, measured, flight_profile.ACTIVE), t, dt, true)
    if trim_handback ~= nil then
        -- Hand back now, before the pin ever unlocks: the write this
        -- frame (and every frame since the take) is still exactly the
        -- unchanged take-time pin, so there is nothing to un-write --
        -- the existing release is jolt-free here by construction.
        release_take(trim_handback)
        return
    end
    -- Testing aid (`flight_step_aid.lua`): while armed, the written step
    -- goes on top of the law's command, outside the law.
    if flight_step_aid ~= nil and flight_step_aid.ARMED then
        local offsets = safe_call(function()
            return flight_step_aid.offsets(dt, {
                in_band = fc_law.in_band_altitude == true and fc_law.in_band_speed == true,
                agl_m = measured.h_m,
                sink_mps = -measured.w_mps,
                protective = fc_law.floor_binding == true or fc_law.terrain_binding == true
                    or fc_law.pedal_binding == true,
            }, command)
        end)
        if type(offsets) == "table" then
            for axis, off in pairs(offsets) do
                if law_is_finite(command[axis]) and law_is_finite(off) then
                    command[axis] = command[axis] + off
                end
            end
        end
    end
    -- Debug API (`debug_api.lua`, testing aid): a single control movement
    -- or a held control goes on top of the law's command, outside the law.
    if debug_api ~= nil and debug_api.ENABLED then
        safe_call(function() debug_api.apply(t, measured.h_m, command) end)
    end
    write_outputs(command, dt)
    if output_hold_axis(flight_profile.ACTIVE) ~= nil then
        release_take("output_hold")
    end
end

-- Ends every frame on an aircraft with `AP_MASTER`: whatever took him out
-- of Mode 1, a switch that was on at the take is switched on again.
local function ap_end_frame(t)
    if fc_mode == "taking" or fc_mode == "active" then
        return
    end
    fc_ap.wait_t, fc_ap.off_t = nil, nil
    if fc_ap.was_on then
        fc_ap.was_on = nil
        -- `reset(epoch)` is the one end that leaves no release reason.
        fc_ap.restore = { cause = fc_mode == "armed" and "park" or fc_release_reason or "reset" }
    end
    local r = fc_ap.restore
    if r == nil then
        return
    end
    if r.first_t == nil then
        if r.cause == "handback_pa" or ap_restore_may_start(r.cause, t) then
            r.first_t, r.last_t = t, t
            ap_write(1.0)
        end
    elseif ap_reads_on() then
        -- After "handback_pa" an "on" may be the old one, with a write off
        -- still to land: watched to the end.
        if r.cause ~= "handback_pa" or t - r.first_t >= AP_TIMES.restore_s then
            fc_ap.restore = nil
        end
    elseif t - r.first_t >= AP_TIMES.restore_s then
        fc_ap.restore = nil
        debug_log("flight_control: the autopilot still reads off " .. tostring(AP_TIMES.restore_s)
            .. " s after the restore (hand-back: " .. tostring(r.cause) .. ")")
    elseif t - r.last_t >= AP_TIMES.rewrite_s then
        r.last_t = t
        ap_write(1.0)
    end
end

local function run_frame(t)
    local dt = 0.0
    if fc_last_frame_t ~= nil then
        dt = t - fc_last_frame_t
    end
    fc_last_frame_t = t
    -- Trace only: the frame rate, as the last frame's dt and the frames
    -- since the previous trace line.
    if FLIGHT_TRACE_ENABLED then
        fc_est.frame_dt = dt
        fc_est.trace_frames = (fc_est.trace_frames or 0) + 1
    end

    -- The estimator runs here, every frame, in every mode (so it is warm
    -- at a take) -- unlike everything below this point, which is gated on
    -- `fc_mode`. `est_due` is checked BEFORE any of the estimator's own
    -- `LoGet*` reads (`read_estimator_raw`) so an off-due frame (most of
    -- them, at ~140 Hz against `law_hz`'s 30) costs only the two
    -- comparisons inside `est_due`.
    local flight_profile_active = flight_profile.ACTIVE
    -- Captured for `run_active_frame` below: the frame the estimator step
    -- actually consumed must never also carry the law's own step, so the
    -- flag that gates the estimator's `LoGet*` reads is the same flag that
    -- defers the law.
    local estimator_due_this_frame = est_due(fc_est, t, flight_profile_active)
    if estimator_due_this_frame then
        local raw = read_estimator_raw(t, flight_profile_active.velocity_source)
        local ran = est_sample(fc_est, t, raw, flight_profile_active)
        if ran and FLIGHT_TRACE_ENABLED then
            local dbg_axis, dbg_off, dbg_hold = nil, nil, nil
            if debug_api ~= nil and debug_api.ENABLED then
                dbg_axis, dbg_off = debug_api.pulse_state()
                dbg_hold = debug_api.hold_state()
            end
            flight_trace_log(format_trace_line(t, fc_est, raw, fc_law, fc_mode, fc_last_command)
                .. " " .. trace_axis_args() .. " " .. trace_write_bias()
                .. " dbg_axis=" .. tostring(dbg_axis) .. " dbg_off=" .. tostring(dbg_off)
                .. " dbg_hold=" .. tostring(dbg_hold))
            fc_est.trace_frames = 0
        end
        fc_debug_estimator_sample_count = fc_debug_estimator_sample_count + 1
    end

    -- `is_parked()` unknown (ai_pilot_wheel failed to load) is treated
    -- the same as "stay off" -- never a licence to assume unparked
    -- (module docstring; this is the one place that default is made).
    local is_parked = nil
    if ai_pilot_wheel ~= nil then
        is_parked = safe_call(ai_pilot_wheel.is_parked)
    end

    -- The off->armed self-arm edge tracker. A rising edge (not parked last
    -- frame, parked this one) while `fc_mode == "off"` opens the self-arm
    -- window; unparking closes it again. `fc_was_parked` itself is never
    -- reset by `on_stop`/`reset`, so a reset that happens while still
    -- parked is not mistaken for a fresh edge on the very next frame.
    -- `is_parked == nil` (unknown) is folded into "not parked" here, same
    -- as the module's own "unknown == off" default above.
    local is_parked_now = is_parked == true
    if not is_parked_now then
        fc_off_armable_since_edge = false
    elseif fc_was_parked ~= true and fc_mode == "off" then
        fc_off_armable_since_edge = true
    end
    fc_was_parked = is_parked_now

    -- M0-J (flight 9): track the voice-take capture's "last steady"
    -- fallback every frame, regardless of mode -- a take can land on
    -- any frame.
    update_live_seat_tracking()

    -- M0-J (flight 9): while armed (parked), track the unpark-take's
    -- own capture source -- the pilot set from the last frame the stow
    -- arg read fully stowed, before the two sets' cross-fade begins.
    -- Left untouched on every other frame, including the unpark frame
    -- itself (by then the arg has already fallen well below the
    -- threshold), so it keeps the last good snapshot through the fade.
    if fc_mode == "armed" then
        local stowed_raw = nil
        if ai_pilot_wheel ~= nil then
            stowed_raw = safe_call(ai_pilot_wheel.stick_park_raw)
        end
        if type(stowed_raw) == "number" and stowed_raw >= STOWED_THRESHOLD then
            local tracked = capture_from_seat("pilot")
            if tracked ~= nil then
                fc_last_stowed_pilot_capture = tracked
            end
        end
    end

    -- Self-arm on the park edge while he already has the controls (a
    -- mode-1 active/taking Lua goes to armed by itself).
    if is_parked == true and (fc_mode == "active" or fc_mode == "taking") then
        fc_captured = {}
        fc_pending_take_seq = nil
        fc_mode = "armed"
        fc_arm_last_t = t
        -- Fresh armed session: forget whatever the previous one tracked
        -- (no stale leak across a session boundary). The unpark-take
        -- rebuilds `fc_law` from scratch at `law_init_at_take` -- never
        -- resumes this session's shaper/integrator state.
        fc_last_stowed_pilot_capture = nil
        fc_law = nil
            fc_break_stamp_alt = nil
        fc_law_last_update_t = nil
        fc_law_deferred_last_frame = false
        fc_last_command = nil
        return
    end

    -- The second self-arm clause: he was `off` (the player flying) and
    -- parks. Every park gives him the overlay as long as body-layer's
    -- lease is fresh. Lease NOT fresh (body-layer down, or never sent one)
    -- leaves him `off` -- the player keeps the controls. **Edge-triggered,
    -- not level-triggered:** `fc_off_armable_since_edge` is only true from
    -- a genuine park rising edge onward (set above) and is cleared by
    -- `on_stop`/`reset` -- a reset while still parked leaves `fc_mode ==
    -- "off"` and `is_parked == true` indefinitely, which a bare level check
    -- would re-arm the instant a fresh lease next arrived, with no
    -- unpark/re-park having happened.
    if is_parked == true and fc_mode == "off" and fc_off_armable_since_edge then
        local lease_fresh = fc_arm_last_t ~= nil
            and (t - fc_arm_last_t) <= fc_limits.arm_lease_s
        if lease_fresh then
            fc_mode = "armed"
            fc_last_stowed_pilot_capture = nil
            fc_law = nil
                    fc_break_stamp_alt = nil
            fc_law_last_update_t = nil
            fc_law_deferred_last_frame = false
            fc_last_command = nil
        end
        return
    end

    -- Unpark-take, while armed and the park signal has fallen.
    if is_parked == false and fc_mode == "armed" then
        local lease_fresh = fc_arm_last_t ~= nil
            and (t - fc_arm_last_t) <= fc_limits.arm_lease_s
        if not UNPARK_TAKE_ENABLED then
            fc_mode = "off"
            fc_release_reason = "refused"
            fc_refuse_cause = "disabled"
            fc_last_stowed_pilot_capture = nil
            return
        end
        if not lease_fresh then
            fc_mode = "off"
            fc_release_reason = "refused"
            fc_refuse_cause = "lease"
            fc_last_stowed_pilot_capture = nil
            return
        end
        local ok, cause = check_unpark_preconditions()
        -- An unpark takes in this one frame, so there is no time to switch
        -- the autopilot off: it must read off, with no restore under way.
        if ok and AP_MASTER ~= nil and (fc_ap.restore ~= nil or ap_reads_on() ~= false) then
            ok, cause = false, "pa_on"
        end
        if not ok then
            fc_mode = "off"
            fc_release_reason = "refused"
            fc_refuse_cause = cause
            fc_last_stowed_pilot_capture = nil
            return
        end
        -- The pilot set (1100-1103) from the last frame it read fully
        -- stowed, tracked above while armed -- never a fresh read at the
        -- edge itself, which is already partway through the two sets'
        -- cross-fade. Falls back to a fresh read only if armed was entered
        -- and exited again before any frame ever reached the threshold
        -- (should not happen outside a test harness).
        local values = fc_last_stowed_pilot_capture
        fc_capture_source = "stowed_pilot"
        fc_capture_seat = "pilot"
        if values == nil then
            values = capture_from_seat("pilot")
            fc_capture_source = "fresh_pilot"
        end
        fc_last_stowed_pilot_capture = nil
        if values == nil then
            fc_mode = "off"
            fc_release_reason = "refused"
            fc_refuse_cause = "on_ground"
            return
        end
        fc_captured = values
        fc_mode = "active"
        fc_take_origin = "unpark"
        -- The lease that self-arms this session is unnumbered
        -- (`handle_flight_lease_command` below), so there is no seq to
        -- echo back as `fc_take_seq`; `decide_flight_control`'s own unpark
        -- branch never compares it against anything (it only *adopts* it
        -- when not nil), so `nil` is correct here.
        fc_take_seq = nil
        fc_takeover_mode = snapshot_takeover_mode()
        fc_release_reason = nil
        fc_refuse_cause = nil
        run_active_frame(t, dt, true)
        return
    end

    -- The lease is the take's precondition for the whole take. Lost,
    -- the Mac can neither change a goal nor send a hand-back, so the
    -- rule lives here. Model time keeps running in a pause, and so
    -- does the lease channel, so a pause does not age the lease.
    local link_lost = fc_arm_last_t == nil or (t - fc_arm_last_t) > fc_limits.link_lost_handback_s

    if fc_mode == "taking" then
        local gate = AP_MASTER == nil and "ready" or ap_take_gate(t)
        local values, source, seat
        if gate == "ready" then
            values, source, seat = resolve_capture_values()
        end
        if values == nil then
            if gate ~= "ready" and gate ~= "wait" then
                fc_mode = "off"
                fc_pending_take_seq = nil
                fc_release_reason = "refused"
                fc_refuse_cause = gate
            elseif link_lost then
                fc_pending_take_seq = nil
                release_take("link_lost")
            end
            -- else: stays "taking", retries next frame.
            return
        end
        fc_captured = values
        fc_capture_source = source
        fc_capture_seat = seat
        fc_mode = "active"
        fc_take_seq = fc_pending_take_seq
        fc_pending_take_seq = nil
        fc_takeover_mode = snapshot_takeover_mode()
        fc_release_reason = nil
        fc_refuse_cause = nil
        run_active_frame(t, dt, true)
        return
    end

    if fc_mode == "active" then
        if link_lost then
            release_take("link_lost")
            return
        end
        run_active_frame(t, dt, false, estimator_due_this_frame)
        return
    end

    -- "off" or "armed" with no edge this frame: nothing to write.
end

-- Every frame, from `LuaExportBeforeNextFrame`.
local function run_flight_control(t)
    if CMD == nil then
        return -- no Mode 1 axis mapping on this aircraft (`configure`)
    end
    if AP_MASTER == nil then
        run_frame(t)
        return
    end
    -- An error in the frame must not keep a hand-back from its restore.
    local ok, err = pcall(run_frame, t)
    ap_end_frame(t)
    if not ok then
        error(err, 0)
    end
end

-- 5 Hz status push, same cadence as every other per-frame feed
-- (`telemetry`/`sight_servo`/`ai_pilot_wheel`). `fc_in_band_*` reads
-- `fc_law`'s own fields (`law_update`'s A9 computation), `null` while
-- `fc_law` is `nil` (off/taking/armed -- nothing to be "in band" of
-- yet). `fc_limit_hit` is still always `false` -- no consumer needs it
-- this stage (A9: the bands feed only `in_band` and M4's settle test).
local function push_flight_control_state(t)
    if client == nil then
        return
    end
    -- `json_escape_string` already returns a quoted literal (`core.lua`:
    -- `return "\"" .. escaped .. "\""`) -- never wrap its result in a
    -- second pair of quotes, which produces invalid JSON.
    local function text_or_null(value)
        if value == nil then
            return "null"
        end
        return json_escape_string(value)
    end
    local function bool_or_null(value)
        if value == nil then
            return "null"
        end
        if value then
            return "true"
        end
        return "false"
    end

    local measured_heading = nil
    local self_data = safe_call(LoGetSelfData)
    if type(self_data) == "table" and type(self_data.Heading) == "number" then
        measured_heading = math.deg(self_data.Heading)
    end

    -- Plain telemetry passthrough, same reasoning as `measured_heading`
    -- above: body-layer's own `_axes_current_*` helpers fall back to
    -- this when `flight_authority_state`'s own desired-state mirror
    -- (`fd_alt`/`fd_ias`) has nothing yet -- there is no AI pilot here
    -- reporting its own held value the way mode 2's overlay readback
    -- does.
    local measured_agl = safe_call(LoGetAltitudeAboveGroundLevel)
    local radar_dist, radar_valid = safe_call(LoGetRadarAltimeter)
    local agl_source = nil
    local measured_altitude = nil
    if radar_valid then
        agl_source = "radar"
        measured_altitude = radar_dist
    elseif measured_agl ~= nil then
        agl_source = "dcs"
        measured_altitude = measured_agl
    end
    local measured_ias_mps = safe_call(LoGetIndicatedAirSpeed)
    local measured_speed = nil
    if type(measured_ias_mps) == "number" then
        measured_speed = measured_ias_mps * 3.6
    end

    -- Slip-ball calibration readout (`aircraft-layer/research/
    -- 2026-11-20-slip-ball-recon.md`) -- read every status push, in every
    -- `fc_mode`, so a pilot-flown calibration flight (Petrovich never
    -- holding the controls) can still read these. Read-only and raw
    -- (never scaled by `SLIP_BALL_SIGN`): feeds only the status line,
    -- never `law_*` directly -- the estimator reads its OWN signed copy
    -- in `read_estimator_raw`, the sign measured per aircraft (the
    -- Mi-8MT's is reversed from the Mi-24P's).
    local slip_ball_pilot_raw = safe_call(
        function() return GetDevice(0):get_argument_value(SLIP_BALL_ARGS.pilot) end)
    local slip_ball_operator_raw = safe_call(
        function() return GetDevice(0):get_argument_value(SLIP_BALL_ARGS.operator) end)
    -- Cross-check only -- `LoGetSlipBallPosition` may not exist/return
    -- nil on this module; `safe_call` reports that the same way it
    -- reports any other failed read, as `nil`, which `fmt_num_or_null`
    -- turns into `null`.
    local slip_ball_lo_api = safe_call(LoGetSlipBallPosition)

    -- The status line's own terrain/floor fields, `nil` whenever there is
    -- no active law (`fc_law == nil`) to read them off.
    local fc_floor_eff_m = nil
    if fc_law ~= nil then
        fc_floor_eff_m = fc_limits.floor_agl_m
        if fc_law.alt_goal_ref == "agl" then
            fc_floor_eff_m = math.min(fc_limits.floor_agl_m, fc_law.alt_goal_m)
        end
    end
    local fc_terrain_n = #fc_terrain.points
    local fc_terrain_age_s = nil
    if fc_terrain.received_t ~= nil then
        fc_terrain_age_s = t - fc_terrain.received_t
    end

    local ok, err = client:send('{"t":' .. string.format("%.3f", t)
        .. ',"fc_mode":"' .. fc_mode .. '"'
        -- The ack a take/release/set needs rides `flight_desired`'s own
        -- `fd_acks` (one numbered channel); the commanded
        -- heading/altitude/speed Petrovich is holding is `flight_desired`'s
        -- own `fd_*` desired-state fields, not a second copy here.
        .. ',"fc_take_origin":' .. text_or_null(fc_take_origin)
        .. ',"fc_takeover_mode":' .. text_or_null(fc_takeover_mode)
        .. ',"fc_measured_heading":' .. fmt_num_or_null(measured_heading)
        .. ',"fc_measured_altitude":' .. fmt_num_or_null(measured_altitude)
        .. ',"fc_measured_speed":' .. fmt_num_or_null(measured_speed)
        .. ',"fc_in_band_heading":' .. bool_or_null(fc_law and fc_law.in_band_heading)
        .. ',"fc_in_band_altitude":' .. bool_or_null(fc_law and fc_law.in_band_altitude)
        .. ',"fc_in_band_speed":' .. bool_or_null(fc_law and fc_law.in_band_speed)
        .. ',"fc_agl_source":' .. text_or_null(agl_source)
        .. ',"fc_release_reason":' .. text_or_null(fc_release_reason)
        .. ',"fc_refuse_cause":' .. text_or_null(fc_refuse_cause)
        .. ',"fc_reset_epoch":' .. fmt_int_or_null(fc_reset_epoch)
        .. ',"fc_limit_hit":false'
        .. ',"fc_axes_pitch":' .. tostring(FC_AXES_ENABLED.pitch)
        .. ',"fc_axes_roll":' .. tostring(FC_AXES_ENABLED.roll)
        .. ',"fc_axes_pedal":' .. tostring(FC_AXES_ENABLED.pedals)
        .. ',"fc_axes_collective":' .. tostring(FC_AXES_ENABLED.collective)
        .. ',"fc_slip_ball_pilot_raw":' .. fmt_num_or_null(slip_ball_pilot_raw)
        .. ',"fc_slip_ball_operator_raw":' .. fmt_num_or_null(slip_ball_operator_raw)
        .. ',"fc_slip_ball_lo_api":' .. fmt_num_or_null(slip_ball_lo_api)
        -- The estimator's own fields, in every `fc_mode` (the estimator
        -- runs unconditionally, same reasoning as the slip-ball readout
        -- above). Never `null` in practice -- `fc_est`'s fields start at
        -- `0.0` and only ever get overwritten with a finite number
        -- (`fmt_num_or_null` only matters here for a stray NaN).
        .. ',"fc_est_a_f":' .. fmt_num_or_null(fc_est.a.f)
        .. ',"fc_est_a_r":' .. fmt_num_or_null(fc_est.a.r)
        .. ',"fc_est_a_u":' .. fmt_num_or_null(fc_est.a.u)
        .. ',"fc_est_v_g":' .. fmt_num_or_null(fc_est.v_g)
        .. ',"fc_est_v_g_f":' .. fmt_num_or_null(fc_est.v_g_f)
        .. ',"fc_est_phi_dot":' .. fmt_num_or_null(fc_est.euler.phi_dot)
        .. ',"fc_est_theta_dot":' .. fmt_num_or_null(fc_est.euler.theta_dot)
        .. ',"fc_est_psi_dot":' .. fmt_num_or_null(fc_est.euler.psi_dot)
        .. ',"fc_est_ball":' .. fmt_num_or_null(fc_est.ball)
        .. ',"fc_est_lambda":' .. fmt_num_or_null(fc_est.lambda)
        -- Terrain/floor status fields.
        .. ',"fc_floor_eff_m":' .. fmt_num_or_null(fc_floor_eff_m)
        .. ',"fc_terrain_n":' .. tostring(fc_terrain_n)
        .. ',"fc_terrain_age_s":' .. fmt_num_or_null(fc_terrain_age_s)
        .. ',"fc_terrain_binding":' .. bool_or_null(fc_law and fc_law.terrain_binding)
        -- Floor protection status, same posture as `fc_terrain_binding`/
        -- `fc_pedal_binding` below, so a live flight can watch the
        -- mechanism without reading the trace log.
        .. ',"fc_floor_binding":' .. bool_or_null(fc_law and fc_law.floor_binding)
        -- `fc_pedal_binding` (same `bool_or_null` wiring as
        -- `fc_terrain_binding`) and the two live-learned ceilings, so a
        -- flight can be checked against the probe's own measured ceiling
        -- without re-reading the trace.
        .. ',"fc_pedal_binding":' .. bool_or_null(fc_law and fc_law.pedal_binding)
        -- Whether the right pedal has been pinned at or under its margin
        -- for a moment while he is not climbing -- the rule's own
        -- synchronous refusal of "move up" reads this before sending the
        -- command at all.
        .. ',"fc_ped_margin_blocked":' .. bool_or_null(fc_law and fc_law.ped_margin_blocked)
        -- How many times a move up already running has been told it
        -- cannot climb on the right pedal left -- one per accepted "move
        -- up", not one per frame it stays stuck; the trigger edge is the
        -- count moving, so a law that has told none yet reads 0, never
        -- null: from null the first notice would be no edge.
        .. ',"fc_ped_notice_n":' .. fmt_int_or_null(fc_law and (fc_law.ped_notice_n or 0))
        .. ',"fc_pedal_ceiling_positive":' .. fmt_num_or_null(fc_pedal_ceiling.positive)
        .. ',"fc_pedal_ceiling_negative":' .. fmt_num_or_null(fc_pedal_ceiling.negative)
        .. '}\n')
    if not ok then
        debug_log("flight-control send failed: " .. tostring(err))
        client:close()
        client = nil
    end
end

-- Mission restart / `LuaExportStop` / ownship death all reset to "off"
-- (Decision, Co-moving row 15) -- `run_flight_control`'s own envelope
-- check already covers a live "dead" edge; this covers the other two.
local function on_stop()
    fc_mode = "off"
    fc_captured = {}
    fc_take_seq = nil
    fc_pending_take_seq = nil
    fc_take_origin = nil
    fc_arm_last_t = nil
    -- The self-arm edge window itself, not `fc_was_parked` (the raw
    -- physical state, which this reset must NOT touch -- see its own
    -- declaration comment above).
    fc_off_armable_since_edge = false
    fc_release_reason = nil
    fc_refuse_cause = nil
    fc_takeover_mode = nil
    fc_last_frame_t = nil
    fc_last_stowed_pilot_capture = nil
    fc_last_steady_values = nil
    fc_last_steady_seat = nil
    fc_live_state = "none"
    fc_ctl_source_logged = nil
    -- The learnt write bias lives for the mission (kept across takes);
    -- a stop/restart -- or a body-layer `reset(epoch)`, which reuses
    -- this -- starts again from `write_bias_seed`.
    fc_write_bias = {}
    fc_write_bias_anchor = {}
    fc_write_bias_fast_committed = {}
    fc_write_bias_fast_last_raw = {}
    fc_write_bias_fast_take_t = nil
    fc_write_bias_fast_pending = {}
    fc_write_bias_fast_pin = {}
    fc_write_bias_fast_samples = {}
    -- `fc_pedal_ceiling` is module state like `fc_write_bias` above, same
    -- reset edges.
    fc_pedal_ceiling = {}
    fc_capture_seat = nil
    fc_law = nil
    fc_law_last_update_t = nil
    fc_law_deferred_last_frame = false
    fc_last_command = nil
    fc_applied_stamp_hdg = nil
    fc_applied_stamp_alt = nil
    fc_applied_stamp_spd = nil
    fc_applied_stamp_hover = { h = nil, v = nil }
    fc_break_stamp_alt = nil
    -- BL-21 stage 3, point 6: live detector state only, same reset
    -- edge as every other per-session local above.
    fc_sau_dark_since_t = nil
    -- A stopped mission's autopilot is not switched any more.
    fc_ap = {}
    -- The estimator lives outside `fc_law` and is never reset by an
    -- ordinary mode change (it runs in every mode), but a mission
    -- stop/restart is a genuine discontinuity the same way a model-time
    -- gap inside `est_sample` is.
    est_reset(fc_est)
    -- M3 Co-moving: `fc_terrain` lives outside `fc_law`, like the
    -- estimator -- same "mission stop/restart, reset(epoch)" reset
    -- edges, never an ordinary mode change.
    fc_terrain = { seq = nil, points = {}, received_t = nil }
end

-- Body-layer process-start reset ("if body layer resets, it could send a
-- reset signal ... then body and collector would match"; on the stick:
-- "yes let go. A service reset is error situation"). Reuses `on_stop`
-- above. The staleness floor lives in `flight_desired` (`fd_epoch`/
-- `fd_last_seq`, reset by `commands.lua`'s `handle_reset_command` calling
-- `flight_desired.reset` directly), so this function only clears its own
-- diagnostic echo. Idempotent and safely re-sendable, same posture as
-- every other `reset(epoch)`.
local function reset(epoch)
    -- The mission goes on and the player has the controls: the restore is
    -- still owed.
    local ap = fc_ap
    on_stop()
    fc_ap = ap
    fc_reset_epoch = epoch
end

M.request_take = request_take
M.request_release = request_release
M.handle_flight_lease_command = handle_flight_lease_command
M.run_flight_control = run_flight_control
M.push_flight_control_state = push_flight_control_state
M.on_stop = on_stop
M.reset = reset

-- The one read-only getter `flight_desired.lua` needs to derive
-- `fd_mode`/`fd_mode_cause` without this module's own locals
-- (`dofile`-loaded chunks share no locals, only `_G`/`M`). Same
-- "read-only mirror" posture as `ai_pilot_wheel.lua`'s own
-- `is_parked`/`player_seat`/`held_targets` getters.
M.mode_info = function()
    return {
        mode = fc_mode,
        -- The first request of a take still waiting.
        pending_take_seq = fc_pending_take_seq,
        release_reason = fc_release_reason,
        refuse_cause = fc_refuse_cause,
    }
end

-- `flight_desired.lua`'s own `reseed_from_measured` needs the estimator's
-- averaged bank (the take rule's own "5 deg rule" input) and the same
-- takeover threshold `law_init_at_take` uses, so its status-line mirror
-- picks the same `hdg_mode` the law itself just chose. Same
-- read-only-getter posture as `mode_info` above.
M.get_phi_bar = function()
    return fc_est.phi_bar
end

M.takeover_level_bank_deg = function()
    return fc_limits.takeover_level_bank_deg
end

-- `flight_desired.lua`'s own `reseed_from_measured` mirrors the take
-- rule's own lambda = 0 override (a banked take holds heading, not the
-- bank, at hover); `nil` only before the estimator primes, same posture
-- as `get_phi_bar`.
M.get_lambda = function()
    return fc_est.lambda
end

-- The park/unpark/handover end of a move up or down: `flight_desired.
-- lua`'s own `clear_hover("mode")` has no `measured` reading of its own,
-- so it reads a fresh height here (the same DCS globals it already calls
-- elsewhere) rather than carrying one across the module boundary. Same
-- read-only-getter posture as `mode_info` above; the actual reference/
-- goal math is `flight_law_one.hover_v_end_ref`, shared with every other
-- end of a move.
M.hover_v_end_ref = function(h_agl, prior_ref)
    local agl = safe_call(LoGetAltitudeAboveGroundLevel)
    local asl = safe_call(LoGetAltitudeAboveSeaLevel)
    local offset = nil
    if type(agl) == "number" and type(asl) == "number" then
        offset = asl - agl
    end
    return flight_law_one.hover_v_end_ref(h_agl, prior_ref,
        fc_limits and fc_limits.floor_agl_m or nil, offset)
end

-- The blended measured speed `V_m`, for `flight_desired.lua`'s own
-- `reseed_from_measured` (so a reseed's `desired.ias_kmh` means "ground
-- speed along the nose" near hover too, not bare IAS). `nil` whenever
-- either input is unavailable (not primed yet, or
-- `LoGetIndicatedAirSpeed` itself failed this poll) -- the caller's own
-- IAS fallback covers that case.
M.get_take_speed_kmh = function()
    if not fc_est.primed then
        return nil
    end
    local ias_mps = safe_call(LoGetIndicatedAirSpeed)
    if type(ias_mps) ~= "number" then
        return nil
    end
    local lambda = fc_est.lambda or 1.0
    local v_g_f_kmh = (fc_est.v_g_f or 0.0) * 3.6
    return lambda * (ias_mps * 3.6) + (1.0 - lambda) * v_g_f_kmh
end

-- Diagnostic-only, never on any wire (see the counters' own declaration
-- comment). `test_flight_control_lua.py`'s own scheduling test is the
-- only reader.
M.debug_scheduling_counts = function()
    return {
        estimator_sample = fc_debug_estimator_sample_count,
        law_update = fc_debug_law_update_count,
    }
end

-- The goal functions the frame applies to the one law's state, pure over
-- an explicit state table, exported for `tests/test_flight_control_goals.py`
-- to call directly with no DCS mock.
M.law_apply_goal = law_apply_goal
M.law_break_goal = law_break_goal
M.law_break_roll_out = law_break_roll_out
M.law_turn_rate_at_bank = law_turn_rate_at_bank
M.law_lambda = law_lambda

-- The rotor RPM seam, exported so a dedicated unit test
-- (`tests/test_flight_control_lua.py`'s own `TestReadRotorRpmPct`) can call
-- it directly rather than only through `read_measured()`/the full
-- per-frame loop.
M.read_rotor_rpm_pct = read_rotor_rpm_pct
M.read_engine_rpm_pct = read_engine_rpm_pct

-- The estimator's own ring-buffer math and Euler-rate transform, exported
-- for a dedicated real-Lua suite (`tests/test_flight_control_estimator.py`)
-- to drive directly, no DCS mock needed (none of these read a `LoGet*`
-- global).
M.est_ring_new = est_ring_new
M.est_ring_push = est_ring_push
M.est_ring_slope = est_ring_slope
M.configure = configure
M.est_ring_mean = est_ring_mean
M.est_euler_rates = est_euler_rates
M.est_reset = est_reset
M.est_sample = est_sample

-- A test-only accessor for `fc_write_bias.pedals` (the module-private
-- write-bias learner's own state), same posture as the `est_*` exports
-- above: production code never calls this, it exists so a real-Lua test
-- can observe the pedal-ceiling gate's own effect (a sustained pin against
-- the pedal ceiling must leave this value where it was, never read as a
-- write-bias drift) without the flag-gated flight trace, whose own
-- `FLIGHT_TRACE_ENABLED` is computed once at module-load time from
-- `lfs.writedir()` -- a real DCS-only global no test harness mocks.
M.debug_get_write_bias_pedals = function()
    return fc_write_bias.pedals
end

-- Same posture, generalised to any axis -- `write_bias_fast_axes` test
-- coverage needs pitch/roll, not only pedals.
M.debug_get_write_bias = function(axis)
    return fc_write_bias[axis]
end

return M
