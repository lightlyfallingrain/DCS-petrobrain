"""The Gazelle's shipped Mode 1 values (BL-22): the mapping and gauges through the real
`flight_control.configure`, and the real law in closed loop against the toy plant
(`one_law_toy.lua`) with the wire limits read from body-layer's generated defaults.

DCS World video game add-on; nothing here controls real hardware.

Finds gross faults only: the plant is built from the probe flight's rough fits, so no value is
tuned to it. The yaw plant's numbers are not measured at all.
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
        "max_turn_bank_deg": 20.0,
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
#: m/s^2, each per 1.0 of command; the damping the probe fitted goes in as `settle` (the toy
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
PITCH, LIFT = 155.0, 4.0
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
        true_gp_table = {{ {{ 0.0, PITCH }}, {{ 999.0, PITCH }} }}, true_gr_table = ROLL,
        true_lift_cell = LIFT, settle = {{ d_p = -3.5, h_p = 0.0, d_r = -2.5, h_r = 0.0 }},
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
    assert res["bank"] < 25.0, res
    assert res["dh"] < 10.0, res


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
    assert res["bank"] < 25.0, res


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
