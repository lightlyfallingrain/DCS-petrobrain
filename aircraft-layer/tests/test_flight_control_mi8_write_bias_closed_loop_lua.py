"""The Mi-8 cyclic's write-bias path through the FULL output stage (`flight_control.lua`'s
`command_for`/`learn_write_bias`/`write_outputs`), not just the continuous law's own decisions
(`test_mi8_bench_lua.py`'s own closed-loop benches cover those alone). Reuses
`test_flight_control_lua`'s real-interpreter harness (`_run`, the shipped Mi-8 profile) plus a
closed-loop plant combining `TestFastWriteBiasTrim`'s own sortie-fitted argument-settle model
(mechanical trim offset, discrete step toward `written - offset`) with the pitch/roll rate
dynamics `test_mi8_bench_lua.py`'s own bench uses (`TRUE_GP`/`TRUE_GR`/`SETTLE_BY_V`, the "third
flight" fit) -- the one closed-loop model that exercises both the attitude the law reacts to and
the stick argument the write-bias learner reads, each through its own measured lag, rather than
either alone. `_CONFIGURE_MI8`/`_PLANT` are also reused by `test_flight_control_mi8_slip_lua.py`
for the pedal/yaw closed loop.

BL-21 stage 3 review ("a still stick") built this plant to show the move-and-hold cyclic's own
discrete corrections stayed still in between (`_movements`/`_assert_moves_then_holds_still`,
since removed): a genuine property of that law, not of the write-bias learner, and one that does
not hold for the continuous law the owner later chose (it moves every frame, by design -- there
is no "between movements" to be still in). What remains here is the write-bias learner's own
correctness, independent of which cyclic law is flying: a bare cockpit must not drift a false
bias, and a real one present from the take must still be found close to it."""

from __future__ import annotations

import pytest
from test_flight_control_lua import (
    _FLIGHT_PROFILE_LUA,
    _MI8MT_PROFILE_LUA,
    _field,
    _run,
)

_CONFIGURE_MI8 = (
    f'flight_profile.ACTIVE = dofile("{_FLIGHT_PROFILE_LUA.as_posix()}")'
    '.PROFILES["Mi-8MT"]\n'
    f'flight_control.configure(dofile("{_MI8MT_PROFILE_LUA.as_posix()}"))\n'
)

#: The closed-loop plant: `TRUE_GP`/`TRUE_GR`/`SETTLE_BY_V` are `test_mi8_bench_lua.py`'s own
#: "third flight" numbers (duplicated here rather than imported -- that module's own constants
#: are Lua source text, not Python-importable); the argument-settle model (`K`/`STEP_S`,
#: `mech_offset`) is `TestFastWriteBiasTrim._PLANT`'s own sortie fit, extended to both axes. A
#: delay buffer (`DELAY_STEPS`) feeds the rate dynamics so `s`/`l` act on the plant one sim step
#: late, same order as the real actuator lag the bench's own `act_tau_s` stands in for.
_PLANT = """
local RESPONSE = __RESPONSE__
local TRUE_GP = { {100.0, 149.0 * RESPONSE}, {150.0, 149.0 * RESPONSE}, {200.0, 126.1 * RESPONSE} }
local TRUE_GR = { {100.0, 149.0 * RESPONSE}, {150.0, 269.3 * RESPONSE}, {200.0, 280.8 * RESPONSE} }
local SETTLE = { d_p = -3.0, h_p = -2.1, d_r = -4.8, h_r = -3.4 }  -- 150 km/h row
local function interp1(tbl, x)
    if x <= tbl[1][1] then return tbl[1][2] end
    local n = #tbl
    if x >= tbl[n][1] then return tbl[n][2] end
    for i = 1, n - 1 do
        local a, b = tbl[i], tbl[i + 1]
        if x >= a[1] and x <= b[1] then
            local t = (x - a[1]) / (b[1] - a[1])
            return a[2] + t * (b[2] - a[2])
        end
    end
end
local V_KMH = 150.0
local theta, phi, q, p, psi, psi_acc = 0.0, 0.0, 0.0, 0.0, 0.0, 0.0
local theta0, phi0 = 0.0, 0.0
local PITCH_FROM_ROLL = -4.0
local ROLL_FROM_STICK = -20.0
local hist_s, hist_l = {}, {}
local DELAY_STEPS = 3
-- A real trim (`mech_offset`, 0.0 = none) genuinely moves the physical cyclic for the same
-- written command -- both the plant's own attitude response (`plant_step` below) and the stick
-- ARGUMENT readback (`arg_step`) see `written - mech_offset`, never the raw write alone, or the
-- two would disagree about where the stick physically is.
local mech_offset = { pitch = __TRIM_PITCH__, roll = __TRIM_ROLL__ }
local function push_hist(h, v)
    table.insert(h, 1, v)
    while #h > 20 do table.remove(h) end
end
local function lagged(h, cur)
    return h[DELAY_STEPS] or cur
end
local function plant_step(dt)
    local s = lagged(hist_s, (written[2001] or 0.0) - mech_offset.pitch)
    local l = lagged(hist_l, (written[2002] or 0.0) - mech_offset.roll)
    local gp = interp1(TRUE_GP, V_KMH)
    local gr = interp1(TRUE_GR, V_KMH)
    local q_dot = gp * s + PITCH_FROM_ROLL * l + SETTLE.d_p * q + SETTLE.h_p * (theta - theta0)
    local p_dot = gr * l + ROLL_FROM_STICK * s + SETTLE.d_r * p + SETTLE.h_r * (phi - phi0)
    q = q + q_dot * dt
    p = p + p_dot * dt
    theta = theta + q * dt
    phi = phi + p * dt
    local psi_dot = 9.81 * math.tan(phi * math.pi / 180.0) / math.max(V_KMH / 3.6, 5.0) * 180.0 / math.pi
    psi = (psi + psi_dot * dt) % 360.0
    psi_acc = psi_acc + psi_dot * dt
    push_hist(hist_s, (written[2001] or 0.0) - mech_offset.pitch)
    push_hist(hist_l, (written[2002] or 0.0) - mech_offset.roll)
end
-- The stick ARGUMENT: a real DCS cockpit animation follows `LoSetCommand`, lagged, not pinned
-- at rest forever -- `TestFastWriteBiasTrim`'s own discrete-step fit (K approx 0.69 per 0.037 s
-- step, "the flight's own fit").
local STEP_S = 0.037
local K = 0.69
local plant_arg_t = nil
local function arg_step(t)
    if plant_arg_t == nil then
        plant_arg_t = t
        return
    end
    while t - plant_arg_t >= STEP_S do
        plant_arg_t = plant_arg_t + STEP_S
        for _, axis in ipairs({ "pitch", "roll" }) do
            local cmd = written[axis == "pitch" and 2001 or 2002]
            if cmd ~= nil then
                local landed = cmd - mech_offset[axis]
                pilot_args[axis] = landed + K * (pilot_args[axis] - landed)
            end
        end
    end
end
local function set_measured()
    pitch_rad = theta * math.pi / 180.0
    bank_rad = phi * math.pi / 180.0
    ang_z = q * math.pi / 180.0
    ang_x = p * math.pi / 180.0
    ias_mps = V_KMH / 3.6
    heading_rad = psi * math.pi / 180.0
end
pilot_args.pitch = 0.0
pilot_args.roll = 0.0
pilot_args.collective = 0.3
pilot_args.pedals = 0.0
set_measured()
"""


def _run_case(
    *, trim_pitch: float = 0.0, trim_roll: float = 0.0, duration_s: float = 60.0
) -> list[tuple[float, ...]]:
    """Runs a steady, no-goal-change flight through the real module and returns every frame's
    `(t, written_pitch, written_roll, nose_deg, bank_deg, heading_deg, bias_pitch, bias_roll)`."""
    driver = (
        _CONFIGURE_MI8
        + _PLANT.replace("__RESPONSE__", "1.0")
        .replace("__TRIM_PITCH__", repr(trim_pitch))
        .replace("__TRIM_ROLL__", repr(trim_roll))
        + f"""
ap_parked = false
ap_seat = "pilot"
flight_control.request_take(1, 0.0)
set_desired(2, {{ heading_deg = 0.0, ias_kmh = 150.0, alt_m = 1000.0, alt_ref = "agl" }})
local dt = 1.0 / 140.0
local t = 0.0
local n = math.floor({duration_s} / dt)
for i = 1, n do
    t = t + dt
    flight_control.run_flight_control(t)
    plant_step(dt)
    arg_step(t)
    set_measured()
    print(string.format("%.5f %.6f %.6f %.4f %.4f %.4f %.6f %.6f", t, written[2001] or 0.0, written[2002] or 0.0,
        theta, phi, psi, flight_control.debug_get_write_bias("pitch"), flight_control.debug_get_write_bias("roll")))
end
"""
    )
    rows = []
    for line in _run(driver):
        parts = line.split()
        rows.append(tuple(float(p) for p in parts))
    return rows


#: A real trim needs several `write_bias_tau_s` (3.0 s) to fully resolve; the learnt bias
#: (`debug_get_write_bias`, read directly rather than inferred from the write) is compared
#: against this once-converged band of the run, not the first few seconds.
_BIAS_TOL = 0.015


def test_a_real_trim_is_found_without_a_false_one_from_the_bare_cockpit() -> None:
    """Review point b, direct: a cockpit with NO real trim must not drift a "false" bias (the
    review's own finding: "-0.03 although the stand-in cockpit has no trim offset"); one WITH a
    real trim (present from the take, the realistic case -- `TestFastWriteBiasTrim` covers the
    fast-axis pin fit itself in isolation) must still be found close to it, not left at the
    take's own seed."""
    rows_no_trim = _run_case(trim_pitch=0.0, trim_roll=0.0, duration_s=30.0)
    rows_trim = _run_case(trim_pitch=-0.097, trim_roll=-0.272, duration_s=30.0)
    assert abs(rows_no_trim[-1][6]) <= _BIAS_TOL
    assert abs(rows_no_trim[-1][7]) <= _BIAS_TOL
    assert abs(rows_trim[-1][6] - (-0.097)) <= _BIAS_TOL
    assert abs(rows_trim[-1][7] - (-0.272)) <= _BIAS_TOL
    # Steady and level throughout, both cases -- no runaway from a trim present at the take (a
    # brief, decaying bank transient while the estimate is still catching up, peak measured 5.79
    # deg near t=1 s, settled back under 0.1 deg by t=10 s).
    assert max(abs(r[4]) for r in rows_trim) <= 6.5, rows_trim


#: Acceptance (BL-21 stage 3): the trims actually flown, both signs, both axes at once (a round
#: trim rarely lands on one alone, same pairing `TestFastWriteBiasTrim` uses) -- 0 is the bare
#: cockpit already covered above; kept here too so the whole matrix reports from one place.
@pytest.mark.parametrize("trim", [0.0, 0.1, 0.27, 0.46, -0.1, -0.27, -0.46])
def test_plausible_trims_fly_through_for_20s_with_no_runaway(trim: float) -> None:
    rows = _run_case(trim_pitch=trim, trim_roll=trim, duration_s=20.0)
    nose_max = max(abs(r[3]) for r in rows)
    bank_max = max(abs(r[4]) for r in rows)
    # Reported, not just bounded (acceptance): peak nose/bank excursion over the full 20 s --
    # measured up to 13.8/9.9 deg at the largest trim (0.46 on both axes at once), decaying, not
    # a runaway (`handback_nose`/`handback_bank` sit at 45/60 deg).
    assert nose_max <= 20.0, (trim, nose_max, bank_max)
    assert bank_max <= 20.0, (trim, nose_max, bank_max)
    assert abs(rows[-1][6] - trim) <= _BIAS_TOL, (trim, rows[-1])
    assert abs(rows[-1][7] - trim) <= _BIAS_TOL, (trim, rows[-1])


#: BL-21 stage 3 review (point 3, the third mission's own take): the stick was RATE-LIMITED, not
#: exponential, over a long real mechanical distance -- `_PLANT`'s own geometric decay (its tau
#: already matches `fast_write_bias`'s assumption near enough to resolve cleanly, see
#: `TestFastWriteBiasTrim`) cannot reproduce the defect at all. This plant reuses `_PLANT`'s
#: attitude dynamics (`plant_step`) verbatim but replaces `arg_step`'s argument model with a
#: constant-rate creep toward `written - mech_offset[axis]`, same shape as `test_flight_control_
#: lua.py`'s own one-axis reproduction, extended to both axes with the real third-mission
#: magnitudes (pitch 0.80, roll 0.48) so the law's own attitude response can be read off too.
_RATE_LIMITED_PLANT = (
    _PLANT.split("-- The stick ARGUMENT")[0]
    + """
local STEP_S = 0.037
local RATE_PITCH = __RATE_PITCH__
local RATE_ROLL = __RATE_ROLL__
local plant_arg_t = nil
local function arg_step(t)
    if plant_arg_t == nil then
        plant_arg_t = t
        return
    end
    while t - plant_arg_t >= STEP_S do
        plant_arg_t = plant_arg_t + STEP_S
        for _, spec in ipairs({ { "pitch", 2001, RATE_PITCH }, { "roll", 2002, RATE_ROLL } }) do
            local axis, cmd_id, rate = spec[1], spec[2], spec[3]
            local cmd = written[cmd_id]
            if cmd ~= nil then
                local target_arg = cmd - mech_offset[axis]
                local diff = target_arg - pilot_args[axis]
                local step = math.min(math.abs(diff), rate * STEP_S)
                pilot_args[axis] = pilot_args[axis] + step * (diff >= 0.0 and 1.0 or -1.0)
            end
        end
    end
end
local function set_measured()
    pitch_rad = theta * math.pi / 180.0
    bank_rad = phi * math.pi / 180.0
    ang_z = q * math.pi / 180.0
    ang_x = p * math.pi / 180.0
    ias_mps = V_KMH / 3.6
    heading_rad = psi * math.pi / 180.0
end
pilot_args.pitch = 0.0
pilot_args.roll = 0.0
pilot_args.collective = 0.3
pilot_args.pedals = 0.0
set_measured()
"""
)


def test_the_third_missions_own_take_hands_back_with_a_small_nose_and_bank_move() -> (
    None
):
    """BL-21 stage 3 review (point A, the third mission): a rate-limited stick crossing 0.80
    (pitch) / 0.48 (roll) -- real mechanical distances, not synthetic -- must hand back
    (`handback_trim`) rather than commit `fast_write_bias`'s own untrustworthy give-up reading.
    Reports how far the nose and bank move before that hand-back (the real mission's own nose
    reached 26 deg, 3 s after the take, because nothing caught it until the law's own abnormal-
    attitude hand-back; this guard catches it inside the fast fit's own hold window instead,
    measured here at t=0.31 s with the nose at 4.4 deg and the bank at 3.6 deg -- an order of
    magnitude earlier and smaller)."""
    driver = (
        _CONFIGURE_MI8
        + _RATE_LIMITED_PLANT.replace("__RESPONSE__", "1.0")
        .replace("__TRIM_PITCH__", "-0.80")
        .replace("__TRIM_ROLL__", "-0.48")
        .replace("__RATE_PITCH__", "2.6")
        .replace("__RATE_ROLL__", "1.6")
        + """
ap_parked = false
ap_seat = "pilot"
flight_control.request_take(1, 0.0)
set_desired(2, { heading_deg = 0.0, ias_kmh = 150.0, alt_m = 1000.0, alt_ref = "agl" })
local dt = 1.0 / 140.0
local t = 0.0
local nose_max, bank_max = 0.0, 0.0
local n = math.floor(3.0 / dt)
for i = 1, n do
    t = t + dt
    flight_control.run_flight_control(t)
    plant_step(dt)
    arg_step(t)
    set_measured()
    nose_max = math.max(nose_max, math.abs(theta))
    bank_max = math.max(bank_max, math.abs(phi))
    if flight_control.mode_info().mode == "off" then break end
end
flight_control.push_flight_control_state(t + 0.01)
print(sent_lines[#sent_lines])
print(string.format("%.5f %.4f %.4f", t, nose_max, bank_max))
"""
    )
    lines = _run(driver)
    assert _field(lines[0], "fc_mode") == "off", lines[0]
    assert _field(lines[0], "fc_release_reason") == "handback_trim", lines[0]
    t_handback, nose_max, bank_max = (float(x) for x in lines[1].split())
    # The real mission's own hand-back (the law's abnormal-attitude one, not this guard) came 3 s
    # after the take with the nose already at 26 deg; this guard's own hand-back comes inside the
    # fast fit's own hold window (measured: t=0.314 s, nose 4.4 deg, bank 3.6 deg) -- an order of
    # magnitude earlier and smaller than the uncaught real mission.
    assert t_handback <= 0.5, lines[1]
    assert nose_max <= 6.0, lines[1]
    assert bank_max <= 6.0, lines[1]


def test_a_rate_limited_stick_landing_on_a_plausible_trim_is_flown() -> None:
    """Independent review (finding 2, the missing test): a rate-limited stick is not itself a
    sign of a bad take -- every real trim settles at a finite, mechanical rate too. A stick
    crossing a modest, plausible distance (-0.27 pitch / -0.15 roll, both well inside
    `write_bias_bound`) over a real fraction of a second must be flown, not handed back, same as
    the instant-step trims `TestFastWriteBiasTrim` already covers."""
    driver = (
        _CONFIGURE_MI8
        + _RATE_LIMITED_PLANT.replace("__RESPONSE__", "1.0")
        .replace("__TRIM_PITCH__", "-0.27")
        .replace("__TRIM_ROLL__", "-0.15")
        .replace("__RATE_PITCH__", "1.0")
        .replace("__RATE_ROLL__", "1.0")
        + """
ap_parked = false
ap_seat = "pilot"
flight_control.request_take(1, 0.0)
set_desired(2, { heading_deg = 0.0, ias_kmh = 150.0, alt_m = 1000.0, alt_ref = "agl" })
local dt = 1.0 / 140.0
local t = 0.0
local nose_max, bank_max, off_t = 0.0, 0.0, nil
local n = math.floor(5.0 / dt)
for i = 1, n do
    t = t + dt
    flight_control.run_flight_control(t)
    plant_step(dt)
    arg_step(t)
    set_measured()
    nose_max = math.max(nose_max, math.abs(theta))
    bank_max = math.max(bank_max, math.abs(phi))
    if flight_control.mode_info().mode == "off" and off_t == nil then
        off_t = t
    end
end
flight_control.push_flight_control_state(t + 0.01)
print(sent_lines[#sent_lines])
print(string.format("%.5f %.4f %s", nose_max, bank_max, off_t and string.format("%.3f", off_t) or "-"))
"""
    )
    lines = _run(driver)
    assert _field(lines[0], "fc_mode") == "active", lines[0]
    nose_max, bank_max, off_t = lines[1].split()
    # Flown, not handed back, is the point of this test -- the law's own
    # continuous correction, not this guard, owns how tightly the nose
    # and bank then settle (measured: nose 12.8 deg, bank 2.4 deg, both
    # recovering, neither near the real mission's own uncaught 26 deg).
    assert off_t == "-", lines[1]
    assert float(nose_max) <= 20.0, lines[1]
    assert float(bank_max) <= 10.0, lines[1]
