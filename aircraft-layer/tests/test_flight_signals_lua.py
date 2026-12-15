"""BL-B154 Stage 0 (`plans/flight-law-one-law/plan.md`, sections 1.1 and 1.11): the estimator's
added signals, `Petrobrain/flight_signals.lua`, run in a real Lua interpreter.

Petrobrain is a hobby add-on for the DCS World flight-simulation video game; these are signals of
the simulated Mi-24P the AI copilot flies.

Each signal is a finite number or missing (`nil`); a non-finite input (`nan`, `inf`, `-inf`), an
invalid read and a short history all give missing, never a plausible default (plan 1.1, "the
non-finite rule"). Skips without a Lua interpreter on `PATH`."""

from __future__ import annotations

import shutil
import subprocess
import tempfile
from pathlib import Path

import pytest

_PETROBRAIN_DIR = Path(__file__).resolve().parent.parent / "dcs-export" / "Petrobrain"
_SIGNALS_LUA = _PETROBRAIN_DIR / "flight_signals.lua"
_PROFILE_LUA = _PETROBRAIN_DIR / "flight_profile.lua"

_EXEC_TOOLS: tuple[str, ...] = ("luajit", "lua5.5", "lua5.1", "lua")


def _run(driver: str) -> list[str]:
    exe = next((found for tool in _EXEC_TOOLS if (found := shutil.which(tool))), None)
    if exe is None:
        pytest.skip(f"no Lua interpreter on PATH (tried: {', '.join(_EXEC_TOOLS)})")
    script = (
        f'local S = dofile("{_SIGNALS_LUA.as_posix()}")\n'
        f'local CFG = dofile("{_PROFILE_LUA.as_posix()}").PROFILES["Mi-24P"].one_law\n'
        "local function show(v) if v == nil then return 'nil' end"
        " return string.format('%.9f', v) end\n" + driver
    )
    with tempfile.NamedTemporaryFile(
        mode="w", suffix=".lua", delete=False, encoding="utf-8"
    ) as handle:
        handle.write(script)
        path = handle.name
    try:
        result = subprocess.run(
            [exe, path], capture_output=True, text=True, check=False
        )
    finally:
        Path(path).unlink(missing_ok=True)
    assert result.returncode == 0, result.stderr
    return result.stdout.split()


def _num(token: str) -> float | None:
    return None if token == "nil" else float(token)


#: A steady raw sample; a driver changes fields before each `S.sample`.
_RAW = """
local function raw_at(overrides)
    local raw = {
        ang_ok = true, p_deg_s = 0.0, q_deg_s = 0.0, r_deg_s = 0.0, vec_u = 0.0,
        accel_units_y = 1.0, aoa = 1.0,
        rotor_rpm_pct = 95.0, rotor_rpm_valid = true,
        engine_rpm_pct = 92.0, engine_rpm_valid = true,
        ctl_pitch = 0.1, ctl_roll = 0.0, ctl_collective = 0.2, ctl_pedals = 0.0,
    }
    for k, v in pairs(overrides or {}) do raw[k] = v end
    return raw
end
local DT = 1.0 / 30.0
"""


def test_box_and_difference_over_a_known_series() -> None:
    out = _run(
        """
local h = S.hist_new()
for i = 1, 5 do S.hist_push(h, i * 0.1, i) end
print(show(S.hist_box(h, 3, 0)), show(S.hist_box(h, 3, 2)), show(S.hist_diff(h, 3)))
print(show(S.hist_box(h, 6, 0)), show(S.hist_diff(h, 5)))
"""
    )
    assert [_num(x) for x in out[:3]] == pytest.approx([4.0, 2.0, 10.0])
    # Not enough samples: missing, not a shorter mean.
    assert out[3:] == ["nil", "nil"]


@pytest.mark.parametrize("bad", ["0/0", "math.huge", "-math.huge", "nil"])
def test_a_non_finite_sample_makes_the_box_and_difference_missing(bad: str) -> None:
    out = _run(
        f"""
local h = S.hist_new()
for i = 1, 5 do S.hist_push(h, i * 0.1, i) end
S.hist_push(h, 0.6, {bad})
print(show(S.hist_box(h, 3, 0)), show(S.hist_diff(h, 3)), show(S.hist_box(h, 3, 1)))
for i = 7, 9 do S.hist_push(h, i * 0.1, i) end
print(show(S.hist_box(h, 3, 0)), show(S.hist_diff(h, 3)))
"""
    )
    assert out[:2] == ["nil", "nil"]
    # The samples before it are still there.
    assert _num(out[2]) == pytest.approx(4.0)
    # Three good samples later the box is back; the difference still spans the gap.
    assert _num(out[3]) == pytest.approx(8.0)
    assert out[4] == "nil"


def test_angular_and_lift_acceleration_from_rates() -> None:
    """A pitch rate rising 6 deg/s each second reads 6 deg/s^2; the vertical speed rising
    0.5 m/s each second reads 0.5 m/s^2 in the lift row."""
    out = _run(
        _RAW
        + """
local sig = S.new()
for i = 0, 10 do
    local t = i * DT
    S.sample(sig, t, raw_at({ q_deg_s = 6.0 * t, vec_u = 0.5 * t }), CFG)
end
print(show(sig.q_dot), show(sig.p_dot), show(sig.r_dot), show(sig.a_u_lift))
S.sample(sig, 11 * DT, raw_at({ ang_ok = false }), CFG)
print(show(sig.q_dot), show(sig.p_dot))
"""
    )
    assert [_num(x) for x in out[:4]] == pytest.approx([6.0, 0.0, 0.0, 0.5])
    # No angular-velocity table this step: the rates are missing, not zero.
    assert out[4:] == ["nil", "nil"]


def test_control_positions_are_shifted_by_their_own_lag() -> None:
    """A step of every control at the same instant shows in roll (lag 0) two steps before pitch
    (lag 2), and in the collective (lag 1) one step before pitch. The lags are set here, not
    read from the profile, whose roll lag Stage 1 moved from 0 to 2 (plan 1.13)."""
    out = _run(
        _RAW
        + """
local cfg = {}
for k, v in pairs(CFG) do cfg[k] = v end
cfg.lag_steps = { pitch = 2, roll = 0, collective = 1, pedals = 0 }
local sig = S.new()
for i = 0, 9 do
    local v = (i >= 5) and 1.0 or 0.0
    S.sample(sig, i * DT, raw_at({ ctl_pitch = v, ctl_roll = v, ctl_collective = v }), cfg)
    print(show(sig.ctl.pitch), show(sig.ctl.roll), show(sig.ctl.collective))
end
"""
    )
    rows = [out[i : i + 3] for i in range(0, len(out), 3)]
    first_full = {
        name: next(
            k
            for k, row in enumerate(rows)
            if row[col] != "nil" and float(row[col]) == 1.0
        )
        for col, name in enumerate(("pitch", "roll", "collective"))
    }
    assert first_full["pitch"] - first_full["roll"] == 2
    assert first_full["pitch"] - first_full["collective"] == 1


def test_rotor_rpm_rate_needs_the_window_then_reads_the_fall() -> None:
    """Falling 2 % per second: no rate before 0.4 s of boxed samples, then -2 % per second."""
    out = _run(
        _RAW
        + """
local sig = S.new()
for i = 0, 20 do
    local t = i * DT
    S.sample(sig, t, raw_at({ rotor_rpm_pct = 95.0 - 2.0 * t }), CFG)
    print(string.format("%.6f", t), show(sig.rpm_rate))
end
"""
    )
    rows = [(float(out[i]), out[i + 1]) for i in range(0, len(out), 2)]
    # The box needs 3 samples (t from 2*DT), the rate 0.4 s of boxed samples after that.
    for t, rate in rows:
        if t < 2 * (1 / 30) + 0.4 - 1e-9:
            assert rate == "nil", (t, rate)
        else:
            assert float(rate) == pytest.approx(-2.0, abs=1e-6), (t, rate)


def test_rotor_rpm_rate_is_bounded() -> None:
    out = _run(
        _RAW
        + """
local sig = S.new()
for i = 0, 20 do
    local t = i * DT
    S.sample(sig, t, raw_at({ rotor_rpm_pct = 100.0 - 20.0 * t }), CFG)
end
print(show(sig.rpm_rate), show(CFG.rpm_rate_bound_pct_s))
"""
    )
    rate, bound = (_num(x) for x in out)
    assert bound is not None and bound > 0.0
    assert rate == pytest.approx(-bound)


@pytest.mark.parametrize("bad", ["0/0", "math.huge", "-math.huge"])
def test_a_non_finite_rotor_rpm_breaks_the_rate_for_a_window(bad: str) -> None:
    """One bad sample: the level is missing while it is in the box, the rate until a whole window
    of unbroken boxed samples follows it; never the 90 % stand-in."""
    out = _run(
        _RAW
        + f"""
local sig = S.new()
for i = 0, 20 do S.sample(sig, i * DT, raw_at(), CFG) end
S.sample(sig, 21 * DT, raw_at({{ rotor_rpm_pct = {bad} }}), CFG)
print(show(sig.rpm), show(sig.rpm_rate))
for i = 22, 40 do
    S.sample(sig, i * DT, raw_at(), CFG)
    print(show(sig.rpm), show(sig.rpm_rate))
end
"""
    )
    assert out[:2] == ["nil", "nil"]
    rest = [(out[i], out[i + 1]) for i in range(2, len(out), 2)]
    # Two more steps until the box is clean again, then 0.4 s of boxed samples for the rate.
    assert rest[0] == ("nil", "nil") and rest[1] == ("nil", "nil")
    assert _num(rest[2][0]) == pytest.approx(95.0)
    assert rest[2][1] == "nil"
    assert _num(rest[-1][1]) == pytest.approx(0.0)


def test_an_invalid_read_is_missing_not_its_stand_in() -> None:
    """`read_rotor_rpm_pct`/`read_engine_rpm_pct` return a stand-in (90 %, 100 %) with `false`
    on a failed read: the signals never take it."""
    out = _run(
        _RAW
        + """
local sig = S.new()
for i = 0, 5 do
    S.sample(sig, i * DT, raw_at({ rotor_rpm_pct = 90.0, rotor_rpm_valid = false,
        engine_rpm_pct = 100.0, engine_rpm_valid = false }), CFG)
end
print(show(sig.rpm), show(sig.eng), show(sig.rpm_rate))
"""
    )
    assert out == ["nil", "nil", "nil"]


def test_load_and_angle_of_attack_boxes() -> None:
    out = _run(
        _RAW
        + """
local sig = S.new()
for i = 0, 6 do S.sample(sig, i * DT, raw_at({ accel_units_y = 1.0 + 0.1 * i, aoa = i }), CFG) end
print(show(sig.load), show(sig.aoa))
"""
    )
    # Load: the mean of the 7 samples 1.0 .. 1.6; angle of attack: the mean of the last 3.
    assert [_num(x) for x in out] == pytest.approx([1.3, 5.0])


def test_without_the_one_law_block_every_signal_is_missing() -> None:
    out = _run(
        _RAW
        + """
local sig = S.new()
for i = 0, 20 do S.sample(sig, i * DT, raw_at(), nil) end
print(show(sig.q_dot), show(sig.load), show(sig.rpm), show(sig.rpm_rate), show(sig.ctl.pitch))
"""
    )
    assert out == ["nil"] * 5


def test_every_signal_is_finite_or_missing_under_random_bad_input() -> None:
    """A long run with a non-finite value in a random field every few steps: every signal stays
    a finite number or missing, never NaN or infinite."""
    out = _run(
        _RAW
        + """
math.randomseed(7)
local fields = { "p_deg_s", "q_deg_s", "r_deg_s", "vec_u", "accel_units_y", "aoa",
    "rotor_rpm_pct", "engine_rpm_pct", "ctl_pitch", "ctl_roll", "ctl_collective", "ctl_pedals" }
local bads = { 0/0, math.huge, -math.huge }
local sig = S.new()
for i = 0, 2000 do
    local o = { q_deg_s = math.sin(i * 0.1) * 10.0, rotor_rpm_pct = 95.0 + math.sin(i * 0.05) }
    if i % 7 == 0 then o[fields[math.random(#fields)]] = bads[math.random(3)] end
    S.sample(sig, i * DT, raw_at(o), CFG)
    for _, v in ipairs({ sig.q_dot, sig.p_dot, sig.r_dot, sig.a_u_lift, sig.load, sig.aoa,
        sig.rpm, sig.rpm_rate, sig.eng, sig.ctl.pitch, sig.ctl.roll, sig.ctl.collective,
        sig.ctl.pedals }) do
        if v ~= nil and (v ~= v or v == math.huge or v == -math.huge) then
            print("BAD", i)
        end
    end
end
print("done")
"""
    )
    assert out == ["done"]
