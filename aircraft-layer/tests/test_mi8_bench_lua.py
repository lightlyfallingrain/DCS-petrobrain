"""Closed-loop benches for Mode 1 on the Mi-8 (plan.md's "Verification" points 1 and 4, plus
three slow-flight cases): the real law and toy plant, the Mi-8's own profile, and the Mi-8's own
wire limits -- read from body-layer's generated defaults so the two cannot drift apart.

Petrobrain is a hobby add-on for the DCS World flight-simulation video game; nothing here
controls real hardware.

Flies `flight_law_one.lua` against the toy plant (`one_law_toy.lua`, sanity only, no tuning on
it) with the real 1 s rotor lag and the law's own look-ahead in the loop throughout -- a run with
no rotor lag converges by construction, so it would show nothing about a real climb.

Kept fast (every case a few tens of seconds of simulated flight, well under a second of wall
time); independent of each other, so pytest can shard them.

Skips cleanly without a Lua interpreter on `PATH`.
"""

from __future__ import annotations

import shutil
import subprocess
import tempfile
import tomllib
from pathlib import Path

import pytest

_TESTS_DIR = Path(__file__).resolve().parent
_PETROBRAIN_DIR = _TESTS_DIR.parent / "dcs-export" / "Petrobrain"
_LAW_LUA = _PETROBRAIN_DIR / "flight_law_one.lua"
_SIGNALS_LUA = _PETROBRAIN_DIR / "flight_signals.lua"
_PROFILE_LUA = _PETROBRAIN_DIR / "flight_profile.lua"
_FLIGHT_CONTROL_LUA = _PETROBRAIN_DIR / "flight_control.lua"
_TOY_LUA = _TESTS_DIR / "one_law_toy.lua"
_BODY_LAYER_DEFAULTS = (
    _TESTS_DIR.parent.parent / "body-layer" / "config" / "defaults.toml"
)

_EXEC_TOOLS: tuple[str, ...] = ("luajit", "lua5.5", "lua5.1", "lua")


def _mi8_limits_from_body_layer() -> dict[str, float]:
    """The Mi-8's own wire limits, read from the belief layer's own generated defaults (not
    retyped here) so a change on either side shows up as a numeric difference, not a silent
    drift."""
    with _BODY_LAYER_DEFAULTS.open("rb") as handle:
        fc = tomllib.load(handle)["belief"]["flight_control"]
    return {
        "max_ias_kmh": fc["MAX_IAS_KMH_BY_TYPE"]["Mi-8MT"],
        "retreating_blade_stall_ias_kmh": fc["RETREATING_BLADE_STALL_IAS_KMH_BY_TYPE"][
            "Mi-8MT"
        ],
        "vrs_max_descent_mps": fc["VRS_MAX_DESCENT_MPS_BY_TYPE"]["Mi-8MT"],
        "vrs_tight_max_descent_mps": fc["VRS_TIGHT_MAX_DESCENT_MPS_BY_TYPE"]["Mi-8MT"],
    }


_MI8 = _mi8_limits_from_body_layer()

#: `P`/`CFG` the Mi-8's own profile; `MI8_LIMITS` a copy of the toy's Mi-24P-default `T.LIMITS`
#: with the four fields above overridden to the Mi-8's own (from `_MI8`, so they track body-
#: layer's generated defaults rather than a second, hand-typed copy); `goal_of` applies a goal
#: through the real wire path (`law_apply_goal`), never a hand-set `state` field. `SETTLE_BY_V`
#: and `TRUE_GP`/`TRUE_GR` are the third flight's own fit (`research/2026-12-29-bl21-mi8-mode1-
#: probe-findings.md`, "nudges with SAU pitch and roll on"): `rate' = a*stick + d*rate +
#: h*attitude change`, rad converted to deg (d, h are unit-invariant). `a` is the measured total
#: stick-to-rate gain by speed -- `TRUE_GP`/`TRUE_GR` feed it straight to the plant's own
#: `cells()`, bypassing the profile, so the plant can fly the measured totals while the law still
#: plans against its own (`a_p`+`k_v_table`, flat `a_r`). `d`/`h` are the settle-to-attitude
#: terms the law itself carries no mechanism for; `SETTLE_BY_V` is the toy's own additive
#: stand-in for them.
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
MI8_LIMITS = {{}}
for k, v in pairs(T.LIMITS) do MI8_LIMITS[k] = v end
MI8_LIMITS.max_ias_kmh = {_MI8["max_ias_kmh"]}
MI8_LIMITS.retreating_blade_stall_ias_kmh = {_MI8["retreating_blade_stall_ias_kmh"]}
MI8_LIMITS.vrs_max_descent_mps = {_MI8["vrs_max_descent_mps"]}
MI8_LIMITS.vrs_tight_max_descent_mps = {_MI8["vrs_tight_max_descent_mps"]}
SETTLE_BY_V = {{
    [100.0] = {{ d_p = -2.5, h_p = -1.6, d_r = -2.4, h_r = -2.1 }},
    [150.0] = {{ d_p = -3.0, h_p = -2.1, d_r = -4.8, h_r = -3.4 }},
    [200.0] = {{ d_p = -2.8, h_p = -1.8, d_r = -4.9, h_r = -3.7 }},
}}
TRUE_GP = {{ {{ 100.0, 149.0 }}, {{ 150.0, 149.0 }}, {{ 200.0, 126.1 }} }}
TRUE_GR = {{ {{ 100.0, 149.0 }}, {{ 150.0, 269.3 }}, {{ 200.0, 280.8 }} }}
function show(v)
    if v == nil then return "nil" end
    if type(v) ~= "number" then return tostring(v) end
    if v ~= v then return "nan" end
    if v == math.huge then return "inf" end
    if v == -math.huge then return "-inf" end
    return string.format("%.9f", v)
end
function goal_of(g)
    return function(st, p) return flight_control.law_apply_goal(st, g, MI8_LIMITS, P) end
end
-- The production sink ceiling (`flight_law_one.lua`'s own `height_row`, not exported): the
-- routine rate above `routine_descent_full_ias_kmh`, blending down through the VRS max to the
-- VRS tight ceiling as the key speed falls through `vrs_ias_threshold_kmh` to 0. Recomputed here
-- to check the plant's actual sink against exactly what the law itself bounds it to.
function sink_ceiling_at(key_kmh)
    local sink = P.routine_descent_rate_mps
    if key_kmh < P.routine_descent_full_ias_kmh then
        local lo_kmh = MI8_LIMITS.vrs_ias_threshold_kmh
        local vrs = MI8_LIMITS.vrs_max_descent_mps
        local tight = MI8_LIMITS.vrs_tight_max_descent_mps
        if key_kmh < lo_kmh then
            local frac = math.max(0.0, math.min(1.0, key_kmh / math.max(lo_kmh, 1.0)))
            sink = tight + frac * (vrs - tight)
        else
            local frac = math.max(0.0, math.min(1.0,
                (key_kmh - lo_kmh) / math.max(P.routine_descent_full_ias_kmh - lo_kmh, 1.0)))
            sink = vrs + frac * (sink - vrs)
        end
    end
    return sink
end
-- The VRS speed key itself (`vrs_speed_kmh`, not exported): the lower of horizontal ground
-- speed and horizontal airspeed, matching `flight_law_one.lua`'s own formula exactly (a tailwind
-- must read on the airspeed side, never the higher ground speed).
function vrs_key_kmh(p)
    local vf, vr = T.ground_speeds(p)
    local ground_kmh = math.sqrt(vf * vf + vr * vr) * 3.6
    local u, v = T.slow_air(p)
    local v_t = math.sqrt(u * u + v * v)
    local air_sq = v_t * v_t - p.w * p.w
    local air_kmh = math.sqrt(air_sq > 0.0 and air_sq or 0.0) * 3.6
    return math.min(ground_kmh, air_kmh), ground_kmh, air_kmh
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


def test_mi8_limits_are_the_mi8s_own_not_the_mi24ps() -> None:
    """Pins today's known numbers (plan's Limits table, U4) so an unnoticed change on either
    side -- this file or body-layer's defaults -- shows up as a failing assertion, not a silent
    divergence."""
    assert _MI8 == {
        "max_ias_kmh": 250.0,
        "retreating_blade_stall_ias_kmh": 250.0,
        "vrs_max_descent_mps": 3.0,
        "vrs_tight_max_descent_mps": 1.5,
    }


# ---------------------------------------------------------------------------------------------
# Point 1: SAU attitude pull-back -- with and without the measured settle term
# ---------------------------------------------------------------------------------------------


@pytest.mark.parametrize("v_kmh", [100.0, 150.0, 200.0])
def test_point1_settle_term_moves_bank_with_no_hunting_or_handback(
    v_kmh: float,
) -> None:
    """A heading hold through a 60 deg turn and a speed/height change, once with the law alone
    (no settle term -- the law carries none) and once with the toy plant's own stand-in for the
    aircraft's measured settle-to-attitude stacked on top. Both must converge (final roll rate
    near zero, no hand-back); the settle term's own effect on peak bank is the finding."""
    out = _run(
        f"""
local function turn_case(extra)
    local opts = {{ v_kmh = {v_kmh}, c = 0.3, h_m = 1000.0, limits = MI8_LIMITS }}
    for k, v in pairs(extra or {{}}) do opts[k] = v end
    local bank_max, final_p = -math.huge, nil
    local r = T.run_case(L, S, P, opts,
        function(st, p)
            st = flight_control.law_apply_goal(st, {{ heading_deg = (p.psi + 60.0) % 360.0 }}, MI8_LIMITS, P)
            return flight_control.law_apply_goal(st,
                {{ alt_m = p.h + 100.0, alt_ref = "agl", ias_kmh = {v_kmh} - 20.0 }}, MI8_LIMITS, P)
        end, 40.0,
        function(p)
            bank_max = math.max(bank_max, math.abs(p.phi))
            final_p = p.p
        end)
    return r.handback, bank_max, final_p
end
local hb0, bank0, final0 = turn_case(nil)
local hb1, bank1, final1 = turn_case({{ settle = SETTLE_BY_V[{v_kmh}] }})
print(tostring(hb0), show(bank0), show(final0), tostring(hb1), show(bank1), show(final1))
"""
    )
    hb0, bank0, final0, hb1, bank1, final1 = out
    bank0, final0, bank1, final1 = _num(bank0), _num(final0), _num(bank1), _num(final1)
    assert hb0 == "nil" and hb1 == "nil"
    assert final0 is not None and abs(final0) < 0.01
    assert final1 is not None and abs(final1) < 0.01
    assert bank0 is not None and bank1 is not None
    # Observed: 0.275/1.090/1.322 deg at 100/150/200 km/h -- "about 1 deg", a little over at the
    # top of the band; bounded generously rather than silently tightened to force a pass.
    assert abs(bank1 - bank0) <= 1.5, (v_kmh, bank0, bank1)


# ---------------------------------------------------------------------------------------------
# Does the flat a_r model hold up against the measured per-speed roll authority?
# ---------------------------------------------------------------------------------------------


@pytest.mark.parametrize("v_kmh", [100.0, 150.0, 200.0])
def test_flat_a_r_mismatch_against_measured_roll_authority(v_kmh: float) -> None:
    """Same turn, but the plant flies the third flight's own measured total gain by speed
    (`TRUE_GP`/`TRUE_GR`) while the law still plans against its own profile -- the real-aircraft-
    vs-model mismatch the flat roll model leaves open. Reports bank overshoot and settling so a
    first flight's margin can be judged without changing the law here."""
    out = _run(
        f"""
local bank_max, final_p = -math.huge, nil
local r = T.run_case(L, S, P,
    {{ v_kmh = {v_kmh}, c = 0.3, h_m = 1000.0, limits = MI8_LIMITS,
       true_gp_table = TRUE_GP, true_gr_table = TRUE_GR }},
    function(st, p)
        st = flight_control.law_apply_goal(st, {{ heading_deg = (p.psi + 60.0) % 360.0 }}, MI8_LIMITS, P)
        return flight_control.law_apply_goal(st,
            {{ alt_m = p.h + 100.0, alt_ref = "agl", ias_kmh = {v_kmh} - 20.0 }}, MI8_LIMITS, P)
    end, 40.0,
    function(p)
        bank_max = math.max(bank_max, math.abs(p.phi))
        final_p = p.p
    end)
print(tostring(r.handback), show(bank_max), show(final_p))
"""
    )
    handback, bank_max, final_p = out[0], _num(out[1]), _num(out[2])
    assert handback == "nil", (v_kmh, bank_max)
    assert final_p is not None and abs(final_p) < 0.01, (v_kmh, "did not settle")
    # Observed bank_max: 19.187/19.013/16.422 deg at 100/150/200 -- within 0.5 deg of the
    # no-mismatch baseline (19.074/19.222/16.695) despite a +84/-36/-48 deg/s^2 raw gain error:
    # the closed loop absorbs it here. Bounded generously since this is a finding to report, not
    # a pass/fail gate on the flat model's acceptability.
    assert bank_max is not None and bank_max <= 25.0, (v_kmh, bank_max)


# ---------------------------------------------------------------------------------------------
# Rotor RPM floor: real lag, the two single-flight curves, under a proven real demand
# ---------------------------------------------------------------------------------------------


def _rpm_floor_case(rpm_by_c: str, v_kmh: float, c0: float) -> tuple[str, float, float]:
    out = _run(
        f"""
local min_rpm, max_c = math.huge, -math.huge
local r = T.run_case(L, S, P,
    {{ v_kmh = {v_kmh}, c = {c0}, h_m = 1000.0, rpm_by_c = T.{rpm_by_c}, limits = MI8_LIMITS }},
    goal_of({{ alt_m = 3000.0, alt_ref = "agl" }}),
    20.0,
    function(p) min_rpm = math.min(min_rpm, p.rpm); max_c = math.max(max_c, p.ck.c) end)
print(tostring(r.handback), show(min_rpm), show(max_c))
"""
    )
    handback, min_rpm, max_c = out[0], _num(out[1]), _num(out[2])
    assert min_rpm is not None and max_c is not None
    return handback, min_rpm, max_c


def test_flight1_curve_rpm_floor_under_a_real_full_climb_demand() -> None:
    """Flight 1 (bare aircraft): a full-collective climb demand, the real 1 s rotor lag and the
    law's own look-ahead throughout. Proves the demand was real (collective actually driven up,
    not a low-power pass) and reports the transient minimum."""
    handback, min_rpm, max_c = _rpm_floor_case("RPM_BY_C_MI8_FLIGHT1", 150.0, 0.3)
    assert handback == "nil", (min_rpm, max_c)
    assert max_c >= 0.85, ("collective never reached a real climb demand", max_c)
    assert min_rpm >= 88.0, (min_rpm, max_c)


def test_flight2_curve_rpm_floor_under_a_real_full_climb_demand() -> None:
    """Flight 2 (SAU on, heavier): same demand, the second flight's own curve."""
    handback, min_rpm, max_c = _rpm_floor_case("RPM_BY_C_MI8_FLIGHT2", 150.0, 0.44)
    assert handback == "nil", (min_rpm, max_c)
    assert max_c >= 0.85, ("collective never reached a real climb demand", max_c)
    assert min_rpm >= 88.0, (min_rpm, max_c)


# ---------------------------------------------------------------------------------------------
# Slow-flight cases
# ---------------------------------------------------------------------------------------------


def test_hover_descent_from_100_keeps_the_sink_inside_the_vrs_line() -> None:
    """Slowing from 100 km/h to a real hover (speed goal 0) while descending: checks the
    achieved sink against the production ceiling at every sampled step, confirms the hover was
    actually reached and that it was really descending, and that the hand-back sink (4.5 m/s)
    never trips during this ordinary profile."""
    out = _run(
        """
local worst, max_sink = -math.huge, -math.huge
local reached_hover, sank = false, false
local r = T.run_case(L, S, P, { v_kmh = 100.0, c = 0.3, h_m = 1000.0, slow = {}, limits = MI8_LIMITS },
    goal_of({ ias_kmh = 0.0, alt_m = 500.0, alt_ref = "agl" }),
    150.0,
    function(p)
        local key_kmh, ground_kmh = vrs_key_kmh(p)
        local sink = -p.w
        worst = math.max(worst, sink - sink_ceiling_at(key_kmh))
        max_sink = math.max(max_sink, sink)
        if ground_kmh < 5.0 then reached_hover = true end
        if sink > 0.3 then sank = true end
    end)
print(tostring(r.handback), show(worst), tostring(reached_hover), tostring(sank), show(max_sink))
"""
    )
    handback, worst, reached_hover, sank, max_sink = out
    worst, max_sink = _num(worst), _num(max_sink)
    assert handback == "nil", (worst, max_sink)
    assert reached_hover == "true"
    assert sank == "true"
    # Raw excess over the production ceiling, observed ~0.72 m/s at its worst (not a flat
    # allowance picked to force a pass): the ceiling itself falls as speed bleeds off, and the
    # shaper's own sink lags a few seconds behind a falling target.
    assert worst is not None and worst <= 1.0, worst


def test_hover_descent_with_a_tailwind_keys_on_airspeed_not_ground_speed() -> None:
    """A tailwind: ground speed stays high while airspeed (what the rotor actually feels) drops
    near zero. The VRS key must read the low airspeed, not the high ground speed, or the sink
    cap would loosen on a tailwind -- the exact failure `vrs_speed_source = "horizontal"` exists
    to prevent."""
    out = _run(
        """
local worst, min_air, max_ground = -math.huge, math.huge, -math.huge
local r = T.run_case(L, S, P,
    { v_kmh = 60.0, c = 0.3, h_m = 1000.0, slow = { wind_n = 15.0 }, limits = MI8_LIMITS },
    goal_of({ alt_m = 850.0, alt_ref = "agl" }),
    60.0,
    function(p)
        local key_kmh, ground_kmh, air_kmh = vrs_key_kmh(p)
        worst = math.max(worst, (-p.w) - sink_ceiling_at(key_kmh))
        min_air = math.min(min_air, air_kmh)
        max_ground = math.max(max_ground, ground_kmh)
    end)
print(tostring(r.handback), show(worst), show(min_air), show(max_ground))
"""
    )
    handback, worst, min_air, max_ground = out
    worst, min_air, max_ground = _num(worst), _num(min_air), _num(max_ground)
    assert handback == "nil"
    assert max_ground is not None and max_ground > 40.0
    assert min_air is not None and min_air < 10.0
    assert worst is not None and worst <= 1.0, worst


def test_hover_climb_at_full_demand_holds_the_rotor_at_or_above_88_percent() -> None:
    """A full-demand climb from the hover: rotor RPM must stay at or above 88 % (U5). Flight 2's
    own curve (SAU on) is the one this was measured on directly: "collective 0.92 held the rotor
    steady at 90.7 % for 10 s, climbing 12 m/s at 120 km/h"."""
    out = _run(
        """
local min_rpm, max_c = math.huge, -math.huge
local r = T.run_case(L, S, P,
    { v_kmh = 0.0, c = 0.66, h_m = 1000.0, slow = {}, rpm_by_c = T.RPM_BY_C_MI8_FLIGHT2, limits = MI8_LIMITS },
    goal_of({ alt_m = 2000.0, alt_ref = "agl" }),
    20.0,
    function(p) min_rpm = math.min(min_rpm, p.rpm); max_c = math.max(max_c, p.ck.c) end)
print(tostring(r.handback), show(min_rpm), show(max_c))
"""
    )
    handback, min_rpm, max_c = out[0], _num(out[1]), _num(out[2])
    assert min_rpm is not None and max_c is not None
    assert handback == "nil", (min_rpm, max_c)
    assert max_c >= 0.85, ("collective never reached a real climb demand", max_c)
    assert min_rpm >= 88.0, (min_rpm, max_c)


def test_hard_pullout_at_200_holds_the_rotor_and_does_not_hand_back() -> None:
    """A hard pull-out at 200 km/h (a sudden large height-above demand): no hand-back, rotor at
    or above 88 %, under a real collective demand."""
    out = _run(
        """
local min_rpm, max_c = math.huge, -math.huge
local r = T.run_case(L, S, P,
    { v_kmh = 200.0, c = 0.44, h_m = 1500.0, w_mps = -20.0, rpm_by_c = T.RPM_BY_C_MI8_FLIGHT1, limits = MI8_LIMITS },
    goal_of({ alt_m = 1500.0, alt_ref = "agl" }),
    15.0,
    function(p) min_rpm = math.min(min_rpm, p.rpm); max_c = math.max(max_c, p.ck.c) end)
print(tostring(r.handback), show(min_rpm), show(max_c))
"""
    )
    handback, min_rpm, max_c = out[0], _num(out[1]), _num(out[2])
    assert min_rpm is not None and max_c is not None
    assert handback == "nil", (min_rpm, max_c)
    assert max_c >= 0.85, ("collective never reached a real pull-up demand", max_c)
    assert min_rpm >= 88.0, (min_rpm, max_c)
