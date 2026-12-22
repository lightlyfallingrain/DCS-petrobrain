"""BL-B154 Stage 1 (`plans/flight-law-one-law/plan.md`, section 1 with the values of 1.13, sections
3 and 6): the one flight law, `Petrobrain/flight_law_one.lua`, run in a real Lua interpreter.

Petrobrain is a hobby add-on for the DCS World flight-simulation video game; the "law" here is the
Lua code that flies the simulated Mi-24P for the player's AI copilot.

Two kinds of test. The unit tests drive the law's own functions and `update` on hand-made inputs
(the plan's test letters are in each docstring). The bench tests fly the law against the toy
plant `tests/one_law_toy.lua` (section 6, "Toy plant": sanity only, no tuning on it), with the
estimator's real signal module in the loop; (o4) is Stage 1's bench gate. A case that does not
pass is recorded `xfail(strict=True)` with its numbers, untuned (plan section 7, Stage 1): the
numbers are in `plans/flight-law-one-law/implementation-stage1.md`.

Skips without a Lua interpreter on `PATH`."""

from __future__ import annotations

import hashlib
import math
import shutil
import subprocess
import tempfile
from pathlib import Path

import pytest

#: A test below extracts `step_hover_ped_limit` (a module-private local,
#: no `M.*` entry) verbatim, the same technique as `test_flight_control_
#: lua.py`'s own `_extract_lua_function` -- reused rather than duplicated.
from test_flight_control_lua import _extract_lua_function

_TESTS_DIR = Path(__file__).resolve().parent
_PETROBRAIN_DIR = _TESTS_DIR.parent / "dcs-export" / "Petrobrain"
_LAW_LUA = _PETROBRAIN_DIR / "flight_law_one.lua"
_SIGNALS_LUA = _PETROBRAIN_DIR / "flight_signals.lua"
_PROFILE_LUA = _PETROBRAIN_DIR / "flight_profile.lua"
_FLIGHT_CONTROL_LUA = _PETROBRAIN_DIR / "flight_control.lua"
_TOY_LUA = _TESTS_DIR / "one_law_toy.lua"

_EXEC_TOOLS: tuple[str, ...] = ("luajit", "lua5.5", "lua5.1", "lua")

#: `flight_control`'s goal functions touch no DCS global (`test_flight_control_goals.py`'s own
#: technique, reused here), loaded alongside the toy so `on_step` callbacks below can apply a
#: goal mid-flight through the real `law_apply_goal` -- `apply_goal_mid_flight` replaces a live
#: toy state table's own contents in place (the same table `T.run_case`'s loop keeps stepping),
#: since `law_apply_goal` itself only ever returns a new one.
_PREAMBLE = f"""
P = dofile("{_PROFILE_LUA.as_posix()}").PROFILES["Mi-24P"]
CFG = P.one_law
LAW_PATH = "{_LAW_LUA.as_posix()}"
L = dofile(LAW_PATH)
flight_law_one = L
flight_control = (function()
{_FLIGHT_CONTROL_LUA.read_text(encoding="utf-8")}
end)()
function apply_goal_mid_flight(st, goal)
    local result = flight_control.law_apply_goal(st, goal, LIMITS, P)
    for k in pairs(st) do st[k] = nil end
    for k, v in pairs(result) do st[k] = v end
end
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
-- A copy of `m` whose ball reads as live on step `i` (1.20 (8d)): its last
-- digit alternates, 1e-12 of ball on odd steps (8e-11 deg of sideslip at
-- 150 km/h with the shipped `ball_per_deg_k`, less faster), so step 1
-- already differs from a take on `m`. A ball held
-- constant reads as standing still and teaches D10-8 nothing.
function live_ball(m, i)
    local c = {{}}
    for k, v in pairs(m) do c[k] = v end
    c.ball = m.ball + ((i % 2 == 1) and 1e-12 or 0.0)
    return c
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
    values = dict(zip(("pitch", "roll", "collective", "pedals"), out, strict=True))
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
    ref = L.advance_reference(ref, 100.0 - ref.x, 0.0, row, 0.038, 1.0, CFG.gen_end_share)
    worst_da = math.max(worst_da, math.abs(ref.a - prev.a))
    max_v = math.max(max_v, ref.v)
    if i == 300 then
        local before = ref
        local after = L.advance_reference(ref, 50.0 - ref.x, 0.0, row, 0.038, 1.0, CFG.gen_end_share)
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
    # 0.45 at 250 km/h since amendment 10 (1.20 (3), D10-4; 0.50 since amendment 5, was 0.23).
    assert raise_ == pytest.approx(-0.45 * 0.01)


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


#: A 40 deg break, `sign` 1 ("right", psi + 90, rate +40) or -1 ("left", psi - 90, rate -40), at
#: `v_kmh`/`c` (the card-tuned level collective at that speed, `C6` elsewhere in this file: 200
#: km/h 0.40 -- flight 1's own measured trim, the original (o4) P1 case; 250 and 280 km/h 0.50
#: and 0.66, the values amendment 6's own cards tuned).
def _p1(sign: int) -> str:
    return (
        f"function(st, p) st.heading_goal_deg = (p.psi + {sign} * 90) % 360; "
        f"st.rate_override_deg_s = {sign} * 40.0; st.alt_goal_m = p.h; return st end"
    )


#: The three pitch-ups of flight 1 (plan section 6, (o4)). Amendment 16 (plan 1.27 (5), (dm)):
#: P1 re-run at 250 and 280 km/h, both directions, is the regime-of-1.13 gate before card 13 --
#: "a case that does not pass comes back to the user before anything flies" (not tuned here).
_PITCH_UPS = {
    "P1 40 deg break at 200 km/h": (
        "{ v_kmh = 200, c = 0.40, growth = G }",
        (
            "function(st, p) st.heading_goal_deg = (p.psi + 90) % 360; "
            "st.rate_override_deg_s = 40.0; st.alt_goal_m = p.h; return st end"
        ),
        20.0,
    ),
    "P1 40 deg break left at 200 km/h": (
        "{ v_kmh = 200, c = 0.40, growth = G }",
        _p1(-1),
        20.0,
    ),
    "P1 40 deg break right at 250 km/h": (
        "{ v_kmh = 250, c = 0.50, growth = G }",
        _p1(1),
        20.0,
    ),
    "P1 40 deg break left at 250 km/h": (
        "{ v_kmh = 250, c = 0.50, growth = G }",
        _p1(-1),
        20.0,
    ),
    "P1 40 deg break right at 280 km/h": (
        "{ v_kmh = 280, c = 0.66, growth = G }",
        _p1(1),
        20.0,
    ),
    "P1 40 deg break left at 280 km/h": (
        "{ v_kmh = 280, c = 0.66, growth = G }",
        _p1(-1),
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
    pairs = dict(zip(out[0::2], out[1::2], strict=True))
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


def test_o1_the_pitch_row_holds_a_0_4_s_growth_at_0_10_s_delay() -> None:
    """(o1): the pitch row with the stick's 1.5 /s top rate and no bound on the change of rate
    holds a growth time of 0.4 s at 0.10 s transport delay. A strict xfail at a pitch gain of
    4.0 /s; passes at the flown 1.5 /s (plan 1.14 (1))."""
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
        # 60 s, not 40 (1.14 (1)): with the floor's bound the 300 m climb levelled off at 35 to
        # 50 s, and a window inside the level-off read the asked nose change (0.55 deg/s at the
        # 0.7 end), not a wobble. Before it the climb never ended.
        # 90 s: with the toy's lift lost to the vertical speed (plan 1.16 (7), D6-4) the 300 m
        # climb at 275 km/h from 0.62 runs on the collective's stop (largest climb 4.06 m/s) and is inside 2 m
        # for good at 82.8 s (stick 0.7 of the cell), and a window inside the climb reads the
        # asked nose change (0.72 deg/s at 60 s), not a wobble; at 90 s, 0.02 deg/s.
        "climb": (
            "{ v_kmh = 275, c = 0.62, true_scale = S }",
            "function(st, p) st.alt_goal_m = p.h + 300; return st end",
            90.0,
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
def test_o5_a_weaker_true_stick_holds_without_a_wobble(case: str) -> None:
    """(o5), the 0.7 end: with the stick's true effect 0.7 of the assumed, the nose rate's swing
    over the last 5 s is under 0.5 deg/s (no wobble that keeps its size)."""
    _early, late = _wobble(0.7, case)
    assert late < 0.5


@pytest.mark.parametrize("case", ["hold", "climb"])
def test_o5_a_stronger_true_stick_holds_without_a_buzz(case: str) -> None:
    """(o5), the 1.6 end: no buzz that keeps its size. A strict xfail at a pitch gain of 4.0 /s
    (a 2.5 deg/s buzz); passes at the flown 1.5 /s (plan 1.14 (1))."""
    _early, late = _wobble(1.6, case)
    assert late < 0.5


def _kick(growth_s: float, q0: float) -> dict[str, float | str | None]:
    """A hold at 250 km/h on the toy's measured delay path (one law step, 0.09 s lag, 2 steps
    of effect), the unstable pitch term at `growth_s` at any collective, a nose kick `q0`."""
    out = _run(
        f"""
local late = 0.0
local r = T.run_case(L, S, P, {{ v_kmh = 250, c = 0.5, sigma_const = {1.0 / growth_s},
    q_deg_s = {q0} }}, nil, 15.0,
    function(p) if p.t > 10.0 then late = math.max(late, math.abs(p.theta_dot or 0.0)) end end)
print(show(late), tostring(r.handback), show(r.handback_t))
"""
    )
    return {"late": _num(out[0]), "handback": out[1], "handback_t": _num(out[2])}


def test_a_0_65_s_growth_after_a_5_deg_s_kick_is_held() -> None:
    """Plan 1.14 (1): the inferred harsher growth (0.65 s) after a 5 deg/s nose kick, on the
    measured delay path, is held at the flown 1.5 /s (handed back at 5.6 s with 2.5 /s): no
    hand-back and the nose rate under 0.5 deg/s over the last 5 s."""
    res = _kick(0.65, 5.0)
    assert res["handback"] == "nil", res
    late = res["late"]
    assert isinstance(late, float) and late < 0.5, res


def test_recorded_a_0_40_s_growth_on_the_measured_delay_path_is_not_held() -> None:
    """Recorded, not a gate (plan 1.14 (1)): a growth of 0.40 s on the measured delay path is
    still not held at 1.5 /s (hand-back on the nose, 6.7 s in the plan's bench). It is faster
    than anything measured (1.04 s) or inferred (0.65 s)."""
    res = _kick(0.40, 1.0)
    assert res["handback"] == "handback_nose", res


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


@pytest.mark.xfail(
    strict=True,
    reason=(
        "Amendment 4 re-base, (t) does not pass at the flown pitch gain of 1.5 /s: the stick "
        "moves 0.093 at most (the test asks 0.10 to 0.20), fastest 0.21 /s, over 3.6 s; the "
        "nose still reaches 9.5 deg at 2.9 s (3.1 s at 4.0 /s). Passes at 2.0 /s (0.106). "
        "Goes to the user untuned (implementation-stage1.md, Stage 1 continuation)."
    ),
)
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


# ---------------------------------------------------------------------------------------------
# Amendment 4 (plan 1.14): the floor's bound, the stop-distance generator, the references'
# clocks (D4-1, for speed and height too: user 2026-12-05), the steered heading (D4-2), the
# pedal values (D4-3) and the references in the trace (D4-4)
# ---------------------------------------------------------------------------------------------


def test_the_floor_bound_asks_down_with_no_need_and_the_need_once_it_is_large() -> None:
    """1.14 (1): `a_lo = a_need - a_free * max(0, 1 - a_need / a_ref)`: with no need it is the
    existing downward limit (0.3 g), from a need of 1.0 m/s^2 up it is the need, continuous."""
    out = _run(
        """
for _, n in ipairs({ 0.0, 0.5, 0.999999, 1.0, 3.0 }) do io.write(show(L.floor_bound(n, P)), " ") end
"""
    )
    none, half, near, one, three = _nums(out)
    assert none == pytest.approx(-0.3 * 9.81)
    assert half == pytest.approx(0.5 - 0.3 * 9.81 * 0.5)
    assert near == pytest.approx(1.0, abs=1e-5)
    assert one == 1.0 and three == 3.0


def _height_case(
    plant: str, goal: str, duration: float, tol: float = 10.0
) -> list[float]:
    out = _run(
        f"""
local goal, last_out, lowest, past = nil, 0.0, math.huge, -math.huge
local r = T.run_case(L, S, P, {plant}, function(st, p)
    goal = {goal}
    st.alt_goal_m = goal
    return st
end, {duration}, function(p)
    if math.abs(p.h - goal) > {tol} then last_out = p.t end
    lowest = math.min(lowest, p.h)
    past = math.max(past, p.h - goal)
end)
print(show(last_out), show(r.plant.h - goal), show(lowest), show(past), tostring(r.handback))
"""
    )
    assert out[4] == "nil", out
    return _nums(out[:4])


@pytest.mark.parametrize("change_m", [100.0, -100.0])
def test_y_a_100_m_height_change_ends_within_10_m_and_stays(change_m: float) -> None:
    """(y): a climb and a descent of 100 m at 200 km/h end within 10 m of the goal and stay
    there (the committed law of Stage 1 never levelled off: 457 m up after 60 s)."""
    last_out, end_off, _lowest, _past = _height_case(
        "{ v_kmh = 200, c = 0.4, h_m = 500 }", f"p.h + {change_m}", 60.0
    )
    assert last_out < 40.0
    assert abs(end_off) < 1.0


def test_y_a_hold_comes_back_after_an_upward_kick() -> None:
    """(y): holding a height at 200 km/h, a 5 m/s upward kick is back within 10 m and stays."""
    last_out, end_off, _lowest, past = _height_case(
        "{ v_kmh = 200, c = 0.4, h_m = 500 }",
        "p.h; p.w = 5.0",
        40.0,
    )
    assert last_out < 20.0
    assert abs(end_off) < 1.0
    assert past > 5.0  # the kick did move the aircraft


def test_y_a_take_sinking_at_80_m_goes_no_lower_than_today() -> None:
    """(y): a take at 80 m sinking 10 m/s, holding 80 m: lowest no lower than the committed
    law's 47.5 m, and back within 10 m of 80 m at 20 s."""
    last_out, _end_off, lowest, _past = _height_case(
        "{ v_kmh = 200, c = 0.4, h_m = 80, w_mps = -10 }", "80.0", 30.0
    )
    assert lowest >= 47.4
    assert last_out < 20.0


@pytest.mark.parametrize("change_kmh", [50.0, -50.0])
def test_a_50_km_h_speed_change_ends_in_its_band_and_stays(change_kmh: float) -> None:
    """Speed with its clock (D4-1 for speed, user 2026-12-05): 200 to 250 km/h and 250 to 200
    on the toy end inside the held speed's 10 % (`deviation_frac`, the plan's) and stay there,
    and are steady at the goal at 60 s (within 1 km/h)."""
    start = 200.0 if change_kmh > 0 else 250.0
    out = _run(
        f"""
local goal, last_out = nil, 0.0
local r = T.run_case(L, S, P, {{ v_kmh = {start}, c = 0.4, h_m = 500 }}, function(st, p)
    goal = p.V + {change_kmh} / 3.6
    st.speed_goal_mps = goal
    st.alt_goal_m = p.h
    return st
end, 60.0, function(p)
    if math.abs(p.V - goal) > CFG.deviation_frac * goal then last_out = p.t end
end)
print(show(last_out), show((r.plant.V - goal) * 3.6), tostring(r.handback))
"""
    )
    assert out[2] == "nil", out
    last_out, end_off = _nums(out[:2])
    assert last_out < 30.0
    assert abs(end_off) < 1.0


_GENERATOR_ROWS = """
local v_t = 200 / 3.6
local function tr(bank) return 9.81 * math.tan(math.rad(bank)) / v_t * 180 / math.pi end
local j_turn = CFG.jerk_turn_mps3 / v_t * 180 / math.pi
ROWS = {
    height = { v_lo = -P.routine_descent_rate_mps, v_hi = P.routine_climb_rate_mps,
        a_max = P.alt_accel_cap_mps2, j_max = CFG.jerk_height_mps3 },
    speed = { v_lo = -P.speed_accel_cap_mps2, v_hi = P.speed_accel_cap_mps2,
        a_max = CFG.jerk_speed_mps3, j_max = CFG.snap_speed_mps4 },
    heading = { v_lo = -tr(20), v_hi = tr(20), a_max = P.heading_accel_cap_deg_s2, j_max = j_turn },
    brk = { v_lo = -tr(40), v_hi = tr(40),
        a_max = P.heading_accel_cap_deg_s2 * P.break_omega_heading / P.omega_heading, j_max = j_turn },
}
"""


@pytest.mark.parametrize(
    ("row", "change"),
    [
        ("height", 100.0),
        ("height", -100.0),
        ("height", 30.0),
        ("speed", 100.0 / 3.6),
        ("speed", -50.0 / 3.6),
        ("heading", 30.0),
        ("heading", 90.0),
        ("brk", 30.0),
        ("brk", 90.0),
    ],
)
def test_z_the_generator_passes_no_goal_by_more_than_2_percent(
    row: str, change: float
) -> None:
    """(z): the reference alone, rows as the law builds them at 200 km/h: no change passes its
    goal by more than 2 % of the change, the reference's rate never passes its bound, and it
    ends on the goal. The square-root line went to 104.3 deg on a 90 deg break and never settled
    (`bench-stage1-remedies.md`, Part 2)."""
    out = _run(
        _GENERATOR_ROWS
        + f"""
local row, goal = ROWS["{row}"], {change}
local ref = {{ x = 0.0, v = 0.0, a = 0.0 }}
local dir = goal > 0 and 1 or -1
local past, rate = -math.huge, 0.0
for i = 1, 2000 do
    ref = L.advance_reference(ref, goal - ref.x, 0.0, row, 0.038, 1.0, CFG.gen_end_share)
    past = math.max(past, (ref.x - goal) * dir)
    rate = math.max(rate, ref.v > 0 and ref.v / row.v_hi or -ref.v / -row.v_lo)
end
print(show(past / math.abs(goal)), show(rate), show(ref.x - goal))
"""
    )
    past, rate, end_off = _nums(out)
    assert past <= 0.02
    assert rate <= 1.0 + 1e-9
    assert abs(end_off) < 1e-3 * abs(change)


@pytest.mark.parametrize(
    "bad", ["a_max = 0.0", "j_max = 0.0", "j_max = NAN", "a_max = math.huge"]
)
def test_z_a_row_with_no_usable_bound_moves_nothing(bad: str) -> None:
    """(z): a row whose `a_max` or `j_max` is zero or non-finite moves nothing: the reference
    holds its value, rate and acceleration."""
    out = _run(
        f"""
local row = {{ v_lo = -8.0, v_hi = 8.0, a_max = 1.0, j_max = 1.1 }}
row.{bad}
local ref = L.advance_reference({{ x = 3.0, v = 2.0, a = 0.5 }}, 50.0, 0.0, row, 0.038, 1.0, 2.0)
print(show(ref.x), show(ref.v), show(ref.a))
"""
    )
    assert _nums(out) == [3.0, 2.0, 0.5]


def test_the_wait_factor_is_one_sided_and_continuous() -> None:
    """D4-1: whole until the reference is 0.8 of its lead in front, stopped at the lead, a
    straight line between; an aircraft in front (`ahead` negative) leaves the clock whole; a
    non-finite `ahead` too."""
    out = _run(
        """
for _, a in ipairs({ -10.0, 0.0, 4.0, 4.5, 5.0, 9.0, NAN, math.huge }) do
    io.write(show(L.wait_factor(a, 5.0, CFG.lead_wait_from)), " ")
end
"""
    )
    assert _nums(out) == pytest.approx([1.0, 1.0, 1.0, 0.5, 0.0, 0.0, 1.0, 1.0])


def _upset(axis: str, law: str = "L") -> list[float]:
    """Each reference at rest on its goal, the aircraft past the goal and moving away from it,
    ten law steps: the reference's value, rate and acceleration after them, and what is asked
    (heading: the wanted turn rate, deg/s; speed: forward acceleration; height: upward
    acceleration, m/s^2)."""
    setups = {
        # Nose 10 deg past the heading goal, turning on at 5 deg/s.
        "heading": (
            "st.heading_goal_deg = 10.0; st.ref_hdg = { x = 10.0, v = 0.0, a = 0.0 }",
            "{ psi_deg = 20.0 + 5.0 * t, psi_dot_deg_s = 5.0, r_deg_s = 5.0 }",
            "st.ref_hdg",
            "st.dbg_psi_dot_star",
        ),
        # 18 km/h past the speed goal and still accelerating at 1 m/s^2.
        "speed": (
            "st.speed_goal_mps = 200 / 3.6; st.ref_spd = { x = 200 / 3.6, v = 0.0, a = 0.0 }",
            "{ ias_mps = 200 / 3.6 + 5.0 + t, v_t_mps = 200 / 3.6 + 5.0 + t, a_f = 1.0 }",
            "st.ref_spd",
            "st.dbg_a_f",
        ),
        # Climbing at 5 m/s, 10 m above the height goal.
        "height": (
            "st.alt_goal_m = 500.0; st.ref_h = { x = 500.0, v = 0.0, a = 0.0 }",
            "{ h_m = 510.0 + 5.0 * t, asl_m = 610.0 + 5.0 * t, w_mps = 5.0 }",
            "st.ref_h",
            "st.dbg_a_u",
        ),
    }
    setup, meas, ref, asked = setups[axis]
    out = _run(
        f"""
L = {law}
local st = take()
{setup}
for i = 1, 10 do
    local t = i * 0.038
    st = L.update(st, 0.038, measured_at({meas}), LIMITS, P)
end
local t = 10 * 0.038
local m = measured_at({meas})
print(show({ref}.x), show({ref}.v), show({ref}.a), show({asked}), show(m.psi_deg), show(m.ias_mps),
    show(P.k_heading_track), show(P.k_speed_error))
"""
    )
    return _nums(out)


def test_ab_a_heading_reference_on_its_goal_is_not_carried_past_it() -> None:
    """(ab): with the reference at rest on its goal and the nose 10 deg past it at 5 deg/s, the
    reference does not move (as flown it was carried 5 deg and took the 5 deg/s), and the
    wanted turn rate is `k_heading_track` (0.3 /s) x the error, toward the goal."""
    x, v, a, asked, psi, _ias, k_psi, _k_v = _upset("heading")
    assert (x, v, a) == (10.0, 0.0, 0.0)
    assert asked == pytest.approx(k_psi * (10.0 - psi), rel=1e-6)
    assert asked < 0.0


def test_ab_a_speed_reference_on_its_goal_is_not_carried_past_it() -> None:
    """D4-1 for speed (user 2026-12-05; the plan's recorded case, now passing): the aircraft
    18 km/h past its speed goal and still accelerating leaves the reference on the goal (the
    old bound put it 3 m/s behind the aircraft and gave it the aircraft's acceleration), and the
    wanted acceleration is the correction toward the goal alone."""
    x, v, a, asked, _psi, ias, _k_psi, k_v = _upset("speed")
    assert (x, v, a) == pytest.approx(
        (200 / 3.6, 0.0, 0.0), abs=1e-8
    )  # printed to 1e-9
    assert asked == pytest.approx(k_v * (200 / 3.6 - ias), rel=1e-6)


def test_ab_a_height_reference_on_its_goal_is_not_carried_past_it() -> None:
    """D4-1 for height (user 2026-12-05; the plan's recorded case, now passing): climbing at
    5 m/s past the goal leaves the reference on the goal (the old bound gave it the aircraft's
    rate less 2 m/s), and what is asked is downward."""
    x, v, a, asked, _psi, _ias, _k_psi, _k_v = _upset("height")
    assert (x, v, a) == (500.0, 0.0, 0.0)
    assert asked < 0.0


@pytest.mark.parametrize(
    ("setup", "meas", "ref", "asked", "expected"),
    [
        # Heading 6 deg in front of the nose and turning on at 5 deg/s.
        (
            "st.heading_goal_deg = 90.0; st.ref_hdg = { x = 16.0, v = 5.0, a = 0.5 }",
            "{}",
            "st.ref_hdg",
            "st.dbg_psi_dot_star",
            "P.k_heading_track * 6.0",
        ),
        # Speed 4 m/s in front of the aircraft and still accelerating at 1 m/s^2.
        (
            "st.speed_goal_mps = 250 / 3.6; st.ref_spd = { x = 200 / 3.6 + 4.0, v = 1.0, a = 0.2 }",
            "{}",
            "st.ref_spd",
            "st.dbg_a_f",
            "P.k_speed_error * 4.0",
        ),
        # The height 6 m in front of the aircraft and climbing at 3 m/s (1.16 (4), D6-2: the
        # height clock reads the height, as speed and heading read theirs).
        (
            "st.alt_goal_m = 900.0; st.ref_h = { x = 506.0, v = 3.0, a = 0.5 }",
            "{}",
            "st.ref_h",
            "st.dbg_a_u",
            "P.k_vs_error * 3.0 + P.k_alt_error * 6.0",
        ),
    ],
    ids=["heading", "speed", "height"],
)
def test_a_reference_too_far_ahead_stops_its_clock_and_asks_only_the_correction(
    setup: str, meas: str, ref: str, asked: str, expected: str
) -> None:
    """D4-1 (heading, and speed and height by the user's 2026-12-05 words): a reference more
    than its lead in front of the aircraft, the way it is going, stops its clock (value, rate
    and acceleration all kept) and its own rate of change is not asked: what is asked is the
    correction alone."""
    out = _run(
        f"""
local st = take()
{setup}
local before = {{ x = {ref}.x, v = {ref}.v, a = {ref}.a }}
st = L.update(st, 0.038, measured_at({meas}), LIMITS, P)
print(show({ref}.x - before.x), show({ref}.v - before.v), show({ref}.a - before.a), show({asked}),
    show({expected}))
"""
    )
    dx, dv, da, asked_v, expected_v = _nums(out)
    assert (dx, dv, da) == (0.0, 0.0, 0.0)
    assert asked_v == pytest.approx(expected_v, rel=1e-6)


_NOSE = "{ rest = 2.0, t_beta = 1.3, k_c = 7.0, lag = 0.7 }"
_SLOW_NOSE = "{ rest = 2.0, t_beta = 2.5, k_c = 15.0, lag = 1.5 }"


def _turn(
    v_kmh: int, turn: float, nose: str = _NOSE, extra: str = ""
) -> dict[str, float | str | None]:
    """A heading change on the toy with the nose (`bench/turns.lua` as an option of the toy;
    sanity only), bank limit 40 deg as in the plan's bench, 60 s."""
    out = _run(
        f"""
local limits = {{}}
for k, v in pairs(LIMITS) do limits[k] = v end
limits.max_turn_bank_deg = 40.0
local nose = {nose}
{extra}
local goal, dir = nil, {turn} >= 0 and 1.0 or -1.0
local past, last_out, step, prev, lo, hi, steer = -math.huge, 0.0, 0.0, nil, math.huge, -math.huge, 0.0
local wrap = function(a) return (a + 180.0) % 360.0 - 180.0 end
local r = T.run_case(L, S, P, {{ v_kmh = {v_kmh}, c = 0.3, h_m = 500.0, nose = nose, limits = limits }},
    function(st, p)
        goal = (st.heading_goal_deg + {turn}) % 360.0
        st.heading_goal_deg = goal
        st.alt_goal_m = p.h
        return st
    end, 60.0, function(p, st)
        local en = wrap(p.nose.psi - goal) * dir
        past = math.max(past, en)
        if math.abs(en) > 2.0 then last_out = p.t end
        if p.t > 45.0 then lo, hi = math.min(lo, en), math.max(hi, en) end
        if prev ~= nil then step = math.max(step, math.abs(st.dbg_phi_star - prev)) end
        prev = st.dbg_phi_star
        steer = math.abs(wrap(st.dbg_psi_s - p.nose.psi))
    end)
print("past", show(past))
print("last_out", show(last_out))
print("step", show(step))
print("swing", show(hi - lo))
print("steer_end", show(steer))
print("handback", tostring(r.handback))
"""
    )
    pairs = dict(zip(out[0::2], out[1::2], strict=True))
    return {k: (v if k == "handback" else _num(v)) for k, v in pairs.items()}


_TURNS = [
    (v, t) for v in (150, 200, 250) for t in (20.0, -20.0, 30.0, -30.0, 90.0, -90.0)
]


@pytest.mark.parametrize(("v_kmh", "turn"), _TURNS)
def test_aa_a_heading_change_ends_on_the_nose(v_kmh: int, turn: float) -> None:
    """(aa): 20, 30 and 90 deg at 150, 200 and 250 km/h, each way, on the toy with a nose:
    the nose goes less than 5 deg past the goal and is inside 2 deg for good (the last 15 s of
    60 s), with no swing larger than +-1 deg after 20 s; as flown a 90 deg change went 43 deg
    past."""
    res = _turn(v_kmh, turn)
    assert res["handback"] == "nil", res
    past, last_out, swing = res["past"], res["last_out"], res["swing"]
    assert isinstance(past, float) and past < 5.0, res
    assert isinstance(last_out, float) and last_out < 45.0, res
    assert isinstance(swing, float) and swing < 2.0, res


_STEP_XFAIL = pytest.mark.xfail(
    strict=True,
    reason=(
        "Amendment 4 bench, (aa) does not pass at 150 km/h on a 90 deg change: the wanted bank "
        "changes by 3.80 deg in one law step (the plan asks 3 deg; its own bench table reads 3.8 "
        "deg there). The heading clock's `wait` falls from 0.95 to 0.80 in one step during the "
        "roll-in, taking 1 deg/s out of the wanted turn rate. Goes to the user untuned."
    ),
)


@pytest.mark.parametrize(
    ("v_kmh", "turn"),
    [
        pytest.param(v, t, marks=_STEP_XFAIL) if (v, abs(t)) == (150, 90.0) else (v, t)
        for v, t in _TURNS
    ],
)
def test_aa_the_wanted_bank_never_steps_more_than_3_deg(
    v_kmh: int, turn: float
) -> None:
    """(aa): the wanted bank never changes by more than 3 deg in one law step (as flown, steps
    of 20 to 30 deg)."""
    res = _turn(v_kmh, turn)
    step = res["step"]
    assert isinstance(step, float) and step <= 3.0, res


@pytest.mark.parametrize(
    ("v_kmh", "turn"),
    [
        # A strict xfail from amendment 4 to 6 (the wanted bank stepped 7.06, then 7.83, then
        # 6.24 deg); passes since amendment 7's D7-1 (4.40 deg, the nose 1.46 deg past).
        (200, 90.0),
        (200, -90.0),
        (250, 30.0),
        (250, -30.0),
    ],
)
def test_aa_on_the_slower_nose(v_kmh: int, turn: float) -> None:
    """(aa): on the slower nose of 1.14's table (2.5 s, lag 1.5 s, 15 deg per 1.0), the two
    cases of that table each way: the nose goes less than 8 deg past and the wanted bank steps
    at most 5 deg."""
    res = _turn(v_kmh, turn, nose=_SLOW_NOSE)
    assert res["handback"] == "nil", res
    past, step = res["past"], res["step"]
    assert isinstance(past, float) and past < 8.0, res
    assert isinstance(step, float) and step <= 5.0, res


@pytest.mark.parametrize("mode", ["missing", "nan", "drop"])
@pytest.mark.parametrize(("v_kmh", "turn"), [(150, 90.0), (200, -90.0), (250, 30.0)])
def test_aa_without_a_sideslip_the_law_steers_the_nose(
    mode: str, v_kmh: int, turn: float
) -> None:
    """(aa): with the sideslip missing, non-finite, or dropping out mid-turn (8 s in), the
    steered heading ends on the nose's heading (the law steers the nose, as it flew), with no
    hand-back, and the nose still ends inside 2 deg for good."""
    extra = {
        "missing": 'nose.beta_mode = "missing"',
        "nan": 'nose.beta_mode = "nan"',
        "drop": "nose.drop_at = 8.0",
    }[mode]
    res = _turn(v_kmh, turn, extra=extra)
    assert res["handback"] == "nil", res
    assert res["steer_end"] == 0.0, res
    last_out = res["last_out"]
    assert isinstance(last_out, float) and last_out < 45.0, res


@pytest.mark.parametrize(("v_kmh", "turn"), _TURNS)
def test_aa_a_sideslip_dropping_out_mid_turn_steps_nothing(
    v_kmh: int, turn: float
) -> None:
    """(aa): the sideslip dropping out 8 s into the turn (the offset then 1.6 to 13.5 deg) adds
    no step of the wanted bank above 3 deg from the drop on: the offset is held 0.5 s and then
    fades at 2 deg/s."""
    out = _run(
        f"""
local limits = {{}}
for k, v in pairs(LIMITS) do limits[k] = v end
limits.max_turn_bank_deg = 40.0
local step, prev = 0.0, nil
T.run_case(L, S, P, {{ v_kmh = {v_kmh}, c = 0.3, h_m = 500.0, limits = limits,
    nose = {{ rest = 2.0, t_beta = 1.3, k_c = 7.0, lag = 0.7, drop_at = 8.0 }} }},
    function(st, p)
        st.heading_goal_deg = (st.heading_goal_deg + {turn}) % 360.0
        st.alt_goal_m = p.h
        return st
    end, 30.0, function(p, st)
        if prev ~= nil and p.t >= 8.0 then step = math.max(step, math.abs(st.dbg_phi_star - prev)) end
        prev = st.dbg_phi_star
    end)
print(show(step))
"""
    )
    assert _nums(out)[0] <= 3.0


@pytest.mark.xfail(
    strict=True,
    reason=(
        "Amendment 4 bench, (aa) with the sideslip missing from the take (the law steering the "
        "nose, D4-1 alone): the wanted bank steps up to 5.21 deg in one law step (150 km/h, 90 "
        "deg; 3.1 to 5.2 deg in the 30 and 90 deg changes), against the plan's 3 deg. The "
        "plan's own D4-1-alone column reads 2.0 to 5.0 deg. Goes to the user untuned."
    ),
)
@pytest.mark.parametrize("mode", ["missing", "nan"])
def test_aa_without_a_sideslip_the_wanted_bank_never_steps_more_than_3_deg(
    mode: str,
) -> None:
    worst = 0.0
    for v_kmh, turn in _TURNS:
        res = _turn(v_kmh, turn, extra=f'nose.beta_mode = "{mode}"')
        step = res["step"]
        assert isinstance(step, float)
        worst = max(worst, step)
    assert worst <= 3.0


# The steered heading (D4-2), unit by unit.


@pytest.mark.parametrize(
    ("beta", "rest", "ref_off"),
    [(2.0, 2.0, 0.0), (-1.0, -1.0, 0.0), (7.3, 7.3, 0.0), (25.0, 20.0, 0.0)],
)
def test_a_take_at_rest_starts_the_sideslip_at_rest_at_the_sideslip(
    beta: float, rest: float, ref_off: float
) -> None:
    """Co-moving Fields (amendments 4, 7 and 8, D7-1, D8-3): at a take at rest (the ball centred,
    the nose still, the wings level) the sideslip at rest is the sideslip within the input's own
    bound (`beta_max_deg`, 20 deg) and no other, so the heading reference is the nose's heading
    and the take moves nothing (it was +-3 deg until amendment 7, and 150 km/h's 7.3 deg started
    4.3 deg off). A take with the ball out is (aw)'s."""
    out = _run(
        f"""
local st = take(measured_at({{ sideslip_deg = {beta}, sideslip_valid = true }}))
print(show(st.beta_rest), show(st.ref_hdg.x - 10.0), tostring(st.beta_rejoin))
"""
    )
    assert _nums(out[:2]) == pytest.approx([rest, ref_off])
    assert out[2] == "false"


def test_a_take_without_a_sideslip_steers_the_nose_and_a_reading_joins_gradually() -> (
    None
):
    """With the sideslip missing at the take the trim is zero, so the sideslip at rest is the
    function alone (amendment 8, Co-moving Fields; it was zero before), and the steered heading
    is the nose's; a good reading then joins at no more than 2 deg/s (no step)."""
    out = _run(
        """
local st = take()
print(show(st.beta_trim), show(st.beta_off), tostring(st.beta_rejoin))
print(show(st.beta_rest - st.beta_fn), show(st.beta_fn))
local m = measured_at({ sideslip_deg = 6.0, sideslip_valid = true })
local worst, prev = 0.0, st.beta_off
for i = 1, 120 do
    st = L.update(st, 0.038, m, LIMITS, P)
    worst = math.max(worst, math.abs(st.beta_off - prev))
    prev = st.beta_off
end
print(show(worst), show(st.beta_off + st.beta_rest), tostring(st.beta_rejoin))
"""
    )
    assert _nums(out[:2]) == [0.0, 0.0] and out[2] == "true"
    rest_less_fn, fn = _nums(out[3:5])
    assert rest_less_fn == 0.0
    assert fn == pytest.approx(2.10, abs=0.005)
    worst, total = _nums(out[5:7])
    assert worst <= 2.0 * 0.038 + 1e-9
    assert total == pytest.approx(6.0)
    assert out[7] == "false"


@pytest.mark.parametrize(
    "bad",
    [
        "sideslip_deg = NAN, sideslip_valid = true",
        "sideslip_deg = math.huge, sideslip_valid = true",
        "sideslip_deg = -math.huge, sideslip_valid = true",
        "sideslip_valid = false",
    ],
)
def test_a_lost_sideslip_is_held_then_faded_never_read_as_none(bad: str) -> None:
    """D4-2, non-finite: a missing or non-finite sideslip keeps the last offset for 0.5 s, then
    fades it to zero at 2 deg/s (the steered heading becomes the nose's without a step); the
    sideslip at rest is not moved by it. Never read as "no sideslip". The offset of 5 deg is
    made by a sideslip at rest of 3 deg against a sideslip of 8 deg (as a speed change leaves
    it; since amendment 7 a take starts with no offset). Since amendment 8 the sideslip at rest
    is the function plus the trim, so the case sets the trim."""
    out = _run(
        f"""
local good = measured_at({{ sideslip_deg = 8.0, sideslip_valid = true }})
local st = take(good)
st.beta_trim, st.beta_off = 3.0 - st.beta_fn, 5.0
st.beta_rest = st.beta_fn + st.beta_trim
local off0, rest0 = st.beta_off, st.beta_rest
local held, worst, prev = nil, 0.0, off0
for i = 1, 200 do
    st = L.update(st, 0.038, measured_at({{ {bad} }}), LIMITS, P)
    if i == 13 then held = st.beta_off end
    worst = math.max(worst, math.abs(st.beta_off - prev))
    prev = st.beta_off
end
print(show(off0), show(held), show(worst), show(st.beta_off), show(st.beta_rest - rest0))
"""
    )
    off0, held, worst, final, rest_moved = _nums(out)
    assert off0 == 5.0
    assert held == 5.0  # 13 steps = 0.49 s: still held
    assert worst <= 2.0 * 0.038 + 1e-9
    assert final == 0.0
    assert rest_moved == 0.0


def test_the_sideslip_at_rest_follows_only_at_rest() -> None:
    """D4-2: the sideslip at rest follows the sideslip with 5 s while the heading reference is
    at rest and the wings level; while the reference turns it holds. Since amendment 7 (D7-1)
    it has no bound of its own: it reaches 9 deg, and past the input's own 20 deg it stops at
    20 (it stopped at 3 deg before). Since amendment 10a (1.20 (8)) the ball is live and centred,
    so the sideslip is where the ball centres, and the one step is under the 0.5 deg/s bound."""
    out = _run(
        """
local st = take(measured_at({ sideslip_deg = 1.0, sideslip_valid = true }))
local m = live_ball(measured_at({ sideslip_deg = 2.0, sideslip_valid = true }), 1)
local rest = L.update(st, 0.038, m, LIMITS, P).beta_rest
st.ref_hdg = { x = st.ref_hdg.x, v = 1.0, a = 0.0 }
local turning = L.update(st, 0.038, m, LIMITS, P).beta_rest
local function settle(beta)
    local s2 = take(measured_at({ sideslip_deg = 1.0, sideslip_valid = true }))
    local big = measured_at({ sideslip_deg = beta, sideslip_valid = true })
    -- 114 s: at 0.5 deg/s the first 16.5 of 19 deg take 33 s before the 5 s filter takes over.
    for i = 1, 3000 do s2 = L.update(s2, 0.038, live_ball(big, i), LIMITS, P) end
    return s2.beta_rest
end
print(show(rest), show(turning), show(settle(9.0)), show(settle(35.0)))
"""
    )
    rest, turning, nine, past_bound = _nums(out)
    assert rest == pytest.approx(1.0 + (2.0 - 1.0) * 0.038 / 5.0)
    assert turning == 1.0
    assert nine == pytest.approx(9.0, abs=1e-4)
    assert past_bound == pytest.approx(20.0, abs=1e-4)
    assert past_bound <= 20.0


def test_the_in_band_flag_reads_the_nose_not_the_steered_heading() -> None:
    """D4-2 and U77: on heading means the nose. With the nose on its goal and a 10 deg
    sideslip (the steered heading 7 deg off: a sideslip at rest of 3 deg, as a speed change
    leaves it, with the ball off its centre so it is not learnt in the step), the heading is in
    band. The ball is held constant, so D10-8 reads it as standing still and does not learn from
    it either (1.20 (8d)); a live ball would move the trim under the case."""
    out = _run(
        """
local m = measured_at({ sideslip_deg = 10.0, sideslip_valid = true, ball = P.ball_centre + 0.02 })
local st = take(m)
st.beta_trim = 3.0 - st.beta_fn
st.heading_goal_deg = 10.0
st = L.update(st, 0.038, m, LIMITS, P)
print(tostring(st.in_band_heading), show(st.dbg_psi_s))
"""
    )
    assert out[0] == "true"
    assert _num(out[1]) == pytest.approx(17.0)


def test_the_one_law_reads_its_own_ball_pace_and_pedal_scale() -> None:
    """D4-3: the one law's ball pace is its own `one_law.k_ball_pedal` (0.3 /s, today's value;
    today's `k_ball_pedal` is left alone), and the expected pedal with a raise is scaled by
    `rho_d_scale` (1.0)."""
    out = _run(
        """
local m = measured_at({ ball = P.ball_centre + 0.5 })
local function dd(cfg_over, top_over)
    local p = with_cfg(cfg_over)
    for k, v in pairs(top_over) do p[k] = v end
    return L.update(take(m, p), 0.038, m, LIMITS, p).dbg_dd
end
print(show(CFG.k_ball_pedal), show(CFG.rho_d_scale), show(dd({}, {})), show(dd({ k_ball_pedal = 0.6 }, {})),
    show(dd({}, { k_ball_pedal = 0.6 })))
print(show(L.expected_pedal(0.01, nil, 150.0, with_cfg({ rho_d_scale = 1.5, slip_pedals = 0 }).one_law)))
"""
    )
    k, scale, base, own, today = _nums(out[:5])
    assert (k, scale) == (0.3, 1.0)
    assert own == pytest.approx(2.0 * base)
    assert today == base
    # At 150 km/h (0.28, the ball table; since amendment 10 the sideslip table's 0.45 x 1.5
    # passes `expect_share` there too): since amendment 5 (D5-4) 200 and 250 km/h x 1.5 do.
    assert _nums(out[5:])[0] == pytest.approx(-0.28 * 1.5 * 0.01)


def test_the_trace_carries_the_references() -> None:
    """D4-4: the trace line carries the heading reference and its rate, the steered heading,
    the three clocks' `wait`, the sideslip at rest, the speed reference, the height reference
    and its rate; how far the height plan is in front, and the lift row's look-ahead; the
    expected lag taken off the speed correction (amendment 7, D7-4); the sideslip at rest's trim
    (amendment 8, D8-4), with `ol_beta_rest` the function plus it."""
    out = _run(
        """
local m = measured_at({ sideslip_deg = 1.5, sideslip_valid = true })
local st = L.update(take(m), 0.038, m, LIMITS, P)
print(L.trace_fields(st))
"""
    )
    fields = dict(token.split("=", 1) for token in out)
    for name in (
        "ol_ref_hdg",
        "ol_ref_hdg_v",
        "ol_psi_s",
        "ol_wait",
        "ol_beta_rest",
        "ol_ref_spd",
        "ol_ref_h",
        "ol_ref_h_v",
        "ol_wait_spd",
        "ol_wait_h",
        "ol_turn_ped",
        "ol_phi_lead",
        "ol_gap_h",
        "ol_lift_ahead",
        "ol_spd_trail",
        "ol_beta_trim",
    ):
        assert math.isfinite(float(fields[name])), (name, fields)
    assert float(fields["ol_psi_s"]) == pytest.approx(10.0)
    assert float(fields["ol_beta_rest"]) == pytest.approx(1.5)
    assert float(fields["ol_wait"]) == 1.0
    # Amendment 6 (1.16 (4), D6-5): on its goal the height plan is nowhere in front, and the
    # lift row's factor less 1 is 0.212 at 200 km/h (0.53 x 0.4 s; the main-loop addition of
    # 2026-12-06 made the loss a line in speed).
    assert float(fields["ol_gap_h"]) == 0.0
    assert float(fields["ol_lift_ahead"]) == pytest.approx(0.212)
    # Amendment 7 (D7-4): in a hold no expected lag is taken off.
    assert float(fields["ol_spd_trail"]) == 0.0
    # Amendment 8 (D8-4): the take at rest measured 1.5 deg; the trim is that less the function
    # at 200 km/h (2.10 deg), to the trace's four decimals.
    assert float(fields["ol_beta_trim"]) == pytest.approx(1.5 - 2.1, abs=1e-4)


# (ac), the flight-matched pitch case.

_AC_SWING = """
local function prof(kp)
    local p = with_cfg({ k_rate_pitch = kp })
    return p
end
-- The stick's swing over the last 10 s of a 25 s hold at 200 km/h after a 1 deg/s kick: half
-- its peak to peak, and its frequency from crossings of its mean.
function swing(kp, scale)
    local xs = {}
    local r = T.run_case(L, S, prof(kp), { v_kmh = 200, c = 0.4, h_m = 500, q_deg_s = 1.0,
        true_scale = scale }, function(st, p) st.alt_goal_m = p.h; return st end, 25.0,
        function(p, st, cmd) if p.t > 15.0 then xs[#xs + 1] = cmd.s end end)
    if r.handback then return 99.0, 0.0 end
    local lo, hi, mean = math.huge, -math.huge, 0.0
    for _, x in ipairs(xs) do lo, hi, mean = math.min(lo, x), math.max(hi, x), mean + x end
    mean = mean / #xs
    local cross = 0
    for i = 2, #xs do if (xs[i - 1] - mean) * (xs[i] - mean) < 0 then cross = cross + 1 end end
    return (hi - lo) / 2, cross / 2 / 10.0
end
"""


@pytest.mark.xfail(
    strict=True,
    reason=(
        "Amendment 4 bench, (ac) recorded: no toy setting of the stick's effect (0.9 to 3.0 of "
        "the cell), transport delay (0.038 to 0.3 s) and actuator lag (0.05 to 0.2 s) makes 2.5 "
        "/s swing at about 1.3 Hz, 4.0 /s more, and 1.5 /s quiet with the stick 1.3 times "
        "stronger. Nearest, 2.0 x the cell on the measured path: 2.5 /s +-0.27 at 1.30 Hz, 4.0 "
        "/s +-0.41, 1.5 /s at 2.6 x +-0.30 at 1.20 Hz. The flight's written steps put the stick "
        "at 0.84 to 0.95 of the cell, 0.16 to 0.20 s to acceleration. Not tuned to pass."
    ),
)
def test_ac_a_flight_matched_pitch_case() -> None:
    """(ac): on the toy setting where 2.5 /s swings at about 1.3 Hz and 4.0 /s more (as the
    aircraft did on 2026-12-05: +-0.05 at 1.33 Hz and +-0.25 at 1.13 Hz), 1.5 /s is quiet with
    the stick's effect a further 1.3 times stronger."""
    out = _run(
        _AC_SWING
        + """
local a25, f25 = swing(2.5, 2.0)
local a40 = swing(4.0, 2.0)
local a15 = swing(1.5, 2.6)
print(show(a25), show(f25), show(a40), show(a15))
"""
    )
    a25, f25, a40, a15 = _nums(out)
    assert a25 > 0.01 and 1.1 <= f25 <= 1.5 and a40 > a25
    assert a15 < 0.005


# ---------------------------------------------------------------------------------------------
# Amendment 5 (plan 1.15): the pedals and the bank lead the roll-out, the sideslip at rest is
# learnt only with the nose at rest, the lift row's delivery, the one law's own speed cap (U80)
# ---------------------------------------------------------------------------------------------

# (ag), the lift row's delivery on the toy (D5-5), is folded into (ak) (plan 1.16 (7)).

# (ad) Turns on the toy's pedal-moved nose, fitted to card 1 (`T.YAW_FIT`).

_TURN5 = """
-- A heading change on the pedal-moved nose: furthest past the goal (heading plan, direction of
-- flight, nose), the nose's largest error from 10 s after the roll-out, how far it comes back
-- through the goal once past, the largest bank, the fastest pedal, and the pedals' largest
-- position either way (amendment 10, (bl)).
function turn5(v_kmh, turn, limit, profile, kick)
    local limits = {}
    for k, v in pairs(LIMITS) do limits[k] = v end
    limits.max_turn_bank_deg = limit
    local y = T.YAW_FIT[v_kmh]
    local wrap = function(a) return (a + 180.0) % 360.0 - 180.0 end
    local goal, dir = nil, turn >= 0 and 1.0 or -1.0
    local pp, pv, pn, e10, back, bank = -math.huge, -math.huge, -math.huge, 0.0, 0.0, 0.0
    local passed, banked, t_roll, kicked, rest0, rest_moved = false, false, nil, false, nil, 0.0
    local d_abs = 0.0
    local r = T.run_case(L, S, profile or P, { v_kmh = v_kmh, c = 0.3, h_m = 500.0, yaw = y, limits = limits },
        function(st, p)
            goal = (st.heading_goal_deg + turn) % 360.0
            st.heading_goal_deg = goal
            st.alt_goal_m = p.h
            return st
        end, 75.0, function(p, st, cmd)
            d_abs = math.max(d_abs, math.abs(cmd.d))
            if kick ~= nil and not kicked and p.t >= 5.0 then
                p.yaw.psi = (p.yaw.psi + kick) % 360.0
                kicked, rest0, t_roll = true, st.beta_rest, p.t
            end
            if rest0 ~= nil then rest_moved = math.max(rest_moved, math.abs(st.beta_rest - rest0)) end
            local en = wrap(p.yaw.psi - goal) * dir
            pn = math.max(pn, en)
            pv = math.max(pv, wrap(p.psi - y.rest - goal) * dir)
            pp = math.max(pp, wrap(st.ref_hdg.x - goal) * dir)
            if kick == nil then
                passed = passed or en > 0.0
                if passed then back = math.max(back, -en) end
            end
            if math.abs(p.phi) > 10.0 then banked = true end
            if banked and t_roll == nil and math.abs(p.phi) < 5.0
                and math.abs(wrap(goal - p.psi + y.rest)) < 15.0 then t_roll = p.t end
            if t_roll ~= nil and p.t >= t_roll + 10.0 then e10 = math.max(e10, math.abs(en)) end
            bank = math.max(bank, math.abs(p.phi))
        end)
    print("plan", show(pp), "vector", show(pv), "nose", show(pn), "e10", show(e10), "back", show(back),
        "bank", show(bank), "ped_rate", show(r.max_d_rate), "rest_moved", show(rest_moved),
        "d_abs", show(d_abs), "handback", tostring(r.handback))
end
"""


def _turn5(
    v_kmh: int,
    turn: float,
    limit: float,
    profile: str = "P",
    kick: str = "nil",
) -> dict[str, float | str | None]:
    out = _run(_TURN5 + f"turn5({v_kmh}, {turn}, {limit}, {profile}, {kick})\n")
    pairs = dict(zip(out[0::2], out[1::2], strict=True))
    return {k: (v if k == "handback" else _num(v)) for k, v in pairs.items()}


_TURNS5 = [
    (v, t, b)
    for b in (30.0, 40.0)
    for v in (150, 200, 250)
    for t in (20.0, -20.0, 30.0, -30.0, 90.0, -90.0)
]


@pytest.mark.parametrize(("v_kmh", "turn", "limit"), _TURNS5)
def test_ad_a_heading_change_on_the_pedal_moved_nose(
    v_kmh: int, turn: float, limit: float
) -> None:
    """(ad): 20, 30 and 90 deg at 150, 200 and 250 km/h, each way, bank limit 30 and 40 deg, on
    the nose the pedals move: the nose at most 2 deg past the goal, inside 1 deg from 10 s after
    the roll-out, back through the goal by at most 0.5 deg; the direction of flight at most 1 deg
    past; the pedals never faster than 0.8 /s. Card 1 flew 5.4 to 9.6 deg past."""
    res = _turn5(v_kmh, turn, limit)
    assert res["handback"] == "nil", res
    for key, bound in (
        ("nose", 2.0),
        ("e10", 1.0),
        ("back", 0.5),
        ("vector", 1.0),
        ("ped_rate", 0.8),
    ):
        value = res[key]
        assert isinstance(value, float) and value <= bound, (key, res)


@pytest.mark.parametrize(
    ("v_kmh", "turn", "limit"),
    [
        pytest.param(
            v,
            t,
            b,
            marks=pytest.mark.xfail(
                strict=True,
                reason=(
                    "Amendment 5 bench, (ad) at the 40 deg limit, 250 km/h, 90 deg left: the "
                    "bank reaches 41.26 deg, 1.26 deg past its limit (the plan asks 1 deg). The "
                    "law of 1.14 on the same nose reads 41.04 deg; D5-4's larger right pedal "
                    "with the raise adds the rest through the toy's pedal-to-bank cross cell "
                    "(the expected pedal with the collective is added after the solve, so the "
                    "roll row does not see it). At the card's 30 deg every case is within "
                    "0.90 deg. With the toy losing lift to its vertical speed (amendment 6, "
                    "D6-4): 41.18 deg. Goes to the user untuned."
                ),
            ),
        )
        if (v, t, b) == (250, -90.0, 40.0)
        else (v, t, b)
        for v, t, b in _TURNS5
    ],
)
def test_ad_the_bank_passes_its_limit_by_at_most_1_deg(
    v_kmh: int, turn: float, limit: float
) -> None:
    """(ad): the bank at most 1 deg past its limit."""
    res = _turn5(v_kmh, turn, limit)
    bank = res["bank"]
    assert isinstance(bank, float) and bank <= limit + 1.0, res


@pytest.mark.parametrize(
    ("v_kmh", "turn"),
    [(v, t) for v in (200, 250) for t in (20.0, -20.0, 30.0, -30.0, 90.0, -90.0)],
)
def test_ad_without_the_turns_pedal_and_the_banks_lead_it_flies_as_card_1(
    v_kmh: int, turn: float
) -> None:
    """(ad)'s counterfactual: with `turn_ped_scale` 0 and `bank_lead_share` 0 the same turns at
    the card's 30 deg limit go more than 4 deg past, as card 1 did (5.4 to 9.6 deg); on the
    bench 4.2 to 7.5 deg at 200 and 250 km/h. 150 km/h was not flown (3.2 to 8.9 deg there).
    Card 1 flew the pedals on the ball, so `slip_pedals` 0 (amendment 10)."""
    res = _turn5(
        v_kmh,
        turn,
        30.0,
        profile="with_cfg({ turn_ped_scale = 0.0, bank_lead_share = 0.0, slip_pedals = 0 })",
    )
    nose = res["nose"]
    assert isinstance(nose, float) and nose > 4.0, res


# (ae) The turn's pedal by itself (D5-1).


def test_ae_the_turns_pedal_by_side_and_speed() -> None:
    """(ae): right pedal for a right turn and left for a left (law domain, + right); 0.044 per
    deg/s of the bank's turn rate at 200 km/h and 0.055 at 250 km/h; never beyond
    `turn_ped_max`; `turn_ped_lead_s` ahead along the wanted roll rate."""
    out = _run(
        """
local function tr(bank, v) return 9.81 * math.tan(math.rad(bank)) / v * 180 / math.pi end
local v2, v25 = 200 / 3.6, 250 / 3.6
print(show(L.turn_pedal(20.0, v2, 200.0, 0.0, P)), show(L.turn_pedal(-20.0, v2, 200.0, 0.0, P)))
print(show(L.turn_pedal(20.0, v2, 200.0, 0.0, P) / tr(20.0, v2)))
print(show(L.turn_pedal(20.0, v25, 250.0, 0.0, P) / tr(20.0, v25)))
print(show(L.turn_pedal(10.0, v2, 200.0, 10.0, P) / tr(15.0, v2)))
local big = with_cfg({ turn_ped_scale = 1.5 })
print(show(L.turn_pedal(60.0, 300 / 3.6, 300.0, 20.0, big)), show(L.turn_pedal(-60.0, 300 / 3.6, 300.0, -20.0, big)))
"""
    )
    right, left, k200, k250, ahead, cap_r, cap_l = _nums(out)
    assert right > 0.0 and left == pytest.approx(-right)
    assert k200 == pytest.approx(0.044)
    assert k250 == pytest.approx(0.055)
    # 10 deg + 0.5 s x 10 deg/s: the pedal of 15 deg.
    assert ahead == pytest.approx(0.044)
    assert cap_r == 0.5 and cap_l == -0.5


def test_ae_a_take_in_a_bank_moves_no_pedal_for_the_turn() -> None:
    """(ae): a take in a 20 deg bank stores the turn's pedal for that bank, so its first step
    moves the pedals by nothing for it."""
    out = _run(
        """
local m = measured_at({ bank_deg = 20.0, phi_bar = 20.0 })
local st = take(m)
local nx = L.update(st, 0.038, m, LIMITS, P)
print(show(st.turn_ped), show(nx.dbg_turn_dd))
"""
    )
    stored, moved = _nums(out)
    assert stored > 0.1
    assert abs(moved) < 1e-3


@pytest.mark.parametrize(
    "bad",
    [
        "{ bank_deg = NAN }",
        "{ bank_deg = math.huge }",
        "{ bank_deg = -math.huge }",
        "{ bank_valid = false }",
        "{ ias_mps = NAN }",
        "{ ias_mps = math.huge }",
        "{ ias_valid = false }",
    ],
)
def test_ae_a_missing_bank_or_speed_holds_the_turns_pedal(bad: str) -> None:
    """(ae): with the bank or the speed missing, NaN or infinite the turn's pedal holds and
    moves nothing (it is never read as wings level); the next good step moves it by at most the
    pedals' 0.8 /s."""
    out = _run(
        f"""
local bank = measured_at({{ bank_deg = 30.0, phi_bar = 30.0 }})
local st = take(bank)
local held = st.turn_ped
local bad = measured_at({bad})
bad.phi_bar = bad.bank_deg
local nx = L.update(st, 0.038, bad, LIMITS, P)
local after = L.update(nx, 0.038, measured_at(), LIMITS, P)
print(show(held), show(nx.turn_ped), show(nx.dbg_turn_dd or 0.0), show(after.dbg_turn_dd))
"""
    )
    held, kept, moved, next_move = _nums(out)
    assert held > 0.1
    assert kept == held
    assert moved == 0.0
    # Wings level now: the turn's pedal comes off, at the pedals' pace (law domain, + right).
    assert next_move == pytest.approx(-0.8 * 0.038)


def test_ae_turn_ped_scale_0_writes_what_the_law_without_the_term_writes() -> None:
    """(ae): `turn_ped_scale` 0 writes, step for step, what the law writes with no turn's pedal
    at all (as 1.14 did), through a whole 90 deg turn on the pedal-moved nose."""
    out = _run(
        """
local function fly(profile, law)
    local cmds = {}
    local limits = {}
    for k, v in pairs(LIMITS) do limits[k] = v end
    limits.max_turn_bank_deg = 30.0
    T.run_case(law, S, profile, { v_kmh = 200, c = 0.3, h_m = 500.0, yaw = T.YAW_FIT[200], limits = limits },
        function(st, p) st.heading_goal_deg = (st.heading_goal_deg + 90) % 360; st.alt_goal_m = p.h; return st end,
        40.0, function(p, st, cmd) cmds[#cmds + 1] = cmd end)
    return cmds
end
local off = fly(with_cfg({ turn_ped_scale = 0.0 }), L)
local L0 = dofile(LAW_PATH)
L0.turn_pedal = function() return nil end
local none = fly(P, L0)
local diff, moved = 0.0, 0.0
for i = 1, #off do
    for _, ax in ipairs({ "s", "l", "c", "d" }) do diff = math.max(diff, math.abs(off[i][ax] - none[i][ax])) end
    if i > 1 then moved = math.max(moved, math.abs(off[i].d - off[i - 1].d)) end
end
print(#off, show(diff), show(moved))
"""
    )
    steps, diff, moved = out[0], _num(out[1]), _num(out[2])
    assert int(steps) > 1000
    assert diff == 0.0
    assert moved is not None and moved > 0.0  # the pedals did move in the turn


# (af) The bank's lead (D5-2).


def test_af_the_banks_lead_only_ever_takes_bank_off() -> None:
    """(af): the lead is zero wherever it would add bank, zero with the heading plan's clock
    stopped, scaled by what the lift sharing left of the turn; on the way out of a right turn it
    is (V_t / g) x cos^2(bank) x the plan's change of turn rate."""
    out = _run(
        """
local v = 200 / 3.6
print(show(L.bank_lead(1.0, 1.0, 1.0, 20.0, v, CFG)), show(L.bank_lead(-1.0, 1.0, 1.0, -20.0, v, CFG)))
print(show(L.bank_lead(-1.0, 0.0, 1.0, 20.0, v, CFG)))
local full = L.bank_lead(-1.0, 1.0, 1.0, 20.0, v, CFG)
print(show(full), show(L.bank_lead(-1.0, 1.0, 0.5, 20.0, v, CFG)), show(L.bank_lead(1.0, 1.0, 1.0, -20.0, v, CFG)))
print(show(L.bank_lead(-1.0, 1.0, 1.0, 20.0, v, with_cfg({ bank_lead_share = 0.0 }).one_law)))
print(show(L.bank_lead(NAN, 1.0, 1.0, 20.0, v, CFG)), show(L.bank_lead(-1.0, 1.0, 1.0, NAN, v, CFG)),
    show(L.bank_lead(-1.0, 1.0, 1.0, 20.0, math.huge, CFG)))
"""
    )
    adds_r, adds_l, stopped, full, half, out_l, off, nan_a, nan_phi, inf_v = _nums(out)
    assert adds_r == 0.0 and adds_l == 0.0
    assert stopped == 0.0
    expected = -(200 / 3.6) / 9.81 * math.cos(math.radians(20.0)) ** 2
    assert full == pytest.approx(expected)
    assert half == pytest.approx(expected / 2.0)
    assert out_l == pytest.approx(-expected)
    assert off == 0.0
    assert (nan_a, nan_phi, inf_v) == (0.0, 0.0, 0.0)


def test_af_bank_lead_share_0_writes_what_the_law_without_the_lead_writes() -> None:
    """(af): `bank_lead_share` 0 writes, step for step, what the law writes with no lead (as
    1.14 did); and with the lead the wanted roll rate stays inside 20 deg/s and changes by at most
    25 deg/s^2, through 90 deg turns each way at 250 km/h on the pedal-moved nose."""
    out = _run(
        """
local function fly(profile, law, turn)
    local cmds, rate, accel, prev = {}, 0.0, 0.0, nil
    local limits = {}
    for k, v in pairs(LIMITS) do limits[k] = v end
    limits.max_turn_bank_deg = 40.0
    T.run_case(law, S, profile, { v_kmh = 250, c = 0.3, h_m = 500.0, yaw = T.YAW_FIT[250], limits = limits },
        function(st, p) st.heading_goal_deg = (st.heading_goal_deg + turn) % 360; st.alt_goal_m = p.h; return st end,
        40.0, function(p, st, cmd)
            cmds[#cmds + 1] = cmd
            rate = math.max(rate, math.abs(st.want.phi_dot))
            if prev ~= nil then accel = math.max(accel, math.abs(st.want.phi_dot - prev) / 0.038) end
            prev = st.want.phi_dot
        end)
    return cmds, rate, accel
end
local L0 = dofile(LAW_PATH)
L0.bank_lead = function() return 0.0 end
local off = fly(with_cfg({ bank_lead_share = 0.0 }), L, 90)
local none = fly(P, L0, 90)
local diff = 0.0
for i = 1, #off do
    for _, ax in ipairs({ "s", "l", "c", "d" }) do diff = math.max(diff, math.abs(off[i][ax] - none[i][ax])) end
end
local _, r1, a1 = fly(P, L, 90)
local _, r2, a2 = fly(P, L, -90)
print(show(diff), show(math.max(r1, r2)), show(math.max(a1, a2)))
"""
    )
    diff, rate, accel = _nums(out)
    assert diff == 0.0
    assert rate <= 20.0 + 1e-9
    assert accel <= 25.0 + 1e-6


# (ah) The sideslip at rest (D5-3).


_OFF10 = "with_cfg({ slip_pedals = 0 })"


@pytest.mark.parametrize(
    ("over", "profile"),
    [
        ("{ psi_dot_deg_s = 0.5 }", "P"),
        ("{ psi_dot_deg_s = -0.5 }", "P"),
        ("{ ball = P.ball_centre + 0.02 }", _OFF10),
        ("{ ball = P.ball_centre - 0.02 }", _OFF10),
        ("{ ball = NAN }", "P"),
        ("{ psi_dot_deg_s = NAN, r_deg_s = NAN }", "P"),
    ],
)
def test_ah_the_sideslip_at_rest_holds_unless_the_nose_is_at_rest(
    over: str, profile: str
) -> None:
    """(ah): the sideslip at rest holds while the nose turns faster than 0.3 deg/s, and with the
    ball or the turn rate missing (the ball live, 1.20 (8d)). The ball more than `beta_rest_ball`
    off its centre shuts the gate of 1.19, so those two run with `slip_pedals` 0, where that gate
    still is; with it on, D10-8 learns from that ball (bo)."""
    out = _run(
        f"""
local prof = {profile}
local st = take(measured_at({{ sideslip_deg = 1.0, sideslip_valid = true }}), prof)
local m = live_ball(measured_at({{ sideslip_deg = 2.0, sideslip_valid = true }}), 1)
for k, v in pairs({over}) do m[k] = v end
print(show(L.update(st, 0.038, m, LIMITS, prof).beta_rest))
"""
    )
    assert _nums(out)[0] == 1.0


def test_ah_a_nose_put_3_deg_off_at_rest_hardly_moves_the_sideslip_at_rest() -> None:
    """(ah): holding a heading at 200 and 250 km/h on the pedal-moved nose, the nose put 3 deg
    off at 5 s: the sideslip at rest moves by at most 0.3 deg in the 70 s that follow."""
    for v_kmh in (200, 250):
        res = _turn5(v_kmh, 0.0, 30.0, kick="3.0")
        moved = res["rest_moved"]
        assert isinstance(moved, float) and moved <= 0.3, (v_kmh, res)


# The one law's own speed cap (1.15 (7), U80).


def test_u80_a_speed_up_to_250_never_puts_the_nose_more_than_10_deg_down() -> None:
    """1.15 (7), U80: a 200 to 250 km/h speed-up on the toy never asks the nose more than 10 deg
    below the horizon, and the toy's nose does not go there either (-8.9 deg at the shipped 0.8
    m/s^2). With today's 1.4 m/s^2, as card 1 flew, it asks -13.1 deg."""
    out = _run(
        """
local function lowest(profile)
    local want, nose = 0.0, 0.0
    T.run_case(L, S, profile, { v_kmh = 200, c = 0.4, h_m = 500 }, function(st, p)
        st.speed_goal_mps = 250 / 3.6
        st.alt_goal_m = p.h
        return st
    end, 60.0, function(p, st)
        want, nose = math.min(want, st.dbg_theta_star), math.min(nose, p.theta)
    end)
    return want, nose
end
local w, n = lowest(P)
local w14, n14 = lowest(with_cfg({ speed_accel_cap_mps2 = 1.4 }))
print(show(w), show(n), show(w14), show(n14), show(P.speed_accel_cap_mps2), show(CFG.speed_accel_cap_mps2))
"""
    )
    want, nose, want14, nose14, today, own = _nums(out)
    assert want >= -10.0 and nose >= -10.0
    assert want14 < -10.0 and nose14 < -10.0
    assert today == 1.4  # the profile's top-level cap, separate from the one law's own
    assert own < today


# (ai) The speed change at the collective's stop (D5-6): its bench gate.


@pytest.mark.xfail(
    strict=True,
    reason=(
        "Amendment 5, D5-6's bench gate: the toy with lift falling 0.054 g per % of rotor RPM "
        "(1.14's number) does not nod the nose on 200 to 250 km/h as the aircraft did: one "
        "reversal of more than 5 deg, the nose's return as the speed arrives (-13.8 to -3.8 deg), "
        "at cap 1.4 and 0.8 and from a collective of 0.0, 0.4 and 0.5; the collective never "
        "nears its stop (0.47 at most from 0.4). Card 1: three reversals of 7.6 to 10 deg with "
        "the collective on its stop. From 0.6 up the toy instead sinks "
        "without end (its rotor RPM is set by the collective alone, so a raise loses more lift "
        "than it gives). D5-6 is not built on a guess (plan 1.15 (4)); it comes back with these "
        "numbers."
    ),
)
def test_ai_the_toy_nods_the_nose_twice_as_card_1_did() -> None:
    """(ai), first part, the gate: as built, with today's 1.4 m/s^2 as card 1 flew, 200 to 250
    km/h on the toy with lift that falls with the rotor RPM reverses the nose by more than 5 deg
    at least twice."""
    out = _run(
        """
local count, dir, high, low = 0, 0, nil, nil
T.run_case(L, S, with_cfg({ speed_accel_cap_mps2 = 1.4 }),
    { v_kmh = 200, c = 0.4, h_m = 500, rpm_lift = { g_per_pct = 0.054 } }, function(st, p)
        st.speed_goal_mps = 250 / 3.6
        st.alt_goal_m = p.h
        return st
    end, 60.0, function(p)
        local v = p.theta
        if high == nil then high, low = v, v
        elseif dir == 0 then
            high, low = math.max(high, v), math.min(low, v)
            if v < high - 5 then dir, low = -1, v elseif v > low + 5 then dir, high = 1, v end
        elseif dir > 0 then
            if v > high then high = v elseif v < high - 5 then dir, low, count = -1, v, count + 1 end
        else
            if v < low then low = v elseif v > low + 5 then dir, high, count = 1, v, count + 1 end
        end
    end)
print(count)
"""
    )
    assert int(out[0]) >= 2


# ---------------------------------------------------------------------------------------------
# Amendment 6 (plan 1.16): no fixed collective floor in the one law, the height plan waits on
# the height, the lift row asks for the lift the vertical speed is about to take, and the toy
# loses that lift (0.5 m/s^2 per m/s by default)
# ---------------------------------------------------------------------------------------------

_HEIGHT6 = """
-- The profile with some top-level and some `one_law` fields replaced.
function with_both(top, cfg)
    local p = with_cfg(cfg or {})
    for k, v in pairs(top or {}) do p[k] = v end
    return p
end
-- One height change of `change` m on the toy at 500 m, flown for `dur` s: the lift row's
-- delivery (achieved upward acceleration, the vertical speed's slope over 10 steps each side,
-- fitted as gain x the asked `ol_a_u` some steps earlier; the lag with the smallest residual,
-- the replay tool's `delivery`), how far past the goal and back through it, the last time it
-- was more than 2 m from the goal, the lowest height clock, the collective's range and fastest
-- movement, the largest vertical speed either way, and any hand-back.
function hchange(change, plant, profile, dur)
    local ts, ws, asked = {}, {}, {}
    local goal, past, back, t_out, wait_min = nil, -math.huge, 0.0, 0.0, 1.0
    local dir = change > 0 and 1 or -1
    local passed, c_lo, c_hi, w_hi, w_lo = false, math.huge, -math.huge, -math.huge, math.huge
    plant.h_m = plant.h_m or 500
    plant.v_kmh = plant.v_kmh or 200
    plant.c = plant.c or 0.0
    local r = T.run_case(L, S, profile or P, plant, function(st, p)
        goal = p.h + change
        st.alt_goal_m = goal
        return st
    end, dur or 60.0, function(p, st, cmd)
        ts[#ts + 1], ws[#ws + 1], asked[#asked + 1] = p.t, p.w, st.dbg_a_u
        local e = (p.h - goal) * dir
        past = math.max(past, e)
        passed = passed or e > 0
        if passed then back = math.max(back, -e) end
        if math.abs(e) > 2.0 then t_out = p.t end
        wait_min = math.min(wait_min, st.dbg_wait_h or 1.0)
        c_lo, c_hi = math.min(c_lo, cmd.c), math.max(c_hi, cmd.c)
        w_hi, w_lo = math.max(w_hi, p.w), math.min(w_lo, p.w)
    end)
    local n, acc = #ts, {}
    for i = 1, n do
        local a, b = math.max(1, i - 10), math.min(n, i + 10)
        acc[i] = (ws[b] - ws[a]) / (ts[b] - ts[a])
    end
    local best = { math.huge, 0, 0 }
    for lag = 0, 39 do
        local sxy, sxx = 0.0, 0.0
        for i = lag + 1, n do sxy = sxy + asked[i - lag] * acc[i]; sxx = sxx + asked[i - lag] ^ 2 end
        local g, res = sxy / sxx, 0.0
        for i = lag + 1, n do res = res + (acc[i] - g * asked[i - lag]) ^ 2 end
        if res < best[1] then best = { res, lag, g } end
    end
    io.write("gain=", show(best[3]), " lag=", show(best[2] * 0.038), " past=", show(past),
        " back=", show(back), " t_in=", show(t_out), " wait_min=", show(wait_min),
        " c_lo=", show(c_lo), " c_hi=", show(c_hi), " c_rate=", show(r.max_c_rate),
        " w_hi=", show(w_hi), " w_lo=", show(w_lo), " handback=", tostring(r.handback), "\\n")
end
"""


def _height6(calls: str) -> list[dict[str, str]]:
    """Runs `_HEIGHT6` and then `calls`; one dict per `hchange(...)` called."""
    out = _run(_HEIGHT6 + calls)
    rows: list[dict[str, str]] = []
    for token in out:
        key, value = token.split("=", 1)
        if key == "gain":
            rows.append({})
        rows[-1][key] = value
    return rows


def _f(row: dict[str, str], key: str) -> float:
    value = _num(row[key])
    assert value is not None, (key, row)
    return value


# (aj) The counterfactual: without the lift row's look-ahead, the toy that loses lift to its
# vertical speed falls short and goes past as the aircraft did on card 2.


def test_aj_without_the_look_ahead_a_toy_that_loses_lift_falls_short_as_card_2_did() -> (
    None
):
    """(aj): on the toy losing 0.5 m/s^2 per m/s of vertical speed, with `lift_per_vs_scale` 0,
    a 100 m climb at 200 km/h from the flown level collective (0.0) delivers under 0.85 of what
    the lift row asks and goes more than 2.5 m past (bench 0.81, 3.00 m; flown 0.78, 3.66 m).
    With the toy's loss at 0, the same law delivers 0.95 to 1.05 (what (ag) asserted)."""
    lossy, plain = _height6(
        """
local off = with_cfg({ lift_per_vs_scale = 0.0 })
hchange(100, { lift_per_vs = 0.5 }, off)
hchange(100, { lift_per_vs = 0.0 }, off)
"""
    )
    assert _f(lossy, "gain") < 0.85, lossy
    assert _f(lossy, "past") > 2.5, lossy
    assert 0.95 <= _f(plain, "gain") <= 1.05, plain
    assert lossy["handback"] == plain["handback"] == "nil"


# (ak) Height changes with the look-ahead, at three speeds; (ag) is folded in (the 27 m and
# 100 m climbs at 200 km/h, now from the flown level collective).

_AK_START_C = {150: 0.0, 200: 0.0, 250: 0.3}


@pytest.mark.parametrize("v_kmh", [150, 200, 250])
def test_ak_height_changes_stop_on_their_height_with_the_look_ahead(v_kmh: int) -> None:
    """(ak), D6-3: 27 m and 100 m, up and down, on the toy losing 0.5 m/s^2 per m/s: achieved
    over asked 0.90 to 1.10 and at most 0.5 s later; at most 1 m past; back through by at most
    0.5 m; 100 m inside 2 m for good in at most 22 s (U81); the height clock 1.00 throughout;
    the collective never faster than 0.4 /s. The start collective is 0.0 at 150 and 200 km/h
    (flown, 200 km/h) and 0.3 at 250 km/h (the plan's bench; a guess, 1.16 (4))."""
    rows = _height6(
        "\n".join(
            f"hchange({ch}, {{ v_kmh = {v_kmh}, c = {_AK_START_C[v_kmh]} }})"
            for ch in (27, -27, 100, -100)
        )
    )
    for change, row in zip((27, -27, 100, -100), rows, strict=True):
        assert row["handback"] == "nil", (change, row)
        assert 0.90 <= _f(row, "gain") <= 1.10, (change, row)
        assert _f(row, "lag") < 0.5, (change, row)
        assert _f(row, "past") <= 1.0, (change, row)
        assert _f(row, "back") <= 0.5, (change, row)
        assert _f(row, "wait_min") == 1.0, (change, row)
        assert _f(row, "c_rate") <= 0.4 + 1e-9, (change, row)
        if abs(change) == 100:
            assert _f(row, "t_in") <= 22.0, (change, row)


@pytest.mark.parametrize("loss", [0.3, 0.7])
@pytest.mark.parametrize("v_kmh", [150, 200, 250])
def test_ak_with_the_toys_loss_wrong_both_ways_at_most_2_m_past(
    v_kmh: int, loss: float
) -> None:
    """(ak): the lift row's table says 0.5 m/s^2 per m/s; with the toy losing 0.3 or 0.7, the
    same changes go at most 2 m past (bench, 1.16 (4): 0.05 to 1.23 m)."""
    rows = _height6(
        "\n".join(
            f"hchange({ch}, {{ v_kmh = {v_kmh}, c = {_AK_START_C[v_kmh]},"
            f" lift_per_vs = {loss} }})"
            for ch in (27, -27, 100, -100)
        )
    )
    for change, row in zip((27, -27, 100, -100), rows, strict=True):
        assert row["handback"] == "nil", (change, row)
        assert _f(row, "past") <= 2.0, (change, row)


# (al) A plan the collective cannot keep waits, and still arrives.

_AL_HELD = """
local function held_rate(loss)
    local held = 0.0
    T.run_case(L, S, P, { v_kmh = 200, c = 0.55, h_m = 500, lift_per_vs = loss }, function(st, p)
        st.alt_goal_m = p.h + 100
        return st
    end, 90.0, function(p) held = math.max(held, p.w) end)
    return held
end
"""


@pytest.mark.parametrize("loss", [0.5, 0.7])
def test_al_a_climb_the_collective_cannot_give_waits_and_still_arrives(
    loss: float,
) -> None:
    """(al), D6-2, U81: 100 m up at 200 km/h from a collective of 0.55, so the stop gives less
    than the plan's 8 m/s (bench 4.95 and 3.57 m/s): at most 1 m past; the height clock never
    under 0.3 (bench 0.60, 0.42); inside 2 m for good no more than 3 s after the same change
    with `routine_climb_rate_mps` set to the rate held (bench 2.4 s and 2.2 s)."""
    waited, drawn = _height6(
        _AL_HELD
        + f"""
hchange(100, {{ c = 0.55, lift_per_vs = {loss} }}, P, 90.0)
hchange(100, {{ c = 0.55, lift_per_vs = {loss} }},
    with_both({{ routine_climb_rate_mps = held_rate({loss}) }}), 90.0)
"""
    )
    assert waited["handback"] == drawn["handback"] == "nil"
    assert _f(waited, "past") <= 1.0, waited
    assert _f(waited, "wait_min") >= 0.3, waited
    assert _f(waited, "wait_min") < 0.9, waited  # it did wait: the stop bound the climb
    assert _f(waited, "t_in") <= _f(drawn, "t_in") + 3.0, (waited, drawn)


def test_al_a_plan_standing_5_m_in_front_runs_again_once_the_aircraft_closes() -> None:
    """(al), the fault of 1.16 (1): a height plan 5 m in front of a level aircraft, climbing at
    3 m/s, stands still; with the aircraft 0.5 m higher (the gap 4.5 m) it runs again at half its
    clock. (A clock on the climb rate never ran again: the plan's 3 m/s stays 3 m/s ahead of a
    level aircraft, whatever the gap.)"""
    out = _run(
        """
local function step(h)
    local st = take()
    st.alt_goal_m = 900.0
    st.ref_h = { x = 505.0, v = 3.0, a = 0.0 }
    st = L.update(st, 0.038, measured_at({ h_m = h, asl_m = h + 100.0, w_mps = 0.0 }), LIMITS, P)
    return st.dbg_wait_h, st.ref_h.x - 505.0
end
local w0, dx0 = step(500.0)
local w1, dx1 = step(500.5)
print(show(w0), show(dx0), show(w1), show(dx1))
"""
    )
    w0, dx0, w1, dx1 = _nums(out)
    assert w0 == 0.0 and dx0 == 0.0
    assert w1 == pytest.approx(0.5)
    assert dx1 > 0.0


# (am) The floor gone (D6-1).


@pytest.mark.parametrize(
    ("call", "sink_max"),
    [
        ("hchange(-100, {}, P, 60.0)", 8.5),
        ("hchange(-300, {}, P, 70.0)", 8.5),
        # "Down 100 m" given in a climb of 8 m/s (sortie 12's reversal).
        ("hchange(-100, { w_mps = 8.0 }, P, 60.0)", 8.5),
        # A take sinking 12 m/s, told to hold: the take's own sink, arrested.
        ("hchange(0.001, { w_mps = -12.0 }, P, 40.0)", 12.0 + 1e-6),
    ],
    ids=["down-100", "down-300", "down-from-a-climb", "take-sinking-12"],
)
def test_am_with_no_floor_a_descent_is_bounded_by_its_goal(
    call: str, sink_max: float
) -> None:
    """(am), D6-1: at 200 km/h on the toy (0.5 m/s^2 per m/s), the collective never under -0.85,
    never faster than 0.4 /s, the sink never over 8.5 m/s (bench: -0.70, 0.34 /s, 8.09 m/s; from
    a climb -0.66, 7.7 m/s); a take sinking 12 m/s holds without a hand-back. Each ends inside
    2 m of its goal."""
    (row,) = _height6(call)
    assert row["handback"] == "nil", row
    assert _f(row, "c_lo") >= -0.85, row
    assert _f(row, "c_rate") <= 0.4 + 1e-9, row
    assert -_f(row, "w_lo") <= sink_max, row
    assert _f(row, "t_in") < 50.0, row


def test_am_the_one_law_does_not_read_routine_collective_min() -> None:
    """(am): `routine_collective_min` set to -0.2 changes no write of the one law, step for step,
    over a 100 m descent at 200 km/h whose collective goes below -0.2 (so a floor read anywhere
    would have bound). The profile ships no `routine_collective_min`."""
    out = _run(
        """
local function fly(profile)
    local cmds, lo = {}, math.huge
    T.run_case(L, S, profile, { v_kmh = 200, c = 0.0, h_m = 500 }, function(st, p)
        st.alt_goal_m = p.h - 100
        return st
    end, 40.0, function(p, st, cmd) cmds[#cmds + 1] = cmd; lo = math.min(lo, cmd.c) end)
    return cmds, lo
end
local base, lo = fly(P)
local high = {}
for k, v in pairs(P) do high[k] = v end
high.routine_collective_min = -0.2
local other = fly(high)
local diff = 0.0
for i = 1, #base do
    for _, ax in ipairs({ "s", "l", "c", "d" }) do
        diff = math.max(diff, math.abs(base[i][ax] - other[i][ax]))
    end
end
print(#base, show(diff), show(lo), show(P.routine_collective_min))
"""
    )
    steps, diff, lowest, shipped = int(out[0]), _num(out[1]), _num(out[2]), _num(out[3])
    assert steps > 1000
    assert diff == 0.0
    assert lowest is not None and lowest < -0.2
    assert out[3] == "nil" and shipped is None


# (an) The height clock by itself (D6-2).


def test_an_the_height_clock_reads_the_height() -> None:
    """(an): with the plan climbing at 3 m/s, the clock is 1 with the plan 4 m in front of the
    aircraft, 0.5 at 4.5 m, 0 at 5 m, and 1 with the aircraft 3 m in front of the plan."""
    out = _run(
        """
for _, x in ipairs({ 504.0, 504.5, 505.0, 497.0 }) do
    local st = take()
    st.alt_goal_m = 900.0
    st.ref_h = { x = x, v = 3.0, a = 0.0 }
    st = L.update(st, 0.038, measured_at(), LIMITS, P)
    io.write(show(st.dbg_wait_h), " ", show(st.dbg_gap_h), " ")
end
"""
    )
    w4, g4, w45, g45, w5, g5, w_in_front, g_in_front = _nums(out)
    assert (w4, w45, w5, w_in_front) == pytest.approx((1.0, 0.5, 0.0, 1.0))
    assert (g4, g45, g5, g_in_front) == pytest.approx((4.0, 4.5, 5.0, -3.0))


@pytest.mark.parametrize(
    "bad",
    [
        "{ h_m = NAN }",
        "{ h_m = math.huge }",
        "{ h_m = -math.huge }",
        "{ h_valid = false }",
    ],
)
def test_an_a_missing_height_leaves_the_clock_whole_and_drops_the_height_term(
    bad: str,
) -> None:
    """(an): with the height missing, NaN or infinite the height clock is 1 (nothing to wait
    for) and the wanted upward acceleration has no height term: the height is never read as on
    the plan through a stand-in. The plan is 10 m in front."""
    out = _run(
        f"""
local st = take()
st.alt_goal_m = 900.0
st.ref_h = {{ x = 510.0, v = 3.0, a = 0.0 }}
st = L.update(st, 0.038, measured_at({bad}), LIMITS, P)
-- The plan's own acceleration (it moved this step) and the correction on the rate; no height.
print(show(st.dbg_wait_h), show(st.dbg_gap_h), show(st.dbg_a_u), show(st.ref_h.a + P.k_vs_error * st.ref_h.v))
"""
    )
    wait, gap, asked, rate_only = _num(out[0]), out[1], _num(out[2]), _num(out[3])
    assert wait == 1.0
    assert gap == "nil"
    assert asked == pytest.approx(rate_only)


def test_an_the_height_clock_is_the_same_in_either_frame() -> None:
    """(an): the same 4.5 m gap gives the same clock with the plan in its AGL frame, already in
    the barometric frame, and re-expressed from one frame to the other in the step (the ground
    100 m above sea level, `measured_at`)."""
    out = _run(
        """
local function one(frame, goal_ref, goal, x)
    local st = take()
    st.ref_h_frame, st.alt_goal_ref, st.alt_goal_m = frame, goal_ref, goal
    st.ref_h = { x = x, v = 3.0, a = 0.0 }
    st = L.update(st, 0.038, measured_at(), LIMITS, P)
    io.write(show(st.dbg_wait_h), " ", show(st.dbg_gap_h), " ")
end
one("agl", "agl", 900.0, 504.5)
one("baro", "baro", 1000.0, 604.5)
one("agl", "baro", 1000.0, 504.5)
one("baro", "agl", 900.0, 604.5)
"""
    )
    values = _nums(out)
    assert values[0::2] == pytest.approx([0.5] * 4)
    assert values[1::2] == pytest.approx([4.5] * 4)


@pytest.mark.parametrize(
    ("key", "value"),
    [("lead_height_m", 2.0), ("lead_height_m", 10.0), ("lift_per_vs_scale", 0.0)],
)
def test_an_ao_a_value_changed_in_a_hold_moves_no_control(
    key: str, value: float
) -> None:
    """(an), (ao): holding 500 m at 200 km/h on the toy, `lead_height_m` or `lift_per_vs_scale`
    changed after 10 s writes, step for step, what the unchanged hold writes."""
    out = _run(
        f"""
local function fly(change)
    local cmds = {{}}
    local profile = with_cfg({{}})
    T.run_case(L, S, profile, {{ v_kmh = 200, c = 0.0, h_m = 500 }}, function(st, p)
        st.alt_goal_m = p.h
        return st
    end, 20.0, function(p, st, cmd)
        cmds[#cmds + 1] = cmd
        if change and p.t >= 10.0 then profile.one_law.{key} = {value} end
    end)
    return cmds
end
local a, b = fly(false), fly(true)
local diff = 0.0
for i = 1, #a do
    for _, ax in ipairs({{ "s", "l", "c", "d" }}) do
        diff = math.max(diff, math.abs(a[i][ax] - b[i][ax]))
    end
end
print(#a, show(diff))
"""
    )
    assert int(out[0]) > 500
    # In a hold the wanted upward acceleration the look-ahead scales is the correction alone,
    # of order 1e-7 m/s^2 on the toy, so the scale changes the collective by at most 1e-8;
    # the lead changes nothing at all (the plan does not move, so there is no gap).
    diff = _num(out[1])
    assert diff is not None
    assert diff < 1e-6 if key == "lift_per_vs_scale" else diff == 0.0


# (ao) The lift row's look-ahead by itself (D6-3).


def test_ao_the_look_ahead_is_1_2_at_200_and_never_over_1_5() -> None:
    """(ao): the factor less 1 is 0.212 at 200 km/h (0.53 m/s^2 per m/s x 0.4 s; 0.2 with the
    table of amendment 6, 0.50 at every speed, until the main-loop addition of 2026-12-06), and
    never over
    0.5 at any setting in the in-flight ranges (scale 0 to 2, `lift_ahead_s` 0 to 0.8) and any
    speed the one law flies; 0 with the scale at 0; 0 with the speed missing, NaN or
    infinite."""
    out = _run(
        """
local top = 0.0
for _, scale in ipairs({ 0.0, 0.5, 1.0, 1.5, 2.0 }) do
    for _, ts in ipairs({ 0.0, 0.2, 0.4, 0.6, 0.8 }) do
        local cfg = with_cfg({ lift_per_vs_scale = scale, lift_ahead_s = ts }).one_law
        for v = 100, 300, 10 do top = math.max(top, L.lift_ahead(v, cfg)) end
    end
end
print(show(L.lift_ahead(200.0, CFG)), show(top),
    show(L.lift_ahead(200.0, with_cfg({ lift_per_vs_scale = 0.0 }).one_law)),
    show(L.lift_ahead(nil, CFG)), show(L.lift_ahead(NAN, CFG)),
    show(L.lift_ahead(math.huge, CFG)), show(L.lift_ahead(-math.huge, CFG)))
"""
    )
    at200, top, off, none, nan, inf, ninf = _nums(out)
    assert at200 == pytest.approx(0.212)
    assert top == pytest.approx(0.5)
    assert (off, none, nan, inf, ninf) == (0.0, 0.0, 0.0, 0.0, 0.0)


def test_ao_scale_0_writes_what_the_law_without_the_term_writes() -> None:
    """(ao): `lift_per_vs_scale` 0 writes, step for step over a 100 m climb at 200 km/h on the
    toy, what the law writes with no look-ahead at all; and the look-ahead does move the
    collective (so the equality is not for want of a term)."""
    out = _run(
        """
local function fly(profile, law)
    local cmds = {}
    T.run_case(law, S, profile, { v_kmh = 200, c = 0.0, h_m = 500 }, function(st, p)
        st.alt_goal_m = p.h + 100
        return st
    end, 40.0, function(p, st, cmd) cmds[#cmds + 1] = cmd end)
    return cmds
end
local L0 = dofile(LAW_PATH)
L0.lift_ahead = function() return 0.0 end
local off = fly(with_cfg({ lift_per_vs_scale = 0.0 }), L)
local none = fly(P, L0)
local on = fly(P, L)
local diff, moved = 0.0, 0.0
for i = 1, #off do
    for _, ax in ipairs({ "s", "l", "c", "d" }) do
        diff = math.max(diff, math.abs(off[i][ax] - none[i][ax]))
    end
    moved = math.max(moved, math.abs(on[i].c - off[i].c))
end
print(#off, show(diff), show(moved))
"""
    )
    steps, diff, moved = int(out[0]), _num(out[1]), _num(out[2])
    assert steps > 1000
    assert diff == 0.0
    assert moved is not None and moved > 0.01


def test_ao_the_look_ahead_adds_nothing_in_a_held_climb() -> None:
    """(ao): in a held climb (the plan and the aircraft both at 8 m/s, on the plan) the wanted
    upward acceleration is zero, and the law writes the same with the look-ahead on and off."""
    out = _run(
        """
local function one(profile, h)
    local m = measured_at({ w_mps = 8.0, h_m = h, asl_m = h + 100.0 })
    local st = take(measured_at({ w_mps = 8.0 }))
    st.alt_goal_m = 900.0
    st.ref_h = { x = 500.0, v = 8.0, a = 0.0 }
    return L.update(st, 0.038, m, LIMITS, profile)
end
-- The aircraft where the plan is after the step (the plan moves 8 m/s x one step first).
local h = one(P, 500.0).ref_h.x
local on, off = one(P, h), one(with_cfg({ lift_per_vs_scale = 0.0 }), h)
print(show(on.dbg_a_u), show(on.dbg_lift_ahead), show(on.cmd.c - off.cmd.c),
    show(on.cmd.s - off.cmd.s))
"""
    )
    asked, ahead, dc, ds = _nums(out)
    assert asked == 0.0
    assert ahead == pytest.approx(0.212)
    assert dc == 0.0 and ds == 0.0


def test_ao_with_the_look_ahead_at_zero_the_row_still_corrects() -> None:
    """(ao): the path a missing speed takes in the look-ahead (`lift_ahead` 0, never a stand-in
    speed) still leaves the lift row correcting: an aircraft losing 1 m/s^2 of upward
    acceleration with nothing asked has its collective raised. (A missing IAS holds every
    control for the step before the row is reached:
    `test_a_missing_signal_holds_the_controls_that_need_it`.)"""
    out = _run(
        """
local L0 = dofile(LAW_PATH)
L0.lift_ahead = function(_, cfg) return L.lift_ahead(NAN, cfg) end
local m = measured_at({}, { a_u_lift = -1.0 })
local st = L0.update(take(m), 0.038, m, LIMITS, P)
print(show(st.dbg_lift_ahead), show(st.cmd.c - COMMAND.collective))
"""
    )
    ahead, raised = _nums(out)
    assert ahead == 0.0
    assert raised > 0.0


def test_the_lift_lost_per_vertical_speed_is_a_bounded_line_in_speed() -> None:
    """Main-loop addition 2026-12-06 (plan Part 2, beside U86): the lift lost per m/s of
    vertical speed is -0.21 + 0.0037 x IAS (km/h), fitted to cards 2 to 4: 0.345 at 150, 0.53
    at 200, 0.715 at 250 km/h; never under 0.3 or over 1.0 at any finite speed (it meets them at
    about 138 and 327 km/h); 0 for a missing, NaN or infinite speed. `lift_per_vs_scale` stays
    on top: the look-ahead at 250 km/h is 0.715 x 0.4 s, and half that at scale 0.5."""
    out = _run(
        """
local lo, hi = math.huge, -math.huge
for v = -100, 600, 1 do
    local x = L.lift_per_vs(v, CFG)
    lo, hi = math.min(lo, x), math.max(hi, x)
end
print(show(L.lift_per_vs(150.0, CFG)), show(L.lift_per_vs(200.0, CFG)),
    show(L.lift_per_vs(250.0, CFG)), show(L.lift_per_vs(100.0, CFG)),
    show(L.lift_per_vs(400.0, CFG)), show(lo), show(hi),
    show(L.lift_per_vs(nil, CFG)), show(L.lift_per_vs(NAN, CFG)),
    show(L.lift_per_vs(math.huge, CFG)), show(L.lift_per_vs(-math.huge, CFG)),
    show(L.lift_ahead(250.0, CFG)),
    show(L.lift_ahead(250.0, with_cfg({ lift_per_vs_scale = 0.5 }).one_law)))
"""
    )
    v150, v200, v250, v100, v400, lo, hi, none, nan, inf, ninf, ahead, half = _nums(out)
    assert (v150, v200, v250) == pytest.approx((0.345, 0.53, 0.715))
    assert (v100, v400) == (0.3, 1.0)
    assert lo == 0.3 and hi == 1.0
    assert (none, nan, inf, ninf) == (0.0, 0.0, 0.0, 0.0)
    assert ahead == pytest.approx(0.715 * 0.4)
    assert half == pytest.approx(0.5 * 0.715 * 0.4)


# ---------------------------------------------------------------------------------------------
# Amendment 7 (plan 1.17): the sideslip at rest has no bound of its own, the wanted nose counts
# from the nose of the acceleration's own moment, and the speed correction reads the plan where
# the aircraft is expected to be
# ---------------------------------------------------------------------------------------------

_SPEED7 = """
-- One speed change on the toy at 500 m, flown for the change at 0.8 m/s^2 plus 25 s: the early
-- nod (the nose's first turning point in the first 12 s, and how far it comes back from it
-- before going on; `bench/speed_nod.lua`'s reading), how far past the goal and back, the last
-- time it was more than 1 km/h off, the largest expected lag taken off, any hand-back, and the
-- writes. The start collective is the bench's (0.0 at 150 and 200 km/h, 0.2 at 250).
function schange(v0, v1, profile, law)
    local ts, th, cmds = {}, {}, {}
    local dirn = v1 > v0 and 1 or -1
    local past, back, passed, t_out, trail = -math.huge, 0.0, false, 0.0, 0.0
    local c0 = ({ [150] = 0.0, [200] = 0.0, [250] = 0.2 })[v0]
    local r = T.run_case(law or L, S, profile or P, { v_kmh = v0, c = c0, h_m = 500 }, function(st)
        st.speed_goal_mps = v1 / 3.6
        return st
    end, math.abs(v1 - v0) / 3.6 / 0.8 + 25.0, function(p, st, cmd)
        ts[#ts + 1], th[#th + 1], cmds[#cmds + 1] = p.t, p.theta, cmd
        local e = (p.V * 3.6 - v1) * dirn
        past = math.max(past, e)
        passed = passed or e > 0
        if passed then back = math.max(back, -e) end
        if math.abs(e) > 1.0 then t_out = p.t end
        trail = math.max(trail, math.abs(st.dbg_spd_trail))
    end)
    local nod, i_lo = 0.0, nil
    for i = 2, #th - 1 do
        if ts[i] > 12.0 then break end
        if not i_lo then
            if (th[i + 1] - th[i]) * dirn > 0.0 and math.abs(th[i] - th[1]) > 0.5 then i_lo = i end
        else
            nod = math.max(nod, (th[i] - th[i_lo]) * dirn)
        end
    end
    return { nod = nod, past = past, back = back, t_in = t_out, trail = trail,
        handback = r.handback, cmds = cmds }
end
function show_change(c)
    io.write("nod=", show(c.nod), " past=", show(c.past), " back=", show(c.back), " t_in=",
        show(c.t_in), " trail=", show(c.trail), " handback=", tostring(c.handback), "\\n")
end
OFF7 = with_cfg({ accel_age_s = 0.0, speed_trail_s = 0.0 })
"""


def _speed7(calls: str) -> list[dict[str, str]]:
    """Runs `_SPEED7` and then `calls`; one dict per `show_change(...)` called."""
    out = _run(_SPEED7 + calls)
    rows: list[dict[str, str]] = []
    for token in out:
        key, value = token.split("=", 1)
        if key == "nod":
            rows.append({})
        rows[-1][key] = value
    return rows


# (ar) The early nod (D7-2 and D7-3 together), with its counterfactual in the same test.

_AR_CHANGES = [(150, 250), (200, 250), (150, 200)]


@pytest.mark.parametrize(("v0", "v1"), _AR_CHANGES)
def test_ar_a_speed_up_nods_the_nose_at_most_0_5_deg(v0: int, v1: int) -> None:
    """(ar): on 150 -> 250, 200 -> 250 and 150 -> 200 km/h the nose comes back by at most 0.5 deg
    after its first turning point, the speed goes at most 1 km/h past, and it is inside 1 km/h
    no later than the law as built (`accel_age_s` and `speed_trail_s` 0). The counterfactual:
    with both at 0 the nod is over 1.2 deg (card 4 flew 2.15 deg; the toy as built 1.44, 1.36,
    1.44). Bench, built: 0.17, 0.11, 0.17 deg."""
    on, off = _speed7(
        f"show_change(schange({v0}, {v1}))\nshow_change(schange({v0}, {v1}, OFF7))\n"
    )
    assert on["handback"] == off["handback"] == "nil"
    assert _f(off, "nod") > 1.2, off
    assert _f(on, "nod") <= 0.5, on
    assert _f(on, "past") <= 1.0, on
    assert _f(on, "t_in") <= _f(off, "t_in"), (on, off)


# (as) Each new value by itself.


def test_as_both_values_at_0_write_what_the_law_without_them_writes() -> None:
    """(as): with `accel_age_s` 0 and `speed_trail_s` 0, the law writes, step for step over a
    150 -> 250 km/h speed-up on the toy, what the law writes with both terms taken out (the nose
    of this step, no trail); and with the shipped values it writes something else, so the
    equality is not for want of a term."""
    out = _run(
        _SPEED7
        + """
local L0 = dofile(LAW_PATH)
L0.nose_then = function(theta) return theta end
L0.speed_trail = function() return 0.0 end
local off = schange(150, 250, OFF7).cmds
local none = schange(150, 250, P, L0).cmds
local on = schange(150, 250).cmds
local diff, moved = 0.0, 0.0
for i = 1, #off do
    for _, ax in ipairs({ "s", "l", "c", "d" }) do
        diff = math.max(diff, math.abs(off[i][ax] - none[i][ax]))
        moved = math.max(moved, math.abs(on[i][ax] - off[i][ax]))
    end
end
print(#off, #none, show(diff), show(moved))
"""
    )
    steps, steps0 = int(out[0]), int(out[1])
    diff, moved = _num(out[2]), _num(out[3])
    assert steps == steps0 and steps > 1000
    assert diff == 0.0
    assert moved is not None and moved > 0.01


def test_as_in_a_hold_the_expected_lag_is_zero() -> None:
    """(as): in a held speed (200 km/h, no change asked) the expected lag taken off the speed
    correction, `ol_spd_trail`, is zero at every step; during a speed-up it is not (up to 1 s x
    0.8 m/s^2)."""
    out = _run(
        _SPEED7
        + """
local most = 0.0
T.run_case(L, S, P, { v_kmh = 200, c = 0.0, h_m = 500 }, nil, 30.0, function(p, st)
    most = math.max(most, math.abs(st.dbg_spd_trail))
end)
print(show(most), show(schange(150, 250).trail))
"""
    )
    held, changing = _nums(out)
    assert held == 0.0
    assert 0.5 < changing <= 1.0 * 0.8 + 1e-9


def test_as_the_pitch_rate_shift_is_bounded_and_missing_moves_nothing() -> None:
    """(as): a pitch rate of +-30 deg/s moves the wanted nose by no more than 0.9 deg (6 deg/s x
    0.15 s); 2 deg/s moves it by 0.3 deg; a missing (nil), NaN or infinite pitch rate moves it by
    nothing, as does an age of 0."""
    out = _run(
        """
local function nose(q, cfg)
    local inp = { theta = -5.0, phi_bar = 0.0, a_f = 0.2, a_r = 0.0, q = q }
    local th = L.direction(0.5, 0.0, inp, 1.0, 30.0, cfg or CFG)
    return th
end
local base = nose(nil)
print(show(nose(30.0) - base), show(nose(-30.0) - base), show(nose(2.0) - base),
    show(nose(NAN) - base), show(nose(math.huge) - base), show(nose(-math.huge) - base),
    show(nose(30.0, with_cfg({ accel_age_s = 0.0 }).one_law) - base),
    show(L.nose_then(-5.0, 30.0, CFG)))
"""
    )
    up, down, small, nan, inf, ninf, age0, then = _nums(out)
    assert up == pytest.approx(-0.9)
    assert down == pytest.approx(0.9)
    assert small == pytest.approx(-0.3)
    assert (nan, inf, ninf, age0) == (0.0, 0.0, 0.0, 0.0)
    assert then == pytest.approx(-5.9)


_REST7 = """
-- A heading change of `turn` deg at 150 km/h on the pedal-moved nose (`T.YAW_FIT[150]`, its
-- rest set to `rest` deg; `bench/rest_sideslip.lua`), flown 70 s; `start_rest` (deg) overrides
-- the sideslip at rest the take gave, as a speed change leaves it. Prints where the nose ends
-- against the goal, the last time it was more than 1 deg off, the sideslip at rest learnt, and
-- the largest sideslip at rest over the run.
function rest7(rest, turn, start_rest)
    local y = {}
    for k, v in pairs(T.YAW_FIT[150]) do y[k] = v end
    y.rest = rest
    local wrap = function(a) return (a + 180.0) % 360.0 - 180.0 end
    local goal, last, t_out, learnt, most = nil, 0.0, 0.0, 0.0, 0.0
    local r = T.run_case(L, S, P, { v_kmh = 150, c = 0.0, h_m = 500.0, yaw = y }, function(st, p)
        goal = (p.yaw.psi + turn) % 360.0
        st.heading_goal_deg = goal
        if start_rest ~= nil then
            st.beta_trim = start_rest - st.beta_fn
            st.beta_rest = start_rest
        end
        most = math.abs(st.beta_rest)
        return st
    end, 70.0, function(p, st)
        last = wrap(p.yaw.psi - goal)
        learnt = st.beta_rest
        most = math.max(most, math.abs(st.beta_rest))
        if math.abs(last) > 1.0 then t_out = p.t end
    end)
    io.write("last=", show(last), " t_in=", show(t_out), " learnt=", show(learnt), " most=",
        show(most), " handback=", tostring(r.handback), "\\n")
end
"""


def _rest7(calls: str) -> list[dict[str, str]]:
    """Runs `_REST7` and then `calls`; one dict per `rest7(...)` called."""
    out = _run(_REST7 + calls)
    rows: list[dict[str, str]] = []
    for token in out:
        key, value = token.split("=", 1)
        if key == "last":
            rows.append({})
        rows[-1][key] = value
    return rows


# (ap) The nose at 150 km/h, where the aircraft rests at 7.3 deg of sideslip (D7-1).
#
# With the pedals on the sideslip (D10-5) the trim learns from the ball's offset in degrees (1.20
# (8), D10-8); without it (the law of amendment 10) these five cases fail: learnt 7.513, 1.913,
# 0.213 deg and, from a wrong start, 3.254 and 0.326 deg. That is their mutation check.


def test_ap_a_turn_at_150_ends_with_the_nose_on_the_goal() -> None:
    """(ap): on the toy resting at 7.3 deg of sideslip, a 30 deg turn each way ends with the
    nose within 0.5 deg of the goal and the learnt sideslip at rest within 0.2 deg of 7.3 (with
    the old +-3 deg bound the nose stood 4.30 deg short, card 4 flew 4.1 to 4.4). Bench:
    0.00 deg, learnt 7.300."""
    for turn in (30.0, -30.0):
        (row,) = _rest7(f"rest7(7.3, {turn})\n")
        assert row["handback"] == "nil", (turn, row)
        assert abs(_f(row, "last")) <= 0.5, (turn, row)
        assert abs(_f(row, "learnt") - 7.3) <= 0.2, (turn, row)


@pytest.mark.parametrize("rest", [1.7, 0.0])
def test_ap_at_the_rests_of_200_and_250_nothing_changes(rest: float) -> None:
    """(ap): at rests of 1.7 deg (200 km/h) and 0.0 deg (250 km/h) the result is what it was:
    the sideslip at rest never leaves +-3 deg over the whole run, so the bound D7-1 removed
    never bound and the law wrote what it wrote with it; and the nose ends within 0.5 deg of
    the goal. Bench: learnt 1.700 and 0.000."""
    for turn in (30.0, -30.0):
        (row,) = _rest7(f"rest7({rest}, {turn})\n")
        assert row["handback"] == "nil", (turn, row)
        assert _f(row, "most") <= 3.0, (turn, row)
        assert abs(_f(row, "last")) <= 0.5, (turn, row)
        assert abs(_f(row, "learnt") - rest) <= 0.2, (turn, row)


# (aq) A sideslip at rest that starts wrong (D7-1; U86: the creep is accepted, no table).


@pytest.mark.parametrize("start", [3.0, 0.0])
def test_aq_a_wrong_sideslip_at_rest_is_learnt_within_30_s(start: float) -> None:
    """(aq): with no turn, a sideslip at rest that starts 4.3 deg (from 3.0) and 7.3 deg (from
    0.0) wrong, as a speed change leaves it, has the nose inside 1 deg of the goal for good
    within 30 s. Bench: the nose inside 1 deg from 0 s and 3.4 s (the law of 1.19: 16.9 s and
    24.6 s), learnt 7.300; flown, 4.6 deg learnt in about 17 s."""
    (row,) = _rest7(f"rest7(7.3, 0.0, {start})\n")
    assert row["handback"] == "nil", row
    assert _f(row, "t_in") <= 30.0, row
    assert abs(_f(row, "learnt") - 7.3) <= 0.2, row


@pytest.mark.parametrize(
    ("over", "profile"),
    [
        ("{ psi_dot_deg_s = 0.5 }", "P"),
        ("{ psi_dot_deg_s = -0.5 }", "P"),
        ("{ ball = P.ball_centre + 0.02 }", _OFF10),
        ("{ ball = P.ball_centre - 0.02 }", _OFF10),
    ],
)
def test_aq_the_sideslip_at_rest_never_moves_while_the_gate_is_shut(
    over: str, profile: str
) -> None:
    """(aq): with the nose turning faster than 0.3 deg/s or the ball off its centre, a sideslip
    at rest 7 deg away from the sideslip (2 against 9 deg, beyond the old 3 deg bound) does not
    move in 20 s; with the gate open it does. Since amendment 8 the case sets the trim (the
    sideslip at rest is the function plus the trim) and reads how far the sum moved. The ball is
    live (1.20 (8d)); the ball off its centre shuts the gate of 1.19, so those two run with
    `slip_pedals` 0. Open with it on: 9 s at the 0.5 deg/s bound, then 11 s of the 5 s filter,
    8.7 deg."""
    out = _run(
        f"""
local prof = {profile}
local function run(extra)
    local m = measured_at({{ sideslip_deg = 9.0, sideslip_valid = true }})
    for k, v in pairs(extra) do m[k] = v end
    local st = take(m, prof)
    st.beta_trim = 2.0 - st.beta_fn
    local rest0 = st.beta_fn + st.beta_trim
    for i = 1, 526 do st = L.update(st, 0.038, live_ball(m, i), LIMITS, prof) end
    return st.beta_rest - rest0, st.beta_rest
end
local shut = run({over})
local _, open_ = run({{}})
print(show(shut), show(open_))
"""
    )
    shut, open_ = _nums(out)
    assert shut == 0.0
    assert open_ > 8.0


# ---------------------------------------------------------------------------------------------
# Amendment 8 (plan 1.18): the sideslip at rest is a function of speed plus a learnt trim
# ---------------------------------------------------------------------------------------------

_REST8 = """
-- The toy's own sideslip at rest (`yaw.rest_of`): the fit of 1.18 (2) times `scale` plus `shift`
-- deg. The aircraft's, so written out here rather than read from the law's profile.
function truth(scale, shift)
    return function(v_kmh)
        local v = math.max(v_kmh, 100.0)
        return scale * (256000.0 / (v * v) - 4.3) + shift
    end
end
OFF8 = with_cfg({ beta_rest_a = 0.0, beta_rest_b = 0.0 })
-- The law of 1.17 whole: no function and the pedals on the ball (amendment 10's `slip_pedals` 0),
-- for the counterfactuals that name it.
LAW17 = with_cfg({ beta_rest_a = 0.0, beta_rest_b = 0.0, slip_pedals = 0 })
-- One case on the pedal-moved nose (`T.YAW_FIT[v0]`) whose sideslip at rest follows its speed
-- (`bench/rest_sideslip_speed.lua`). `o`: v0, v1 (km/h; nil holds the speed), turn (deg; nil
-- holds the heading), scale, shift (the truth), beta0 (the sideslip at the take, deg), profile,
-- dur (s), bank (deg at the start), measure (the take of 1.17: the sideslip at rest set to the
-- sideslip, the reference to the nose). The goal is the nose's heading at the take plus `turn`.
-- Prints, while the heading plan is at rest on the goal and the bank under 5 deg, the nose's
-- largest distance from the goal (`worst`) and the last time it is more than 1 deg off
-- (`t_out`); the last time at any step (`t_all`); the nose's most past the goal after the plan
-- stops; when the plan stopped and when the speed first came within 1 km/h of its goal; the
-- largest bank and the bank's lowest and highest; the trim and the function at the end, and the
-- sum's largest distance from `beta_rest` over the run; at the take, the trim, the offset and the
-- heading reference less the nose; the largest control change on the first step.
function rest8(o)
    local y = {}
    for k, v in pairs(T.YAW_FIT[o.v0]) do y[k] = v end
    y.rest_of = truth(o.scale or 1.0, o.shift or 0.0)
    y.beta0 = o.beta0
    local wrap = function(a) return (a + 180.0) % 360.0 - 180.0 end
    local c0 = ({ [150] = 0.0, [200] = 0.0, [250] = 0.2 })[o.v0]
    local turn = o.turn or 0.0
    local goal, worst, t_out, past, t_plan, t_arr, bank = nil, 0.0, 0.0, 0.0, nil, nil, 0.0
    local t_all, phi_lo, phi_hi = 0.0, math.huge, -math.huge
    local sum_off, take, take_ref, ck0, step1 = 0.0, nil, nil, nil, nil
    local v1 = o.v1 or o.v0
    local r = T.run_case(L, S, o.profile or P,
        { v_kmh = o.v0, c = c0, h_m = 500.0, yaw = y, bank_deg = o.bank }, function(st, p)
        goal = (p.yaw.psi + turn) % 360.0
        if turn ~= 0.0 then st.heading_goal_deg = goal end
        st.speed_goal_mps = v1 / 3.6
        if o.measure then
            local beta = st.beta_off + st.beta_rest
            st.beta_trim, st.beta_rest, st.beta_off = beta - st.beta_fn, beta, 0.0
            st.ref_hdg.x = p.yaw.psi
            -- A take that measures has no sideslip off rest, so the sideslip
            -- pedal's position (1.20 D10-5) at the take is 0 too.
            if st.slip_p ~= nil then st.slip_p = 0.0 end
        end
        take = { beta_trim = st.beta_trim, beta_off = st.beta_off, bank_hold = st.bank_hold_deg }
        take_ref = wrap(st.ref_hdg.x - p.yaw.psi)
        ck0 = { s = p.ck.s, l = p.ck.l, c = p.ck.c, d = p.ck.d }
        return st
    end, o.dur, function(p, st, cmd)
        if step1 == nil then
            step1 = 0.0
            for _, ax in ipairs({ "s", "l", "c", "d" }) do
                step1 = math.max(step1, math.abs(cmd[ax] - ck0[ax]))
            end
        end
        bank = math.max(bank, math.abs(p.phi))
        phi_lo, phi_hi = math.min(phi_lo, p.phi), math.max(phi_hi, p.phi)
        if t_arr == nil and math.abs(p.V * 3.6 - v1) <= 1.0 then t_arr = p.t end
        local at_rest = math.abs(st.ref_hdg.v) < 0.3 and math.abs(wrap(st.ref_hdg.x - goal)) < 0.5
        if at_rest and t_plan == nil then t_plan = p.t end
        local e = wrap(p.yaw.psi - goal)
        if math.abs(e) > 1.0 then t_all = p.t end
        if t_plan ~= nil and turn ~= 0.0 then
            past = math.max(past, (turn > 0.0 and 1.0 or -1.0) * e)
        end
        if at_rest and math.abs(p.phi) < 5.0 then
            worst = math.max(worst, math.abs(e))
            if math.abs(e) > 1.0 then t_out = p.t end
        end
        sum_off = math.max(sum_off, math.abs(st.beta_rest - (st.beta_fn + st.beta_trim)))
    end)
    io.write("worst=", show(worst), " t_out=", show(t_out), " t_all=", show(t_all), " past=",
        show(past), " t_plan=", show(t_plan), " t_arr=", show(t_arr), " bank=", show(bank),
        " phi_lo=", show(phi_lo), " phi_hi=", show(phi_hi), " trim=", show(r.state.beta_trim),
        " fn=", show(r.state.beta_fn), " sum_off=", show(sum_off),
        " take_trim=", show(take.beta_trim), " take_off=", show(take.beta_off),
        " take_ref=", show(take_ref), " hold=", show(take.bank_hold), " step1=", show(step1),
        " handback=", tostring(r.handback), "\\n")
end
"""


def _rest8(calls: str) -> list[dict[str, str]]:
    """Runs `_REST8` and then `calls`; one dict per `rest8(...)` called."""
    out = _run(_REST8 + calls)
    rows: list[dict[str, str]] = []
    for token in out:
        key, value = token.split("=", 1)
        if key == "worst":
            rows.append({})
        rows[-1][key] = value
    return rows


def _change_s(v0: int, v1: int) -> float:
    """The bench's run length for a speed change: the change at 0.8 m/s^2 plus 45 s."""
    return abs(v1 - v0) / 3.6 / 0.8 + 45.0


# (au) Speed changes and a turn with a speed-up on a toy whose sideslip at rest follows its speed.

_AU_CHANGES = [(150, 250), (250, 150), (200, 250), (150, 200), (250, 200)]


@pytest.mark.parametrize(("v0", "v1"), _AU_CHANGES)
def test_au_a_speed_change_keeps_the_nose_on_the_heading(v0: int, v1: int) -> None:
    """(au): with the heading held, on the toy resting where the function says, the nose is never
    more than 2 deg off the heading and is inside 1 deg from 10 s after the speed arrives. The
    counterfactual, `beta_rest_a` and `beta_rest_b` at 0 (the law of 1.17, so with the pedals on
    the ball, `slip_pedals` 0, since amendment 10): more than 3 deg off after 150 -> 250 km/h.
    Bench: 0.51 to 1.13 deg; 3.62 deg without."""
    on, off = _rest8(
        f"rest8({{ v0 = {v0}, v1 = {v1}, dur = {_change_s(v0, v1)} }})\n"
        f"rest8({{ v0 = {v0}, v1 = {v1}, dur = {_change_s(v0, v1)}, profile = LAW17 }})\n"
    )
    assert on["handback"] == off["handback"] == "nil"
    assert _f(on, "worst") <= 2.0, on
    assert _f(on, "t_out") <= _f(on, "t_arr") + 10.0, on
    if (v0, v1) == (150, 250):
        assert _f(off, "worst") > 3.0, off


@pytest.mark.parametrize("turn", [90.0, -90.0])
def test_au_a_turn_ending_in_a_speed_up_ends_on_the_goal(turn: float) -> None:
    """(au), card 6 rows 1 and 4 in kind: a 90 deg turn each way together with 150 -> 250 km/h
    ends with the nose at most 2 deg past (and at most 2 deg off either side once the plan is at
    rest and the wings level) and inside 1 deg from 10 s after the heading plan stops. The
    counterfactual, `beta_rest_a` and `beta_rest_b` at 0 (and `slip_pedals` 0, the law of 1.17
    whole, since amendment 10): more than 5 deg off. The old value
    (about 7 deg, learnt at 150 km/h) puts the nose right of the goal whichever way the turn went,
    so it is 6.51 deg past after the right turn and 7.09 deg short after the left. Bench: 0.78 and
    1.64 deg."""
    on, off = _rest8(
        f"rest8({{ v0 = 150, v1 = 250, turn = {turn}, dur = 90.0 }})\n"
        f"rest8({{ v0 = 150, v1 = 250, turn = {turn}, dur = 90.0, profile = LAW17 }})\n"
    )
    assert on["handback"] == off["handback"] == "nil"
    assert _f(on, "past") <= 2.0, on
    assert _f(on, "worst") <= 2.0, on
    assert _f(on, "t_out") <= _f(on, "t_plan") + 10.0, on
    assert _f(off, "worst") > 5.0, off


# (at) The function by itself.


def test_at_the_function_of_speed_and_its_bounds() -> None:
    """(at): 7.08, 2.10 and -0.20 deg at 150, 200 and 250 km/h; the 150 km/h value at any speed
    under 150 and the 320 km/h value, -1.80 deg, at any over 320; inside -1.80 to +7.08 deg for a
    speed of 0, negative or 1e9 km/h; no value (nil) for a missing, NaN or infinite speed."""
    out = _run(
        """
local f = function(v) return L.beta_rest_fn(v, CFG) end
print(show(f(150)), show(f(200)), show(f(250)), show(f(100)), show(f(0)), show(f(-50)),
    show(f(320)), show(f(400)), show(f(1e9)))
print(show(f(nil)), show(f(NAN)), show(f(math.huge)), show(f(-math.huge)))
"""
    )
    at150, at200, at250, at100, at0, neg, at320, at400, huge = _nums(out[:9])
    assert at150 == pytest.approx(7.08, abs=0.005)
    assert at200 == pytest.approx(2.10, abs=0.005)
    assert at250 == pytest.approx(-0.20, abs=0.005)
    assert at100 == at0 == neg == at150
    assert at320 == pytest.approx(-1.80, abs=0.005)
    assert at400 == huge == at320
    assert out[9:] == ["nil", "nil", "nil", "nil"]


@pytest.mark.parametrize(
    "bad",
    [
        "ias_valid = false",
        "ias_mps = NAN",
        "ias_mps = math.huge",
        "ias_mps = -math.huge",
    ],
)
def test_at_a_missing_speed_holds_the_function_and_the_trim(bad: str) -> None:
    """(at): with the speed missing or non-finite for 2 s the function holds its last value and
    the trim does not move (the gate is open and the sideslip 6 deg off where the aircraft is
    taken to rest; the ball live, 1.20 (8d)); when the speed comes back the sum does not step (it
    moves by one ordinary learning step and no more: 6 deg x 0.038 s / 5 s, held to the trim's
    0.5 deg/s, so 0.5 x 0.038 deg)."""
    out = _run(
        f"""
local m = measured_at({{ sideslip_deg = 2.0, sideslip_valid = true }})
local st = take(m)
local fn0, trim0 = st.beta_fn, st.beta_trim
local bad = measured_at({{ sideslip_deg = 8.0, sideslip_valid = true, {bad} }})
for i = 1, 53 do st = L.update(st, 0.038, live_ball(bad, i), LIMITS, P) end
local fn1, trim1, rest1 = st.beta_fn, st.beta_trim, st.beta_rest
local good = measured_at({{ sideslip_deg = 8.0, sideslip_valid = true }})
-- `update` stops before the ball is read while the speed is missing, so the last reading seen is
-- the take's: an odd step's ball differs from it.
st = L.update(st, 0.038, live_ball(good, 1), LIMITS, P)
print(show(fn1 - fn0), show(trim1 - trim0), show(st.beta_rest - rest1))
"""
    )
    fn_moved, trim_moved, back = _nums(out)
    assert fn_moved == 0.0
    assert trim_moved == 0.0
    assert back == pytest.approx(min(6.0 * 0.038 / 5.0, 0.5 * 0.038), abs=1e-9)


def test_at_a_take_without_a_speed_measures_and_the_first_speed_steps_nothing() -> None:
    """(at), Co-moving Fields: a take with no good speed has the function at 0 and the trim the
    whole measured sideslip (the take measures); on the first good speed the trim is lowered by
    the function's value in the same step, so the sideslip at rest does not step."""
    out = _run(
        """
local m = measured_at({ sideslip_deg = 6.0, sideslip_valid = true, ias_valid = false })
local st = take(m)
print(show(st.beta_fn), show(st.beta_trim), show(st.beta_rest), show(st.beta_off))
st = L.update(st, 0.038, measured_at({ sideslip_deg = 6.0, sideslip_valid = true }), LIMITS, P)
print(show(st.beta_fn), show(st.beta_rest))
"""
    )
    fn0, trim0, rest0, off0, fn1, rest1 = _nums(out)
    assert (fn0, trim0, rest0, off0) == (0.0, 6.0, 6.0, 0.0)
    assert fn1 == pytest.approx(2.10, abs=0.005)
    assert rest1 == pytest.approx(6.0, abs=1e-12)


# (av) The trim, on an aircraft the function is wrong for.

_AV_TRUTHS = [(1.3, 0.0), (0.7, 0.0), (1.0, 1.5), (1.0, -1.5)]


@pytest.mark.parametrize(("scale", "shift"), _AV_TRUTHS)
def test_av_the_trim_takes_what_the_function_leaves(scale: float, shift: float) -> None:
    """(av): on a toy resting at 1.3 x and 0.7 x the function and at the function +-1.5 deg, a
    hold at 150 and at 250 km/h ends with the nose within 0.5 deg of the heading and the trim at
    the difference; after 250 -> 150 and 150 -> 250 km/h the nose is at most 3 deg off and inside
    1 deg from 15 s after arrival; `beta_rest` is the function plus the trim on every step.
    Bench: 2.34 deg at worst (1.3 x, 250 -> 150 km/h), inside 1 deg 8.6 s after arrival."""
    truth = f"scale = {scale}, shift = {shift}"
    rows = _rest8(
        f"rest8({{ v0 = 150, {truth}, dur = 60 }})\n"
        f"rest8({{ v0 = 250, {truth}, dur = 60 }})\n"
        f"rest8({{ v0 = 250, v1 = 150, {truth}, dur = 80 }})\n"
        f"rest8({{ v0 = 150, v1 = 250, {truth}, dur = 80 }})\n"
    )
    for row, v in zip(rows[:2], (150.0, 250.0), strict=True):
        fit = 256000.0 / (v * v) - 4.3
        assert row["handback"] == "nil", row
        assert _f(row, "worst") <= 0.5, row
        assert _f(row, "trim") == pytest.approx((scale - 1.0) * fit + shift, abs=0.1), (
            row
        )
    for row in rows:
        assert _f(row, "sum_off") == 0.0, row
    for row in rows[2:]:
        assert row["handback"] == "nil", row
        assert _f(row, "worst") <= 3.0, row
        assert _f(row, "t_out") <= _f(row, "t_arr") + 15.0, row


@pytest.mark.parametrize(
    ("over", "profile", "open_step"),
    [
        ("m.psi_dot_deg_s = 0.5", "P", 0.5 * 0.038),
        ("m.ball = P.ball_centre + 0.02", _OFF10, 7.0 * 0.038 / 5.0),
        ("m.bank_deg = 6.0; m.phi_bar = 6.0", "P", 0.5 * 0.038),
        ("st.ref_hdg = { x = st.ref_hdg.x, v = 1.0, a = 0.0 }", "P", 0.5 * 0.038),
    ],
)
def test_av_the_trim_does_not_move_while_the_gate_is_shut(
    over: str, profile: str, open_step: float
) -> None:
    """(av): one step with the nose turning faster than 0.3 deg/s, the ball off its centre, the
    bank 5 deg or more, or the heading plan moving leaves the trim where it was (a sideslip 7 deg
    from where the aircraft is taken to rest); the open gate moves it. The ball is live (1.20
    (8d)), so the open step is held to 0.5 deg/s (7 x 0.038 / 5 deg is more); the ball off its
    centre shuts the gate of 1.19, so that case runs with `slip_pedals` 0, unbounded."""
    out = _run(
        f"""
local prof = {profile}
local function run(shut)
    local m = live_ball(measured_at({{ sideslip_deg = 9.0, sideslip_valid = true }}), 0)
    local st = take(m, prof)
    st.beta_trim = 2.0 - st.beta_fn
    local trim0 = st.beta_trim
    if shut then {over} end
    st = L.update(st, 0.038, live_ball(m, 1), LIMITS, prof)
    return st.beta_trim - trim0
end
print(show(run(true)), show(run(false)))
"""
    )
    shut, open_ = _nums(out)
    assert shut == 0.0
    assert open_ == pytest.approx(open_step)


def test_av_both_values_at_0_write_what_the_law_with_no_function_writes() -> None:
    """(av), 1.18 (6): with `beta_rest_a` and `beta_rest_b` at 0 and a take at rest, the law
    writes, step for step over 150 -> 250 km/h on the toy whose sideslip at rest follows its
    speed, what the law with the function taken out writes (the trim is then the whole value, as
    the one learnt number was); with the shipped values it writes something else."""
    out = _run(
        _REST8
        + """
local L0 = dofile(LAW_PATH)
L0.beta_rest_fn = function() return 0.0 end
local function cmds(law, profile)
    local y = {}
    for k, v in pairs(T.YAW_FIT[150]) do y[k] = v end
    y.rest_of = truth(1.0, 0.0)
    local out = {}
    T.run_case(law, S, profile, { v_kmh = 150, c = 0.0, h_m = 500.0, yaw = y }, function(st)
        st.speed_goal_mps = 250 / 3.6
        return st
    end, 60.0, function(p, st, cmd) out[#out + 1] = cmd end)
    return out
end
local off, none, on = cmds(L, OFF8), cmds(L0, P), cmds(L, P)
local diff, moved = 0.0, 0.0
for i = 1, #off do
    for _, ax in ipairs({ "s", "l", "c", "d" }) do
        diff = math.max(diff, math.abs(off[i][ax] - none[i][ax]))
        moved = math.max(moved, math.abs(on[i][ax] - off[i][ax]))
    end
end
print(#off, #none, show(diff), show(moved))
"""
    )
    steps, steps0 = int(out[0]), int(out[1])
    diff, moved = _num(out[2]), _num(out[3])
    assert steps == steps0 and steps > 1000
    assert diff == 0.0
    assert moved is not None and moved > 0.01


# (aw) The take (D8-3, U87: "U87 - A").


def test_aw_a_take_at_rest_measures() -> None:
    """(aw): with the ball centred and the nose still the take measures, trim = sideslip less the
    function, and the heading reference is the nose's heading; on a toy resting 1.5 deg off the
    function the nose stays on the take's heading (bench 0.00 deg)."""
    out = _run(
        """
local st = take(measured_at({ sideslip_deg = 5.0, sideslip_valid = true }))
print(show(st.beta_trim + st.beta_fn), show(st.beta_off), show(st.ref_hdg.x - 10.0))
"""
    )
    assert _nums(out) == pytest.approx([5.0, 0.0, 0.0], abs=1e-12)
    (row,) = _rest8("rest8({ v0 = 150, shift = 1.5, dur = 60 })\n")
    assert row["handback"] == "nil", row
    assert _f(row, "take_trim") == pytest.approx(1.5, abs=1e-9), row
    assert _f(row, "take_off") == 0.0, row
    assert _f(row, "worst") <= 0.1, row


def test_aw_a_take_with_the_ball_out_writes_the_captured_command_exactly() -> None:
    """(aw): a take with the ball out (-5 deg of sideslip at 150 km/h, the ball 0.02 off its
    centre) starts the trim at 0 and the heading reference at the steered heading, the goal at
    the nose's heading; `outputs` on the take state gives the captured command back bit for
    bit."""
    out = _run(
        """
local m = measured_at({ sideslip_deg = -5.0, sideslip_valid = true, ball = P.ball_centre + 0.02,
    ias_mps = 150 / 3.6, v_t_mps = 150 / 3.6 })
local st = take(m)
local o = L.outputs(st, m, P)
print(string.format("%.17g %.17g %.17g %.17g", o.pitch, o.roll, o.collective, o.pedals))
print(show(st.beta_trim), show((st.ref_hdg.x - (10.0 + st.beta_off) + 180.0) % 360.0 - 180.0),
    show(st.beta_off + st.beta_fn), show(st.heading_goal_deg))
"""
    )
    assert _nums(out[:4]) == [0.05, -0.02, 0.40, 0.10]
    trim, ref_less_steered, beta, goal = _nums(out[4:])
    assert trim == 0.0
    assert ref_less_steered == pytest.approx(0.0, abs=1e-9)
    assert beta == pytest.approx(-5.0, abs=1e-12)
    assert goal == 10.0


@pytest.mark.parametrize(("v_kmh", "beta0"), [(150, -5.0), (200, 5.4)])
def test_aw_a_take_with_the_ball_out_puts_the_nose_back(
    v_kmh: int, beta0: float
) -> None:
    """(aw): with -5 deg of sideslip at 150 km/h and +5.4 deg at 200 km/h (the ball out) the trim
    starts at 0, the reference at the steered heading, the first step moves no control more than
    the first step of an ordinary 30 deg heading change, the nose is inside 1 deg of the take's
    heading for good within 15 s, and the bank stays under 20 deg. The counterfactual, the take
    measuring (1.17's take, the pedals on the ball: `slip_pedals` 0 since amendment 10): outside
    1 deg past 40 s at 150 km/h. Bench: 11.8 s and 15.2 deg; 6.0 s and 5.9 deg; 44.2 s."""
    on, measured, turn = _rest8(
        f"rest8({{ v0 = {v_kmh}, beta0 = {beta0}, dur = 70 }})\n"
        f"rest8({{ v0 = {v_kmh}, beta0 = {beta0}, dur = 70, measure = true,"
        " profile = with_cfg({ slip_pedals = 0 }) })\n"
        f"rest8({{ v0 = {v_kmh}, turn = 30.0, dur = 1 }})\n"
    )
    assert on["handback"] == measured["handback"] == "nil"
    assert _f(on, "take_trim") == 0.0, on
    assert _f(on, "take_ref") == pytest.approx(_f(on, "take_off"), abs=1e-9), on
    assert abs(_f(on, "take_off")) > 1.0, on
    assert _f(on, "step1") <= _f(turn, "step1"), (on, turn)
    assert _f(on, "t_all") <= 15.0, on
    assert _f(on, "bank") < 20.0, on
    if v_kmh == 150:
        assert _f(measured, "t_all") > 40.0, measured


@pytest.mark.xfail(
    strict=True,
    reason=(
        "Amendment 10 (D10-5): the take with the ball out has 3.3 deg of sideslip off rest, which"
        " the pedals now close on, and the measuring take has none, so the yaw and with it the bank"
        " differ: lowest bank after the take 5.658 against 5.740 deg (both 5.798 before), largest"
        " 20.089 against 20.117 (both 20.080 before); the bank held is the same 20 deg. Untuned."
    ),
)
def test_aw_a_take_into_a_bank_holds_the_bank_as_before() -> None:
    """(aw): a take into a 20 deg bank with the ball out (+5.4 deg at 200 km/h) starts the trim at
    0 (the bank is 5 deg or more) and holds the bank as the take of 1.17 did: the same bank, step
    for step, as the take measuring."""
    on, measured = _rest8(
        "rest8({ v0 = 200, beta0 = 5.4, bank = 20.0, dur = 30 })\n"
        "rest8({ v0 = 200, beta0 = 5.4, bank = 20.0, dur = 30, measure = true })\n"
    )
    assert on["handback"] == measured["handback"] == "nil"
    assert _f(on, "take_trim") == 0.0, on
    assert _f(on, "hold") == 20.0, on
    for key in ("phi_lo", "phi_hi", "bank"):
        assert _f(on, key) == _f(measured, key), (key, on, measured)


# ---------------------------------------------------------------------------------------------
# Amendment 9 (plan 1.19): ground ahead and radar-altitude following as inputs
# ---------------------------------------------------------------------------------------------

_GROUND9 = """
-- A ground profile by distance north (m), straight lines between knots, held at the ends.
function pw(knots)
    return function(x, z)
        if x <= knots[1][1] then return knots[1][2] end
        for i = 2, #knots do
            if x <= knots[i][1] then
                local a, b = knots[i - 1], knots[i]
                return a[2] + (b[2] - a[2]) * (x - a[1]) / (b[1] - a[1])
            end
        end
        return knots[#knots][2]
    end
end
RISE30 = pw({ { 0, 0 }, { 3000, 0 }, { 3300, 30 }, { 6000, 30 } })
RIDGE60 = pw({ { 0, 0 }, { 3000, 0 }, { 3400, 60 }, { 3800, 0 }, { 6000, 0 } })
RIDGE150 = pw({ { 0, 0 }, { 3000, 0 }, { 3800, 150 }, { 4600, 0 }, { 7000, 0 } })
CLIFF80 = pw({ { 0, 80 }, { 3000, 80 }, { 3050, 0 }, { 6000, 0 } })
FLANK15 = pw({ { 0, 0 }, { 2000, 0 }, { 8000, 900 }, { 11000, 900 } })
ROLL4 = function(x, z) return 4.0 * math.sin(2.0 * math.pi * x / 800.0) end
-- One ground case (plan 1.19 (5)): the toy over `plant.ground` at `plant.h_m` above it, the AGL
-- goal `agl`, for `dur` s. Prints, as key=value: the lowest and highest height above ground, the
-- seconds more than 10 % low and under the floor line ahead (the floor in force less 10 %), the
-- slowest speed and speed goal flown (km/h), the collective's fastest movement and its range
-- once in hold, the lowest rotor RPM, the hold-follow switches after the first hold and the time
-- of that hold (and its range from 20 s on), the seconds and the largest value the floor's need bound, the largest change of
-- the wanted upward acceleration over 1 s with no need bound, the plan's fastest sink, the time
-- the collective first rose 0.02 and the ground under the toy first rose 0.5 m, the time the toy
-- passed `x_top` and the last time it was more than 1 km/h under its goal, and any hand-back.
-- Amendment 10 (1.20 (5)) adds: the smallest control left, the nose's lowest and highest (deg) and
-- the fastest wanted nose rate (deg/s), the speed plan's fastest speed-up (m/s^2), the height
-- plan's lowest rate between `x_rise` and `x_top` (m/s; inf without them), the seconds the climb
-- bound and the slowing pace stood above their routine ends and their largest values, and whether
-- any written command was not finite. Amendment 12a (1.22 (11)) adds: the fastest speed goal
-- flown (km/h), the seconds the collective was within 0.05 of its top under 110 and under 125
-- km/h, the last time the speed was more than 3 km/h off the commanded one, and the largest lift
-- and climb the ground asked at the commanded speed (D12-10).
function g9(plant, agl, dur, profile, x_top, x_rise)
    local left_min, th_lo, th_hi, spd_up = math.huge, math.huge, -math.huge, 0.0
    local rise_v_min, perf_h_s, perf_v_s, top_max, pace_max = math.huge, 0.0, 0.0, 0.0, 0.0
    local bad = false
    local lo, hi, low_s, line_s = math.huge, -math.huge, 0.0, 0.0
    local vmin, flown_min, rpm_min = math.huge, math.huge, math.huge
    local switches, hold_t, mode = 0, nil, nil
    local need_s, need_max, sink_max = 0.0, 0.0, 0.0
    local c_lo, c_hi, c0, t_c_up, t_g_up, t_top, t_slow = math.huge, -math.huge, nil, nil, nil, nil, nil
    local au, bound, au_jump = {}, {}, 0.0
    local c_lo20, c_hi20 = math.huge, -math.huge
    local flown_max, ctop110_s, ctop125_s, t_away, lift_max, ask_max = 0.0, 0.0, 0.0, nil, 0.0, 0.0
    local g_start = plant.ground(0.0, 0.0)
    local goal_kmh = plant.v_kmh
    local line = math.min(LIMITS.floor_agl_m, agl) * (1.0 - P.floor_relief_deadband_frac)
    local r = T.run_case(L, S, profile or P, plant, function(st, p)
        st.alt_goal_m = agl
        return st
    end, dur, function(p, st, cmd)
        local h = T.agl(p)
        lo, hi = math.min(lo, h), math.max(hi, h)
        if h < 0.9 * agl then low_s = low_s + p.law_dt end
        if h < line then line_s = line_s + p.law_dt end
        vmin = math.min(vmin, p.V * 3.6)
        flown_min = math.min(flown_min, (st.speed_goal_flown_mps or 0.0) * 3.6)
        rpm_min = math.min(rpm_min, p.rpm)
        if mode ~= nil and st.tf_mode ~= mode and hold_t ~= nil then switches = switches + 1 end
        if st.tf_mode == "hold" and hold_t == nil then hold_t = p.t end
        mode = st.tf_mode
        if hold_t ~= nil then c_lo, c_hi = math.min(c_lo, cmd.c), math.max(c_hi, cmd.c) end
        if p.t >= 20.0 then c_lo20, c_hi20 = math.min(c_lo20, cmd.c), math.max(c_hi20, cmd.c) end
        local b = st.floor_binding or st.terrain_binding
        if b then need_s = need_s + p.law_dt end
        need_max = math.max(need_max, st.dbg_a_need or 0.0)
        sink_max = math.max(sink_max, -st.ref_h.v)
        c0 = c0 or cmd.c
        if t_c_up == nil and cmd.c > c0 + 0.02 then t_c_up = p.t end
        if t_g_up == nil and p.ground(p.x, p.z) > g_start + 0.5 then t_g_up = p.t end
        if x_top ~= nil and t_top == nil and p.x >= x_top then t_top = p.t end
        if p.V * 3.6 < goal_kmh - 1.0 then t_slow = p.t end
        flown_max = math.max(flown_max, (st.speed_goal_flown_mps or 0.0) * 3.6)
        if cmd.c >= 0.95 and p.V * 3.6 < 110.0 then ctop110_s = ctop110_s + p.law_dt end
        if cmd.c >= 0.95 and p.V * 3.6 < 125.0 then ctop125_s = ctop125_s + p.law_dt end
        if math.abs(p.V * 3.6 - goal_kmh) > 3.0 then t_away = p.t end
        lift_max = math.max(lift_max, st.dbg_lift or 0.0)
        ask_max = math.max(ask_max, st.dbg_lift_w or 0.0)
        if st.left ~= nil then left_min = math.min(left_min, st.left) end
        th_lo, th_hi = math.min(th_lo, p.theta), math.max(th_hi, p.theta)
        spd_up = math.max(spd_up, st.ref_spd.v)
        if x_rise ~= nil and x_top ~= nil and p.x >= x_rise and p.x <= x_top then
            rise_v_min = math.min(rise_v_min, st.ref_h.v)
        end
        local profile_used = profile or P
        if st.dbg_climb_top ~= nil then
            top_max = math.max(top_max, st.dbg_climb_top)
            if st.dbg_climb_top > profile_used.routine_climb_rate_mps + 1e-9 then
                perf_h_s = perf_h_s + p.law_dt
            end
        end
        if st.dbg_slow_pace ~= nil then
            pace_max = math.max(pace_max, st.dbg_slow_pace)
            if st.dbg_slow_pace > profile_used.one_law.speed_accel_cap_mps2 + 1e-9 then
                perf_v_s = perf_v_s + p.law_dt
            end
        end
        for _, ax in ipairs({ "s", "l", "c", "d" }) do
            local v = cmd[ax]
            if v ~= v or v == math.huge or v == -math.huge then bad = true end
        end
        au[#au + 1], bound[#bound + 1] = st.dbg_a_u, b
        local k = #au - 26
        if k >= 1 then
            local free = true
            for i = k, #au do free = free and not bound[i] end
            if free then au_jump = math.max(au_jump, math.abs(au[#au] - au[k])) end
        end
    end)
    io.write("lo=", show(lo), " hi=", show(hi), " low_s=", show(low_s), " line_s=", show(line_s),
        " vmin=", show(vmin), " flown_min=", show(flown_min), " c_rate=", show(r.max_c_rate),
        " c_lo=", show(c_lo), " c_hi=", show(c_hi), " c_lo20=", show(c_lo20),
        " c_hi20=", show(c_hi20), " rpm_min=", show(rpm_min),
        " switches=", show(switches), " hold_t=", show(hold_t), " need_s=", show(need_s),
        " need_max=", show(need_max), " au_jump=", show(au_jump), " sink_max=", show(sink_max),
        " t_c_up=", show(t_c_up), " t_g_up=", show(t_g_up), " t_top=", show(t_top),
        " t_slow=", show(t_slow), " left_min=", show(left_min), " th_lo=", show(th_lo),
        " th_hi=", show(th_hi), " thd_max=", show(r.max_theta_dot_star), " spd_up=", show(spd_up),
        " rise_v_min=", show(rise_v_min), " perf_h_s=", show(perf_h_s),
        " perf_v_s=", show(perf_v_s), " top_max=", show(top_max), " pace_max=", show(pace_max),
        " flown_max=", show(flown_max), " ctop110_s=", show(ctop110_s),
        " ctop125_s=", show(ctop125_s), " t_away=", show(t_away), " lift_max=", show(lift_max),
        " ask_max=", show(ask_max),
        " bad=", tostring(bad), " handback=", tostring(r.handback), "\\n")
end
"""


def _ground9(calls: str) -> list[dict[str, str]]:
    """Runs `_GROUND9` and then `calls`; one dict per `g9(...)` called."""
    out = _run(_GROUND9 + calls)
    rows: list[dict[str, str]] = []
    for token in out:
        key, value = token.split("=", 1)
        if key == "lo":
            rows.append({})
        rows[-1][key] = value
    return rows


# The 1 s change of the wanted upward acceleration with no need bound that card 8 calls a step
# the S-curve did not smooth (1.19 (6)).
_A_U_STEP = 2.2


# (ax) The functions alone.

_AX = """
function line(pts, g0, v, shift) return L.ground_line(pts, g0, v, shift, 4.0, P.terrain_lead_s) end
"""


def test_ax_the_ground_line_on_flat_ground_is_the_ground_under_him() -> None:
    """(ax), D9-2: on flat ground (every point at the ground under him), and with no points at all,
    the line now and 1 s ahead is the ground under him."""
    out = _run(
        _AX
        + """
local flat = { { 200, 37.0 }, { 400, 37.0 }, { 1000, 37.0 } }
print(show(line(flat, 37.0, 55.0, 0.0)), show(line(flat, 37.0, 55.0, 1.0)),
    show(line({}, 37.0, 55.0, 0.0)), show(line({}, 37.0, 55.0, 1.0)))
"""
    )
    assert _nums(out) == [37.0, 37.0, 37.0, 37.0]


def test_ax_a_hill_enters_the_line_at_its_height_over_the_rise_rate() -> None:
    """(ax), D9-2: a 40 m hill at 1000 m, 55 m/s, climb 4 m/s, lead 2 s: the line is the hill
    less 4 m/s x (its time less the lead) once that is above the ground, so it enters at
    40 / 4 + 2 = 12 s away (660 m) and is the hill itself 2 s away; past it, it falls only as the
    ground under him falls."""
    out = _run(
        _AX
        + """
for _, d in ipairs({ 1000, 700, 661, 659, 400, 110, 50 }) do
    io.write(show(line({ { d, 40.0 } }, 0.0, 55.0, 0.0)), " ")
end
print()
"""
    )
    e = _nums(out)
    assert e[0] == 0.0 and e[1] == 0.0 and e[2] == 0.0  # 1000 m, 700 m, 661 m: not yet
    assert e[3] == pytest.approx(40.0 - 4.0 * (659 / 55.0 - 2.0), abs=1e-9)
    assert e[4] == pytest.approx(40.0 - 4.0 * (400 / 55.0 - 2.0), abs=1e-9)
    assert e[5] == 40.0 and e[6] == 40.0  # within the lead: the hill itself


def test_ax_the_line_never_falls_while_a_point_ahead_holds_it() -> None:
    """(ax), D9-2: the ground under him falling from 100 m to 0 under a 60 m point 300 m ahead
    leaves the line at what that point holds it to, 60 - 4 x (300 / 55 - 2) = 46.2 m, once the
    ground under him is below that; the line read 1 s ahead is never under it."""
    out = _run(
        _AX
        + """
local pts = { { 300, 60.0 } }
for _, g0 in ipairs({ 100.0, 60.0, 20.0, 0.0 }) do
    io.write(show(line(pts, g0, 55.0, 0.0)), " ", show(line(pts, g0, 55.0, 1.0)), " ")
end
print()
"""
    )
    e = _nums(out)
    held = 60.0 - 4.0 * (300.0 / 55.0 - 2.0)
    assert e[0] == 100.0 and e[2] == 60.0  # the ground under him is higher still
    for now, ahead in zip(e[4::2], e[5::2], strict=True):
        assert now == pytest.approx(held, abs=1e-9) and ahead >= held - 1e-9


def test_ax_the_need_ahead_is_zero_until_real_and_at_most_the_cap() -> None:
    """(ax), D9-5: on flat ground at "altitude 50" (the floor line 45 m) the need ahead is 0; on a
    climb that already clears a hill it is 0 (10 m/s toward 60 m at 400 m); below a hill that must be climbed it is positive;
    under the ground it is the protective cap, 5 m/s^2; climbing faster than 12 m/s it is 0."""
    out = _run(
        """
local flat = { { 200, 0.0 }, { 600, 0.0 }, { 1000, 0.0 } }
local hill = { { 400, 60.0 } }
local function need(pts, asl, w) return L.need_ahead(pts, asl, w, 55.0, 45.0, 0.6, P) end
print(show(need(flat, 50.0, 0.0)), show(need(hill, 50.0, 10.0)), show(need(hill, 50.0, 0.0)),
    show(need({ { 100, 200.0 } }, 50.0, 0.0)), show(need({ { 100, 200.0 } }, 50.0, 12.5)))
"""
    )
    flat, clears, climb, under, fast = _nums(out)
    assert flat == 0.0
    assert clears == 0.0
    assert 0.0 < climb < 5.0
    assert under == 5.0
    assert fast == 0.0


def test_ax_the_speed_allowed_has_no_bound_on_flat_ground() -> None:
    """(ax), D9-6: no point asks on flat ground (`false`, no bound); a 15 % line at "altitude 50"
    asks the speed at which 8 m/s climbs it, about 190 km/h; and D9-6 as answered never takes
    the goal under 100 km/h nor above itself."""
    out = _run(
        """
local flat = { { 200, 0.0 }, { 1000, 0.0 } }
local flank = { { 1000, 150.0 } }
local a = L.speed_allowed(flank, 50.0, 250.0 / 3.6, 45.0, 0.0, P)
print(tostring(L.speed_allowed(flat, 50.0, 250.0 / 3.6, 45.0, 0.6, P)), show(a * 3.6),
    show(L.speed_for_ground(250.0 / 3.6, a, 100.0 / 3.6) * 3.6),
    show(L.speed_for_ground(250.0 / 3.6, 20.0, 100.0 / 3.6) * 3.6),
    show(L.speed_for_ground(90.0 / 3.6, 20.0, 100.0 / 3.6) * 3.6),
    show(L.speed_for_ground(250.0 / 3.6, false, 100.0 / 3.6) * 3.6))
"""
    )
    assert out[0] == "false"
    allowed, flown, floored, low_goal, unbounded = _nums(out[1:])
    assert allowed == pytest.approx(
        8.0 / ((150.0 + 45.0 - 50.0) / 1000.0) * 3.6, abs=1e-6
    )
    assert flown == pytest.approx(allowed, abs=1e-6)
    assert floored == pytest.approx(100.0, abs=1e-9)
    assert low_goal == pytest.approx(90.0, abs=1e-9)
    assert unbounded == pytest.approx(250.0, abs=1e-9)


@pytest.mark.parametrize("bad", ["0/0", "1/0", "-1/0"], ids=["nan", "inf", "-inf"])
def test_ax_a_non_finite_point_speed_or_height_is_missing_never_a_number(
    bad: str,
) -> None:
    """(ax): every function with a non-finite point distance, height or offset, speed or height
    returns missing (nil), never a number; `track_points` drops the whole grid."""
    out = _run(
        f"""
local B = {bad}
local pts = {{ {{ 200, 10.0 }}, {{ 400, 20.0 }} }}
local function bad_pt(i) local p = {{ {{ 200, 10.0 }}, {{ 400, 20.0 }} }}; p[2][i] = B; return p end
local r = {{}}
r[#r + 1] = L.track_points({{ {{ 200, 10.0, 0.0 }}, {{ B, 20.0, 0.0 }} }}, 0.0, 100.0)
r[#r + 1] = L.track_points({{ {{ 200, 10.0, 0.0 }}, {{ 400, B, 0.0 }} }}, 0.0, 100.0)
r[#r + 1] = L.track_points({{ {{ 200, 10.0, 0.0 }}, {{ 400, 20.0, B }} }}, 0.0, 100.0)
r[#r + 1] = L.track_points({{ {{ 200, 10.0, 0.0 }} }}, B, 100.0)
for i = 1, 2 do
    r[#r + 1] = L.ground_line(bad_pt(i), 0.0, 55.0, 0.0, 4.0, 2.0)
    r[#r + 1] = L.need_ahead(bad_pt(i), 50.0, 0.0, 55.0, 45.0, 0.6, P)
    r[#r + 1] = L.speed_allowed(bad_pt(i), 50.0, 55.0, 45.0, 0.6, P)
end
r[#r + 1] = L.ground_line(pts, B, 55.0, 0.0, 4.0, 2.0)
r[#r + 1] = L.ground_line(pts, 0.0, B, 0.0, 4.0, 2.0)
r[#r + 1] = L.need_ahead(pts, B, 0.0, 55.0, 45.0, 0.6, P)
r[#r + 1] = L.need_ahead(pts, 50.0, B, 55.0, 45.0, 0.6, P)
r[#r + 1] = L.need_ahead(pts, 50.0, 0.0, B, 45.0, 0.6, P)
r[#r + 1] = L.speed_allowed(pts, B, 55.0, 45.0, 0.6, P)
r[#r + 1] = L.speed_allowed(pts, 50.0, B, 45.0, 0.6, P)
for i = 1, 17 do io.write(tostring(r[i]), " ") end
print()
"""
    )
    assert out == ["nil"] * 17


def test_ax_a_hill_sweeping_in_moves_every_output_without_an_edge() -> None:
    """(ax): a 60 m hill swept from 1000 m to 1 m, 1 m at a time, at 200 km/h with the aircraft
    level at 50 m: the line moves at most v_rise / v = 0.072 m per metre, the need ahead at most
    0.05 m/s^2 per metre (its steepest, just before it reaches the 5 m/s^2 cap, is 4 x 55 /
    tau^3 / v = 0.038 at tau 4.7 s), and the speed allowed at most 1 km/h per metre."""
    out = _run(
        """
local v = 200.0 / 3.6
local prev, worst = nil, { 0.0, 0.0, 0.0 }
for d = 1000, 1, -1 do
    local pts = { { d, 60.0 } }
    local e = L.ground_line(pts, 0.0, v, 0.0, 4.0, P.terrain_lead_s)
    local n = L.need_ahead(pts, 50.0, 0.0, v, 45.0, 0.6, P)
    local s = L.speed_allowed(pts, 50.0, v, 45.0, 0.6, P)
    s = type(s) == "number" and s * 3.6 or 0.0
    local cur = { e, n, s }
    if prev ~= nil then
        for i = 1, 3 do worst[i] = math.max(worst[i], math.abs(cur[i] - prev[i])) end
    end
    prev = cur
end
print(show(worst[1]), show(worst[2]), show(worst[3]))
"""
    )
    line, need, speed = _nums(out)
    assert line <= 4.0 / (200.0 / 3.6) + 1e-9
    assert need <= 0.05
    assert speed <= 1.0


def test_ax_the_10_percent_rule_holds_inside_the_band_and_leaves_on_a_bound_need() -> (
    None
):
    """(ax), D9-3: hold stays while the line is within the band of the frozen height (10 m at
    "altitude 100"), leaves past it, leaves on a floor need bound on the last step (V17), and is
    follow with a band of 0 or no line; follow returns to hold only with the plan arrived and the
    ground quiet (release band 3 m, settle 1 m/s)."""
    out = _run(
        """
local function m(...) local a, b = L.ground_mode(...); return a .. ":" .. tostring(b) end
print(m("hold", 100.0, 109.0, 10.0, false), m("hold", 100.0, 111.0, 10.0, false),
    m("hold", 100.0, 100.0, 10.0, true), m("hold", 100.0, 100.0, 0.0, false),
    m("hold", 100.0, nil, 10.0, false), m("follow", nil, 100.0, 10.0, false),
    tostring(L.ground_release(2.9, 0.9, 0.9, 2.9, 10.0, P)),
    tostring(L.ground_release(3.1, 0.0, 0.0, 0.0, 10.0, P)),
    tostring(L.ground_release(0.0, 1.1, 0.0, 0.0, 10.0, P)),
    tostring(L.ground_release(0.0, 0.0, 1.1, 0.0, 10.0, P)),
    tostring(L.ground_release(0.0, 0.0, 0.0, 3.1, 10.0, P)))
"""
    )
    assert out[0] in (
        "hold:100",
        "hold:100.0",
    )  # luajit / lua5.5 print 100.0 differently
    assert out[1:] == [
        "follow:nil",
        "follow:nil",
        "follow:nil",
        "follow:nil",
        "follow:nil",
        "true",
        "false",
        "false",
        "false",
        "false",
    ]


def test_ax_ahead_is_along_the_direction_of_flight() -> None:
    """(ax), D9-1: at 150 km/h he rests at 7 deg of sideslip (1.18): a point on the track 1000 m
    ahead sits 122 m left of the nose line, outside the 100 m the routine line reads. Turned by
    the sideslip it is on the track again (offset under 1 m); the floor's points keep the grid's
    whole width either way."""
    out = _run(
        """
local d, s = 1000.0 * math.cos(math.rad(7.0)), -1000.0 * math.sin(math.rad(7.0))
local grid = { { d, 50.0, s }, { 200.0, 0.0, 200.0 } }
local t0, a0 = L.track_points(grid, 0.0, 100.0)
local t7, a7 = L.track_points(grid, -7.0, 100.0)
print(#t0, #a0, #t7, #a7, show(t7[1][1]), show(s))
"""
    )
    n_t0, n_a0, n_t7, n_a7, along, side = _nums(out)
    assert side < -100.0
    assert n_t0 == 0 and n_t7 == 1 and n_a0 == n_a7 == 2
    assert along == pytest.approx(1000.0, abs=1e-6)


# (ay) The 30 m rise of sortie 14, "altitude 100", 200 km/h: the counterfactual first.


def test_ay_the_30_m_rise_is_met_before_the_ground_under_him_rises() -> None:
    """(ay), D9-2 to D9-4: with `ground_ahead` 0 (the law as built) the lowest height above
    ground is under 80 m (flown 72 m, bench 75 m; toy 74.4 m), or the toy does not show the fault.
    On: at least 88 m, never over 111 m, the collective rising before the ground under him does
    (toy 90.4 m, 100.8 m; the collective 1.0 s before the ground)."""
    off, on = _ground9(
        """
g9({ ground = RISE30, v_kmh = 200, c = 0.0, h_m = 100 }, 100, 100, with_cfg({ ground_ahead = 0 }))
g9({ ground = RISE30, v_kmh = 200, c = 0.0, h_m = 100 }, 100, 100)
"""
    )
    assert off["handback"] == on["handback"] == "nil"
    assert _f(off, "lo") < 80.0, off
    assert 88.0 <= _f(on, "lo") and _f(on, "hi") <= 111.0, on
    assert _f(on, "t_c_up") < _f(on, "t_g_up"), on
    assert _f(on, "au_jump") <= _A_U_STEP, on


# (az) The 10 % rule.


def test_az_rolling_ground_at_altitude_100_is_held_level() -> None:
    """(az), D9-3: rolling +-4 m ground at "altitude 100", 200 km/h: hold from the first step on
    and no switch; from 20 s on the collective stays within 0.02 (toy: 0.0. The first seconds are
    the take's own goal, the line where it stood at the take, 2.8 m up)."""
    (row,) = _ground9(
        "g9({ ground = ROLL4, v_kmh = 200, c = 0.0, h_m = 100 }, 100, 140)"
    )
    assert row["handback"] == "nil"
    assert _f(row, "hold_t") <= 0.1, row
    assert _f(row, "switches") == 0.0, row
    assert 96.0 <= _f(row, "lo") and _f(row, "hi") <= 110.0, row
    assert _f(row, "c_hi20") - _f(row, "c_lo20") <= 0.02, row


def test_az_an_80_m_cliff_down_moves_the_goal_once_and_steps_nothing() -> None:
    """(az), D9-3, D9-4: an 80 m cliff down at "altitude 100", 200 km/h: one follow and back to
    hold (two switches), the plan's sink at most 8 m/s, the wanted upward acceleration never
    changing by more than 2.2 m/s^2 in 1 s (toy: 7.56 m/s, 1.19 m/s^2)."""
    (row,) = _ground9(
        "g9({ ground = CLIFF80, v_kmh = 200, c = 0.0, h_m = 100 }, 100, 100)"
    )
    assert row["handback"] == "nil"
    assert _f(row, "switches") == 2.0, row
    assert _f(row, "sink_max") <= 8.0 + 1e-9, row
    assert _f(row, "au_jump") <= _A_U_STEP, row
    assert _f(row, "lo") >= 95.0, row


def test_az_rolling_ground_at_altitude_50_is_read_not_judged() -> None:
    """(az): at "altitude 50" the set height and the floor line ahead are 5 m apart, so the
    number of switches and of need bindings is printed (here: recorded in the implementation
    record), not judged; only that it flies, with nothing non-finite."""
    (row,) = _ground9("g9({ ground = ROLL4, v_kmh = 200, c = 0.0, h_m = 50 }, 50, 140)")
    assert row["handback"] == "nil"
    for key in ("lo", "hi", "switches", "need_s", "need_max"):
        assert math.isfinite(_f(row, key)), (key, row)


# (ba) Ridges, the floor's need ahead.

_BA_START_C = {150: 0.0, 200: 0.0, 250: 0.3}
_BA_CASES = [
    (agl, v, ridge) for agl in (50, 100) for v in (150, 200, 250) for ridge in (60, 150)
]


@pytest.mark.parametrize(("agl", "v_kmh", "ridge"), _BA_CASES)
def test_ba_a_ridge_is_met_ahead_by_the_floors_need(
    agl: int, v_kmh: int, ridge: int
) -> None:
    """(ba), D9-5: 60 m and 150 m ridges at "altitude 50" and "altitude 100", 150 to 250 km/h:
    never more than 10 m under the floor line ahead (the floor in force less 10 %, 45 m: so never
    under 35 m; bench 39.6 m at the worst; toy 40.5 m at the worst), the collective never faster
    than 0.4 /s, nothing handed back."""
    (row,) = _ground9(
        f"g9({{ ground = RIDGE{ridge}, v_kmh = {v_kmh}, c = {_BA_START_C[v_kmh]},"
        f" h_m = {agl} }}, {agl}, 140)"
    )
    assert row["handback"] == "nil"
    assert _f(row, "lo") >= 0.9 * min(50, agl) - 10.0, row
    assert _f(row, "c_rate") <= 0.4 + 1e-9, row


@pytest.mark.parametrize(
    ("v_kmh", "ridge", "eng"),
    [
        (150, 150, 92.0),
        (200, 150, 92.0),
        (250, 60, 92.0),
        (250, 150, 92.0),
        (250, 60, 78.5),
        (250, 150, 78.5),
    ],
)
def test_ba_the_rotor_rpm_never_under_88_percent(
    v_kmh: int, ridge: int, eng: float
) -> None:
    """(ba): the rotor RPM never under 88 % over the ridges at "altitude 50", engines up and held
    at 78.5 % (amendment 2a's raise at half pace). The 150 m ridge at 250 km/h was a strict xfail
    in amendment 9 (toy 87.94 % full pace, 87.97 % half pace: the collective at its stop, where
    the toy's rotor settles at 87 %); with amendment 10's ground items on (`ground_perf`; the
    same numbers with the pedals' items off) the speed comes down further (slowest 221.7 and 197.4 km/h, were 226.9 and 211.9) and the toy
    reads 88.003 % and 88.046 %: met, by a hair (implementation-stage1.md, amendment 10)."""
    (row,) = _ground9(
        f"g9({{ ground = RIDGE{ridge}, v_kmh = {v_kmh}, c = {_BA_START_C[v_kmh]}, h_m = 50,"
        f" eng = {eng} }}, 50, 140)"
    )
    assert _f(row, "rpm_min") >= 88.0, row


@pytest.mark.parametrize("ridge", [60, 150])
def test_ba_with_the_raise_at_half_pace_the_need_is_asked_earlier(ridge: int) -> None:
    """(ba), D9-5, U70: with the engines held at 78.5 % the raise runs at half pace and the need
    is asked by the engine factor earlier; the lowest height at 250 km/h, "altitude 50", is within
    8 m of the full-pace case (bench: 5.7 m lower on the 60 m ridge, 1.4 m on the 150 m; toy:
    0.6 m lower, 1.1 m higher)."""
    full, half = _ground9(
        f"g9({{ ground = RIDGE{ridge}, v_kmh = 250, c = 0.3, h_m = 50 }}, 50, 140)\n"
        f"g9({{ ground = RIDGE{ridge}, v_kmh = 250, c = 0.3, h_m = 50, eng = 78.5 }}, 50, 140)\n"
    )
    assert full["handback"] == half["handback"] == "nil"
    assert abs(_f(full, "lo") - _f(half, "lo")) <= 8.0, (full, half)
    assert _f(half, "lo") >= 35.0, half


# (bb) Steep ground: the speed the ground allows (D9-6 as answered, U90 and U91).


def test_bb_a_15_percent_flank_is_climbed_by_slowing_no_further_than_135() -> None:
    """(bb), D9-6: a 15 % flank at 250 km/h, "altitude 50". Counterfactual: with the speed never
    given (`best_climb_kmh` 280 with `speed_lift` 0; amendment 12a, 1.22 (11): was
    `speed_give_floor_kmh` 280) it goes under 20 m (bench: into the ground; toy -127 m). On: never
    under 40 m (bench 46.6 m; toy 46.0 m), the speed goal flown never under 135 km/h
    (`best_climb_kmh`; was 100 km/h before amendment 12a; toy 183 km/h, the bound is not reached
    on this flank), and 250 km/h back within 60 s of the top (toy 21 s). The same with the toy
    lending height as it slows (toy 46.7 m)."""
    off, on, lend = _ground9(
        """
g9({ ground = FLANK15, v_kmh = 250, c = 0.3, h_m = 50 }, 50, 170,
    with_cfg({ best_climb_kmh = 280, speed_lift = 0 }))
g9({ ground = FLANK15, v_kmh = 250, c = 0.3, h_m = 50 }, 50, 200, P, 8000)
g9({ ground = FLANK15, v_kmh = 250, c = 0.3, h_m = 50, lend = 1.0 }, 50, 200, P, 8000)
"""
    )
    assert _f(off, "lo") < 20.0, off
    for row in (on, lend):
        assert row["handback"] == "nil"
        assert _f(row, "lo") >= 40.0, row
        assert _f(row, "flown_min") >= 135.0 - 1e-9, row
        assert _f(row, "flown_min") < 240.0, row  # it did slow
        assert _f(row, "t_slow") - _f(row, "t_top") <= 60.0, row


def test_bb_at_altitude_100_and_at_a_goal_of_135_the_bound_is_the_same() -> None:
    """(bb), as answered a third time (amendment 12a, 1.22 (11): every 100 km/h here was 100 before
    it): at "altitude 100" the speed goal flown on the 15 % flank never goes under 135 km/h either
    (bench 191.7 km/h, 89.2 m; toy 182 km/h, 90.1 m), and a goal of 135 km/h is never slowed for
    ground at all (nor one of 100 km/h, which this flank, 4.2 m/s at 100 km/h, never lifts)."""
    high, slow, at135 = _ground9(
        """
g9({ ground = FLANK15, v_kmh = 250, c = 0.3, h_m = 100 }, 100, 200, P, 8000)
g9({ ground = FLANK15, v_kmh = 100, c = 0.0, h_m = 100 }, 100, 200, P, 8000)
g9({ ground = FLANK15, v_kmh = 135, c = 0.0, h_m = 100 }, 100, 200, P, 8000)
"""
    )
    assert high["handback"] == slow["handback"] == at135["handback"] == "nil"
    assert _f(high, "flown_min") >= 135.0 - 1e-9, high
    assert _f(high, "lo") >= 80.0, high
    assert _f(slow, "flown_min") == pytest.approx(100.0, abs=1e-9), slow
    assert _f(slow, "flown_max") == pytest.approx(100.0, abs=1e-9), slow
    assert _f(at135, "flown_min") == pytest.approx(135.0, abs=1e-9), at135


def test_bb_ground_steeper_than_any_permitted_speed_climbs_takes_the_goal_to_135_exactly() -> (
    None
):
    """(bb), as answered a third time (amendment 12a, 1.22 (11); was 100 km/h): a 20 % flank (1200
    m over 6 km) at 250 km/h, "altitude 50", asks for less than the bound at every speed, so the
    speed goal flown reaches the bound and stops there: exactly 135 km/h (`best_climb_kmh`), never
    under the take speed (100, `min_take_ias_kmh`); with the bound at 140 it stops at 140 and with
    the speed never given (280, `speed_lift` 0) it stays 250 (toy). Only the goal flown is
    asserted: the toy cannot climb this ground at any speed."""
    low, mid, never = _ground9(
        """
local STEEP = pw({ { 0, 0 }, { 2000, 0 }, { 8000, 1200 }, { 11000, 1200 } })
g9({ ground = STEEP, v_kmh = 250, c = 0.3, h_m = 50 }, 50, 200, P, 8000)
g9({ ground = STEEP, v_kmh = 250, c = 0.3, h_m = 50 }, 50, 200, with_cfg({ best_climb_kmh = 140 }), 8000)
g9({ ground = STEEP, v_kmh = 250, c = 0.3, h_m = 50 }, 50, 200,
    with_cfg({ best_climb_kmh = 280, speed_lift = 0 }), 8000)
"""
    )
    assert _f(low, "flown_min") == pytest.approx(135.0, abs=1e-9), low
    assert _f(mid, "flown_min") == pytest.approx(140.0, abs=1e-9), mid
    assert _f(never, "flown_min") == pytest.approx(250.0, abs=1e-9), never


def test_the_trace_carries_the_ground() -> None:
    """1.19 (Affected Modules): the trace line carries the ground under him, the ground line, the
    frozen ground height, the line's rate, the mode, both floor needs, the speed the ground allows
    and the number of points ahead. With a 30 m rise 400 m ahead (the line 30 - 4 x (400 / 55.6
    - 2) = 9.2 m over flat ground at 100 m) on a level step at 200 km/h: the ground 100 m, the line
    109.2 m, follow, need from the sink 0, 3 points ahead. With `ground_ahead` 0 the ground fields
    read nil and the mode is the take's follow."""
    out = _run(
        """
local function m()
    return measured_at({ v_g = 200.0 / 3.6, terrain = {
        { -50.0, 100.0, 0.0 }, { 400.0, 130.0, 0.0 }, { 400.0, 100.0, -200.0 },
        { 400.0, 100.0, 200.0 } } })
end
local on = L.update(take(m()), 0.038, m(), LIMITS, P)
local off_p = with_cfg({ ground_ahead = 0 })
local off = L.update(take(m(), off_p), 0.038, m(), LIMITS, off_p)
print(L.trace_fields(on))
print(L.trace_fields(off))
"""
    )
    half = len(out) // 2
    on = dict(token.split("=", 1) for token in out[:half])
    off = dict(token.split("=", 1) for token in out[half:])
    assert float(on["ol_ground"]) == pytest.approx(100.0)
    assert float(on["ol_gline"]) == pytest.approx(
        100.0 + 30.0 - 4.0 * (400.0 / (200.0 / 3.6) - 2.0)
    )
    assert on["ol_tf"] == "follow"
    assert on["ol_gdatum"] == "nil"
    assert math.isfinite(float(on["ol_grate"]))
    assert float(on["ol_need_now"]) == 0.0
    assert math.isfinite(float(on["ol_need_ahead"]))
    assert on["ol_gpts"] == "3"
    for name in (
        "ol_ground",
        "ol_gline",
        "ol_grate",
        "ol_need_now",
        "ol_need_ahead",
        "ol_gpts",
    ):
        assert off[name] == "nil", (name, off)
    assert off["ol_tf"] == "follow"


# (bc) D9-7: a plan whose own rate points away from its goal does not wait.

_BC_CASES = (
    "hchange(100, { lift_per_vs = 0.5 }, with_cfg({ lift_per_vs_scale = 0.0, ground_ahead = G }))",
    *(
        f"hchange({ch}, {{ v_kmh = {v}, c = {c} }}, with_cfg({{ ground_ahead = G }}))"
        for v, c in ((150, 0.0), (200, 0.0), (250, 0.3))
        for ch in (27, -27, 100, -100)
    ),
    "hchange(100, { c = 0.55, lift_per_vs = 0.7 }, with_cfg({ ground_ahead = G }), 90.0)",
    "hchange(-100, {}, with_cfg({ ground_ahead = G }), 60.0)",
    "hchange(-300, {}, with_cfg({ ground_ahead = G }), 70.0)",
    "hchange(100, { c = 0.4 }, with_cfg({ ground_ahead = G }), 60.0)",
    "hchange(-100, { c = 0.4 }, with_cfg({ ground_ahead = G }), 60.0)",
)


def test_bc_no_existing_height_case_moves_with_the_line_in() -> None:
    """(bc), D9-7 with D9-1 to D9-6: every height case of (aj) to (am) and (y) on the toy over
    the sea, with the ground line, the 10 % rule, the plan in sea-level height and D9-7 in, reads
    what it reads with `ground_ahead` 0 (the law as built): the lift row's delivery and its lag,
    how far past and back, inside for good, the clock, the collective's range and fastest movement,
    the vertical speeds; to 1e-6 (the frame's re-expression rounds in the last digits). The one
    reversed command is the next test."""
    calls = "\n".join(_BC_CASES)
    on = _height6("G = 1\n" + calls)
    off = _height6("G = 0\n" + calls)
    assert len(on) == len(off) == len(_BC_CASES)
    for case, a, b in zip(_BC_CASES, on, off, strict=True):
        assert a["handback"] == b["handback"] == "nil", case
        for key, value in a.items():
            if key == "handback":
                continue
            assert _f(a, key) == pytest.approx(_f(b, key), abs=1e-6), (
                case,
                key,
                value,
                b[key],
            )


_BC_MOVED = [
    pytest.param(
        "hchange(-100, { w_mps = 8.0 }, with_cfg({ ground_ahead = G }), 60.0)",
        marks=pytest.mark.xfail(
            strict=True,
            reason=(
                "(am)'s reversal, down 100 m in an 8 m/s climb: the clock of 1.16 dipped to 0.986"
                " while the plan turned round, D9-7 keeps it 1; delivery 1.0048263 against"
                " 1.0048227, past 0.0385715 m against 0.0385702 m, the lowest collective 1.3e-5"
                " lower, the fastest sink 6.8e-5 m/s less"
            ),
        ),
        id="down-from-a-climb",
    ),
    pytest.param(
        "hchange(0.001, { w_mps = -12.0 }, with_cfg({ ground_ahead = G }), 40.0)",
        marks=pytest.mark.xfail(
            strict=True,
            reason=(
                "(am)'s take sinking 12 m/s: the plan starts at the sink with its goal above, so"
                " D9-7 runs its clock (lowest 0.724 as built, 1.0 now); past the goal -0.04 m"
                " against 0.23 m, back 0 against 0.33 m, inside 2 m at 18.9 s against 19.6 s, the"
                " collective's top 0.517 against 0.560, the fastest climb 4.85 against 5.35 m/s"
            ),
        ),
        id="take-sinking-12",
    ),
    pytest.param(
        "hchange(0.001, { c = 0.4, h_m = 80, w_mps = -10 }, with_cfg({ ground_ahead = G }), 30.0)",
        marks=pytest.mark.xfail(
            strict=True,
            reason=(
                "(y)'s take at 80 m sinking 10 m/s: as above (clock 0.767 as built, 1.0 now);"
                " past 0.26 m against 0.36 m, back 0.41 m against 0.33 m, inside 2 m at 15.6 s"
                " against 16.6 s, the collective's top 0.823 against 0.848"
            ),
        ),
        id="take-sinking-10-at-80-m",
    ),
]


@pytest.mark.parametrize("call", _BC_MOVED)
def test_bc_a_plan_turning_round_moves_nothing(call: str) -> None:
    """(bc): "no existing height case moves" does not hold for the three cases whose plan starts
    or turns with its rate away from its goal; each is recorded with its numbers, untuned. They
    move toward less past the goal and sooner inside it, and still meet their own tests ((am),
    (y)). Plan 1.19 (3) D9-7: "a plan moving toward its goal is untouched" is the half that holds."""
    (on,) = _height6("G = 1\n" + call)
    (off,) = _height6("G = 0\n" + call)
    assert on["handback"] == off["handback"] == "nil"
    for key in on:
        if key != "handback":
            assert _f(on, key) == pytest.approx(_f(off, key), abs=1e-6), (key, on, off)


@pytest.mark.parametrize("ground_ahead", [1, 0])
def test_bc_a_plan_stopped_while_sinking_runs_once_its_goal_is_above(
    ground_ahead: int,
) -> None:
    """(bc), D9-7: a height plan stopped while sinking (10 m under the aircraft, -0.5 m/s), with the
    goal then set 50 m above both: on, it runs within one step (its clock 1, its rate rising). With
    `ground_ahead` 0, the clock of 1.16: it stays stopped (the deadlock of 1.19 (2))."""
    out = _run(
        f"""
local prof = with_cfg({{ ground_ahead = {ground_ahead} }})
local st = take(nil, prof)
st.alt_goal_m = 550.0
st.ref_h = {{ x = 490.0, v = -0.5, a = 0.0 }}
st = L.update(st, 0.038, measured_at(), LIMITS, prof)
print(show(st.dbg_wait_h), show(st.ref_h.v))
"""
    )
    wait, rate = _nums(out)
    if ground_ahead:
        assert wait == 1.0
        assert rate > -0.5
    else:
        assert wait == 0.0
        assert rate == -0.5


# (bd) The whole one-law bench with the ground in, and the law as built with it out.

_DIGEST9 = """
local function scenario(profile, ground)
    local out = {}
    local r = T.run_case(L, S, profile, { v_kmh = 200, c = 0.0, h_m = 100, ground = ground },
        function(st, p) st.alt_goal_m = 100.0; return st end, 70.0,
        function(p, st, cmd)
            local n = p.steps
            if n == 400 then st.speed_goal_mps = 250.0 / 3.6 end
            if n == 700 then st.heading_goal_deg = 30.0 end
            if n == 1000 then st.alt_goal_m = 150.0 end
            if n == 1200 then st.alt_goal_m = 90.0 end
            if n % 10 == 0 then
                out[#out + 1] = string.format("%.17g %.17g %.17g %.17g %.17g %.17g %.17g %.17g %.17g",
                    cmd.s, cmd.l, cmd.c, cmd.d, st.ref_h.x, st.ref_h.v, st.ref_spd.x, st.ref_hdg.x,
                    st.dbg_a_u)
            end
        end)
    return table.concat(out, "\\n")
end
local G = pw({ { 0, 0 }, { 3000, 0 }, { 3400, 60 }, { 3800, 0 }, { 6000, 20 }, { 9000, 0 } })
"""

# The digest of `_DIGEST9`'s scenario (`G`, `P`) on the law as built before amendment 9: the law
# and profile of 3e243591, written to scratch copies with `git show` and run through this file's
# own `_PREAMBLE` with their two paths replaced (luajit, 2026-12-07).
_DIGEST9_AS_BUILT = "d2a924f7b442f2046f29f6fcc5a8c793043953a040dd009a46c74a3440643c5a"


def _digest9(profile: str) -> str:
    out = _run(_GROUND9 + _DIGEST9 + f"io.write(scenario({profile}, G))")
    return hashlib.sha256(" ".join(out).encode()).hexdigest()


def test_bd_with_ground_ahead_0_the_law_as_built_bit_for_bit() -> None:
    """(bd): with `ground_ahead` 0, over ground with a ridge, a speed change, a turn and a height
    change reversed in the climb, the law writes what the law as built wrote, bit for bit (the
    recorded digest). And the switch does something there: on, the digest differs. Amendment 10's
    pedals (D10-4, D10-5, D10-7) are not ground and have their own switch, `slip_pedals`, so the
    law as built before amendment 9 is both off (`ground_perf` needs a ground line, so
    `ground_ahead` 0 turns it off too)."""
    assert (
        _digest9("with_cfg({ ground_ahead = 0, slip_pedals = 0 })") == _DIGEST9_AS_BUILT
    )
    assert _digest9("P") != _DIGEST9_AS_BUILT


# ---------------------------------------------------------------------------------------------
# Amendment 10 (plan 1.20): ground that asks for the performance end (D10-0 to D10-3), the pedals
# on the sideslip (D10-4, D10-5, D10-7). D10-6 is parked (U94), so (bm) is not written.
# ---------------------------------------------------------------------------------------------

# (bf) The functions alone.


def test_bf_the_climb_for_ground_is_routine_on_flat_and_falling_ground() -> None:
    """(bf), D10-1: on flat ground, on ground falling away and with no points, the climb the
    height plan may ask is the routine 8 m/s and the ground needs nothing: a goal is not
    terrain."""
    out = _run(
        """
local v = 200.0 / 3.6
local function c(pts)
    local a, w = L.ground_climb(pts, 100.0, v, P)
    return show(a) .. " " .. show(w)
end
print(c({ { 200, 100.0 }, { 600, 100.0 }, { 1000, 100.0 } }), c({ { 200, 90.0 }, { 1000, 20.0 } }),
    c({}))
"""
    )
    assert out == ["8.000000000", "0.000000000"] * 3


def test_bf_on_a_ramp_the_climb_is_the_steepest_rise_taken_2_s_early() -> None:
    """(bf), D10-1: a 10 % ramp at 200 km/h, points every 200 m to 1000 m: the ground needs the
    steepest rise from under him to a point, each point's time taken `terrain_lead_s` (2 s) early
    and never under `terrain_tau_min_s` (1 s): 20 m over 200 m is 3.6 s, less 2, so 12.5 m/s,
    at least the slope times the speed (5.6 m/s); the climb bound is that need itself."""
    out = _run(
        """
local v = 200.0 / 3.6
local pts = {}
for d = 200, 1000, 200 do pts[#pts + 1] = { d, 100.0 + 0.1 * d } end
local a, w = L.ground_climb(pts, 100.0, v, P)
print(show(a), show(w))
"""
    )
    climb, need = _nums(out)
    v = 200.0 / 3.6
    expected = max(0.1 * d / max(d / v - 2.0, 1.0) for d in range(200, 1001, 200))
    assert need == pytest.approx(expected)
    assert need >= 0.1 * v
    assert climb == pytest.approx(expected)


@pytest.mark.parametrize("bad", ["0/0", "1/0", "-1/0"], ids=["nan", "inf", "-inf"])
def test_bf_a_wall_meets_the_sane_ceiling_and_a_non_finite_input_the_routine_ends(
    bad: str,
) -> None:
    """(bf), D10-1, U95: a 300 m wall 100 m ahead needs 300 m/s; the bound stops at
    `climb_sane_max_mps` (25 m/s), a sane-values ceiling on a quotient, not a performance limit.
    A non-finite point, ground under him or speed, or a speed of 0, gives the routine 8 m/s and no
    need, never a number of its own; a non-finite speed, goal flown or time, or a time of 0, gives
    the routine slowing pace 0.8 m/s^2."""
    out = _run(
        f"""
local B = {bad}
local v = 200.0 / 3.6
local function c(...)
    local a, w = L.ground_climb(...)
    return show(a) .. " " .. show(w)
end
print(c({{ {{ 100, 400.0 }} }}, 100.0, v, P))
print(c({{ {{ B, 200.0 }} }}, 100.0, v, P), c({{ {{ 200, B }} }}, 100.0, v, P),
    c({{ {{ 200, 200.0 }} }}, B, v, P), c({{ {{ 200, 200.0 }} }}, 100.0, B, P),
    c({{ {{ 200, 200.0 }} }}, 100.0, 0.0, P))
print(show(L.slow_pace(B, 50.0, CFG)), show(L.slow_pace(70.0, B, CFG)),
    show(L.slow_pace(70.0, 50.0, with_cfg({{ ground_slow_time_s = B }}).one_law)),
    show(L.slow_pace(70.0, 50.0, with_cfg({{ ground_slow_time_s = 0.0 }}).one_law)))
"""
    )
    assert out[:2] == ["25.000000000", "300.000000000"]
    assert out[2:12] == ["8.000000000", "nil"] * 5
    assert out[12:] == ["0.800000000"] * 4


def test_bf_the_slowing_pace_follows_how_far_the_speed_is_above_the_goal_flown() -> (
    None
):
    """(bf), D10-2: (speed flown - goal flown) / `ground_slow_time_s` (10 s), between the routine
    0.8 and the performance 1.5 m/s^2: 5 m/s over gives 0.8, 12 m/s 1.2, 15 and 40 m/s 1.5, under
    the goal 0.8."""
    out = _run(
        """
for _, v in ipairs({ 55.0, 62.0, 65.0, 90.0, 45.0 }) do io.write(show(L.slow_pace(v, 50.0, CFG)), " ") end
print()
"""
    )
    assert _nums(out) == pytest.approx([0.8, 1.2, 1.5, 1.5, 0.8])


_BF_STEP = """
local function m(terrain)
    return measured_at({ v_g = 200.0 / 3.6, terrain = terrain })
end
local FLAT = { { -50.0, 100.0, 0.0 }, { 400.0, 100.0, 0.0 }, { 800.0, 100.0, 0.0 } }
local STEEP = { { -50.0, 100.0, 0.0 }, { 400.0, 800.0, 0.0 }, { 800.0, 1200.0, 0.0 } }
local function step(terrain, profile)
    local st = L.update(take(m(terrain), profile), 0.038, m(terrain), LIMITS, profile)
    print(tostring(st.ground_slowing), show(st.dbg_slow_pace), show(st.dbg_climb_top),
        show(st.speed_goal_flown_mps * 3.6))
end
"""


def test_bf_the_pace_leaves_its_routine_end_only_while_ground_slows_the_goal_flown() -> (
    None
):
    """(bf), D10-2, D10-1 in a step: on flat ground the slowing pace is the routine 0.8 m/s^2 and
    the climb bound the routine 8 m/s, nothing slowed; on ground climbing 700 m in 400 m the speed
    goal flown comes down to 135 km/h (`best_climb_kmh`; 100 km/h before amendment 12a), under the
    200 km/h flown, so the pace goes to its performance end (18.1 m/s over, 1.5) and the climb
    bound to the ceiling. With `ground_perf` 0 neither is computed (the law of 1.19)."""
    out = _run(
        _BF_STEP
        + """
step(FLAT, P)
step(STEEP, P)
step(STEEP, with_cfg({ ground_perf = 0 }))
"""
    )
    assert out[0:4] == ["false", "0.800000000", "8.000000000", "200.000000000"]
    assert out[4:8] == ["true", "1.500000000", "25.000000000", "135.000000000"]
    assert out[8:12] == ["false", "nil", "nil", "135.000000000"]


def test_bf_a_hill_sweeping_in_moves_the_climb_and_the_pace_without_an_edge() -> None:
    """(bf): a 60 m hill swept from 1000 m to 1 m, 1 m at a time, at 200 km/h: the climb bound
    moves at most 0.2 m/s per metre (its steepest, just before it meets the 25 m/s ceiling at 2.4 s,
    is 60 / 2.4^2 / 55.6 = 0.19), and the slowing pace, from the speed goal flown the hill sets,
    at most 0.03 m/s^2 per metre (the speed allowed moves at most 1 km/h per metre, (ax), over
    10 s)."""
    out = _run(
        """
local v = 200.0 / 3.6
local prev, worst = nil, { 0.0, 0.0 }
for d = 1000, 1, -1 do
    local pts = { { d, 160.0 } }
    local climb = L.ground_climb(pts, 100.0, v, P)
    local allowed = L.speed_allowed(pts, 150.0, v, 45.0, 0.6, P)
    local flown = L.speed_for_ground(v, allowed, 100.0 / 3.6)
    local cur = { climb, L.slow_pace(v, flown, CFG) }
    if prev ~= nil then
        for i = 1, 2 do worst[i] = math.max(worst[i], math.abs(cur[i] - prev[i])) end
    end
    prev = cur
end
print(show(worst[1]), show(worst[2]))
"""
    )
    climb, pace = _nums(out)
    assert climb <= 0.2
    assert pace <= 0.03


# (bg) Card 8b row 10's ground, recorded, with a toy that lends height as it slows; (bj) the return.

_C8B = "C8B = pw(T.CARD8B_ROW10)\n"
# Card 8b row 10 (1.20 (1)): 250 km/h, "altitude 60", from t 262 s, 129.3 m over the ground
# (522.6 m less 393.3 m) and sinking 2.7 m/s; the crest at 4502 m, the final rise from 3600 m.
_BG_PLANT = (
    "{ ground = C8B, v_kmh = 250, c = 0.3, h_m = 129.3, w_mps = -2.7, lend = 1.0 }"
)
_BG_CACHE: dict[str, list[dict[str, str]]] = {}


def _bg() -> list[dict[str, str]]:
    """The two (bg) runs, `ground_perf` 0 then on, shared by (bg) and (bj)."""
    if "rows" not in _BG_CACHE:
        _BG_CACHE["rows"] = _ground9(
            _C8B
            + f"g9({_BG_PLANT}, 60, 90, with_cfg({{ ground_perf = 0 }}), 4502, 3600)\n"
            + f"g9({_BG_PLANT}, 60, 90, P, 4502, 3600)\n"
        )
    return _BG_CACHE["rows"]


def test_bg_card_8bs_ground_is_climbed_with_the_performance_end() -> None:
    """(bg), D10-1 to D10-3 on the ground card 8b flew (toy, sanity only). Counterfactual first,
    `ground_perf` 0: under 25 m (flown 13 m; toy 2.8 m), so the toy shows the fault. On: never
    under 40 m (bench 48 m; toy 48.5 m), never slower than 135 km/h (amendment 12a, 1.22 (11):
    was 100 km/h; toy 188 km/h) nor a speed goal flown under 135 km/h, the
    collective never faster than 0.4 /s, control left never under 0.4 (toy 0.69), the nose inside
    +-20 deg (toy -13.1 to +4.6) and never asked faster than 6 deg/s (toy 3.5), the wanted upward
    acceleration never changing by more than 2.2 m/s^2 in 1 s with no need bound (toy 1.39: the
    plan and the floor no longer fight); and both values left their routine ends (climb bound
    above 8 m/s for 53 s, slowing pace above 0.8 m/s^2 for 12 s). The rotor RPM is the next test."""
    off, on = _bg()
    assert off["handback"] == on["handback"] == "nil"
    assert _f(off, "lo") < 25.0, off
    assert _f(on, "lo") >= 40.0, on
    assert _f(on, "vmin") >= 135.0, on
    assert _f(on, "flown_min") >= 135.0 - 1e-9, on
    assert _f(on, "c_rate") <= 0.4 + 1e-9, on
    assert _f(on, "left_min") >= 0.4, on
    assert -20.0 <= _f(on, "th_lo") and _f(on, "th_hi") <= 20.0, on
    assert _f(on, "thd_max") <= 6.0 + 1e-9, on
    assert _f(on, "au_jump") <= _A_U_STEP, on
    assert _f(on, "perf_h_s") > 0.0 and _f(on, "perf_v_s") > 0.0, on
    assert _f(on, "pace_max") <= 1.5 + 1e-9, on
    assert on["bad"] == "false"


@pytest.mark.xfail(
    strict=True,
    reason=(
        "toy 87.92 % on card 8b's ground with amendment 10 (88.0008 % with `ground_perf` 0, which"
        " goes to 2.8 m): the collective reaches its stop, where the toy's rotor settles at 87 %,"
        " and the existing rotor RPM line (zero at 88 % 1 s ahead) stops it 0.08 % under, as on"
        " amendment 9's ridges. Untuned; implementation-stage1.md, amendment 10."
    ),
)
def test_bg_the_rotor_rpm_never_under_88_percent() -> None:
    """(bg): rotor RPM never under 88 % on card 8b's ground with amendment 10."""
    _, on = _bg()
    assert _f(on, "rpm_min") >= 88.0, on


def test_bj_after_the_crest_the_speed_returns_at_the_routine_pace() -> None:
    """(bj), U97 ("When safe, come back the the earlier style"): after the crest of (bg) the
    commanded 250 km/h is back within 60 s (toy 10.8 s) and before the run ends, the speed plan
    never speeds up faster than the routine 0.8 m/s^2, and the height plan does not start down on
    the final rise before the crest (its lowest rate there +0.74 m/s on the toy). The return is
    the falling need itself: nothing is stored."""
    _, on = _bg()
    assert on["t_top"] != "nil", on
    assert _f(on, "t_slow") - _f(on, "t_top") <= 60.0, on
    assert _f(on, "t_slow") < 89.0, on
    assert _f(on, "spd_up") <= 0.8 + 1e-9, on
    assert _f(on, "rise_v_min") > -0.5, on


# (bh) A goal is not terrain.

_BH = """
local function cmds(profile)
    local out, top, seen = {}, true, false
    T.run_case(L, S, profile, { v_kmh = 150, c = 0.0, h_m = 200.0 }, function(st, p)
        st.alt_goal_m = p.h + 300.0
        st.speed_goal_mps = 250.0 / 3.6
        return st
    end, 120.0, function(p, st, cmd)
        if p.steps == 1500 then st.speed_goal_mps = 150.0 / 3.6 end
        out[#out + 1] = string.format("%.17g %.17g %.17g %.17g", cmd.s, cmd.l, cmd.c, cmd.d)
        if st.dbg_climb_top ~= nil then
            seen = true
            top = top and st.dbg_climb_top == P.routine_climb_rate_mps and not st.ground_slowing
        end
    end)
    return table.concat(out, ";"), seen, top
end
local a, seen_a, top_a = cmds(P)
local b, seen_b = cmds(with_cfg({ ground_perf = 0 }))
print(tostring(a == b), tostring(seen_a), tostring(top_a), tostring(seen_b), #a)
"""


def test_bh_a_commanded_climb_and_speed_change_over_flat_ground_move_nothing() -> None:
    """(bh): a commanded 300 m climb and 150 -> 250 -> 150 km/h over flat ground (the sea, where
    the toy hands a ground line) write, step for step, with `ground_perf` on what they write with
    it off; and on, the climb bound was computed every step and stood at the routine 8 m/s and
    nothing was slowed for ground (so the identity is not the code not running)."""
    out = _run(_BH)
    assert out[:4] == ["true", "true", "true", "false"]
    assert int(out[4]) > 10000


_BH_CASES = tuple(
    case.replace("ground_ahead = G", "ground_perf = G") for case in _BC_CASES
)


def test_bh_no_existing_height_case_moves_with_the_performance_end_in() -> None:
    """(bh): every height case of (aj) to (am) and (y) over the sea (`_BC_CASES`) reads exactly what
    it reads with `ground_perf` 0. Of the amendment 9 tests, only those over hills and flanks
    moved ((ba), (bb); recorded in implementation-stage1.md, amendment 10); the flat and rolling
    ones read what they read."""
    calls = "\n".join(_BH_CASES)
    on = _height6("G = 1\n" + calls)
    off = _height6("G = 0\n" + calls)
    assert len(on) == len(off) == len(_BH_CASES)
    assert on == off


# The digest of `_DIGEST9`'s scenario (`G`, `P`) on the law of 1.19 (c013d6ff's law, profile and
# toy, written to scratch copies and run through this file's own `_PREAMBLE` with their three
# paths replaced; luajit, 2026-12-07).
# Re-recorded 2026-12-07 with the card 9 fix (D9-6's set-height line no longer reads a goal above
# him as ground; test (bp)): the scenario commands "altitude 150" from 100 m at step 1000, which
# the law of 1.19 slowed for (was be4f588940ab10b8edd06edeb8e9d8fbb84938f72108d755b21cc0700bb1945d).
# With that command and its reversal taken out of the scenario the law before and after the fix
# write the same digest, so nothing else moved.
_DIGEST9_LAW_119 = "64416d791bcbd41d79f44b50a734a986af8249e41af22e8f37f03a633c488094"


def test_bh_with_both_switches_0_the_law_of_1_19_bit_for_bit() -> None:
    """(bh): with `ground_perf` and `slip_pedals` 0, over ground with a ridge, a speed change, a
    turn and a height change reversed in the climb, the law writes what the law of 1.19 wrote, bit
    for bit; the pedals' switch alone, or both on, write something else."""
    assert (
        _digest9("with_cfg({ ground_perf = 0, slip_pedals = 0 })") == _DIGEST9_LAW_119
    )
    assert _digest9("with_cfg({ ground_perf = 0 })") != _DIGEST9_LAW_119
    assert _digest9("P") != _DIGEST9_LAW_119


# (bi) A deceleration the ground asks for is not taken away when lift is short (D10-3).

_BI = """
local function m()
    return measured_at({ v_g = 200.0 / 3.6, h_m = 30.0, asl_m = 130.0, w_mps = -2.0,
        terrain = { { -50.0, 100.0, 0.0 }, { 400.0, 800.0, 0.0 }, { 800.0, 1200.0, 0.0 } } },
        { rpm = 86.0 })
end
-- One step on a flank, the floor's need bound and the rotor RPM line asking the collective down
-- (lift short), from a state `set` prepares.
local function one(profile, set)
    local st = take(m(), profile)
    set(st)
    st = L.update(st, 0.038, m(), LIMITS, profile)
    print(tostring(st.ground_slowing), tostring(st.terrain_binding or st.floor_binding),
        show(st.dbg_share_k), show(st.dbg_a_f_want), show(st.dbg_a_f), show(st.turn_share))
end
local function slowing(st)
    st.slack = { f = 0.0, r = 0.0, u = 0.0 }
    st.ref_spd = { x = 200.0 / 3.6, v = -0.5, a = 0.0 }
end
local function speed_up(st)
    st.slack = { f = 1.0, r = 0.0, u = 0.0 }
    st.ref_spd = { x = 200.0 / 3.6 + 5.0, v = 0.0, a = 0.0 }
end
local function turning(st)
    slowing(st)
    st.slack.r = 1.0
    st.heading_goal_deg = 70.0
    st.ref_hdg = { x = 20.0, v = 0.0, a = 0.0 }
end
one(P, slowing)
one(with_cfg({ ground_perf = 0 }), slowing)
one(P, speed_up)
one(P, turning)
"""


def test_bi_a_slowing_for_ground_is_kept_when_lift_is_short() -> None:
    """(bi), D10-3: on a flank with the floor's need bound and the collective's line asking it
    down, the sharing takes its full share (k 1), and the wanted deceleration after the sharing
    equals the one before it; with `ground_perf` 0 (the counterfactual) part of it is taken (the
    slack moving toward 1). A wanted speed-up in the same state still gives all of it, and a turn
    still gives (the sharing leaves less of the turn)."""
    out = _run(_BI)
    rows = [out[i : i + 6] for i in range(0, len(out), 6)]
    assert len(rows) == 4
    on, off, up, turn = rows
    assert on[:2] == ["true", "true"] and _num(on[2]) == 1.0
    want, after = _nums(on[3:5])
    assert want < 0.0 and after == want
    assert off[:2] == ["false", "true"] and _num(off[2]) == 1.0
    want_off, after_off = _nums(off[3:5])
    assert want_off < 0.0 and after_off > want_off
    want_up, after_up = _nums(up[3:5])
    assert up[0] == "true" and want_up > 0.0 and after_up == 0.0
    want_t, after_t, share_t = _nums(turn[3:6])
    assert turn[0] == "true" and want_t < 0.0 and after_t == want_t and share_t < 1.0


# (bk) Ground beyond him (U93).

_BK = """
F45 = pw({ { 0, 0 }, { 2000, 0 }, { 5000, 1350 }, { 8000, 1350 } })
F70 = pw({ { 0, 0 }, { 2000, 0 }, { 4000, 1400 }, { 8000, 1400 } })
g9({ ground = F45, v_kmh = 150, c = 0.0, h_m = 50 }, 50, 220, P, 5000)
g9({ ground = F70, v_kmh = 150, c = 0.0, h_m = 50 }, 50, 160, P, 4000)
"""


def test_bk_ground_beyond_him_is_flown_as_u93_says() -> None:
    """(bk), U93 and U102: a 45 % flank at 150 km/h, "altitude 50": the speed goal flown stops at
    135 km/h exactly (`best_climb_kmh`; 100 km/h before amendment 12a), control left never under
    0.4, nothing non-finite, nothing handed back. Before amendment 12a the toy, whose climb does not
    fall with speed, climbed the 45 % flank at 100 km/h (lowest 49.4 m); at 135 km/h it goes into
    the ground (toy -209 m), which is U102 ("Very steep terrain avoidance remains Players
    responsibility"). A 70 % flank (19 m/s at 100 km/h) pins the rest: under the floor and into
    the ground (toy -305 m), flown as U93 says (the speed at the bound, the climb bound at its
    ceiling), not prevented and not handed back. The rotor RPM is in the next test."""
    f45, f70 = _ground9(_BK)
    for row in (f45, f70):
        assert row["handback"] == "nil", row
        assert _f(row, "flown_min") == pytest.approx(135.0, abs=1e-9), row
        assert _f(row, "left_min") >= 0.4, row
        assert row["bad"] == "false", row
    assert _f(f70, "lo") < 45.0, f70
    assert _f(f70, "top_max") == pytest.approx(25.0), f70


@pytest.mark.xfail(
    strict=True,
    reason=(
        "toy 87.93 % on the 45 % flank (amendment 9's 87 % at the collective's stop; the rotor"
        " RPM line stops it 0.07 % under, as on amendment 9's ridges and (bg)). Untuned."
    ),
)
def test_bk_the_rotor_rpm_never_under_88_percent() -> None:
    """(bk): rotor RPM never under 88 % on the 45 % flank."""
    f45, _ = _ground9(_BK)
    assert _f(f45, "rpm_min") >= 88.0, f45


# (bp) A commanded climb is not ground (card 9, 2026-12-07; D9-6's set-height line).

_BP = """
SEA = function(x, z) return 0.0 end
-- The toy over `ground` at `from` m above it and `v_kmh`; from 10 s the AGL goal is `to`.
-- Prints the lowest speed goal flown and speed (km/h), whether ground ever slowed the goal
-- flown, whether D9-6 ever gave a bound, the lowest and last height above ground, the hand-back.
function climb(ground, v_kmh, from, to, dur)
    local flown_min, v_min, slowed, bound, lo, last = math.huge, math.huge, false, false, math.huge
    local r = T.run_case(L, S, P, { ground = ground, v_kmh = v_kmh, c = 0.0, h_m = from },
        function(st, p) st.alt_goal_m = from; return st end, dur,
        function(p, st, cmd)
            if p.t >= 10.0 then st.alt_goal_m = to end
            flown_min = math.min(flown_min, st.speed_goal_flown_mps * 3.6)
            v_min = math.min(v_min, p.V * 3.6)
            lo, last = math.min(lo, T.agl(p)), T.agl(p)
            slowed = slowed or st.ground_slowing
            bound = bound or st.dbg_v_allow ~= nil
        end)
    print(show(flown_min), show(v_min), tostring(slowed), tostring(bound), show(lo), show(last),
        tostring(r.handback))
end
"""


def _climbs(calls: str) -> list[list[str]]:
    out = _run(_GROUND9 + _BP + calls)
    assert len(out) % 7 == 0
    return [out[i : i + 7] for i in range(0, len(out), 7)]


@pytest.mark.parametrize(
    ("v_kmh", "start", "goal", "dur"),
    [
        (250, 300, 900, 100),  # card 9 row 3: 250 -> 100 km/h before the fix
        (200, 300, 900, 100),
        (140, 300, 900, 100),
        (200, 50, 80, 60),  # card 8 row 2, the small case: 175 km/h before the fix
        (250, 900, 300, 100),  # a descent never had a bound
    ],
)
def test_bp_a_commanded_height_change_over_the_sea_slows_nothing(
    v_kmh: int, start: int, goal: int, dur: int
) -> None:
    """(bp), "a goal is not terrain": over flat ground at 0 m, with the grid relayed as in
    flight, a commanded height change leaves the speed goal flown at the commanded speed on every
    step, D9-6 gives no bound at all, and the height is reached. Before the fix the set-height
    line read (set height less 10 %) - (his height) as ground to climb: "altitude 900" from 300 m
    at 250 km/h brought the goal flown to 100 km/h (card 9, t 1758 s)."""
    ((flown_min, v_min, slowed, bound, _lo, last, handback),) = _climbs(
        f"climb(SEA, {v_kmh}, {start}, {goal}, {dur})"
    )
    assert float(flown_min) == pytest.approx(v_kmh, abs=1e-9)
    assert (slowed, bound, handback) == ("false", "false", "nil")
    assert float(v_min) > v_kmh - 2.0
    assert float(last) == pytest.approx(goal, abs=2.0)


def test_bp_real_ground_met_in_a_commanded_climb_still_slows() -> None:
    """(bp), D9-6's purpose kept: "altitude 300" from 50 m at 250 km/h into (bb)'s 15 % flank
    (steeper than the 8 m/s climb at that speed) still brings the speed goal flown down, for the
    ground's own rise, and he is never under the height he started with."""
    ((flown_min, _v_min, slowed, bound, lo, _last, handback),) = _climbs(
        "climb(FLANK15, 250, 50, 300, 120)"
    )
    assert 100.0 <= float(flown_min) < 200.0
    assert (slowed, bound, handback) == ("true", "true", "nil")
    assert float(lo) > 49.0


# (bl) The pedals on the sideslip: the nose through a collective cycle, and turns.

_CYC10 = """
-- The toy's pedal-moved nose at `v_kmh` resting where the law's function says, the ball of 1.20
-- (2b) (`k_ball` ball per deg, `ball_c` ball per 1.0 of collective; nil keeps `T.YAW_FIT`'s), the
-- aircraft's pedal per collective `kap` (nil: `T.YAW_FIT`'s), heading held, the height goal
-- stepping 40 m up and back every 10 s for 80 s (the collective cycling about +-0.5, a 1.0
-- movement inside 10 s: card 8 flew 0.6 to 1.3). Prints the nose's largest distance from the
-- heading, its largest movement inside any 10 s, the collective's range from 5 s, the ball's
-- largest offset, the pedals' largest position either way, any hand-back, and how far the trim
-- of the sideslip at rest ranged ((bo), 1.20 (8d)).
function cyc(v_kmh, profile, kb, bc, kap)
    local y = {}
    for k, v in pairs(T.YAW_FIT[v_kmh]) do y[k] = v end
    y.rest_of = function(v) local s = math.max(v, 150.0); return 256000.0 / (s * s) - 4.3 end
    if kb ~= nil then y.k_ball = kb end
    if kap ~= nil then y.kap = kap end
    y.ball_c = bc
    local c0 = ({ [150] = 0.0, [200] = 0.0, [250] = 0.3 })[v_kmh]
    local wrap = function(a) return (a + 180.0) % 360.0 - 180.0 end
    local h0, goal, hist = nil, nil, {}
    local worst, swing, c_lo, c_hi, ball, d_abs = 0.0, 0.0, math.huge, -math.huge, 0.0, 0.0
    local t_lo, t_hi = math.huge, -math.huge
    local r = T.run_case(L, S, profile, { v_kmh = v_kmh, c = c0, h_m = 500.0, yaw = y },
        function(st, p)
            goal, h0 = p.yaw.psi, p.h
            return st
        end, 80.0, function(p, st, cmd)
            st.alt_goal_m = h0 + ((math.floor(p.t / 10.0) % 2 == 1) and 40.0 or 0.0)
            local e = wrap(p.yaw.psi - goal)
            worst = math.max(worst, math.abs(e))
            hist[#hist + 1] = { p.t, e }
            local lo, hi = math.huge, -math.huge
            for i = #hist, 1, -1 do
                if p.t - hist[i][1] > 10.0 then break end
                lo, hi = math.min(lo, hist[i][2]), math.max(hi, hist[i][2])
            end
            swing = math.max(swing, hi - lo)
            if p.t > 5.0 then c_lo, c_hi = math.min(c_lo, p.ck.c), math.max(c_hi, p.ck.c) end
            local m = T.measured(p, S.new(), P)
            ball = math.max(ball, math.abs(m.ball - P.ball_centre))
            d_abs = math.max(d_abs, math.abs(cmd.d))
            t_lo, t_hi = math.min(t_lo, st.beta_trim), math.max(t_hi, st.beta_trim)
        end)
    io.write("worst=", show(worst), " swing=", show(swing), " c_lo=", show(c_lo), " c_hi=",
        show(c_hi), " ball=", show(ball), " d_abs=", show(d_abs), " handback=",
        tostring(r.handback), " trim_range=", show(t_hi - t_lo), "\\n")
end
OFF10 = with_cfg({ slip_pedals = 0 })
"""


def _cyc10(calls: str) -> list[dict[str, str]]:
    """Runs `_CYC10` and then `calls`; one dict per `cyc(...)` called."""
    rows: list[dict[str, str]] = []
    for token in _run(_CYC10 + calls):
        key, value = token.split("=", 1)
        if key == "worst":
            rows.append({})
        rows[-1][key] = value
    return rows


def test_bl_at_150_the_nose_holds_through_the_collective() -> None:
    """(bl), D10-4, D10-5: at 150 km/h with the ball of card 8 (0.0082 per deg, centring 7.1 deg
    further left per 1.0 of collective) the nose moves more than 4 deg inside 10 s as built
    (`slip_pedals` 0; toy 4.25 deg), or the toy does not show the fault; with the amendment at
    most 3 deg and never more than 3 deg off its heading (toy 0.54 and 0.27 deg). The pedals never
    reach a stop."""
    off, on = _cyc10("cyc(150, OFF10, 0.0082, 0.058)\ncyc(150, P, 0.0082, 0.058)\n")
    assert off["handback"] == on["handback"] == "nil"
    assert _f(off, "swing") > 4.0, off
    assert _f(on, "swing") <= 3.0 and _f(on, "worst") <= 3.0, on
    assert _f(on, "c_hi") - _f(on, "c_lo") >= 0.6, on
    assert _f(on, "d_abs") < 0.678, on


def test_bl_at_200_at_most_3_deg_and_no_worse_than_as_built() -> None:
    """(bl): at 200 km/h (the ball 2.2 deg per 1.0 of collective) at most 3 deg inside 10 s and no
    worse than as built (toy 0.95 against 1.82 deg)."""
    off, on = _cyc10("cyc(200, OFF10, nil, 0.048)\ncyc(200, P, nil, 0.048)\n")
    assert off["handback"] == on["handback"] == "nil"
    assert _f(on, "swing") <= 3.0, on
    assert _f(on, "swing") <= _f(off, "swing"), (on, off)


def test_bl_at_250_at_most_3_deg() -> None:
    """(bl): at 250 km/h (no collective in the ball) at most 3 deg inside 10 s, on the toy as
    fitted to card 1 and on the toy with card 8's pedal per collective; with card 8's ratio (0.43,
    measured at rest), no worse than as built (toy 0.31 against 2.33 deg). The toy as fitted to
    card 1 is the next test."""
    off, on, off8, on8 = _cyc10(
        "cyc(250, OFF10)\ncyc(250, P)\ncyc(250, OFF10, nil, nil, 0.43)\n"
        "cyc(250, P, nil, nil, 0.43)\n"
    )
    for row in (off, on, off8, on8):
        assert row["handback"] == "nil", row
    assert _f(on, "swing") <= 3.0 and _f(on8, "swing") <= 3.0, (on, on8)
    assert _f(on8, "swing") <= _f(off8, "swing"), (on8, off8)


@pytest.mark.xfail(
    strict=True,
    reason=(
        "toy 1.47 deg with the amendment against 0.26 deg as built at 250 km/h: the toy's nose was"
        " fitted to card 1 with 0.50 of pedal per 1.0 of collective (`T.YAW_FIT[250].kap`), which"
        " the old table matched exactly, and D10-4 puts in card 8's 0.45 (measured at rest 0.43);"
        " with the toy at 0.43 the amendment reads 0.31 against 2.33 deg. Untuned; for the card."
    ),
)
def test_bl_at_250_no_worse_than_as_built_on_the_toy_fitted_to_card_1() -> None:
    """(bl): at 250 km/h, no worse than as built, on the toy as fitted to card 1."""
    off, on = _cyc10("cyc(250, OFF10)\ncyc(250, P)\n")
    assert _f(on, "swing") <= _f(off, "swing"), (on, off)


_SLIP = """
-- 200 km/h, wings level, the nose still, 5.1 deg of sideslip and the ball 0.05 off its centre:
-- the take has the ball out, so the trim starts at 0 and the sideslip off rest is about 3 deg.
-- The ball is held constant, so D10-8 reads it as standing still and the trim stays put (1.20
-- (8d)); a live ball 0.05 off would move the trim under the pedal terms this case reads.
local function m(over)
    local base = { sideslip_deg = 5.1, sideslip_valid = true, ball = P.ball_centre + 0.05 }
    for k, v in pairs(over or {}) do base[k] = v end
    return measured_at(base)
end
local function report(st, before)
    print(show(st.dbg_slip_dd), show(st.dbg_ball_dd), show(st.slip_p), show(before),
        show(st.beta_rest))
end
local st = take(m())
local p0 = st.slip_p
st = L.update(st, 0.038, m(), LIMITS, P)
report(st, p0)
local p1 = st.slip_p
local fast = with_cfg({ k_slip_pedal_p = 0.03 })
st = L.update(st, 0.038, m(), LIMITS, fast)
report(st, p1)
local p2 = st.slip_p
st = L.update(st, 0.038, m({ sideslip_valid = false }), LIMITS, fast)
report(st, p2)
local off = with_cfg({ slip_pedals = 0 })
local so = L.update(take(m(), off), 0.038, m(), LIMITS, off)
report(so, nil)
-- The movement reaches the pedals: the same first step with `k_slip_pedal` doubled.
local twice = with_cfg({ k_slip_pedal = 2.0 * CFG.k_slip_pedal })
local a = L.update(take(m()), 0.038, m(), LIMITS, P)
local b = L.update(take(m(), twice), 0.038, m(), LIMITS, twice)
print(show(b.dbg_dd - a.dbg_dd), show(b.dbg_slip_dd - a.dbg_slip_dd), show(b.cmd.d - a.cmd.d), "nil", "nil")
"""


def test_bl_the_pedals_close_on_the_sideslip_off_rest_in_degrees() -> None:
    """(bl), D10-5 and its Co-moving Fields rows: with about 3 deg of sideslip off rest (a take
    with the ball out) the sideslip pedal at the take is `k_slip_pedal_p` x the offset, so the
    first step adds only `k_slip_pedal` x the offset x dt (right pedal; plan domain, + left, so
    negative) and nothing from the ball, though it is 0.05 off; `k_slip_pedal_p` doubled in flight
    is taken off by movement at the pedals' 0.8 /s, never as a step; with the sideslip missing the
    sideslip pedal holds and the ball's term acts. With `slip_pedals` 0 the pedals follow the ball
    as built (0.3 /s per 1.0 of ball) and there is no sideslip pedal."""
    out = _nums_or_nil(_run(_SLIP))
    rows = [out[i : i + 5] for i in range(0, len(out), 5)]
    dt = 0.038
    slip1, ball1, p1, p0, rest1 = rows[0]
    assert None not in (slip1, ball1, p1, p0, rest1)
    assert isinstance(rest1, float) and isinstance(p0, float)
    offset = 5.1 - rest1
    assert 2.5 < offset < 3.5
    assert p0 == pytest.approx(0.015 * offset, abs=1e-9)
    assert p1 == pytest.approx(p0, abs=1e-9)
    assert slip1 == pytest.approx(-dt * 0.012 * offset, abs=1e-9)
    assert ball1 == 0.0
    slip2, ball2, p2, p1b, _ = rows[1]
    assert isinstance(p2, float) and isinstance(p1b, float)
    assert p1b == pytest.approx(p1)
    assert p2 - p1b == pytest.approx(0.8 * dt, abs=1e-9)
    assert slip2 == pytest.approx(-dt * 0.012 * offset - 0.8 * dt, abs=1e-6)
    assert ball2 == 0.0
    slip3, ball3, p3, p2b, _ = rows[2]
    assert p3 == p2b and slip3 == 0.0
    assert ball3 == pytest.approx(-dt * 0.3 * 0.05, abs=1e-9)
    slip_off, ball_off, p_off, _, _ = rows[3]
    assert p_off is None and slip_off == 0.0
    assert ball_off == pytest.approx(-dt * 0.3 * 0.05, abs=1e-9)
    # The movement reaches the pedals' command (the roll row sees the pedal, so the solve moves the
    # collective and with it the expected pedal: 4.7e-6 here).
    d_dd, d_slip, d_cmd, _, _ = rows[4]
    assert isinstance(d_slip, float) and d_slip == pytest.approx(-dt * 0.012 * offset)
    assert d_dd == pytest.approx(d_slip, abs=1e-5)
    assert d_cmd == pytest.approx(d_slip, abs=1e-5)


def _nums_or_nil(tokens: list[str]) -> list[float | None]:
    return [_num(token) for token in tokens]


@pytest.mark.parametrize(("v_kmh", "turn", "limit"), _TURNS5)
def test_bl_turns_with_the_pedals_on_the_sideslip(
    v_kmh: int, turn: float, limit: float
) -> None:
    """(bl), Risks ("D10-5 changes the pedals in turns, and the bench has no turn"): amendment 5's
    turns at 150, 200 and 250 km/h, each way, limits 30 and 40 deg, on the pedal-moved nose: the
    nose no more than 1 deg further past the goal than as built (`slip_pedals` 0; toy at most
    +0.19 deg), and the pedals never on a stop (the learnt stop's seed, 0.678; toy at most
    0.63)."""
    on = _turn5(v_kmh, turn, limit)
    off = _turn5(v_kmh, turn, limit, profile="with_cfg({ slip_pedals = 0 })")
    assert on["handback"] == off["handback"] == "nil"
    nose_on, nose_off, d_abs = on["nose"], off["nose"], on["d_abs"]
    assert isinstance(nose_on, float) and isinstance(nose_off, float)
    assert nose_on <= nose_off + 1.0, (on, off)
    assert isinstance(d_abs, float) and d_abs < 0.678, on


# (bn) The ball teaches the sideslip at rest in level flight only (D10-7).

_BN = """
-- 130 steps at 200 km/h with 4 deg of sideslip and the ball centred, the trim set to 1 deg after
-- the 30th (the function gives 2.1 deg, so the trim's target is 1.9 deg; the 30 steps let a
-- collective movement's lag settle); `w` the vertical speed, `dc` the collective's movement per
-- step. The ball is live (1.20 (8d)). Prints the trim at the end.
local function run(profile, w, dc)
    local function m(c, i)
        return live_ball(measured_at({ sideslip_deg = 4.0, sideslip_valid = true, w_mps = w },
            { ctl = { pitch = 0.05, roll = -0.02, collective = -c, pedals = 0.10 } }), i)
    end
    local c = 0.40
    local st = take(m(c, 0), profile)
    for i = 1, 130 do
        if i == 31 then st.beta_trim = 1.0 end
        c = c + dc
        st = L.update(st, 0.038, m(c, i), LIMITS, profile)
    end
    return show(st.beta_trim)
end
local OFF = with_cfg({ slip_pedals = 0 })
print(run(P, 5.0, 0.0), run(OFF, 5.0, 0.0), run(P, 0.0, 0.002), run(OFF, 0.0, 0.002), run(P, 0.0, 0.0))
"""


def test_bn_the_trim_learns_in_level_flight_only() -> None:
    """(bn), D10-7, U96 (a): with the ball centred, in a steady 5 m/s climb the trim does not move
    (as built it does), nor with the collective moving 0.05 /s (its lagged value 0.013 behind,
    over `beta_rest_c_still` 0.01; as built it moves), and in level flight with the collective
    still it learns as before (the ball centred, so D10-8's target is the sideslip, and 0.9 deg
    off over 5 s asks 0.18 deg/s, under the 0.5 deg/s bound). That the trim learns in closed
    loop with the pedals on the sideslip is (ap) and (aq)."""
    climb, climb_off, moving, moving_off, level = _nums(_run(_BN))
    assert climb == 1.0
    assert moving == 1.0
    assert climb_off > 1.05 and moving_off > 1.05
    assert level > 1.05
    assert level == pytest.approx(climb_off)


# ---------------------------------------------------------------------------------------------
# Amendment 10a (plan 1.20 (8), D10-8): the trim learns from the ball's offset in degrees
# ---------------------------------------------------------------------------------------------

# (bo) The ball's offset, turned into degrees, says where the ball would centre.

_BO_STEP = """
-- 200 km/h, the sideslip at the function's rest and the ball 0.02 above its centre, so the take
-- has the ball out (the trim 0) and the only thing to learn is the ball's offset. One step with
-- the ball live, then two more; prints the trim's first step and the pedal command after the third.
local fn = L.beta_rest_fn(200.0, CFG)
local base = measured_at({ sideslip_deg = fn, sideslip_valid = true, ball = P.ball_centre + 0.02 })
local function run(profile)
    local st = take(base, profile)
    local trim0 = st.beta_trim
    st = L.update(st, 0.038, live_ball(base, 1), LIMITS, profile)
    local first = st.beta_trim - trim0
    for i = 2, 3 do st = L.update(st, 0.038, live_ball(base, i), LIMITS, profile) end
    return first, st.cmd.d
end
local t_on, d_on = run(P)
local t_half, d_half = run(with_cfg({ ball_per_deg_k = CFG.ball_per_deg_k / 2.0 }))
local t_off, d_off = run(with_cfg({ ball_per_deg_k = 0.0 }))
print(show(CFG.ball_per_deg_k), show(L.ball_per_deg(200.0, CFG)), show(t_on), show(t_half),
    show(t_off), show(d_on - d_off), show(d_half - d_off))
"""


def test_bo_one_step_moves_the_trim_by_the_ball_in_degrees_and_reaches_the_pedals() -> (
    None
):
    """(bo) (1), 1.20 (8b), (8c): one step with a live ball 0.02 above its centre at 200 km/h
    moves the trim down by 0.02 / g x 0.038 s / 5 s, g = 5.8e-7 x 200^2 ball per deg; with twice
    the degrees per ball (`ball_per_deg_k` halved) twice as far; with `ball_per_deg_k` 0 (the
    learner of amendment 10, whose gate the ball 0.02 off shuts) not at all. Read from the trim
    and from the pedal command two steps on, against `ball_per_deg_k` 0: right pedal (plan
    domain, + left, so negative), twice as much with twice the degrees. A field the law computes
    is not a term that reaches the command until the command shows it. Bench: -0.00655 and
    -0.01310 deg; -0.000189 and -0.000377 of pedal."""
    k, g, t_on, t_half, t_off, d_on, d_half = _nums(_run(_BO_STEP))
    assert k == 5.8e-7
    assert g == pytest.approx(5.8e-7 * 200.0**2)
    assert t_on == pytest.approx(-0.02 / g * 0.038 / 5.0, rel=1e-6)
    assert t_half == pytest.approx(2.0 * t_on, rel=1e-6)
    assert t_off == 0.0
    assert d_on < 0.0
    assert d_half == pytest.approx(2.0 * d_on, rel=0.02)


def test_bo_the_trace_carries_the_ball_in_degrees_while_it_teaches() -> None:
    """(bo), 1.20 (8d): `ol_ball_deg` is the ball's offset in degrees on a step D10-8 learns from
    it (0.02 / 0.0232 at 200 km/h), and nil on a step it does not (the ball standing still)."""
    out = _run(
        """
local base = measured_at({ sideslip_deg = L.beta_rest_fn(200.0, CFG), sideslip_valid = true,
    ball = P.ball_centre + 0.02 })
local st = L.update(take(base), 0.038, live_ball(base, 1), LIMITS, P)
local still = L.update(take(base), 0.038, base, LIMITS, P)
for _, s in ipairs({ st, still }) do
    print(string.match(L.trace_fields(s), "ol_ball_deg=(%S+)"))
end
"""
    )
    assert _num(out[0]) == pytest.approx(0.02 / 0.0232, abs=1e-4)
    assert out[1] == "nil"


_BO_FROZEN = """
-- 150 km/h, the sideslip held at the law's sideslip at rest every step (the pedals' job, D10-5),
-- the ball read 0.094 above its centre at the take, 0.095 from the first step on and then never
-- again different, for 711 steps (27 s, card 8's second window). Prints how far the trim moved.
local function frozen(profile)
    local function m(beta, ball)
        return measured_at({ ias_mps = 150.0 / 3.6, v_t_mps = 150.0 / 3.6, sideslip_deg = beta,
            sideslip_valid = true, ball = ball })
    end
    local st = take(m(L.beta_rest_fn(150.0, CFG), P.ball_centre + 0.094), profile)
    local trim0 = st.beta_trim
    for i = 1, 711 do
        st = L.update(st, 0.038, m(st.beta_rest, P.ball_centre + 0.095), LIMITS, profile)
    end
    return st.beta_trim - trim0
end
print(show(frozen(P)), show(frozen(with_cfg({ beta_rest_ball_live_s = 0.0 }))))
"""


def test_bo_a_ball_standing_still_teaches_nothing() -> None:
    """(bo) (2), 1.20 (8d): a ball that changes once and then stands still 0.095 off its centre
    for 27 s moves the trim no more than 0.31 deg (it learns while the reading is under 0.6 s old:
    16 steps at the 0.5 deg/s bound, 0.304 deg); without the check (`beta_rest_ball_live_s` 0) the
    frozen offset keeps saying "further" and the trim runs away (bench -13.5 deg)."""
    held, unchecked = _nums(_run(_BO_FROZEN))
    assert -0.31 <= held < -0.25
    assert unchecked < -5.0


_BO_REST = """
-- The pedal-moved nose at 150 km/h resting at `rest` deg (`T.YAW_FIT[150]`), its ball `kb_scale`
-- x the law's ball per degree (nil: the toy's own 0.015, x 1.15), a heading change of `turn` deg,
-- the sideslip at rest set to `start_rest` at the take, flown 70 s. Prints the last time the
-- sideslip at rest was more than 0.5 deg from `rest`, the nose's largest movement inside any
-- 10 s, the trim's largest movement in one step with the bank the law read at 5 deg or more and
-- the number of those steps, how far the trim moved over the run, and any hand-back.
function bo_rest(rest, turn, start_rest, kb_scale)
    local y = {}
    for k, v in pairs(T.YAW_FIT[150]) do y[k] = v end
    y.rest = rest
    if kb_scale ~= nil then y.k_ball = kb_scale * CFG.ball_per_deg_k * 150.0 * 150.0 end
    local wrap = function(a) return (a + 180.0) % 360.0 - 180.0 end
    local goal, hist, t_far, swing = nil, {}, 0.0, 0.0
    local banked, banked_n, trim0, prev = 0.0, 0, 0.0, 0.0
    local r = T.run_case(L, S, P, { v_kmh = 150, c = 0.0, h_m = 500.0, yaw = y }, function(st, p)
        goal = (p.yaw.psi + turn) % 360.0
        st.heading_goal_deg = goal
        st.beta_trim = start_rest - st.beta_fn
        st.beta_rest = start_rest
        trim0, prev = st.beta_trim, st.beta_trim
        return st
    end, 70.0, function(p, st)
        if math.abs(st.beta_rest - rest) > 0.5 then t_far = p.t end
        hist[#hist + 1] = { p.t, wrap(p.yaw.psi - goal) }
        local lo, hi = math.huge, -math.huge
        for i = #hist, 1, -1 do
            if p.t - hist[i][1] > 10.0 then break end
            lo, hi = math.min(lo, hist[i][2]), math.max(hi, hist[i][2])
        end
        swing = math.max(swing, hi - lo)
        if math.abs(p.phi) >= LIMITS.takeover_level_bank_deg then
            banked = math.max(banked, math.abs(st.beta_trim - prev))
            banked_n = banked_n + 1
        end
        prev = st.beta_trim
    end)
    io.write("t_far=", show(t_far), " swing=", show(swing), " banked=", show(banked),
        " banked_n=", tostring(banked_n), " moved=", show(prev - trim0), " handback=",
        tostring(r.handback), "\\n")
end
"""


def _bo_rest(calls: str) -> list[dict[str, str]]:
    """Runs `_BO_REST` and then `calls`; one dict per `bo_rest(...)` called."""
    rows: list[dict[str, str]] = []
    for token in _run(_BO_REST + calls):
        key, value = token.split("=", 1)
        if key == "t_far":
            rows.append({})
        rows[-1][key] = value
    return rows


@pytest.mark.parametrize("scale", [0.31, 5.0])
def test_bo_a_wrong_ball_per_degree_changes_the_pace_not_the_end(scale: float) -> None:
    """(bo) (3), 1.20 (8b): with the aircraft's ball per degree 0.31 x and 5.0 x the law's, a
    trim 4.3 deg wrong at 150 km/h is learnt to within 0.5 deg inside 50 s, and the nose never
    moves more than 2 deg inside 10 s. Bench: 48.2 s and 15.1 s; 0.89 and 1.14 deg."""
    (row,) = _bo_rest(f"bo_rest(7.3, 0.0, 3.0, {scale})\n")
    assert row["handback"] == "nil", row
    assert _f(row, "t_far") <= 50.0, row
    assert _f(row, "swing") <= 2.0, row
    assert _f(row, "moved") > 3.5, row


def test_bo_no_learning_through_a_collective_cycle() -> None:
    """(bo) (4), 1.20 (8d), U96 (a): (bl)'s collective cycle at 150 km/h with card 8's ball (40 m
    up and back every 10 s, 80 s): the trim ranges less than 0.05 deg (bench 0.0017); with
    D10-7's two conditions taken out (`beta_rest_vs_mps` and `beta_rest_c_still` large) more than
    0.5 deg (bench 2.48), so the gate is what holds it."""
    gated, open_ = _cyc10(
        "cyc(150, P, 0.0082, 0.058)\n"
        "cyc(150, with_cfg({ beta_rest_vs_mps = 1.0e9, beta_rest_c_still = 1.0e9 }), 0.0082, 0.058)\n"
    )
    assert gated["handback"] == open_["handback"] == "nil"
    assert _f(gated, "trim_range") < 0.05, gated
    assert _f(open_, "trim_range") > 0.5, open_


def test_bo_no_learning_while_banked() -> None:
    """(bo) (5), D5-3 unchanged: a 30 deg turn at 150 km/h started with the trim 3 deg wrong: the
    trim does not move on any step the law read a bank of 5 deg or more, and there are such steps;
    over the run it does learn (outside the turn). Bench: 190 such steps, 3.00 deg learnt. With
    D5-3's part taken out of D10-8's gate the trim moves 0.018 deg in a banked step (run once,
    2026-12-07)."""
    (row,) = _bo_rest("bo_rest(7.3, 30.0, 4.3)\n")
    assert row["handback"] == "nil", row
    assert int(row["banked_n"]) > 25, row
    assert _f(row, "banked") == 0.0, row
    assert _f(row, "moved") > 2.5, row


_BO_BAD = """
-- 200 km/h, the sideslip at the function's rest, the ball 0.02 above its centre at the take; one
-- step with the ball live and `over` applied. Prints how far the trim moved.
local base = measured_at({ sideslip_deg = L.beta_rest_fn(200.0, CFG), sideslip_valid = true,
    ball = P.ball_centre + 0.02 })
local function one(over, profile)
    profile = profile or P
    local st = take(base, profile)
    local trim0 = st.beta_trim
    local m = live_ball(base, 1)
    for k, v in pairs(over) do m[k] = v end
    st = L.update(st, 0.038, m, LIMITS, profile)
    return show(st.beta_trim - trim0)
end
print(one({}), one({ ball = NAN }), one({ ball = math.huge }), one({ ball = -math.huge }),
    one({ ias_mps = NAN }), one({ ias_mps = math.huge }), one({ ias_mps = -math.huge }))
-- `ball_per_deg_k` off its range: the learner of amendment 10. The ball 0.02 off shuts its gate;
-- with the ball centred and the sideslip 1 deg off rest it learns 1 x 0.038 / 5 deg.
local centred = { ball = P.ball_centre, sideslip_deg = L.beta_rest_fn(200.0, CFG) + 1.0 }
for _, k in ipairs({ 0.0, -1.0e-6, NAN, math.huge }) do
    local prof = with_cfg({ ball_per_deg_k = k })
    print(one({}, prof), one(centred, prof))
end
local f = function(v) return show(L.ball_per_deg(v, CFG)) end
print(f(150.0), f(100.0), f(0.0), f(320.0), f(1e9), f(NAN), f(math.huge), f(-math.huge), f(nil))
"""


def test_bo_non_finite_ball_and_speed_hold_the_trim() -> None:
    """(bo) (6), 1.20 (8d), sane values: a NaN or infinite ball, or speed, holds the trim (where
    the finite ball moves it); a `ball_per_deg_k` of 0, negative, NaN or infinite is the learner of
    amendment 10 (the ball 0.02 off shuts it, a centred ball teaches as before); the ball per
    degree is nil for a missing or non-finite speed and held to its 150 and 320 km/h values
    outside them."""
    out = _run(_BO_BAD)
    moved, *bad = _nums(out[:7])
    assert moved < 0.0
    assert bad == [0.0] * 6
    for i in range(4):
        shut, learns = _nums(out[7 + 2 * i : 9 + 2 * i])
        assert shut == 0.0, i
        assert learns == pytest.approx(1.0 * 0.038 / 5.0), i
    g150, g100, g0, g320, g_huge = _nums(out[15:20])
    assert g150 == pytest.approx(5.8e-7 * 150.0**2)
    assert g100 == g0 == g150
    assert g320 == pytest.approx(5.8e-7 * 320.0**2)
    assert g_huge == g320
    assert out[20:] == ["nil", "nil", "nil", "nil"]


_DIGEST10A = """
-- 60 s at 150 km/h on the pedal-moved nose resting at 7.3 deg, the trim set 4.3 deg short at the
-- take and a 30 deg heading change asked: the trim has something to learn and the ball is live.
local function scenario10a(profile)
    local out = {}
    local y = {}
    for k, v in pairs(T.YAW_FIT[150]) do y[k] = v end
    y.rest = 7.3
    T.run_case(L, S, profile, { v_kmh = 150, c = 0.0, h_m = 500.0, yaw = y }, function(st, p)
        st.heading_goal_deg = (p.yaw.psi + 30.0) % 360.0
        st.beta_trim = 3.0 - st.beta_fn
        st.beta_rest = 3.0
        return st
    end, 60.0, function(p, st, cmd)
        if p.steps % 10 == 0 then
            out[#out + 1] = string.format("%.17g %.17g %.17g %.17g %.17g", cmd.s, cmd.l, cmd.c,
                cmd.d, st.beta_rest)
        end
    end)
    return table.concat(out, "\\n")
end
"""

# The digests of `_DIGEST10A`'s scenario on the law as built before amendment 10a (2e7fcebc's law
# and profile, written to scratch copies with `git show` and run through this file's own
# `_PREAMBLE` with their two paths replaced; luajit, 2026-12-07): with the shipped profile, and
# with `slip_pedals` 0.
_DIGEST10A_AS_BUILT = "afc0af144b7d3ef69d42376d8c71812123eea99ffb03c9e987a477417c98363f"
_DIGEST10A_AS_BUILT_SLIP0 = (
    "f5a66140bfd5d47bf2da8821dde92362ad1f5a08fbaa8fa24e439d825feedbf8"
)

# The digest of `_DIGEST9`'s scenario (`G`, `P`) on the law of amendment 10 (2e7fcebc), recorded
# with this file's own `_digest9("P")` before amendment 10a was built (luajit, 2026-12-07).
# Re-recorded 2026-12-07 with the card 9 fix, for the reason given at `_DIGEST9_LAW_119` (was
# 009ddbadd1e1b091e7a41aa3973588bde06704d0fc98899437e5fad40978d6a0).
_DIGEST9_AMENDMENT10 = (
    "40bad3d6518f20fe786a6bd41acd716b0e7956108da528409e5e5fe7c1f2b0bb"
)


def _digest10a(profile: str) -> str:
    out = _run(_DIGEST10A + f"io.write(scenario10a({profile}))")
    return hashlib.sha256(" ".join(out).encode()).hexdigest()


def test_bo_ball_per_deg_k_0_is_the_law_as_built_bit_for_bit() -> None:
    """(bo) (7): with `ball_per_deg_k` 0 the law writes what the law of amendment 10 wrote, bit for
    bit, on a scenario where D10-8 has something to learn (the recorded digest), and with
    `slip_pedals` 0 what that law wrote with it 0; the shipped value writes something else. On
    (bd)'s scenario, which has no sideslip and so nothing to learn, 0 is amendment 10's digest
    there too."""
    assert _digest10a("with_cfg({ ball_per_deg_k = 0 })") == _DIGEST10A_AS_BUILT
    assert _digest10a("with_cfg({ slip_pedals = 0 })") == _DIGEST10A_AS_BUILT_SLIP0
    assert _digest10a("P") != _DIGEST10A_AS_BUILT
    assert _digest9("with_cfg({ ball_per_deg_k = 0 })") == _DIGEST9_AMENDMENT10


# ---------------------------------------------------------------------------------------------
# Amendment 12a (plan 1.22 (8) to (13)): full climbs at the best-climb speed, one value
# (`best_climb_kmh`, D12-8); D9-6 stops there (D12-9); a slower goal is lifted toward it while the
# ground asks more than the routine climb at the commanded speed (`speed_lift`, D12-10); the
# climb's performance end opens with speed (`climb_by_speed`, D12-11). D12-1 to D12-7 are parked.
# ---------------------------------------------------------------------------------------------

_BX_STEP = """
local STEEP = { { -50.0, 100.0, 0.0 }, { 400.0, 800.0, 0.0 }, { 800.0, 1200.0, 0.0 } }
local function m(kmh)
    return measured_at({ ias_mps = kmh / 3.6, v_t_mps = kmh / 3.6, v_g = kmh / 3.6,
        terrain = STEEP })
end
local function step(kmh, profile)
    return L.update(take(m(kmh), profile), 0.038, m(kmh), LIMITS, profile)
end
"""


def test_bx_one_value_moves_d9_6_the_lift_and_the_open_end_together() -> None:
    """(bx), D12-8: with `best_climb_kmh` 135 D9-6 takes a 200 km/h goal on steep ground down to
    135 km/h and no further; moved to 140 the same step stops at 140, the lift's top is 140 (a
    100 km/h goal lifted fully) and the climb's performance end is open 35/40 at 135 km/h and fully
    at 140."""
    out = _run(
        _BX_STEP
        + """
local P140 = with_cfg({ best_climb_kmh = 140 })
print(show(step(200, P).speed_goal_flown_mps * 3.6),
    show(step(200, P140).speed_goal_flown_mps * 3.6))
local s100 = step(100, with_cfg({ best_climb_kmh = 140, climb_by_speed = 0 }))
print(show(s100.speed_goal_flown_mps * 3.6), show(s100.dbg_lift))
print(show(L.climb_open(135, CFG)), show(L.climb_open(135, P140.one_law)),
    show(L.climb_open(140, P140.one_law)))
"""
    )
    assert _nums(out[0:2]) == [pytest.approx(135.0), pytest.approx(140.0)]
    assert _nums(out[2:4]) == [pytest.approx(140.0), 1.0]
    assert _nums(out[4:7]) == [1.0, pytest.approx(35.0 / 40.0), 1.0]


def test_bx_no_other_copy_of_the_best_climb_speed() -> None:
    """(bx): the one law's block holds the best-climb speed once: no `speed_give_floor_kmh` (in
    the block or at the profile's top level), no other
    `one_law` value equal to 135, and no 135 or `speed_give_floor_kmh` written in the law's
    source."""
    out = _run(
        """
local n = 0
for k, v in pairs(CFG) do
    if v == CFG.best_climb_kmh and k ~= "best_climb_kmh" then n = n + 1 end
end
print(show(CFG.best_climb_kmh), tostring(CFG.speed_give_floor_kmh), n,
    show(P.speed_give_floor_kmh))
"""
    )
    assert out == ["135.000000000", "nil", "0", "nil"]
    source = _LAW_LUA.read_text(encoding="utf-8")
    assert "speed_give_floor_kmh" not in source
    assert "135" not in source


def test_by_the_lift_is_a_function_of_the_ask_with_no_edge() -> None:
    """(by), D12-10 alone: `M.speed_lift` at a commanded 100 km/h gives lift 0 at an ask of 8 m/s
    and below, 1 at 10 m/s and above, and between them moves at most 0.01 / 2 per 0.01 m/s (no
    edge); for a commanded 100, 120 and 135 km/h the floor is never above 135 km/h nor under the
    commanded speed, and for 200 and 280 km/h it is 135 km/h exactly, which D9-6's result is never
    under (so the larger of the two is D9-6's, (cc))."""
    out = _run(
        """
local best = CFG.best_climb_kmh / 3.6
local worst, prev = 0.0, nil
local lo_bad, hi_bad = 0, 0
for i = 0, 1600 do
    local ask = i * 0.01
    for _, kmh in ipairs({ 100, 120, 135, 200, 280 }) do
        local c = kmh / 3.6
        local f = L.speed_lift(c, ask, best, CFG.lift_span_mps, P.routine_climb_rate_mps)
        if f < math.min(c, best) - 1e-12 then lo_bad = lo_bad + 1 end
        if f > math.max(c, best) + 1e-12 then hi_bad = hi_bad + 1 end
        if c > best and f ~= best then hi_bad = hi_bad + 1 end
    end
    local _, lift = L.speed_lift(100 / 3.6, ask, best, CFG.lift_span_mps, P.routine_climb_rate_mps)
    if prev ~= nil then worst = math.max(worst, math.abs(lift - prev)) end
    prev = lift
end
local function lift(ask)
    local _, l = L.speed_lift(100 / 3.6, ask, best, 2.0, 8.0)
    return l
end
print(show(lift(0)), show(lift(8)), show(lift(9)), show(lift(10)), show(lift(30)), show(worst),
    lo_bad, hi_bad)
"""
    )
    assert _nums(out[0:5]) == [0.0, 0.0, pytest.approx(0.5), 1.0, 1.0]
    assert _nums(out[5:6])[0] <= 0.005 + 1e-9
    assert out[6:8] == ["0", "0"]


@pytest.mark.parametrize("bad", ["NAN", "math.huge", "-math.huge", "nil"])
def test_by_a_non_finite_or_missing_input_lifts_nothing_and_opens_nothing(
    bad: str,
) -> None:
    """(by): every non-finite or missing input to `M.speed_lift` gives lift 0 and the commanded
    speed, as does a span that is not positive; `M.climb_open` with the speed or either bound
    non-finite gives 0, the routine end (a bound at or under its foot is the off form, 1). The
    foot is `climb_open_lo_kmh` since amendment 14 (1.25 D14-1)."""
    out = _run(
        f"""
local X = {bad}
local best, span, r, c = 135 / 3.6, 2.0, 8.0, 100 / 3.6
local function set_cfg(key, value)
    local cfg = with_cfg({{}}).one_law
    cfg[key] = value
    return cfg
end
local cases = {{
    {{ 1, X }}, {{ 2, X }}, {{ 3, X }}, {{ 4, X }}, {{ 3, 0.0 }}, {{ 3, -1.0 }},
}}
for _, case in ipairs(cases) do
    local a = {{ 20.0, best, span, r }}
    a[case[1]] = case[2]
    local f, l = L.speed_lift(c, a[1], a[2], a[3], a[4])
    io.write(show(f), " ", show(l), " ")
end
print(show(L.climb_open(X, CFG)),
    show(L.climb_open(120, set_cfg("best_climb_kmh", X))),
    show(L.climb_open(120, set_cfg("climb_open_lo_kmh", X))),
    show(L.climb_open(120, with_cfg({{ best_climb_kmh = 100 }}).one_law)))
"""
    )
    pairs = _nums(out[0:12])
    for i in range(0, 12, 2):
        assert pairs[i] == pytest.approx(100.0 / 3.6), (i, out)
        assert pairs[i + 1] == 0.0, (i, out)
    assert _nums(out[12:16]) == [0.0, 0.0, 0.0, 1.0]


def test_by_the_open_end_is_0_at_100_and_1_at_135_and_above() -> None:
    """(by), D12-11: `open` 0 at 100 km/h and below, 0.5 at 117.5, 1 at 135 km/h and above."""
    out = _run(
        """
for _, kmh in ipairs({ 60, 100, 117.5, 135, 150, 280 }) do
    io.write(show(L.climb_open(kmh, CFG)), " ")
end
"""
    )
    assert _nums(out) == [0.0, 0.0, pytest.approx(0.5), 1.0, 1.0, 1.0]


def test_by_the_ask_is_read_at_the_commanded_speed_not_the_speed_flown() -> None:
    """(by), D12-10: the climb the ground asks is read at the commanded speed, never the speed
    flown, so the lift cannot feed itself (plan 1.22 (8): "Because the speed he flies does not
    enter, the lift cannot feed itself ... and cannot hunt"). Commanded 100 km/h on a 110 m rise
    400 m ahead, flown at 100, 115, 130 and 160 km/h (the aircraft faster than commanded): the
    ask, the lift and the speed goal flown are the same at every speed flown, and the lift is
    partial (about 0.44, a speed goal flown near 115 km/h). Read at 130 km/h instead, the same
    ground asks more and lifts fully (135 km/h), so a law that read the speed flown is red here."""
    out = _run(
        """
local RISE = { { -50.0, 100.0, 0.0 }, { 400.0, 210.0, 0.0 }, { 2000.0, 210.0, 0.0 } }
local function m(kmh)
    return measured_at({ ias_mps = kmh / 3.6, v_t_mps = kmh / 3.6, v_g = kmh / 3.6,
        terrain = RISE })
end
local function step(ias_kmh, cmd_kmh)
    local st = take(m(ias_kmh), P)
    st.speed_goal_mps = cmd_kmh / 3.6
    local nx = L.update(st, 0.038, m(ias_kmh), LIMITS, P)
    return nx.dbg_lift_w, nx.dbg_lift, nx.speed_goal_flown_mps * 3.6
end
for _, ias in ipairs({ 100, 115, 130, 160 }) do
    local w, l, f = step(ias, 100)
    io.write(show(w), " ", show(l), " ", show(f), " ")
end
local w130, l130, f130 = step(130, 130)
local w100 = step(100, 100)
local lifted = L.speed_lift(100 / 3.6, w100, CFG.best_climb_kmh / 3.6, CFG.lift_span_mps,
    P.routine_climb_rate_mps)
print(show(w130), show(l130), show(f130), show(lifted * 3.6))
"""
    )
    rows = _nums(out[0:12])
    ask, lift, flown = rows[0:3]
    for i in range(3, 12, 3):
        assert rows[i : i + 3] == [
            pytest.approx(ask, abs=1e-9),
            pytest.approx(lift, abs=1e-9),
            pytest.approx(flown, abs=1e-9),
        ], (i, out)
    assert 0.2 < lift < 0.8, out
    assert flown == pytest.approx(_nums(out[15:16])[0], abs=1e-9), out
    w130, l130, f130 = _nums(out[12:15])
    assert w130 > ask + 2.0, out
    assert l130 == 1.0 and f130 == pytest.approx(135.0), out


# (bz) The corner on the toy. The plan's 33 % flank does not show it on the toy, whose climb does
# not fall with speed: with both switches 0 the collective is within 0.05 of its top for 0.53 s
# under 110 km/h (plan: 5 s or more, or the toy is not showing the corner). 38 % shows it (7.7 s);
# implementation-stage1.md, amendment 12a.
_F38 = "F38 = pw({ { 0, 0 }, { 3000, 0 }, { 4500, 570 }, { 9000, 570 } })\n"
_BZ = (
    _F38
    + """
g9({ ground = F38, v_kmh = 100, c = 0.0, h_m = 60 }, 60, 300,
    with_cfg({ speed_lift = 0, climb_by_speed = 0 }), 4500)
g9({ ground = F38, v_kmh = 100, c = 0.0, h_m = 60 }, 60, 300, P, 4500)
"""
)


def test_bz_the_corner_is_flown_at_the_best_climb_speed() -> None:
    """(bz), D12-10 and D12-11 on the toy: commanded 100 km/h, "altitude 60", a 38 % flank after
    3 km of flat. Counterfactual first, both switches 0: the collective within 0.05 of its top for
    5 s or more under 110 km/h (toy 7.7 s). On: the speed goal flown reaches 130 km/h or more
    (toy 135), the collective within 0.05 of its top under 125 km/h for no more than 3 s in all
    (toy 1.1 s), the speed plan never speeds up faster than 0.8 m/s^2 (toy 0.71), the speed back
    at 100 km/h (+-3 km/h) within 40 s of the ground levelling (toy 12.3 s), never under 40 m (toy
    59.5 m), nothing handed back."""
    off, on = _ground9(_BZ)
    assert _f(off, "ctop110_s") >= 5.0, off
    assert off["handback"] == on["handback"] == "nil"
    assert _f(on, "flown_max") >= 130.0, on
    assert _f(on, "lift_max") == 1.0, on
    assert _f(on, "ctop125_s") <= 3.0, on
    assert _f(on, "spd_up") <= 0.8 + 1e-9, on
    assert on["t_top"] != "nil" and on["t_away"] != "nil", on
    assert _f(on, "t_away") - _f(on, "t_top") <= 40.0, on
    assert _f(on, "t_away") < 299.0, on
    assert _f(on, "lo") >= 40.0, on
    assert on["bad"] == "false", on


def test_ca_the_climb_bound_opens_with_speed() -> None:
    """(ca), D12-11 alone (`speed_lift` 0) on ground climbing 700 m in 400 m: the plan's climb bound
    is 8.0 m/s at 100 km/h, what the ground needs (here the 25 m/s ceiling) at 135 km/h and above,
    and halfway between them at 117.5 km/h."""
    out = _run(
        _BX_STEP
        + """
local p = with_cfg({ speed_lift = 0 })
for _, kmh in ipairs({ 100, 117.5, 135, 200 }) do
    local st = step(kmh, p)
    io.write(show(st.dbg_climb_top), " ", show(st.dbg_open), " ")
end
"""
    )
    vals = _nums(out)
    assert vals[0:2] == [8.0, 0.0]
    assert vals[2:4] == [pytest.approx(8.0 + 17.0 * 0.5), pytest.approx(0.5)]
    assert vals[4:8] == [25.0, 1.0, 25.0, 1.0]


_CA = """
local function cmds(kmh, profile)
    local out, opened = {}, 0
    T.run_case(L, S, profile, { v_kmh = kmh, c = kmh >= 250 and 0.3 or 0.0, h_m = 60,
        ground = FLANK15 }, function(st, p) st.alt_goal_m = 60.0; return st end, 200.0,
        function(p, st, cmd)
            out[#out + 1] = string.format("%.17g %.17g %.17g %.17g", cmd.s, cmd.l, cmd.c, cmd.d)
            if st.dbg_open ~= nil then opened = opened + 1 end
        end)
    return table.concat(out, ";"), opened
end
for _, kmh in ipairs({ 150, 200, 250 }) do
    local a, n = cmds(kmh, with_cfg({ speed_lift = 0 }))
    local b = cmds(kmh, with_cfg({ speed_lift = 0, climb_by_speed = 0 }))
    io.write(tostring(a == b), " ", n, " ")
end
"""


def test_ca_at_150_200_and_250_the_switch_changes_nothing() -> None:
    """(ca): on (bb)'s 15 % flank at "altitude 60" and a commanded 150, 200 and 250 km/h,
    `climb_by_speed` on writes what it writes off, step for step (the speed flown never under 135
    km/h there; toy slowest 194 km/h), and `open` was computed on most steps (so the identity is
    not the code not running). Not on the (bz) ground, as the plan wrote it: there D9-6 brings 200
    and 250 km/h to the 135 km/h bound, the speed flown dips 0.2 km/h under it (toy 134.8), `open`
    is 0.995 and the bits differ (implementation-stage1.md, amendment 12a)."""
    out = _run(_GROUND9 + _CA)
    for i in range(3):
        assert out[2 * i] == "true", out
        assert int(out[2 * i + 1]) > 1000, out


def test_ca_at_100_the_climb_bound_stays_near_the_routine() -> None:
    """(ca) closed loop: `climb_by_speed` alone at a commanded 100 km/h on the (bz) ground holds the
    plan's climb bound near the routine 8 m/s (toy: never above 9 m/s; with the switch off it
    reaches the 25 m/s ceiling)."""
    on, off = _ground9(
        _F38
        + """
g9({ ground = F38, v_kmh = 100, c = 0.0, h_m = 60 }, 60, 300, with_cfg({ speed_lift = 0 }), 4500)
g9({ ground = F38, v_kmh = 100, c = 0.0, h_m = 60 }, 60, 300,
    with_cfg({ speed_lift = 0, climb_by_speed = 0 }), 4500)
"""
    )
    assert _f(on, "top_max") <= 9.0, on
    assert _f(off, "top_max") > 15.0, off


_CB = """
-- Flat ground with a grid relayed (the toy over the sea relays no points ahead).
local FLAT = function(x, z) return 0.0 end
local function climb(profile)
    local flown_max, lift_max, seen = 0.0, 0.0, 0
    T.run_case(L, S, profile, { v_kmh = 100, c = 0.0, h_m = 300.0, ground = FLAT },
        function(st, p)
        st.alt_goal_m = 900.0
        return st
    end, 120.0, function(p, st, cmd)
        flown_max = math.max(flown_max, st.speed_goal_flown_mps * 3.6)
        if st.dbg_lift ~= nil and (st.dbg_gpts or 0) > 0 then
            seen = seen + 1
            lift_max = math.max(lift_max, st.dbg_lift)
        end
    end)
    io.write(show(flown_max), " ", show(lift_max), " ", seen, " ")
end
climb(P)
local p12 = with_cfg({})
p12.routine_climb_rate_mps = 12.0
climb(p12)
"""


def test_cb_a_goal_is_not_terrain() -> None:
    """(cb): 100 km/h, "altitude 900" from 300 m over flat ground with its grid at the routine 8
    m/s and again at 12 m/s: the speed goal flown is 100 km/h on every step and the lift 0,
    computed with points ahead on every step. (Counterfactual, run on a scratch copy of the law:
    the track's climb read from the height goal instead of the ground under him lifts the goal.)"""
    out = _run(_CB)
    for i in (0, 3):
        assert _nums(out[i : i + 2]) == [pytest.approx(100.0, abs=1e-9), 0.0], out
        assert int(out[i + 2]) > 2000, out


def test_cc_the_two_bounds_never_fight() -> None:
    """(cc): commanded 100 to 280 km/h, the speed the ground allows 10 to 300 km/h and the lift 0
    to 1, composed as `step_references` composes them (D9-6, then the larger of it and D12-10's
    floor): the result is always between the commanded speed and 135 km/h; for a command at or
    above 135 km/h it equals D9-6 alone; for one at or under it D9-6 changes nothing."""
    out = _run(
        """
local best = CFG.best_climb_kmh / 3.6
local outside, not_d96, d96_moved, n = 0, 0, 0, 0
for c_kmh = 100, 280, 5 do
    for a_kmh = 10, 300, 10 do
        for k = 0, 10 do
            local c, a = c_kmh / 3.6, a_kmh / 3.6
            local d96 = L.speed_for_ground(c, a, best)
            local ask = P.routine_climb_rate_mps + k / 10 * CFG.lift_span_mps
            local floor = L.speed_lift(c, ask, best, CFG.lift_span_mps, P.routine_climb_rate_mps)
            local flown = math.max(d96, floor)
            n = n + 1
            if flown < math.min(c, best) - 1e-9 or flown > math.max(c, best) + 1e-9 then
                outside = outside + 1
            end
            if c >= best and flown ~= d96 then not_d96 = not_d96 + 1 end
            if c <= best and d96 ~= c then d96_moved = d96_moved + 1 end
        end
    end
end
print(n, outside, not_d96, d96_moved)
"""
    )
    assert int(out[0]) > 10000
    assert out[1:] == ["0", "0", "0"]


# (cd) The law of 1.21: both switches 0 and `best_climb_kmh` 100.

_DIGEST12 = """
-- A commanded 100 km/h at "altitude 60" into a 33 % flank, 250 km/h asked at step 2400; then
-- 250 km/h at "altitude 50" into a 20 % flank, where D9-6 takes the goal to its bound.
local function scenario12(profile)
    local out = {}
    local F33 = pw({ { 0, 0 }, { 3000, 0 }, { 4500, 495 }, { 9000, 495 } })
    local F20 = pw({ { 0, 0 }, { 2000, 0 }, { 8000, 1200 }, { 11000, 1200 } })
    local function rec(p, st, cmd)
        if p.steps % 10 == 0 then
            out[#out + 1] = string.format("%.17g %.17g %.17g %.17g %.17g %.17g %.17g %.17g", cmd.s,
                cmd.l, cmd.c, cmd.d, st.ref_h.x, st.ref_h.v, st.ref_spd.x,
                st.speed_goal_flown_mps or -1)
        end
    end
    T.run_case(L, S, profile, { v_kmh = 100, c = 0.0, h_m = 60, ground = F33 },
        function(st, p) st.alt_goal_m = 60.0; return st end, 90.0,
        function(p, st, cmd)
            if p.steps == 2400 then st.speed_goal_mps = 250.0 / 3.6 end
            rec(p, st, cmd)
        end)
    T.run_case(L, S, profile, { v_kmh = 250, c = 0.3, h_m = 50, ground = F20 },
        function(st, p) st.alt_goal_m = 50.0; return st end, 90.0, rec)
    return table.concat(out, "\\n")
end
"""

# The digest of `_DIGEST12`'s scenario on the law of 1.21 (this branch at 60869744, before
# amendment 12a was built), recorded through this file's own `_run` (luajit, 2026-12-08).
_DIGEST12_LAW_121 = "0227282ecc14112d987ee4719dfa8eb7f1c2dde8ef8d0550f9590155c8054676"
_OFF12 = "with_cfg({ best_climb_kmh = 100, speed_lift = 0, climb_by_speed = 0 })"


def _digest12(profile: str) -> str:
    out = _run(_GROUND9 + _DIGEST12 + f"io.write(scenario12({profile}))")
    return hashlib.sha256(" ".join(out).encode()).hexdigest()


def test_cd_both_switches_0_and_the_bound_at_100_is_the_law_of_1_21_bit_for_bit() -> (
    None
):
    """(cd): with both switches 0 and `best_climb_kmh` 100 the law writes what the law of 1.21
    wrote, bit for bit, on a scenario where amendment 12a moves things (the shipped profile writes
    something else); and on (bd)'s scenario the off form is amendment 10's digest, which the
    shipped profile also writes (its 200 and 250 km/h are never brought under 135 km/h there)."""
    assert _digest12(_OFF12) == _DIGEST12_LAW_121
    assert _digest12("P") != _DIGEST12_LAW_121
    assert _digest9(_OFF12) == _DIGEST9_AMENDMENT10
    assert _digest9("P") == _DIGEST9_AMENDMENT10


def test_the_trace_carries_the_lift_and_the_open_end() -> None:
    """1.22 D12-12: the trace line carries, just before amendment 13's `ol_goal_spd` (and amendment
    14's seven fields after it), `ol_lift_w` (the climb the ground asks at the
    commanded speed, m/s), `ol_lift` and `ol_open`. On steep ground at 100 km/h: the ask over 10
    m/s, the lift 1, the open end 0. With both switches 0 all three read nil, and with no ground
    line (`ground_ahead` 0) too."""
    out = _run(
        _BX_STEP
        + """
print(L.trace_fields(step(100, P)))
print(L.trace_fields(step(100, with_cfg({ speed_lift = 0, climb_by_speed = 0 }))))
print(L.trace_fields(step(100, with_cfg({ ground_ahead = 0 }))))
"""
    )
    n = len(out) // 3
    on, off, none = (
        dict(t.split("=", 1) for t in out[i * n : (i + 1) * n]) for i in range(3)
    )
    # Offsets count from the end; `ol_spare`, `ol_floor_f` and the three `ol_hover_*` fields trail.
    assert [t.split("=", 1)[0] for t in out[n - 17 : n - 14]] == [
        "ol_lift_w",
        "ol_lift",
        "ol_open",
    ]
    assert float(on["ol_lift_w"]) > 10.0
    assert float(on["ol_lift"]) == 1.0
    assert float(on["ol_open"]) == 0.0
    for row in (off, none):
        for name in ("ol_lift_w", "ol_lift", "ol_open"):
            assert row[name] == "nil", (name, row)


# ---------------------------------------------------------------------------------------------
# Amendment 13 (plan 1.23, Stage 6): the 280 km/h bound on the speed goal, 250 to 280 km/h.

_S6 = """
-- The two growth settings of test (o4) (`bench/stage6_toy.lua`).
GROWTH = {
    measured = { rate = 1.0 / 1.04, at_c = 0.92 },
    inferred = { rate = 1.0 / 0.65, at_c = 0.96 },
}
-- The level collective of the toy at each speed (`bench/stage6_toy.lua`).
C6 = { [180] = 0.30, [250] = 0.50, [260] = 0.55, [270] = 0.60, [280] = 0.66 }
-- One case on the toy. Prints `CASE name` and then, as key=value: hand-back, the speed's range
-- and end (km/h), the speed goal flown on the first step and its highest (km/h), the stored goal
-- at the end (km/h), the speed plan's fastest rate (m/s^2) and largest step of its value (m/s),
-- the height's range from its start (m), the nose's range and its largest move from the start
-- (deg), the fastest nose rate asked (deg/s), the collective's fastest rate (/s), the largest
-- step of any control (per step), control left's lowest, the speed's largest distance from the
-- goal flown (km/h), the first time the speed read 281 km/h or less (s), the blade-stall line's
-- lowest (/s), the steps it was the smallest line, `in_band_speed` at the end.
function s6(name, opts, goal, dur, profile, law, on)
    local R = { vmin = math.huge, vmax = -math.huge, flown_max = -math.huge, plan_a = 0.0,
        plan_dx = 0.0, hmin = math.huge, hmax = -math.huge, th_lo = math.huge, th_hi = -math.huge,
        dth = 0.0, ctl_step = 0.0, spd_off = 0.0, stall_min = math.huge, stall_smallest = 0 }
    local h0, th0, prev, prev_x, flown_first, t281
    local r = T.run_case(law or L, S, profile or P, opts, goal, dur, function(p, st, cmd)
        local v = p.V * 3.6
        h0 = h0 or p.h
        th0 = th0 or p.theta
        R.vmin, R.vmax = math.min(R.vmin, v), math.max(R.vmax, v)
        R.hmin, R.hmax = math.min(R.hmin, p.h - h0), math.max(R.hmax, p.h - h0)
        R.th_lo, R.th_hi = math.min(R.th_lo, p.theta), math.max(R.th_hi, p.theta)
        R.dth = math.max(R.dth, math.abs(p.theta - th0))
        local f = st.speed_goal_flown_mps * 3.6
        flown_first = flown_first or f
        R.flown_max = math.max(R.flown_max, f)
        R.spd_off = math.max(R.spd_off, math.abs(v - f))
        R.plan_a = math.max(R.plan_a, math.abs(st.ref_spd.v))
        if prev_x ~= nil then R.plan_dx = math.max(R.plan_dx, math.abs(st.ref_spd.x - prev_x)) end
        prev_x = st.ref_spd.x
        if prev ~= nil then
            for _, ax in ipairs({ "s", "l", "c", "d" }) do
                R.ctl_step = math.max(R.ctl_step, math.abs(cmd[ax] - prev[ax]))
            end
        end
        prev = cmd
        if t281 == nil and v <= 281.0 then t281 = p.t end
        local lines = st.dbg_lines
        if type(lines) == "table" and lines.stall ~= nil then
            R.stall_min = math.min(R.stall_min, lines.stall)
            if lines.stall < math.min(lines.left or math.huge, lines.rpm or math.huge) then
                R.stall_smallest = R.stall_smallest + 1
            end
        end
        if on ~= nil then on(p, st, cmd) end
    end)
    local out = { "CASE", name }
    local function kv(k, v) out[#out + 1] = k .. "=" .. show(v) end
    kv("hb", r.handback)
    kv("vmin", R.vmin) kv("vmax", R.vmax) kv("vend", r.plant.V * 3.6)
    kv("flown_first", flown_first) kv("flown_max", R.flown_max)
    kv("stored", r.state.speed_goal_mps * 3.6)
    kv("plan_a", R.plan_a) kv("plan_dx", R.plan_dx)
    kv("hmin", R.hmin) kv("hmax", R.hmax)
    kv("th_lo", R.th_lo) kv("th_hi", R.th_hi) kv("dth", R.dth)
    kv("nose_rate", r.max_theta_dot_star) kv("c_rate", r.max_c_rate) kv("ctl_step", R.ctl_step)
    kv("left", r.min_left) kv("spd_off", R.spd_off) kv("t281", t281)
    kv("stall_min", R.stall_min) kv("stall_smallest", R.stall_smallest)
    kv("band", r.state.in_band_speed)
    print(table.concat(out, " "))
end
function with_growth(opts, g)
    local o = {}
    for k, v in pairs(opts) do o[k] = v end
    o.growth = GROWTH[g]
    return o
end
"""


def _s6(calls: str, prefix: str = "") -> dict[str, dict[str, str]]:
    out = _run(_S6 + prefix + calls)
    cases: dict[str, dict[str, str]] = {}
    current: dict[str, str] = {}
    i = 0
    while i < len(out):
        if out[i] == "CASE":
            current = {}
            cases[out[i + 1]] = current
            i += 2
            continue
        key, value = out[i].split("=", 1)
        current[key] = value
        i += 1
    return cases


def _f(case: dict[str, str], key: str) -> float:
    value = _num(case[key])
    assert value is not None, (key, case)
    return value


# (ce) The bound from every source.

_CE = """
local function stored(kmh) return function(st, p) st.speed_goal_mps = kmh / 3.6; return st end end
local function limits_copy() local c = {} for k, v in pairs(LIMITS) do c[k] = v end return c end
s6("stored290", { v_kmh = 270, c = C6[270] }, stored(290), 60.0)
s6("stored320", { v_kmh = 270, c = C6[270] }, stored(320), 60.0)
s6("take290", { v_kmh = 290, c = 0.70 }, nil, 60.0)
s6("seed320", { v_kmh = 270, c = C6[270], seed = { speed_kmh = 320 } }, nil, 60.0)
local under = limits_copy()
under.max_ias_kmh = P.break_speed_goal_kmh - 20.0
s6("break", { v_kmh = 180, c = C6[180], limits = under }, stored(P.break_speed_goal_kmh), 60.0)
local F33 = pw({ { 0, 0 }, { 800, 0 }, { 2300, 495 }, { 9000, 495 } })
s6("lift", { v_kmh = 100, c = 0.0, h_m = 60, ground = F33 },
    function(st, p) st.alt_goal_m = 60.0; return st end, 60.0, with_cfg({ best_climb_kmh = 280 }))
local lowered = limits_copy()
local before, after
s6("lowered", { v_kmh = 280, c = C6[280], limits = lowered }, nil, 60.0, nil, nil,
    function(p, st, cmd)
        if p.steps == 263 then before = st.speed_goal_flown_mps * 3.6; lowered.max_ias_kmh = 260.0 end
        if p.steps == 264 then after = st.speed_goal_flown_mps * 3.6 end
    end)
print("CASE lowered_step before=" .. show(before) .. " after=" .. show(after))
"""

# One step from a take, each source: the stored goal at 290 and 320 km/h; a take at 290 km/h;
# the unpark seed at 320 km/h; the break's goal with the limit 20 km/h under it; the lift with a
# command of 100 km/h and `best_climb_kmh` at 280 km/h on steep ground.
_CE_STEP = (
    _BX_STEP
    + """
local function one(m, stored_kmh, limits, seed, profile)
    profile = profile or P
    local st = L.init_at_take(m, limits or LIMITS, COMMAND, seed, profile)
    if stored_kmh ~= nil then st.speed_goal_mps = stored_kmh / 3.6 end
    st = L.update(st, 0.038, m, limits or LIMITS, profile)
    return st.speed_goal_flown_mps * 3.6
end
local m270 = measured_at({ ias_mps = 270 / 3.6, v_t_mps = 270 / 3.6 })
local m290 = measured_at({ ias_mps = 290 / 3.6, v_t_mps = 290 / 3.6 })
local under = {} for k, v in pairs(LIMITS) do under[k] = v end
under.max_ias_kmh = P.break_speed_goal_kmh - 20.0
print(show(one(m270, 290)), show(one(m270, 320)), show(one(m290)),
    show(one(m270, nil, nil, { speed_kmh = 320 })),
    show(one(m270, P.break_speed_goal_kmh, under)),
    show(step(100, with_cfg({ best_climb_kmh = 280 })).speed_goal_flown_mps * 3.6))
"""
)


def test_ce_one_step_from_every_source_the_goal_flown_is_at_most_the_limit() -> None:
    """(ce), D13-1, one step each: a stored goal of 290 and 320 km/h, a take at 290 km/h, the
    unpark seed at 320 km/h fly 280 km/h; the break's speed goal (200 km/h) with the limit set
    20 km/h under it flies the limit; `speed_lift` with a command of 100 km/h and
    `best_climb_kmh` at 280 km/h on ground that asks flies above 100 km/h and at most 280 km/h."""
    got = _nums(_run(_CE_STEP))
    assert got[:4] == [pytest.approx(280.0, abs=1e-9)] * 4
    assert got[4] == pytest.approx(180.0, abs=1e-9)
    assert 100.0 < got[5] <= 280.0 + 1e-9


def test_ce_sixty_seconds_from_every_source_never_above_the_limit() -> None:
    """(ce), D13-1, 60 s on the toy each: the goal flown is at or under 280 km/h on every step
    (the break's under its lowered limit, 180 km/h), from the first step, with no hand-back. A
    take or an unpark seed stores the bounded goal (280 km/h); a goal stored later keeps what
    was written. With the limit lowered from 280 to 260 km/h in a hold at 280 km/h (step 263, 10 s
    in) the goal flown is 260 km/h on the next step, the speed plan gets there at no more than
    0.8 m/s^2 with no step of its value, and no control steps (bench: 0.004 per step at most)."""
    cases = _s6(_CE, _GROUND9)
    for name, limit in (
        ("stored290", 280.0),
        ("stored320", 280.0),
        ("take290", 280.0),
        ("seed320", 280.0),
        ("break", 180.0),
        ("lift", 280.0),
        ("lowered", 280.0),
    ):
        case = cases[name]
        assert case["hb"] == "nil", (name, case)
        assert _f(case, "flown_max") <= limit + 1e-9, (name, case)
    for name in ("stored290", "stored320", "take290", "seed320"):
        assert _f(cases[name], "flown_first") == pytest.approx(280.0, abs=1e-9), name
        assert _f(cases[name], "vmax") < 291.0, name
    assert _f(cases["take290"], "stored") == pytest.approx(280.0, abs=1e-9)
    assert _f(cases["seed320"], "stored") == pytest.approx(280.0, abs=1e-9)
    assert _f(cases["stored320"], "stored") == pytest.approx(320.0, abs=1e-9)
    assert _f(cases["break"], "flown_first") == pytest.approx(180.0, abs=1e-9)
    assert _f(cases["lift"], "flown_max") > 100.0
    low = cases["lowered"]
    step = cases["lowered_step"]
    assert _f(step, "before") == pytest.approx(280.0, abs=1e-9)
    assert _f(step, "after") == pytest.approx(260.0, abs=1e-9)
    assert _f(low, "vend") == pytest.approx(260.0, abs=0.5)
    assert _f(low, "plan_a") <= 0.8 + 1e-9
    assert _f(low, "plan_dx") <= 0.8 * 0.038 + 1e-9
    assert _f(low, "ctl_step") < 0.01
    assert _f(low, "c_rate") <= 0.4 + 1e-9


def test_ce_counterfactual_without_the_bound_290_is_flown() -> None:
    """(ce)'s counterfactual: with the bound gone (`speed_goal_bounded` the stored goal itself),
    a stored goal of 290 km/h is flown at 290 km/h; with it, 280 km/h. So the 280 km/h of the
    tests above is the bound's doing, not the toy's."""
    cases = _s6(
        """
local function stored(kmh) return function(st, p) st.speed_goal_mps = kmh / 3.6; return st end end
local L0 = dofile(LAW_PATH)
L0.speed_goal_bounded = function(s) return s end
s6("without", { v_kmh = 270, c = C6[270] }, stored(290), 60.0, P, L0)
s6("with", { v_kmh = 270, c = C6[270] }, stored(290), 60.0)
"""
    )
    assert _f(cases["without"], "flown_max") == pytest.approx(290.0, abs=1e-9)
    assert _f(cases["without"], "vend") == pytest.approx(290.0, abs=0.5)
    assert _f(cases["with"], "flown_max") == pytest.approx(280.0, abs=1e-9)


# (cf) A take above the bound.

_CF = """
for _, g in ipairs({ "measured", "inferred" }) do
    s6("take290_" .. g, with_growth({ v_kmh = 290, c = 0.70 }, g), nil, 40.0)
    s6("take300_" .. g, with_growth({ v_kmh = 300, c = 0.75 }, g), nil, 40.0)
end
s6("take290_c90", { v_kmh = 290, c = 0.90 }, nil, 40.0)
"""

_CF_CASES = (
    "take290_measured",
    "take290_inferred",
    "take300_measured",
    "take300_inferred",
    "take290_c90",
)


def test_cf_a_take_above_280_slows_to_it_smoothly() -> None:
    """(cf), D13-1: a take at 290 and at 300 km/h, level, both growth settings, and at 290 km/h
    with the collective at 0.90: the goal stored and flown is 280 km/h from the take; 281 km/h
    within 8 s (290) and 11 s (300) (bench: 5.7 to 5.9 s and 9.1 s); never under 277 km/h; the
    nose asked at no more than 6 deg/s; the collective at no more than 0.4 /s; height within
    5 m; `in_band_speed` true at the end; no hand-back."""
    cases = _s6(_CF)
    for name in _CF_CASES:
        case = cases[name]
        assert case["hb"] == "nil", (name, case)
        assert _f(case, "flown_first") == pytest.approx(280.0, abs=1e-9), name
        assert _f(case, "flown_max") == pytest.approx(280.0, abs=1e-9), name
        assert _f(case, "stored") == pytest.approx(280.0, abs=1e-9), name
        assert _f(case, "t281") <= (11.0 if name.startswith("take300") else 8.0), (
            name,
            case,
        )
        assert _f(case, "vmin") >= 277.0, (name, case)
        assert _f(case, "nose_rate") <= 6.0, (name, case)
        assert _f(case, "c_rate") <= 0.4 + 1e-9, (name, case)
        assert -5.0 <= _f(case, "hmin") and _f(case, "hmax") <= 5.0, (name, case)
        assert case["band"] == "true", (name, case)


def test_cf_the_take_writes_the_captured_command_and_stores_the_bound() -> None:
    """(cf): a take at 290 km/h on the toy writes the captured command exactly (nothing jumps);
    a take at 320 km/h, the take only, stores 280 km/h (320 km/h before amendment 13)."""
    out = _run(
        """
local function take_on_toy(kmh, c)
    local p = T.new({ cfg = CFG, v_kmh = kmh, c = c })
    local sig = S.new()
    local t = 0.0
    for _ = 1, 12 do S.sample(sig, t, T.raw(p), CFG); t = t + p.law_dt end
    local m = T.measured(p, sig, P)
    local command = { pitch = p.ck.s, roll = p.ck.l, collective = p.ck.c, pedals = -p.ck.d }
    local st = L.init_at_take(m, LIMITS, command, nil, P)
    local o = L.outputs(st, m, P)
    local same = o.pitch == command.pitch and o.roll == command.roll
        and o.collective == command.collective and o.pedals == command.pedals
    return st, same
end
local st290, same = take_on_toy(290, 0.70)
local st320 = take_on_toy(320, 0.80)
print(tostring(same), show(st290.speed_goal_mps * 3.6), show(st320.speed_goal_mps * 3.6),
    show(st320.ref_spd.x * 3.6))
"""
    )
    assert out[0] == "true"
    assert _nums(out[1:3]) == [pytest.approx(280.0, abs=1e-9)] * 2
    # The speed plan starts at the speed flown, so the excess leaves through its S-curve.
    assert _nums(out[3:4]) == [pytest.approx(320.0, abs=0.5)]


# (cg) 260, 270 and 280 km/h on the toy.

_CG = """
local function alt(d) return function(st, p) st.alt_goal_m = p.h + d; return st end end
for _, g in ipairs({ "measured", "inferred" }) do
    for _, v in ipairs({ 260, 270, 280 }) do
        local o = with_growth({ v_kmh = v, c = C6[v] }, g)
        s6("hold" .. v .. "_" .. g, o, nil, 60.0)
        s6("up" .. v .. "_" .. g, o, alt(100), 60.0)
        s6("down" .. v .. "_" .. g, o, alt(-100), 60.0)
    end
    s6("turn270_" .. g, with_growth({ v_kmh = 270, c = C6[270] }, g),
        function(st, p) st.heading_goal_deg = (p.psi + 90) % 360; return st end, 60.0)
end
"""


def test_cg_holds_climbs_descents_and_a_turn_at_260_to_280() -> None:
    """(cg): at 260, 270 and 280 km/h, both growth settings: a 60 s hold (the nose within 0.2
    deg), 100 m up and 100 m down, and a 90 deg turn at 270 km/h. Control left above 0.4
    throughout (bench: 0.53 the lowest, the descent at 280 km/h); the nose inside +-20 deg; the
    collective at no more than 0.4 /s; the speed within 2 km/h of its goal; no hand-back. The
    lowest control left of each case is printed, not pinned."""
    cases = _s6(_CG)
    assert len(cases) == 20
    for name, case in sorted(cases.items()):
        print(name, "control left lowest", case["left"])
        assert case["hb"] == "nil", (name, case)
        assert _f(case, "left") > 0.4, (name, case)
        assert -20.0 < _f(case, "th_lo") and _f(case, "th_hi") < 20.0, (name, case)
        assert _f(case, "c_rate") <= 0.4 + 1e-9, (name, case)
        assert _f(case, "spd_off") <= 2.0, (name, case)
        if name.startswith("hold"):
            assert _f(case, "dth") <= 0.2, (name, case)


def test_ch_the_blade_stall_line_is_silent_inside_the_cap() -> None:
    """(ch): in every case of (cf) and (cg) at or under 295 km/h the blade-stall line reads +0.4
    /s throughout and is never the smallest of the collective's lines; at 300 km/h it reads 0.3
    /s (the take at 300 km/h, and the function)."""
    cases = _s6(_CF + _CG)
    for name, case in cases.items():
        if name.startswith("take300"):
            assert _f(case, "stall_min") == pytest.approx(0.3, abs=0.01), (name, case)
            continue
        assert _f(case, "stall_min") == pytest.approx(0.4, abs=1e-9), (name, case)
        assert _f(case, "stall_smallest") == 0.0, (name, case)
    out = _run(
        "print(show(L.line_stall(300.0, LIMITS.retreating_blade_stall_ias_kmh"
        " - P.retreating_blade_stall_margin_kmh, CFG)))"
    )
    assert _nums(out) == [pytest.approx(0.3, abs=1e-9)]


# (ci) Non-finite.

_CI = """
local m = measured_at({ ias_mps = 250 / 3.6, v_t_mps = 250 / 3.6 })
local function one(stored, limits, band0)
    local st = take(m)
    st.in_band_speed = band0
    st.speed_goal_mps = stored
    local nx = L.update(st, 0.038, m, limits or LIMITS, P)
    local o = L.outputs(nx, m, P)
    local ok = true
    for _, v in ipairs({ o.pitch, o.roll, o.collective, o.pedals, nx.speed_goal_flown_mps,
        nx.ref_spd.x, nx.ref_spd.v }) do
        if not (v == v and v ~= math.huge and v ~= -math.huge) then ok = false end
    end
    print(show(nx.speed_goal_flown_mps * 3.6), show(st.ref_spd.x * 3.6), tostring(ok),
        tostring(nx.in_band_speed))
end
local bad = {} for k, v in pairs(LIMITS) do bad[k] = v end
bad.max_ias_kmh = NAN
one(NAN, nil, false)
one(math.huge, nil, true)
one(-math.huge, nil, false)
one(200 / 3.6, bad, true)
"""


def test_ci_a_non_finite_goal_or_limit_flies_the_speed_plan() -> None:
    """(ci), D13-1: a NaN and an infinite stored goal, and a NaN limit, one step each: the goal
    flown is the speed plan's present value (250 km/h, where the take put it), every output is
    finite, and `in_band_speed` keeps the value it had (set false and true before the step)."""
    out = _run(_CI)
    assert len(out) == 16
    for i, band0 in zip(
        range(0, 16, 4), ("false", "true", "false", "true"), strict=True
    ):
        flown, plan, ok, band = out[i : i + 4]
        assert _nums([flown, plan]) == [pytest.approx(250.0, abs=1e-9)] * 2, out[
            i : i + 4
        ]
        assert ok == "true", out[i : i + 4]
        assert band == band0, out[i : i + 4]


def test_the_trace_carries_the_speed_goal_flown() -> None:
    """1.23 D13-2: the trace line carries `ol_goal_spd` (last before amendment 14's seven fields
    and amendment 15's one),
    the speed goal flown in m/s: nil on the take's state (before the first step), 77.7778 (280
    km/h) one step after a take at 290 km/h."""
    out = _run(
        """
local m = measured_at({ ias_mps = 290 / 3.6, v_t_mps = 290 / 3.6 })
local st = take(m)
print(L.trace_fields(st))
print(L.trace_fields(L.update(st, 0.038, m, LIMITS, P)))
"""
    )
    n = len(out) // 2
    # Offsets count from the end; `ol_spare`, `ol_floor_f` and the three `ol_hover_*` fields trail.
    assert out[n - 14] == "ol_goal_spd=nil"
    assert out[2 * n - 14].split("=", 1)[0] == "ol_goal_spd"
    assert float(out[2 * n - 14].split("=", 1)[1]) == pytest.approx(
        280.0 / 3.6, abs=1e-4
    )


# ---------------------------------------------------------------------------------------------
# Slow flight and hover (plan 1.25): the content behind λ.

_S7 = """
-- A hover on the slow-flight toy (`T.new`'s `slow`): 0 km/h at 500 m, collective 0.4, right
-- pedal 0.45 (0.228 left of the 0.678 stop) unless `o` says otherwise; `so` the toy's options.
function hov(o, so)
    local t = { v_kmh = 0, h_m = 500, c = 0.4, d = -0.45, slow = so or {} }
    for k, v in pairs(o or {}) do t[k] = v end
    return t
end
function stored(kmh) return function(st, p) st.speed_goal_mps = kmh / 3.6; return st end end
local function fin(v) return type(v) == "number" and v == v and v ~= math.huge and v ~= -math.huge end
-- One case on the slow toy. Prints `CASE name` and, as key=value: hand-back; the forward ground
-- speed at the end and IAS at the end (km/h); the largest sideways ground speed from `late` s on
-- (m/s); the first time the ground speed read under 1 m/s (s); the height's range (AGL, m) and
-- the largest sink (m/s); the bank's range from `late` s on and its largest (deg); the nose's
-- range from `late` s on; the largest heading error against the heading goal from `late` s on
-- (deg); the fastest nose rate asked (deg/s); the largest step of any control (per step), and
-- from `late` s on;
-- right pedal left's lowest; the collective's highest; the first speed-up for control (s), how
-- many fired, the height then (m) and the sink's largest before it (m/s); the stored goal at the
-- end (km/h); the steps the pedal line bounded the collective; whether every command stayed
-- finite; the largest yaw rate (deg/s); the heading and height goals at the end; the speed plan's
-- largest step (m/s); the first time the ground speed reached 54 km/h after the speed-up (s);
-- `pedal_binding` at the end.
function s7(name, opts, goal, dur, profile, law, on, late)
    late = late or 0.0
    local R = { gsr = 0.0, hmin = math.huge, hmax = -math.huge, sink = 0.0, b_lo = math.huge,
        b_hi = -math.huge, bmax = 0.0, th_lo = math.huge, th_hi = -math.huge, herr = 0.0,
        step = 0.0, pmin = math.huge, cmax = -math.huge, fired_n = 0, sink_pre = 0.0, ped = 0,
        finite = true, rmax = 0.0, plan_dx = 0.0, step_late = 0.0 }
    local prev, prev_x, t_stop, fired, h_fire, t54
    local r = T.run_case(law or L, S, profile or P, opts, goal, dur, function(p, st, cmd)
        local f, sd = T.ground_speeds(p)
        local agl = T.agl(p)
        R.hmin, R.hmax = math.min(R.hmin, agl), math.max(R.hmax, agl)
        R.sink = math.max(R.sink, -p.w)
        if fired == nil then R.sink_pre = math.max(R.sink_pre, -p.w) end
        R.bmax = math.max(R.bmax, math.abs(p.phi))
        R.rmax = math.max(R.rmax, math.abs(p.r or 0.0))
        if t_stop == nil and math.sqrt(f * f + sd * sd) < 1.0 then t_stop = p.t end
        if p.t >= late then
            R.gsr = math.max(R.gsr, math.abs(sd))
            R.b_lo, R.b_hi = math.min(R.b_lo, p.phi), math.max(R.b_hi, p.phi)
            R.th_lo, R.th_hi = math.min(R.th_lo, p.theta), math.max(R.th_hi, p.theta)
            if fin(st.heading_goal_deg) then
                R.herr = math.max(R.herr, math.abs((p.psi - st.heading_goal_deg + 180.0) % 360.0 - 180.0))
            end
        end
        if prev ~= nil then
            for _, ax in ipairs({ "s", "l", "c", "d" }) do
                R.step = math.max(R.step, math.abs(cmd[ax] - prev[ax]))
                if p.t >= late then R.step_late = math.max(R.step_late, math.abs(cmd[ax] - prev[ax])) end
            end
        end
        prev = cmd
        if prev_x ~= nil then R.plan_dx = math.max(R.plan_dx, math.abs(st.ref_spd.x - prev_x)) end
        prev_x = st.ref_spd.x
        for _, ax in ipairs({ "s", "l", "c", "d" }) do
            if not fin(st.cmd[ax]) then R.finite = false end
        end
        if st.ped_left ~= nil then R.pmin = math.min(R.pmin, st.ped_left) end
        R.cmax = math.max(R.cmax, p.ck.c)
        if st.lim_reason == "ped" then R.ped = R.ped + 1 end
        if st.speed_up_now then
            R.fired_n = R.fired_n + 1
            if fired == nil then fired, h_fire = p.t, agl end
        end
        if fired ~= nil and t54 == nil and f * 3.6 >= 54.0 then t54 = p.t end
        if on ~= nil then on(p, st, cmd) end
    end)
    local fwd = T.ground_speeds(r.plant)
    local out = { "CASE", name }
    local function kv(k, v) out[#out + 1] = k .. "=" .. show(v) end
    kv("hb", r.handback)
    kv("gs_end", fwd * 3.6) kv("ias_end", r.plant.V * 3.6) kv("gsr", R.gsr) kv("t_stop", t_stop)
    kv("hmin", R.hmin) kv("hmax", R.hmax) kv("sink", R.sink)
    kv("b_lo", R.b_lo) kv("b_hi", R.b_hi) kv("bmax", R.bmax)
    kv("th_lo", R.th_lo) kv("th_hi", R.th_hi) kv("herr", R.herr)
    kv("nose_rate", r.max_theta_dot_star) kv("step", R.step) kv("step_late", R.step_late)
    kv("pmin", R.pmin) kv("cmax", R.cmax)
    kv("fired", fired) kv("fired_n", R.fired_n) kv("h_fire", h_fire) kv("sink_pre", R.sink_pre)
    kv("stored", r.state.speed_goal_mps * 3.6) kv("ped", R.ped) kv("finite", R.finite)
    kv("rmax", R.rmax) kv("hdg_goal", r.state.heading_goal_deg) kv("alt_goal", r.state.alt_goal_m)
    kv("plan_dx", R.plan_dx) kv("t54", t54) kv("pb", r.state.pedal_binding)
    print(table.concat(out, " "))
end
-- A hover turn from `psi0` to `goal` (deg): the first time the nose is within 2 deg of the goal
-- (s), the most it went past the goal the way it turned (deg), the bank's largest (deg), the
-- heading plan's fastest rate (deg/s), the height's range (m), right pedal left's lowest.
function turn7(name, psi0, goal, profile, dur)
    local dir = ((goal - psi0 + 180.0) % 360.0 - 180.0) > 0.0 and 1.0 or -1.0
    local t_in, over, bmax, vmax, hmin, hmax, pmin = nil, -math.huge, 0.0, 0.0, math.huge, -math.huge, math.huge
    T.run_case(L, S, profile or P, hov({ psi_deg = psi0 }),
        function(st, p) st.heading_goal_deg = goal; return st end, dur or 20.0, function(p, st)
            local e = (p.psi - goal + 180.0) % 360.0 - 180.0
            if t_in == nil and math.abs(e) <= 2.0 then t_in = p.t end
            over = math.max(over, dir * e)
            bmax = math.max(bmax, math.abs(p.phi))
            vmax = math.max(vmax, math.abs(st.ref_hdg.v))
            hmin, hmax = math.min(hmin, p.h), math.max(hmax, p.h)
            if st.ped_left ~= nil then pmin = math.min(pmin, st.ped_left) end
        end)
    print(table.concat({ "CASE", name, "t_in=" .. show(t_in), "over=" .. show(over),
        "bmax=" .. show(bmax), "vmax=" .. show(vmax), "hmin=" .. show(hmin), "hmax=" .. show(hmax),
        "pmin=" .. show(pmin) }, " "))
end
"""


def _s7(calls: str) -> dict[str, dict[str, str]]:
    return _s6(calls, _S7)


# (ck) The speed goal's bound and the climb's open end.


def test_ck_the_speed_goal_is_bounded_0_to_the_limit_and_the_climb_opens_from_100() -> (
    None
):
    """(ck), D14-1: with `slow` on a stored goal of 0, 40 and 99 km/h is kept, 100 and 280 too,
    290 is 280 and a negative one 0; NaN and both infinities are no goal (nil, as (ci)).
    `climb_open` reads 0 under 100 km/h and its old values from 100 to 135 km/h
    (`climb_open_lo_kmh`). The `slow` 0 counterfactual went with the switch (plan 1.28)."""
    out = _run(
        """
for _, kmh in ipairs({ 0, 40, 99, 100, 280, 290, -10 }) do
    io.write(show(L.speed_goal_bounded(kmh / 3.6, CFG, LIMITS) * 3.6), " ")
end
for _, x in ipairs({ NAN, math.huge, -math.huge }) do
    io.write(tostring(L.speed_goal_bounded(x, CFG, LIMITS)), " ")
end
for _, kmh in ipairs({ 0, 60, 99, 100, 117.5, 135, 150 }) do
    io.write(show(L.climb_open(kmh, CFG)), " ")
end
print()
"""
    )
    assert _nums(out[0:7]) == [
        pytest.approx(v, abs=1e-9) for v in (0, 40, 99, 100, 280, 280, 0)
    ]
    assert out[7:10] == ["nil", "nil", "nil"]
    assert _nums(out[10:17]) == [0.0, 0.0, 0.0, 0.0, pytest.approx(0.5), 1.0, 1.0]


def test_ck_a_slow_goal_is_flown_as_stored() -> None:
    """(ck), the bench: from 120 km/h on the slow toy, a stored goal of 0, 40 and 99 km/h is
    flown as stored (the ground speed at the end within 3 km/h). The `slow` 0 counterfactual
    went with the switch (plan 1.28)."""
    cases = _s7(
        """
for _, k in ipairs({ 0, 40, 99 }) do
    s7("g" .. k, hov({ v_kmh = 120, c = 0.3, d = -0.2 }), stored(k), 130.0)
end
"""
    )
    for kmh in (0, 40, 99):
        case = cases[f"g{kmh}"]
        print(f"g{kmh}", case["gs_end"], case["t_stop"])
        assert case["hb"] == "nil", case
        assert _f(case, "gs_end") == pytest.approx(kmh, abs=3.0), case


# (cl) The digest: nothing at or above 80 km/h moves.

#: The digests of `_DIGEST9`'s, `_DIGEST12`'s and `_DIGEST10A`'s scenarios with the shipped
#: profile on the law of 1.23 (this branch at e41def36, before amendment 14), recorded with
#: this file's own `_digest9("P")`, `_digest12("P")` and `_digest10a("P")` on scratch copies of
#: that commit's law, profile and toy (luajit, 2026-12-11).
_DIGEST9_LAW_123 = "40bad3d6518f20fe786a6bd41acd716b0e7956108da528409e5e5fe7c1f2b0bb"
_DIGEST12_LAW_123 = "1be0decdf731c3b4622e5fdfd7c109b5f739546b1d24b93cdc2a1953940129cd"
_DIGEST10A_LAW_123 = "63c2b0c97bfd1a7274c7e65496e8cf992e85917b7e014070a030275dfe2fa659"

#: Slow flight on the toy without `slow` (λ handed, from 120 km/h to a stored 40 km/h): the
#: commands every step, 40 s.
_DIGEST14 = """
local function scenario14(profile)
    local out = {}
    T.run_case(L, S, profile, { v_kmh = 120, c = 0.3 }, function(st, p)
        st.speed_goal_mps = 40.0 / 3.6; return st end, 40.0, function(p, st, cmd)
            out[#out + 1] = string.format("%.17g %.17g %.17g %.17g %.17g", cmd.s, cmd.l, cmd.c, cmd.d,
                st.ref_spd.x)
        end)
    return table.concat(out, "\\n")
end
"""

#: `_DIGEST14`'s scenario on the law of 1.23 (e41def36, scratch copies as above), recorded
#: 2026-12-11: there the goal is bounded at 100 km/h.
_DIGEST14_LAW_123 = "8400fc55458c8e5fabc991dbf08161dccd2f1a77bb335f2f46048c17d679bb23"


def _digest14(profile: str) -> str:
    out = _run(_DIGEST14 + f"io.write(scenario14({profile}))")
    return hashlib.sha256(" ".join(out).encode()).hexdigest()


def test_cl_at_80_and_up_nothing_moves() -> None:
    """(cl), D14-11: the three scenarios that stay at or above 80 km/h are the law of 1.23 bit
    for bit (λ 1 throughout); the slow scenario moves. Every other bench case was checked the
    same way when the stage was built (each test's driver output recorded on e41def36 and on the
    build: none moved but the trace lines, `implementation-stage1.md`). The `slow` 0 half (the
    law of 1.23 for every scenario) went with the switch (plan 1.28)."""
    assert _digest9("P") == _DIGEST9_LAW_123
    assert _digest12("P") == _DIGEST12_LAW_123
    assert _digest10a("P") == _DIGEST10A_LAW_123
    assert _digest14("P") != _DIGEST14_LAW_123


# (cm) 150 km/h to "speed 0" and back.


def test_cm_150_to_rest_and_back_steps_nothing() -> None:
    """(cm): 150 km/h to "speed 0", level at 500 m, and at 110 s back to 150 km/h: no step in any
    control (0.02 per step at most) or in the speed plan (its own bound per step) through 25 and
    80 km/h either way; the height within 10 %; the nose asked at no more than 6 deg/s; the
    heading within 2 deg; the ground speed under 1 m/s before 110 s and 150 km/h again at the
    end. The times are printed, not pinned (the plan's "within 60 s of the command" is under
    its own reckoning of the plan, about 70 s: D14-3, 0.42 m/s^2 at rest)."""
    cases = _s7(
        """
s7("cm", hov({ v_kmh = 150, c = 0.3, d = -0.2 }), stored(0), 220.0, nil, nil, function(p, st)
    if p.steps == 2895 then st.speed_goal_mps = 150.0 / 3.6 end
end)
"""
    )
    case = cases["cm"]
    print("cm stopped at", case["t_stop"], "s; IAS at the end", case["ias_end"])
    assert case["hb"] == "nil" and case["finite"] == "true", case
    assert _f(case, "step") < 0.02, case
    assert _f(case, "plan_dx") <= 1.4 * 0.038 + 1e-9, case
    assert 450.0 <= _f(case, "hmin") and _f(case, "hmax") <= 550.0, case
    assert _f(case, "nose_rate") <= 6.0 + 1e-9, case
    assert _f(case, "herr") <= 2.0, case
    assert _f(case, "t_stop") < 110.0, case
    assert _f(case, "ias_end") == pytest.approx(150.0, abs=5.0), case


# (cn) A hover hold with a steady side wind.


def test_cn_a_hover_hold_in_a_side_wind() -> None:
    """(cn): 60 s of hover with a steady 5 m/s wind from the side on the toy: from 20 s on the
    sideways ground speed under 0.5 m/s, the bank steady (within 1 deg) and under 5 deg, the
    heading within 2 deg, the controls nearly still (0.005 per step); the height within 10 %
    throughout.
    The drift hold does it: with `k_drift_hold` 0 the sideways speed the wind's first push left
    stays (bench 0.44 m/s; with the hold 0.0004), since the law then holds the sideways
    acceleration at zero and no more."""
    cases = _s7(
        """
s7("wind", hov({}, { wind_e = 5.0 }), nil, 60.0, nil, nil, nil, 20.0)
local P0 = {} for k, v in pairs(P) do P0[k] = v end
P0.k_drift_hold = 0.0
s7("nohold", hov({}, { wind_e = 5.0 }), nil, 60.0, P0, nil, nil, 20.0)
"""
    )
    case = cases["wind"]
    assert case["hb"] == "nil" and case["finite"] == "true", case
    assert _f(case, "gsr") < 0.5, case
    assert _f(case, "b_hi") - _f(case, "b_lo") <= 1.0, case
    assert _f(case, "bmax") < 5.0, case
    assert _f(case, "herr") <= 2.0, case
    assert 450.0 <= _f(case, "hmin") and _f(case, "hmax") <= 550.0, case
    assert _f(case, "step_late") < 0.005, case
    assert _f(case, "gsr") < 0.05, case
    assert _f(cases["nohold"], "gsr") > 0.2, cases["nohold"]


# (co) Hover turns.

_CO = """
turn7("right", 0.0, 45.0)
turn7("back_r", 45.0, 0.0)
turn7("left", 0.0, 315.0)
turn7("back_l", 315.0, 0.0)
turn7("short", 0.0, 45.0, with_cfg({ ped_stop_test = 0.17 }), 40.0)
"""


def test_co_hover_turns_end_inside_10_s_level_and_at_height() -> None:
    """(co), D14-5: 45 deg right, back, 45 deg left, back, each from a hover: the nose within 2
    deg inside 10 s, no bank beyond what the drift hold asks (still air: under 1 deg), the height
    within 10 %. With `ped_stop_test` leaving 0.06 of pedal the right turn's plan runs at 30 % to
    40 % of 8 deg/s and the turn still ends (the nose within 2 deg inside 40 s)."""
    cases = _s6(_CO, _S7)
    for name in ("right", "back_r", "left", "back_l"):
        case = cases[name]
        print(
            name,
            "within 2 deg at",
            case["t_in"],
            "s, past the goal",
            case["over"],
            "deg",
        )
        assert _f(case, "t_in") <= 10.0, (name, case)
        assert _f(case, "bmax") < 1.0, (name, case)
        assert _f(case, "hmin") >= 450.0 and _f(case, "hmax") <= 550.0, (name, case)
        assert _f(case, "vmax") <= 8.0 + 1e-9, (name, case)
    short = cases["short"]
    assert 0.3 * 8.0 - 1e-9 <= _f(short, "vmax") <= 0.4 * 8.0 + 1e-9, short
    assert _f(short, "t_in") <= 40.0, short


@pytest.mark.xfail(
    strict=True,
    reason=(
        "(co)'s 'no overshoot past 2 deg' on the toy, untuned: the nose passes the goal by 2.13 "
        "deg (right) and 2.23 deg (left) at the toy's hover yaw damping 0.5 /s (1.62 and 1.48 at "
        "0.3 /s; 2.76 and 3.76 at 1.0 /s). Today's hover yaw loop, carried as it is; card 12 B2 "
        "reads it in flight."
    ),
)
def test_co_recorded_a_hover_turn_passes_its_goal_by_no_more_than_2_deg() -> None:
    cases = _s6(_CO, _S7)
    for name in ("right", "back_r", "left", "back_l"):
        assert _f(cases[name], "over") <= 2.0, (name, cases[name])


# (cp) The λ sweep.


def test_cp_a_lambda_sweep_from_rest_is_finite_and_the_heading_plan_is_calm_at_rest() -> (
    None
):
    """(cp): one step from a take at 0, 10, 25, 40, 60, 80 and 100 km/h (λ and the ground speeds
    as the estimator gives them, a 10 deg sideslip): every output finite. At 0 km/h the heading
    plan's top rate is under 30 deg/s and its jerk under 20 deg/s^3 (8 and 8); the counterfactual,
    the same row at λ 1, is the bank's turn at 1 m/s (over 100 deg/s) and 195 deg/s^3 times the
    low-speed schedule's 0.3 (the plan's 195 is before the schedule). The
    steered heading at 0 km/h is the nose's, with the sideslip 15 deg off where the take found
    it (the offset is 10 deg since amendment 15: at λ 0 the rest in use is 0 deg). `drift_hold`: -0.3 m/s^2 per m/s of drift, at most what 5 deg of bank gives, 0 for a
    missing sideways ground speed."""
    out = _run(
        """
local function m_at(kmh)
    local v = kmh / 3.6
    return measured_at({ ias_mps = v, v_t_mps = v, v_g = v, v_g_f = v, v_g_r = 0.0,
        lambda = T.lambda(v, P), sideslip_deg = 10.0, sideslip_valid = true,
        pedal_ceiling_positive = 0.678 })
end
local ok = true
for _, kmh in ipairs({ 0, 10, 25, 40, 60, 80, 100 }) do
    local m = m_at(kmh)
    local nx = L.update(take(m), 0.038, m, LIMITS, P)
    local o = L.outputs(nx, m, P)
    for _, v in ipairs({ o.pitch, o.roll, o.collective, o.pedals, nx.ref_hdg.x, nx.ref_spd.x }) do
        if not (v == v and v ~= math.huge and v ~= -math.huge) then ok = false end
    end
end
local st = take(m_at(0))
local row = L.heading_plan_row(st, 0.0, 0.0, 0.0, LIMITS, P)
local row1 = L.heading_plan_row(st, 0.0, 0.0, 1.0, LIMITS, P)
local m0 = m_at(0)
local m0b = m_at(0)
m0b.sideslip_deg = -5.0
local nx0 = L.update(take(m0b), 0.038, m0, LIMITS, P)
print(tostring(ok), show(row.v_hi), show(-row.v_lo), show(row.j_max), show(row1.v_hi), show(row1.j_max),
    show(nx0.dbg_psi_s), show(m0.psi_deg), show(nx0.beta_off), show(L.drift_hold(1.0, P)),
    show(L.drift_hold(10.0, P)), show(L.drift_hold(-10.0, P)), show(L.drift_hold(NAN, P)))
"""
    )
    assert out[0] == "true"
    v_hi, v_lo, j_max, v1, j1, psi_s, psi = _nums(out[1:8])
    assert v_hi < 30.0 and v_lo < 30.0 and j_max < 20.0
    assert v1 > 100.0 and j1 == pytest.approx(3.4 * 180.0 / math.pi * 0.3, abs=0.01)
    assert psi_s == pytest.approx(psi, abs=1e-9)
    beta_off, d1, d10, dm10, dnan = _nums(out[8:13])
    # 1.26 D15-6: at λ 0 the sideslip at rest in use is 0 deg, so the offset is the sideslip
    # itself (10 deg; 15 deg off the take's rest before amendment 15).
    assert beta_off == pytest.approx(10.0, abs=1e-9)
    cap = 9.81 * math.tan(math.radians(5.0))
    assert (
        d1 == pytest.approx(-0.3)
        and d10 == pytest.approx(-cap)
        and dm10 == pytest.approx(cap)
    )
    assert dnan == 0.0


def test_cp_near_hover_the_trim_does_not_learn_and_a_missing_yaw_rate_holds_the_pedals() -> (
    None
):
    """D14-5, D14-6: at rest (λ 0) 10 s with the sideslip 5 deg from where the take found it,
    everything else at rest: the sideslip at rest's trim stays where the take put it (it learns
    only at λ 1), with the ball's learner (shipped) and without it (`ball_per_deg_k` 0). With the yaw rate missing near hover the pedal axis is missing for the step
    (NaN, the output hold); at λ 1 the pedals still move without it."""
    out = _run(
        """
local function m_at(kmh, over)
    local v = kmh / 3.6
    local o = { ias_mps = v, v_t_mps = v, v_g = v, v_g_f = v, v_g_r = 0.0, lambda = T.lambda(v, P),
        sideslip_deg = 0.0, sideslip_valid = true, pedal_ceiling_positive = 0.678 }
    for k, x in pairs(over or {}) do o[k] = x end
    return measured_at(o)
end
local m = m_at(0, { sideslip_deg = 5.0 })
local trims = {}
for _, prof in ipairs({ P, with_cfg({ ball_per_deg_k = 0 }) }) do
    local st = take(m_at(0), prof)
    trims[#trims + 1] = show(st.beta_trim)
    for i = 1, 263 do st = L.update(st, 0.038, live_ball(m, i), LIMITS, prof) end
    trims[#trims + 1] = show(st.beta_trim)
end
local gone = { psi_dot_deg_s = NAN, r_deg_s = NAN }
local o0 = L.outputs(L.update(take(m_at(0)), 0.038, m_at(0, gone), LIMITS, P), m_at(0, gone), P)
local o1 = L.outputs(L.update(take(m_at(200)), 0.038, m_at(200, gone), LIMITS, P), m_at(200, gone), P)
print(table.concat(trims, " "), show(o0.pedals), show(o1.pedals))
"""
    )
    assert out[0] == out[1] and out[2] == out[3]
    assert out[4] == "nan"
    assert out[5] != "nan"


# (cq) The pedal line.


def test_cq_the_pedal_line() -> None:
    """(cq), D14-7: 0.27 /s at 0.118 of pedal left, 0 at 0.05; negative on the stop only while
    the height is inside its band (`hold` above 0); the full pace (0.4 /s) at 80 km/h whatever
    the pedal; no line (nil) for a missing pedal reading (1.26 D15-1); no step anywhere on a sweep of pedal
    left and speed. `sink_room`: 1 well under the sink bound, 0 at it, and 0 with the vertical
    speed or acceleration missing (no lowering)."""
    out = _run(
        """
local function lp(left, kmh, hold, room) return L.line_ped(left, kmh, hold, room, CFG, P) end
io.write(show(lp(0.118, 0, 1, 1)), " ", show(lp(0.05, 0, 1, 1)), " ", show(lp(-0.02, 0, 1, 1)), " ",
    show(lp(-0.02, 0, 0, 1)), " ", show(lp(-0.02, 0, 1, 0)), " ", show(lp(-0.02, 80, 1, 1)), " ",
    show(lp(0.118, 100, 1, 1)), " ", show(lp(nil, 0, 1, 1)), " ", show(lp(nil, 70, 1, 1)), " ")
local big = 0.0
for _, hold in ipairs({ 0.0, 0.5, 1.0 }) do
    local prev_row = nil
    for i = 0, 200 do
        local kmh = i * 0.5
        local prev = nil
        local row = {}
        for j = 0, 100 do
            local v = lp(-0.2 + j * 0.005, kmh, hold, 1.0)
            row[j] = v
            if prev ~= nil then big = math.max(big, math.abs(v - prev)) end
            if prev_row ~= nil then big = math.max(big, math.abs(v - prev_row[j])) end
            prev = v
        end
        prev_row = row
    end
end
io.write(show(big), " ")
local function room(w, a_u) return L.sink_room(2.0, w, a_u, 0.0, CFG) end
print(show(room(0.0, 0.0)), show(room(-2.0, 0.0)), show(room(-1.0, -0.3)), show(room(NAN, 0.0)),
    show(room(0.0, NAN)))
"""
    )
    got = _nums(out[0:7])
    assert got[0] == pytest.approx(4.0 * 0.068, abs=1e-9)
    assert got[1] == pytest.approx(0.0, abs=1e-12)
    assert got[2] == pytest.approx(-0.28, abs=1e-9)
    assert got[3] == 0.0 and got[4] == 0.0
    assert got[5] == pytest.approx(0.4) and got[6] == pytest.approx(0.4)
    # 1.26 D15-1 (of D14-7): a missing pedal left is no line at all, not "no raise".
    assert out[7:9] == ["nil", "nil"]
    # The largest change between neighbours 0.005 of pedal or 0.5 km/h apart: k_ped x 0.005, or
    # the pace over the 20 km/h fade per 0.5 km/h.
    assert _nums(out[9:10])[0] <= 0.021
    rooms = _nums(out[10:15])
    assert rooms[0] == 1.0 and rooms[1] == 0.0 and rooms[3] == 0.0 and rooms[4] == 0.0
    # -1.0 m/s with the lift row taking 0.3 m/s^2: heading for 2.0 m/s (0.3 / 0.3), the bound.
    assert rooms[2] == pytest.approx(0.0, abs=1e-9)


def test_cq_the_pedal_on_its_stop_never_sinks_past_the_bound() -> None:
    """D14-7's sink bound (U105, "keep the descend rate within limit"): a hover at 500 m with
    `ped_stop_test` reading the pedal past its stop (0.15): the pedal line brings the collective
    down, and the sink stays at the sink bound by speed (2.0 m/s at rest, the height plan's own)
    until the speed-up takes over (bench: 2.003 m/s; 0.01 m/s allowed). Counterfactual: with
    `sink_room` 1 the same case sinks at 2.86 m/s."""
    cases = _s7(
        """
local L0 = dofile(LAW_PATH)
L0.sink_room = function() return 1.0 end
local P15 = with_cfg({ ped_stop_test = 0.15 })
s7("bound", hov({ d = -0.56 }), nil, 40.0, P15)
s7("without", hov({ d = -0.56 }), nil, 40.0, P15, L0)
"""
    )
    bound, without = cases["bound"], cases["without"]
    print(
        "sink before the speed-up",
        bound["sink_pre"],
        "without the bound",
        without["sink_pre"],
    )
    assert bound["hb"] == "nil", bound
    assert _f(bound, "ped") > 0, bound
    assert _f(bound, "sink_pre") <= 2.0 + 0.01, bound
    assert _f(without, "sink_pre") > 2.5, without


# (cr) A climb in the hover with the pedal's stop near.


def test_cr_a_hover_climb_with_the_stop_near_is_slower_and_still_ends() -> None:
    """(cr): "altitude 600" from a hover at 500 m with 0.118 of right pedal left (the measured
    hover): the collective rises until the pedal line closes (0.05 left) and no further (0.584
    = 0.4 + 0.068 / 0.37), the nose stays within 5 deg, the climb ends (height within 10 % of
    600 m by 150 s), and nothing speeds up or is said."""
    cases = _s7(
        """
s7("cr", hov({ d = -0.56 }), function(st, p) st.alt_goal_m = 600.0; return st end, 150.0)
"""
    )
    case = cases["cr"]
    assert case["hb"] == "nil", case
    assert _f(case, "ped") > 0, case
    assert _f(case, "cmax") <= 0.4 + 0.068 / 0.37 + 0.005, case
    assert _f(case, "pmin") >= 0.05 - 0.002, case
    assert _f(case, "herr") <= 5.0, case
    assert _f(case, "hmax") >= 540.0 and _f(case, "hmax") <= 660.0, case
    assert _f(case, "fired_n") == 0 and case["pb"] == "false", case


# (cs) The speed-up for control.

_CS_UNIT = """
local function hover_m(over)
    local o = { ias_mps = 0.0, v_t_mps = 0.0, v_g = 0.0, v_g_f = 0.0, v_g_r = 0.0, lambda = 0.0,
        pedal_ceiling_positive = 0.678, psi_deg = 100.0, psi_dot_deg_s = -1.0, r_deg_s = -1.0,
        h_m = 500.0, asl_m = 600.0, w_mps = 0.0, pitch_deg = 0.0 }
    for k, v in pairs(over or {}) do o[k] = v end
    return measured_at(o)
end
-- The command: right pedal at 0.65 (0.028 left of 0.678).
local CMD = { pitch = 0.05, roll = -0.02, collective = 0.40, pedals = 0.65 }
-- A hover state with the nose 6 deg left of a held heading plan (clause (a)) unless `setup`
-- changes it, the clock at `clock`; `n` steps; prints whether it fired, the clock, the stored
-- goal (km/h), `pedal_binding`, the heading and height goals.
function one(name, m, clock, n, setup, profile, cmd)
    profile = profile or P
    local st = L.init_at_take(m, LIMITS, cmd or CMD, nil, profile)
    st.heading_goal_deg = 106.0
    st.ref_hdg = { x = 106.0, v = 0.0, a = 0.0 }
    st.yaw_out = clock
    if setup ~= nil then setup(st) end
    local hdg, alt = st.heading_goal_deg, st.alt_goal_m
    local fired = false
    for _ = 1, n do
        st = L.update(st, 0.038, m, LIMITS, profile)
        if st.speed_up_now then fired = true end
    end
    print("CASE " .. name .. " fired=" .. tostring(fired) .. " clock=" .. show(st.yaw_out)
        .. " stored=" .. show(st.speed_goal_mps * 3.6) .. " pb=" .. tostring(st.pedal_binding)
        .. " hdg=" .. tostring(st.heading_goal_deg == hdg) .. " alt=" .. tostring(st.alt_goal_m == alt))
end
"""


def test_cs_each_clause_alone_fires_once_and_touches_no_other_goal() -> None:
    """(cs), D14-8, one step from a clock at 0.99 s: (a) the nose 6 deg left of the heading plan
    and still going; (b) the height under its band and sinking; (c) the floor asking with the
    pedal line shut. Each: the stored goal becomes 60 km/h once, `pedal_binding` true in that
    step, the heading and height goals unchanged, the clock back to 0. And with none of them (the
    nose 4 deg left) nothing fires and the clock is 0."""
    cases = _s6(
        _CS_UNIT
        + """
one("nose", hover_m(), 0.99, 1)
one("low", hover_m({ psi_dot_deg_s = 0.0, r_deg_s = 0.0, w_mps = -1.0 }), 0.99, 1, function(st)
    st.heading_goal_deg = 100.0; st.ref_hdg = { x = 100.0, v = 0.0, a = 0.0 }; st.alt_goal_m = 600.0
end)
one("floor", hover_m({ psi_dot_deg_s = 0.0, r_deg_s = 0.0, h_m = 44.0, asl_m = 144.0, w_mps = -3.0 }),
    0.99, 1, function(st)
    st.heading_goal_deg = 100.0; st.ref_hdg = { x = 100.0, v = 0.0, a = 0.0 }; st.alt_goal_m = 45.0
end)
one("none", hover_m(), 0.99, 1, function(st)
    st.heading_goal_deg = 104.0; st.ref_hdg = { x = 104.0, v = 0.0, a = 0.0 }
end)
"""
    )
    for name in ("nose", "low", "floor"):
        case = cases[name]
        assert case["fired"] == "true", (name, case)
        assert _f(case, "stored") == pytest.approx(60.0, abs=1e-9), (name, case)
        assert case["pb"] == "true", (name, case)
        assert case["hdg"] == "true" and case["alt"] == "true", (name, case)
        assert _f(case, "clock") == 0.0, (name, case)
    assert cases["none"]["fired"] == "false" and _f(cases["none"], "clock") == 0.0


def test_cs_not_fired_short_slow_turn_fast_goal_or_fast() -> None:
    """(cs), not fired: the nose clause for 0.8 s (21 steps from 0; 27 steps does fire); a slow
    right turn with the pedal short (the nose on the plan); a goal already at 80 km/h; IAS at
    70 km/h (with a goal of 0); the pedal with room (0.228 left); the nose 6 deg left but coming
    back."""
    cases = _s6(
        _CS_UNIT
        + """
one("short", hover_m(), 0.0, 21)
one("long", hover_m(), 0.0, 27)
one("turn", hover_m({ psi_dot_deg_s = 2.4, r_deg_s = 2.4 }), 0.99, 1, function(st)
    st.heading_goal_deg = 145.0; st.ref_hdg = { x = 100.0, v = 2.4, a = 0.0 }
end)
one("goal80", hover_m(), 0.99, 1, function(st) st.speed_goal_mps = 80 / 3.6; st.yaw_goal_seen = st.speed_goal_mps end)
one("ias70", hover_m({ ias_mps = 70 / 3.6, v_t_mps = 70 / 3.6, v_g_f = 70 / 3.6, lambda = T.lambda(70 / 3.6, P) }),
    0.99, 1, function(st) st.speed_goal_mps = 0.0; st.yaw_goal_seen = 0.0 end)
one("room", hover_m(), 0.99, 1, nil, nil, { pitch = 0.05, roll = -0.02, collective = 0.40, pedals = 0.45 })
one("back", hover_m({ psi_dot_deg_s = 1.0, r_deg_s = 1.0 }), 0.99, 1)
"""
    )
    assert cases["short"]["fired"] == "false" and _f(cases["short"], "clock") > 0.79
    assert cases["long"]["fired"] == "true"
    for name in ("turn", "goal80", "ias70", "room", "back"):
        assert cases[name]["fired"] == "false", (name, cases[name])


def test_ct_a_missing_reading_makes_its_own_clause_false() -> None:
    """(ct) for the speed-up, D14-8, as changed by (dc) (1.26 D15-1): from a clock at 0.99 s with
    each clause otherwise met, the yaw rate missing (the nose clause) and the vertical speed
    missing (the height clause) each fire nothing, as do NaN in their place. The learnt stop
    missing or NaN: the profile's seed (0.678, the stop given here) stands in, so the nose
    clause fires as with it present. The seed taken out of the profile as well: no pedal
    content, nothing fires. *Superseded: "the learnt stop missing fires nothing" (D14-7's
    "missing means no pedal").*"""
    cases = _s6(
        _CS_UNIT
        + """
local NOSEED = {} for k, v in pairs(P) do NOSEED[k] = v end
NOSEED.pedal_ceiling_seed_positive = nil
for _, bad in ipairs({ { "nil", nil }, { "nan", NAN } }) do
    local x = bad[2]
    one("rate_" .. bad[1], hover_m({ psi_dot_deg_s = x or NAN, r_deg_s = x or NAN }), 0.99, 1)
    one("w_" .. bad[1], hover_m({ psi_dot_deg_s = 0.0, r_deg_s = 0.0, w_mps = x or NAN }), 0.99, 1,
        function(st)
            st.heading_goal_deg = 100.0; st.ref_hdg = { x = 100.0, v = 0.0, a = 0.0 }
            st.alt_goal_m = 600.0
        end)
    local m = hover_m()
    m.pedal_ceiling_positive = x
    one("seed_" .. bad[1], m, 0.99, 1)
    one("stop_" .. bad[1], m, 0.99, 1, nil, NOSEED)
end
"""
    )
    assert len(cases) == 8
    for name, case in cases.items():
        if name.startswith("seed_"):
            assert case["fired"] == "true", (name, case)
        else:
            assert case["fired"] == "false", (name, case)


def test_cs_the_speed_up_on_the_toy() -> None:
    """(cs), the bench (card 12 B6's case): a hover at 500 m with `ped_stop_test` 0.12 (the pedal
    reads on its stop): the pedal line brings the collective down, the height reaches the bottom
    of its band and the speed-up fires before 440 m, once; 60 km/h (54, the band) within 15 s; the
    nose asked at no more than 6 deg/s; never under the floor line; the heading and height goals
    unchanged; `pedal_binding` false again once at 60 km/h. A new speed goal 3 s into it wins: the
    stored goal is the player's and `pedal_binding` false on the next step."""
    cases = _s7(
        """
local P12 = with_cfg({ ped_stop_test = 0.12 })
s7("b6", hov({ d = -0.56 }), nil, 70.0, P12)
local fired_at, after = nil, nil
s7("new", hov({ d = -0.56 }), nil, 40.0, P12, nil, function(p, st)
    if st.speed_up_now and fired_at == nil then fired_at = p.steps end
    if fired_at ~= nil and p.steps == fired_at + 79 then st.speed_goal_mps = 30.0 / 3.6 end
    if fired_at ~= nil and p.steps == fired_at + 80 then
        after = string.format("%s %s", show(st.speed_goal_mps * 3.6), tostring(st.pedal_binding))
    end
end)
print("CASE new_after s=" .. (after or "nil"):gsub(" ", " pb="))
"""
    )
    case = cases["b6"]
    print(
        "b6 fired at",
        case["fired"],
        "s at",
        case["h_fire"],
        "m; 54 km/h at",
        case["t54"],
    )
    assert case["hb"] == "nil" and case["finite"] == "true", case
    assert _f(case, "fired_n") == 1, case
    assert 440.0 <= _f(case, "h_fire") <= 450.0 + 1e-9, case
    assert _f(case, "t54") - _f(case, "fired") <= 15.0, case
    assert _f(case, "nose_rate") <= 6.0 + 1e-9, case
    assert _f(case, "hmin") >= 47.5, case
    assert _f(case, "hdg_goal") == pytest.approx(0.0, abs=1e-9), case
    assert _f(case, "alt_goal") == pytest.approx(500.0, abs=0.5), case
    assert _f(case, "stored") == pytest.approx(60.0, abs=1e-9), case
    assert case["pb"] == "false", case
    after = cases["new_after"]
    assert _f(after, "s") == pytest.approx(30.0, abs=1e-9), after
    assert after["pb"] == "false", after


# (ct) Missing signals on the toy.


@pytest.mark.parametrize(
    "field", ["lambda", "v_g_f", "v_g_r", "psi_dot_deg_s", "pedal_ceiling_positive"]
)
@pytest.mark.parametrize("bad", ["nil", "NAN"])
def test_ct_a_missing_signal_near_hover_stays_finite(field: str, bad: str) -> None:
    """(ct): in a hover with a 5 m/s side wind and 0.06 of pedal read left (`ped_stop_test`
    0.17), each of the two ground speeds, the yaw rate (with `r_deg_s`) and the learnt stop
    missing or NaN for one step at 3 s and for 2 s from 6 s: every command stays finite, nothing
    hands back and the speed-up does not fire. λ the same, with the pedal's whole room: the law
    flies the forward content (λ read 1) for those steps. (With the pedal read short, 2 s of the
    forward content at rest lets the nose go and the speed-up fires on the nose, as it should:
    the missing λ is not one of its clauses.)"""
    test = "0.0" if field == "lambda" else "0.17"
    cases = _s7(
        f"""
local tm = T.measured
local lam_seen = {{}}
T.measured = function(p, sig, prof)
    local m = tm(p, sig, prof)
    local n = p.steps
    if n == 79 or (n >= 158 and n < 211) then
        m["{field}"] = {bad}
        if "{field}" == "psi_dot_deg_s" then m.r_deg_s = {bad} end
    end
    return m
end
s7("ct", hov({{}}, {{ wind_e = 5.0 }}), nil, 12.0, with_cfg({{ ped_stop_test = {test} }}), nil,
    function(p, st)
        if p.steps == 79 or p.steps == 200 then lam_seen[#lam_seen + 1] = show(st.dbg_lam) end
    end)
print("CASE lam a=" .. lam_seen[1] .. " b=" .. lam_seen[2])
"""
    )
    case = cases["ct"]
    assert case["hb"] == "nil" and case["finite"] == "true", case
    assert _f(case, "fired_n") == 0, case
    if field == "lambda":
        assert _f(cases["lam"], "a") == 1.0 and _f(cases["lam"], "b") == 1.0


# (cu) The take.


def test_cu_a_take_at_rest_in_a_bank_holds_the_heading_and_nothing_jumps() -> None:
    """(cu), D14-5: a take at 0 km/h in a 10 deg bank holds the heading, not the bank (at 100 km/h
    the same bank is held); takes on the toy at 0 and 60 km/h write the captured command and
    move no control by more than 0.01 in a step over the first 2 s."""
    out = _run(
        """
local function m_at(kmh)
    local v = kmh / 3.6
    return measured_at({ ias_mps = v, v_t_mps = v, v_g = v, v_g_f = v, v_g_r = 0.0,
        lambda = T.lambda(v, P), bank_deg = 10.0, phi_bar = 10.0 })
end
local s0, s100 = take(m_at(0)), take(m_at(100))
io.write(tostring(s0.bank_hold_deg), " ", show(s0.heading_goal_deg), " ", show(s100.bank_hold_deg), " ")
for _, kmh in ipairs({ 0, 60 }) do
    local big = 0.0
    local prev = nil
    local r = T.run_case(L, S, P, { v_kmh = kmh, h_m = 500, c = 0.4, d = -0.45, slow = {} }, nil, 2.0,
        function(p, st, cmd)
            if prev ~= nil then
                for _, ax in ipairs({ "s", "l", "c", "d" }) do big = math.max(big, math.abs(cmd[ax] - prev[ax])) end
            end
            prev = cmd
        end)
    io.write(show(big), " ")
end
print()
"""
    )
    assert out[0] == "nil"
    assert _nums(out[1:3]) == [pytest.approx(10.0), pytest.approx(10.0)]
    assert all(v < 0.01 for v in _nums(out[3:5])), out


# D14-12 The trace.


def test_the_trace_carries_the_slow_flight_fields() -> None:
    """1.25 D14-12: the trace line ends (before amendment 15's `ol_beta_use`) with `ol_lam`, `ol_vm`, `ol_ped_left`, `ol_line_ped`,
    `ol_yaw_star`, `ol_yaw_out`, `ol_drift`. One step in a hover: λ 0, `v_m` the forward ground
    speed, pedal left 0.228, the pedal line 0.4 /s (4 x 0.178, bounded to the pace), the drift
    hold's ask for 1 m/s of drift -0.3 m/s^2. (The `slow` 0 half, λ 1 and the pedal line and the
    drift hold nil at 200 km/h, went with the switch, plan 1.28.)"""
    out = _run(
        """
local m = measured_at({ ias_mps = 0.0, v_t_mps = 0.0, v_g = 1.0, v_g_f = 0.5, v_g_r = 1.0, lambda = 0.0,
    pedal_ceiling_positive = 0.678 })
local cmd = { pitch = 0.05, roll = -0.02, collective = 0.40, pedals = 0.45 }
local st = L.init_at_take(m, LIMITS, cmd, nil, P)
print(L.trace_fields(L.update(st, 0.038, m, LIMITS, P)))
"""
    )
    n = len(out)
    # Offsets count from the end; `ol_spare`, `ol_floor_f` and the three `ol_hover_*` fields trail.
    names = [t.split("=", 1)[0] for t in out[n - 13 : n - 6]]
    assert names == [
        "ol_lam",
        "ol_vm",
        "ol_ped_left",
        "ol_line_ped",
        "ol_yaw_star",
        "ol_yaw_out",
        "ol_drift",
    ]
    hover = dict(t.split("=", 1) for t in out[n - 13 : n - 6])
    assert float(hover["ol_lam"]) == 0.0
    assert float(hover["ol_vm"]) == pytest.approx(0.5)
    assert float(hover["ol_ped_left"]) == pytest.approx(0.228)
    assert float(hover["ol_line_ped"]) == pytest.approx(0.4)
    assert float(hover["ol_drift"]) == pytest.approx(-0.3)


# ---------------------------------------------------------------------------------------------
# Amendment 15 (plan 1.26, D15-1 to D15-7): what card 12's first flight found. Tests (cy) to
# (dd); (cx) is in `test_flight_control_one_law_seam.py`.

#: The rest ladder: 150, 100, 80, 60, 40 and 0 km/h, `leg` s each, from 150 km/h at 500 m.
#: Prints, per rest (the end of its leg): the forward ground speed (km/h), the height (m), the
#: nose against the heading goal (deg) and whether the pedal line was the collective's limit.
_LADDER = """
local LADDER = { 150, 100, 80, 60, 40, 0 }
function ladder(name, so, leg, law)
    local n_leg = math.floor(leg / 0.038 + 0.5)
    local out = { "CASE", name }
    local hmin, hmax = math.huge, -math.huge
    local leg_i = 1
    local r = T.run_case(law or L, S, P, hov({ v_kmh = 150, c = 0.3, d = -0.2 }, so), stored(150),
        leg * #LADDER + 1.0, function(p, st)
            local i = math.floor(p.steps / n_leg) + 1
            if i ~= leg_i and LADDER[i] ~= nil then
                leg_i = i
                st.speed_goal_mps = LADDER[i] / 3.6
            end
            local agl = T.agl(p)
            hmin, hmax = math.min(hmin, agl), math.max(hmax, agl)
            if p.steps % n_leg == n_leg - 1 then
                local k = LADDER[leg_i]
                out[#out + 1] = "v" .. k .. "=" .. show(T.ground_speeds(p) * 3.6)
                out[#out + 1] = "h" .. k .. "=" .. show(agl)
                out[#out + 1] = "e" .. k .. "=" .. show((p.psi - st.heading_goal_deg + 180.0) % 360.0 - 180.0)
                out[#out + 1] = "lim" .. k .. "=" .. tostring(st.lim_reason)
                out[#out + 1] = "pl" .. k .. "=" .. show(st.ped_left)
            end
        end)
    out[#out + 1] = "hb=" .. tostring(r.handback)
    out[#out + 1] = "hmin=" .. show(hmin)
    out[#out + 1] = "hmax=" .. show(hmax)
    print(table.concat(out, " "))
end
"""


def test_cy_the_rest_ladder_with_no_learnt_stop() -> None:
    """(cy), 1.26 D15-1: the toy hands the law no learnt stop for the whole run (`learnt =
    false`; its real stop stays 0.678, the seed): at every rest of 150, 100, 80, 60, 40 and 0 km/h
    the height is inside 10 % of 500 m, the speed within 3 km/h, right pedal left a number and the
    pedal line not the collective's limit. 40 s legs: in 20 s the toy is still at 4.5 km/h of the
    stop from 40 km/h (the speed plan's 0.42 m/s^2 at rest, D14-3).

    The toy has no sideslip at rest (its fin weathervanes the nose onto the air), so the heading
    rows here are no proof of D15-6; (dd) proves its fixed point and card 12 B1 the flight.

    Counterfactual (the base law of amendment 14, `9e751bcd`, its missing stop read as "no
    raise", rebuilt here by overriding `pedal_stop` and `line_ped`): the line is the limit from
    80 km/h down, and the 0 km/h rest ends at 40.5 km/h (the speed plan stopped; recorded on the
    base law with 40 s legs: 40.5 km/h, the height down to 491.6 m)."""
    cases = _s7(
        _LADDER
        + """
ladder("build", { learnt = false }, 40.0)
local L0 = dofile(LAW_PATH)
L0.pedal_stop = function(m) local v = m.pedal_ceiling_positive
    if type(v) == "number" and v == v then return v end return nil end
local line_ped = L0.line_ped
L0.line_ped = function(left, kmh, hold, room, cfg, profile, floor)
    return line_ped(left or profile.pedal_ceiling_margin, kmh, hold, room, cfg, profile, floor)
end
ladder("base", { learnt = false }, 40.0, L0)
"""
    )
    build, base = cases["build"], cases["base"]
    print("ladder, no learnt stop:", build)
    assert build["hb"] == "nil", build
    assert 450.0 <= _f(build, "hmin") and _f(build, "hmax") <= 550.0, build
    for kmh in (150, 100, 80, 60, 40, 0):
        assert _f(build, f"v{kmh}") == pytest.approx(kmh, abs=3.0), (kmh, build)
        assert 450.0 <= _f(build, f"h{kmh}") <= 550.0, (kmh, build)
        assert build[f"pl{kmh}"] != "nil", (kmh, build)
        assert build[f"lim{kmh}"] != "ped", (kmh, build)
        assert abs(_f(build, f"e{kmh}")) <= 2.0, (kmh, build)
    print("the base law:", base)
    assert base["lim60"] == "ped" and base["pl60"] == "nil", base
    assert _f(base, "v0") > 30.0, base


#: The no-exit property's unit (D15-2): a state at rest or slow with the pedal read on its stop
#: (0.65 of right pedal, 0.028 left of 0.678, the line shut), the heading held on the nose, the
#: clock at 0; `n` steps. Prints the step it fired on (nil: not), the stored goal (km/h), the
#: floor's and the ground's binding, the pedal line (/s) and the collective's command.
_CZ_UNIT = """
local function slow_m(kmh, over)
    local v = kmh / 3.6
    local o = { ias_mps = v, v_t_mps = v, v_g = v, v_g_f = v, v_g_r = 0.0, lambda = T.lambda(v, P),
        pedal_ceiling_positive = 0.678, psi_deg = 100.0, psi_dot_deg_s = 0.0, r_deg_s = 0.0,
        h_m = 500.0, asl_m = 600.0, w_mps = 0.0, pitch_deg = 0.0 }
    for k, x in pairs(over or {}) do o[k] = x end
    return measured_at(o)
end
local CMD = { pitch = 0.05, roll = -0.02, collective = 0.40, pedals = 0.65 }
function fire(name, m, goal_kmh, alt_goal, n, profile, m_after, k_before)
    profile = profile or P
    local st = L.init_at_take(m, LIMITS, CMD, nil, profile)
    st.heading_goal_deg = 100.0
    st.ref_hdg = { x = 100.0, v = 0.0, a = 0.0 }
    st.speed_goal_mps = goal_kmh / 3.6
    st.yaw_goal_seen = st.speed_goal_mps
    st.alt_goal_m = alt_goal
    st.yaw_out = 0.0
    local at = nil
    for i = 1, n do
        local mi = m
        if m_after ~= nil and i > k_before then mi = m_after end
        st = L.update(st, 0.038, mi, LIMITS, profile)
        if st.speed_up_now and at == nil then at = i end
    end
    print("CASE " .. name .. " at=" .. tostring(at) .. " stored=" .. show(st.speed_goal_mps * 3.6)
        .. " fb=" .. tostring(st.floor_binding) .. " tb=" .. tostring(st.terrain_binding)
        .. " line=" .. show(st.dbg_line_ped) .. " c=" .. show(st.cmd.c) .. " clock=" .. show(st.yaw_out))
end
-- The three fast clauses, each alone: the height under its band and sinking (goal 600 m at
-- 500 m, sinking 0.5 m/s); the sink 0.3 m/s past its bound by speed (in band); the floor
-- binding (30 m, sinking 1.7 m/s: inside the band, under the sink bound, the floor's need binds).
function clause_m(clause, kmh)
    local bound = -L.height_plan_row(kmh, LIMITS, P).v_lo
    if clause == "low" then return slow_m(kmh, { w_mps = -0.5 }), 600.0 end
    if clause == "sink" then return slow_m(kmh, { w_mps = -(bound + 0.3) }), 500.0 end
    return slow_m(kmh, { h_m = 30.0, asl_m = 130.0, w_mps = -1.7 }), 30.0
end
"""


def test_cz_a_pedal_no_raise_never_stands_alone() -> None:
    """(cz), 1.26 D15-2: with the pedal known on its stop and the line shut, each of the height
    under its band and sinking, the sink past its bound by speed and the floor binding fires the
    speed-up within 0.2 s plus two steps (8 steps of 0.038 s), swept over IAS 0 to 59 km/h and
    stored goals 0 to 59 km/h: no run stays longer with the line shut, a clause true and nothing
    fired. Counterfactual: with `yaw_out_fast_s` at `yaw_out_s` (1.0 s) none fires in 8 steps.
    Before amendment 15 the sink clause did not exist (it never fired, at any time)."""
    calls = []
    for clause in ("low", "sink", "floor"):
        for kmh in (0, 10, 25, 40, 50, 59):
            for goal in (0, 20, 40, 59):
                name = f"{clause}_{kmh}_{goal}"
                calls.append(
                    f'do local m, a = clause_m("{clause}", {kmh}); fire("{name}", m, {goal}, a, 8) end'
                )
                if goal == 0:
                    calls.append(
                        f'do local m, a = clause_m("{clause}", {kmh}); fire("{name}_slow", m, '
                        f"{goal}, a, 8, with_cfg({{ yaw_out_fast_s = 1.0 }})) end"
                    )
    cases = _s7(_CZ_UNIT + "\n".join(calls) + "\n")
    assert len(cases) == 3 * 6 * 5
    for name, case in cases.items():
        if name.endswith("_slow"):
            assert case["at"] == "nil", (name, case)
            continue
        assert case["at"] != "nil" and int(case["at"]) <= 8, (name, case)
        assert _f(case, "stored") == pytest.approx(60.0, abs=1e-9), (name, case)
        if name.startswith("floor"):
            assert case["fb"] == "true", (name, case)


def test_cz_not_fired_for_a_tenth_of_a_second_and_the_floor_spends_the_last_margin() -> (
    None
):
    """(cz), not fired: each fast clause for 2 steps (0.076 s, under 0.1 s) and then gone: nothing
    fires in the next 10 steps and the clock is back at 0. And D15-3 (U107): at the floor with the
    pedal 0.028 from its stop, `ped_margin_floor` 0.0 lets the collective rise (the line 4 x
    0.028 = 0.112 /s); 0.05 does not (the line negative: no raise)."""
    calls = []
    for clause in ("low", "sink", "floor"):
        calls.append(
            f'do local m, a = clause_m("{clause}", 0); local q = slow_m(0, {{}}); '
            f'fire("short_{clause}", m, 0, a, 12, nil, q, 2) end'
        )
    calls.append(
        'do local m, a = clause_m("floor", 0); fire("m0", m, 0, a, 1); '
        'fire("m5", m, 0, a, 1, with_cfg({ ped_margin_floor = 0.05 })) end'
    )
    cases = _s7(_CZ_UNIT + "\n".join(calls) + "\n")
    for clause in ("low", "sink", "floor"):
        case = cases[f"short_{clause}"]
        assert case["at"] == "nil" and _f(case, "clock") == 0.0, (clause, case)
    m0, m5 = cases["m0"], cases["m5"]
    assert m0["fb"] == "true" and m5["fb"] == "true", (m0, m5)
    assert _f(m0, "line") == pytest.approx(4.0 * 0.028, abs=1e-9), m0
    assert _f(m5, "line") < 0.0, m5
    assert _f(m0, "c") > 0.40 > _f(m5, "c"), (m0, m5)


def test_cz_the_lines_own_lowering_does_not_set_the_sink_clause_off() -> None:
    """(cz), not fired: the pedal line's own lowering holds the sink at its bound by speed (the
    bound read at the toy's IAS); the sink never passes it, and the speed-up fires on the
    band's bottom (450 m), not on the sink. Card 12 B6's case, `ped_stop_test` 0.15."""
    cases = _s7(
        """
local over, fired_h = -math.huge, nil
s7("b6", hov({ d = -0.56 }), nil, 40.0, with_cfg({ ped_stop_test = 0.15 }), nil, function(p, st)
    if fired_h ~= nil then return end
    over = math.max(over, -p.w + L.height_plan_row(p.V * 3.6, LIMITS, P).v_lo)
    if st.speed_up_now then fired_h = T.agl(p) end
end)
print("CASE past over=" .. show(over) .. " h=" .. show(fired_h))
"""
    )
    past = cases["past"]
    assert _f(past, "over") <= 0.0, past
    assert 445.0 <= _f(past, "h") <= 450.0, past


def test_da_the_players_speed_up_keeps_its_share_with_the_line_shut() -> None:
    """(da), 1.26 D15-4: at 40 km/h with the pedal read 0.03 from its stop (`ped_stop_test` 0.1)
    and the height in its band, "speed 100" 3 s in: the speed-up's forward share is kept
    (`slack.f` 0 while the pedal line is the limit), the nose is asked down within 2 s and the
    speed reaches 90 km/h by 30 s, the height inside 10 %. Counterfactual (D15-4 taken out,
    recorded on a scratch copy of the law): the forward acceleration asked is 0 and the speed
    stays at 39.9 km/h for good, the height down to 469 m."""
    cases = _s7(
        """
local th0, t_dn, sf_max, lim_ped = nil, nil, 0.0, 0
s7("da", hov({ v_kmh = 40, d = -0.56, c = 0.35 }), stored(40), 30.0, with_cfg({ ped_stop_test = 0.1 }),
    nil, function(p, st)
        if p.steps == 79 then st.speed_goal_mps = 100 / 3.6; th0 = st.dbg_theta_star end
        if p.steps > 79 then
            if st.lim_reason == "ped" then
                lim_ped = lim_ped + 1
                sf_max = math.max(sf_max, st.slack.f)
            end
            if t_dn == nil and st.dbg_theta_star < th0 - 1.0 then t_dn = p.t - 79 * 0.038 end
        end
    end)
print("CASE da2 t_dn=" .. show(t_dn) .. " sf_max=" .. show(sf_max) .. " lim_ped=" .. lim_ped)
"""
    )
    case, extra = cases["da"], cases["da2"]
    print("da:", extra, "speed at the end", case["gs_end"])
    assert case["hb"] == "nil", case
    assert _f(extra, "lim_ped") > 0, extra
    assert _f(extra, "sf_max") == 0.0, extra
    assert _f(extra, "t_dn") <= 2.0, extra
    assert _f(case, "gs_end") >= 90.0, case
    assert _f(case, "hmin") >= 450.0, case


#: (db)'s unit: a state whose plan waits (ahead of the aircraft the way it is going) and a new
#: goal the other way; `n` steps with the aircraft standing still. Prints the plan's rate at the
#: end and the clock.
_DB_UNIT = """
function spd_case(name, profile, n)
    profile = profile or P
    local v = 40 / 3.6
    local m = measured_at({ ias_mps = v, v_t_mps = v, v_g = v, v_g_f = v, v_g_r = 0.0,
        lambda = T.lambda(v, profile), pedal_ceiling_positive = 0.678, pitch_deg = 0.0 })
    local st = L.init_at_take(m, LIMITS, COMMAND, nil, profile)
    -- Stopped 3.2 m/s ahead going down (wait 0), the goal now above.
    st.ref_spd = { x = v - 3.2, v = -0.2, a = 0.0 }
    st.speed_goal_mps = 100 / 3.6
    st.yaw_goal_seen = st.speed_goal_mps
    for _ = 1, n do st = L.update(st, 0.038, m, LIMITS, profile) end
    print("CASE " .. name .. " v=" .. show(st.ref_spd.v) .. " wait=" .. show(st.dbg_wait_spd))
end
function hdg_case(name, profile, n, turn)
    profile = profile or P
    local m = measured_at({ psi_deg = 100.0, pedal_ceiling_positive = 0.678 })
    local st = L.init_at_take(m, LIMITS, COMMAND, nil, profile)
    -- 6 deg ahead of the nose turning right at 1 deg/s (wait 0); the goal set left, or the turn
    -- reversed.
    st.ref_hdg = { x = 106.0, v = 1.0, a = 0.0 }
    st.bank_hold_deg = nil
    if turn then
        st.turn_mode, st.turn_goal_deg_s, st.heading_goal_deg = true, -3.0, nil
    else
        st.turn_mode, st.heading_goal_deg = false, 80.0
    end
    for _ = 1, n do st = L.update(st, 0.038, m, LIMITS, profile) end
    print("CASE " .. name .. " v=" .. show(st.ref_hdg.v) .. " wait=" .. show(st.dbg_wait))
end
"""


def test_db_a_reversed_goal_turns_a_waiting_plan_round() -> None:
    """(db), 1.26 D15-5 (the height plan's D9-7 release for the other two): the speed plan stopped
    3.2 m/s ahead going down (at -0.2 m/s^2) with the goal set above, and the heading plan 6 deg
    ahead turning right (1 deg/s) with the goal set left or the turn reversed: within 1 s (26
    steps) the plan's rate points at the new goal. (The `slow` 0 counterfactual, the rate keeping
    its old sign, went with the switch, plan 1.28.) The release is on the first step; the turn-round itself runs at the plan's own
    bounds, so nothing steps: from -0.2 m/s^2 at 40 km/h it takes 0.76 s (from -0.5, 1.41 s),
    from 1 deg/s at 200 km/h 0.76 s (from 2 deg/s, 1.06 s; bench)."""
    cases = _s7(
        _DB_UNIT
        + """
spd_case("spd", nil, 26)
hdg_case("hdg", nil, 26, false)
hdg_case("turn", nil, 26, true)
"""
    )
    assert _f(cases["spd"], "v") > 0.0, cases["spd"]
    for name in ("hdg", "turn"):
        assert _f(cases[name], "v") < 0.0, (name, cases[name])


def test_dc_a_missing_learnt_stop_flies_as_with_it_and_no_stop_at_all_is_no_pedal_content() -> (
    None
):
    """(dc), (ct) changed by 1.26 D15-1: in (ct)'s hover (5 m/s side wind, `ped_stop_test` 0.17),
    the learnt stop missing or NaN for one step at 3 s and for 2 s from 6 s: the run is the same
    as with it present, bit for bit (the seed, 0.678, is the toy's stop). New case, the seed
    taken out of the profile as well and the toy handing no learnt stop, 12 s in a hover: right
    pedal left is empty on every step, the pedal line is never the limit, nothing fires, every
    command finite, the height inside 10 %."""
    cases = _s7(
        """
local function run(name, bad, profile, so)
    local tm = T.measured
    local rows = {}
    T.measured = function(p, sig, prof)
        local m = tm(p, sig, prof)
        local n = p.steps
        if bad ~= "none" and (n == 79 or (n >= 158 and n < 211)) then
            m.pedal_ceiling_positive = (bad == "nan") and NAN or nil
        end
        return m
    end
    local pl_seen, lim_ped = false, 0
    s7(name, hov({}, so or { wind_e = 5.0 }), nil, 12.0, profile or with_cfg({ ped_stop_test = 0.17 }), nil,
        function(p, st, cmd)
            rows[#rows + 1] = string.format("%.17g %.17g %.17g %.17g", cmd.s, cmd.l, cmd.c, cmd.d)
            if st.ped_left ~= nil then pl_seen = true end
            if st.lim_reason == "ped" then lim_ped = lim_ped + 1 end
        end)
    T.measured = tm
    print("CASE " .. name .. "_x digest=" .. #table.concat(rows, "|") .. ":" .. tostring(rows[#rows])
        :gsub(" ", "_") .. " pl_seen=" .. tostring(pl_seen) .. " lim_ped=" .. lim_ped)
    return table.concat(rows, "|")
end
local a = run("none", "none")
local b = run("nil", "nil")
local c = run("nan", "nan")
print("CASE same nil=" .. tostring(a == b) .. " nan=" .. tostring(a == c))
local NOSEED = with_cfg({ ped_stop_test = 0.17 })
NOSEED.pedal_ceiling_seed_positive = nil
run("noseed", "none", NOSEED, { wind_e = 5.0, learnt = false })
"""
    )
    assert cases["same"]["nil"] == "true" and cases["same"]["nan"] == "true", cases[
        "same"
    ]
    assert cases["none_x"]["pl_seen"] == "true"
    noseed, extra = cases["noseed"], cases["noseed_x"]
    assert extra["pl_seen"] == "false" and extra["lim_ped"] == "0", extra
    assert noseed["hb"] == "nil" and noseed["finite"] == "true", noseed
    assert _f(noseed, "fired_n") == 0, noseed
    assert 450.0 <= _f(noseed, "hmin") and _f(noseed, "hmax") <= 550.0, noseed


def test_dd_the_sideslip_at_rest_is_lambda_times_the_learnt_one() -> None:
    """(dd), 1.26 D15-6: `beta_rest_used` is λ x the sideslip at rest, bounded to `beta_max_deg`
    (20), 0 deg for a non-finite input; with `slip_rest_blend` 0 the sideslip at rest itself. The drift hold's goal is the forward ground speed x tan of it."""
    out = _run(
        """
local OFF = with_cfg({ slip_rest_blend = 0 }).one_law
for _, x in ipairs({ { 18.8, 0.0 }, { 18.8, 0.283 }, { 18.8, 0.62 }, { 18.8, 1.0 }, { 25.0, 1.0 },
    { -30.0, 0.9 }, { NAN, 0.5 }, { 18.8, NAN }, { math.huge, 0.5 } }) do
    io.write(show(L.beta_rest_used(x[1], x[2], CFG)), " ")
end
io.write(show(L.beta_rest_used(18.8, 0.283, OFF)), " ")
print(show(L.drift_hold(1.0, P, 10.0, 5.0)), show(L.drift_hold(1.0, P, NAN, 5.0)),
    show(L.drift_hold(1.0, P, 10.0, NAN)))
"""
    )
    got = _nums(out[0:9])
    assert got[0] == 0.0
    assert got[1] == pytest.approx(0.283 * 18.8)
    assert got[2] == pytest.approx(0.62 * 18.8)
    assert got[3] == pytest.approx(18.8)
    assert got[4] == pytest.approx(20.0)
    assert got[5] == pytest.approx(-20.0)
    assert got[6:9] == [0.0, 0.0, 0.0]
    assert _nums(out[9:10]) == [pytest.approx(18.8)]
    goal = 10.0 * math.tan(math.radians(5.0))
    assert _nums(out[10:13]) == [
        pytest.approx(-0.3 * (1.0 - goal)),
        pytest.approx(-0.3),
        pytest.approx(-0.3),
    ]


#: (dd)'s fixed point: at `kmh`, the sideslip at rest (the learnt one) `rest`, the aircraft at
#: rest in the law's own sense: the sideslip at `beta_use`, the sideways ground speed at its goal,
#: the nose on the heading `psi` off by `off`, no rates. One step; prints the wanted yaw rate
#: (deg/s), the sideslip pedal's movement, the hover yaw loop's share is in the pedal movement
#: before the collective (`dd_pre`, here the sideslip's and the turn's), the sideways
#: acceleration asked (m/s^2) and the sideslip at rest in use.
_DD_UNIT = """
function rest_case(name, kmh, rest, profile, beta, off)
    profile = profile or P
    local cfg = profile.one_law
    local v = kmh / 3.6
    local lam = T.lambda(v, profile)
    local use = L.beta_rest_used(rest, lam, cfg)
    beta = beta or use
    local m = measured_at({ ias_mps = v, v_t_mps = v, v_g = v, v_g_f = v,
        v_g_r = v * math.tan(beta * math.pi / 180.0), lambda = lam, sideslip_deg = beta,
        sideslip_valid = true, pedal_ceiling_positive = 0.678, psi_deg = 100.0 + (off or 0.0),
        pitch_deg = 0.0 })
    local st = L.init_at_take(m, LIMITS, COMMAND, nil, profile)
    local fn = st.beta_fn
    st.beta_trim = rest - fn
    st.beta_rest = rest
    st.beta_off = beta - use
    st.beta_rejoin = false
    st.slip_p = L.slip_pedal(beta, use, cfg)
    st.heading_goal_deg = 100.0
    st.ref_hdg = { x = 100.0, v = 0.0, a = 0.0 }
    st.speed_goal_mps = v
    st.yaw_goal_seen = v
    st.ref_spd = { x = v, v = 0.0, a = 0.0 }
    local nx = L.update(st, 0.038, m, LIMITS, profile)
    print("CASE " .. name .. " yaw=" .. show(nx.dbg_yaw_star) .. " slip=" .. show(nx.dbg_slip_dd)
        .. " a_r=" .. show(nx.dbg_a_r) .. " use=" .. show(nx.dbg_beta_use) .. " lam=" .. show(lam)
        .. " psi_s=" .. show(nx.dbg_psi_s))
end
"""


def test_dd_the_rest_state_is_a_fixed_point_at_every_speed() -> None:
    """(dd), 1.26 D15-6: with the learnt sideslip at rest 18.8 deg (card 12's), the sideslip at
    `beta_use`, the sideways ground speed at its goal, the nose on the heading and no rates, at
    0, 25, 40, 60, 80 and 100 km/h: the wanted yaw rate 0 deg/s, the sideslip pedal's movement 0
    and the sideways acceleration asked 0. Counterfactual, `slip_rest_blend` 0 in card 12's 40
    km/h state (sideslip 2.4 deg, the nose 4 deg left of the heading): the wanted yaw rate is 2.6
    deg/s (the flight's `ol_yaw_star`), and the rest state above is not a fixed point there."""
    calls = [f'rest_case("k{k}", {k}, 18.8)' for k in (0, 25, 40, 60, 80, 100)]
    calls.append(
        'rest_case("cf", 40, 18.8, with_cfg({ slip_rest_blend = 0 }), 2.4, -4.0)'
    )
    calls.append(
        'rest_case("cf_rest", 40, 18.8, with_cfg({ slip_rest_blend = 0 }), '
        "L.beta_rest_used(18.8, T.lambda(40 / 3.6, P), CFG))"
    )
    cases = _s7(_DD_UNIT + "\n".join(calls) + "\n")
    for k in (0, 25, 40, 60, 80, 100):
        case = cases[f"k{k}"]
        print(k, "km/h:", case)
        assert _f(case, "yaw") == pytest.approx(0.0, abs=1e-9), (k, case)
        assert _f(case, "slip") == pytest.approx(0.0, abs=1e-9), (k, case)
        assert _f(case, "a_r") == pytest.approx(0.0, abs=1e-9), (k, case)
    assert _f(cases["k0"], "use") == 0.0
    assert _f(cases["k100"], "use") == pytest.approx(18.8)
    cf = cases["cf"]
    print("counterfactual:", cf)
    assert _f(cf, "yaw") == pytest.approx(2.6, abs=0.15), cf
    assert abs(_f(cases["cf_rest"], "yaw")) > 0.5, cases["cf_rest"]


def test_dd_a_take_under_80_kmh_starts_on_the_sideslip_at_rest_in_use() -> None:
    """(dd), the take as a reader of D15-6 ("one sideslip at rest for every reader"): after a take
    at 40 and 60 km/h with a 10 deg sideslip, the first step's steered heading is where the take
    started the heading plan (no step), and the sideslip pedal's position needs no catching up
    (its movement is the integral term alone, `k_slip_pedal` x dt x the offset). Bench, the take
    on the learnt rest while the step reads λ x it: the steered heading steps by 1.98 deg at 40
    km/h and the first step asks 0.6 deg/s of yaw where the build asks 0.012."""
    out = _run(
        """
for _, kmh in ipairs({ 40, 60 }) do
    local v = kmh / 3.6
    local lam = T.lambda(v, P)
    local m = measured_at({ ias_mps = v, v_t_mps = v, v_g = v, v_g_f = v, v_g_r = 0.0, lambda = lam,
        sideslip_deg = 10.0, sideslip_valid = true, pedal_ceiling_positive = 0.678, pitch_deg = 0.0 })
    local st = L.init_at_take(m, LIMITS, COMMAND, nil, P)
    st.speed_goal_mps, st.yaw_goal_seen = v, v
    local nx = L.update(st, 0.038, m, LIMITS, P)
    local off = 10.0 - nx.dbg_beta_use
    io.write(show(nx.dbg_psi_s - st.ref_hdg.x), " ", show(nx.dbg_slip_dd + 0.038 * CFG.k_slip_pedal * off),
        " ", show(nx.dbg_beta_use - lam * st.beta_rest), " ", show(lam), " ")
end
print()
"""
    )
    got = _nums(out)
    for i in (0, 4):
        assert got[i] == pytest.approx(0.0, abs=1e-9), got
        assert got[i + 1] == pytest.approx(0.0, abs=1e-12), got
        assert got[i + 2] == pytest.approx(0.0, abs=1e-12), got
        assert 0.0 < got[i + 3] < 1.0, got


def test_the_trace_carries_the_sideslip_at_rest_in_use() -> None:
    """1.26 D15-7: the trace line carries `ol_beta_use` (deg; before amendment 16's two
    trailing fields): at λ 0 it is 0 deg, at 200 km/h the sideslip at rest itself."""
    out = _run(
        """
local m = measured_at({ ias_mps = 0.0, v_t_mps = 0.0, v_g = 0.0, v_g_f = 0.0, v_g_r = 0.0, lambda = 0.0,
    pedal_ceiling_positive = 0.678, sideslip_deg = 5.0, sideslip_valid = true })
local st = L.init_at_take(m, LIMITS, COMMAND, nil, P)
print(L.trace_fields(L.update(st, 0.038, m, LIMITS, P)))
local m2 = measured_at({ sideslip_deg = 3.0, sideslip_valid = true })
local nx = L.update(take(m2), 0.038, m2, LIMITS, P)
print(L.trace_fields(nx), show(nx.beta_rest))
"""
    )
    n = (len(out) - 1) // 2
    # Offsets count from the end; `ol_spare`, `ol_floor_f` and the three `ol_hover_*` fields trail.
    assert out[n - 6].split("=", 1)[0] == "ol_beta_use"
    assert float(out[n - 6].split("=", 1)[1]) == 0.0
    assert out[2 * n - 6].split("=", 1)[0] == "ol_beta_use"
    assert float(out[2 * n - 6].split("=", 1)[1]) == pytest.approx(
        float(out[-1]), abs=1e-4
    )


# ---------------------------------------------------------------------------------------------
# Amendment 16 (plan 1.27, breaks). DCS World video game add-on; nothing here controls real
# hardware. Test (de) is the base table (D16-0), printed with the law unchanged, nothing
# asserted; (df) to (dj) exercise D16-1 to D16-4 on the toy, each run closed-loop before its
# assertions were written (implementation-stage5.md has the bench run this matches).
# ---------------------------------------------------------------------------------------------


#: A 90 deg break (`dir` 1 left, -1 right) from level flight, flown on the toy via `T.run_case`.
#: `goal` is inlined so `target` (the settled heading) is visible to `on_step`.
_BREAK_GOAL = """
local target = nil
local function goal(st, p)
    target = (p.psi - ({dir}) * 90.0) % 360.0
    st.heading_goal_deg = target
    st.rate_override_deg_s = -({dir}) * 40.0
    st.alt_goal_m = p.h
    return st
end
local function wrap180(d)
    d = d % 360.0
    if d > 180.0 then d = d - 360.0 end
    return d
end
"""


def test_de_the_base_table_law_unchanged() -> None:
    """(de), D16-0: printed, with the law unchanged -- nothing asserted. The full table (90 deg
    breaks at 100 to 280 km/h from 500 m, and at 60 m from 150/200 km/h, left and right) is
    `plans/flight-law-one-law/bench/stage5_breaks.lua` (run via `luajit` from the repo root);
    this is a quick in-suite sample so the base table stays reproducible from the test run
    itself."""
    for v_kmh in (150, 200, 250):
        for direction in (1, -1):
            out = _run(
                _BREAK_GOAL.format(dir=direction)
                + f"""
local hmin, bankmax, band_t = 1e9, 0.0, nil
local r = T.run_case(L, S, P, {{ v_kmh = {v_kmh}, c = 0.4, h_m = 500.0 }}, goal, 15.0,
    function(p, st, cmd)
        hmin = math.min(hmin, p.h)
        bankmax = math.max(bankmax, math.abs(p.phi))
        if band_t == nil and math.abs(wrap180(p.psi - target)) <= 5.0 then band_t = p.t end
    end)
print(string.format("v={v_kmh} dir={direction} hb=%s band_t=%s bank_max=%.2f h_min=%.2f",
    tostring(r.handback), tostring(band_t), bankmax, hmin))
"""
            )
            # Nothing asserted (D16-0's own rule): the law is unchanged here, and the full
            # table lives in the bench script. This only confirms the scenario runs.
            assert out, out


def test_the_trace_carries_ol_spare_and_ol_floor_f_in_a_break() -> None:
    """D16-6's own trace requirement ("Trace: `ol_spare`, `ol_floor_f`..."), and the Reviewer's
    required fix 1: `M.trace_fields` must actually emit both while a break flies, or `body-
    layer/tools/flight_test.py`'s `_break_poll` reads `n/a` on every real break. A break run
    through the toy, the trace line itself grepped for both keys (not just that `state.dbg_
    spare`/`dbg_floor_f` exist, which `step_wanted` already wrote before this fix and would
    have left this test green for the wrong reason)."""
    out = _run(
        _BREAK_GOAL.format(dir=1)
        + """
local r = T.run_case(L, S, P, { v_kmh = 200.0, c = 0.4, h_m = 500.0 }, goal, 2.0)
local line = L.trace_fields(r.state)
print(tostring(line:find("ol_spare=") ~= nil), tostring(line:find("ol_floor_f=") ~= nil))
"""
    )
    has_spare, has_floor_f = out
    assert has_spare == "true", out
    assert has_floor_f == "true", out


def _break_spare(
    h: str, w: str, goal: str, room: str = "1.0", cfg: str = "CFG"
) -> float | None:
    out = _run(f"print(show(L.break_spare({h}, {w}, {goal}, {room}, {cfg}, LIMITS)))")
    return _num(out[0])


class TestDf_BreakSpare:
    """(df), D16-2: `M.break_spare` -- height to spare in a break, 0 (none) to 1 (plenty)."""

    def test_level_above_the_lines_is_full_spare(self) -> None:
        assert _break_spare("500.0", "0.0", "400.0") == pytest.approx(1.0)

    def test_8_mps_gone_19_m_above_l_reckoned(self) -> None:
        """The plan's own reckoning: sinking 8 m/s the spare is gone 19 m above `L`. With the
        shipped constants and a 400 m goal, `L = max(100, 400 - 100) = 300`."""
        spare_at_19 = _break_spare("319.0", "-8.0", "400.0")
        assert spare_at_19 is not None and spare_at_19 == pytest.approx(0.0, abs=0.02)

    def test_4_mps_gone_4_7_m_above_l_reckoned(self) -> None:
        spare_at_4_7 = _break_spare("304.7", "-4.0", "400.0")
        assert spare_at_4_7 is not None and spare_at_4_7 == pytest.approx(0.0, abs=0.05)

    def test_at_or_under_l_is_zero(self) -> None:
        # goal 400, break_loss_max_m 100 (shipped) -> L = 300 (the firm line, well under).
        assert _break_spare("300.0", "-8.0", "400.0") == 0.0
        assert _break_spare("250.0", "-8.0", "400.0") == 0.0

    def test_the_nearer_line_wins(self) -> None:
        """`break_clear_agl_m` (shipped 100) vs `break_loss_max_m` (shipped 100) under a 400 m
        goal: the firm line is `min(100, 400*0.9)=100`; `L = max(100, 300) = 300`. A smaller
        `break_loss_max_m` (40) raises `L` to `max(100, 360) = 360`, so the spare closes sooner."""
        wide = _break_spare("350.0", "-2.0", "400.0")
        narrow = _break_spare(
            "350.0",
            "-2.0",
            "400.0",
            cfg="with_cfg({ break_loss_max_m = 10.0 }).one_law",
        )
        assert wide is not None and narrow is not None and narrow < wide

    def test_closes_with_the_sink_room(self) -> None:
        assert _break_spare("500.0", "-2.0", "400.0", room="0.3") == pytest.approx(0.3)
        assert _break_spare("500.0", "-2.0", "400.0", room="0.0") == 0.0

    @pytest.mark.parametrize("bad", ["nil", "0/0", "1/0", "-1/0"])
    def test_missing_or_non_finite_h_w_or_goal_is_zero(self, bad: str) -> None:
        assert _break_spare(bad, "-2.0", "400.0") == 0.0
        assert _break_spare("500.0", bad, "400.0") == 0.0
        assert _break_spare("500.0", "-2.0", bad) == 0.0

    @pytest.mark.parametrize("bad", ["0/0", "1/0", "-1/0"])
    def test_non_finite_loss_or_arrest_is_zero(self, bad: str) -> None:
        # `nil` is excluded: a table-literal field set to `nil` is a no-op in Lua (the key is
        # never written), so it cannot simulate "missing" through `with_cfg`'s override merge.
        assert (
            _break_spare(
                "500.0",
                "-2.0",
                "400.0",
                cfg=f"with_cfg({{ break_loss_max_m = {bad} }}).one_law",
            )
            == 0.0
        )
        assert (
            _break_spare(
                "500.0",
                "-2.0",
                "400.0",
                cfg=f"with_cfg({{ break_arrest_mps2 = {bad} }}).one_law",
            )
            == 0.0
        )

    def test_a_non_finite_clearance_leaves_the_firm_line_at_the_floor_alone(
        self,
    ) -> None:
        """A non-finite `break_clear_agl_m` does not zero the spare (unlike `break_loss_max_m`
        and `break_arrest_mps2`) -- it only drops the clearance term, leaving the floor."""
        with_clear = _break_spare("500.0", "-8.0", "400.0")
        no_clear = _break_spare(
            "500.0",
            "-8.0",
            "400.0",
            cfg="with_cfg({ break_clear_agl_m = 0/0 }).one_law",
        )
        assert with_clear is not None and no_clear is not None
        assert no_clear >= with_clear - 1e-9

    def test_break_spare_off_is_zero(self) -> None:
        assert (
            _break_spare(
                "500.0", "-8.0", "400.0", cfg="with_cfg({ break_spare = 0.0 }).one_law"
            )
            == 0.0
        )


def _slack_after_break(
    steps: int = 200, dt: float = 0.038, w_mps: float = 0.0, h_m: float = 500.0
) -> tuple[float, float, float]:
    """`steps` of `L.update` at a fixed input (a break, 200 km/h, `h_m`/`w_mps` constant), the
    heading never reaching the band so the marker never clears. The take itself is seeded at
    `h_m`/`w_mps` (not the plant's own 500 m/0 m/s default) so the height plan's own reference
    starts already at the measured height -- otherwise the generator's own catch-up error
    (travelling from the take's height to `h_m`) would dominate `a_u`, not the scenario this
    test means to isolate. Returns the settled slack (`f`, `r`, `u`)."""
    out = _run(
        f"""
local m = measured_at({{ h_m = {h_m}, w_mps = {w_mps} }})
local st = take(m)
st.heading_goal_deg = (st.heading_goal_deg + 90.0) % 360.0
st.rate_override_deg_s = 40.0
st.alt_goal_m = {h_m}
local worst_r = 0.0
local prev_r = st.slack and st.slack.r or 0.0
for i = 1, {steps} do
    st = L.update(st, {dt}, m, LIMITS, P)
    worst_r = math.max(worst_r, math.abs(st.slack.r - prev_r) / {dt})
    prev_r = st.slack.r
end
print(show(st.slack.f), show(st.slack.r), show(st.slack.u), show(worst_r))
"""
    )
    f, r, u, worst = _nums(out)
    assert worst <= 2.0 + 1e-6, f"slack moved faster than slack_rate_per_s: {worst}"
    return f, r, u


class TestDg_SlackRow:
    """(dg), D16-3: in a break with spare 1, bank 0 / height 1 / speed 0; with spare 0, bank 1
    / height its ordinary value / speed 0; with the floor's need binding, as built."""

    def test_spare_1_bank_gives_nothing_height_gives_first(self) -> None:
        # Level, no sink, well above the clearance -- `break_spare` reads near 1.
        f, r, u = _slack_after_break(w_mps=0.0, h_m=500.0)
        assert f == pytest.approx(0.0, abs=1e-6)
        assert r == pytest.approx(0.0, abs=0.05)
        assert u == pytest.approx(1.0, abs=0.05)

    def test_spare_0_bank_gives_height_its_ordinary_value(self) -> None:
        # At the firm line itself, sinking: `break_spare` reads 0 (D16-2's own `h <= lower`).
        f, r, _u = _slack_after_break(w_mps=-8.0, h_m=300.0)
        assert f == pytest.approx(0.0, abs=1e-6)
        assert r == pytest.approx(1.0, abs=0.05)

    def test_the_floors_need_binding_is_as_built(self) -> None:
        # Deep under the floor, sinking: the floor's need binds (`a_need_binds`), and the
        # break row does not apply at all -- height 0, bank 1, speed as built (1: `keep_f`
        # does not fire here -- no ground slowing, no pedal bind).
        f, r, u = _slack_after_break(w_mps=-3.0, h_m=10.0)
        assert u == pytest.approx(0.0, abs=1e-6)
        assert r == pytest.approx(1.0, abs=0.05)
        assert f == pytest.approx(1.0, abs=0.05)

    def test_speed_never_gives_in_a_break_even_held_faster(self) -> None:
        """D16-3's revision: a break never gives speed, whether speeding up to 200 or already
        holding faster than it (the pre-amendment rule only zeroed it while actively
        accelerating under 200)."""
        out = _run(
            """
local st = take()
st.heading_goal_deg = (st.heading_goal_deg + 90.0) % 360.0
st.rate_override_deg_s = 40.0
st.alt_goal_m = 500.0
st.speed_goal_mps = 250.0 / 3.6
for i = 1, 100 do
    local m = measured_at({ h_m = 500.0, w_mps = 0.0, ias_mps = 250.0 / 3.6, v_t_mps = 250.0 / 3.6 })
    st = L.update(st, 0.038, m, LIMITS, P)
end
print(show(st.slack.f))
"""
        )
        assert _num(out[0]) == pytest.approx(0.0, abs=1e-6)


#: (dh) to (dj): the toy with a power shortage, via the shared testing-aid line
#: `profile.one_law.lift_short_test` (D16-7) rather than a second, toy-only `c_top` option --
#: the plan's own text (D16-7) already built exactly this mechanism for the production in-flight
#: key, and running two shortage mechanisms side by side would be the thing to avoid reinventing
#: (implementation-stage5.md records this substitution).
def _break_power_short(
    v_kmh: float, h_m: float, direction: int, short: float, duration_s: float = 20.0
) -> dict[str, float | str | None]:
    out = _run(
        _BREAK_GOAL.format(dir=direction)
        + f"""
local prof = with_cfg({{ lift_short_test = {short} }})
local hmin, bankmax, bankmin_steady, vmin, vmax = 1e9, 0.0, 1e9, 1e9, -1e9
local h0 = nil
local r = T.run_case(L, S, prof, {{ v_kmh = {v_kmh}, c = 0.4, h_m = {h_m} }}, goal, {duration_s},
    function(p, st, cmd)
        h0 = h0 or p.h
        hmin = math.min(hmin, p.h)
        bankmax = math.max(bankmax, math.abs(p.phi))
        if p.t > 5.0 then bankmin_steady = math.min(bankmin_steady, math.abs(p.phi)) end
        local v = p.V * 3.6
        vmin, vmax = math.min(vmin, v), math.max(vmax, v)
    end)
print(show(r.min_left), tostring(r.handback), show(hmin), show(h0 - hmin), show(bankmax),
    show(bankmin_steady), show(vmin), show(vmax))
"""
    )
    left, hb, hmin, loss, bankmax, bankmin_steady, vmin, vmax = out
    return {
        "left": _num(left),
        "handback": hb,
        "hmin": _num(hmin),
        "loss": _num(loss),
        "bankmax": _num(bankmax),
        "bankmin_steady": _num(bankmin_steady),
        "vmin": _num(vmin),
        "vmax": _num(vmax),
    }


class TestDh_PowerShortAtHeight:
    """(dh), D16-2/D16-3: a 40 deg turn at 200 km/h a shortage cannot be held level, from
    500 m. The bank stays at 35 deg or more while height is given; the sink never passes the
    routine bound by more than 0.5 m/s (checked via the height loss staying well inside the
    bench's margin); control left stays above 0.4; the bank never passes 45 deg."""

    @pytest.mark.parametrize("direction", [1, -1])
    def test_bank_holds_height_gives_control_left_stays_above_0_4(
        self, direction: int
    ) -> None:
        res = _break_power_short(200.0, 500.0, direction, 0.4, duration_s=10.0)
        assert res["handback"] == "nil", res
        assert res["left"] is not None and res["left"] > 0.4, res
        assert res["bankmax"] is not None and res["bankmax"] <= 45.0, res
        # The bank is held near the target for most of the roll-in/turn, not eased away.
        assert res["bankmin_steady"] is not None and res["bankmin_steady"] >= 35.0, res
        assert res["loss"] is not None and 0.0 < res["loss"] < 50.0, res
        assert res["vmin"] is not None and res["vmin"] > 200.0 * 0.97, res

    def test_counterfactual_break_spare_off_eases_the_bank_and_gives_no_height(
        self,
    ) -> None:
        """D16-3's own counterfactual: with `break_spare` 0, the bank eases at once and no
        height is given -- measured against the built case above, not re-derived."""
        out = _run(
            _BREAK_GOAL.format(dir=1)
            + """
local prof = with_cfg({ lift_short_test = 0.4, break_spare = 0.0 })
local hmin, bankmin_steady = 1e9, 1e9
local h0 = nil
local r = T.run_case(L, S, prof, { v_kmh = 200.0, c = 0.4, h_m = 500.0 }, goal, 10.0,
    function(p, st, cmd)
        h0 = h0 or p.h
        hmin = math.min(hmin, p.h)
        if p.t > 5.0 then bankmin_steady = math.min(bankmin_steady, math.abs(p.phi)) end
    end)
print(show(h0 - hmin), show(bankmin_steady))
"""
        )
        off_loss, off_bankmin_steady = _nums(out)
        on = _break_power_short(200.0, 500.0, 1, 0.4, duration_s=10.0)
        assert on["loss"] is not None and off_loss < on["loss"], (off_loss, on["loss"])
        assert (
            on["bankmin_steady"] is not None
            and off_bankmin_steady < on["bankmin_steady"]
        ), (off_bankmin_steady, on["bankmin_steady"])


class TestDi_TheClearance:
    """(di), D16-4: the same shortage from 150 m -- never under 95 m."""

    @pytest.mark.parametrize("direction", [1, -1])
    def test_never_under_95_m_from_150_m(self, direction: int) -> None:
        res = _break_power_short(200.0, 150.0, direction, 0.4, duration_s=15.0)
        assert res["handback"] == "nil", res
        assert res["hmin"] is not None and res["hmin"] >= 95.0, res


class TestDj_TheLowBreak:
    """(dj), D16-4: at 60 m from 150 and 200 km/h, left and right: the lowest height is at or
    above 47.5 m, and inside 10 % of 60 m at 20 s after the end. The one law's own version of
    today's strict xfail at 60 m (47.31 m against 47.5 m) -- no xfail here."""

    @pytest.mark.parametrize("direction", [1, -1])
    @pytest.mark.parametrize("v_kmh", [150.0, 200.0])
    def test_never_under_47_5_m_and_within_10_pct_at_20s(
        self, v_kmh: float, direction: int
    ) -> None:
        out = _run(
            _BREAK_GOAL.format(dir=direction)
            + f"""
local hmin = 1e9
local r = T.run_case(L, S, P, {{ v_kmh = {v_kmh}, c = 0.4, h_m = 60.0 }}, goal, 40.0,
    function(p, st, cmd)
        hmin = math.min(hmin, p.h)
    end)
print(show(r.min_left), tostring(r.handback), show(hmin), show(r.plant.h))
"""
        )
        _left, hb, hmin, h_end = out
        assert hb == "nil", out
        hmin_v = _num(hmin)
        assert hmin_v is not None and hmin_v >= 47.5, out
        h_end_v = _num(h_end)
        assert h_end_v is not None and abs(h_end_v - 60.0) <= 6.0, out

    def test_from_100_kmh_printed(self) -> None:
        """Printed, as the plan asks ('Also from 100 km/h, printed'); not gated the same way,
        since under 80 km/h the content is Stage 7's own blend, not this amendment's."""
        out = _run(
            _BREAK_GOAL.format(dir=1)
            + """
local hmin = 1e9
local r = T.run_case(L, S, P, { v_kmh = 100.0, c = 0.3, h_m = 60.0 }, goal, 40.0,
    function(p, st, cmd) hmin = math.min(hmin, p.h) end)
print(tostring(r.handback), show(hmin))
"""
        )
        assert out[0] == "nil", out


#: (dn), D15-5: left, right, left at 200 km/h, each called as the last one ends; the third
#: (left) reversed to right 3 s into its own turn. The toy's pedal-moved nose on
#: (`T.YAW_FIT[200]`). A raw driver, not `T.run_case`, since a new goal is issued mid-run from
#: the driver itself (`T.run_case`'s own `goal` callback runs once, at the start).
_DN_SEQUENCE = """
local y = T.YAW_FIT[200]
local p = T.new({ cfg = CFG, v_kmh = 200.0, c = 0.4, h_m = 500.0, yaw = y })
local sig = S.new()
local t = 0.0
for _ = 1, 12 do S.sample(sig, t, T.raw(p), CFG); t = t + p.law_dt end
local measured = T.measured(p, sig, P)
local command = { pitch = p.ck.s, roll = p.ck.l, collective = p.ck.c, pedals = -p.ck.d }
local state = L.init_at_take(measured, LIMITS, command, nil, P)
local out0 = L.outputs(state, measured, P)
local written = { s = out0.pitch, l = out0.roll, c = out0.collective, d = -out0.pedals }

local function set_break(st, dir)
    st.heading_goal_deg = (p.psi - dir * 90.0) % 360.0
    st.rate_override_deg_s = -dir * 40.0
    st.alt_goal_m = p.h
    return st
end

state = set_break(state, 1) -- left
local phase, phase3_start = 1, nil
local bank_max = 0.0
local theta_hist, phi_hist = {}, {}
local n = math.floor(90.0 / p.law_dt + 0.5)
for i = 1, n do
    T.step(p, written)
    S.sample(sig, t, T.raw(p), CFG)
    t = t + p.law_dt
    measured = T.measured(p, sig, P)
    state = L.update(state, p.law_dt, measured, LIMITS, P)
    if state.handback_reason then print("handback", state.handback_reason); break end
    local out = L.outputs(state, measured, P)
    written = { s = out.pitch, l = out.roll, c = out.collective, d = -out.pedals }
    bank_max = math.max(bank_max, math.abs(p.phi))
    theta_hist[#theta_hist + 1] = p.theta
    phi_hist[#phi_hist + 1] = p.phi
    if phase == 1 and state.in_band_heading then
        state = set_break(state, -1) -- right
        phase = 2
    elseif phase == 2 and state.in_band_heading then
        state = set_break(state, 1) -- left
        phase, phase3_start = 3, p.t
    elseif phase == 3 and phase3_start ~= nil and p.t - phase3_start > 3.0
        and p.t - phase3_start < 3.0 + p.law_dt
    then
        state = set_break(state, -1) -- reversed, mid-turn
        phase = 4
    end
end
local tmin, tmax, pmin, pmax = 1e9, -1e9, 1e9, -1e9
local last5_t0 = (#theta_hist) * p.law_dt - 5.0
for i = 1, #theta_hist do
    if i * p.law_dt >= last5_t0 then
        tmin, tmax = math.min(tmin, theta_hist[i]), math.max(tmax, theta_hist[i])
        pmin, pmax = math.min(pmin, phi_hist[i]), math.max(pmax, phi_hist[i])
    end
end
print(tostring(state.handback_reason), show(bank_max), show(tmax - tmin), show(pmax - pmin))
"""


class TestDn_InARowCalmBothWays:
    """(dn), D15-5: breaks called in a row as each ends, and one reversed mid-turn, with the
    toy's pedal-moved nose on. No swing that keeps its size, operationalised as "settled, not
    still oscillating" in the final 5 s of a 90 s run well past the last command: the pitch and
    bank ranges there must be small. Checked closed-loop first (implementation-stage5.md)."""

    def test_no_handback_and_bank_stays_sane_through_the_sequence(self) -> None:
        out = _run(_DN_SEQUENCE)
        handback, bank_max, _theta_range, _phi_range = out
        assert handback == "nil", out
        assert _num(bank_max) is not None and _num(bank_max) <= 45.0, out

    def test_settles_no_sustained_swing_in_pitch_or_bank(self) -> None:
        out = _run(_DN_SEQUENCE)
        _handback, _bank_max, theta_range, phi_range = out
        theta_range_v, phi_range_v = _num(theta_range), _num(phi_range)
        assert theta_range_v is not None and theta_range_v < 1.0, out
        assert phi_range_v is not None and phi_range_v < 1.0, out

    def test_left_and_right_differ_no_more_than_an_ordinary_turns(self) -> None:
        """A first cut: the plan names no specific bench figure for "an ordinary turn's left
        and right" at 200 km/h with the pedal-moved nose on, so this measures one here (a plain
        90 deg heading command, not a break) and compares against it, rather than against an
        unstated number."""

        def band_t(dir: int, turn: bool) -> float | None:
            if turn:
                goal_lua = (
                    f"local target = nil\n"
                    f"local function goal(st, p)\n"
                    f"    target = (p.psi + ({dir}) * 90.0) % 360.0\n"
                    f"    st.heading_goal_deg = target\n"
                    f"    st.alt_goal_m = p.h\n"
                    f"    return st\n"
                    f"end\n"
                    f"local function wrap180(d) d = d % 360.0; "
                    f"if d > 180.0 then d = d - 360.0 end; return d end\n"
                )
            else:
                goal_lua = _BREAK_GOAL.format(dir=dir)
            out = _run(
                goal_lua
                + f"""
local y = T.YAW_FIT[200]
local band_t = nil
local r = T.run_case(L, S, P, {{ v_kmh = 200.0, c = 0.4, h_m = 500.0, yaw = y }}, goal,
    {"30.0" if turn else "20.0"},
    function(p, st, cmd)
        if band_t == nil and math.abs(wrap180(p.psi - target)) <= 5.0 then band_t = p.t end
    end)
print(tostring(r.handback), show(band_t))
"""
            )
            assert out[0] == "nil", out
            return _num(out[1])

        break_left, break_right = band_t(1, False), band_t(-1, False)
        turn_left, turn_right = band_t(1, True), band_t(-1, True)
        assert break_left is not None and break_right is not None
        assert turn_left is not None and turn_right is not None
        break_asym = abs(break_left - break_right)
        turn_asym = abs(turn_left - turn_right)
        # First cut: the break's own left/right asymmetry stays the same order of magnitude as
        # the ordinary turn's, not an unstated exact bound.
        assert break_asym < 5.0 * turn_asym + 0.5, (break_asym, turn_asym)


#: (do), D16-1: called at 60 km/h and in the hover. `s7`/`hov` (amendment 14's slow-flight
#: harness) already tracks every field this test needs; the break's own three goals are set by
#: hand on the toy (the `law_break_goal` convention every other amendment-16 toy test uses),
#: including the speed goal `law_break_goal` itself would write (the toy drives
#: `flight_law_one.lua` directly, never through `flight_control.lua`'s seam).
_DO_BREAK_GOAL = (
    "function(st, p) st.heading_goal_deg = (p.psi + 90) % 360; "
    "st.rate_override_deg_s = 40.0; st.alt_goal_m = p.h; "
    "st.speed_goal_mps = 200.0 / 3.6; return st end"
)


class TestDo_FromSlow:
    """(do), D16-1: called at 60 km/h and in the hover -- every command finite, the pedal
    never past its stop, the speed-up for control and the pedal line as built, 200 km/h
    reached. Sanity, not a timing (the plan's own words)."""

    @pytest.mark.parametrize("v_kmh", [60.0, 0.0])
    def test_every_command_finite_pedal_never_past_its_stop_200_reached(
        self, v_kmh: float
    ) -> None:
        cases = _s7(f's7("c", hov({{ v_kmh = {v_kmh} }}), {_DO_BREAK_GOAL}, 90.0)')
        c = cases["c"]
        assert c["hb"] == "nil", c
        assert c["finite"] == "true", c
        assert float(c["pmin"]) >= 0.0, c  # the pedal never past its stop
        assert float(c["ias_end"]) >= 195.0, c  # 200 km/h reached


# BL-B144: the hover commands as goal inputs (`hover_h`, `hover_v`), on the slow toy.

_HV = """
-- One hover case: `goal(st)` sets the hover goal after the take. Prints, from `late` s on, the
-- ground speed along and across the nose (mean and the largest distance from `f`/`r`, m/s), the
-- largest distance from the spot once it is set (m), the bank's largest (deg) and the heading's
-- largest distance from the start (deg); over the whole case the height's range (AGL, m), the
-- largest sink and climb (m/s), the largest control step; at the end the hover goals, the end
-- cause, the height goal and whether every command stayed finite.
function hv(name, opts, goal, dur, late, f, r)
    local R = { n = 0, fs = 0.0, rs = 0.0, fe = 0.0, re = 0.0, spot = 0.0, bmax = 0.0, herr = 0.0,
        hmin = math.huge, hmax = -math.huge, sink = 0.0, climb = 0.0, step = 0.0, finite = true }
    local psi0, prev
    local r_ = T.run_case(L, S, P, opts, goal, dur, function(p, st, cmd)
        local gf, gr = T.ground_speeds(p)
        psi0 = psi0 or p.psi
        local agl = T.agl(p)
        R.hmin, R.hmax = math.min(R.hmin, agl), math.max(R.hmax, agl)
        R.sink, R.climb = math.max(R.sink, -p.w), math.max(R.climb, p.w)
        if prev ~= nil then
            for _, ax in ipairs({ "s", "l", "c", "d" }) do
                R.step = math.max(R.step, math.abs(cmd[ax] - prev[ax]))
            end
        end
        prev = cmd
        for _, ax in ipairs({ "s", "l", "c", "d" }) do
            if not (cmd[ax] == cmd[ax]) then R.finite = false end
        end
        if p.t >= late then
            R.n = R.n + 1
            R.fs, R.rs = R.fs + gf, R.rs + gr
            if f ~= nil then R.fe = math.max(R.fe, math.abs(gf - f)) end
            if r ~= nil then R.re = math.max(R.re, math.abs(gr - r)) end
            R.bmax = math.max(R.bmax, math.abs(p.phi))
            R.herr = math.max(R.herr, math.abs((p.psi - psi0 + 180.0) % 360.0 - 180.0))
            local h = st.hover_h
            if type(h) == "table" and h.x ~= nil then
                R.spot = math.max(R.spot, math.sqrt((p.x - h.x) ^ 2 + (p.z - h.z) ^ 2))
            end
        end
    end)
    local st = r_.state
    local out = { "CASE", name }
    local function kv(k, v) out[#out + 1] = k .. "=" .. show(v) end
    kv("hb", r_.handback)
    kv("f_mean", R.fs / math.max(R.n, 1)) kv("r_mean", R.rs / math.max(R.n, 1))
    kv("fe", R.fe) kv("re", R.re) kv("spot", R.spot) kv("bmax", R.bmax) kv("herr", R.herr)
    kv("hmin", R.hmin) kv("hmax", R.hmax) kv("sink", R.sink) kv("climb", R.climb)
    kv("step", R.step) kv("finite", R.finite)
    kv("h_kind", type(st.hover_h) == "table" and st.hover_h.kind or nil)
    kv("spot_set", type(st.hover_h) == "table" and st.hover_h.x ~= nil)
    kv("v_on", st.hover_v ~= nil) kv("end", st.hover_end) kv("alt_goal", st.alt_goal_m)
    kv("notice_n", st.ped_notice_n or 0) kv("margin_blocked", st.ped_margin_blocked)
    kv("w_end", r_.plant.w)
    print(table.concat(out, " "))
end
function slide(f_kmh, r_kmh)
    return function(st, p)
        st.hover_h = { kind = "move", f = f_kmh / 3.6, r = r_kmh / 3.6 }
        return st
    end
end
function vmove(rate, stop_m)
    return function(st, p)
        st.alt_goal_ref = "agl"
        st.alt_goal_m = T.agl(p)
        st.hover_v = { rate = rate, stop_m = stop_m }
        return st
    end
end
"""


def _hv(calls: str) -> dict[str, dict[str, str]]:
    return _s6(calls, _S7 + _HV)


def test_hv_a_slide_holds_10_kmh_over_the_ground_each_way_with_heading_and_height() -> (
    None
):
    """BL-B144: "move left/right/forward/back" at 10 km/h from a hover at 500 m: from 25 s on the
    ground speed within 0.5 m/s of the slide (2.78 m/s) along its own axis and of 0 across it, the
    heading within 2 deg, the bank under 5 deg, the height within 10 %, no hand-back."""
    v = 10.0 / 3.6
    cases = _hv(
        f"""
hv("left", hov({{}}), slide(0, -10), 45.0, 25.0, 0.0, {-v})
hv("right", hov({{}}), slide(0, 10), 45.0, 25.0, 0.0, {v})
hv("forward", hov({{}}), slide(10, 0), 45.0, 25.0, {v}, 0.0)
hv("back", hov({{}}), slide(-10, 0), 45.0, 25.0, {-v}, 0.0)
"""
    )
    for name, case in cases.items():
        assert case["hb"] == "nil" and case["finite"] == "true", (name, case)
        assert _f(case, "fe") < 0.5 and _f(case, "re") < 0.5, (name, case)
        assert _f(case, "herr") <= 2.0, (name, case)
        assert _f(case, "bmax") < 5.0, (name, case)
        assert 450.0 <= _f(case, "hmin") and _f(case, "hmax") <= 550.0, (name, case)


def test_hv_a_slide_is_bounded_to_the_profile() -> None:
    """A rule asking 40 km/h gets `hover_move_max_kmh` (15 km/h)."""
    cases = _hv(
        """
hv("fast", hov({}), slide(0, 40), 50.0, 35.0)
"""
    )
    assert _f(cases["fast"], "r_mean") == pytest.approx(15.0 / 3.6, abs=0.4), cases[
        "fast"
    ]


def test_hv_move_down_stops_itself_at_its_stop_and_says_why() -> None:
    """BL-B144 U1/Q2: "move down" from 60 m with the 15 m stop: the sink at most 2 m/s and a
    little, the height never under 13.5 m (10 % of 15 m), and the move ends on the stop with the
    height goal at 15 m and `hover_end` "floor"."""
    cases = _hv(
        """
hv("down", hov({ h_m = 60 }), vmove(-2.0, 15.0), 60.0, 0.0)
"""
    )
    case = cases["down"]
    assert case["hb"] == "nil" and case["finite"] == "true", case
    assert _f(case, "sink") <= 2.2, case
    assert _f(case, "hmin") >= 13.5, case
    assert case["v_on"] == "false" and case["end"] == "floor", case
    assert _f(case, "alt_goal") == pytest.approx(15.0), case


def test_hv_move_down_with_no_stop_goes_on_and_move_up_climbs_at_2_m_s_on_the_spot() -> (
    None
):
    """U1: a "move down" said under the stop (no stop sent) goes on down past 15 m. "Move up"
    from 500 m climbs at no more than about 2 m/s, at least 25 m in 30 s, and the ground speed
    stays under 1 m/s (he does not leave the spot to climb)."""
    cases = _hv(
        """
hv("down_low", hov({ h_m = 20 }), vmove(-2.0, nil), 10.0, 0.0)
hv("up", hov({}), vmove(2.0, nil), 30.0, 0.0, 0.0, 0.0)
"""
    )
    low = cases["down_low"]
    assert low["v_on"] == "true" and _f(low, "hmin") < 15.0, low
    up = cases["up"]
    assert up["hb"] == "nil" and up["finite"] == "true", up
    assert _f(up, "climb") <= 2.3, up
    assert _f(up, "hmax") >= 525.0, up
    assert _f(up, "fe") < 1.0 and _f(up, "re") < 1.0, up


def test_hv_hold_sets_the_spot_where_he_comes_to_rest_and_keeps_it_in_a_side_wind() -> (
    None
):
    """Q4: "hold" with a 3 m/s side wind: the spot is set once he is at rest, and from 40 s on he
    stays within 8 m of it, the heading within 2 deg and the bank under 5 deg."""
    cases = _hv(
        """
hv("spot", hov({}, { wind_e = 3.0 }), function(st) st.hover_h = { kind = "spot" }; return st end,
    120.0, 40.0)
"""
    )
    case = cases["spot"]
    assert case["hb"] == "nil" and case["finite"] == "true", case
    assert case["spot_set"] == "true", case
    assert _f(case, "spot") <= 8.0, case
    assert _f(case, "herr") <= 2.0 and _f(case, "bmax") < 5.0, case


#: A row giving a round `reference_stop_distance` of 5 m at 2 m/s
#: (`a_max`=`j_max`=1, `v_hi`=`-v_lo`=2 -- worked by hand in the owning
#: test's docstring), so the commit/arrival/ease windows below land on
#: whole metres.
_HOVER_ROW = "{ a_max = 1.0, j_max = 1.0, v_hi = 2.0, v_lo = -2.0 }"


def test_hover_vertical_commits_then_only_arrival_ends_it_not_the_decision() -> None:
    """`M.hover_vertical` commits to the stop once the plan needs its own stopping distance
    (here 5 m, worked by hand: `row` above at a 2 m/s rate), but only actual arrival there
    (within `hover_down_arrival_tol_m`, `CFG`'s 0.3 m here) -- not the commit -- clears the
    move and sets `hover_end` "floor"; the commit itself only moves the goal to the stop and
    marks `committed`, it does not end anything. Said from clear of that window (21 m, more
    than 5 m above the 15 m stop) it is untouched."""
    row = _HOVER_ROW
    out = _run(
        f"""
local row = {row}
local function call(ref_agl, hv)
    local nx = {{ hover_v = hv, ref_h = {{ x = 0.0, v = -2.0, a = 0.0 }} }}
    local rate = L.hover_vertical(nx, ref_agl, row, 1.0, CFG, LIMITS, nil)
    print(show(rate), show(nx.alt_goal_m), tostring(nx.hover_end),
        type(nx.hover_v) == "table" and tostring(nx.hover_v.committed) or "nil")
end
-- Exactly at the window's own edge (15 + 5): commits, does not end.
call(20.0, {{ rate = -2.0, stop_m = 15.0 }})
-- Still committed, not yet arrived: the goal holds at the stop, untouched.
call(16.0, {{ rate = -2.0, stop_m = 15.0, committed = true }})
-- Arrives: only now does it end, with "floor".
call(15.0, {{ rate = -2.0, stop_m = 15.0, committed = true }})
-- Clear of the window, from higher up: unaffected, still sinking at the full rate.
call(21.0, {{ rate = -2.0, stop_m = 15.0 }})
-- 0.2 m short of the stop, inside the 0.3 m tolerance: counts as arrived.
call(15.2, {{ rate = -2.0, stop_m = 15.0, committed = true }})
-- 0.4 m short, outside the tolerance: still committed, still not ended.
call(15.4, {{ rate = -2.0, stop_m = 15.0, committed = true }})
"""
    )
    lines = [" ".join(out[i : i + 4]) for i in range(0, len(out), 4)]
    assert lines[0] == "0.000000000 15.000000000 nil true"
    assert lines[1] == "0.000000000 15.000000000 nil true"
    assert lines[2] == "0.000000000 15.000000000 floor nil"
    assert lines[3] == "-2.000000000 21.000000000 nil nil"
    assert lines[4] == "0.000000000 15.000000000 floor nil"
    assert lines[5] == "0.000000000 15.000000000 nil true"


def test_hover_vertical_eases_toward_bare_ground_with_no_stop_and_no_floor_crossing() -> (
    None
):
    """With no stop (past it, or never commanded one) the sink still eases out over the same
    stopping distance as it nears bare ground (here 5 m, the same row as above) -- no stop, no
    ground detection, just a floor under the goal: at 10 m (clear of the window)
    the full rate stands; at 2.5 m (half way through it) the rate is halved; at and under 0 m
    the rate reads 0 and the goal itself never reads under 0."""
    row = _HOVER_ROW
    out = _run(
        f"""
local row = {row}
local function call(ref_agl)
    local nx = {{ hover_v = {{ rate = -2.0, stop_m = nil }}, ref_h = {{ x = 0.0, v = -2.0, a = 0.0 }} }}
    local rate = L.hover_vertical(nx, ref_agl, row, 1.0, CFG, LIMITS, nil)
    print(show(rate), show(nx.alt_goal_m))
end
call(10.0)
call(2.5)
call(0.0)
call(-1.0)
"""
    )
    lines = [" ".join(out[i : i + 2]) for i in range(0, len(out), 2)]
    assert lines[0] == "-2.000000000 10.000000000"
    assert lines[1] == "-1.000000000 2.500000000"
    # `-2.0 * clamp(0.0, 0, 1)` is Lua's own signed zero, not a sign error.
    assert lines[2] == "-0.000000000 0.000000000"
    assert lines[3] == "-0.000000000 0.000000000"


def test_hover_v_end_ref_reverts_to_baro_at_the_floor_and_stays_agl_under_it() -> None:
    """The height reference/goal once a move up/down ends without a goal of its own -- the
    player's own barometric reference at the height reached (ASL = AGL + the offset), where
    the floor (50 m here) allows it; AGL otherwise -- the height reached under the floor, no
    prior barometric reference, or no ASL-AGL offset known."""
    out = _run(
        """
local function call(h_agl, prior_ref, floor_m, offset)
    local ref, m = L.hover_v_end_ref(h_agl, prior_ref, floor_m, offset)
    print(tostring(ref), show(m))
end
call(60.0, "baro", 50.0, 100.0)
call(40.0, "baro", 50.0, 100.0)
call(60.0, "agl", 50.0, 100.0)
call(60.0, "baro", 50.0, nil)
call(60.0, nil, 50.0, 100.0)
"""
    )
    lines = [" ".join(out[i : i + 2]) for i in range(0, len(out), 2)]
    assert lines[0] == "baro 160.000000000"
    assert lines[1] == "agl 40.000000000"
    assert lines[2] == "agl 60.000000000"
    assert lines[3] == "agl 60.000000000"
    assert lines[4] == "agl 60.000000000"


def test_step_hover_ped_limit_margin_latch_debounces_and_unlatches_at_rest() -> None:
    """`ped_margin_blocked` (the rule's own synchronous refusal of "move up") reads the pedal
    itself -- at or under `pedal_ceiling_margin` (0.05) -- debounced over `yaw_out_fast_s`
    (0.2 s, the D14-8 debounce, reused rather than a new tunable), with no climb running at
    all: a margin oscillating in and out of the limit faster than that, each stretch under the
    debounce, never latches; once it does latch, the pedal freeing back up un-latches it at
    once -- never a one-way latch."""
    finite_fn = _extract_lua_function(_LAW_LUA, "finite").replace(
        "local function finite", "function finite", 1
    )
    body = _extract_lua_function(_LAW_LUA, "step_hover_ped_limit")
    out = _run(
        f"""
M = L
{finite_fn}
{body}
local ms = 0.0
local function call(dt, ped_left)
    local nx = {{ ped_left = ped_left, ped_margin_s = ms, alt_goal_m = 80.0 }}
    step_hover_ped_limit(nx, {{ w = 0.0 }}, dt, LIMITS, P)
    print(show(nx.ped_margin_s), tostring(nx.ped_margin_blocked))
    ms = nx.ped_margin_s
end
-- 0.15 s at or under the margin (3 x 0.05 s), under the 0.2 s debounce: never latches.
call(0.05, 0.03)
call(0.05, 0.03)
call(0.05, 0.03)
-- The pedal frees up for one step: the count resets, not merely pauses.
call(0.05, 0.5)
-- At the margin again from 0: three more steps, still only 0.15 s, still clear.
call(0.05, 0.05)
call(0.05, 0.05)
call(0.05, 0.05)
-- A fourth step reaches 0.2 s continuously: only now does it latch.
call(0.05, 0.05)
-- The pedal frees back up: un-latches at once.
call(0.05, 0.5)
"""
    )
    lines = [" ".join(out[i : i + 2]) for i in range(0, len(out), 2)]
    assert lines[0] == "0.050000000 false"
    assert lines[1] == "0.100000000 false"
    assert lines[2] == "0.150000000 false"
    assert lines[3] == "0.000000000 false"
    assert lines[4] == "0.050000000 false"
    assert lines[5] == "0.100000000 false"
    assert lines[6] == "0.150000000 false"
    assert lines[7] == "0.200000000 true"
    assert lines[8] == "0.000000000 false"


def test_step_hover_ped_limit_notices_a_stuck_climb_once_per_move_without_ending_it() -> (
    None
):
    """A move up already running that genuinely cannot climb (`lim_reason` "ped" and the
    vertical speed itself at or under `pedal_block_climb_mps`, continuously for `pedal_block_s`)
    counts `ped_notice_n` up once -- not again while the same move stays stuck, nor again once
    it frees and sticks again -- and never clears `hover_v`: the move itself keeps running. A
    fresh move (a new `hover_v` table, as a freshly accepted "move up" gets) can be notified
    again."""
    finite_fn = _extract_lua_function(_LAW_LUA, "finite").replace(
        "local function finite", "function finite", 1
    )
    body = _extract_lua_function(_LAW_LUA, "step_hover_ped_limit")
    out = _run(
        f"""
M = L
{finite_fn}
{body}
local hv = {{ rate = 2.0, stop_m = nil }}
local bs, notice_n = 0.0, 0
local function call(dt, w, fresh_move)
    if fresh_move then hv = {{ rate = 2.0, stop_m = nil }}; bs = 0.0 end
    local nx = {{ lim_reason = "ped", hover_v = hv, ped_block_s = bs,
        ped_notice_n = notice_n, alt_goal_m = 80.0 }}
    step_hover_ped_limit(nx, {{ w = w }}, dt, LIMITS, P)
    print(show(nx.ped_block_s), show(nx.ped_notice_n), tostring(nx.hover_v ~= nil),
        tostring(nx.hover_v and nx.hover_v.notified))
    bs, notice_n, hv = nx.ped_block_s, nx.ped_notice_n, nx.hover_v
end
-- Stuck (w at or under 0.1 m/s) for 1 s at a time: not yet 3 s, not yet noticed.
call(1.0, 0.0)
call(1.0, 0.0)
-- The third second reaches 3 s continuously: notices now, hover_v survives, not ended.
call(1.0, 0.0)
-- Still stuck: never a second notice for the same move.
call(1.0, 0.0)
-- Frees up (climbing fine): the count resets, the notice already said stays said.
call(1.0, 1.0)
-- A freshly accepted "move up" (a new hover_v table): can be notified again, from 0.
call(1.0, 0.0, true)
call(1.0, 0.0)
call(1.0, 0.0)
"""
    )
    lines = [" ".join(out[i : i + 4]) for i in range(0, len(out), 4)]
    assert lines[0] == "1.000000000 0.000000000 true nil"
    assert lines[1] == "2.000000000 0.000000000 true nil"
    assert lines[2] == "3.000000000 1.000000000 true true"
    assert lines[3] == "4.000000000 1.000000000 true true"
    assert lines[4] == "0.000000000 1.000000000 true true"
    assert lines[5] == "1.000000000 1.000000000 true nil"
    assert lines[6] == "2.000000000 1.000000000 true nil"
    assert lines[7] == "3.000000000 2.000000000 true true"


def test_hv_a_move_up_on_a_limiting_pedal_climbs_on_or_is_told_once_but_keeps_running() -> (
    None
):
    """Toy, hover at 500 m, "move up" at 2 m/s with the real right-pedal stop varied, clear of
    the margin at rest (0.53, 0.51) or at/past it (0.50, 0.48): he climbs on steady and is
    never told he cannot at the two clear stops; at the two blocked stops he is told once he
    cannot climb on the right pedal left, but the move itself keeps running (not ended) --
    matching the ticket's own reproduction (steady ~1.05/~0.35 m/s climbing; ~0.00/-0.7 m/s
    not)."""
    cases = _hv(
        """
hv("s53", hov({}, { stop = 0.53 }), vmove(2.0, nil), 15.0, 0.0)
hv("s51", hov({}, { stop = 0.51 }), vmove(2.0, nil), 15.0, 0.0)
hv("s50", hov({}, { stop = 0.50 }), vmove(2.0, nil), 15.0, 0.0)
hv("s48", hov({}, { stop = 0.48 }), vmove(2.0, nil), 15.0, 0.0)
"""
    )
    for case in cases.values():
        assert case["v_on"] == "true" and case["end"] == "nil", case
    # A slow climb holds the pedal at its margin too: a second "move up" is not refused then.
    assert cases["s53"]["margin_blocked"] == cases["s51"]["margin_blocked"] == "false"
    assert cases["s50"]["margin_blocked"] == cases["s48"]["margin_blocked"] == "true"
    assert _f(cases["s53"], "notice_n") == 0.0 and _f(cases["s53"], "w_end") > 0.8
    assert _f(cases["s51"], "notice_n") == 0.0 and _f(cases["s51"], "w_end") > 0.2
    assert _f(cases["s50"], "notice_n") == 1.0 and abs(_f(cases["s50"], "w_end")) < 0.3
    assert _f(cases["s48"], "notice_n") == 1.0 and _f(cases["s48"], "w_end") < -0.3


def test_hv_a_blocked_move_up_climbs_again_by_itself_once_the_pedal_frees_up() -> None:
    """The same "move up" at the 0.48 stop (genuinely blocked, told once), the pedal freeing
    up to the unlimited stop at 8 s: he climbs again by himself, with no second notice."""
    out = _run(
        _S7
        + _HV
        + """
local freed = false
local r = T.run_case(L, S, P, hov({}, { stop = 0.48 }), vmove(2.0, nil), 20.0,
    function(p, st, cmd)
        if not freed and p.t > 8.0 then p.slow.stop = 0.678; freed = true end
    end)
print(show(r.state.ped_notice_n or 0), tostring(r.state.hover_v ~= nil), show(r.plant.w))
"""
    )
    notice_n, v_on, w_end = out
    assert notice_n == "1.000000000"
    assert v_on == "true"
    assert float(w_end) > 1.0


def test_hv_a_repeated_move_up_while_stuck_gets_its_own_full_time_before_the_line() -> (
    None
):
    """Stuck at the 0.50 stop, "move up" again through the real `law_apply_goal` the moment the
    first notice comes: the second notice is a full `pedal_block_s` later, never at once."""
    out = _run(
        _S7
        + _HV
        + """
local seen, again = 0, false
T.run_case(L, S, P, hov({}, { stop = 0.50 }), vmove(2.0, nil), 10.0, function(p, st, cmd)
    if (st.ped_notice_n or 0) > seen then
        seen = st.ped_notice_n
        print(show(p.t))
        if not again then
            again = true
            apply_goal_mid_flight(st, { hover_v_set = true, hover_v = "up", hover_mps = 2.0 })
        end
    end
end)
"""
    )
    first, second = (float(t) for t in out)
    assert 2.9 < second - first < 3.3


def test_hv_a_slide_goes_on_through_the_move_down_stop() -> None:
    """ "Move down" during a slide: the 15 m stop ends only the descent."""
    case = _hv(
        """
hv("both", hov({ h_m = 30.0 }), function(st, p)
    return vmove(-2.0, 15.0)(slide(0.0, 10.0)(st, p), p)
end, 25.0, 20.0)
"""
    )["both"]
    assert case["end"] == "floor" and case["v_on"] == "false"
    assert case["h_kind"] == "move" and _f(case, "r_mean") > 1.5


def test_hv_move_down_stops_within_half_a_metre_of_15_from_several_heights() -> None:
    """ "Move down" with the 15 m stop, from several start heights: the end always lands at the
    height actually reached, not only an exact or lesser read -- within `hover_down_arrival_
    tol_m` of 15 m (0.3 m) by design, checked here against a wider 0.5 m so the plant's own
    settling cannot be mistaken for a miss."""
    out = _run(
        _S7
        + _HV
        + """
for _, h in ipairs({ 20.0, 40.0, 80.0, 150.0 }) do
    local end_agl = nil
    local r = T.run_case(L, S, P, hov({ h_m = h }), vmove(-2.0, 15.0), 100.0,
        function(p, st, cmd)
            if end_agl == nil and st.hover_end == "floor" then end_agl = T.agl(p) end
        end)
    print(show(h), show(end_agl))
end
"""
    )
    for i in range(0, len(out), 2):
        h_str, end_agl_str = out[i], out[i + 1]
        assert abs(float(end_agl_str) - 15.0) <= 0.5, (h_str, end_agl_str)


def test_hv_repeated_move_down_bypasses_the_stop_once_from_the_start_until_well_after() -> (
    None
):
    """Repeating "move down" through the real `law_apply_goal`, mid-flight: said early (clear
    of the stop's own 2 m bypass margin) it still gets the 15 m stop; said once the plan has
    already committed to it or settled at or past it, it is bypassed outright every time --
    his own call to go on down, not a stop re-armed at every repeat."""
    out = _run(
        _S7
        + _HV
        + """
local DOWN = { hover_v_set = true, hover_v = "down", hover_mps = 2.0, hover_stop_m = 15.0 }
local repeat_times, idx = { 5.0, 25.0, 35.0 }, 1
local r = T.run_case(L, S, P, hov({ h_m = 60.0 }), vmove(-2.0, 15.0), 45.0,
    function(p, st, cmd)
        if idx <= #repeat_times and p.t >= repeat_times[idx] then
            apply_goal_mid_flight(st, DOWN)
            print(show(repeat_times[idx]), tostring(st.hover_v and st.hover_v.stop_m))
            idx = idx + 1
        end
    end)
print("final", tostring(r.state.hover_v ~= nil))
"""
    )
    assert out[0:2] == ["5.000000000", "15"]
    assert out[2:4] == ["25.000000000", "nil"]
    assert out[4:6] == ["35.000000000", "nil"]
    assert out[6:8] == ["final", "true"]


@pytest.mark.parametrize("kmh,stands", [(20.0, True), (60.0, False)])
def test_speed_during_a_descent_below_15_m_ends_the_move_only_above_the_hover_boundary(
    kmh: float, stands: bool
) -> None:
    """ "Speed 20" and "speed 60" said mid-flight, below the 15 m stop, through the real
    `law_apply_goal`: at or below the hover boundary (25 km/h) the move stands; above it, the
    same "speed ends a move" rule as at any other height ends it."""
    out = _run(
        _S7
        + _HV
        + f"""
local applied = false
local r = T.run_case(L, S, P, hov({{ h_m = 30.0 }}), vmove(-2.0, nil), 20.0,
    function(p, st, cmd)
        if not applied and T.agl(p) < 15.0 then
            apply_goal_mid_flight(st, {{ ias_kmh = {kmh} }})
            print(tostring(st.hover_v ~= nil), tostring(st.hover_end))
            applied = true
        end
    end)
"""
    )
    v_on, end_cause = out
    assert (v_on == "true") is stands
    assert (end_cause == "nil") is stands
    if not stands:
        assert end_cause == "speed"


def test_baro_move_up_hold_speed_120_stays_barometric_at_the_height_reached() -> None:
    """A baro goal at 500 m, "move up", "hold", then a resulting "speed 120" through the real
    `law_apply_goal`: the move itself forces AGL (gap 4 would otherwise lose the reference);
    "hold" reverts to the player's own barometric reference at the height actually reached;
    the later speed -- not itself above the hover boundary, the move already ended -- leaves
    that reference untouched."""
    out = _run(
        _S7
        + _HV
        + """
local up_sent, held = false, false
local r = T.run_case(L, S, P, hov({}), function(st, p)
    st.alt_goal_m, st.alt_goal_ref = 500.0, "baro"
    return st
end, 30.0, function(p, st, cmd)
    if not up_sent and p.t > 2.0 then
        apply_goal_mid_flight(st, { hover_v_set = true, hover_v = "up", hover_mps = 2.0,
            asl_agl_offset = 100.0 })
        print(tostring(st.alt_goal_ref))
        up_sent = true
    elseif up_sent and not held and p.t > 8.0 then
        apply_goal_mid_flight(st, { hover_h = "hold", hover_v_set = true,
            asl_agl_offset = 100.0 })
        print(tostring(st.alt_goal_ref), show(st.alt_goal_m), show(T.agl(p)))
        held = true
    end
end)
apply_goal_mid_flight(r.state, { ias_kmh = 120.0, asl_agl_offset = 100.0 })
print(tostring(r.state.alt_goal_ref), show(r.state.alt_goal_m))
"""
    )
    assert out[0] == "agl"
    ref, goal_m_str, agl_str = out[1], out[2], out[3]
    assert ref == "baro"
    goal_m, agl = float(goal_m_str), float(agl_str)
    # ASL = AGL + 100 on this (ground-less) toy case -- the reverted baro goal is the height
    # actually reached, not the original 500 m.
    assert abs(goal_m - (agl + 100.0)) < 1.0
    after_ref, after_goal_m_str = out[4], out[5]
    assert after_ref == "baro"
    assert float(after_goal_m_str) == pytest.approx(goal_m)


def test_hv_a_descent_to_0_with_pedal_in_hand_eases_out_with_no_d14_8_and_a_prompt_move_up() -> (
    None
):
    """A "move down" with no stop, pedal in hand (never at its limit): no speed-up for control
    (D14-8) fires, the sink under 1 m/s once near the ground, the height goal never reads
    under 0, and a "move up" said from there is accepted at once, at the full rate."""
    out = _run(
        _S7
        + _HV
        + """
local pedal_fired, min_goal, max_sink = false, math.huge, 0.0
local reached_ground, up_sent = false, false
local up_rate_after
local r = T.run_case(L, S, P, hov({ h_m = 20.0 }), vmove(-2.0, nil), 25.0,
    function(p, st, cmd)
        local agl = T.agl(p)
        if st.hover_end == "pedal" then pedal_fired = true end
        min_goal = math.min(min_goal, st.alt_goal_m or math.huge)
        if agl < 1.0 then max_sink = math.max(max_sink, -p.w) end
        if not reached_ground and agl < 0.5 then reached_ground = true end
        if reached_ground and not up_sent then
            apply_goal_mid_flight(st, { hover_v_set = true, hover_v = "up", hover_mps = 2.0 })
            up_rate_after = st.hover_v and st.hover_v.rate
            up_sent = true
        end
    end)
print(tostring(pedal_fired), show(min_goal), show(max_sink), show(up_rate_after))
"""
    )
    pedal_fired, min_goal, max_sink, up_rate_after = out
    assert pedal_fired == "false"
    assert float(min_goal) >= 0.0
    assert float(max_sink) < 1.0
    assert float(up_rate_after) == pytest.approx(2.0)


def test_hv_a_real_pedal_out_at_1_to_5_m_still_fires_d14_8() -> None:
    """A low hover (1-5 m AGL) with the right pedal genuinely at its stop still raises the
    speed-up for control (D14-8, `hover_end` "pedal"), within that band -- unaffected by the
    "cannot climb" notice mechanism, which only ever touches a move up, never a hold."""
    out = _run(
        _S7
        + _HV
        + """
for _, h in ipairs({ 3.0, 5.0 }) do
    local fired_agl = nil
    local r = T.run_case(L, S, P, hov({ h_m = h }, { stop = 0.40 }),
        function(st, p) st.hover_h = { kind = "spot" }; return st end, 20.0,
        function(p, st, cmd)
            if fired_agl == nil and st.hover_end == "pedal" then fired_agl = T.agl(p) end
        end)
    print(show(h), tostring(fired_agl))
end
"""
    )
    for i in range(0, len(out), 2):
        h_str, fired_agl_str = out[i], out[i + 1]
        assert fired_agl_str != "nil", (h_str, fired_agl_str)
        fired_agl = float(fired_agl_str)
        assert 1.0 <= fired_agl <= 5.0, (h_str, fired_agl_str)


def test_spot_velocity_points_back_slowly_and_is_bounded() -> None:
    """The spot hold's ask: 0 inside the 2 m dead band; 8 m north of the spot facing north asks
    0.6 m/s back (along the nose, negative); 30 m off asks the 1 m/s bound; facing east, 8 m
    north asks it to the right (south is right of an east nose)."""
    out = _run(
        """
local spot = { x = 0.0, z = 0.0 }
local function pr(f, r) io.write(show(f), " ", show(r), " ") end
pr(L.spot_velocity(spot, 1.5, 0.0, 0.0, CFG))
pr(L.spot_velocity(spot, 8.0, 0.0, 0.0, CFG))
pr(L.spot_velocity(spot, 30.0, 0.0, 0.0, CFG))
pr(L.spot_velocity(spot, 8.0, 0.0, 90.0, CFG))
pr(L.spot_velocity(nil, 8.0, 0.0, 0.0, CFG))
print()
"""
    )
    vals = _nums(out)
    assert vals[0:2] == [0.0, 0.0]
    assert vals[2] == pytest.approx(-0.6, abs=1e-9) and vals[3] == pytest.approx(
        0.0, abs=1e-9
    )
    assert vals[4] == pytest.approx(-1.0, abs=1e-9)
    assert vals[6] == pytest.approx(0.0, abs=1e-9) and vals[7] == pytest.approx(
        0.6, abs=1e-9
    )
    assert vals[8:10] == [0.0, 0.0]
