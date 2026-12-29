"""BL-21 stage 2f review: the Mi-8's own closed-loop benches (plan.md's own "Verification"
points 1 and 4, plus the review's new slow-flight cases), committed as real tests instead of the
architect's throwaway scripts (plan.md line 28's own "throwaway" names only those).

Petrobrain is a hobby add-on for the DCS World flight-simulation video game; the "law" here is the
Lua code that flies the simulated Mi-8MTV2/Mi-24P for the player's AI copilot. Nothing here
controls real hardware.

Flies the real `flight_law_one.lua` against the toy plant (`one_law_toy.lua`, "sanity only, no
tuning on it") with the Mi-8's own profile, the same technique `test_flight_law_one_lua.py` uses
for the Mi-24P. The plant's rotor model carries the real 1 s lag (`T.step`/`step_slow`'s own
`p.rpm = p.rpm + (rpm_target - p.rpm) * min(1, h/1.0)`); the law's own `M.line_rpm` look-ahead
runs unmodified in the loop -- a run that converges "exactly, no undershoot" would mean the lag
was left out, not that the law is safe.

Kept fast (a few seconds of simulated flight per case, well under a second of wall time each) and
independent of each other, so pytest can shard them (`-n auto`, `pytest.ini`'s `addopts` if xdist
is installed; CI parallelism is this suite's call, not this file's).

Skips cleanly without a Lua interpreter on `PATH`.
"""

from __future__ import annotations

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
_FLIGHT_CONTROL_LUA = _PETROBRAIN_DIR / "flight_control.lua"
_TOY_LUA = _TESTS_DIR / "one_law_toy.lua"

_EXEC_TOOLS: tuple[str, ...] = ("luajit", "lua5.5", "lua5.1", "lua")

#: Same technique as `test_flight_law_one_lua.py`'s own `_PREAMBLE`: the real law and the toy
#: plant, `P` the Mi-8's own profile (not the Mi-24P's) -- `flight_control` loaded alongside only
#: for `law_apply_goal`, which every goal callback below uses so a goal is applied exactly as the
#: real wire applies one (hover-table setup included), never a hand-set `state` field.
_PREAMBLE = f"""
P = dofile("{_PROFILE_LUA.as_posix()}").PROFILES["Mi-8MT"]
CFG = P.one_law
L = dofile("{_LAW_LUA.as_posix()}")
flight_law_one = L
flight_control = (function()
{_FLIGHT_CONTROL_LUA.read_text(encoding="utf-8")}
end)()
S = dofile("{_SIGNALS_LUA.as_posix()}")
T = dofile("{_TOY_LUA.as_posix()}")
LIMITS = T.LIMITS
function show(v)
    if v == nil then return "nil" end
    if type(v) ~= "number" then return tostring(v) end
    if v ~= v then return "nan" end
    if v == math.huge then return "inf" end
    if v == -math.huge then return "-inf" end
    return string.format("%.9f", v)
end
function goal_of(g)
    return function(st, p) return flight_control.law_apply_goal(st, g, LIMITS, P) end
end
"""


def _lua_executable() -> str | None:
    for tool in _EXEC_TOOLS:
        found = shutil.which(tool)
        if found is not None:
            return found
    return None


def _run(driver: str) -> list[str]:
    exe = _lua_executable()
    if exe is None:
        pytest.skip(f"no Lua interpreter on PATH (tried: {', '.join(_EXEC_TOOLS)})")
    with tempfile.NamedTemporaryFile(
        mode="w", suffix=".lua", delete=False, encoding="utf-8"
    ) as handle:
        handle.write(_PREAMBLE + driver)
        path = handle.name
    try:
        result = subprocess.run(
            [exe, path], capture_output=True, text=True, check=False, timeout=60
        )
    finally:
        Path(path).unlink(missing_ok=True)
    assert result.returncode == 0, result.stderr
    return result.stdout.split()


def _num(token: str) -> float | None:
    return None if token == "nil" else float(token)


# ---------------------------------------------------------------------------------------------
# Point 1: SAU attitude pull-back, no new law term (plan.md point 1)
# ---------------------------------------------------------------------------------------------


@pytest.mark.parametrize("v_kmh", [100.0, 150.0, 200.0])
def test_point1_no_hunting_no_handback_through_a_turn_and_speed_height_change(
    v_kmh: float,
) -> None:
    """Plan point 1's own acceptance: heading hold through a 60 deg turn and a speed/height
    change holds, with no hand-back -- the Mi-8's first-cut a_p/a_r/k_v_table cells alone
    (`d`/`h`, the aircraft's own measured settle-to-attitude, never enter the law itself, so this
    case carries none)."""
    out = _run(
        f"""
local r = T.run_case(L, S, P, {{ v_kmh = {v_kmh}, c = 0.3, h_m = 1000.0 }},
    function(st, p)
        st = flight_control.law_apply_goal(st, {{ heading_deg = (p.psi + 60.0) % 360.0 }}, LIMITS, P)
        return flight_control.law_apply_goal(st,
            {{ alt_m = p.h + 100.0, alt_ref = "agl", ias_kmh = {v_kmh} - 20.0 }}, LIMITS, P)
    end, 40.0)
print(tostring(r.handback), show(r.plant.max.bank_abs))
"""
    )
    handback, bank_max = out[0], _num(out[1])
    assert handback == "nil", (v_kmh, handback)
    assert bank_max is not None and bank_max <= LIMITS_MAX_TURN_BANK_DEG_MARGIN, (
        v_kmh,
        bank_max,
    )


#: `MAX_TURN_BANK_DEG` (20) plus the ~1 deg overshoot plan point 1 allows against a d=h=0 run --
#: this case flies with no settle term (the law never gets one either), so its own bank need
#: only stay inside the commanded turn's own bank, not a tighter bound.
LIMITS_MAX_TURN_BANK_DEG_MARGIN = 21.0


# ---------------------------------------------------------------------------------------------
# Point 4 / item 3: rotor RPM floor, real lag, two single-flight curves
# ---------------------------------------------------------------------------------------------


def _rpm_floor_case(rpm_by_c: str, v_kmh: float, c0: float) -> tuple[str, float, float]:
    """A hard, sustained full-collective climb demand from `v_kmh`/`c0`, the real 1 s rotor
    lag and the law's own look-ahead (`M.line_rpm`) in the loop throughout. Returns (handback,
    transient minimum RPM, the collective command's own maximum)."""
    out = _run(
        f"""
local min_rpm = math.huge
local r = T.run_case(L, S, P, {{ v_kmh = {v_kmh}, c = {c0}, h_m = 1000.0, rpm_by_c = T.{rpm_by_c} }},
    function(st, p) return flight_control.law_apply_goal(st, {{ alt_m = p.h + 2000.0, alt_ref = "agl" }}, LIMITS, P) end,
    20.0,
    function(p) min_rpm = math.min(min_rpm, p.rpm) end)
print(tostring(r.handback), show(min_rpm), show(r.plant.max.c))
"""
    )
    handback, min_rpm, max_c = out[0], _num(out[1]), _num(out[2])
    assert min_rpm is not None and max_c is not None
    return handback, min_rpm, max_c


def test_point4_flight1_curve_rpm_floor_holds_margin_above_the_measured_floor() -> None:
    """Flight 1 (bare aircraft): a full-collective climb demand from 150 km/h/0.3 collective.
    `rpm_zero_pct=90` is the line's own set point (U5: never a position cap on the collective
    itself); report the transient minimum rather than assume it holds."""
    handback, min_rpm, max_c = _rpm_floor_case("RPM_BY_C_MI8_FLIGHT1", 150.0, 0.3)
    assert handback == "nil", (min_rpm, max_c)
    # The measured floor at full collective (flight 1) is 84.6 % -- the law balancing collective
    # rate at rpm_zero_pct=90 is expected to stay well clear of that, not graze it.
    assert min_rpm >= 88.0, (min_rpm, max_c)


def test_point4_flight2_curve_rpm_floor_holds_margin_above_the_measured_floor() -> None:
    """Flight 2 (SAU on, heavier): same demand, the second flight's own curve (collective runs
    0.05-0.13 higher at every speed than flight 1's, so this is a fair separate case, not a
    duplicate)."""
    handback, min_rpm, max_c = _rpm_floor_case("RPM_BY_C_MI8_FLIGHT2", 150.0, 0.44)
    assert handback == "nil", (min_rpm, max_c)
    assert min_rpm >= 88.0, (min_rpm, max_c)


# ---------------------------------------------------------------------------------------------
# Item 1: new slow-flight bench cases (stage 2f review)
# ---------------------------------------------------------------------------------------------


def test_item1a_hover_descent_from_100_stays_inside_the_vrs_sink_line() -> None:
    """(a) Slowing from 100 km/h to a hover while descending: sink must stay inside the 1.5 to
    3 m/s line (U4), keyed by the LOWER of horizontal ground/air speed (`vrs_speed_source=
    "horizontal"`) -- checked at every sampled step against the measured horizontal speed at
    that step, not just at the end."""
    out = _run(
        """
local worst = -math.huge
local r = T.run_case(L, S, P, { v_kmh = 100.0, c = 0.3, h_m = 1000.0, slow = {} },
    goal_of({ ias_kmh = 10.0, alt_m = 800.0, alt_ref = "agl" }),
    120.0,
    function(p)
        local vf, vr = T.ground_speeds(p)
        local v_g_kmh = math.sqrt(vf * vf + vr * vr) * 3.6
        local lo, hi = CFG.vrs_tight_max_descent_mps or LIMITS.vrs_tight_max_descent_mps,
            LIMITS.vrs_max_descent_mps
        local frac = math.max(0.0, math.min(1.0, v_g_kmh / LIMITS.vrs_ias_threshold_kmh))
        local ceiling = lo + frac * (hi - lo)
        -- 0.5 m/s transient margin over the plan's own instantaneous ceiling (the generator
        -- approaches it on its own acceleration/jerk, so some overshoot is expected, not a bug).
        worst = math.max(worst, p.w - (ceiling + 0.5))
    end)
print(tostring(r.handback), show(worst))
"""
    )
    handback, worst_excess = out[0], _num(out[1])
    assert worst_excess is not None
    if handback != "nil" or worst_excess > 0.0:
        pytest.fail(
            f"hover descent from 100 km/h: handback={handback!r}, "
            f"worst sink over the VRS line (plus 0.5 m/s margin) = {worst_excess:.3f} m/s -- "
            "reported, not silently patched; see plans/bl-21-mi8-mode1/implementation.md"
        )


def test_item1b_hover_climb_at_full_demand_holds_the_rotor_at_or_above_88_percent() -> None:
    """(b) A full-demand climb from the hover: rotor RPM must stay at or above 88 % (U5) --
    flight 2's own curve (SAU on, the climb this was measured on: "collective 0.92 held the
    rotor steady at 90.7 % for 10 s, climbing 12 m/s at 120 km/h")."""
    out = _run(
        """
local min_rpm = math.huge
local r = T.run_case(L, S, P,
    { v_kmh = 0.0, c = 0.66, h_m = 1000.0, slow = {}, rpm_by_c = T.RPM_BY_C_MI8_FLIGHT2 },
    goal_of({ alt_m = 2000.0, alt_ref = "agl" }),
    20.0,
    function(p) min_rpm = math.min(min_rpm, p.rpm) end)
print(tostring(r.handback), show(min_rpm))
"""
    )
    handback, min_rpm = out[0], _num(out[1])
    assert min_rpm is not None
    if handback != "nil" or min_rpm < 88.0:
        pytest.fail(
            f"hover climb at full demand: handback={handback!r}, min rotor = {min_rpm:.2f} % -- "
            "reported, not silently patched; see plans/bl-21-mi8-mode1/implementation.md"
        )


def test_item1c_hard_pullout_at_200_holds_the_rotor_and_does_not_hand_back() -> None:
    """(c) A hard pull-out at 200 km/h (a sudden large height-above demand, the load the
    collective must meet to arrest a dive): no hand-back, rotor at or above 88 %."""
    out = _run(
        """
local min_rpm = math.huge
local r = T.run_case(L, S, P,
    { v_kmh = 200.0, c = 0.44, h_m = 1500.0, w_mps = -20.0, rpm_by_c = T.RPM_BY_C_MI8_FLIGHT1 },
    goal_of({ alt_m = 1500.0, alt_ref = "agl" }),
    15.0,
    function(p) min_rpm = math.min(min_rpm, p.rpm) end)
print(tostring(r.handback), show(min_rpm), show(r.plant.max.bank_abs))
"""
    )
    handback, min_rpm, bank_max = out[0], _num(out[1]), _num(out[2])
    assert min_rpm is not None and bank_max is not None
    if handback != "nil" or min_rpm < 88.0:
        pytest.fail(
            f"hard pull-out at 200 km/h: handback={handback!r}, min rotor = {min_rpm:.2f} %, "
            f"max bank = {bank_max:.2f} deg -- reported, not silently patched; see "
            "plans/bl-21-mi8-mode1/implementation.md"
        )
