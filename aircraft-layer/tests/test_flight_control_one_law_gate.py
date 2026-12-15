"""BL-B154 Stage 8 (`plans/flight-law-one-law/plan.md`, section 1.28 (5), commit 1): the bench
gate for the removal of today's flight law.

Petrobrain is a hobby add-on for the DCS World flight-simulation video game; the "law" here is
the Lua code that flies the simulated Mi-24P for the player's AI copilot. Nothing here controls
real hardware.

`_ONE_LAW_DIGEST` is the SHA-256 of every control the one law writes through the whole
`flight_control.lua` frame loop in `_GATE_DRIVER`'s scenario: a take at 200 km/h with a height, a
speed and a heading change; a break; a release, a take at 0 km/h and a hover turn; a hand-back by
the nose and a second take. Recorded before the first deletion of Stage 8; the removal changes no
line of how the one law flies, so it must not move in any later commit."""

from __future__ import annotations

import hashlib
import re
import shutil
import subprocess
from pathlib import Path

import pytest
import test_flight_control_lua as module

_PETROBRAIN_DIR = Path(__file__).resolve().parent.parent / "dcs-export" / "Petrobrain"


def _lua_path(name: str) -> str:
    return str(_PETROBRAIN_DIR / name).replace("\\", "/")


#: Recorded at `e167bb94` (Stage 8's base, before any Stage 8 change), with today's law still
#: in the file and the one law chosen by the flag patch and `min_take_ias_kmh` 0; from the flip
#: (commit 4) on, with neither.
_ONE_LAW_DIGEST = "c6235e592ddeb75c7e487466bcc1bafaff959d5815bc7359c44516b8d24ba2c7"

#: The modules loaded the way `Export.lua` loads them, the whole shipped profile, and the DCS
#: reads the estimator's added signals need (load factor, angle of attack, vector velocity, the
#: rotor and engine gauge args), which the shared harness does not mock.
_SETUP = f"""
flight_signals = dofile("{_lua_path("flight_signals.lua")}")
flight_law_one = dofile("{_lua_path("flight_law_one.lua")}")
flight_profile.ACTIVE = dofile("{_lua_path("flight_profile.lua")}").PROFILES["Mi-24P"]
function LoGetAccelerationUnits() return {{ x = 0.0, y = 1.05, z = 0.0 }} end
function LoGetAngleOfAttack() return 2.5 end
function LoGetVectorVelocity()
    return {{ x = ias_mps * math.cos(heading_rad), y = vs_mps, z = ias_mps * math.sin(heading_rad) }}
end
local real_get_device = GetDevice
function GetDevice(id)
    local device = real_get_device(id)
    local read = device.get_argument_value
    device.get_argument_value = function(self, arg)
        if arg == 42 then return 0.86 end
        if arg == 40 then return 0.85 end
        if arg == 41 then return 0.87 end
        return read(self, arg)
    end
    return device
end
"""

#: The scenario. The cockpit follows each written command (so the write-bias learner runs);
#: attitude, rates, speed and height move on their own sinusoids, as in the Stage 0 digest.
#: `M` lines report the mode and the release reason at the end of each phase.
_GATE_DRIVER = """
local function fmt(v)
    if v == nil then return "nil" end
    return string.format("%.17g", v)
end
local function mark(tag, t)
    flight_control.push_flight_control_state(t)
    local line = sent_lines[#sent_lines]
    print("M " .. tag .. " " .. tostring(line:match('"fc_mode":"([^"]*)"')) .. " "
        .. tostring(line:match('"fc_release_reason":"([^"]*)"')))
end
local frame = 0
nose_up = false
local function fly(n, v_kmh, h_m, psi_deg, events)
    for i = 1, n do
        frame = frame + 1
        local t = frame / 120.0
        pitch_rad = math.rad(2.0 * math.sin(t * 1.3))
        bank_rad = math.rad(3.0 * math.sin(t * 0.7))
        ang_z = math.rad(1.5 * math.cos(t * 1.3))
        ang_x = math.rad(2.0 * math.cos(t * 0.7))
        ang_y = math.rad(0.5 * math.sin(t * 2.1))
        vs_mps = 0.5 * math.sin(t * 0.9)
        agl_m = h_m + 3.0 * math.sin(t * 0.4)
        radar_dist = agl_m
        ias_mps = math.max(0.0, (v_kmh + 5.0 * math.sin(t * 0.5)) / 3.6)
        heading_rad = math.rad(psi_deg + 2.0 * math.sin(t * 0.3))
        if nose_up then pitch_rad = math.rad(31.0) end
        if events ~= nil and events[i] ~= nil then events[i](t) end
        written = {}
        flight_control.run_flight_control(t)
        print("W " .. frame .. " " .. fmt(written[2001]) .. " " .. fmt(written[2002]) .. " "
            .. fmt(written[2003]) .. " " .. fmt(written[2087]))
        if written[2001] ~= nil then pilot_args.pitch = written[2001] end
        if written[2002] ~= nil then pilot_args.roll = written[2002] end
        if written[2003] ~= nil then pilot_args.pedals = -written[2003] end
        if written[2087] ~= nil then pilot_args.collective = -written[2087] end
    end
    return frame / 120.0
end
ap_seat = "pilot"
ap_parked = false
pilot_args.pitch = 0.10
pilot_args.roll = -0.05
pilot_args.collective = 0.20
pilot_args.pedals = 0.10
ias_mps = 200.0 / 3.6
agl_m = 300.0
radar_dist = 300.0
flight_control.run_flight_control(0.0)
flight_control.request_take(1, 0.0)
-- A: 200 km/h, a height, a speed and a heading change.
local t = fly(720, 200.0, 300.0, 0.0, {
    [240] = function() set_desired(2, { alt_m = 350.0, alt_ref = "agl" }) end,
    [300] = function() set_desired(3, { ias_kmh = 220.0 }) end,
    [360] = function() set_desired(4, { heading_deg = 30.0 }) end,
})
mark("A", t)
-- B: a break to 270, then the heading reaches it and the break rolls out.
t = fly(360, 210.0, 320.0, 10.0, {
    [1] = function() set_desired(5, { heading_deg = 270.0, turn_rate_deg_s = -40.0, turn_style = "break" }) end,
})
t = fly(360, 200.0, 315.0, 270.0)
mark("B", t)
-- C: released by the pilot, slowed to a hover, taken at 0 km/h, a hover turn.
flight_control.request_release(6)
t = fly(240, 0.0, 300.0, 270.0)
flight_control.request_take(7, t)
t = fly(240, 0.0, 300.0, 270.0, {
    [120] = function() set_desired(8, { heading_deg = 300.0 }) end,
})
t = fly(480, 0.0, 300.0, 285.0)
mark("C", t)
-- D: the nose beyond 30 deg hands back; a second take at 150 km/h.
t = fly(60, 150.0, 300.0, 285.0, {
    [30] = function() nose_up = true end,
})
mark("D1", t)
nose_up = false
flight_control.request_take(9, t)
t = fly(600, 150.0, 300.0, 285.0, {
    [200] = function() set_desired(10, { alt_m = 250.0, alt_ref = "agl" }) end,
})
mark("D2", t)
"""

_TRACE_BUILT = {
    "local FLIGHT_TRACE_ENABLED = flight_trace_ok and flight_trace_check == true": (
        "local FLIGHT_TRACE_ENABLED = true"
    ),
    "flight_trace_log(format_trace_line(": "(function(line) end)(format_trace_line(",
}


def _lines(*, trace: bool = False, patches: dict[str, str] | None = None) -> list[str]:
    all_patches = {**(_TRACE_BUILT if trace else {}), **(patches or {})}
    return module._run(_SETUP + _GATE_DRIVER, patches=all_patches)


def _digest(lines: list[str]) -> str:
    writes = [line for line in lines if line.startswith("W ")]
    return hashlib.sha256("\n".join(writes).encode("utf-8")).hexdigest()


def _marks(lines: list[str]) -> dict[str, tuple[str, str]]:
    out = {}
    for line in lines:
        if line.startswith("M "):
            _, tag, mode, reason = line.split(" ")
            out[tag] = (mode, reason)
    return out


def test_the_scenario_flies_every_phase() -> None:
    """Each phase does what the gate says it covers: active through the take, the break and the
    hover; the nose hands back; the second take flies. Every write is a number."""
    lines = _lines()
    assert _marks(lines) == {
        "A": ("active", "nil"),
        "B": ("active", "nil"),
        "C": ("active", "nil"),
        "D1": ("off", "handback_nose"),
        "D2": ("active", "nil"),
    }
    writes = [line.split(" ")[2:] for line in lines if line.startswith("W ")]
    assert len(writes) == 720 + 720 + 960 + 60 + 600
    flown = [w for w in writes if "nil" not in w]
    assert len(flown) > 2500
    assert len({tuple(w) for w in flown}) > 1000


def test_the_one_laws_writes_are_bit_for_bit() -> None:
    assert _digest(_lines()) == _ONE_LAW_DIGEST


def test_the_writes_do_not_depend_on_the_trace() -> None:
    """The trace line built in full (and discarded) every frame changes no write."""
    assert _digest(_lines(trace=True)) == _ONE_LAW_DIGEST


def test_the_digest_tells_a_changed_law_apart() -> None:
    """The counterfactual: one of the one law's own numbers moved gives another digest, so an
    equal digest above is evidence, not a tautology."""
    lines = module._run(
        _SETUP
        + "flight_profile.ACTIVE.one_law.t_stop_s = flight_profile.ACTIVE.one_law.t_stop_s * 1.1\n"
        + _GATE_DRIVER
    )
    assert _digest(lines) != _ONE_LAW_DIGEST


def test_every_top_level_value_the_one_law_reads_is_a_number() -> None:
    """1.28 (8): the one law reads a missing profile value as "no input" quietly (its `valid()`
    reads), so a value deleted from the profile while the law still reads it would not fail the
    frame loop. Every `profile.NAME` the law's code reads (comments stripped) is a finite number
    in the shipped profile; `one_law` is the law's own block."""
    code = "\n".join(
        line.split("--", 1)[0]
        for line in (_PETROBRAIN_DIR / "flight_law_one.lua")
        .read_text(encoding="utf-8")
        .split("\n")
    )
    names = sorted(set(re.findall(r"\bprofile\.([a-z_0-9]+)", code)) - {"one_law"})
    assert len(names) >= 40, names
    lua = shutil.which("luajit") or shutil.which("lua5.1")
    if lua is None:
        pytest.skip("no Lua interpreter")
    script = f"""
local P = dofile("{_lua_path("flight_profile.lua")}").PROFILES["Mi-24P"]
for _, name in ipairs({{ {", ".join(repr(n) for n in names)} }}) do
    local v = P[name]
    local ok = type(v) == "number" and v == v and v ~= math.huge and v ~= -math.huge
    io.write(name, " ", tostring(ok), "\\n")
end
"""
    result = subprocess.run(
        [lua, "-e", script], capture_output=True, text=True, check=False
    )
    assert result.returncode == 0, result.stderr
    bad = [line for line in result.stdout.splitlines() if not line.endswith(" true")]
    assert bad == [], bad
