"""BL-22: the Mode 1 mechanisms the Gazelle needs and no other aircraft has, run on a fixture
aircraft (the Mi-24P's profile with the optional fields added), not on the Gazelle's own values.
DCS World video game add-on."""

from __future__ import annotations

from itertools import groupby, pairwise

import pytest
import test_flight_control_lua as fc

#: Needle argument to percent: 387 rotor rpm and 43500 turbine rpm are 100 %
#: (`research/2026-12-30-bl22-gazelle-gauge-table.md`).
_ROTOR_POINTS = (
    (0.096, 0.0),
    (0.570, 262.0 / 3.87),
    (0.748, 361.05 / 3.87),
    (0.802, 100.0),
    (0.904, 450.0 / 3.87),
)
_ENGINE_POINTS = (
    (0.095, 0.0),
    (0.748, 40000.0 / 435.0),
    (0.802, 100.0),
    (0.909, 50000.0 / 435.0),
)


def _lua_points(points: tuple[tuple[float, float], ...]) -> str:
    return "{ " + ", ".join(f"{{ {a!r}, {v!r} }}" for a, v in points) + " }"


#: `BASE` is a fresh Mi-24P aircraft profile with one engine and table dials; `ARGS` answers its
#: cockpit arguments and `READS` counts them.
_FIXTURE = f"""
local BASE = dofile("{fc._MI24P_PROFILE_LUA.as_posix()}")
local ax = BASE.mode1_axes
ax.engine_rpm_args = {{ left = 135 }}
ax.rotor_rpm_arg = 52
ax.rpm_arg_scale_max_pct = nil
ax.rotor_rpm_table = {_lua_points(_ROTOR_POINTS)}
ax.engine_rpm_table = {_lua_points(_ENGINE_POINTS)}
ARGS = {{ [52] = 0.802, [135] = 0.802 }}
READS = {{}}
local harness_device = GetDevice
function GetDevice(id)
    local dev = harness_device(id)
    local read = dev.get_argument_value
    dev.get_argument_value = function(self, arg)
        READS[arg] = (READS[arg] or 0) + 1
        if ARGS[arg] ~= nil then return ARGS[arg] end
        return read(self, arg)
    end
    return dev
end
"""

_TAKE = """
ap_parked = false
ap_seat = "pilot"
pilot_args.collective = 0.3
"""


class TestOneEngineAndTableDials:
    @pytest.mark.parametrize(
        ("reader", "arg", "points"),
        [
            ("read_rotor_rpm_pct", 52, _ROTOR_POINTS),
            ("read_engine_rpm_pct", 135, _ENGINE_POINTS),
        ],
    )
    def test_dial_points_midpoints_and_ends(
        self, reader: str, arg: int, points: tuple[tuple[float, float], ...]
    ) -> None:
        cases = [*points, (0.0, points[0][1]), (1.0, points[-1][1])]
        cases += [
            ((a0 + a1) / 2.0, (v0 + v1) / 2.0)
            for (a0, v0), (a1, v1) in pairwise(points)
        ]
        driver = _FIXTURE + "flight_control.configure(BASE)\n"
        for raw, _ in cases:
            driver += (
                f"ARGS[{arg}] = {raw!r}\n"
                f'print(string.format("%.6f", (flight_control.{reader}())))\n'
            )
        out = fc._run(driver)
        assert [float(v) for v in out] == pytest.approx([v for _, v in cases], abs=1e-5)

    def test_a_bad_read_is_invalid(self) -> None:
        out = fc._run(
            _FIXTURE
            + "flight_control.configure(BASE)\n"
            + "for _, v in ipairs({ 0/0, 1/0, 'x' }) do\n"
            + "    ARGS[52], ARGS[135] = v, v\n"
            + "    print(select(2, flight_control.read_rotor_rpm_pct()),"
            " select(2, flight_control.read_engine_rpm_pct()))\n" + "end\n"
        )
        assert out == ["false\tfalse"] * 3

    def test_one_engine_takes_and_flies(self) -> None:
        out = fc._run(
            _FIXTURE
            + _TAKE
            + "flight_control.configure(BASE)\n"
            + "print(flight_control.request_take(1, 0.0))\n"
            + "flight_control.run_flight_control(0.1)\n"
            + "print(flight_control.mode_info().mode)\n"
        )
        assert out == ["pending", "active"]

    @pytest.mark.parametrize(
        "broken",
        [
            "ax.rotor_rpm_table = nil",
            "ax.engine_rpm_table = nil",
            "ax.engine_rpm_args = nil",
            "ax.rotor_rpm_table = { { 0.1, 0.0 } }",
            "ax.rotor_rpm_table = { { 0.5, 0.0 }, { 0.5, 100.0 } }",
            "ax.engine_rpm_table = { { 0.1, 0.0 }, { 0.8, 0/0 } }",
            "ax.engine_rpm_table = { { 0.1, 0.0 }, { 0.8 } }",
        ],
    )
    def test_an_incomplete_dial_switches_mode_1_off(self, broken: str) -> None:
        out = fc._run(
            _FIXTURE
            + _TAKE
            + broken
            + "\nflight_control.configure(BASE)\n"
            + "print(flight_control.request_take(1, 0.0).refused,"
            " flight_control.mode_info().refuse_cause)\n"
        )
        assert out == ["precondition\tno_aircraft"]

    def test_tables_do_not_outlive_their_aircraft(self) -> None:
        out = fc._run(
            _FIXTURE
            + "flight_control.configure(BASE)\n"
            + "flight_control.configure(nil)\n"
            + f'flight_control.configure(dofile("{fc._MI24P_PROFILE_LUA.as_posix()}"))\n'
            + "ARGS[42] = 0.73\n"
            + 'print(string.format("%.6f", (flight_control.read_rotor_rpm_pct())))\n'
        )
        assert float(out[0]) == pytest.approx(0.73 * 110.0)


_TORQUE_POINTS = (
    (0.085, 0.0),
    (0.253, 20.0),
    (0.746, 90.0),
    (0.826, 100.0),
    (0.908, 110.0),
)

#: The torque gauge and lamp on the fixture aircraft, and the torque line's keys on its gains.
_TORQUE = f"""
ax.torque_arg, ax.torque_lamp_arg = 16, 17
ax.torque_table = {_lua_points(_TORQUE_POINTS)}
local one = flight_profile.ACTIVE.one_law
one.tq_zero_pct, one.k_tq = 94.0, 0.04
one.tq_lamp_hold_s, one.tq_lamp_rate = 0.5, 0.1
ARGS[16], ARGS[17] = 0.5, 0.0
"""

#: Prints every flight-trace line of a run.
_TRACE = {
    "local FLIGHT_TRACE_ENABLED = flight_trace_ok and flight_trace_check == true": (
        "local FLIGHT_TRACE_ENABLED = true"
    ),
    "flight_trace_log(format_trace_line(": "print(format_trace_line(",
}

#: Flies `n` frames at 50 Hz after a take, calling `each(t)` before every one.
_FLY = """
flight_control.configure(BASE)
flight_control.request_take(1, 0.0)
local function fly(n, each)
    for i = 1, n do
        local t = i * 0.02
        if each then each(t) end
        flight_control.run_flight_control(t)
    end
end
"""


def _trace(lines: list[str]) -> list[dict[str, str]]:
    return [
        dict(token.split("=", 1) for token in line.split() if "=" in token)
        for line in lines
        if line.startswith("t=")
    ]


class TestTorqueLine:
    _LINE = """
local L, cfg = flight_law_one, flight_profile.ACTIVE.one_law
local function show(v) return v == nil and "nil" or string.format("%.6f", v) end
"""

    def _line(self, torque: str, lit: str, setup: str = _TORQUE) -> str:
        driver = _FIXTURE + setup + self._LINE
        return fc._run(driver + f"print(show(L.line_torque({torque}, {lit}, cfg)))\n")[
            0
        ]

    def test_no_line_without_its_keys(self) -> None:
        for lit in ("false", "true"):
            assert self._line("50.0", lit, setup="") == "nil"
            assert self._line("nil", lit, setup="") == "nil"

    @pytest.mark.parametrize(
        ("torque", "expected"),
        [
            ("94.0", 0.0),
            ("95.0", -0.04),
            ("90.0", 0.16),
            ("20.0", 0.4),
            ("200.0", -0.4),
        ],
    )
    def test_the_gauge_sets_the_rate_up_to_the_pace(
        self, torque: str, expected: float
    ) -> None:
        assert float(self._line(torque, "false")) == pytest.approx(expected)

    @pytest.mark.parametrize("torque", ["nil", "0/0", "1/0", "-1/0"])
    def test_a_missing_reading_allows_no_raise(self, torque: str) -> None:
        assert float(self._line(torque, "false")) == 0.0

    def test_the_lamp_overrules_a_low_gauge_and_keeps_a_faster_lowering(self) -> None:
        assert float(self._line("50.0", "true")) == pytest.approx(-0.1)
        assert float(self._line("nil", "true")) == pytest.approx(-0.1)
        assert float(self._line("99.0", "true")) == pytest.approx(-0.2)

    def test_it_bounds_the_raise_and_the_lift_available(self) -> None:
        out = fc._run(
            _FIXTURE
            + _TORQUE
            + self._LINE
            + """
local limits = { retreating_blade_stall_ias_kmh = 335.0 }
local inp = { rpm = 99.0, rpm_rate = 0.0, eng = 99.0, ias_kmh = 120.0, c = 0.5, torque = 94.0 }
local up, down, reason, lines, top = L.collective_rates(0.9, inp, limits, flight_profile.ACTIVE)
print(show(up), show(down), reason, show(L.collective_ceiling(inp.c, up, cfg, top)))
inp.torque = 30.0
up, down, reason = L.collective_rates(0.9, inp, limits, flight_profile.ACTIVE)
print(show(up), reason)
"""
        )
        assert out[0].split() == ["0.000000", "0.400000", "torque", "0.500000"]
        assert out[1].split() == ["0.400000", "pace"]

    def test_a_blinking_lamp_reads_as_one_steady_warning(self) -> None:
        """The module's blink: 0.25 s period, sampled at the estimator's rate. Lit from its first
        flash to the hold's end after its last, with no gap, and the line never lets go."""
        out = fc._run(
            _FIXTURE
            + _TORQUE
            + """
local sig, raw = flight_signals.new(), { torque_pct = 60.0 }
for i = 0, 149 do
    local t = i / 30.0
    local blinking = t >= 1.0 and t < 3.0
    raw.torque_lamp = blinking and (t % 0.25) < 0.125 and 1.0 or 0.0
    flight_signals.sample(sig, t, raw, one)
    print(string.format("%.4f", t), sig.tq_lit, string.format("%.3f",
        flight_law_one.line_torque(sig.torque, sig.tq_lit, one)))
end
"""
        )
        rows = [line.split() for line in out]
        lit = [float(t) for t, is_lit, _ in rows if is_lit == "true"]
        assert lit[0] == pytest.approx(1.0, abs=0.04)
        assert 3.3 <= lit[-1] <= 3.5
        assert len(lit) == round((lit[-1] - lit[0]) * 30.0) + 1
        for _, is_lit, line in rows[5:]:
            assert float(line) == pytest.approx(-0.1 if is_lit == "true" else 0.4)

    @pytest.mark.parametrize("gauge_error", [0.0, -10.0])
    def test_full_demand_settles_under_the_lamp_or_backs_off_without_hunting(
        self, gauge_error: float
    ) -> None:
        """The flown torque map (20 + 90 x collective argument, 0.2 s lag), the lamp from 95 %,
        and the collective pulled as fast as the line allows. A true gauge never lights the lamp;
        a gauge reading 10 % low is held by the lamp alone, lowering for the hold, not per blink."""
        out = fc._run(
            _FIXTURE
            + _TORQUE
            + f"""
local sig, c, torque, dt = flight_signals.new(), 0.0, 65.0, 1.0 / 30.0
for i = 0, 1799 do
    local t = i * dt
    torque = torque + (20.0 + 90.0 * (c + 1.0) / 2.0 - torque) * dt / 0.2
    local lamp = torque >= 95.0 and (torque >= 100.0 or (t % 0.25) < 0.125) and 1.0 or 0.0
    flight_signals.sample(sig, t, {{ torque_pct = torque + {gauge_error}, torque_lamp = lamp }}, one)
    local up = flight_law_one.line_torque(sig.torque, sig.tq_lit, one)
    c = math.min(1.0, c + up * dt)
    print(string.format("%.3f %.3f %.4f", torque, lamp, up))
end
"""
        )
        rows = [[float(v) for v in line.split()] for line in out]
        late = rows[300:]
        runs = [
            (down, len(list(rs))) for down, rs in groupby(late, lambda r: r[2] < 0.0)
        ]
        if gauge_error == 0.0:
            assert max(r[0] for r in rows) < 95.0
            assert late[-1][0] == pytest.approx(94.0, abs=0.1)
        else:
            assert max(r[0] for r in rows) < 100.0
            # Every lowering outlasts the blink: at least the hold, 0.5 s of steps.
            lowerings = [n for down, n in runs[1:-1] if down]
            assert lowerings and min(lowerings) >= 15


class TestTorqueInTheFrame:
    def test_trace_and_law_carry_the_gauge_and_the_lamp(self) -> None:
        out = fc._run(
            _FIXTURE
            + _TORQUE
            + _TAKE
            + _FLY
            + "fly(50, function(t) ARGS[17] = t > 0.5 and 1.0 or 0.0 end)\n",
            patches=_TRACE,
        )
        rows = _trace(out)
        assert rows[-1]["mode"] == "active"
        points = dict(_TORQUE_POINTS)
        expected = 20.0 + (0.5 - 0.253) / (0.746 - 0.253) * (points[0.746] - 20.0)
        assert float(rows[-1]["tq"]) == pytest.approx(expected, abs=1e-3)
        assert float(rows[-1]["tq_hat"]) == pytest.approx(expected, abs=1e-3)
        assert (rows[0]["tq_lit"], rows[-1]["tq_lit"]) == ("false", "true")
        assert float(rows[-1]["ol_line_tq"]) == pytest.approx(-0.1)
        assert rows[-1]["ol_lim"] == "torque"

    @pytest.mark.parametrize("bad", ["0/0", "1/0", "'x'", "0.0"])
    def test_a_dead_gauge_allows_no_raise(self, bad: str) -> None:
        """0.0 is off the dial (its zero mark is 0.085): a gauge that is not running."""
        out = fc._run(
            _FIXTURE + _TORQUE + f"ARGS[16] = {bad}\n" + _TAKE + _FLY + "fly(50)\n",
            patches=_TRACE,
        )
        last = _trace(out)[-1]
        assert last["tq"] == last["tq_hat"] == "nil"
        assert float(last["ol_line_tq"]) == 0.0
        assert float(last["ol_up"]) <= 0.0

    def test_an_aircraft_without_the_fields_reads_and_traces_nothing(self) -> None:
        out = fc._run(
            _FIXTURE + _TAKE + _FLY + "fly(50)\nprint('READS', READS[16], READS[17])\n",
            patches=_TRACE,
        )
        assert out[-1].split() == ["READS", "nil", "nil"]
        last = _trace(out)[-1]
        assert last["mode"] == "active"
        assert not {"tq", "tq_lamp", "tq_hat", "tq_lit", "ol_line_tq"} & last.keys()

    def test_a_gauge_without_a_usable_table_switches_mode_1_off(self) -> None:
        out = fc._run(
            _FIXTURE
            + _TORQUE
            + _TAKE
            + "ax.torque_table = nil\nflight_control.configure(BASE)\n"
            + "print(flight_control.request_take(1, 0.0).refused)\n"
        )
        assert out == ["precondition"]
