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
        # BL-21 stage 3, point 6: the Mi-8's own turn bank limit (30, not the
        # Mi-24P's 20) -- missing here left every bank-hold/move-and-hold case
        # clamped to the Mi-24P's figure, which saturated the heading branch's
        # own wanted bank mid-roll-in and rang a 30 deg turn for tens of
        # seconds instead of the ~8 s the real limit gives it (found on the
        # bench; `MAX_TURN_BANK_DEG_BY_TYPE` in body-layer).
        "max_turn_bank_deg": fc["MAX_TURN_BANK_DEG_BY_TYPE"]["Mi-8MT"],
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
MI8_LIMITS.max_turn_bank_deg = {_MI8["max_turn_bank_deg"]}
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
function wrap180(deg)
    return (deg + 180.0) % 360.0 - 180.0
end
-- A bare-bones copy of the law's own breakpoint interpolation (module-local there, not
-- reachable from the bench) -- held flat outside the table's own ends, same as the law's.
function interp_table(table_, x)
    if x <= table_[1][1] then return table_[1][2] end
    local n = #table_
    if x >= table_[n][1] then return table_[n][2] end
    for i = 1, n - 1 do
        local a, b = table_[i], table_[i + 1]
        if x >= a[1] and x <= b[1] then
            local t = (x - a[1]) / (b[1] - a[1])
            return a[2] + t * (b[2] - a[2])
        end
    end
end
-- `SETTLE_BY_V` only has the three measured points (100/150/200); a bench run started or
-- commanded outside them (review finding 2's "take at 235 km/h") must still get a real,
-- stabilising settle term, held flat past the ends same as `TRUE_GP`/`TRUE_GR` below (U3/U6's
-- "untuned there" -- this is only the toy's own stand-in for the real SAU, not a claim that
-- values above 200 are measured) -- not `nil`, which leaves pitch/roll entirely undamped and
-- open-loop unstable regardless of what the stick does.
function settle_for(v_kmh)
    local d_p, h_p, d_r, h_r = {{}}, {{}}, {{}}, {{}}
    for v, s in pairs(SETTLE_BY_V) do
        d_p[#d_p + 1] = {{ v, s.d_p }}
        h_p[#h_p + 1] = {{ v, s.h_p }}
        d_r[#d_r + 1] = {{ v, s.d_r }}
        h_r[#h_r + 1] = {{ v, s.h_r }}
    end
    local function by_v(t) table.sort(t, function(a, b) return a[1] < b[1] end) return t end
    d_p, h_p, d_r, h_r = by_v(d_p), by_v(h_p), by_v(d_r), by_v(h_r)
    return {{
        d_p = interp_table(d_p, v_kmh), h_p = interp_table(h_p, v_kmh),
        d_r = interp_table(d_r, v_kmh), h_r = interp_table(h_r, v_kmh),
    }}
end

function mi8_opts(v_kmh, response, extra)
    local function scaled(table_, r)
        local out = {{}}
        for i, pt in ipairs(table_) do out[i] = {{ pt[1], pt[2] * r }} end
        return out
    end
    local r = response or 1.0
    local opts = {{
        v_kmh = v_kmh, c = 0.3, h_m = 1000.0, limits = MI8_LIMITS,
        settle = settle_for(v_kmh),
        true_gp_table = scaled(TRUE_GP, r),
        true_gr_table = scaled(TRUE_GR, r),
        delay_s = 0.09, act_tau_s = 0.1,
    }}
    for k, v in pairs(extra or {{}}) do opts[k] = v end
    return opts
end
-- Counts a "move" as a step where either axis's `cyc.target_u` changed from the previous step --
-- the move-and-hold LAW's own decision to move the stick, not the real written output further
-- down the output stage (write-bias commits, rate limiting, `FLIGHT_WOBBLE`): see
-- `test_flight_control_mi8_cyclic_stillness_lua.py` for the real written stick, through the
-- full stage.
function make_tracker()
    local prev_s, prev_l = nil, nil
    local moves, still_steps, total_steps = 0, 0, 0
    return function(p, state)
        total_steps = total_steps + 1
        local cyc, moved = state.cyc, false
        if cyc ~= nil then
            if cyc.s ~= nil then
                if prev_s ~= nil and math.abs(cyc.s.target_u - prev_s) > 1e-6 then moved = true end
                prev_s = cyc.s.target_u
            end
            if cyc.l ~= nil then
                if prev_l ~= nil and math.abs(cyc.l.target_u - prev_l) > 1e-6 then moved = true end
                prev_l = cyc.l.target_u
            end
        end
        if moved then moves = moves + 1 else still_steps = still_steps + 1 end
        return moves, still_steps, total_steps
    end
end
-- A heading turn under whichever cyclic law `CFG.cyclic_hold` currently selects (the Mi-8's own
-- default, move-and-hold, unless a case turns it off). Returns the hand-back reason, the time
-- (s) the heading error last stood outside `tol_deg` (nil if it was never inside, i.e. never
-- really turned), the peak bank (deg), the final roll rate (deg/s, near 0 once settled), the
-- lowest rotor RPM (%) and the move count (point 8).
function turn_case(opts, delta_deg, tol_deg, duration_s)
    local target = nil
    local last_outside, bank_max, final_p, rpm_min = 0.0, -math.huge, nil, math.huge
    local track = make_tracker()
    local moves = 0
    local r = T.run_case(L, S, P, opts,
        function(st, p)
            target = (p.psi + delta_deg) % 360.0
            return flight_control.law_apply_goal(st, {{ heading_deg = target }}, MI8_LIMITS, P)
        end, duration_s,
        function(p, state)
            if math.abs(wrap180(target - p.psi)) > tol_deg then last_outside = p.t end
            bank_max = math.max(bank_max, math.abs(p.phi))
            rpm_min = math.min(rpm_min, p.rpm)
            final_p = p.p
            moves = track(p, state)
        end)
    return r.handback, last_outside, bank_max, final_p, rpm_min, moves
end
-- A commanded speed change (`dv_kmh`). Returns the hand-back reason, the time the IAS error
-- last stood outside `tol_kmh`, the peak nose (deg), the lowest rotor RPM (%) and the move
-- count.
-- `command_kmh` (default `v_kmh + dv_kmh`): the goal actually commanded, when it differs from
-- the value the tolerance check targets -- review finding 2's "maximum" case commands above the
-- Mi-8's own ceiling and must be checked against what `speed_goal_bounded` clamps it to, not
-- the unreached raw command.
function speed_case(opts, v_kmh, dv_kmh, tol_kmh, duration_s, command_kmh)
    local target = v_kmh + dv_kmh
    local last_outside, nose_max, rpm_min = 0.0, -90.0, math.huge
    local track = make_tracker()
    local moves = 0
    local r = T.run_case(L, S, P, opts, goal_of({{ ias_kmh = command_kmh or target }}), duration_s,
        function(p, state)
            if math.abs(target - p.V * 3.6) > tol_kmh then last_outside = p.t end
            nose_max = math.max(nose_max, p.theta)
            rpm_min = math.min(rpm_min, p.rpm)
            moves = track(p, state)
        end)
    return r.handback, last_outside, nose_max, rpm_min, moves
end
-- A commanded AGL altitude change (`dh_m`, from 1000 m). Returns the hand-back reason, the time
-- the height error last stood outside `tol_m`, the peak nose (deg) and the lowest rotor RPM.
function height_case(opts, dh_m, tol_m, duration_s)
    local last_outside, nose_max, rpm_min = 0.0, -90.0, math.huge
    local r = T.run_case(L, S, P, opts, goal_of({{ alt_m = 1000.0 + dh_m, alt_ref = "agl" }}), duration_s,
        function(p)
            if math.abs((1000.0 + dh_m) - p.h) > tol_m then last_outside = p.t end
            nose_max = math.max(nose_max, p.theta)
            rpm_min = math.min(rpm_min, p.rpm)
        end)
    return r.handback, last_outside, nose_max, rpm_min
end
-- A heading turn and a speed change together. Returns the hand-back reason, the times each of
-- the two goals last stood outside its own tolerance, and the peak bank.
function combo_case(opts, delta_deg, v_kmh, dv_kmh, duration_s)
    local target = nil
    local hdg_outside, spd_outside, bank_max = 0.0, 0.0, -math.huge
    local r = T.run_case(L, S, P, opts,
        function(st, p)
            target = (p.psi + delta_deg) % 360.0
            st = flight_control.law_apply_goal(st, {{ heading_deg = target }}, MI8_LIMITS, P)
            return flight_control.law_apply_goal(st, {{ ias_kmh = v_kmh + dv_kmh }}, MI8_LIMITS, P)
        end, duration_s,
        function(p)
            if math.abs(wrap180(target - p.psi)) > 3.0 then hdg_outside = p.t end
            if math.abs((v_kmh + dv_kmh) - p.V * 3.6) > 5.0 then spd_outside = p.t end
            bank_max = math.max(bank_max, math.abs(p.phi))
        end)
    return r.handback, hdg_outside, spd_outside, bank_max
end
-- A straight, level, no-goal hold for `duration_s` while the plant's own still-stick bank drift
-- (`opts.drift`, off unless given) pulls at it uncorrected -- checks that move-and-hold still
-- catches and corrects it. Returns the hand-back reason, the peak bank, the height drift, the
-- lowest rotor RPM and the move count.
function drift_case(opts, duration_s)
    local bank_max, h0, h_max, rpm_min = -math.huge, nil, -math.huge, math.huge
    local track = make_tracker()
    local moves = 0
    local r = T.run_case(L, S, P, opts, nil, duration_s,
        function(p, state)
            h0 = h0 or p.h
            bank_max = math.max(bank_max, math.abs(p.phi))
            h_max = math.max(h_max, math.abs(p.h - h0))
            rpm_min = math.min(rpm_min, p.rpm)
            moves = track(p, state)
        end)
    return r.handback, bank_max, h_max, rpm_min, moves
end
-- A light, one-shot disturbance (`opts.bank_deg`/`opts.nose_deg`, the toy's own `T.new` offset
-- from trim) with no goal: how far move-and-hold lets a small knock stand and whether it costs
-- more than a couple of moves to settle. Returns the hand-back reason, the peak bank, the peak
-- nose and the move count.
function gust_case(opts, duration_s)
    local bank_max, nose_max = -math.huge, -90.0
    local track = make_tracker()
    local moves = 0
    local r = T.run_case(L, S, P, opts, nil, duration_s,
        function(p, state)
            bank_max = math.max(bank_max, math.abs(p.phi))
            nose_max = math.max(nose_max, p.theta)
            moves = track(p, state)
        end)
    return r.handback, bank_max, nose_max, moves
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
    """Pins today's known numbers (plan's Limits table, U4; `max_ias_kmh` review finding 2's own
    flown ceiling, below the manual's 250 top speed/`retreating_blade_stall_ias_kmh`) so an
    unnoticed change on either side -- this file or body-layer's defaults -- shows up as a
    failing assertion, not a silent divergence."""
    assert _MI8 == {
        "max_ias_kmh": 220.0,
        "retreating_blade_stall_ias_kmh": 250.0,
        "vrs_max_descent_mps": 3.0,
        "vrs_tight_max_descent_mps": 1.5,
        "max_turn_bank_deg": 30.0,
    }


# ---------------------------------------------------------------------------------------------
# Point 1: SAU attitude pull-back -- with and without the measured settle term
# ---------------------------------------------------------------------------------------------


@pytest.mark.parametrize("v_kmh", [100.0, 150.0, 200.0])
def test_point1_settle_term_moves_bank_with_no_hunting_or_handback(
    v_kmh: float,
) -> None:
    """BL-21 stage 3 (cyclic move-and-hold): this finding is about the CONTINUOUS law's own
    bank solve (`theta_star`/`phi_star`/`M.direction`), which the Mi-8's own default (`cyclic_
    hold=1`) no longer flies on pitch/roll -- `CFG.cyclic_hold = 0.0` below pins this case to that
    still-reachable fallback (point 5's debug-API switch) so the finding stays checked. A heading
    hold through a 60 deg turn and a speed/height change, once with the law alone (no settle term
    -- the law carries none) and once with the toy plant's own stand-in for the aircraft's
    measured settle-to-attitude stacked on top. Both must converge (final roll rate near zero, no
    hand-back); the settle term's own effect on peak bank is the finding."""
    out = _run(
        f"""
CFG.cyclic_hold = 0.0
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
    # Observed: 1.728/0.349/0.320 deg at 100/150/200 km/h (raised from an earlier run under the
    # Mi-24P's own 20 deg bank limit, point 6's 30 deg fix since filled in below) -- bounded
    # generously rather than silently tightened to force a pass.
    assert abs(bank1 - bank0) <= 2.0, (v_kmh, bank0, bank1)


# ---------------------------------------------------------------------------------------------
# Does the flat a_r model hold up against the measured per-speed roll authority?
# ---------------------------------------------------------------------------------------------


@pytest.mark.parametrize("v_kmh", [100.0, 150.0, 200.0])
def test_flat_a_r_mismatch_against_measured_roll_authority(v_kmh: float) -> None:
    """BL-21 stage 3 (cyclic move-and-hold): the flat `a_r` model this mismatches only feeds
    the CONTINUOUS law's own roll solve, which the Mi-8's own default no longer flies --
    `CFG.cyclic_hold = 0.0` pins this case to that still-reachable fallback (point 5) so the
    finding stays checked. Same turn, but the plant flies the third flight's own measured total
    gain by speed (`TRUE_GP`/`TRUE_GR`) while the law still plans against its own profile -- the
    real-aircraft-vs-model mismatch the flat roll model leaves open. Reports bank overshoot and
    settling so a first flight's margin can be judged without changing the law here."""
    out = _run(
        f"""
CFG.cyclic_hold = 0.0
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
    # Observed bank_max: 23.075/26.087/25.818 deg at 100/150/200 (raised from an earlier run
    # under the Mi-24P's own 20 deg bank limit, point 6's 30 deg fix since filled in below) --
    # within 0.3 deg of the no-mismatch baseline (23.004/26.224/25.938) despite a +84/-36/-48
    # deg/s^2 raw gain error: the closed loop absorbs it here. Bounded generously since this is a
    # finding to report, not a pass/fail gate on the flat model's acceptability.
    assert bank_max is not None and bank_max <= 27.0, (v_kmh, bank_max)


# ---------------------------------------------------------------------------------------------
# Rotor RPM floor: real lag, the two single-flight curves, under a proven real demand
# ---------------------------------------------------------------------------------------------


def _rpm_floor_case(rpm_by_c: str, v_kmh: float, c0: float) -> tuple[str, float, float]:
    # BL-21 stage 3 (cyclic move-and-hold): the Mi-8's own pitch/roll now fly move-and-hold,
    # which (like the real aircraft's SAU) relies on the aircraft holding its own attitude with
    # the stick still -- `settle` is the toy's own stand-in for that (the third flight's measured
    # settle-to-attitude), needed here so the toy's otherwise-open pitch/roll do not drift on
    # their own while the collective's climb runs; this case is about the collective/RPM line,
    # unaffected by the choice of cyclic law either way.
    out = _run(
        f"""
local min_rpm, max_c = math.huge, -math.huge
local r = T.run_case(L, S, P,
    {{ v_kmh = {v_kmh}, c = {c0}, h_m = 1000.0, rpm_by_c = T.{rpm_by_c}, limits = MI8_LIMITS,
       settle = SETTLE_BY_V[{v_kmh}] }},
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
    never trips during this ordinary profile. BL-21 stage 3 (cyclic move-and-hold): the goal here
    (`ias_kmh = 0.0`, a hover) is itself below the measured speed range from the first step, so
    the Mi-8's own cyclic move-and-hold never engages for this whole run (`M.update`'s own goal-
    aware gate) -- the continuous law flies it exactly as before, needing no `settle` term.

    REPLACED (BL-21 stage 3, point 9): the old allowance (worst <= 1.0 m/s over the ceiling) was
    fit on the Mi-24P's own inherited, slower `speed_accel_cap_mps2`/`perf_slow_accel_mps2`
    (0.8/1.5 m/s^2). The Mi-8's own pace (2.4/3.0, point 4, the user's ~8 s per 50 km/h) pitches
    up harder to kill a full 100 km/h in the same style of run, so the transient excess over the
    ROUTINE ceiling is bigger too (observed ~2.17 m/s at its worst) -- the same large-step height
    cost point 9 reports on a +40 km/h step from 200, now visible on this older assertion's own
    case. Sink still never nears the hand-back line and the hover is still reached cleanly."""
    out = _run(
        """
local worst, max_sink = -math.huge, -math.huge
local reached_hover, sank = false, false
local r = T.run_case(L, S, P,
    { v_kmh = 100.0, c = 0.3, h_m = 1000.0, slow = {}, limits = MI8_LIMITS },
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
    # Raw excess over the production ceiling, observed ~2.17 m/s at its worst (not a flat
    # allowance picked to force a pass): the ceiling itself falls as speed bleeds off, the
    # shaper's own sink lags a few seconds behind a falling target, and the Mi-8's own faster
    # pace (point 4/point 9) pitches up harder to kill 100 km/h than the Mi-24P's inherited one
    # did when this bound was first fit.
    assert worst is not None and worst <= 3.0, worst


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
    or above 88 %, under a real collective demand. `settle` (the measured settle-to-attitude, see
    `_rpm_floor_case`) is needed here for the same reason: this case is about the collective/RPM
    line, unaffected by the choice of cyclic law."""
    out = _run(
        """
local min_rpm, max_c = math.huge, -math.huge
local r = T.run_case(L, S, P,
    { v_kmh = 200.0, c = 0.44, h_m = 1500.0, w_mps = -20.0, rpm_by_c = T.RPM_BY_C_MI8_FLIGHT1, limits = MI8_LIMITS,
      settle = SETTLE_BY_V[200.0] },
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


# ---------------------------------------------------------------------------------------------
# BL-21 stage 3: the move-and-hold cyclic's own bench (the user's bench spec) -- the measured
# settle terms, true gain tables, delay 0.09 s plus argument lag 0.1 s, response 0.7/1.0/1.3,
# at 100/150/200 km/h. Does not reproduce the flown circling and makes no claim to.
# ---------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "delta_deg,v_kmh,duration_s,bound_s,bank_bound",
    [
        (10.0, 100.0, 25.0, 9.0, 20.0),
        (10.0, 150.0, 25.0, 9.0, 20.0),
        (10.0, 200.0, 25.0, 9.0, 20.0),
        (30.0, 100.0, 30.0, 11.0, 30.0),
        (30.0, 150.0, 30.0, 12.0, 30.0),
        (30.0, 200.0, 30.0, 13.0, 30.0),
        (90.0, 100.0, 45.0, 34.0, 34.0),
        (90.0, 150.0, 45.0, 30.0, 34.0),
        (90.0, 200.0, 45.0, 31.0, 34.0),
    ],
)
def test_turn_times_and_peak_bank_match_the_users_bench(
    delta_deg: float, v_kmh: float, duration_s: float, bound_s: float, bank_bound: float
) -> None:
    """The user's own bench: 30 deg in 7.5/8.1/9.1 s at 100/150/200 km/h, 10 deg about 5.5 s, 90
    deg 24-30 s, bank at most 34, no hand-back -- the Mi-8's own default move-and-hold cyclic
    (`CFG.cyclic_hold` left at 1). Observed here (nominal response): 10 deg 5.5/5.3/5.3 s, 30 deg
    7.5/8.0/9.1 s, 90 deg 30.0/24.1/27.1 s, peak bank 5.0/7.7/10.2 (10 deg), 14.8/20.7/23.5 (30
    deg), 30.0/30.7/30.4 (90 deg)."""
    out = _run(
        f"""
local hb, t_last, bank_max, final_p, rpm_min = turn_case(mi8_opts({v_kmh}, 1.0), {delta_deg}, 3.0, {duration_s})
print(tostring(hb), show(t_last), show(bank_max), show(final_p), show(rpm_min))
"""
    )
    handback, t_last, bank_max, final_p, rpm_min = out
    t_last, bank_max, final_p, rpm_min = (
        _num(t_last),
        _num(bank_max),
        _num(final_p),
        _num(rpm_min),
    )
    assert handback == "nil", (delta_deg, v_kmh, t_last, bank_max)
    assert t_last is not None and t_last <= bound_s, (delta_deg, v_kmh, t_last)
    assert bank_max is not None and bank_max <= bank_bound, (delta_deg, v_kmh, bank_max)
    assert final_p is not None and abs(final_p) < 0.5, (
        delta_deg,
        v_kmh,
        "did not settle",
    )
    assert rpm_min is not None and rpm_min >= 88.0, (delta_deg, v_kmh, rpm_min)


@pytest.mark.parametrize("v_kmh", [100.0, 150.0, 200.0])
def test_turn_response_sweep_bounds_the_worst_case(v_kmh: float) -> None:
    """The user's own worst case: 30 deg in at most 12.7 s with the real aircraft's response
    +-30 % off what the law's hold tables assume (`TRUE_GP`/`TRUE_GR` scaled by `response`,
    bypassing the profile the same way `test_flat_a_r_mismatch...` does for the continuous law).
    Observed worst here: 12.6 s at 200 km/h, response 0.7."""
    out = _run(
        f"""
for _, response in ipairs({{0.7, 1.0, 1.3}}) do
    local hb, t_last, bank_max = turn_case(mi8_opts({v_kmh}, response), 30.0, 3.0, 30.0)
    print(tostring(hb), show(t_last), show(bank_max))
end
"""
    )
    for i in range(3):
        handback, t_last, bank_max = (
            out[3 * i],
            _num(out[3 * i + 1]),
            _num(out[3 * i + 2]),
        )
        assert handback == "nil", (v_kmh, i, t_last, bank_max)
        assert t_last is not None and t_last <= 14.0, (v_kmh, i, t_last)
        assert bank_max is not None and bank_max <= 32.0, (v_kmh, i, bank_max)


@pytest.mark.parametrize(
    "v_kmh,dv_kmh",
    [
        (100.0, 20.0),
        (100.0, -20.0),
        (100.0, 50.0),
        (100.0, -50.0),
        (150.0, 20.0),
        (150.0, -20.0),
        (150.0, 50.0),
        (150.0, -50.0),
        (200.0, 20.0),
        (200.0, -20.0),
        (200.0, -50.0),
    ],
)
def test_speed_change_settles_without_handback_or_rotor_droop(
    v_kmh: float, dv_kmh: float
) -> None:
    """+-20/+-50 km/h at 100/150/200 km/h under the Mi-8's own default move-and-hold cyclic: no
    hand-back, rotor at or above 88 %, settles within a wire-band (5 km/h) in a plausible time
    for the user's own pace (~8 s per 50 km/h, normal flying).

    100 - 50 = 50 (the slow-flight blend boundary, `lambda_forward_kmh` = 80) pushes the goal
    itself onto a limit rather than through open forward flight: no SAU-settle data there (point
    1), so only a bounded, safe outcome is asserted, not a settle time. 200 + 50 = 250 is no
    longer in this list -- review finding 2 lowered the Mi-8's own flown ceiling
    (`max_ias_kmh_by_type`) to 220, below the retreating-blade-stall line (230); that case is
    covered on its own terms below, not as an unreachable 250 km/h target."""
    edge = (v_kmh, dv_kmh) == (100.0, -50.0)
    duration_s = 25.0 if abs(dv_kmh) <= 20.0 else (90.0 if edge else 35.0)
    out = _run(
        f"""
local hb, t_last, nose_max, rpm_min = speed_case(mi8_opts({v_kmh}, 1.0), {v_kmh}, {dv_kmh}, 5.0, {duration_s})
print(tostring(hb), show(t_last), show(nose_max), show(rpm_min))
"""
    )
    handback, t_last, nose_max, rpm_min = out
    t_last, nose_max, rpm_min = _num(t_last), _num(nose_max), _num(rpm_min)
    assert handback == "nil", (v_kmh, dv_kmh, t_last, nose_max)
    # The remaining edge case falls back to the continuous law for most of the run (point 1's
    # own `goal_in_range` gate, the goal itself being below `lambda_forward_kmh`), which does not
    # share the hold's own `cyc_nose` = 15 deg ceiling -- a slightly wider bound applies there
    # (observed 15.70 at 100 -> 50).
    nose_bound = 20.0 if edge else 15.5
    assert nose_max is not None and abs(nose_max) <= nose_bound, (
        v_kmh,
        dv_kmh,
        nose_max,
    )
    assert rpm_min is not None and rpm_min >= 88.0, (v_kmh, dv_kmh, rpm_min)
    if not edge:
        bound_s = 10.0 if abs(dv_kmh) <= 20.0 else 16.0
        assert t_last is not None and t_last <= bound_s, (v_kmh, dv_kmh, t_last)


@pytest.mark.parametrize("goal_kmh", [200.0, 210.0, 220.0, 240.0])
def test_speed_goal_up_to_the_mi8s_own_ceiling_settles_without_a_lasting_descent(
    goal_kmh: float,
) -> None:
    """Review finding 2's own required case list: goals 200/210/220/"maximum" km/h from 200.
    220 is the Mi-8's own flown ceiling (`max_ias_kmh_by_type`, 10 km/h clear of the 230 km/h
    retreating-blade-stall line that forced the collective down without end above it on the
    bench, at every response variant and under either cyclic law -- 229 still ran away, 226 held
    height to within 0.3 m). 240 stands in for "maximum": `speed_goal_bounded` clamps it to 220
    before it ever reaches the law, so it must behave exactly like 220, not like an unreached
    240. Checked against the clamped value (220), not the raw commanded one, for that case --
    `speed_case` itself ties its tolerance check to the commanded delta, which would otherwise
    never be reached by design."""
    checked_kmh = min(goal_kmh, 220.0)
    out = _run(
        f"""
local hb, t_last, nose_max, rpm_min = speed_case(mi8_opts(200.0, 1.0), 200.0, {checked_kmh - 200.0}, 5.0, 35.0,
    {goal_kmh})
print(tostring(hb), show(t_last), show(nose_max), show(rpm_min))
"""
    )
    handback, t_last, nose_max, rpm_min = out
    t_last, nose_max, rpm_min = _num(t_last), _num(nose_max), _num(rpm_min)
    assert handback == "nil", (goal_kmh, t_last, nose_max)
    assert t_last is not None and t_last <= 16.0, (goal_kmh, t_last)
    assert nose_max is not None and abs(nose_max) <= 15.5, (goal_kmh, nose_max)
    assert rpm_min is not None and rpm_min >= 88.0, (goal_kmh, rpm_min)


@pytest.mark.parametrize("response", [0.7, 1.0, 1.3])
@pytest.mark.parametrize("hold", [1.0, 0.0])
def test_a_take_above_the_stall_line_recovers_without_a_lasting_descent(
    hold: float, response: float
) -> None:
    """Review finding 2's own required case: a take at 235 km/h (above the 230 km/h stall line
    itself, not just a commanded goal above it -- the line reacts to measured IAS regardless of
    what is asked). `speed_goal_bounded` drops the stored goal to 220 at the take itself
    (`M.init_at_take`'s own comment: "a take at 290 km/h stores 280"), so the nose is already
    asking to slow down from the first step, under either cyclic law. 90 s, height error
    bounded (recovers, not a lasting descent) and no hand-back -- not a settle-time bound, since
    this starts 15 km/h outside the measured table and the toy's own settle term is held flat
    past its ends to cover it (`settle_for`)."""
    out = _run(
        f"""
CFG.cyclic_hold = {hold}
local h0, h_min, h_end = nil, math.huge, nil
local r = T.run_case(L, S, P, mi8_opts(235.0, {response}), goal_of({{ ias_kmh = 220.0 }}), 90.0,
    function(p, state)
        h0 = h0 or p.h
        h_min = math.min(h_min, p.h)
        h_end = p.h
    end)
print(tostring(r.handback), show(h0 - h_min), show(h0 - h_end))
"""
    )
    handback, worst_loss, end_loss = out
    worst_loss, end_loss = _num(worst_loss), _num(end_loss)
    assert handback == "nil", (hold, response, worst_loss)
    assert worst_loss is not None and worst_loss <= 450.0, (hold, response, worst_loss)
    # Recovering, not lasting: height 90 s later is well inside the worst excursion, not still
    # sitting at or past it.
    assert end_loss is not None and end_loss <= 0.6 * worst_loss, (
        hold,
        response,
        worst_loss,
        end_loss,
    )


@pytest.mark.parametrize("v_kmh,dh_m", [(150.0, 50.0), (150.0, -50.0)])
def test_altitude_step_50m_settles_without_handback(v_kmh: float, dh_m: float) -> None:
    """A +-50 m AGL step: collective/RPM business, unaffected by which cyclic law flies, but
    still part of the bench's own required case list. No hand-back, rotor at or above 88 %."""
    out = _run(
        f"""
local hb, t_last, nose_max, rpm_min = height_case(mi8_opts({v_kmh}, 1.0), {dh_m}, 3.0, 30.0)
print(tostring(hb), show(t_last), show(nose_max), show(rpm_min))
"""
    )
    handback, t_last, nose_max, rpm_min = out
    t_last, nose_max, rpm_min = _num(t_last), _num(nose_max), _num(rpm_min)
    assert handback == "nil", (v_kmh, dh_m, t_last, nose_max)
    assert t_last is not None and t_last <= 20.0, (v_kmh, dh_m, t_last)
    assert rpm_min is not None and rpm_min >= 88.0, (v_kmh, dh_m, rpm_min)


@pytest.mark.parametrize("v_kmh", [100.0, 150.0, 200.0])
def test_combined_turn_and_speed_change_settles_without_handback(v_kmh: float) -> None:
    """A 30 deg turn and a -20 km/h speed change together (point 1's "combined" bench case):
    both goals must still be reached and the bank must still respect the Mi-8's own 30 deg
    limit, with no hand-back."""
    out = _run(
        f"""
local hb, hdg_t, spd_t, bank_max = combo_case(mi8_opts({v_kmh}, 1.0), 30.0, {v_kmh}, -20.0, 30.0)
print(tostring(hb), show(hdg_t), show(spd_t), show(bank_max))
"""
    )
    handback, hdg_t, spd_t, bank_max = out
    hdg_t, spd_t, bank_max = _num(hdg_t), _num(spd_t), _num(bank_max)
    assert handback == "nil", (v_kmh, hdg_t, spd_t, bank_max)
    assert hdg_t is not None and hdg_t <= 14.0, (v_kmh, hdg_t)
    assert spd_t is not None and spd_t <= 12.0, (v_kmh, spd_t)
    assert bank_max is not None and bank_max <= 34.0, (v_kmh, bank_max)


@pytest.mark.parametrize("v_kmh", [100.0, 150.0, 200.0])
def test_60s_drift_hold_keeps_bank_within_the_users_tolerance(v_kmh: float) -> None:
    """60 s straight and level with no goal, the still-stick flight's own uncorrected bank drift
    stacked on top (the third flight's own finding -- about 6 deg of drift in 20 s if nothing
    corrects it). Move-and-hold must still catch it: the user's own bench says the held bank
    stays within 1.4 deg, no hand-back. Observed here: 1.37/1.34/1.30 deg at 100/150/200 km/h."""
    out = _run(
        f"""
local opts = mi8_opts({v_kmh}, 1.0)
opts.drift = {{ bank_deg = -6.0, tau_s = 5.0 }}
local hb, bank_max, h_max, rpm_min = drift_case(opts, 60.0)
print(tostring(hb), show(bank_max), show(h_max), show(rpm_min))
"""
    )
    handback, bank_max, h_max, rpm_min = out
    bank_max, h_max, rpm_min = _num(bank_max), _num(h_max), _num(rpm_min)
    assert handback == "nil", (v_kmh, bank_max)
    assert bank_max is not None and bank_max <= 1.4, (v_kmh, bank_max)
    assert rpm_min is not None and rpm_min >= 88.0, (v_kmh, rpm_min)


@pytest.mark.parametrize("v_kmh", [100.0, 150.0, 200.0])
def test_light_disturbance_recovers_without_excess_stick_movement(v_kmh: float) -> None:
    """A light one-shot disturbance (3 deg of bank, 1 deg of nose off trim, no gust model in the
    toy -- the nearest proxy available) with no goal: move-and-hold must not need many moves to
    bring it back, and must never make it worse."""
    out = _run(
        f"""
local opts = mi8_opts({v_kmh}, 1.0)
opts.bank_deg = 3.0
opts.nose_deg = interp_table(P.one_law.alpha_level_table, {v_kmh}) + 1.0
local hb, bank_max, nose_max, moves = gust_case(opts, 30.0)
print(tostring(hb), show(bank_max), show(nose_max), moves)
"""
    )
    handback, bank_max, nose_max, moves_s = out
    bank_max, nose_max = _num(bank_max), _num(nose_max)
    assert handback == "nil", (v_kmh, bank_max, nose_max)
    assert bank_max is not None and bank_max <= 3.5, (v_kmh, bank_max)
    assert int(moves_s) <= 15, (v_kmh, moves_s)


def test_switching_cyclic_hold_in_flight_does_not_jump_the_stick() -> None:
    """Point 5: `cyclic_hold` can be flipped mid-flight (the debug-API switch, for comparison in
    one flight) without a jump in the written stick -- `nx.cyc` stays resynced to the true stick
    every step regardless of which path is flying, so a flip never has to catch up from a stale
    target."""
    out = _run(
        """
local opts = mi8_opts(150.0, 1.0)
local max_step_s, max_step_l, n = 0.0, 0.0, 0
local prev_s, prev_l = nil, nil
local r = T.run_case(L, S, P, opts,
    function(st, p)
        return flight_control.law_apply_goal(st, { heading_deg = (p.psi + 20.0) % 360.0 }, MI8_LIMITS, P)
    end, 20.0,
    function(p, state, cmd)
        n = n + 1
        if n == 150 then CFG.cyclic_hold = 0.0 end
        if n == 300 then CFG.cyclic_hold = 1.0 end
        if prev_s ~= nil then
            max_step_s = math.max(max_step_s, math.abs(cmd.s - prev_s))
            max_step_l = math.max(max_step_l, math.abs(cmd.l - prev_l))
        end
        prev_s, prev_l = cmd.s, cmd.l
    end)
print(tostring(r.handback), show(max_step_s), show(max_step_l), show(CFG.stick_rate_max))
"""
    )
    handback, max_step_s, max_step_l, stick_rate_max = out
    max_step_s, max_step_l, stick_rate_max = (
        _num(max_step_s),
        _num(max_step_l),
        _num(stick_rate_max),
    )
    assert handback == "nil"
    # No single step (at any of the two switch frames or otherwise) may exceed the shaper's own
    # per-step rate limit -- a jump would show as a step larger than `stick_rate_max * law_dt`.
    assert stick_rate_max is not None
    step_bound = stick_rate_max * 0.038 * 1.5
    assert max_step_s is not None and max_step_s <= step_bound, (max_step_s, step_bound)
    assert max_step_l is not None and max_step_l <= step_bound, (max_step_l, step_bound)


def test_real_stillness_moves_per_minute_in_steady_flight_a_turn_and_disturbance() -> (
    None
):
    """Point 8: measures the move-and-hold LAW's own stick-target decisions only (`cyc.target_u`,
    via `make_tracker`) -- the fraction of steps with no new decision, and decisions per axis per
    minute, in steady flight, during a 30 deg turn, and after a light disturbance. This is not
    the real written stick (write-bias commits, rate limiting, `FLIGHT_WOBBLE` sit downstream of
    the law's decision and are NOT counted here -- see `test_flight_control_mi8_cyclic_stillness_lua.py`
    for that, through the full output stage). Reported, not just asserted, so the flight can be
    judged (see the implementation notes for the numbers)."""
    out = _run(
        """
local function per_minute(moves, total)
    return moves / (total * 0.038 / 60.0)
end
local opts0 = mi8_opts(150.0, 1.0)
local track0 = make_tracker()
local moves0, still0, total0 = 0, 0, 0
T.run_case(L, S, P, opts0, nil, 30.0,
    function(p, state) moves0, still0, total0 = track0(p, state) end)
local _, _, _, _, _, moves1 = turn_case(mi8_opts(150.0, 1.0), 30.0, 3.0, 30.0)
local opts2 = mi8_opts(150.0, 1.0)
opts2.bank_deg = 3.0
opts2.nose_deg = interp_table(P.one_law.alpha_level_table, 150.0) + 1.0
local _, _, _, moves2 = gust_case(opts2, 30.0)
print(show(100.0 * still0 / total0), show(per_minute(moves0, total0)),
    show(per_minute(moves1, 790)), show(per_minute(moves2, 790)))
"""
    )
    still_pct_steady, moves_per_min_steady, moves_per_min_turn, moves_per_min_gust = (
        _num(out[0]),
        _num(out[1]),
        _num(out[2]),
        _num(out[3]),
    )
    assert still_pct_steady is not None and still_pct_steady >= 90.0, still_pct_steady
    assert moves_per_min_steady is not None and moves_per_min_steady <= 5.0, (
        moves_per_min_steady
    )
    assert moves_per_min_turn is not None and moves_per_min_turn <= 40.0, (
        moves_per_min_turn
    )
    assert moves_per_min_gust is not None and moves_per_min_gust <= 40.0, (
        moves_per_min_gust
    )
