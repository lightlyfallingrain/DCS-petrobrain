"""BL-B154 Stage 1 (`plans/flight-law-one-law/plan.md`, section 1 with the values of 1.13, sections
3 and 6): the one flight law, `Petrobrain/flight_law_one.lua`, run in a real Lua interpreter.

Petrobrain is a hobby add-on for the DCS World flight-simulation video game; the "law" here is the
Lua code that flies the simulated Mi-24P for the player's AI copilot.

Two kinds of test. The unit tests drive the law's own functions and `update` on hand-made inputs
(the plan's test letters are in each docstring). The bench tests fly the law against the toy
plant `tests/one_law_toy.lua` (section 6, "Toy plant": sanity only, no tuning on it), with the
estimator's real signal module in the loop; (o4) is Stage 1's bench gate. A case that does not
pass is recorded `xfail(strict=False)` with its numbers, untuned (plan section 7, Stage 1): the
numbers are in `plans/flight-law-one-law/implementation-stage1.md`.

Skips without a Lua interpreter on `PATH`."""

from __future__ import annotations

import math
import shutil
import subprocess
import tempfile
from pathlib import Path

import pytest

_TESTS_DIR = Path(__file__).resolve().parent
_PETROBRAIN_DIR = _TESTS_DIR.parent / "dcs-export" / "Petrobrain"
_LAW_LUA = _PETROBRAIN_DIR / "flight_law_one.lua"
_SIGNALS_LUA = _PETROBRAIN_DIR / "flight_signals.lua"
_PROFILE_LUA = _PETROBRAIN_DIR / "flight_profile.lua"
_TOY_LUA = _TESTS_DIR / "one_law_toy.lua"

_EXEC_TOOLS: tuple[str, ...] = ("luajit", "lua5.5", "lua5.1", "lua")

_PREAMBLE = f"""
P = dofile("{_PROFILE_LUA.as_posix()}").PROFILES["Mi-24P"]
CFG = P.one_law
L = dofile("{_LAW_LUA.as_posix()}")
S = dofile("{_SIGNALS_LUA.as_posix()}")
T = dofile("{_TOY_LUA.as_posix()}")
LIMITS = T.LIMITS
NAN = 0.0 / 0.0
-- A signal absent from `measured.sig` (a table literal cannot hold nil).
MISSING = {{}}
function show(v)
    if v == nil then return "nil" end
    if type(v) ~= "number" then return tostring(v) end
    if v ~= v then return "nan" end
    if v == math.huge then return "inf" end
    if v == -math.huge then return "-inf" end
    return string.format("%.9f", v)
end
-- The whole profile with some `one_law` fields replaced.
function with_cfg(over)
    local c = {{}}
    for k, v in pairs(CFG) do c[k] = v end
    for k, v in pairs(over) do c[k] = v end
    local p = {{}}
    for k, v in pairs(P) do p[k] = v end
    p.one_law = c
    return p
end
-- A steady level state at 200 km/h with the estimator's signals filled in;
-- `sig_over` and `over` replace fields.
function measured_at(over, sig_over)
    local sig = {{
        ctl = {{ pitch = 0.05, roll = -0.02, collective = -0.40, pedals = 0.10 }},
        q_dot = 0.0, p_dot = 0.0, r_dot = 0.0, a_u_lift = 0.0, load = 1.0, aoa = -2.3,
        rpm = 95.0, rpm_rate = 0.0, eng = 92.0,
    }}
    for k, v in pairs(sig_over or {{}}) do
        if v == MISSING then sig[k] = nil else sig[k] = v end
    end
    local m = {{
        pitch_deg = -2.3, bank_deg = 0.0, psi_deg = 10.0, ias_mps = 200.0 / 3.6,
        v_t_mps = 200.0 / 3.6, w_mps = 0.0, h_m = 500.0, asl_m = 600.0, asl_valid = true,
        ias_valid = true, bank_valid = true, p_deg_s = 0.0, q_deg_s = 0.0, r_deg_s = 0.0,
        a_f = 0.0, a_r = 0.0, a_u = 0.0, theta_dot_deg_s = 0.0, phi_dot_deg_s = 0.0,
        psi_dot_deg_s = 0.0, phi_bar = 0.0, ball = P.ball_centre, sig = sig,
    }}
    for k, v in pairs(over or {{}}) do m[k] = v end
    return m
end
-- The command the cockpit in `measured_at` shows, law domain.
COMMAND = {{ pitch = 0.05, roll = -0.02, collective = 0.40, pedals = 0.10 }}
function take(m, profile)
    return L.init_at_take(m or measured_at(), LIMITS, COMMAND, nil, profile or P)
end
"""


def _run(driver: str) -> list[str]:
    exe = next((found for tool in _EXEC_TOOLS if (found := shutil.which(tool))), None)
    if exe is None:
        pytest.skip(f"no Lua interpreter on PATH (tried: {', '.join(_EXEC_TOOLS)})")
    with tempfile.NamedTemporaryFile(
        mode="w", suffix=".lua", delete=False, encoding="utf-8"
    ) as handle:
        handle.write(_PREAMBLE + driver)
        path = handle.name
    try:
        result = subprocess.run(
            [exe, path], capture_output=True, text=True, check=False, timeout=300
        )
    finally:
        Path(path).unlink(missing_ok=True)
    assert result.returncode == 0, result.stderr
    return result.stdout.split()


def _num(token: str) -> float | None:
    if token == "nil":
        return None
    return float(token)


def _nums(tokens: list[str]) -> list[float]:
    out = []
    for token in tokens:
        value = _num(token)
        assert value is not None, tokens
        out.append(value)
    return out


# ---------------------------------------------------------------------------------------------
# Take, rest, outputs
# ---------------------------------------------------------------------------------------------


def test_the_take_writes_the_captured_command_exactly() -> None:
    """Nothing jumps at a take: `outputs` on the take state gives the captured command back, bit
    for bit, in the law domain."""
    out = _run(
        """
local st = take()
local o = L.outputs(st, measured_at(), P)
print(string.format("%.17g %.17g %.17g %.17g", o.pitch, o.roll, o.collective, o.pedals))
"""
    )
    assert _nums(out) == [0.05, -0.02, 0.40, 0.10]


def test_at_rest_the_controls_stay_where_they_are() -> None:
    """Plan 1.9: at rest the wanted values equal the measured ones, so nothing moves: the
    controls are the trim. Thirty steps of a steady state from a take move no control."""
    out = _run(
        """
local st = take()
local m = measured_at()
local worst = 0.0
for i = 1, 30 do
    st = L.update(st, 0.038, m, LIMITS, P)
    local o = L.outputs(st, m, P)
    worst = math.max(worst, math.abs(o.pitch - COMMAND.pitch), math.abs(o.roll - COMMAND.roll),
        math.abs(o.collective - COMMAND.collective), math.abs(o.pedals - COMMAND.pedals))
end
print(show(worst))
"""
    )
    assert _nums(out)[0] < 1e-9


def test_the_wanted_rates_are_traced_every_step() -> None:
    """(i): the wanted body rates, control left, the pace and the collective's line are on the
    trace line of every law step."""
    out = _run(
        """
local st = take()
for i = 1, 3 do
    st = L.update(st, 0.038, measured_at(), LIMITS, P)
    print(L.trace_fields(st))
end
"""
    )
    line = " ".join(out)
    for label in (
        "ol_q_s=",
        "ol_p_s=",
        "ol_r_s=",
        "ol_left=",
        "ol_pace=",
        "ol_lim=",
        "ol_hb=",
    ):
        assert line.count(label) == 3, label
    assert "ol_q_s=nil" not in line


# ---------------------------------------------------------------------------------------------
# The matrix: cells by load and the lift cell
# ---------------------------------------------------------------------------------------------


def test_the_cyclic_cells_grow_with_load_and_stay_inside_their_bounds() -> None:
    """(a): the stick and roll cells are monotonic in load and, for any load from -5 to +10 g,
    stay inside the cells at 0.5 and 2.0 g; a non-finite load sizes no cell."""
    out = _run(
        """
local prev_p, prev_r = -1, -1
local mono, lo_p, hi_p, lo_r, hi_r = true, math.huge, -math.huge, math.huge, -math.huge
for i = -50, 100 do
    local gp, gr = L.cyclic_cells(200.0, i / 10.0, CFG)
    if gp < prev_p or gr < prev_r then mono = false end
    prev_p, prev_r = gp, gr
    lo_p, hi_p = math.min(lo_p, gp), math.max(hi_p, gp)
    lo_r, hi_r = math.min(lo_r, gr), math.max(hi_r, gr)
end
print(tostring(mono), show(lo_p), show(hi_p), show(lo_r), show(hi_r))
local a, b = L.cyclic_cells(200.0, NAN, CFG)
local c, d = L.cyclic_cells(200.0, math.huge, CFG)
print(show(a), show(b), show(c), show(d))
"""
    )
    assert out[0] == "true"
    lo_p, hi_p, lo_r, hi_r = _nums(out[1:5])
    k_v_200 = 0.99
    assert lo_p == pytest.approx(k_v_200 * (29 + 30 * 0.5))
    assert hi_p == pytest.approx(k_v_200 * (29 + 30 * 2.0))
    assert lo_r == pytest.approx(60 + 92 * 0.5)
    assert hi_r == pytest.approx(60 + 92 * 2.0)
    assert out[5:] == ["nil", "nil", "nil", "nil"]


def test_the_lift_cell_follows_bank_and_nose_and_never_falls_under_half() -> None:
    """(w): 6.5 level, 0.77 of it at 40 deg of bank, never under half of it at any bank or nose
    angle, and none with a non-finite bank or nose."""
    out = _run(
        """
print(show(L.lift_cell(0.0, 0.0, CFG)), show(L.lift_cell(40.0, 0.0, CFG)))
local lowest = math.huge
for b = -180, 180, 5 do
    for n = -90, 90, 5 do
        lowest = math.min(lowest, L.lift_cell(b, n, CFG))
    end
end
print(show(lowest), show(L.lift_cell(NAN, 0.0, CFG)), show(L.lift_cell(0.0, math.huge, CFG)))
"""
    )
    level, at40, lowest = _nums(out[:3])
    assert level == pytest.approx(6.5)
    assert at40 / level == pytest.approx(math.cos(math.radians(40.0)), abs=1e-9)
    assert at40 / level == pytest.approx(0.77, abs=0.005)
    assert lowest == pytest.approx(0.5 * 6.5)
    assert out[3:] == ["nil", "nil"]


def test_a_non_finite_bank_moves_no_collective() -> None:
    """(w): with the bank missing the lift row has no cell, so the collective holds (NaN out: the
    output stage keeps its last write and hands back if it lasts)."""
    out = _run(
        """
local st = take()
st = L.update(st, 0.038, measured_at({ bank_deg = NAN, bank_valid = false }), LIMITS, P)
local o = L.outputs(st, measured_at(), P)
print(show(o.collective))
"""
    )
    assert out == ["nan"]


# ---------------------------------------------------------------------------------------------
# The non-finite rule
# ---------------------------------------------------------------------------------------------


@pytest.mark.parametrize("bad", ["NAN", "math.huge", "-math.huge", "MISSING"])
@pytest.mark.parametrize(
    ("signal", "axes"),
    [
        ("load", ("pitch", "roll")),
        ("q_dot", ("pitch",)),
        ("p_dot", ("roll",)),
        ("a_u_lift", ("collective",)),
        ("rpm", ("collective",)),
    ],
)
def test_a_missing_signal_holds_the_controls_that_need_it(
    signal: str, axes: tuple[str, ...], bad: str
) -> None:
    """Plan 1.1, the non-finite rule: a non-finite or missing signal makes the rows that need it
    move nothing for the step (NaN out, so the output stage holds and the output hold hands back
    if it lasts); the other controls still fly. Never a plausible stand-in."""
    out = _run(
        f"""
local st = take()
st = L.update(st, 0.038, measured_at(nil, {{ {signal} = {bad} }}), LIMITS, P)
local o = L.outputs(st, measured_at(), P)
print(show(o.pitch), show(o.roll), show(o.collective), show(o.pedals))
"""
    )
    values = dict(zip(("pitch", "roll", "collective", "pedals"), out, strict=False))
    for axis, value in values.items():
        if axis in axes:
            assert value == "nan", (axis, out)
        else:
            assert value != "nan", (axis, out)


@pytest.mark.parametrize("bad", ["NAN", "math.huge", "-math.huge"])
def test_a_non_finite_cockpit_position_holds_that_control(bad: str) -> None:
    out = _run(
        f"""
local st = take()
local sig_ctl = {{ pitch = {bad}, roll = -0.02, collective = -0.40, pedals = 0.10 }}
st = L.update(st, 0.038, measured_at(nil, {{ ctl = sig_ctl }}), LIMITS, P)
local o = L.outputs(st, measured_at(), P)
print(show(o.pitch), show(o.roll), show(o.collective))
"""
    )
    assert out[0] == "nan"
    assert out[1] != "nan" and out[2] != "nan"


def test_a_missing_angle_of_attack_drops_the_expectation_and_keeps_the_correction() -> (
    None
):
    """(c): a non-finite angle of attack gives no expected stick; the stick still moves on the
    measured nose."""
    out = _run(
        """
print(show(L.state_factor(NAN, 0.4, 0.3, 55.0, 200.0, CFG)))
print(show(L.expected_stick(0.01, nil, 200.0, 0.038, CFG)))
local st = take()
st = L.update(st, 0.038, measured_at(nil, { aoa = NAN, q_dot = 5.0 }), LIMITS, P)
print(show(L.outputs(st, measured_at(), P).pitch))
"""
    )
    assert out[0] == "nil"
    assert _num(out[1]) == 0.0
    pitch = _num(out[2])
    assert pitch is not None and pitch < 0.05  # forward against an unasked nose-up


# ---------------------------------------------------------------------------------------------
# Control left and the collective's lines: one dial, no edges
# ---------------------------------------------------------------------------------------------


def test_no_step_anywhere_in_control_left() -> None:
    """(b): sweeping `left` from 1.2 to -0.5 in steps of 0.01, the collective's line, the pace's
    target and each row weight change by no more than their slopes allow (the line k_left x
    0.01; the pace 0.01 / left_pace; the weight 0.01 / 0.1^2 at its floor)."""
    out = _run(
        """
local d_line, d_pace, d_w = 0.0, 0.0, 0.0
local pl, pp, pw = nil, nil, nil
for i = 120, -50, -1 do
    local left = i / 100.0
    local line = L.line_left(left, CFG)
    local pace = math.max(CFG.pace_min, math.min(1.0, left / CFG.left_pace))
    local w = 1.0 / math.max(left, CFG.left_weight_floor)
    if pl then
        d_line = math.max(d_line, math.abs(line - pl))
        d_pace = math.max(d_pace, math.abs(pace - pp))
        d_w = math.max(d_w, math.abs(w - pw))
    end
    pl, pp, pw = line, pace, w
end
print(show(d_line), show(d_pace), show(d_w))
print(show(L.line_left(0.6, CFG)), show(L.line_left(0.4, CFG)), show(L.line_left(0.2, CFG)))
"""
    )
    d_line, d_pace, d_w, at06, at04, at02 = _nums(out)
    # Printed to 9 decimals, so the slopes are compared to 1e-8.
    assert d_line <= 2.0 * 0.01 + 1e-8
    assert d_pace <= 0.01 / 0.6 + 1e-8
    assert d_w <= 0.01 / 0.1**2 + 1e-8
    # The three points of 1.8: the full pace at 0.6 left, no rise at 0.4, the full pace down at 0.2.
    assert (at06, at04, at02) == pytest.approx((0.4, 0.0, -0.4))


def test_control_left_has_no_sign_test() -> None:
    """(g): sweeping the rate through the wanted rate, and `need` through zero, `left` changes by
    no more than a set small amount per step; a rate equal to the wanted rate adds nothing."""
    out = _run(
        """
local cell = 59.0
local worst, prev = 0.0, nil
for i = -100, 100 do
    local left = L.control_left(0.1, 0.0, 5.0 + i / 10.0, 5.0, cell, CFG.t_stop_s)
    if prev then worst = math.max(worst, math.abs(left - prev)) end
    prev = left
end
local _, need_equal = L.control_left(0.1, 0.0, 7.0, 7.0, cell, CFG.t_stop_s)
local worst2, prev2 = 0.0, nil
for i = -100, 100 do
    local left = L.control_left(i / 100.0, 0.0, 0.0, 0.0, cell, CFG.t_stop_s)
    if prev2 then worst2 = math.max(worst2, math.abs(left - prev2)) end
    prev2 = left
end
print(show(worst), show(need_equal), show(worst2))
"""
    )
    worst, need_equal, worst2 = _nums(out)
    assert worst <= 0.1 / (59.0 * 0.7) + 1e-8
    assert need_equal == pytest.approx(0.1)
    assert worst2 <= 0.01 + 1e-8


def test_the_rotor_rpm_line_looks_ahead() -> None:
    """(k): steady at 90 % the line is at its top; falling at 2 % per second from 91 % it is
    below its top (91 % is the corner itself: 1 s ahead it reads 89 %, where the full pace ends,
    so the case is taken just under it, at 90.9 %); sweeping the rate from -5 to +5 % per second
    and the RPM from 95 % to 84 % changes it by no more than its slope allows; a missing level
    gives no line (the collective holds); a missing rate uses the level alone."""
    out = _run(
        """
print(show(L.line_rpm(90.0, 0.0, 92.0, CFG)), show(L.line_rpm(90.9, -2.0, 92.0, CFG)))
local worst, prev = 0.0, nil
for i = -50, 50 do
    local v = L.line_rpm(88.5, i / 10.0, 92.0, CFG)
    if prev then worst = math.max(worst, math.abs(v - prev)) end
    prev = v
end
local worst2, prev2 = 0.0, nil
for i = 950, 840, -1 do
    local v = L.line_rpm(i / 10.0, 0.0, 92.0, CFG)
    if prev2 then worst2 = math.max(worst2, math.abs(v - prev2)) end
    prev2 = v
end
print(show(worst), show(worst2))
print(show(L.line_rpm(NAN, 0.0, 92.0, CFG)), show(L.line_rpm(nil, 0.0, 92.0, CFG)),
    show(L.line_rpm(88.5, NAN, 92.0, CFG)), show(L.line_rpm(88.5, nil, 92.0, CFG)))
"""
    )
    top, falling, worst, worst2 = _nums(out[:4])
    assert top == pytest.approx(0.4)
    assert falling < 0.4
    assert worst <= 0.4 * 1.0 * 0.1 + 1e-8
    assert worst2 <= 0.4 * 0.1 + 1e-8
    assert out[4:6] == ["nil", "nil"]
    assert _num(out[6]) == pytest.approx(0.2) and _num(out[7]) == pytest.approx(0.2)


def test_the_engine_factor() -> None:
    """(r): 1 at 86 % engine RPM and above, 2 at 83.5 % and at 60 %; sweeping engine RPM from 95 %
    to 60 % changes the rotor line by no more than a set small amount per step at margins of
    +10 %, +0.5 %, 0 and -1 %; with the margin negative the factor changes nothing; a missing
    engine RPM gives no raise, leaves a lowering as it is, and never uses a stand-in."""
    out = _run(
        """
print(show(L.engine_factor(86.0, CFG)), show(L.engine_factor(95.0, CFG)),
    show(L.engine_factor(83.5, CFG)), show(L.engine_factor(60.0, CFG)), show(L.engine_factor(NAN, CFG)))
for _, margin in ipairs({ 10.0, 0.5, 0.0, -1.0 }) do
    local worst, prev, lo, hi = 0.0, nil, math.huge, -math.huge
    for i = 950, 600, -1 do
        local v = L.line_rpm(88.0 + margin, 0.0, i / 10.0, CFG)
        if prev then worst = math.max(worst, math.abs(v - prev)) end
        prev = v
        lo, hi = math.min(lo, v), math.max(hi, v)
    end
    print(show(worst), show(lo), show(hi))
end
print(show(L.line_rpm(98.0, 0.0, nil, CFG)), show(L.line_rpm(87.0, 0.0, nil, CFG)),
    show(L.line_rpm(87.0, 0.0, 95.0, CFG)))
"""
    )
    assert _nums(out[:4]) == pytest.approx([1.0, 1.0, 2.0, 2.0])
    assert out[4] == "nil"
    sweeps = [_nums(out[5 + 3 * i : 8 + 3 * i]) for i in range(4)]
    for worst, _lo, _hi in sweeps:
        assert worst <= 0.4 * 0.04 + 1e-9
    _w, lo_neg, hi_neg = sweeps[3]
    assert lo_neg == hi_neg == pytest.approx(-0.4)
    no_eng_raise, no_eng_lower, eng_lower = _nums(out[17:20])
    assert no_eng_raise == 0.0
    assert no_eng_lower == eng_lower == pytest.approx(-0.4)


def test_the_blade_stall_line_has_no_step() -> None:
    """(f): the stall line from 270 to 340 km/h: full pace at 295 and below, no rise at 315, the
    full pace down from 335, and no step on the way."""
    out = _run(
        """
local worst, prev = 0.0, nil
for i = 2700, 3400 do
    local v = L.line_stall(i / 10.0, 315.0, CFG)
    if prev then worst = math.max(worst, math.abs(v - prev)) end
    prev = v
end
print(show(worst), show(L.line_stall(295.0, 315.0, CFG)), show(L.line_stall(315.0, 315.0, CFG)),
    show(L.line_stall(335.0, 315.0, CFG)))
"""
    )
    worst, at295, at315, at335 = _nums(out)
    assert worst <= 0.02 * 0.1 + 1e-12
    assert (at295, at315, at335) == pytest.approx((0.4, 0.0, -0.4))


def test_lift_available_is_continuous_and_full_with_every_line_free() -> None:
    """(q): the collective's ceiling is continuous where the raise rate passes zero and is the
    travel stop with every line free."""
    out = _run(
        """
print(show(L.collective_ceiling(0.3, 1e-9, CFG)), show(L.collective_ceiling(0.3, -1e-9, CFG)),
    show(L.collective_ceiling(0.3, CFG.c_pace, CFG)), show(L.collective_ceiling(0.3, -0.4, CFG)))
"""
    )
    above, below, free, down = _nums(out)
    assert above == pytest.approx(below, abs=1e-8)
    assert free == pytest.approx(1.0)
    assert down == pytest.approx(0.3 - 0.4 * 1.0)


def test_the_smallest_line_bounds_the_raise_and_a_missing_rpm_freezes_the_collective() -> (
    None
):
    out = _run(
        """
local inp = { rpm = 88.5, rpm_rate = 0.0, eng = 92.0, ias_kmh = 200.0 }
local up, down, reason = L.collective_rates(0.9, inp, LIMITS, P)
print(show(up), show(down), reason)
up, down, reason = L.collective_rates(0.3, inp, LIMITS, P)
print(show(up), show(down), reason)
inp.rpm = nil
up, down, reason = L.collective_rates(0.9, inp, LIMITS, P)
print(show(up), show(down), reason)
"""
    )
    assert _nums(out[0:2]) == pytest.approx([0.2, 0.4]) and out[2] == "rpm"
    assert _nums(out[3:5]) == pytest.approx([-0.2, 0.4]) and out[5] == "left"
    assert _nums(out[6:8]) == [0.0, 0.0] and out[8] == "rpm_missing"


# ---------------------------------------------------------------------------------------------
# Pace, slack, references, sharing, direction, wanted turning
# ---------------------------------------------------------------------------------------------


def test_the_pace_falls_and_recovers_at_its_bounds() -> None:
    """(n): pace never falls faster than 2.0 per second nor recovers faster than 0.5 per second;
    a missing `left` holds it; `left_pace` 0 switches it off."""
    out = _run(
        """
print(show(L.pace_step(1.0, -0.5, 0.038, CFG)), show(L.pace_step(0.3, 1.0, 0.038, CFG)),
    show(L.pace_step(0.7, nil, 0.038, CFG)), show(L.pace_step(0.5, 0.0, 0.038, with_cfg({ left_pace = 0.0 }).one_law)))
"""
    )
    fallen, risen, held, off = _nums(out)
    assert fallen == pytest.approx(1.0 - 2.0 * 0.038)
    assert risen == pytest.approx(0.3 + 0.5 * 0.038)
    assert held == 0.7
    assert off == pytest.approx(0.5 + 0.5 * 0.038)


def test_a_slack_value_moves_at_most_two_per_second() -> None:
    """(n): a held heading's slack is 0; from 1 it moves there at no more than 2.0 per second."""
    out = _run(
        """
local st = take()
st.slack = { f = 1.0, r = 1.0, u = 1.0 }
st = L.update(st, 0.038, measured_at(), LIMITS, P)
print(show(st.slack.r))
"""
    )
    assert _nums(out)[0] == pytest.approx(1.0 - 2.0 * 0.038)


def test_a_reference_moves_as_an_s_and_a_new_goal_steps_nothing() -> None:
    """1.2: a height reference from rest to a goal 100 m up: its acceleration changes by at most
    the jerk times the step, its rate never passes the climb bound, and it reaches the goal.
    A new goal mid-change moves nothing in one step: only the goal changed."""
    out = _run(
        """
local row = { v_lo = -8.0, v_hi = 8.0, a_max = 2.0, j_max = 1.1, t_a = 2.0 }
local ref = { x = 0.0, v = 0.0, a = 0.0 }
local worst_da, max_v = 0.0, 0.0
for i = 1, 1200 do
    local prev = ref
    ref = L.advance_reference(ref, 100.0 - ref.x, 0.0, row, 0.038, 1.0)
    worst_da = math.max(worst_da, math.abs(ref.a - prev.a))
    max_v = math.max(max_v, ref.v)
    if i == 300 then
        local before = ref
        local after = L.advance_reference(ref, 50.0 - ref.x, 0.0, row, 0.038, 1.0)
        print(show(math.abs(after.a - before.a)), show(math.abs(after.v - before.v)))
    end
end
print(show(worst_da), show(max_v), show(ref.x))
"""
    )
    da_new, dv_new, worst_da, max_v, final_x = _nums(out)
    assert da_new <= 1.1 * 0.038 + 1e-12
    assert dv_new <= 2.0 * 0.038 + 1e-12
    assert worst_da <= 1.1 * 0.038 + 1e-12
    assert max_v <= 8.0 + 1e-9
    assert final_x == pytest.approx(100.0, abs=1.0)


def test_sharing_takes_the_shortage_by_slack() -> None:
    """1.4: with lift enough nothing changes; short of lift, only what has slack gives, and the
    climb the floor needs (slack 0) keeps its whole size."""
    out = _run(
        """
local f, r, u, k = L.share_lift(1.0, 3.0, 2.0, 2.0, { f = 1.0, r = 1.0, u = 1.0 })
print(show(f), show(r), show(u), show(k))
f, r, u, k = L.share_lift(1.0, 3.0, 2.0, 1.1, { f = 1.0, r = 0.0, u = 1.0 })
local n = math.sqrt((9.81 + u) ^ 2 + f * f + r * r) / 9.81
print(show(f), show(r), show(u), show(k), show(n))
f, r, u, k = L.share_lift(1.0, 3.0, 3.0, 1.05, { f = 1.0, r = 1.0, u = 0.0 })
print(show(u), show(k))
"""
    )
    first = _nums(out[0:4])
    assert first == [1.0, 3.0, 2.0, 0.0]
    f, r, u, k, n = _nums(out[4:9])
    assert r == 3.0
    assert f < 1.0 and u < 2.0 and 0.0 < k <= 1.0
    assert n == pytest.approx(1.1, abs=1e-4)
    u3, k3 = _nums(out[9:11])
    assert u3 == 3.0 and k3 == 1.0


def test_the_direction_is_bounded_to_the_limits() -> None:
    """1.5 with U64: the wanted nose stays within -20 to +20 deg and the bank within the bank
    limit in force, whatever acceleration is asked."""
    out = _run(
        """
local inp = { theta = -2.0, phi_bar = 0.0, phi = 0.0, a_f = 0.0, a_r = 0.0 }
local th1, ph1 = L.direction(-50.0, 50.0, inp, 1.0, 20.0, CFG)
local th2, ph2 = L.direction(50.0, -50.0, inp, 1.0, 40.0, CFG)
print(show(th1), show(ph1), show(th2), show(ph2))
"""
    )
    assert _nums(out) == pytest.approx([20.0, 20.0, -20.0, -40.0])


def test_the_wanted_nose_and_bank_rates_are_bounded_and_the_correction_is_not() -> None:
    """(m): for a 20 deg step of the nose target the wanted nose rate never passes 6 deg/s and
    never changes by more than 8 deg/s^2; the same for bank with 20 deg/s and 25 deg/s^2; an
    unasked nose rate of 18 deg/s is met with the correction's bound of 20 deg/s^2, not slowed by
    the 6 deg/s."""
    out = _run(
        """
local want = { theta_dot = 0.0, phi_dot = 0.0 }
local inp = { theta = 0.0, phi = 0.0, q = 0.0, p = 0.0 }
local max_t, max_dt, max_p, max_dp = 0.0, 0.0, 0.0, 0.0
for i = 1, 200 do
    local out = L.wanted_turning(want, 20.0, 40.0, 0.0, inp, 0.038, CFG)
    max_dt = math.max(max_dt, math.abs(out.theta_dot - want.theta_dot))
    max_dp = math.max(max_dp, math.abs(out.phi_dot - want.phi_dot))
    max_t = math.max(max_t, math.abs(out.theta_dot))
    max_p = math.max(max_p, math.abs(out.phi_dot))
    want = { theta_dot = out.theta_dot, phi_dot = out.phi_dot }
end
print(show(max_t), show(max_dt), show(max_p), show(max_dp))
local unasked = L.wanted_turning({ theta_dot = 0.0, phi_dot = 0.0 }, 0.0, 0.0, 0.0,
    { theta = 0.0, phi = 0.0, q = 18.0, p = 0.0 }, 0.038, CFG)
print(show(unasked.q_dot))
"""
    )
    max_t, max_dt, max_p, max_dp, q_dot = _nums(out)
    assert max_t <= 6.0 + 1e-12 and max_dt <= 8.0 * 0.038 + 1e-12
    assert max_p <= 20.0 + 1e-12 and max_dp <= 25.0 * 0.038 + 1e-12
    assert q_dot == pytest.approx(-20.0)


# ---------------------------------------------------------------------------------------------
# The solve
# ---------------------------------------------------------------------------------------------


def test_the_solve_inverts_the_matrix_and_re_solves_at_a_stop() -> None:
    """1.7 and 1.8: unbounded, the solve gives the controls whose effect is the asked change.
    With the stick at its bound it is fixed there and the remaining rows are solved again for the
    free controls: the roll stick takes the stick's cross effect out of the roll row (the pitch
    row's small claim on the roll stick, -4 against 152, leaves a residue well under 1 deg/s^2)."""
    out = _run(
        """
local rows = {
    { g = { s = 59.0, l = -4.0, c = 0.0 }, e = 5.9, w = 1.0 },
    { g = { s = -20.0, l = 152.0, c = 0.0 }, e = 0.0, w = 1.0 },
    { g = { s = 2.4, l = 0.0, c = 6.5 }, e = 0.0, w = 1e-4 },
}
local base = { s = 0.0, l = 0.0, c = 0.0 }
local open = { s = 9.0, l = 9.0, c = 9.0 }
local lo = { s = -9.0, l = -9.0, c = -9.0 }
local cmd = L.solve(rows, { "s", "l", "c" }, base, lo, open)
print(show(59.0 * cmd.s - 4.0 * cmd.l), show(-20.0 * cmd.s + 152.0 * cmd.l), show(2.4 * cmd.s + 6.5 * cmd.c))
local hi = { s = 0.05, l = 9.0, c = 9.0 }
cmd = L.solve(rows, { "s", "l", "c" }, base, lo, hi)
print(show(cmd.s), show(-20.0 * cmd.s + 152.0 * cmd.l))
"""
    )
    pitch, roll, lift, s_bound, roll_bound = _nums(out)
    assert (pitch, roll, lift) == pytest.approx((5.9, 0.0, 0.0), abs=1e-9)
    assert s_bound == 0.05
    # Without the re-solve the roll row would read -20 x 0.05 = -1.0 deg/s^2.
    assert abs(roll_bound) < 0.1


def test_a_control_on_its_stop_does_not_wind_up() -> None:
    """Section 2 ("gone": anti-windup, P17, H19, V46): the control position is measured, so a
    stick on its stop reads as on its stop. Asked for more aft at the stop for 2 s, then the
    other way, the stick leaves the stop on the first step."""
    out = _run(
        """
local m_stop = function(q_dot)
    return measured_at(nil, { ctl = { pitch = 1.0, roll = -0.02, collective = -0.40, pedals = 0.10 },
        q_dot = q_dot })
end
local st = L.init_at_take(m_stop(-30.0), LIMITS,
    { pitch = 1.0, roll = -0.02, collective = 0.40, pedals = 0.10 }, nil, P)
for i = 1, 52 do
    st = L.update(st, 0.038, m_stop(-30.0), LIMITS, P)
end
local at_stop = st.cmd.s
st = L.update(st, 0.038, m_stop(30.0), LIMITS, P)
print(show(at_stop), show(st.cmd.s))
"""
    )
    at_stop, after = _nums(out)
    assert at_stop == 1.0
    assert after < 1.0


# ---------------------------------------------------------------------------------------------
# The expectation (1.7a)
# ---------------------------------------------------------------------------------------------


def test_the_expected_stick_follows_the_state() -> None:
    """(c), amendment 3: at 250 km/h at angles of attack of -10, -4.5, 0 and +5 deg a raise asks
    forward stick at 1.5 times the level amount, at the level amount, none, and aft at half the
    level amount; it never exceeds 0.5 of the collective's movement; at 150 km/h the state factor
    changes by no more than 0.25 per degree; a lowering asks `d_down` of a raise."""
    out = _run(
        """
for _, a in ipairs({ -10.0, -4.5, 0.0, 5.0 }) do
    local f = L.state_factor(a, 0.5, 0.5, 250.0 / 3.6, 250.0, CFG)
    print(show(f), show(L.expected_stick(0.01, f, 250.0, 0.038, CFG)))
end
local worst, prev = 0.0, nil
for i = -150, 150 do
    local f = L.state_factor(i / 10.0, 0.5, 0.5, 150.0 / 3.6, 150.0, CFG)
    if prev then worst = math.max(worst, math.abs(f - prev)) end
    prev = f
end
print(show(worst))
local f = 1.0
print(show(L.expected_stick(0.01, 1.5, 275.0, 0.038, CFG)), show(L.expected_stick(-0.01, f, 250.0, 0.038, CFG)))
"""
    )
    rows = [_nums(out[2 * i : 2 * i + 2]) for i in range(4)]
    assert [r[0] for r in rows] == pytest.approx([1.5, 1.0, 0.0, -0.5])
    level = -0.29 * 0.01
    assert rows[0][1] == pytest.approx(1.5 * level)
    assert rows[1][1] == pytest.approx(level)
    assert rows[2][1] == 0.0
    assert rows[3][1] == pytest.approx(-0.5 * level)
    worst = _num(out[8])
    assert worst is not None and worst <= 0.25 * 0.1 + 1e-12
    capped, lowering = _nums(out[9:11])
    assert abs(capped) <= 0.5 * 0.01 + 1e-12
    assert lowering == pytest.approx(0.35 * 0.29 * 0.01)


def test_the_expected_pedal_moves_with_the_collective_and_the_speed_reference() -> None:
    """(h): left pedal for speeding up, right for slowing, by `k_dV`, nothing when the reference is
    still; right pedal with a raise by `rho_d` (plan domain, + left)."""
    out = _run(
        """
print(show(L.expected_pedal(nil, 1.0, 100.0, CFG)), show(L.expected_pedal(nil, -1.0, 100.0, CFG)),
    show(L.expected_pedal(nil, 0.0, 100.0, CFG)), show(L.expected_pedal(nil, 1.0, 250.0, CFG)),
    show(L.expected_pedal(0.01, nil, 250.0, CFG)))
"""
    )
    up, down, still, fast, raise_ = _nums(out)
    assert up == pytest.approx(0.0018) and down == pytest.approx(-0.0018)
    assert still == 0.0
    assert fast == pytest.approx(0.0004)
    assert raise_ == pytest.approx(-0.23 * 0.01)


def test_a_raise_moves_stick_and_pedal_in_the_same_step_as_the_lagged_collective() -> (
    None
):
    """(c): in `update`, a cockpit collective rising from level at 250 km/h puts in forward stick
    on top of the cockpit reading in the same step the lagged collective moves."""
    out = _run(
        """
local m = measured_at({ ias_mps = 250 / 3.6, v_t_mps = 250 / 3.6 }, { aoa = -4.5 })
local st = take(m)
local m2 = measured_at({ ias_mps = 250 / 3.6, v_t_mps = 250 / 3.6 },
    { aoa = -4.5, ctl = { pitch = 0.05, roll = -0.02, collective = -0.45, pedals = 0.10 } })
st = L.update(st, 0.038, m2, LIMITS, P)
print(show(st.dbg_exp_s), show(st.exp_overlay), show(st.x_c))
"""
    )
    exp_s, overlay, x_c = _nums(out)
    assert exp_s < 0.0
    assert overlay == exp_s
    assert 0.40 < x_c < 0.45


# ---------------------------------------------------------------------------------------------
# One step never moves a control further than its bound
# ---------------------------------------------------------------------------------------------

_STEP_CASES = {
    "goal over its whole range": """
st.speed_goal_mps = 280 / 3.6; st.heading_goal_deg = st.heading_goal_deg + 180; st.alt_goal_m = 2000
""",
    "floor need from 0 to 5": "m.h_m = 40; m.w_mps = -12; sig.a_u_lift = -3",
    "left swept": "sig.ctl.pitch = 0.95; sig.q_dot = 25; m.q_deg_s = 10",
    "rotor RPM 95 to 84": "sig.rpm = 95 - (i / 100) * 11",
    "engine RPM 95 to 60": "sig.eng = 95 - (i / 100) * 35; st.alt_goal_m = 900",
    "a break begun": "st.heading_goal_deg = 100; st.rate_override_deg_s = 40",
}


@pytest.mark.parametrize("dt", [0.038, 0.2])
@pytest.mark.parametrize("case", sorted(_STEP_CASES))
def test_no_large_change_in_one_step(case: str, dt: float) -> None:
    """(j), amendment 3: for a step in each input no control moves by more than its rate times
    the step's time, the time counted as at most 0.05 s: 0.0152 collective, 0.057 sticks, 0.030
    pedals at 0.038 s, and 0.020, 0.075, 0.040 for a step of 0.05 s or longer. None of them
    reaches the output stage's 4.0 /s."""
    out = _run(
        f"""
local st = take()
local worst = {{ s = 0.0, l = 0.0, c = 0.0, d = 0.0 }}
for i = 1, 100 do
    local m = measured_at()
    local sig = m.sig
    {_STEP_CASES[case]}
    local prev = st.cmd
    st = L.update(st, {dt}, m, LIMITS, P)
    for _, ax in ipairs({{ "s", "l", "c", "d" }}) do
        worst[ax] = math.max(worst[ax], math.abs(st.cmd[ax] - prev[ax]))
    end
    if st.handback_reason then print("handback") break end
end
print(show(worst.s), show(worst.l), show(worst.c), show(worst.d))
"""
    )
    assert "handback" not in out
    s, l_, c, d = _nums(out)
    t = min(dt, 0.05)
    assert s <= 1.5 * t + 1e-12 and l_ <= 1.5 * t + 1e-12
    assert c <= 0.4 * t + 1e-12
    assert d <= 0.8 * t + 1e-12
    assert max(s, l_, c, d) <= 4.0 * dt


# ---------------------------------------------------------------------------------------------
# The hand-back (section 3, U71, U73)
# ---------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("override", "reason"),
    [
        ("pitch_deg = 30.5", "handback_nose"),
        ("pitch_deg = -30.5", "handback_nose"),
        ("bank_deg = 60.5", "handback_bank"),
        ("bank_deg = -60.5", "handback_bank"),
        ("ias_mps = 39 / 3.6, w_mps = -6.5", "handback_vrs"),
    ],
)
def test_each_one_step_threshold_hands_back_in_the_same_step(
    override: str, reason: str
) -> None:
    """(v): each threshold crossed once gives the hand-back in the same step."""
    out = _run(
        f"""
local st = take()
st = L.update(st, 0.038, measured_at({{ {override} }}), LIMITS, P)
print(tostring(st.handback_reason))
"""
    )
    assert out == [reason]


def test_just_inside_the_thresholds_nothing_hands_back() -> None:
    out = _run(
        """
local st = take()
for _, over in ipairs({ { pitch_deg = 29.5 }, { bank_deg = -59.5 }, { ias_mps = 41 / 3.6, w_mps = -9 },
    { ias_mps = 39 / 3.6, w_mps = -5.5 } }) do
    local s2 = L.update(st, 0.038, measured_at(over), LIMITS, P)
    print(tostring(s2.handback_reason))
end
"""
    )
    assert out == ["nil", "nil", "nil", "nil"]


def _yaw_driver(segments: str, dt: float) -> str:
    return f"""
local st = take()
local count = 0.0
local fired = nil
for _, seg in ipairs({segments}) do
    local n = math.floor(seg[2] / {dt} + 0.5)
    for i = 1, n do
        local reason
        reason, count = L.handback_check(count, {dt}, {{ r = seg[1] }}, CFG)
        if reason and not fired then fired = reason end
    end
end
print(tostring(fired), show(count))
"""


@pytest.mark.parametrize("dt", [0.02, 0.05])
@pytest.mark.parametrize(
    ("segments", "fires"),
    [
        ("{ { 39.0, 10.0 } }", False),
        ("{ { 41.0, 1.9 } }", False),
        ("{ { 41.0, 2.0 } }", True),
        ("{ { -41.0, 2.0 } }", True),
        ("{ { 41.0, 1.5 }, { 30.0, 0.0001 }, { 41.0, 1.5 } }", False),
    ],
)
def test_the_yaw_rate_count_is_in_seconds(
    segments: str, fires: bool, dt: float
) -> None:
    """(v): 39 deg/s for 10 s gives none; 41 deg/s for 1.9 s none; 41 deg/s for 2.0 s gives it,
    either way; 41 for 1.5 s, 30 for one step, 41 for 1.5 s gives none; the same at a step of
    0.02 s and of 0.05 s."""
    # "30 deg/s for one step": a duration under half a step rounds to zero steps, so force one.
    driver = _yaw_driver(segments.replace("0.0001", str(dt)), dt)
    out = _run(driver)
    assert (out[0] == "handback_yaw") is fires, out


def test_a_non_finite_yaw_rate_neither_advances_nor_clears_the_count() -> None:
    out = _run(
        """
local _, c1 = L.handback_check(1.5, 0.05, { r = nil }, CFG)
local st = take()
st.hb_yaw_s = 1.5
st = L.update(st, 0.05, measured_at({ r_deg_s = NAN, r_valid = false }), LIMITS, P)
print(show(c1), show(st.hb_yaw_s), tostring(st.handback_reason))
"""
    )
    assert out == ["1.500000000", "1.500000000", "nil"]


def test_the_yaw_count_starts_at_zero_at_a_take() -> None:
    """Co-moving fields (amendment 3): an inherited yaw rate gets its full 2.0 s."""
    out = _run(
        """
local st = take(measured_at({ r_deg_s = 50.0 }))
local fired_at = nil
for i = 1, 60 do
    st = L.update(st, 0.038, measured_at({ r_deg_s = 50.0 }), LIMITS, P)
    if st.handback_reason and not fired_at then fired_at = i * 0.038 end
    if st.handback_reason then break end
end
print(show(fired_at))
"""
    )
    fired_at = _num(out[0])
    assert fired_at is not None and 1.99 <= fired_at <= 2.04


# ---------------------------------------------------------------------------------------------
# Bench: the toy plant (section 6; sanity only, no tuning on it)
# ---------------------------------------------------------------------------------------------

#: Test (o4)'s two settings of the toy's unstable nose term: measured (flight 1) and inferred
#: (sortie 15).
_SETTINGS = {
    "measured 1.04 s at 0.92": "{ rate = 1.0 / 1.04, at_c = 0.92 }",
    "inferred 0.65 s at 0.96": "{ rate = 1.0 / 0.65, at_c = 0.96 }",
}

#: The three pitch-ups of flight 1 (plan section 6, (o4)).
_PITCH_UPS = {
    "P1 40 deg break at 200 km/h": (
        "{ v_kmh = 200, c = 0.40, growth = G }",
        (
            "function(st, p) st.heading_goal_deg = (p.psi + 90) % 360; "
            "st.rate_override_deg_s = 40.0; st.alt_goal_m = p.h; return st end"
        ),
        20.0,
    ),
    "P2 climb from level at 275 km/h": (
        "{ v_kmh = 275, c = 0.62, growth = G }",
        "function(st, p) st.alt_goal_m = p.h + 300; return st end",
        30.0,
    ),
    "P3 take in the hand-back state at 258 km/h": (
        (
            "{ v_kmh = 258, c = 1.0, s = 0.42, s_ref = 0.0, c_ref = 0.3, nose_deg = -19, "
            "w_mps = -8.0, n0 = 1.2, growth = G, "
            "c_hist = function(i) return math.max(0.3, 1.0 - 0.07 * (i - 1)) end }"
        ),
        "nil",
        15.0,
    ),
}


def _bench(
    plant: str,
    goal: str,
    duration: float,
    profile: str = "P",
    growth: str = "nil",
) -> dict[str, float | str | None]:
    out = _run(
        f"""
local G = {growth}
local r = T.run_case(L, S, {profile}, {plant}, {goal}, {duration})
local p = r.plant
print("min_left", show(r.min_left))
print("nose_min", show(p.max.theta_min))
print("nose_max", show(p.max.theta))
print("bank_max", show(p.max.bank_abs))
print("c_max", show(p.max.c))
print("c_rate", show(r.max_c_rate))
print("phi_dot_star", show(r.max_phi_dot_star))
print("handback", tostring(r.handback))
"""
    )
    pairs = dict(zip(out[0::2], out[1::2], strict=False))
    return {k: (v if k == "handback" else _num(v)) for k, v in pairs.items()}


@pytest.mark.parametrize("setting", sorted(_SETTINGS))
@pytest.mark.parametrize("case", sorted(_PITCH_UPS))
def test_o4_the_bench_gate(case: str, setting: str) -> None:
    """(o4), the bench gate of Stage 1 (U74): the three pitch-ups of flight 1 on the toy with the
    measured unstable nose term and with the harsher inferred one. Pass: in P1 and P2 control
    left stays above 0.4 and the nose inside +-20 deg; in P3 no hand-back threshold is reached."""
    plant, goal, duration = _PITCH_UPS[case]
    res = _bench(plant, goal, duration, growth=_SETTINGS[setting])
    assert res["handback"] == "nil", res
    if case.startswith("P3"):
        return
    min_left, nose_min, nose_max = res["min_left"], res["nose_min"], res["nose_max"]
    assert isinstance(min_left, float) and min_left > 0.4, res
    assert isinstance(nose_min, float) and isinstance(nose_max, float)
    assert -20.0 <= nose_min and nose_max <= 20.0, res


_PROFILE_STICK = "with_cfg({{ stick_rate_max = {rate} }})"


def _pitch_row(
    growth_s: float, q0: float, profile: str = "P", extra: str = ""
) -> dict[str, float | str | None]:
    """A hold at 250 km/h with the toy's unstable pitch term at `growth_s` at any collective, a
    nose-rate disturbance `q0`, and 0.10 s from written to effect (transport 0.024 s plus the
    effect's 2 steps, no actuator lag): test (o1)'s toy."""
    plant = (
        f"{{ v_kmh = 250, c = 0.5, sigma_const = {1.0 / growth_s}, delay_s = 0.024, "
        f"act_tau_s = 0.001, q_deg_s = {q0}{extra} }}"
    )
    return _bench(plant, "nil", 15.0, profile=profile)


@pytest.mark.xfail(
    strict=False,
    reason=(
        "Stage 1 bench, (o1) does not pass: with the stick's 1.5 /s top rate the pitch row "
        "diverges (hand-back on the nose) at a 0.4 s growth time and 0.10 s delay from a 1 deg/s "
        "disturbance; it holds with 2.0 /s or no bound. Goes to the user untuned "
        "(implementation-stage1.md)."
    ),
)
def test_o1_the_pitch_row_holds_a_0_4_s_growth_at_0_10_s_delay() -> None:
    """(o1): the pitch row with the stick's 1.5 /s top rate and no bound on the change of rate
    holds a growth time of 0.4 s at 0.10 s transport delay."""
    res = _pitch_row(0.4, 1.0)
    assert res["handback"] == "nil", res
    nose_min, nose_max = res["nose_min"], res["nose_max"]
    assert isinstance(nose_min, float) and isinstance(nose_max, float)
    assert nose_max - nose_min < 5.0, res


def test_o1_recorded_what_the_stick_bound_costs() -> None:
    """Recorded beside (o1), not a gate: the same case with the stick's bound at 2.0 /s (the plan's
    named first remedy, 1.11 Risks) and with none holds; so the 1.5 /s bound is what fails it."""
    for rate in (2.0, 100.0):
        res = _pitch_row(0.4, 1.0, profile=_PROFILE_STICK.format(rate=rate))
        assert res["handback"] == "nil", (rate, res)


def test_o2_with_the_collective_rising_and_the_expected_stick() -> None:
    """(o2): the (o1) toy with the collective rising at up to 0.4 /s (a 300 m climb at 250 km/h)
    and the expected stick going with it: the nose holds."""
    res = _bench(
        "{ v_kmh = 250, c = 0.5, sigma_const = 2.5, delay_s = 0.024, act_tau_s = 0.001 }",
        "function(st, p) st.alt_goal_m = p.h + 300; return st end",
        30.0,
    )
    assert res["handback"] == "nil", res
    nose_min, nose_max, c_rate = res["nose_min"], res["nose_max"], res["c_rate"]
    assert isinstance(nose_min, float) and isinstance(nose_max, float)
    assert nose_max - nose_min < 5.0, res
    assert isinstance(c_rate, float) and c_rate <= 0.4 + 1e-9


def test_o3_recorded_a_shaped_stick_does_not_hold() -> None:
    """(o3), recorded, not a gate: the (o1) toy with the stick's rate held to a change of 1.0 /s^2
    does not hold (expected, plan 1.12: why the movement itself is not shaped). Run at the
    measured 1.04 s growth, which the unshaped stick holds."""
    shaped = _pitch_row(1.04, 1.0, extra=", stick_accel = 1.0")
    plain = _pitch_row(1.04, 1.0)
    assert plain["handback"] == "nil", plain
    assert shaped["handback"] != "nil", shaped


def _wobble(true_scale: float, case: str) -> list[float]:
    plants = {
        "hold": (
            "{ v_kmh = 250, c = 0.5, q_deg_s = 3.0, true_scale = S }",
            "nil",
            20.0,
        ),
        "climb": (
            "{ v_kmh = 275, c = 0.62, true_scale = S }",
            "function(st, p) st.alt_goal_m = p.h + 300; return st end",
            40.0,
        ),
    }
    plant, goal, duration = plants[case]
    out = _run(
        f"""
local S_ = {true_scale}
local early, late = 0.0, 0.0
local r = T.run_case(L, S, P, {plant.replace("= S }", "= S_ }")}, {goal}, {duration},
    function(p)
        local td = math.abs(p.theta_dot or 0.0)
        if p.t > {duration} - 5 then late = math.max(late, td)
        elseif p.t > {duration} - 10 then early = math.max(early, td) end
    end)
print(show(early), show(late), tostring(r.handback))
"""
    )
    assert out[2] == "nil", out
    return _nums(out[:2])


@pytest.mark.parametrize("case", ["hold", "climb"])
@pytest.mark.xfail(
    strict=False,
    reason="FLIGHT TEST branch (not for merge): with the floor fix and pitch gain 2.5 /s the "
    "climb case swings 0.507 deg/s against 0.5 (the climb now levels off inside the window)",
)
def test_o5_a_weaker_true_stick_holds_without_a_wobble(case: str) -> None:
    """(o5), the 0.7 end: with the stick's true effect 0.7 of the assumed, the nose rate's swing
    over the last 5 s is under 0.5 deg/s (no wobble that keeps its size)."""
    _early, late = _wobble(0.7, case)
    assert late < 0.5


@pytest.mark.xfail(
    strict=False,
    reason=(
        "Stage 1 bench, (o5) does not pass at 1.6: with the stick's true effect 1.6 of the "
        "assumed (Stage 0's damped fit) the nose keeps a buzz of about 2.5 deg/s. Goes to the user "
        "untuned (implementation-stage1.md)."
    ),
)
@pytest.mark.parametrize("case", ["hold", "climb"])
def test_o5_a_stronger_true_stick_holds_without_a_buzz(case: str) -> None:
    """(o5), the 1.6 end: no buzz that keeps its size."""
    _early, late = _wobble(1.6, case)
    assert late < 0.5


@pytest.mark.parametrize("setting", sorted(_SETTINGS))
def test_o6_recorded_the_climb_at_275_without_the_expected_stick(setting: str) -> None:
    """(o6), recorded, not a gate: (P2) with `rho_s` all zero. Puts a number on what the
    expectation is worth beside the correction alone (implementation-stage1.md); here it only
    asserts the run completes without a hand-back."""
    plant, goal, duration = _PITCH_UPS["P2 climb from level at 275 km/h"]
    res = _bench(
        plant,
        goal,
        duration,
        profile="with_cfg({ rho_s_table = { { 50.0, 0.0 }, { 275.0, 0.0 } } })",
        growth=_SETTINGS[setting],
    )
    assert res["handback"] == "nil", res


@pytest.mark.parametrize("v_kmh", [150, 200])
@pytest.mark.parametrize("bank", [20, 40])
def test_u_a_roll_in_passes_its_bank_by_less_than_3_deg(v_kmh: int, bank: int) -> None:
    """(u): a roll-in to a 20 deg bank (a 120 deg heading change) and to a 40 deg bank (a break)
    at 150 and 200 km/h: the bank passes its target by less than 3 deg, the collective moves no
    faster than 0.4 /s, and the wanted bank rate never passes 20 deg/s. Today's law went 10.5 deg
    past at 31 deg/s (flight 2)."""
    brk = "st.rate_override_deg_s = 40.0;" if bank == 40 else ""
    res = _bench(
        f"{{ v_kmh = {v_kmh}, c = 0.3 }}",
        f"function(st, p) st.heading_goal_deg = (p.psi + 120) % 360; {brk} "
        "st.alt_goal_m = p.h; return st end",
        12.0,
    )
    assert res["handback"] == "nil", res
    bank_max, c_rate, phi_dot = res["bank_max"], res["c_rate"], res["phi_dot_star"]
    assert isinstance(bank_max, float) and bank_max < bank + 3.0, res
    assert isinstance(c_rate, float) and c_rate <= 0.4 + 1e-9, res
    assert isinstance(phi_dot, float) and phi_dot <= 20.0 + 1e-9, res


def test_t_an_asked_nose_change_moves_the_stick_like_the_pilot() -> None:
    """(t), on an ideal pitch axis at 1 g (no lag, the stick's effect exactly the cell, the
    stick's 1.5 /s bound kept): a 10 deg nose change asked through the law's own wanted turning
    moves the stick 0.10 to 0.20 at its most, over 0.5 s or more, never faster than 0.66 /s
    (plan 1.12, derived: about 0.14 over about 0.75 s, fastest 0.54 /s; his own 0.1 to 0.2
    movements take 0.84 s at 0.39 /s median, 0.66 /s at the 90th percentile)."""
    out = _run(
        """
local gp = L.cyclic_cells(200.0, 1.0, CFG)
local dt = 0.038
local theta, q, s = 0.0, 0.0, 0.0
local want = { theta_dot = 0.0, phi_dot = 0.0 }
local s_max, rate_max, t_above = 0.0, 0.0, 0.0
for i = 1, 200 do
    local w = L.wanted_turning(want, 10.0, 0.0, 0.0, { theta = theta, phi = 0.0, q = q, p = 0.0 }, dt, CFG)
    want = { theta_dot = w.theta_dot, phi_dot = w.phi_dot }
    local target = w.q_dot / gp
    local s_new = math.max(s - CFG.stick_rate_max * dt, math.min(s + CFG.stick_rate_max * dt, target))
    rate_max = math.max(rate_max, math.abs(s_new - s) / dt)
    s = s_new
    s_max = math.max(s_max, math.abs(s))
    if math.abs(s) > 0.02 then t_above = t_above + dt end
    q = q + gp * s * dt
    theta = theta + q * dt
end
print(show(s_max), show(rate_max), show(t_above), show(theta))
"""
    )
    s_max, rate_max, t_above, theta = _nums(out)
    assert 0.10 <= s_max <= 0.20
    assert rate_max <= 0.66
    assert t_above >= 0.5
    assert theta == pytest.approx(10.0, abs=0.5)


def test_t_an_unasked_nose_rate_moves_the_stick_at_once() -> None:
    """(t): a 1 deg/s nose rate nobody asked for moves the stick within two steps: a correction
    is small and quick, nothing shapes it."""
    out = _run(
        """
local st = take()
local moved_at = nil
for i = 1, 2 do
    st = L.update(st, 0.038, measured_at({ q_deg_s = 1.0, theta_dot_deg_s = 0.0 }), LIMITS, P)
    if moved_at == nil and math.abs(st.cmd.s - COMMAND.pitch) > 1e-4 then moved_at = i end
end
print(show(moved_at), show(st.cmd.s - COMMAND.pitch))
"""
    )
    moved_at, delta = _nums(out)
    assert moved_at <= 2
    assert delta < 0.0  # forward, against the nose-up rate
