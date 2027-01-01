"""The Gazelle's shipped Mode 1 values (BL-22): the mapping and gauges through the real
`flight_control.configure`, and the real law in closed loop against the toy plant
(`one_law_toy.lua`) with the wire limits read from body-layer's generated defaults.

DCS World video game add-on; nothing here controls real hardware.

Finds gross faults only: the plant is built from the probe flight's and the first flight's rough
fits, so no value is tuned to it. Under 15 km/h nothing is measured.
"""

from __future__ import annotations

import subprocess
import tempfile
import tomllib
from pathlib import Path

import pytest
import test_aircraft_lua as aircraft_harness
import test_flight_control_gazelle_mechanism_lua as mech
import test_flight_control_lua as fc

_TESTS_DIR = Path(__file__).resolve().parent
_PETROBRAIN_DIR = fc._PETROBRAIN_DIR
_AIRCRAFT_LUA = (_PETROBRAIN_DIR / "profiles" / "sa342.lua").as_posix()
_GAINS_LUA = (_PETROBRAIN_DIR / "flight_profile.lua").as_posix()
_DEFAULTS = _TESTS_DIR.parent.parent / "body-layer" / "config" / "defaults.toml"


def _limits() -> dict[str, float]:
    with _DEFAULTS.open("rb") as handle:
        tables = tomllib.load(handle)["belief"]["flight_control"]
    return {
        name.removesuffix("_BY_TYPE").lower(): tables[name]["SA342"]
        for name in (
            "MAX_IAS_KMH_BY_TYPE",
            "MAX_TURN_BANK_DEG_BY_TYPE",
            "RETREATING_BLADE_STALL_IAS_KMH_BY_TYPE",
            "VRS_MAX_DESCENT_MPS_BY_TYPE",
            "VRS_TIGHT_MAX_DESCENT_MPS_BY_TYPE",
        )
    }


_LIMITS = _limits()


def test_the_wire_limits_are_the_gazelles_own() -> None:
    assert _LIMITS == {
        "max_ias_kmh": 180.0,
        "max_turn_bank_deg": 30.0,
        "retreating_blade_stall_ias_kmh": 210.0,
        "vrs_max_descent_mps": 3.0,
        "vrs_tight_max_descent_mps": 1.5,
    }


@pytest.mark.parametrize("name", ["SA342M", "SA342L", "SA342Minigun"])
def test_every_variant_gets_the_shipped_profile_and_its_gains(name: str) -> None:
    out = aircraft_harness._run(
        aircraft_harness._LOAD_AIRCRAFT
        + f'PETRO_DIR = "{_PETROBRAIN_DIR.as_posix()}"\n'
        + f'SELF = {{ Name = "{name}" }}\naircraft.resolve()\n'
        + "local p = aircraft.profile()\n"
        + f'local gains = dofile("{_GAINS_LUA}")\ngains.configure(p)\n'
        + "print(aircraft.type_name(), p.type, aircraft.has('flight_mode1'),"
        + " gains.ACTIVE == gains.PROFILES['SA342'], gains.ACTIVE.one_law.tq_zero_pct)\n"
    )
    assert out == [f"{name}\tSA342\ttrue\ttrue\t93.5"]


# ---------------------------------------------------------------------------------------------
# The mapping, the gauges and the autopilot switch, as `aircraft.lua` binds them
# ---------------------------------------------------------------------------------------------

#: The shipped aircraft in the flight-control harness. `ARGS` answers its cockpit arguments; the
#: four controls follow each command as the probe measured them (`argument = k * command + b`).
_COCKPIT = f"""
local GAZELLE = dofile("{_AIRCRAFT_LUA}")
flight_profile.ACTIVE = dofile("{_GAINS_LUA}").PROFILES["SA342"]
ARGS = {{ [52] = 0.802, [135] = 0.802, [16] = 0.5, [17] = 0.0, [20] = 0.0, [31] = 0.0,
    [74] = 0.05, [71] = -0.1, [266] = 0.0, [104] = 0.4 }}
MOVES = {{ [2013] = {{ 74, -1.0, 0.0 }}, [2014] = {{ 71, 1.0, 0.0 }},
    [2015] = {{ 266, 1.0, 0.0 }}, [2087] = {{ 104, -0.5, 0.5 }} }}
SWITCH = {{}}
function GetDevice(id)
    return {{
        get_argument_value = function(_, arg) return ARGS[arg] end,
        performClickableAction = function(_, command, value)
            SWITCH[#SWITCH + 1] = id .. "/" .. command .. "=" .. value
            ARGS[31] = value
        end,
    }}
end
function LoSetCommand(command, value)
    local m = assert(MOVES[command], "a command that is not the Gazelle's: " .. command)
    assert(ARGS[31] < 0.5, "an axis written with the autopilot on")
    ARGS[m[1]] = m[2] * value + m[3]
end
ap_parked = false
ap_seat = "pilot"
ias_mps = 130.0 / 3.6
T = 0.0
function frames(seconds)
    for _ = 1, math.floor(seconds / 0.02 + 0.5) do
        T = T + 0.02
        flight_control.run_flight_control(T)
    end
end
flight_control.configure(GAZELLE)
"""

_FLYING = (
    _COCKPIT
    + "flight_control.request_take(1, 0.0)\nframes(1.0)\n"
    + "assert(flight_control.mode_info().mode == 'active')\n"
)

_ROTOR = (
    (0.096, 0),
    (0.191, 50),
    (0.283, 100),
    (0.374, 150),
    (0.461, 200),
    (0.549, 250),
)
_ROTOR += ((0.570, 262), (0.665, 316.29), (0.748, 361.05), (0.802, 387), (0.811, 400))
_ROTOR += ((0.904, 450),)
_TURBINE = ((0.095, 0), (0.181, 5000), (0.263, 10000), (0.346, 15000), (0.424, 20000))
_TURBINE += (
    (0.505, 25000),
    (0.572, 29000),
    (0.665, 35000),
    (0.748, 40000),
    (0.802, 43500),
)
_TURBINE += ((0.828, 45000), (0.909, 50000))
_TORQUE = ((0.085, 0), (0.172, 10), (0.253, 20), (0.326, 30), (0.395, 40), (0.466, 50))
_TORQUE += (
    (0.537, 60),
    (0.607, 70),
    (0.676, 80),
    (0.746, 90),
    (0.826, 100),
    (0.908, 110),
)


@pytest.mark.parametrize(
    ("reader", "arg", "points", "full"),
    [
        ("read_rotor_rpm_pct", 52, _ROTOR, 387.0),
        ("read_engine_rpm_pct", 135, _TURBINE, 43500.0),
    ],
)
def test_the_rpm_dials_read_their_own_marks(
    reader: str, arg: int, points: tuple[tuple[float, float], ...], full: float
) -> None:
    driver = _COCKPIT
    for raw, _ in points:
        driver += f"ARGS[{arg}] = {raw}\nprint((flight_control.{reader}()))\n"
    shown = [float(v) for v in fc._run(driver)]
    assert shown == pytest.approx([100.0 * v / full for _, v in points], abs=1e-3)


def test_the_torque_dial_reads_its_own_marks() -> None:
    """Read back from the flight trace's own `tq`, the value the torque line works on."""
    driver = _FLYING
    for raw, _ in _TORQUE:
        driver += f"ARGS[16] = {raw}\nframes(0.2)\nprint('MARK')\n"
    lines = fc._run(driver, patches=mech._TRACE)
    marks = [i for i, line in enumerate(lines) if line == "MARK"]
    shown = [float(mech._trace(lines[:i])[-1]["tq"]) for i in marks]
    assert shown == pytest.approx([v for _, v in _TORQUE], abs=1e-3)


@pytest.mark.parametrize(
    ("demand", "arg", "rises"),
    [
        # Too slow: nose down, which raises the pitch argument (measured effect -2.7 rad/s^2 per
        # 1.0). Too fast: nose up.
        ("ias_mps = 100.0 / 3.6", 74, True),
        ("ias_mps = 160.0 / 3.6", 74, False),
        # The nose coming up by itself: stick forward.
        ("ang_z = 0.05", 74, True),
        # Rolling left by itself: stick right, which raises the roll argument (+10.4).
        ("ang_x = -0.05", 71, True),
        ("ang_x = 0.05", 71, False),
        # Sinking: more collective.
        ("vs_mps = -3.0", 104, True),
        ("vs_mps = 3.0", 104, False),
        # The ball to one side: the pedal on that side.
        ("ARGS[20] = 0.3", 266, True),
        ("ARGS[20] = -0.3", 266, False),
    ],
)
def test_each_demand_moves_its_own_argument_the_right_way(
    demand: str, arg: int, rises: bool
) -> None:
    """The world is held in the disturbed state, so the law keeps pushing one way."""
    out = fc._run(
        _FLYING
        + f"local before = ARGS[{arg}]\n{demand}\nframes(0.6)\n"
        + f"print(ARGS[{arg}] - before, flight_control.mode_info().mode)\n"
    )
    moved, mode = out[0].split()
    assert mode == "active"
    assert (float(moved) > 0.005) if rises else (float(moved) < -0.005), moved


def test_a_take_writes_the_controls_where_they_are() -> None:
    out = fc._run(
        _COCKPIT
        + "flight_control.request_take(1, 0.0)\nframes(0.02)\n"
        + "print(ARGS[74], ARGS[71], ARGS[266], ARGS[104])\n"
    )
    shown = [float(v) for v in out[0].split()]
    assert shown == pytest.approx([0.05, -0.1, 0.0, 0.4], abs=0.01)


def test_the_autopilot_goes_off_at_the_take_and_on_at_the_hand_back() -> None:
    out = fc._run(
        _COCKPIT
        + "ARGS[31] = 1.0\nflight_control.request_take(1, 0.0)\nframes(1.0)\n"
        + "print(flight_control.mode_info().mode, table.concat(SWITCH, ' '))\n"
        + "flight_control.request_release(2)\nframes(1.0)\n"
        + "print(flight_control.mode_info().mode, table.concat(SWITCH, ' '))\n"
    )
    assert out == ["active\t7/3001=0", "off\t7/3001=0 7/3001=1"]


# ---------------------------------------------------------------------------------------------
# Closed loop
# ---------------------------------------------------------------------------------------------

#: `gazelle(v_kmh, cells, extra)` is a plant whose true effects are the measured ones, flown by a
#: law whose own cells are `cells` times the truth. `PITCH`/`ROLL` in deg/s^2 and `LIFT` in
#: m/s^2, each per 1.0 of command; the damping the flights gave goes in as `settle` (the toy
#: carries 2.5 /s of roll damping of its own). In the trace a control stands where it was
#: commanded one 0.022 s sample later; the toy steps at 0.038 s. `torque` is the trace's map, with
#: the longest lag the plan allows it.
_PREAMBLE = f"""
local profiles = dofile("{_GAINS_LUA}")
L = dofile("{(_PETROBRAIN_DIR / "flight_law_one.lua").as_posix()}")
flight_law_one = L
flight_control = (function()
{fc._FLIGHT_CONTROL_LUA.read_text(encoding="utf-8")}
end)()
S = dofile("{(_PETROBRAIN_DIR / "flight_signals.lua").as_posix()}")
T = dofile("{(_TESTS_DIR / "one_law_toy.lua").as_posix()}")
LIMITS = {{}}
for k, v in pairs(T.LIMITS) do LIMITS[k] = v end
{"".join(f"LIMITS.{k} = {v}{chr(10)}" for k, v in _LIMITS.items())}
LIFT = 4.0
PITCH = {{ {{ 100.0, 123.0 }}, {{ 120.0, 108.0 }}, {{ 150.0, 73.0 }} }}
ROLL = {{ {{ 100.0, 596.0 }}, {{ 150.0, 573.0 }}, {{ 180.0, 355.0 }} }}
RPM = {{ {{ -1.0, 100.3 }}, {{ -0.2, 99.5 }}, {{ 0.2, 98.2 }}, {{ 1.0, 97.0 }} }}
function torque(extra)
    local tq = {{ at_0 = 20.0, per_arg = 90.0, lag_s = 0.2, lamp_pct = 94.9, blink_s = 0.25,
        steady_pct = 100.0 }}
    for k, v in pairs(extra or {{}}) do tq[k] = v end
    return tq
end
function profile_at(cells)
    local p = profiles.deep_copy(profiles.PROFILES["SA342"])
    for _, k in ipairs({{ "a_p", "b_p", "a_r", "b_r", "lift_cell" }}) do
        p.one_law[k] = p.one_law[k] * cells
    end
    return p
end
function gazelle(v_kmh, extra)
    local o = {{ v_kmh = v_kmh, c = -0.2, h_m = 1000.0, limits = LIMITS, rpm_by_c = RPM,
        true_gp_table = PITCH, true_gr_table = ROLL,
        true_lift_cell = LIFT, settle = {{ d_p = -1.2, h_p = 0.0, d_r = -2.5, h_r = 0.0 }},
        delay_s = 0.038, act_tau_s = 0.02, torque = torque() }}
    for k, v in pairs(extra or {{}}) do o[k] = v end
    return o
end
-- Flies one case; prints hand-back, and by name: peak bank, lowest and highest nose, farthest
-- from the start height, peak climb and sink, lowest rotor, highest true torque and share of the
-- last `tail` s with the lamp lit, and over that tail the swing of the bank, nose, speed, height,
-- torque and collective.
function fly(cells, opts, goal, seconds, tail, watch)
    local P = profile_at(cells)
    local m = {{ bank = 0.0, nose_lo = 99.0, nose_hi = -99.0, up = 0.0, down = 0.0, dh = 0.0,
        rpm = 999.0, tq = 0.0, lit = 0 }}
    local lo, hi, h0, n, psi0 = {{}}, {{}}, nil, 0, nil
    local set = goal ~= nil and function(st, p)
        return flight_control.law_apply_goal(st, goal(p), LIMITS, P)
    end or nil
    local r = T.run_case(L, S, P, opts, set, seconds, function(p, state, cmd)
        h0 = h0 or p.h
        m.bank = math.max(m.bank, math.abs(p.phi))
        m.nose_lo, m.nose_hi = math.min(m.nose_lo, p.theta), math.max(m.nose_hi, p.theta)
        m.up, m.down = math.max(m.up, p.w), math.max(m.down, -p.w)
        m.dh = math.max(m.dh, math.abs(p.h - h0))
        m.rpm = math.min(m.rpm, p.rpm)
        m.tq = math.max(m.tq, p.torque.now)
        if p.t > seconds - tail then
            n = n + 1
            if T.raw(p).torque_lamp > 0.5 then m.lit = m.lit + 1 end
            for k, v in pairs({{ bank = p.phi, nose = p.theta, v = p.V * 3.6, h = p.h,
                tq = p.torque.now, c = p.ck.c }}) do
                lo[k], hi[k] = math.min(lo[k] or v, v), math.max(hi[k] or v, v)
            end
        end
        if watch ~= nil then watch(p, m) end
    end)
    print("handback " .. tostring(r.handback))
    for k, v in pairs(m) do print(string.format("%s %.6f", k, v)) end
    for k, v in pairs(lo) do
        print(string.format("swing_%s %.6f", k, hi[k] - v))
        print(string.format("end_%s %.6f", k, 0.5 * (hi[k] + v)))
    end
    if r.handback == nil then print("lit_share " .. m.lit / math.max(n, 1)) end
end
-- The time a value last stood outside `tol` of its target, and how far it ran past it.
function settle_watch(value, target, tol, sign)
    return function(p, m)
        local e = value(p) - target(p)
        m.settle = math.abs(e) > tol and p.t or (m.settle or 0.0)
        m.past = math.max(m.past or 0.0, sign * e)
    end
end
function wrap(d) return (d + 180.0) % 360.0 - 180.0 end
-- The flown trims from the hover to 150 km/h: right pedal and level collective by speed. The
-- rows between are off the flown start, less the power its speeding up took: the collective does
-- not fall before 10 km/h.
NEED_D = {{ {{ 0.0, 0.49 }}, {{ 20.0, 0.55 }}, {{ 27.0, 0.57 }}, {{ 40.0, 0.51 }}, {{ 60.0, 0.37 }}, {{ 80.0, 0.23 }},
    {{ 100.0, 0.10 }}, {{ 120.0, 0.02 }}, {{ 150.0, -0.05 }} }}
NEED_C = {{ {{ 0.0, 0.50 }}, {{ 10.0, 0.51 }}, {{ 20.0, 0.34 }}, {{ 30.0, 0.19 }}, {{ 40.0, -0.02 }},
    {{ 60.0, -0.14 }}, {{ 80.0, -0.20 }}, {{ 120.0, -0.20 }}, {{ 150.0, -0.14 }} }}
-- The slow plant; `slow` overrides its yaw numbers and wind. `accel_c`,
-- `brake_c` and the lift a climb costs are off the flown start, slowing and climb of the brisk
-- flight; no flare in the rotor speed. The pedal's effect is the probe's, the
-- fin's from its pedal at 25 deg of slip either way (0.002 per deg).
function slowly(v_kmh, slow)
    local o = gazelle(v_kmh, {{ h_m = 500.0, lift_per_vs = 0.42 }})
    o.c = nil
    o.slow = {{ stop = 1.0, n_d = 30.0, n_r = 0.6, kap = 0.28, n_b = 0.15, learnt = false,
        need_d = NEED_D, need_c = NEED_C, accel_c = 0.0125, brake_c = 0.0055 }}
    for k, v in pairs(slow or {{}}) do o.slow[k] = v end
    return o
end
-- Flies `legs`, {{ from_s, goal }} each (`turn_by`: a heading change), to `seconds`. Prints for
-- leg i as `<i>_<name>`: most right pedal, torque, sink, sink over the test tool's limit, nose
-- either way and bank; the height lost or gained since the start; and at its end the speed over
-- the ground, its swing in the last 5 s and the heading error. `watch(p, out)` fills `out`, printed
-- as it is; `change(one_law, profile)` changes the values flown.
function fly_legs(cells, opts, legs, seconds, watch, change)
    local P = profile_at(cells)
    if change ~= nil then change(P.one_law, P) end
    local i, m, h0, psi_goal, out = 0, nil, nil, nil, {{}}
    local function flush()
        if m == nil then return end
        m.v_swing, m.v_hi, m.v_lo = m.v_hi - m.v_lo, nil, nil
        for k, v in pairs(m) do print(string.format("%d_%s %.6f", i, k, v)) end
    end
    local r = T.run_case(L, S, P, opts, nil, seconds, function(p, state)
        h0, psi_goal = h0 or p.h, psi_goal or p.psi
        if watch ~= nil then watch(p, out) end
        local leg = legs[i + 1]
        if leg ~= nil and p.t >= leg[1] then
            flush()
            i = i + 1
            m = {{ pedal = -1.0, tq = 0.0, sink = 0.0, over = -99.0, nose = 0.0, bank = 0.0,
                dh = 0.0, v_hi = -1.0, v_lo = 999.0 }}
            local goal = leg[2]
            if goal.turn_by ~= nil then
                psi_goal = (p.psi + goal.turn_by) % 360.0
                goal = {{ heading_deg = psi_goal }}
            end
            for k, v in pairs(flight_control.law_apply_goal(state, goal, LIMITS, P)) do
                state[k] = v
            end
        end
        if m == nil then return end
        local v_f, v_r = T.ground_speeds(p)
        m.v = math.sqrt(v_f * v_f + v_r * v_r) * 3.6
        m.pedal, m.tq = math.max(m.pedal, -p.ck.d), math.max(m.tq, p.torque.now)
        m.sink = math.max(m.sink, -p.w)
        m.over = math.max(m.over, -p.w - (2.5 + 1.5 * math.min(1.0, p.V * 3.6 / 50.0)))
        m.nose, m.bank = math.max(m.nose, math.abs(p.theta)), math.max(m.bank, math.abs(p.phi))
        m.dh, m.psi_err = math.max(m.dh, math.abs(p.h - h0)), wrap(p.psi - psi_goal)
        if p.t > (legs[i + 1] and legs[i + 1][1] or seconds) - 5.0 then
            m.v_hi, m.v_lo = math.max(m.v_hi, m.v), math.min(m.v_lo, m.v)
        end
    end)
    flush()
    for k, v in pairs(out) do print(string.format("%s %.6f", k, v)) end
    print("handback " .. tostring(r.handback))
end
-- `watch` of a start: time and top speed, the lowest nose and the nose at 10, 25, 45 and 60 km/h,
-- the height either way of the start, the peak torque, samples with the lamp lit, and the nose's
-- turns of more than 1 deg (`turns`; down, up again is one).
function start_watch(p, out)
    local v, H = p.V * 3.6, 500.0
    if p.h < 250.0 then H = 10.0 end
    if v >= 97.0 and out.t97 == nil then out.t97 = p.t - 1.0 end
    for _, k in ipairs({{ 10, 25, 45, 60 }}) do
        if v >= k and out["nose" .. k] == nil then out["nose" .. k] = p.theta end
    end
    out.v_max, out.nose_lo = math.max(out.v_max or 0.0, v), math.min(out.nose_lo or 0.0, p.theta)
    out.up, out.down = math.max(out.up or 0.0, p.h - H), math.max(out.down or 0.0, H - p.h)
    out.tq = math.max(out.tq or 0.0, p.torque.now)
    out.lit = (out.lit or 0) + (T.raw(p).torque_lamp > 0.5 and 1 or 0)
    out.ext, out.dir, out.turns = out.ext or p.theta, out.dir or -1, out.turns or 0
    if (p.theta - out.ext) * out.dir > 0.0 then
        out.ext = p.theta
    elseif math.abs(p.theta - out.ext) > 1.0 then
        out.ext, out.dir, out.turns = p.theta, -out.dir, out.turns + 1
    end
end
-- `watch` of a slowing: the highest nose, the lowest speed over the ground along it, the lowest
-- collective (share of its travel), the highest rotor speed, the fastest nose, and the last time
-- he was over 3 km/h, from the order at 1 s.
function slow_watch(p, out)
    local v = T.ground_speeds(p) * 3.6
    out.nose_hi, out.v_min = math.max(out.nose_hi or -99.0, p.theta), math.min(out.v_min or 999.0, v)
    out.c_min = math.min(out.c_min or 1.0, (p.ck.c + 1.0) / 2.0)
    out.rpm_hi = math.max(out.rpm_hi or 0.0, p.rpm)
    out.nose_rate = math.max(out.nose_rate or 0.0, math.abs(p.theta_dot or 0.0))
    if v > 3.0 then out.t_stop = p.t - 1.0 end
end
-- A hover that needs `tq` % of torque: more collective up to 40 km/h.
function hover_at(tq, lag_s)
    local need = {{}}
    for i, x in ipairs(NEED_C) do
        need[i] = {{ x[1], x[1] <= 40.0 and x[2] + (tq - 87.5) / 45.0 or x[2] }}
    end
    local o = slowly(0.0, {{ need_c = need }})
    o.torque = torque({{ lag_s = lag_s }})
    return o
end
"""


def _fly(driver: str) -> dict[str, float]:
    exe = fc._lua_executable()
    if exe is None:
        pytest.skip("no Lua interpreter on PATH")
    with tempfile.NamedTemporaryFile(
        mode="w", suffix=".lua", delete=False, encoding="utf-8"
    ) as handle:
        handle.write(_PREAMBLE + driver)
        path = handle.name
    try:
        result = subprocess.run(
            [exe, path], capture_output=True, text=True, check=False, timeout=120
        )
    finally:
        Path(path).unlink(missing_ok=True)
    assert result.returncode == 0, result.stderr
    pairs = dict(line.split() for line in result.stdout.splitlines())
    assert pairs.pop("handback") == "nil", result.stdout
    return {k: float(v) for k, v in pairs.items()}


_CELLS = pytest.mark.parametrize("cells", [0.7, 1.0, 1.5])
_SPEEDS = pytest.mark.parametrize("v_kmh", [100.0, 150.0])


def _still(res: dict[str, float]) -> None:
    """No hunting left at the end of a case."""
    assert res["swing_bank"] < 0.5, res
    assert res["swing_nose"] < 0.5, res
    assert res["swing_c"] < 0.02, res


def test_the_pitch_effect_is_the_flown_one() -> None:
    res = _fly(
        """
for _, v in ipairs({ 60, 100, 120, 150, 180 }) do
    print("v" .. v .. " " .. (L.cyclic_cells(v, 1.0, profile_at(1.0).one_law)))
end
print("handback nil")
"""
    )
    assert res == pytest.approx(
        {"v60": 123.0, "v100": 123.0, "v120": 108.0, "v150": 73.0, "v180": 73.0},
        abs=1.0,
    )


@_CELLS
@_SPEEDS
def test_hold_recovers_a_knock_and_stays_still(v_kmh: float, cells: float) -> None:
    res = _fly(
        f"fly({cells}, gazelle({v_kmh}, {{ bank_deg = 4.0, nose_deg = 3.0 }}), nil, 60.0, 15.0)\n"
    )
    _still(res)
    assert abs(res["end_bank"]) < 0.5, res
    assert res["bank"] < 8.0, res
    assert res["dh"] < 10.0, res
    assert res["end_v"] == pytest.approx(v_kmh, abs=3.0)


@_CELLS
@_SPEEDS
@pytest.mark.parametrize("turn", [30.0, -30.0])
def test_a_30_degree_heading_change(v_kmh: float, cells: float, turn: float) -> None:
    res = _fly(
        f"""
local target
fly({cells}, gazelle({v_kmh}), function(p)
    target = (p.psi + {turn}) % 360.0
    return {{ heading_deg = target }}
end, 40.0, 10.0, settle_watch(function(p) return wrap(p.psi - target) end, function() return 0.0 end,
    2.0, {1.0 if turn > 0 else -1.0}))
"""
    )
    _still(res)
    assert res["settle"] < 15.0, res
    assert res["past"] < 3.0, res
    assert res["bank"] < 33.0, res
    assert res["dh"] < 10.0, res


@_CELLS
@_SPEEDS
@pytest.mark.parametrize("turn", [90.0, -90.0])
def test_a_90_degree_turn_uses_his_bank(
    v_kmh: float, cells: float, turn: float
) -> None:
    res = _fly(
        f"""
local target
fly({cells}, slowly({v_kmh}), function(p)
    target = (p.psi + {turn}) % 360.0
    return {{ heading_deg = target }}
end, 45.0, 10.0, settle_watch(function(p) return wrap(p.psi - target) end, function() return 0.0 end,
    3.0, {1.0 if turn > 0 else -1.0}))
"""
    )
    assert 28.0 < res["bank"] < 33.0, res
    assert res["settle"] < 22.0, res
    assert res["past"] < 7.0, res
    assert res["dh"] < 2.0, res
    assert res["tq"] < 90.0, res


@_CELLS
@_SPEEDS
@pytest.mark.parametrize("step", [50.0, -50.0])
def test_a_50_metre_height_change(v_kmh: float, cells: float, step: float) -> None:
    res = _fly(
        f"""
fly({cells}, gazelle({v_kmh}), function() return {{ alt_m = {1000.0 + step}, alt_ref = "agl" }} end,
    60.0, 10.0, settle_watch(function(p) return p.h end, function() return {1000.0 + step} end, 5.0,
    {1.0 if step > 0 else -1.0}))
"""
    )
    _still(res)
    assert res["settle"] < 35.0, res
    assert res["past"] < 5.0, res
    assert max(res["up"], res["down"]) < 6.0, res
    assert res["tq"] < 94.9, res


@_CELLS
@_SPEEDS
@pytest.mark.parametrize("step", [30.0, -30.0])
def test_a_30_kmh_speed_change(v_kmh: float, cells: float, step: float) -> None:
    res = _fly(
        f"""
fly({cells}, gazelle({v_kmh}), function() return {{ ias_kmh = {v_kmh + step} }} end, 60.0, 10.0,
    settle_watch(function(p) return p.V * 3.6 end, function() return {v_kmh + step} end, 3.0,
    {1.0 if step > 0 else -1.0}))
"""
    )
    _still(res)
    assert res["settle"] < 35.0, res
    assert res["past"] < 5.0, res
    assert res["dh"] < 15.0, res
    assert -20.0 < res["nose_lo"] and res["nose_hi"] < 20.0, res


@_CELLS
@_SPEEDS
@pytest.mark.parametrize("side", [1, -1])
def test_a_break_rolls_in_well_under_the_hand_back(
    v_kmh: float, cells: float, side: int
) -> None:
    """A break banks to 30 deg; he hands back at 45."""
    res = _fly(
        f"""
fly({cells}, gazelle({v_kmh}), function(p)
    return {{ heading_deg = (p.psi + {side} * 120.0) % 360.0, turn_rate_deg_s = {side} * 40.0 }}
end, 12.0, 1.0)
"""
    )
    assert 25.0 < res["bank"] < 40.0, res


#: The pedals move the nose (`yaw`): `n_d` and the damping are the Mi-24P's, unmeasured here.
@_SPEEDS
def test_a_turn_with_the_pedals_in_the_loop(v_kmh: float) -> None:
    res = _fly(
        f"""
local target
fly(1.0, gazelle({v_kmh}, {{ yaw = {{ n_r = 1.1, n_b = 1.0, n_d = 35.0, kap = 0.27, rest = 0.0,
    k_ball = 2.0e-6 * {v_kmh} ^ 2 }} }}), function(p)
    target = (p.psi + 30.0) % 360.0
    return {{ heading_deg = target }}
end, 40.0, 10.0, settle_watch(function(p) return wrap(T.nose_psi(p) - target) end,
    function() return 0.0 end, 3.0, 1.0))
"""
    )
    _still(res)
    assert res["settle"] < 20.0, res
    assert res["bank"] < 33.0, res


# ---- The torque line: a plant that needs three times the collective to climb, so the routine
# climb is a demand he can never fill and the collective rests on the line.

_FULL_CLIMB = 'function() return { alt_m = 3000.0, alt_ref = "agl" } end'


def _full_climb(tq: str, cells: float = 1.0, tail: float = 20.0) -> dict[str, float]:
    return _fly(
        f"fly({cells}, gazelle(120.0, {{ lift_per_vs = 1.5, torque = torque({tq}) }}), "
        f"{_FULL_CLIMB}, 60.0, {tail})\n"
    )


@_CELLS
def test_a_full_demand_climb_settles_under_the_lamp(cells: float) -> None:
    res = _full_climb("{}", cells)
    assert res["tq"] < 94.9, res
    assert res["end_tq"] > 92.0, res
    assert res["lit_share"] == 0.0, res
    assert res["swing_tq"] < 0.3, res


@pytest.mark.parametrize("error", [1.0, -1.0])
def test_a_gauge_one_percent_off_does_not_cycle(error: float) -> None:
    res = _full_climb(f"{{ gauge_err = {error} }}")
    assert res["tq"] < 94.9, res
    assert res["lit_share"] == 0.0, res
    assert res["swing_tq"] < 0.3, res
    assert res["end_tq"] == pytest.approx(93.5 - error, abs=0.3)


def test_a_gauge_far_too_low_is_held_by_the_lamp() -> None:
    """5 % low: the line alone would rest at 98.5 %. The lamp cuts in, so the torque saws under
    the steady lamp's 100 %, where the engine breaks."""
    res = _full_climb("{ gauge_err = -5.0 }")
    assert res["tq"] < 98.0, res
    assert 88.0 < res["end_tq"] < 95.5, res


def test_a_blinking_lamp_brings_the_collective_down_through_the_dark_halves() -> None:
    res = _fly(
        "fly(1.0, gazelle(120.0, { torque = torque({ lamp_from_s = 20.0, lamp_to_s = 24.0 }) }),"
        " nil, 24.0, 3.0)\n"
    )
    # 0.1 /s of command for 3 s, no pause between blinks.
    assert res["swing_c"] == pytest.approx(0.3, abs=0.05), res


def test_a_missing_gauge_allows_no_raise() -> None:
    res = _full_climb("{ missing_from_s = 0.0 }")
    assert res["tq"] <= 56.5, res


# ---- Slow flight (calm air unless `slow` says otherwise), inside the test tool's limits.


def _slow_ok(res: dict[str, float], legs: int, nose: float = 15.0) -> None:
    for i in range(1, legs + 1):
        assert res[f"{i}_over"] < -1.0, res
        assert res[f"{i}_tq"] < 94.0, res
        assert res[f"{i}_nose"] < nose, res
        assert res[f"{i}_bank"] < 15.0, res
        assert res[f"{i}_pedal"] < 0.9, res
        assert res[f"{i}_dh"] < 5.0, res


_SLOWING = """{ { 1.0, { ias_kmh = 80.0 } }, { 20.0, { ias_kmh = 60.0 } }, { 50.0, { ias_kmh = 40.0 } },
    { 80.0, { ias_kmh = 20.0 } }, { 110.0, { ias_kmh = 0.0 } }, { 145.0, { turn_by = -30.0 } },
    { 170.0, { turn_by = 30.0 } } }"""


@_CELLS
@pytest.mark.parametrize(
    "slow",
    [
        "{}",
        "{ n_d = 16.0, n_r = 0.3 }",
        "{ n_d = 60.0, n_r = 3.0 }",
        "{ wind_e = 5.0 }",
        "{ wind_e = -5.0 }",
    ],
)
def test_slowing_to_the_hover_and_turning_there(cells: float, slow: str) -> None:
    res = _fly(f"fly_legs({cells}, slowly(80.0, {slow}), {_SLOWING}, 195.0)\n")
    _slow_ok(res, 7)
    for i, v_kmh in enumerate((80.0, 60.0, 40.0, 20.0, 0.0, 0.0, 0.0), start=1):
        assert res[f"{i}_v"] == pytest.approx(v_kmh, abs=3.0), res
        assert res[f"{i}_v_swing"] < 1.0, res
    assert abs(res["6_psi_err"]) < 2.0, res
    assert abs(res["7_psi_err"]) < 2.0, res


@_CELLS
@pytest.mark.parametrize("v_kmh", [80.0, 60.0, 40.0, 20.0, 0.0])
def test_a_slow_hold_and_the_way_back_to_100(v_kmh: float, cells: float) -> None:
    res = _fly(
        f"fly_legs({cells}, slowly({v_kmh}), {{ {{ 1.0, {{ ias_kmh = {v_kmh} }} }},"
        f" {{ 21.0, {{ ias_kmh = 100.0 }} }} }}, 85.0)\n"
    )
    _slow_ok(res, 2, nose=20.0)
    assert res["1_v"] == pytest.approx(v_kmh, abs=0.5), res
    assert res["2_v"] == pytest.approx(100.0, abs=3.0), res
    assert abs(res["2_psi_err"]) < 2.0, res


# ---- The start out of the hover: about -10 deg, then -15 to -20, eased by the torque line.

_TO_100 = "{ { 1.0, { ias_kmh = 100.0 } } }"


def _start(
    cells: float,
    opts: str = "slowly(0.0)",
    legs: str = _TO_100,
    seconds: float = 50.0,
    change: str = "nil",
) -> dict[str, float]:
    res = _fly(f"fly_legs({cells}, {opts}, {legs}, {seconds}, start_watch, {change})\n")
    assert res["tq"] < 94.5, res
    assert res["lit"] == 0.0, res
    assert res["nose_lo"] > -20.0, res
    return res


@_CELLS
@pytest.mark.parametrize("lag_s", [0.05, 0.2])
def test_the_start_out_of_the_hover(cells: float, lag_s: float) -> None:
    res = _start(cells, f"hover_at(87.5, {lag_s})")
    assert -12.0 < res["nose10"] < -8.0, res
    assert -12.0 < res["nose25"] < -8.0, res
    assert -20.0 < res["nose45"] < -14.5, res
    assert -20.0 < res["nose60"] < -15.0, res
    assert res["t97"] < 18.0, res
    assert res["v_max"] < 103.0, res
    assert max(res["up"], res["down"]) < 2.5, res
    assert res["1_pedal"] < 0.7, res
    assert res["turns"] <= 3, res


@_CELLS
@pytest.mark.parametrize("lag_s", [0.05, 0.2])
@pytest.mark.parametrize(
    ("tq", "t97", "turns"), [(90.0, 20.0, 3), (92.0, 22.0, 3), (93.0, 40.0, 5)]
)
def test_short_of_torque_the_nose_comes_up_and_goes_on(
    tq: float, t97: float, turns: int, cells: float, lag_s: float
) -> None:
    """At 93 % he creeps at 10 km/h with the nose level until the rotor needs less."""
    res = _start(cells, f"hover_at({tq}, {lag_s})")
    assert res["t97"] < t97, res
    assert res["down"] < 1.0, res
    assert res["turns"] <= turns, res


@_CELLS
@pytest.mark.parametrize("v_kmh", [20.0, 40.0])
def test_a_short_start_stays_gentle(v_kmh: float, cells: float) -> None:
    res = _start(cells, legs=f"{{ {{ 1.0, {{ ias_kmh = {v_kmh} }} }} }}")
    assert res["nose_lo"] > -12.0, res
    assert res["v_max"] < v_kmh + 2.0, res
    assert res["1_v"] == pytest.approx(v_kmh, abs=0.5), res


def _reversed_start(
    cells: float, v_goal: float, at_s: float = 10.8
) -> dict[str, float]:
    """A new speed in the start; 10.8 s is 50 km/h. Counts how often the nose turns back by over 1
    degree after the order."""
    return _fly(
        f"""
local dir, ext, turns = 1, -99.0, 0
fly_legs({cells}, slowly(0.0), {{ {{ 1.0, {{ ias_kmh = 100.0 }} }},
    {{ {at_s}, {{ ias_kmh = {v_goal} }} }} }}, 60.0, function(p, out)
    slow_watch(p, out)
    out.v_max = math.max(out.v_max or 0.0, p.V * 3.6)
    out.up, out.down = math.max(out.up or 0.0, p.h - 500.0), math.max(out.down or 0.0, 500.0 - p.h)
    if p.t < {at_s} + 1.5 then return end
    if dir * (p.theta - ext) > 0.0 then
        ext = p.theta
    elseif dir * (ext - p.theta) > 1.0 then
        dir, ext, turns = -dir, p.theta, turns + 1
    end
    out.turns = turns
end)
"""
    )


@_CELLS
def test_a_stop_during_the_start(cells: float) -> None:
    """He sheds the run at once: one sweep of the nose up, one down, and comes to rest."""
    res = _reversed_start(cells, 0.0)
    assert res["v_max"] < 82.0, res
    assert res["nose_rate"] < 6.5, res
    assert max(res["up"], res["down"]) < 3.0, res
    assert res["turns"] == 1, res
    assert res["v_min"] > -2.0, res
    assert max(res["1_tq"], res["2_tq"]) < 94.5, res
    assert abs(res["2_v"]) < 0.5, res


@pytest.mark.parametrize("at_s", [4.0, 5.0, 6.0, 7.0, 8.0, 9.5, 13.0, 15.0])
def test_a_stop_early_or_late_in_the_start_never_runs_backward(at_s: float) -> None:
    """Shedding the run must not carry the plan past its goal."""
    res = _reversed_start(1.0, 0.0, at_s)
    assert res["v_min"] > -2.0, res
    assert res["nose_rate"] < 6.5, res
    assert abs(res["2_v"]) < 0.5, res


@_CELLS
def test_a_lower_speed_during_the_start_ends_on_it(cells: float) -> None:
    res = _reversed_start(cells, 60.0)
    assert res["v_max"] < 82.0, res
    assert res["nose_hi"] < 10.0, res
    assert res["turns"] == 1, res
    assert res["2_v"] == pytest.approx(60.0, abs=0.5), res


@_CELLS
@pytest.mark.parametrize(
    ("v_kmh", "first"),
    [
        (0.0, "{ turn_by = 90.0 }"),
        (0.0, "{ turn_by = -90.0 }"),
        (60.0, "{ turn_by = 150.0 }"),
        (0.0, '{ alt_m = 540.0, alt_ref = "agl" }'),
        (60.0, '{ alt_m = 700.0, alt_ref = "agl" }'),
    ],
)
def test_the_start_in_a_turn_or_a_climb(v_kmh: float, first: str, cells: float) -> None:
    res = _start(
        cells,
        f"slowly({v_kmh})",
        f"{{ {{ 1.0, {first} }}, {{ 5.0, {{ ias_kmh = 100.0 }} }} }}",
        80.0,
    )
    assert res["t97"] < 30.0, res
    assert max(res["1_pedal"], res["2_pedal"]) < 0.85, res
    assert res["2_bank"] < 33.0, res


@_CELLS
def test_the_start_at_10_metres_keeps_the_height(cells: float) -> None:
    res = _start(
        cells,
        "(function() local o = slowly(0.0) o.h_m = 10.0 return o end)()",
        '{ { 1.0, { alt_m = 10.0, alt_ref = "agl" } }, { 2.0, { ias_kmh = 100.0 } } }',
    )
    assert res["down"] < 1.0, res
    assert res["t97"] < 20.0, res


# ---- Slowing down, the mirror of the start.


def _slow(
    cells: float, v0: float, v1: float, seconds: float = 45.0
) -> dict[str, float]:
    return _fly(
        f"fly_legs({cells}, slowly({v0}), {{ {{ 1.0, {{ ias_kmh = {v1} }} }} }}, {seconds},"
        " slow_watch)\n"
    )


_HEIGHT_MISS = pytest.mark.xfail(
    strict=True, reason="3.2 m of sink with a lift cell 1.5 times the true one"
)


@pytest.mark.parametrize(
    ("v_kmh", "cells"),
    [
        *((v, c) for v in (50.0, 100.0, 150.0) for c in (0.7, 1.0)),
        (50.0, 1.5),
        (100.0, 1.5),
        pytest.param(150.0, 1.5, marks=_HEIGHT_MISS),
    ],
)
def test_slowing_to_the_hover_holds_the_height(v_kmh: float, cells: float) -> None:
    assert _slow(cells, v_kmh, 0.0)["1_dh"] < 3.0


@_CELLS
@pytest.mark.parametrize(
    ("v_kmh", "t_stop"), [(50.0, 12.0), (100.0, 16.0), (150.0, 21.0)]
)
def test_slowing_to_the_hover(v_kmh: float, t_stop: float, cells: float) -> None:
    res = _slow(cells, v_kmh, 0.0)
    assert 12.0 < res["nose_hi"] < 18.0, res
    assert res["t_stop"] < t_stop, res
    assert res["v_min"] > -2.0, res
    assert res["1_tq"] < 94.5, res
    assert res["1_pedal"] < 0.85, res
    assert res["c_min"] > 0.1, res
    assert abs(res["1_v"]) < 0.5, res


@_CELLS
def test_slowing_between_speeds_ends_on_the_new_one(cells: float) -> None:
    for v0, v1 in ((150.0, 100.0), (100.0, 60.0)):
        res = _slow(cells, v0, v1)
        assert res["nose_hi"] < 16.0, res
        assert res["v_min"] > v1 - 2.0, res
        assert res["1_v"] == pytest.approx(v1, abs=0.5), res


@_CELLS
def test_a_small_slowing_stays_gentle(cells: float) -> None:
    assert _slow(cells, 20.0, 0.0)["nose_hi"] < 8.0


@pytest.mark.parametrize("v_kmh", [150.0, 175.0])
@pytest.mark.parametrize("slope", [0.2, 0.35])
def test_the_ground_slows_him_no_more_gently_than_the_routine(
    v_kmh: float, slope: float
) -> None:
    rate: list[float] = []
    for change in ("nil", "function(c) c.slow_run_accel_mps2 = nil end"):
        res = _fly(
            f"""
local change, P = {change}, profile_at(1.0)
if change ~= nil then change(P.one_law) end
local o = slowly({v_kmh})
o.h_m = 40.0
o.ground = function(x) return math.max(0.0, math.min(400.0, (x - 900.0) * {slope})) end
local rate, frames = 0.0, 0
local r = T.run_case(L, S, P, o, function(st)
    return flight_control.law_apply_goal(st, {{ alt_m = 40.0, alt_ref = "agl", ias_kmh = {v_kmh} }},
        LIMITS, P)
end, 40.0, function(_, state)
    if state.ground_slowing then
        frames, rate = frames + 1, math.max(rate, -state.ref_spd.v)
    end
end)
print("frames " .. frames)
print("rate " .. rate)
print("handback " .. tostring(r.handback))
"""
        )
        assert res["frames"] > 50, res
        rate.append(res["rate"])
    assert rate[0] >= rate[1] - 1e-6, rate


@_CELLS
def test_speeding_up_again_halfway_down(cells: float) -> None:
    """ "Speed 0" from 150, "speed 100" near 60 km/h."""
    res = _fly(
        f"fly_legs({cells}, slowly(150.0), {{ {{ 1.0, {{ ias_kmh = 0.0 }} }},"
        " { 12.5, { ias_kmh = 100.0 } } }, 60.0, slow_watch)\n"
    )
    assert res["v_min"] > 20.0, res
    assert max(res["1_tq"], res["2_tq"]) < 94.5, res
    assert max(res["1_nose"], res["2_nose"]) < 20.0, res
    assert res["2_v"] == pytest.approx(100.0, abs=0.5), res


@_CELLS
@pytest.mark.parametrize(
    "order",
    [
        "{ turn_by = 90.0 }",
        "{ turn_by = -90.0 }",
        '{ alt_m = 550.0, alt_ref = "agl" }',
        '{ alt_m = 450.0, alt_ref = "agl" }',
    ],
)
def test_a_turn_or_a_height_while_slowing(order: str, cells: float) -> None:
    res = _fly(
        f"fly_legs({cells}, slowly(150.0), {{ {{ 1.0, {{ ias_kmh = 0.0 }} }}, {{ 10.0, {order} }} }},"
        " 70.0, slow_watch)\n"
    )
    assert res["v_min"] > -2.0, res
    assert res["nose_hi"] < 20.0, res
    assert res["2_tq"] < 94.5, res
    assert res["2_pedal"] < 0.9, res
    assert abs(res["2_v"]) < 0.5, res


def test_the_speed_for_a_sink_is_the_sink_bound_read_backwards() -> None:
    res = _fly(
        """
local P = profile_at(1.0)
P.one_law.vrs_speed_source = nil
P.routine_descent_rate_mps = 7.5
for _, v in ipairs({ 10, 49, 51, 79 }) do
    print("v" .. v .. " " .. L.speed_for_sink(-L.height_plan_row(v, LIMITS, P).v_lo, LIMITS, P))
end
print("rest " .. L.speed_for_sink(-L.height_plan_row(0, LIMITS, P).v_lo, LIMITS, P))
print("full " .. L.speed_for_sink(12.0, LIMITS, P))
print("handback nil")
"""
    )
    assert res == pytest.approx(
        {"v10": 10.0, "v49": 49.0, "v51": 51.0, "v79": 79.0, "rest": 0.0, "full": 80.0}
    )


# ---- The descent, and a slower speed ordered on the way down.

_RATES = pytest.mark.parametrize("rate", [7.5, 10.0])
#: The lift a sink gives back: 0.23 as flown down at 100 km/h, 0.42 as in the flown climb.
_PER_VS = pytest.mark.parametrize("per_vs", [0.23, 0.42])
_DOWN_TO_50 = '{ alt_m = 50.0, alt_ref = "agl" }'


def _descend(
    v_kmh: float,
    legs: str,
    rate: float = 7.5,
    cells: float = 1.0,
    per_vs: float = 0.42,
    *,
    seconds: float = 65.0,
    waits: bool = True,
    kick_mps: float = 0.0,
) -> dict[str, float]:
    """`legs` from level flight at 500 m, sinking by up to `rate`. `over` the fastest sink over the
    law's own slow limits; `sink40` the fastest under 40 km/h, where the hand-back counts it;
    `low` the lowest height; `back` how often the nose turned by over 1 degree; `t_stop` the last
    time over 3 km/h and `t_v` the last time 3 km/h off the end speed; `rise` the most he gained
    over his slowest. `kick_mps`: a gust of sink
    every 3 s."""
    return _fly(
        f"""
local o = slowly({v_kmh})
o.lift_per_vs = {per_vs}
local gust, dir, ext, flown, slowest = 3.0, 0, nil, {{}}, 1e9
fly_legs({cells}, o, {legs}, {seconds}, function(p, out)
    local v = T.ground_speeds(p) * 3.6
    if p.t > gust and p.t < 30.0 then gust, p.w = gust + 3.0, p.w - {kick_mps} end
    if v < 40.0 then out.sink40 = math.max(out.sink40 or 0.0, -p.w) end
    if v < 50.0 then
        local tight, full = LIMITS.vrs_tight_max_descent_mps, LIMITS.vrs_max_descent_mps
        out.over = math.max(out.over or -99.0, -p.w - tight - (full - tight) * math.max(v, 0.0) / 50.0)
    end
    out.low, out.w_lo = math.min(out.low or 1e9, p.h), math.min(out.w_lo or 0.0, p.w)
    if v > 3.0 then out.t_stop = p.t end
    slowest = math.min(slowest, v)
    out.rise = math.max(out.rise or 0.0, v - slowest)
    ext = ext or p.theta
    if (p.theta - ext) * dir > 0.0 then
        ext = p.theta
    elseif math.abs(p.theta - ext) > 1.0 then
        dir, ext, out.back = p.theta > ext and 1 or -1, p.theta, (out.back or -1) + 1
    end
    flown[#flown + 1] = {{ p.t, v }}
    out.t_v = nil
    if p.t > {seconds} - 0.05 then
        for _, x in ipairs(flown) do
            if math.abs(x[2] - v) > 3.0 then out.t_v = x[1] end
        end
    end
end, function(c, profile)
    profile.routine_descent_rate_mps = {rate}
    if {str(not waits).lower()} then c.sink_speed_tol_mps = nil end
end)
"""
    )


_STOP_AT_20 = f"{{ {{ 1.0, {_DOWN_TO_50} }}, {{ 20.0, {{ ias_kmh = 0.0 }} }} }}"


@_CELLS
@_SPEEDS
@_PER_VS
@_RATES
def test_a_stop_in_a_descent_keeps_the_slow_limits(
    v_kmh: float, cells: float, per_vs: float, rate: float
) -> None:
    """Under 50 km/h the sink stays inside the limits by speed; he hands back at 4.5 m/s."""
    res = _descend(v_kmh, _STOP_AT_20, rate, cells, per_vs)
    assert res["w_lo"] < (-7.3 if rate < 10.0 or per_vs > 0.3 else -9.8), res
    assert res["over"] < 0.3, res
    assert res["sink40"] < 2.5, res
    assert res["t_stop"] - 20.0 < 26.0, res
    assert res["back"] <= 6, res
    assert abs(res["2_v"]) < 0.5, res


@_CELLS
@_PER_VS
@_RATES
def test_a_descent_ordered_in_a_slowing_waits(
    cells: float, per_vs: float, rate: float
) -> None:
    legs = '{ { 1.0, { ias_kmh = 0.0 } }, { 7.0, { alt_m = 450.0, alt_ref = "agl" } } }'
    res = _descend(150.0, legs, rate, cells, per_vs, seconds=80.0)
    assert res["over"] < 0.3, res
    assert res["t_stop"] - 1.0 < 23.0, res
    assert res["low"] > 449.0, res


@_SPEEDS
@_PER_VS
@_RATES
def test_a_slower_speed_in_a_descent(v_kmh: float, per_vs: float, rate: float) -> None:
    legs = f"{{ {{ 1.0, {_DOWN_TO_50} }}, {{ 16.0, {{ ias_kmh = 60.0 }} }} }}"
    res = _descend(v_kmh, legs, rate, per_vs=per_vs)
    assert res["t_v"] - 16.0 < 14.0, res
    assert res["2_v"] == pytest.approx(60.0, abs=0.5), res


@pytest.mark.parametrize(
    ("v_kmh", "legs"),
    [
        (150.0, "{ { 1.0, { ias_kmh = 0.0 } } }"),
        (100.0, "{ { 1.0, { ias_kmh = 0.0 } } }"),
        (50.0, "{ { 1.0, { ias_kmh = 0.0 } } }"),
        (0.0, "{ { 1.0, { ias_kmh = 100.0 } }, { 10.8, { ias_kmh = 0.0 } } }"),
        (60.0, f"{{ {{ 1.0, {_DOWN_TO_50} }}, {{ 15.0, {{ ias_kmh = 100.0 }} }} }}"),
        (100.0, "{ { 1.0, { ias_kmh = 0.0 } }, { 2.0, { turn_by = 90.0 } } }"),
    ],
    ids=["stop150", "stop100", "stop50", "stop_in_start", "faster", "turn"],
)
@pytest.mark.parametrize("kick_mps", [0.0, 1.0])
def test_the_wait_for_the_sink_leaves_the_rest_alone(
    v_kmh: float, legs: str, kick_mps: float
) -> None:
    """Level stops, also in gusts of sink, a stop in the start and a speed-up in a descent."""
    waiting = _descend(v_kmh, legs, cells=1.5, kick_mps=kick_mps)
    before = _descend(v_kmh, legs, cells=1.5, kick_mps=kick_mps, waits=False)
    assert waiting["t_stop"] == pytest.approx(before["t_stop"], abs=0.1)
    assert waiting["t_v"] == pytest.approx(before["t_v"], abs=0.1)
    assert waiting["low"] == pytest.approx(before["low"], abs=0.1)
    assert waiting["back"] == before["back"]


@pytest.mark.parametrize("v_kmh", [40.0, 60.0])
def test_a_gust_of_sink_holds_the_speed_and_never_raises_it(v_kmh: float) -> None:
    res = _descend(v_kmh, "{ { 1.0, { ias_kmh = 0.0 } } }", kick_mps=3.0)
    assert res["rise"] < 2.0, res
    assert abs(res["1_v"]) < 0.5, res


@_CELLS
@_SPEEDS
@_PER_VS
def test_the_level_off_from_10_mps(v_kmh: float, cells: float, per_vs: float) -> None:
    res = _descend(
        v_kmh,
        f"{{ {{ 1.0, {_DOWN_TO_50} }} }}",
        10.0,
        cells,
        per_vs,
        seconds=90.0,
    )
    assert res["w_lo"] < -7.5, res
    assert 49.0 < res["low"] < 51.0, res


# ---- Speed before climb.

_CLIMB = '{ alt_m = 552.0, alt_ref = "agl" }'
_SPEED = "{ ias_kmh = 100.0 }"


def _climb_and_speed(
    cells: float, tq: float, first: str, second: str, change: str = "nil"
) -> dict[str, float]:
    """Both orders 2 s apart from a hover that needs `tq` %. `t60` from the speed order, `ripple`
    the torque's swing up to 90 km/h, `back` how often the nose turned by over 1 degree."""
    t_speed = 1.0 if first == _SPEED else 3.0
    return _fly(
        f"""
local hi, lo, dir, ext, turns = 0.0, 999.0, -1, 0.0, 0
fly_legs({cells}, hover_at({tq}), {{ {{ 1.0, {first} }}, {{ 3.0, {second} }} }}, 60.0, function(p, out)
    local v, dh = p.V * 3.6, p.h - 500.0
    if v > 60.0 then out.t60 = out.t60 or p.t - {t_speed} end
    if v > 60.0 then out.h60 = out.h60 or dh end
    out.w_min = math.min(out.w_min or 99.0, p.w or 0.0)
    out.down = math.max(out.down or 0.0, -dh)
    if v > 20.0 and not out.t90 then hi, lo = math.max(hi, p.torque.now), math.min(lo, p.torque.now) end
    if v > 90.0 then out.t90 = out.t90 or p.t end
    if not out.t90 then
        if dir * (p.theta - ext) > 0.0 then
            ext = p.theta
        elseif dir * (ext - p.theta) > 1.0 then
            dir, ext, turns = -dir, p.theta, turns + 1
        end
    end
    out.ripple, out.back, out.h_end = hi - lo, turns, dh
end, {change})
"""
    )


@_CELLS
@pytest.mark.parametrize("tq", [87.5, 92.0])
@pytest.mark.parametrize(("first", "second"), [(_CLIMB, _SPEED), (_SPEED, _CLIMB)])
def test_speed_before_climb_is_steady(
    first: str, second: str, tq: float, cells: float
) -> None:
    res = _climb_and_speed(cells, tq, first, second)
    assert res["w_min"] > -0.3, res
    assert res["down"] < 0.5, res
    assert res["ripple"] < 1.0, res
    assert res["back"] <= 3, res
    assert max(res["1_tq"], res["2_tq"]) < 94.5, res
    assert res["2_v"] == pytest.approx(100.0, abs=0.5), res
    assert res["h_end"] == pytest.approx(52.0, abs=1.0), res


@_CELLS
@pytest.mark.parametrize(("first", "second"), [(_CLIMB, _SPEED), (_SPEED, _CLIMB)])
@pytest.mark.parametrize(
    "tq",
    [
        87.5,
        pytest.param(
            92.0,
            marks=pytest.mark.xfail(
                strict=True, reason="16 to 19 s: 1.5 % of torque is left"
            ),
        ),
    ],
)
def test_speed_before_climb_reaches_60(
    first: str, second: str, tq: float, cells: float
) -> None:
    assert _climb_and_speed(cells, tq, first, second)["t60"] < 12.0


def test_a_hover_short_of_torque_gains_most_from_speed_first() -> None:
    off = "function(c) c.speed_first_climb_mps = nil end"
    with_it = _climb_and_speed(1.0, 92.0, _CLIMB, _SPEED)["t60"]
    assert with_it < _climb_and_speed(1.0, 92.0, _CLIMB, _SPEED, off)["t60"] - 10.0


@_CELLS
@pytest.mark.parametrize("slope", [0.05, 0.1, 0.2])
def test_the_grounds_climb_is_not_given_up_for_speed(
    slope: float, cells: float
) -> None:
    """ "Speed 100" from a hover at 10 m over ground that rises ahead: the same clearance with and
    without the rule."""
    low: list[float] = []
    for value in ("1.0", "nil"):
        res = _fly(
            f"""
local P = profile_at({cells})
P.one_law.speed_first_climb_mps = {value}
local o = hover_at(87.5)
o.h_m = 10.0
o.ground = function(x) return math.max(0.0, math.min(150.0, (x - 20.0) * {slope})) end
local low = 1e9
local r = T.run_case(L, S, P, o, function(st)
    return flight_control.law_apply_goal(st, {{ alt_m = 10.0, alt_ref = "agl", ias_kmh = 100.0 }},
        LIMITS, P)
end, 40.0, function(p) low = math.min(low, p.h - o.ground(p.x or 0.0)) end)
print("low " .. low)
print("handback " .. tostring(r.handback))
"""
        )
        low.append(res["low"])
    assert low[0] >= low[1] - 0.05, low


# ---- Rising ground ahead.

_NO_LOOK_AHEAD = "function(c) c.best_climb_kmh, c.ground_speed_ahead_s = 120.0, nil end"
# The law before the brisk start, the clearance to keep.
_NO_START = (
    "function(c) c.best_climb_kmh, c.ground_speed_ahead_s = 120.0, nil"
    " c.run_out_accel_mps2, c.hover_out_accel_mps2, c.lead_speed_mps = nil, nil, 3.0 end"
)


def _over_ground(
    opts: str,
    rise: tuple[float, float, float],
    goal: str,
    h_m: float,
    change: str = "nil",
    cells: float = 1.0,
    seconds: float = 50.0,
    then: tuple[float, str] = (1e9, "{}"),
) -> dict[str, float]:
    """One order at 1 s, and `then` another, over ground that rises by `rise` = (slope, from m ahead, up to m). `low` the
    lowest clearance, `slow` the fastest the speed plan slowed while the ground held the speed,
    `slack_f` the least the speed gave while the ground had raised the height goal."""
    slope, start_m, top_m = rise
    return _fly(
        f"""
local change, P, o = {change}, profile_at({cells}), {opts}
if change ~= nil then change(P.one_law, P) end
local then_s = {then[0]}
o.h_m = {h_m}
o.ground = function(x) return math.max(0.0, math.min({top_m}, (x - {start_m}) * {slope})) end
local ordered, low, v_max, t60, t97, slow, slack_f, tq = false, 1e9, 0.0, 999.0, 999.0, 0.0, 1.0, 0.0
local r = T.run_case(L, S, P, o, nil, {seconds}, function(p, state)
    if not ordered and p.t >= 1.0 then
        ordered = true
        for k, x in pairs(flight_control.law_apply_goal(state, {goal}, LIMITS, P)) do state[k] = x end
    end
    if p.t >= then_s then
        then_s = 1e9
        for k, x in pairs(flight_control.law_apply_goal(state, {then[1]}, LIMITS, P)) do state[k] = x end
    end
    local v = T.ground_speeds(p) * 3.6
    low, v_max = math.min(low, p.h - o.ground(p.x)), math.max(v_max, v)
    tq = math.max(tq, p.torque.now)
    if v > 60.0 then t60 = math.min(t60, p.t - 1.0) end
    if v > 97.0 then t97 = math.min(t97, p.t - 1.0) end
    if state.ground_slowing then slow = math.max(slow, -state.ref_spd.v) end
    if ordered and state.plan_goal_h > state.alt_goal_m then slack_f = math.min(slack_f, state.slack.f) end
end)
local p = r.plant
print("low " .. low) print("v_max " .. v_max) print("t60 " .. t60) print("t97 " .. t97)
print("slow " .. slow) print("slack_f " .. slack_f) print("tq " .. tq)
print("v_end " .. T.ground_speeds(p) * 3.6) print("handback " .. tostring(r.handback))
"""
    )


def _agl(h_m: float, v_kmh: float = 100.0) -> str:
    return f'{{ ias_kmh = {v_kmh}, alt_m = {h_m}, alt_ref = "agl" }}'


@_SPEEDS
@_PER_VS
@_RATES
@pytest.mark.parametrize("rise", [(0.2, 500.0, 300.0), (0.2, 1000.0, 300.0)])
def test_a_stop_in_a_descent_toward_rising_ground(
    rise: tuple[float, float, float], rate: float, per_vs: float, v_kmh: float
) -> None:
    """ "Speed 0" 8 s into a descent from 200 to 50 m."""
    res = _over_ground(
        f"(function() local o = slowly({v_kmh}) o.lift_per_vs = {per_vs} return o end)()",
        rise,
        _DOWN_TO_50,
        200.0,
        f"function(_, profile) profile.routine_descent_rate_mps = {rate} end",
        seconds=80.0,
        then=(9.0, "{ ias_kmh = 0.0 }"),
    )
    assert res["low"] > 49.0, res
    assert res["tq"] < 94.5, res
    assert abs(res["v_end"]) < 0.5, res


_PLAIN = [
    (0.2, 60.0, 1e9),
    (0.2, 20.0, 1e9),
    (0.2, 150.0, 1e9),
    (0.1, 60.0, 1e9),
    (0.35, 60.0, 1e9),
]
_RIDGES = [(0.2, 60.0, 30.0), (0.3, 150.0, 45.0)]


# A rise from 20 m ahead is under him before the ground is read well.
_NEAR_RISE_MISS = {
    (15.0, 1.0): "3.1 m under the clearance without the start, 3 allowed",
    (50.0, 0.7): "44.0 m",
    (50.0, 1.0): "43.9 m",
    (50.0, 1.5): "43.9 m",
}


@pytest.mark.parametrize(
    ("rise", "h_m", "cells"),
    [
        pytest.param(
            rise,
            h_m,
            cells,
            marks=[pytest.mark.xfail(strict=True, reason=_NEAR_RISE_MISS[h_m, cells])]
            if rise == _PLAIN[1] and (h_m, cells) in _NEAR_RISE_MISS
            else [],
        )
        for rise in (*_PLAIN, *_RIDGES)
        for h_m in (15.0, 50.0)
        for cells in (0.7, 1.0, 1.5)
    ],
)
def test_the_start_keeps_its_clearance_over_rising_ground(
    rise: tuple[float, float, float], h_m: float, cells: float
) -> None:
    res = _over_ground("slowly(0.0)", rise, _agl(h_m), h_m, cells=cells)
    before = _over_ground("slowly(0.0)", rise, _agl(h_m), h_m, _NO_START, cells)
    # Nothing is read under 11 km/h, so a rise that starts at 20 m costs up to 3 m.
    assert res["low"] >= before["low"] - (3.0 if rise[1] == 20.0 else 0.1), (
        res,
        before,
    )
    assert res["tq"] < 94.5, res
    if rise in _PLAIN:
        assert res["low"] > h_m - 5.0, res
    if rise[0] == 0.35:
        assert res["v_max"] < 72.0, res
        assert res["v_end"] == pytest.approx(70.0, abs=0.5), res


def _short(
    rise: tuple[float, float, float], tq: float = 92.0, change: str = "nil"
) -> dict[str, float]:
    """ "Speed 100" from 15 m, out of a hover that needs `tq` % of torque."""
    return _over_ground(
        f"hover_at({tq})", rise, _agl(15.0), 15.0, change, seconds=120.0
    )


_RIDGE_MISS = pytest.mark.xfail(
    strict=True, reason="5.1 m, 7.5 without the start's values"
)


@pytest.mark.parametrize(
    "rise", [*_PLAIN[:4], pytest.param(_RIDGES[0], marks=_RIDGE_MISS), _RIDGES[1]]
)
def test_short_of_torque_he_keeps_his_clearance_over_rising_ground(
    rise: tuple[float, float, float],
) -> None:
    res, before = _short(rise), _short(rise, change=_NO_START)
    assert res["low"] >= before["low"] - (3.0 if rise[1] == 20.0 else 0.1), (
        res,
        before,
    )
    assert rise in _RIDGES or res["low"] > 10.0, res


@pytest.mark.parametrize(
    ("slope", "clear_m", "t60_s"),
    [(0.25, 10.0, 25.0), (0.3, 10.0, 30.0), (0.35, 5.0, 30.0)],
)
def test_short_of_torque_he_does_not_hang_in_front_of_a_slope(
    slope: float, clear_m: float, t60_s: float
) -> None:
    """Speed is what frees the climb: with the ground read at a speed he cannot reach, its need
    took all the lift and he crept into it at 13 km/h."""
    res = _short((slope, 60.0, 1e9))
    assert res["low"] > clear_m, res
    assert res["t60"] < t60_s, res


@pytest.mark.parametrize(
    ("slope", "clear_m"),
    [
        pytest.param(0.2, 10.0, marks=pytest.mark.xfail(strict=True, reason="4.2 m")),
        pytest.param(0.3, 0.0, marks=pytest.mark.xfail(strict=True, reason="-5.1 m")),
    ],
)
def test_a_hover_at_93_percent_clears_a_slope(slope: float, clear_m: float) -> None:
    """The accepted limit of so heavy an aircraft (U17)."""
    assert _short((slope, 60.0, 1e9), 93.0)["low"] > clear_m


@pytest.mark.parametrize("slope", [0.2, 0.3])
def test_a_hover_at_93_percent_does_not_hang_either(slope: float) -> None:
    assert _short((slope, 60.0, 1e9), 93.0)["t60"] < 70.0


@_CELLS
@pytest.mark.parametrize("h_m", [15.0, 50.0])
def test_over_flat_ground_the_start_is_the_same(h_m: float, cells: float) -> None:
    flat = (0.0, 0.0, 0.0)
    res = _over_ground("slowly(0.0)", flat, _agl(h_m), h_m, cells=cells)
    assert res == pytest.approx(
        _over_ground("slowly(0.0)", flat, _agl(h_m), h_m, _NO_LOOK_AHEAD, cells),
        abs=0.1,
    )
    assert res["t97"] < 16.5, res


def test_the_ground_slows_him_firmly() -> None:
    """The ground's own pace alone slows him at 1.5 m/s^2 here."""
    res = _over_ground("slowly(150.0)", (0.35, 300.0, 1e9), _agl(50.0, 150.0), 50.0)
    assert res["slow"] > 2.2, res
    assert res["low"] > 49.0, res


@_CELLS
def test_the_end_of_the_slowing_is_firm(cells: float) -> None:
    """From 20 km/h the end's value sets the nose and the time: 0.5 m/s^2 gives 4.4 deg and 10.5 s.
    Over about 1.2 the jerk limit does."""
    res = _slow(cells, 20.0, 0.0)
    assert res["nose_hi"] > 6.0, res
    assert res["t_stop"] < 8.5, res


@pytest.mark.parametrize("look", ["nil", "12.0"])
def test_a_goal_the_ground_has_raised_gives_no_speed_away(look: str) -> None:
    """A sea-level goal of 20 m from 46 m: the floor over the ground is the height flown, so the
    climb is the ground's and the speed gives as ever."""
    change = f"function(c) c.ground_speed_ahead_s = {look} end"
    goal = '{ ias_kmh = 100.0, alt_m = 20.0, alt_ref = "baro" }'
    res = _over_ground(
        "hover_at(87.5)", (0.05, 60.0, 40.0), goal, 46.0, change, seconds=15.0
    )
    assert res["slack_f"] > 0.95, res


@pytest.mark.parametrize("ref", ["baro", "agl"])
@pytest.mark.parametrize("top_m", [45.0, 55.0])
def test_the_climb_to_a_goal_over_the_ridge_is_partly_the_grounds(
    top_m: float, ref: str
) -> None:
    """With rising ground slowing him as of old (120 km/h, read at the speed flown), where alone the
    rule could cost clearance: under either goal he keeps what he has without it."""
    goal = f'{{ ias_kmh = 100.0, alt_m = 60.0, alt_ref = "{ref}" }}'
    rule_off = _NO_LOOK_AHEAD.replace(" end", " c.speed_first_climb_mps = nil end")
    res = _over_ground("slowly(0.0)", (0.3, 150.0, top_m), goal, 15.0, _NO_LOOK_AHEAD)
    before = _over_ground("slowly(0.0)", (0.3, 150.0, top_m), goal, 15.0, rule_off)
    assert res["low"] >= before["low"] - 0.5, (res, before)


_NO_FIRM_SLOWING = "function(c) c.slow_run_accel_mps2 = nil end"
_ROUTINE = (
    "function(c) c.run_out_accel_mps2, c.hover_out_accel_mps2 = nil, nil"
    " c.slow_run_accel_mps2, c.lead_speed_mps = nil, 3.0 end"
)


@pytest.mark.parametrize(
    ("v_kmh", "goal"),
    [
        (0.0, "{ turn_by = -30.0 }"),
        (100.0, "{ turn_by = 120.0 }"),
        (100.0, '{ alt_m = 550.0, alt_ref = "agl" }'),
        (120.0, "{ ias_kmh = 150.0 }"),
    ],
)
def test_the_start_and_the_slowing_change_nothing_else(v_kmh: float, goal: str) -> None:
    """Turns, climbs, and a speed-up from 120 km/h."""
    _same_as_routine(v_kmh, goal, "nil")


@pytest.mark.parametrize(("v_kmh", "goal_kmh"), [(150.0, 100.0), (80.0, 0.0)])
def test_the_start_alone_does_not_change_slowing(v_kmh: float, goal_kmh: float) -> None:
    _same_as_routine(v_kmh, f"{{ ias_kmh = {goal_kmh} }}", _NO_FIRM_SLOWING)


def _same_as_routine(v_kmh: float, goal: str, change: str) -> None:
    legs = f"{{ {{ 1.0, {goal} }} }}"
    brisk = _start(1.0, f"slowly({v_kmh})", legs, change=change)
    assert brisk == pytest.approx(
        _start(1.0, f"slowly({v_kmh})", legs, change=_ROUTINE), abs=0.01
    )
