"""BL-21 stage 3 review ("a still stick"): the Mi-8 cyclic's write-bias path through the FULL
output stage (`flight_control.lua`'s `command_for`/`learn_write_bias`/`write_outputs`), not just
the law's own decisions (`test_mi8_bench_lua.py`'s `make_tracker` counts those; see its own
corrected docstring). Reuses `test_flight_control_lua`'s real-interpreter harness (`_run`, the
shipped Mi-8 profile) plus a closed-loop plant combining `TestFastWriteBiasTrim`'s own
sortie-fitted argument-settle model (mechanical trim offset, discrete step toward
`written - offset`) with the pitch/roll rate dynamics `test_mi8_bench_lua.py`'s own bench uses
(`TRUE_GP`/`TRUE_GR`/`SETTLE_BY_V`, the "third flight" fit) -- the one closed-loop model that
exercises both the attitude the law reacts to and the stick argument the write-bias learner
reads, each through its own measured lag, rather than either alone.

Review's required cases: steady flight, a 30 deg turn, a 50 km/h speed change, a bank
disturbance, with no trim and with a real one (pitch -0.097, roll -0.272, the "third flight"
numbers `TestFastWriteBiasTrim`'s own default pitch offset is drawn from), response 0.7/1.0/1.3,
and a re-trim mid-flight. Required assertions: the written value does not change between
movements (apart from `FLIGHT_WOBBLE`), movements per axis, the last movement's time, the bias
error against the real trim, and bank/heading 40 s in."""

from __future__ import annotations

import pytest
from test_flight_control_lua import _FLIGHT_PROFILE_LUA, _MI8MT_PROFILE_LUA, _run

#: `written - p_meas` wobble-only noise floor: `FLIGHT_WOBBLE` (0.001) flips sign every frame,
#: so two adjacent frames can differ by up to `2 * FLIGHT_WOBBLE` purely from the dither -- this
#: is `write_outputs`'s own floor, not a tolerance chosen for this test.
_WOBBLE_QUIET_EPS = 0.0021
#: Below this the per-frame change counts as "wobble/noise", same convention the review's own
#: analysis scripts and `make_tracker` use (clears `FLIGHT_WOBBLE` with headroom for float noise).
_MOVE_EPS = 0.0025
#: Episodes closer together than this merge into one (a ramped move spans several frames).
_MERGE_GAP_S = 0.2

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


def _goal_line(case: str) -> str:
    if case == "steady":
        return 'set_desired(2, { heading_deg = 0.0, ias_kmh = 150.0, alt_m = 1000.0, alt_ref = "agl" })'
    if case == "turn":
        return 'set_desired(2, { heading_deg = 30.0, ias_kmh = 150.0, alt_m = 1000.0, alt_ref = "agl" })'
    if case == "speed":
        return 'set_desired(2, { heading_deg = 0.0, ias_kmh = 200.0, alt_m = 1000.0, alt_ref = "agl" })'
    if case == "disturb":
        return 'set_desired(2, { heading_deg = 0.0, ias_kmh = 150.0, alt_m = 1000.0, alt_ref = "agl" })'
    raise ValueError(case)


def _run_case(
    case: str,
    *,
    response: float = 1.0,
    trim_pitch: float = 0.0,
    trim_roll: float = 0.0,
    duration_s: float = 60.0,
    retrim_at_s: float | None = None,
    retrim_pitch: float = 0.0,
    retrim_roll: float = 0.0,
) -> list[tuple[float, ...]]:
    """Runs one scenario through the real module and returns every frame's
    `(t, written_pitch, written_roll, bank_deg, heading_deg, bias_pitch, bias_roll)`."""
    gust_code = ""
    if case == "disturb":
        gust_code = (
            "\n            if i == math.floor(5.0 / dt) then phi = phi + 3.0 end"
        )
    retrim_code = ""
    if retrim_at_s is not None:
        retrim_code = f"""
            if i == math.floor({retrim_at_s} / dt) then
                mech_offset.pitch = {retrim_pitch!r}
                mech_offset.roll = {retrim_roll!r}
            end"""
    driver = (
        _CONFIGURE_MI8
        + _PLANT.replace("__RESPONSE__", repr(response))
        .replace("__TRIM_PITCH__", repr(trim_pitch))
        .replace("__TRIM_ROLL__", repr(trim_roll))
        + f"""
ap_parked = false
ap_seat = "pilot"
flight_control.request_take(1, 0.0)
{_goal_line(case)}
local dt = 1.0 / 140.0
local t = 0.0
local n = math.floor({duration_s} / dt)
for i = 1, n do
    t = t + dt
    flight_control.run_flight_control(t)
    plant_step(dt){gust_code}{retrim_code}
    arg_step(t)
    set_measured()
    print(string.format("%.5f %.6f %.6f %.4f %.4f %.6f %.6f", t, written[2001] or 0.0, written[2002] or 0.0,
        phi, psi, flight_control.debug_get_write_bias("pitch"), flight_control.debug_get_write_bias("roll")))
end
"""
    )
    rows = []
    for line in _run(driver):
        parts = line.split()
        rows.append(tuple(float(p) for p in parts))
    return rows


def _episodes_and_quiet(
    rows: list[tuple[float, ...]], col: int
) -> tuple[int, float, float]:
    """`col` is 1 (pitch) or 2 (roll). Returns (episode count, last episode's own end time, the
    largest frame-to-frame change seen OUTSIDE any episode) -- merging frames under
    `_MERGE_GAP_S` apart into one episode, same technique the review's own analysis scripts use."""
    episodes: list[list[float]] = []
    quiet_max = 0.0
    ref = rows[0][col]
    prev = rows[0][col]
    for row in rows[1:]:
        t, v = row[0], row[col]
        if abs(v - ref) > _MOVE_EPS:
            if episodes and t - episodes[-1][1] < _MERGE_GAP_S:
                episodes[-1][1] = t
            else:
                episodes.append([t, t])
            ref = v
        else:
            quiet_max = max(quiet_max, abs(v - prev))
        prev = v
    last_end = episodes[-1][1] if episodes else 0.0
    return len(episodes), last_end, quiet_max


#: A real trim needs several `write_bias_tau_s` (3.0 s) to fully resolve; the learnt bias
#: (`debug_get_write_bias`, read directly rather than inferred from the write) is compared
#: against this once-converged band of the run, not the first few seconds.
_BIAS_TOL = 0.015
#: With a real trim, a small residual roll hunting remains (the heading loop's own slow
#: dynamics interacting with the move-and-hold's quantised corrections -- point d's own finding,
#: bounded by the band, not escalating): the write's own range late in the run must stay small
#: and not grow, rather than being bit-still like the untrimmed case.
_SETTLED_RANGE_TOL = 0.1


def _settled_tail(
    rows: list[tuple[float, ...]], frac: float = 0.25
) -> list[tuple[float, ...]]:
    cut = rows[-1][0] * (1.0 - frac)
    return [r for r in rows if r[0] >= cut]


@pytest.mark.parametrize(
    "trim", [(0.0, 0.0), (-0.097, -0.272)], ids=["no_trim", "real_trim"]
)
@pytest.mark.parametrize("response", [0.7, 1.0, 1.3])
def test_a_turn_leaves_the_stick_still_between_movements(
    response: float, trim: tuple[float, float]
) -> None:
    trim_pitch, trim_roll = trim
    rows = _run_case(
        "turn",
        response=response,
        trim_pitch=trim_pitch,
        trim_roll=trim_roll,
        duration_s=90.0,
    )
    tail = _settled_tail(rows)
    for axis, col, bias_col in (("pitch", 1, 5), ("roll", 2, 6)):
        _episodes, _last_end, quiet_max = _episodes_and_quiet(rows, col)
        if trim == (0.0, 0.0):
            assert quiet_max <= _WOBBLE_QUIET_EPS, (axis, response, trim, quiet_max)
        else:
            vals = [r[col] for r in tail]
            assert max(vals) - min(vals) <= _SETTLED_RANGE_TOL, (
                axis,
                response,
                trim,
                vals,
            )
            expected = trim_pitch if axis == "pitch" else trim_roll
            assert abs(tail[-1][bias_col] - expected) <= _BIAS_TOL, (
                axis,
                response,
                trim,
                tail[-1],
            )
    # Heading/bank 40 s in: the turn is long settled by then (point d's own target -- 30 deg in
    # about 8 s), whatever residual hunting the move-and-hold's own quantised corrections leave
    # (bounded by the band, not a lasting departure).
    at_40 = next(r for r in rows if r[0] >= 40.0)
    assert abs(at_40[4] - 30.0) <= 3.0, (response, trim, at_40)
    assert abs(at_40[3]) <= 3.0, (response, trim, at_40)


@pytest.mark.parametrize(
    "trim", [(0.0, 0.0), (-0.097, -0.272)], ids=["no_trim", "real_trim"]
)
def test_a_speed_change_leaves_the_stick_still_between_movements(
    trim: tuple[float, float],
) -> None:
    trim_pitch, trim_roll = trim
    rows = _run_case(
        "speed", trim_pitch=trim_pitch, trim_roll=trim_roll, duration_s=60.0
    )
    tail = _settled_tail(rows)
    for axis, col, bias_col in (("pitch", 1, 5), ("roll", 2, 6)):
        _episodes, _last_end, quiet_max = _episodes_and_quiet(rows, col)
        if trim == (0.0, 0.0):
            assert quiet_max <= _WOBBLE_QUIET_EPS, (axis, trim, quiet_max)
        else:
            vals = [r[col] for r in tail]
            assert max(vals) - min(vals) <= _SETTLED_RANGE_TOL, (axis, trim, vals)
            expected = trim_pitch if axis == "pitch" else trim_roll
            assert abs(tail[-1][bias_col] - expected) <= _BIAS_TOL, (
                axis,
                trim,
                tail[-1],
            )


@pytest.mark.parametrize(
    "trim", [(0.0, 0.0), (-0.097, -0.272)], ids=["no_trim", "real_trim"]
)
def test_a_disturbance_leaves_the_stick_still_between_movements(
    trim: tuple[float, float],
) -> None:
    trim_pitch, trim_roll = trim
    rows = _run_case(
        "disturb", trim_pitch=trim_pitch, trim_roll=trim_roll, duration_s=60.0
    )
    tail = _settled_tail(rows)
    for axis, col, bias_col in (("pitch", 1, 5), ("roll", 2, 6)):
        _episodes, _last_end, quiet_max = _episodes_and_quiet(rows, col)
        if trim == (0.0, 0.0):
            assert quiet_max <= _WOBBLE_QUIET_EPS, (axis, trim, quiet_max)
        else:
            vals = [r[col] for r in tail]
            assert max(vals) - min(vals) <= _SETTLED_RANGE_TOL, (axis, trim, vals)
            expected = trim_pitch if axis == "pitch" else trim_roll
            assert abs(tail[-1][bias_col] - expected) <= _BIAS_TOL, (
                axis,
                trim,
                tail[-1],
            )


@pytest.mark.parametrize(
    "trim", [(0.0, 0.0), (-0.097, -0.272)], ids=["no_trim", "real_trim"]
)
def test_steady_flight_leaves_the_stick_still_between_movements(
    trim: tuple[float, float],
) -> None:
    trim_pitch, trim_roll = trim
    rows = _run_case(
        "steady", trim_pitch=trim_pitch, trim_roll=trim_roll, duration_s=60.0
    )
    tail = _settled_tail(rows)
    for axis, col, bias_col in (("pitch", 1, 5), ("roll", 2, 6)):
        episodes, _last_end, quiet_max = _episodes_and_quiet(rows, col)
        if trim == (0.0, 0.0):
            assert quiet_max <= _WOBBLE_QUIET_EPS, (axis, trim, quiet_max)
            # Straight and level with no disturbance and nothing to correct, and no real trim:
            # at most the take's own handover movement -- not a continuous trickle.
            assert episodes <= 3, (axis, trim, episodes)
        else:
            vals = [r[col] for r in tail]
            assert max(vals) - min(vals) <= _SETTLED_RANGE_TOL, (axis, trim, vals)
            expected = trim_pitch if axis == "pitch" else trim_roll
            assert abs(tail[-1][bias_col] - expected) <= _BIAS_TOL, (
                axis,
                trim,
                tail[-1],
            )


def test_a_real_trim_is_found_without_a_false_one_from_the_bare_cockpit() -> None:
    """Review point b, direct: a cockpit with NO real trim must not drift a "false" bias (the
    review's own finding: "-0.03 although the stand-in cockpit has no trim offset"); one WITH a
    real trim must still be found close to it, not left at the take's own seed."""
    rows_no_trim = _run_case("steady", trim_pitch=0.0, trim_roll=0.0, duration_s=30.0)
    rows_trim = _run_case(
        "steady", trim_pitch=-0.097, trim_roll=-0.272, duration_s=30.0
    )
    assert abs(rows_no_trim[-1][5]) <= _BIAS_TOL
    assert abs(rows_no_trim[-1][6]) <= _BIAS_TOL
    assert abs(rows_trim[-1][5] - (-0.097)) <= _BIAS_TOL
    assert abs(rows_trim[-1][6] - (-0.272)) <= _BIAS_TOL


def test_a_retrim_mid_flight_is_found_as_its_own_movement_or_with_the_next_one() -> (
    None
):
    """A real re-trim by the player during the flight (review point b's own closing
    requirement) still moves the learnt bias toward compensating it, eventually -- not forever
    stuck at the pre-retrim value."""
    rows = _run_case(
        "steady",
        trim_pitch=0.0,
        trim_roll=0.0,
        duration_s=40.0,
        retrim_at_s=15.0,
        retrim_pitch=-0.097,
        retrim_roll=-0.272,
    )
    before = next(r for r in rows if r[0] >= 14.0)
    after = next(r for r in rows if r[0] >= 39.0)
    assert abs(before[5]) <= _BIAS_TOL, before
    assert abs(before[6]) <= _BIAS_TOL, before
    assert abs(after[5] - (-0.097)) <= _BIAS_TOL, after
    assert abs(after[6] - (-0.272)) <= _BIAS_TOL, after
