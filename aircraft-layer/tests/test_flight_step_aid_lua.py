"""BL-B154 Stage 0 (`plans/flight-law-one-law/plan.md`, section 7, card items (b) and (c)): the
written-step aid, `Petrobrain/flight_step_aid.lua`, a testing aid, run in a real Lua interpreter.

Petrobrain is a hobby add-on for the DCS World flight-simulation video game; the steps are
written to the simulated Mi-24P's controls for a measurement flight.

The state machine directly, then through the whole `flight_control.lua` module: armed, the step
lands on the written command and nowhere else; not armed (no flag file), nothing changes (the
bit-for-bit digest in `test_flight_control_one_law_seam.py`). Skips without a Lua interpreter."""

from __future__ import annotations

import itertools
import shutil
import subprocess
import tempfile
from pathlib import Path

import pytest
import test_flight_control_lua as module

_STEP_AID_LUA = (
    Path(__file__).resolve().parent.parent
    / "dcs-export"
    / "Petrobrain"
    / "flight_step_aid.lua"
)

_EXEC_TOOLS: tuple[str, ...] = ("luajit", "lua5.5", "lua5.1", "lua")

#: Frames per second the state-machine drivers step at.
_HZ = 60


def _run(driver: str) -> list[str]:
    exe = next((found for tool in _EXEC_TOOLS if (found := shutil.which(tool))), None)
    if exe is None:
        pytest.skip(f"no Lua interpreter on PATH (tried: {', '.join(_EXEC_TOOLS)})")
    script = f'local A = dofile("{_STEP_AID_LUA.as_posix()}")\n' + driver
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
    return result.stdout.splitlines()


#: Steps the pure state machine for `seconds` at `_HZ`, with `cond_at(t)` and `command_at(t)`
#: given by the test, printing `t phase axis offset` each frame.
_STEPPER = f"""
local DT = 1.0 / {_HZ}
local READY = {{ in_band = true, agl_m = 400.0, sink_mps = 0.0, protective = false }}
local LEVEL = {{ pitch = 0.0, roll = 0.0, pedals = 0.0, collective = 0.0 }}
local function run(seconds, cond_at, command_at)
    local s = A.new_state()
    for i = 1, math.floor(seconds * {_HZ} + 0.5) do
        local t = i * DT
        local off
        s, off = A.advance(s, DT, cond_at(t), command_at(t))
        local axis, value = "-", "-"
        if off ~= nil then
            for k, v in pairs(off) do axis, value = k, string.format("%.3f", v) end
        end
        print(string.format("%.4f", t) .. " " .. s.phase .. " " .. axis .. " " .. value)
    end
end
"""


def _frames(lines: list[str]) -> list[tuple[float, str, str, str]]:
    out = []
    for line in lines:
        t, phase, axis, value = line.split()
        out.append((float(t), phase, axis, value))
    return out


def _steps(
    frames: list[tuple[float, str, str, str]],
) -> list[tuple[str, str, float, float]]:
    """Runs of frames with an offset: (axis, value, first t, last t)."""
    runs: list[tuple[str, str, float, float]] = []
    for t, _, axis, value in frames:
        if axis == "-":
            continue
        if (
            runs
            and runs[-1][0] == axis
            and runs[-1][1] == value
            and t - runs[-1][3] < 0.05
        ):
            runs[-1] = (axis, value, runs[-1][2], t)
        else:
            runs.append((axis, value, t, t))
    return runs


def test_the_whole_sequence_in_order() -> None:
    frames = _frames(
        _run(
            _STEPPER
            + "run(60.0, function(t) return READY end, function(t) return LEVEL end)"
        )
    )
    steps = _steps(frames)
    assert [(axis, value) for axis, value, _, _ in steps] == [
        ("pitch", "0.050"),
        ("pitch", "-0.050"),
        ("roll", "0.050"),
        ("roll", "-0.050"),
        ("pedals", "0.050"),
        ("pedals", "-0.050"),
        ("collective", "0.050"),
        ("collective", "-0.050"),
    ]
    # Settled 10 s first; each step held 1 s; 4 s of rest between.
    assert steps[0][2] == pytest.approx(10.0, abs=2.0 / _HZ)
    for _, _, first, last in steps:
        assert last - first == pytest.approx(1.0, abs=3.0 / _HZ)
    for a, b in itertools.pairwise(steps):
        assert b[2] - a[3] == pytest.approx(4.0, abs=4.0 / _HZ)
    assert frames[-1][1] == "done"


def test_leaving_the_band_while_settling_restarts_the_settle_clock() -> None:
    frames = _frames(
        _run(
            _STEPPER
            + """
run(30.0, function(t)
    if t > 8.0 and t < 8.5 then
        return { in_band = false, agl_m = 400.0, sink_mps = 0.0, protective = false }
    end
    return READY
end, function(t) return LEVEL end)
"""
        )
    )
    first_step = _steps(frames)[0]
    assert first_step[2] == pytest.approx(18.5, abs=2.0 / _HZ)


@pytest.mark.parametrize(
    "bad",
    [
        "{ in_band = true, agl_m = 400.0, sink_mps = 0.0, protective = true }",
        "{ in_band = true, agl_m = 150.0, sink_mps = 0.0, protective = false }",
        "{ in_band = true, agl_m = 400.0, sink_mps = 12.0, protective = false }",
        "{ in_band = true, agl_m = 0/0, sink_mps = 0.0, protective = false }",
        "{ in_band = true, agl_m = 400.0, sink_mps = math.huge, protective = false }",
        "{ in_band = true, agl_m = -math.huge, sink_mps = 0.0, protective = false }",
    ],
)
def test_once_stepping_an_abort_ends_it_for_good(bad: str) -> None:
    """Protective binding, low, sinking, or a non-finite height or sink, in the rest after the
    first step: no further step, ever, even when the condition clears."""
    frames = _frames(
        _run(
            _STEPPER
            + f"""
run(60.0, function(t)
    if t > 12.0 and t < 12.5 then return {bad} end
    return READY
end, function(t) return LEVEL end)
"""
        )
    )
    steps = _steps(frames)
    assert [(axis, value) for axis, value, _, _ in steps] == [("pitch", "0.050")]
    assert frames[-1][1] == "done"


def test_a_step_that_would_near_a_stop_ends_it_without_writing() -> None:
    """Pitch written at 0.9: +0.05 would leave less than 0.1 to the stop, so no step at all."""
    frames = _frames(
        _run(
            _STEPPER
            + """
run(20.0, function(t) return READY end,
    function(t) return { pitch = 0.9, roll = 0.0, pedals = 0.0, collective = 0.0 } end)
"""
        )
    )
    assert _steps(frames) == []
    assert frames[-1][1] == "done"


@pytest.mark.parametrize("bad", ["0/0", "math.huge", "-math.huge", "nil"])
def test_a_non_finite_command_ends_it_without_writing(bad: str) -> None:
    frames = _frames(
        _run(
            _STEPPER
            + f"""
run(20.0, function(t) return READY end,
    function(t) return {{ pitch = {bad}, roll = 0.0, pedals = 0.0, collective = 0.0 }} end)
"""
        )
    )
    assert _steps(frames) == []
    assert frames[-1][1] == "done"


@pytest.mark.parametrize("bad", ["0/0", "math.huge", "-math.huge", "-1.0"])
def test_a_bad_frame_time_does_not_advance_it(bad: str) -> None:
    out = _run(
        f"""
local s = A.new_state()
for i = 1, 1000 do s = A.advance(s, {bad}, {{ in_band = true, agl_m = 400.0, sink_mps = 0.0 }}, {{}}) end
print(s.phase, s.t)
"""
    )
    assert out == ["settle\t0"]


def test_not_armed_without_the_flag_file() -> None:
    """The harness has no `lfs`: not armed, `on_take` leaves no sequence and `offsets` is nil."""
    out = _run(
        """
A.on_take()
local off = A.offsets(1.0 / 60.0, { in_band = true, agl_m = 400.0, sink_mps = 0.0 },
    { pitch = 0.0 })
print(tostring(A.ARMED), tostring(off), A.trace_fields())
"""
    )
    assert out == ["false\tnil\tnil\tnil\tnil"]


def test_the_flag_file_is_spent_on_reading(tmp_path: Path) -> None:
    flag = tmp_path / "aircraft_layer_written_step.flag"
    flag.write_text("", encoding="utf-8")
    out = _run(
        f"""
print(tostring(A.read_flag("{flag.as_posix()}")))
print(tostring(A.read_flag("{flag.as_posix()}")))
"""
    )
    assert out == ["true", "false"]
    assert not flag.exists()
    assert (tmp_path / "aircraft_layer_written_step.flag.used").exists()


#: The whole module, static plant, 400 m: today's law flies and the aid (armed or not) adds its
#: steps. Prints every frame's four writes.
_MODULE_DRIVER = f"""
flight_step_aid = dofile("{_STEP_AID_LUA.as_posix()}")
__ARM__
heading_rad = 0.0
ias_mps = 200.0 / 3.6
agl_m = 400.0
radar_dist = 400.0
ap_seat = "pilot"
ap_parked = false
flight_control.run_flight_control(0.0)
flight_control.request_take(1, 0.0)
local function fmt(v) return v == nil and "nil" or string.format("%.6f", v) end
for i = 1, 60 * 52 do
    local t = i / 60.0
    written = {{}}
    flight_control.run_flight_control(t)
    print(string.format("%.4f", t) .. " " .. fmt(written[2001]) .. " " .. fmt(written[2002]) .. " "
        .. fmt(written[2003]) .. " " .. fmt(written[2087]))
end
"""


def _module_writes(armed: bool) -> list[list[float]]:
    driver = _MODULE_DRIVER.replace(
        "__ARM__", "flight_step_aid.ARMED = true" if armed else ""
    )
    rows = []
    for line in module._run(driver):
        parts = line.split()
        rows.append([float(x) for x in parts])
    return rows


def test_armed_the_step_lands_on_the_written_command_only() -> None:
    """Against the same run unarmed, each axis differs by the step while it is held (after the
    output stage's own rate limit) and by nothing outside the sequence's steps, in the order
    pitch, roll, pedals, collective."""
    armed = _module_writes(True)
    plain = _module_writes(False)
    assert len(armed) == len(plain) == 60 * 52
    axes = ("pitch", "roll", "pedals", "collective")
    seen: list[tuple[str, float]] = []
    for row_a, row_p in zip(armed, plain, strict=True):
        diffs = [a - p for a, p in zip(row_a[1:], row_p[1:], strict=True)]
        moved = [(axes[k], d) for k, d in enumerate(diffs) if abs(d) > 1e-9]
        # The pedal axis carries the write-bias learner, whose settle clock a step resets; the
        # three others have no learner, so their difference is the step alone.
        assert len([m for m in moved if m[0] != "pedals"]) <= 1, (row_a[0], moved)
        for axis, d in moved:
            if axis != "pedals":
                assert abs(d) <= 0.05 + 1e-6, (row_a[0], axis, d)
            if abs(abs(d) - 0.05) < 1e-6 and (
                not seen or seen[-1] != (axis, round(d, 3))
            ):
                seen.append((axis, round(d, 3)))
    assert seen == [
        ("pitch", 0.05),
        ("pitch", -0.05),
        ("roll", 0.05),
        ("roll", -0.05),
        ("pedals", 0.05),
        ("pedals", -0.05),
        ("collective", 0.05),
        ("collective", -0.05),
    ]
