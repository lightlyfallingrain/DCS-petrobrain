"""BL-22: the Mode 1 mechanisms the Gazelle needs and no other aircraft has, run on a fixture
aircraft (the Mi-24P's profile with the optional fields added), not on the Gazelle's own values.
DCS World video game add-on."""

from __future__ import annotations

from itertools import pairwise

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
