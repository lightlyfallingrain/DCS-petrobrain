"""BL-16 mode 1 (unparked, raw axes), Stage M1 (`plans/flight-control/
plan.md`, "Revised 2026-11-18") -- `Petrobrain/flight_control.lua` run
against a real Lua interpreter, not just parsed.

**Technique**: rather than `test_sight_servo_lua.py`'s per-function
`_extract_lua_function` (flight_control.lua's functions close over many
module-level locals -- `fc_mode`, `fc_limits`, `SEAT_ARGS`, the captured-
axis table -- that per-function extraction would lose), this wraps the
**entire source file** in `local flight_control = (function() <file>
end)()` and calls the module through its own `M.*` table, the real
source verbatim, never a hand-copied duplicate. Every DCS global the
module reads (`GetDevice`, `LoSetCommand`, `LoGetADIPitchBankYaw`,
`LoGetIndicatedAirSpeed`, `LoGetAltitudeAboveGroundLevel`,
`LoGetSelfData`, `LoGetRadarAltimeter`) and the `ai_pilot_wheel`
cross-module global (Decision 25's `is_parked`/`player_seat` getters)
are mocked; `core.lua`'s own helper functions (`safe_call`,
`extract_json_number_field`, `extract_json_string_field`,
`is_finite_number`, `fmt_num_or_null`, `fmt_int_or_null`,
`json_escape_string`) are extracted from the real `core.lua`, same
technique `test_ai_pilot_wheel_lua.py` already uses.

Internal state (`fc_mode`/`fc_release_reason`/`fc_refuse_cause`/...) is
never exported directly -- the test reads it the same way body-layer
does, through `push_flight_control_state`'s own wire line, parsed back
with the same flat-field regex `core.lua`'s own extractors use. Per-frame
`LoSetCommand` writes are captured via a mock DCS control surface.

Skips cleanly without a Lua interpreter on `PATH`."""

from __future__ import annotations

import json
import math
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import ClassVar

import pytest

from schema.flight_control import FlightControlState

_PETROBRAIN_DIR = Path(__file__).resolve().parent.parent / "dcs-export" / "Petrobrain"
_CORE_LUA = _PETROBRAIN_DIR / "core.lua"
_FLIGHT_CONTROL_LUA = _PETROBRAIN_DIR / "flight_control.lua"
_MI24P_PROFILE_LUA = _PETROBRAIN_DIR / "profiles" / "mi-24p.lua"
_MI8MT_PROFILE_LUA = _PETROBRAIN_DIR / "profiles" / "mi-8mt.lua"
_FLIGHT_PROFILE_LUA = _PETROBRAIN_DIR / "flight_profile.lua"

_EXEC_TOOLS: tuple[str, ...] = ("luajit", "lua5.5", "lua5.1", "lua")


def _lua_executable() -> str | None:
    for tool in _EXEC_TOOLS:
        found = shutil.which(tool)
        if found is not None:
            return found
    return None


def _extract_lua_function(path: Path, name: str) -> str:
    """Identical technique to `test_ai_pilot_wheel_lua.py`'s own copy of
    this helper (duplicated across test files, this project's own
    convention -- see that file's docstring)."""
    text = path.read_text(encoding="utf-8")
    start_match = re.search(rf"local function {name}\(", text)
    assert start_match is not None, f"{name} not found in {path.name}"
    token_re = re.compile(r"--[^\n]*|\b(function|if|for|while|end)\b")
    depth = 1
    for token_match in token_re.finditer(text, start_match.end()):
        keyword = token_match.group(1)
        if keyword is None:
            continue
        if keyword == "end":
            depth -= 1
            if depth == 0:
                return text[start_match.start() : token_match.end()]
        else:
            depth += 1
    raise AssertionError(f"unbalanced function body while extracting {name}")


#: `core.lua` helpers `flight_control.lua` reads as bare globals
#: (`core.lua`'s own header comment on why: `dofile`-loaded chunks share
#: no locals, only `_G`).
_CORE_HELPERS: tuple[str, ...] = (
    "safe_call",
    "extract_json_number_field",
    "extract_json_string_field",
    # BL-16 M3 (`plans/flight-lift-vector/plan.md`, section E) --
    # `handle_flight_lease_command`'s own `terrain` field extractor.
    "extract_json_raw_string_field",
    # `is_finite_number` must precede `fmt_num_or_null`/`fmt_int_or_null`
    # in this tuple -- both call it as a bare name, and the harness below
    # concatenates these extracted bodies into one chunk in tuple order,
    # same local-before-use rule `core.lua` itself follows.
    "is_finite_number",
    "fmt_num_or_null",
    "fmt_int_or_null",
    "json_escape_string",
)

#: Mock DCS surface + cross-module globals. `ias_mps`/`bank_rad`/`agl_m`/
#: `heading_rad`/`radar_dist`/`radar_valid`/`self_data_present` are
#: mutable Lua globals the driver script sets before each `run_flight_
#: control`/`push_flight_control_state` call; `pilot_args`/`operator_
#: args` are per-axis tables (`{pitch=, roll=, pedals=, collective=}`);
#: `written` accumulates every `LoSetCommand` call since the test driver
#: last cleared it (one entry per command code, last write wins -- the
#: same per-frame-overwrite shape a real cockpit axis has); `ap_parked`/
#: `ap_seat` back `ai_pilot_wheel.is_parked`/`player_seat`.
_PREAMBLE = """
local pilot_args = { pitch = 0.0, roll = 0.0, pedals = 0.0, collective = 0.0 }
local operator_args = { pitch = 0.0, roll = 0.0, pedals = 0.0, collective = 0.0 }
local ias_mps = 150.0 / 3.6
local tas_mps = nil  -- nil means "same as ias_mps", set per-test to diverge
local bank_rad = 0.0
local pitch_rad = 0.0
local agl_m = 200.0
local asl_m = nil  -- nil means "same as agl_m"
local vs_mps = 0.0
local ang_x, ang_y, ang_z = 0.0, 0.0, 0.0  -- roll/yaw/pitch rate, rad/s
local heading_rad = 0.0
local radar_dist, radar_valid = 200.0, true
local self_data_present = true
local written = {}
local sent_lines = {}

-- Slip-ball calibration readout mocks (`fc_slip_ball_*`, sortie
-- 2026-11-20) -- `nil` by default (no legitimate real-world reading
-- has a fixed default, unlike the seat axis args above which are
-- genuinely centred at 0.0), set per-test.
local slip_ball_pilot_raw = nil
local slip_ball_operator_raw = nil
local slip_ball_lo_api = nil

local SEAT_ARG_NUM = {
    [1100] = "pilot.pitch", [1101] = "pilot.roll",
    [1102] = "pilot.collective", [1103] = "pilot.pedals",
    [1110] = "operator.pitch", [1111] = "operator.roll",
    [1112] = "operator.collective", [1113] = "operator.pedals",
    -- BL-21 stage 2f: the Mi-8's own single measured set (180/181/191/
    -- 266, `profiles/mi-8mt.lua`) -- one real sensor per control, reused
    -- for both seats there, so routed to `pilot_args` only (every Mi-8
    -- driver in this file takes as the pilot).
    [180] = "pilot.pitch", [181] = "pilot.roll",
    [191] = "pilot.collective", [266] = "pilot.pedals",
}

-- The rotor (42) and engine (40, 41) gauge args the one law's lines read
-- (BL-B154 Stage 8): a spooled rotor and engines by default, set per-test.
local rotor_arg, engine_arg_l, engine_arg_r = 0.86, 0.85, 0.87

-- BL-21 stage 3, point 6: the SAU pitch/roll ON lamp's own draw
-- argument (783 on the Mi-8) -- `nil` by default (a missing reading,
-- not "dark"), set per-test. Only read at all once a test's profile
-- sets `mode1_axes.sau_loss_arg`; the shipped Mi-24P profile does not,
-- so `arg_value(783)` is never consulted by its own tests.
local sau_lamp_raw = nil
-- BL-21 stage 2f review, point 7: the lamp's own brightness knob (870
-- on the Mi-8), the trace field's own mock; `nil` by default, same
-- posture as `sau_lamp_raw`.
local sau_bright_raw = nil

local function arg_value(n)
    if n == 943 then return slip_ball_pilot_raw end
    if n == 784 then return slip_ball_operator_raw end
    -- BL-21 stage 2f: the Mi-8's own slip-ball args (15 left/pilot, 94
    -- right/operator, `profiles/mi-8mt.lua`).
    if n == 15 then return slip_ball_pilot_raw end
    if n == 94 then return slip_ball_operator_raw end
    if n == 42 then return rotor_arg end
    if n == 40 then return engine_arg_l end
    if n == 41 then return engine_arg_r end
    if n == 783 then return sau_lamp_raw end
    if n == 870 then return sau_bright_raw end
    local key = SEAT_ARG_NUM[n]
    if key == nil then return nil end
    local seat, axis = key:match("(%a+)%.(%a+)")
    if seat == "pilot" then return pilot_args[axis] end
    return operator_args[axis]
end

function GetDevice(id)
    return {
        get_argument_value = function(self, arg) return arg_value(arg) end,
    }
end

function LoGetSlipBallPosition()
    return slip_ball_lo_api
end

function LoSetCommand(cmd, value)
    written[cmd] = value
end

function LoGetADIPitchBankYaw()
    return pitch_rad, bank_rad, 0.0
end

function LoGetIndicatedAirSpeed()
    return ias_mps
end

function LoGetTrueAirSpeed()
    if tas_mps == nil then return ias_mps end
    return tas_mps
end

function LoGetVerticalVelocity()
    return vs_mps
end

function LoGetAngularVelocity()
    return { x = ang_x, y = ang_y, z = ang_z }
end

function LoGetAltitudeAboveGroundLevel()
    return agl_m
end

function LoGetAltitudeAboveSeaLevel()
    if asl_m == nil then return agl_m end
    return asl_m
end

function LoGetRadarAltimeter()
    return radar_dist, radar_valid
end

-- The estimator's added signals (`flight_signals.lua`) the one law reads:
-- load factor, angle of attack and the vector velocity (BL-B154 Stage 8).
function LoGetAccelerationUnits() return { x = 0.0, y = 1.05, z = 0.0 } end
function LoGetAngleOfAttack() return 2.5 end
function LoGetVectorVelocity()
    return { x = ias_mps * math.cos(heading_rad), y = vs_mps, z = ias_mps * math.sin(heading_rad) }
end

-- BL-16 lift-vector law, Stage LV-3 -- without a `Position`, `read_
-- estimator_raw`'s own `pos_valid` is always `false`, so the real
-- estimator's `v_g`/`v_g_f`/`v_g_r` (and therefore `lambda`) never
-- move off their reset value regardless of the mocked `ias_mps` --
-- every scenario in this file would silently run in "hover" (lambda
-- = 0) once LV-3's regime blend existed, no matter what speed it set.
-- `_mock_t`/`_mock_last_t`/`_mock_pos_n`/`_mock_pos_e` (set by the
-- `run_flight_control` wrapper just below the module load, `_run`'s
-- own assembly) make `Position` advance by `ias_mps` along the
-- current `heading_rad` for whatever real sim-time elapsed since the
-- last read -- the same "IAS is ground truth" assumption every
-- pre-existing test here already makes for the IAS channel itself.
_mock_t = 0.0
local _mock_last_t = 0.0
local _mock_pos_n, _mock_pos_e = 0.0, 0.0

function LoGetSelfData()
    if not self_data_present then return nil end
    local dt = _mock_t - _mock_last_t
    if dt > 0 then
        _mock_pos_n = _mock_pos_n + ias_mps * math.cos(heading_rad) * dt
        _mock_pos_e = _mock_pos_e + ias_mps * math.sin(heading_rad) * dt
        _mock_last_t = _mock_t
    end
    return {
        Heading = heading_rad,
        Position = { x = _mock_pos_n, y = 0.0, z = _mock_pos_e },
    }
end

local function debug_log(msg) end

-- `flight_control.lua` reads `flight_profile.ACTIVE` at every law and
-- estimator call, the same cross-module-global pattern as `flight_desired`/
-- `ai_pilot_wheel` below. Filled with the shipped profile at the end of the
-- preamble (BL-B154 Stage 8); the harness's own overrides are there too.
flight_profile = { ACTIVE = {} }

ai_pilot_wheel = {
    is_parked = function()
        if ap_parked == nil then return nil end
        return ap_parked
    end,
    player_seat = function() return ap_seat end,
    stick_park_raw = function() return ap_stick_park_raw end,
    -- BL-16 sortie 2026-11-20 (`plans/flight-control/debug.md`) -- the
    -- unpark-take's own seed source. `ap_held` is a driver-set Lua
    -- table (or nil); every field defaults nil, same as a mission
    -- where the AI-wheel overlay was never read.
    held_targets = function()
        local held = ap_held or {}
        return {
            heading_deg = held.heading_deg,
            alt_m = held.alt_m,
            alt_ref = held.alt_ref,
            speed_kmh = held.speed_kmh,
        }
    end,
}

client = {
    send = function(self, line)
        table.insert(sent_lines, line)
        return true
    end,
}

-- BL-16 Stage 3 (`plans/flight-desired-state/plan.md`) -- the one
-- desired-state mirror `flight_control.lua` now reads (`apply_desired_
-- changes_to_law`/`build_take_seed`) instead of the retired `fc_goal_*`
-- push-at-receipt locals. `fd_heading_ref` (default "true", no
-- conversion) is a driver-settable global so the heading-reference
-- tests can flip it to "mag"; `desired`'s own fields are set directly
-- by the driver (mirroring exactly what a numbered `set` request would
-- have written into `flight_desired.lua`'s real module).
local fd_heading_ref = "true"
local fd_last_seq = 0
local desired = {
    hdg_mode = nil, heading_deg = nil, turn_dir = nil, turn_rate_deg_s = nil,
    turn_style = "normal", alt_m = nil, alt_ref = nil, ias_kmh = nil,
    stamp_hdg = nil, stamp_alt = nil, stamp_spd = nil,
    -- LV-3 fix pass (review-lv3.md required fix 2) -- this mock lacked
    -- `bank_hold_deg` entirely, so `write_internal`'s own clear below
    -- had nothing to clear and no test here could ever catch a
    -- regression in it.
    bank_hold_deg = nil,
}

-- `LoGetMagneticYaw` backs the heading-reference conversion's own live
-- variation read -- a driver-settable global, `nil` by default (no
-- conversion exercised unless a test sets both this and `fd_heading_
-- ref = "mag"`). Declared (and the DCS function defined) BEFORE `flight_
-- desired`'s own closures below reference it -- Lua has no hoisting, so
-- a `local` declared after a closure that reads the name would leave
-- that closure reading the global instead (the project's own
-- no-hoisting gotcha, `aircraft-layer/CLAUDE.md`).
local fd_mag_heading_deg = nil
function LoGetMagneticYaw()
    return fd_mag_heading_deg
end

flight_desired = {
    get = function()
        local copy = {}
        for k, v in pairs(desired) do copy[k] = v end
        return copy
    end,
    heading_ref = function() return fd_heading_ref end,
    to_true_heading = function(ref_heading_deg, measured_true_deg)
        if ref_heading_deg == nil then return ref_heading_deg end
        if fd_heading_ref ~= "mag" then return ref_heading_deg end
        local variation = measured_true_deg - fd_mag_heading_deg
        local r = (ref_heading_deg + variation) % 360.0
        if r < 0 then r = r + 360.0 end
        return r
    end,
    from_true_heading = function(true_heading_deg, measured_true_deg)
        if true_heading_deg == nil then return true_heading_deg end
        if fd_heading_ref ~= "mag" then return true_heading_deg end
        local variation = measured_true_deg - fd_mag_heading_deg
        local r = (true_heading_deg - variation) % 360.0
        if r < 0 then r = r + 360.0 end
        return r
    end,
    write_internal = function(parts)
        parts = parts or {}
        if parts.heading_deg ~= nil then
            desired.hdg_mode = "heading"
            desired.heading_deg = parts.heading_deg
            desired.turn_dir = nil
            -- LV-3 fix pass (review-lv3.md required fix 2) -- mirrors
            -- the real `flight_desired.lua`'s own heading-branch clear
            -- (finding 6): a settle write-back to heading must also
            -- clear a standing `bank_hold_deg`.
            desired.bank_hold_deg = nil
        end
        if parts.clear_turn_rate then
            desired.turn_rate_deg_s = nil
            desired.turn_style = "normal"
        end
        -- Stamped with the last request's seq, as the real module does.
        if parts.alt_m ~= nil then
            desired.alt_m = parts.alt_m
            desired.stamp_alt = fd_last_seq
        end
        if parts.alt_ref ~= nil then desired.alt_ref = parts.alt_ref end
        if parts.ias_kmh ~= nil then
            desired.ias_kmh = parts.ias_kmh
            desired.stamp_spd = fd_last_seq
        end
        if parts.hover_end ~= nil then
            desired.hover_end = parts.hover_end
            desired.hover_end_n = (desired.hover_end_n or 0) + 1
            desired.hover_v = nil
        end
    end,
}

-- Test-driver helper: writes a `set`-shaped request straight into the
-- mock `desired` table above, stamped with `seq` -- the same effect a
-- real numbered `flight` request would have on `flight_desired.lua`'s
-- own `desired`, without needing that module's own dispatch here.
local function set_desired(seq, fields)
    fd_last_seq = math.max(fd_last_seq, seq)
    if fields.heading_deg ~= nil then
        desired.hdg_mode = "heading"
        desired.heading_deg = fields.heading_deg
        desired.turn_dir = nil
        desired.turn_rate_deg_s = fields.turn_rate_deg_s
        desired.turn_style = fields.turn_style or "normal"
        desired.stamp_hdg = seq
    end
    if fields.turn ~= nil then
        desired.hdg_mode = "turn"
        desired.turn_dir = fields.turn
        desired.turn_rate_deg_s = nil
        desired.turn_style = "normal"
        desired.stamp_hdg = seq
    end
    if fields.alt_m ~= nil then
        desired.alt_m = fields.alt_m
        desired.stamp_alt = seq
    end
    if fields.alt_ref ~= nil then desired.alt_ref = fields.alt_ref end
    if fields.ias_kmh ~= nil then
        desired.ias_kmh = fields.ias_kmh
        desired.stamp_spd = seq
    end
end
"""


#: The one law and the estimator's added signals, loaded the way `Export.lua` loads them, and
#: the shipped profile (the one law does not fly on hand-written values: it held two axes on
#: the first step). Two frame values stay the
#: harness's own: the pedal-stop seeds at full travel, so no scenario here meets a stop it is not
#: testing (`TestPedalCeiling*` set their own).
_PREAMBLE += f"""
flight_signals = dofile("{(_PETROBRAIN_DIR / "flight_signals.lua").as_posix()}")
flight_law_one = dofile("{(_PETROBRAIN_DIR / "flight_law_one.lua").as_posix()}")
flight_profile.ACTIVE = dofile(
    "{(_PETROBRAIN_DIR / "flight_profile.lua").as_posix()}").PROFILES["Mi-24P"]
flight_profile.ACTIVE.pedal_ceiling_seed_positive = 1.0
flight_profile.ACTIVE.pedal_ceiling_seed_negative = -1.0
"""


#: The pedal write-bias seed the harness's `flight_profile` mirror
#: carries (`write_bias_seed.pedals`) -- a take writes the captured
#: pedal command plus this (debug-2026-11-24c, finding 1).
_PEDAL_BIAS_SEED = 0.32


def _run(
    driver: str,
    *,
    rotor_rpm_source: str | None = None,
    patches: dict[str, str] | None = None,
) -> list[str]:
    """Assembles core-helper extraction + the mock preamble + the whole
    of `flight_control.lua` (wrapped as an immediately-invoked function
    expression so its own `return M` becomes this expression's value)
    + `driver` (which may print lines), and returns stdout split into
    lines. Skips cleanly without a Lua interpreter on `PATH`.

    `rotor_rpm_source` (mode-1 batch) patches the module's own
    `ROTOR_RPM_SOURCE` default -- calibrated and live (`"arg_proxy"`)
    since 2026-11-25 -- to whichever value `TestReadRotorRpmPct` below
    needs, including back to `"dummy"` for the one test that still
    wants the dummy fallback -- the one module-level constant no test
    needs to flip otherwise, so a one-line source-text substitution is
    simpler than threading a new mock global through every other test
    in this file."""
    exe = _lua_executable()
    if exe is None:
        pytest.skip(f"no Lua interpreter on PATH (tried: {', '.join(_EXEC_TOOLS)})")

    core_helpers = "\n".join(
        _extract_lua_function(_CORE_LUA, name) for name in _CORE_HELPERS
    )
    module_source = _FLIGHT_CONTROL_LUA.read_text(encoding="utf-8")
    if rotor_rpm_source is not None:
        needle = 'local ROTOR_RPM_SOURCE = "arg_proxy"'
        assert needle in module_source, "ROTOR_RPM_SOURCE default line moved/renamed"
        module_source = module_source.replace(
            needle, f'local ROTOR_RPM_SOURCE = "{rotor_rpm_source}"'
        )
    # `patches`: further exact source-text substitutions, each asserted
    # present so a renamed line fails loudly instead of silently testing
    # the unpatched module.
    for needle, replacement in (patches or {}).items():
        assert needle in module_source, f"patch target moved/renamed: {needle!r}"
        module_source = module_source.replace(needle, replacement)
    script = (
        _PREAMBLE
        + "\n"
        + core_helpers
        + "\nlocal flight_control = (function()\n"
        + module_source
        + "\nend)()\n"
        # BL-18: the module's axis mapping comes from the shipped Mi-24P
        # profile, bound the way `aircraft.lua` binds it on resolve.
        + f'flight_control.configure(dofile("{_MI24P_PROFILE_LUA.as_posix()}"))\n'
        # LV-3 -- every driver calls `flight_control.run_flight_control(t)`
        # directly with its own `t`; this one-time wrap (rather than
        # threading `_mock_t` through every call site in this file) is
        # what lets `LoGetSelfData`'s own `Position` mock (`_PREAMBLE`)
        # advance by real elapsed sim time.
        + "local _real_run_flight_control = flight_control.run_flight_control\n"
        # D11-1 (BL-B154 amendment 11): a take with no lease for
        # `link_lost_handback_s` hands back. Scenarios here model a
        # connected body-layer, so while a take waits or is active a bare lease
        # (no `limits`, no `terrain`: neither is touched) arrives before
        # every frame, as the real poll would. Only then, so the
        # arm/unpark lease tests see exactly the leases they send. A test
        # of the link itself sets `harness_link_up = false`.
        + "harness_link_up = true\n"
        + "flight_control.run_flight_control = function(t)\n"
        + "    _mock_t = t\n"
        + "    local mode = flight_control.mode_info().mode\n"
        + "    if harness_link_up and (mode == 'active' or mode == 'taking') then\n"
        + "        flight_control.handle_flight_lease_command("
        + '\'{"op":"flight_lease","epoch":1}\', t)\n'
        + "    end\n"
        + "    return _real_run_flight_control(t)\n"
        + "end\n"
        + driver
    )

    with tempfile.NamedTemporaryFile(
        mode="w", suffix=".lua", delete=False, encoding="utf-8"
    ) as handle:
        handle.write(script)
        script_path = handle.name
    try:
        result = subprocess.run(
            [exe, script_path], capture_output=True, text=True, check=False
        )
    finally:
        Path(script_path).unlink(missing_ok=True)

    assert result.returncode == 0, f"Lua harness failed (exe={exe}): {result.stderr}"
    # `push_flight_control_state`'s own wire line carries a trailing
    # `"\n"` (the newline-delimited-JSON wire convention every other
    # per-frame feed in this codebase also uses) -- printing that string
    # verbatim therefore emits a blank line right after it (the string's
    # own "\n" plus `print`'s own terminator). Drop blank lines rather
    # than asking every driver script to strip it -- no legitimate
    # driver output here is ever an empty line.
    return [line for line in result.stdout.splitlines() if line != ""]


def _field(line: str, name: str) -> str | None:
    """Pulls one bare (unquoted) or quoted JSON field's raw text back
    out of a `push_flight_control_state` line, for assertions -- the
    same flat regex idiom `core.lua`'s own extractors use, generalised
    to strings/bools/numbers/null since the test needs to read all four
    kinds back."""
    match = re.search(rf'"{name}":("[^"]*"|-?[0-9.]+|true|false|null)', line)
    assert match is not None, f"{name!r} not found in line: {line!r}"
    token = match.group(1)
    if token == "null":
        return None
    return token.strip('"')


class TestCaptureIsBitExact:
    def test_voice_take_captures_the_seat_set_exactly(self) -> None:
        driver = """
pilot_args.pitch = 0.321
pilot_args.roll = -0.154
ap_parked = false
ap_seat = "pilot"
flight_control.request_take(1, 0.0)
flight_control.run_flight_control(0.1)
flight_control.push_flight_control_state(0.1)
print(sent_lines[#sent_lines])
print(string.format("%.6f", written[2001]))
print(string.format("%.6f", written[2002]))
"""
        lines = _run(driver)
        status_line, pitch_written, roll_written = lines[0], lines[1], lines[2]
        assert _field(status_line, "fc_mode") == "active"
        # Output = captured + wobble, sign-mapped: pitch/roll SIGN is 1.0
        # (module's own table), wobble magnitude 0.001, so the written
        # value is within the wobble band of the exact captured arg --
        # "bit-exact" means the *capture*, not the wobble-perturbed
        # write, so this checks the written value is the captured one
        # plus or minus exactly one wobble step.
        assert abs(float(pitch_written) - 0.321) <= 0.0011
        assert abs(float(roll_written) - (-0.154)) <= 0.0011

    def test_collective_capture_writes_with_the_measured_sign(self) -> None:
        """Sortie 2026-11-20: `FC_AXES_ENABLED.collective` now defaults
        `true`, so a take actually writes the collective axis (2087),
        not just the internal law state -- same bit-exact-at-capture
        contract as pitch/roll/pedal above. `SIGN.collective = -1.0`
        (M0-C, flight 6): the written command is `-captured_arg`."""
        driver = """
pilot_args.collective = 0.3
ap_parked = false
ap_seat = "pilot"
flight_control.request_take(1, 0.0)
flight_control.run_flight_control(0.1)
print(string.format("%.6f", written[2087]))
"""
        lines = _run(driver)
        assert abs(float(lines[0]) - (-0.3)) <= 0.0011

    def test_pedal_capture_writes_with_the_measured_sign(self) -> None:
        """M0-B (2026-11-18): `SIGN.pedals = -1.0` -- the intended command
        is `-captured_arg`, not the raw arg value. Since debug-2026-11-24c
        the take frame writes that plus the pedal write-bias seed (0.32,
        `write_bias_seed`), so the pedal itself stays where it was."""
        driver = """
pilot_args.pedals = 0.4
ap_parked = false
ap_seat = "pilot"
flight_control.request_take(1, 0.0)
flight_control.run_flight_control(0.1)
print(string.format("%.6f", written[2003]))
"""
        lines = _run(driver)
        assert abs(float(lines[0]) - (-0.4 + _PEDAL_BIAS_SEED)) <= 0.0011

    def test_unpark_take_succeeds_with_the_flag_on_by_default(self) -> None:
        """`UNPARK_TAKE_ENABLED` now defaults **on** -- M0-J (flight 9)
        passed with the last-fully-stowed capture fix below -- so an
        unpark from `armed` takes rather than refusing. The driver here
        never holds a frame at `stick_park_raw() >= STOWED_THRESHOLD`
        before unparking, so there is no tracked snapshot yet and the
        take falls back to a fresh read of the pilot set (1100-1103),
        never the operator set the camera happens to be in -- `TestM0J
        CaptureFixes` below covers the tracked-snapshot and cross-fade
        cases this fallback exists for."""
        driver = """
pilot_args.pitch = 0.42
operator_args.pitch = -0.9
ap_seat = "operator"
ap_parked = true
flight_control.handle_flight_lease_command(
    '{"op":"flight_lease","epoch":1,'
    .. '"limits":{"on_ground_agl_threshold_m":10.0,"arm_lease_s":3.0}}',
    0.0)
flight_control.run_flight_control(0.1)
ap_parked = false
flight_control.run_flight_control(0.2)
flight_control.push_flight_control_state(0.2)
print(sent_lines[#sent_lines])
print(string.format("%.6f", written[2001]))
"""
        lines = _run(driver)
        status_line, pitch_written = lines[0], lines[1]
        assert _field(status_line, "fc_mode") == "active"
        assert _field(status_line, "fc_refuse_cause") is None
        # Captured the pilot set (0.42), never the operator set (-0.9)
        # the camera happened to be in.
        assert abs(float(pitch_written) - 0.42) <= 0.0011


class TestAffineAxisMapping:
    """BL-21 stage 2a (point 2): `sign` alone cannot express the Mi-8
    collective's `argument = -0.5 * command + 0.5`. `AXIS_SCALE`/
    `AXIS_OFFSET` (configured from an optional `mode1_axes.scale`/
    `.offset` table, defaulting per axis to `SIGN[axis]`/`0.0`) replace
    every `SIGN[axis] * arg` read. `TestCaptureIsBitExact` above already
    proves the Mi-24P's own (scale=sign, offset=0) axes are bit-exact at
    take; these tests drive the same take-frame bit-exact design (module
    header: "the output is continuous at take") with a synthetic non-
    trivial affine mapping on every axis in turn, to check the whole
    chain argument -> command (`axis_command`, at capture/take) -> law
    (seeded bit-exact) -> command (`law_domain`/`law_outputs`) ->
    `LoSetCommand` never drops or mis-signs the offset."""

    _CMD: ClassVar[dict[str, int]] = {
        "pitch": 2001,
        "roll": 2002,
        "pedals": 2003,
        "collective": 2087,
    }

    def _configure_with_affine(self, axis: str, scale: float, offset: float) -> str:
        return (
            f'local base = dofile("{_MI24P_PROFILE_LUA.as_posix()}")\n'
            f"base.mode1_axes.scale = {{ {axis} = {scale} }}\n"
            f"base.mode1_axes.offset = {{ {axis} = {offset} }}\n"
            "flight_control.configure(base)\n"
        )

    def test_each_axis_honours_its_own_scale_and_offset_at_take(self) -> None:
        # Deliberately not the Mi-24P's own (sign, 0) or the Mi-8's real
        # collective (-2, 1) -- an arbitrary affine pair per axis, so a
        # mechanism bug (e.g. offset applied with the wrong sign, or
        # scale/offset swapped) cannot hide behind a value that happens
        # to coincide with either real profile.
        cases = {
            "pitch": (3.0, 0.2, 0.10),
            "roll": (-2.0, -0.3, 0.15),
            "pedals": (0.5, 0.4, -0.20),
            "collective": (-2.0, 1.0, 0.30),
        }
        for axis, (scale, offset, arg) in cases.items():
            driver = (
                self._configure_with_affine(axis, scale, offset)
                + f"pilot_args.{axis} = {arg}\n"
                + "ap_parked = false\n"
                + 'ap_seat = "pilot"\n'
                + "flight_control.request_take(1, 0.0)\n"
                + "flight_control.run_flight_control(0.1)\n"
                + f'print(string.format("%.6f", written[{self._CMD[axis]}]))\n'
            )
            lines = _run(driver)
            expected = scale * arg + offset
            # Pedals alone carries a non-zero `write_bias_seed` on the
            # Mi-24P's own shipped profile (0.32) -- since debug-
            # 2026-11-24c the take frame writes `captured + seed` for
            # exactly that axis (`test_pedal_capture_writes_with_the_
            # measured_sign` above); every other axis has no seed, so
            # its take-frame write is the bare affine-mapped command.
            if axis == "pedals":
                expected += _PEDAL_BIAS_SEED
            assert abs(float(lines[0]) - expected) <= 0.0011, (
                f"axis={axis} scale={scale} offset={offset} arg={arg}: "
                f"expected {expected}, wrote {lines[0]}"
            )

    def test_an_unset_scale_and_offset_fall_back_to_sign_unchanged(self) -> None:
        """No `mode1_axes.scale`/`.offset` table at all (the Mi-24P's own
        shipped profile) must behave exactly as `SIGN[axis] * arg` did --
        the regression `TestCaptureIsBitExact` already covers per-axis;
        this just confirms `configure` tolerates the fields' total
        absence (not merely present-but-empty) without error."""
        driver = """
pilot_args.collective = 0.3
ap_parked = false
ap_seat = "pilot"
flight_control.request_take(1, 0.0)
flight_control.run_flight_control(0.1)
print(string.format("%.6f", written[2087]))
"""
        lines = _run(driver)
        assert abs(float(lines[0]) - (-0.3)) <= 0.0011

    def test_the_write_bias_learner_observes_through_the_affine_map(self) -> None:
        """`learn_write_bias`'s `observed = written - (AXIS_SCALE*arg +
        AXIS_OFFSET)` must use the affine map, not the bare sign. Same
        toy plant and `fly` driver as `TestPedalWriteBias.test_a_wrong_
        seed_kicks_then_the_bias_is_learnt` (a first-order relaxation
        toward the arg that makes `written - (scale*arg+offset)` settle
        at a fixed mechanical offset), but with pedals given a
        non-trivial affine pair (2.0, 0.1) instead of its real (-1.0,
        0.0) and a different mechanical offset (0.2) -- if the learner
        still used the bare-sign relation (`written - (-1.0)*arg`) it
        would chase a wrong, never-settling target instead of recovering
        this one."""
        driver = (
            self._configure_with_affine("pedals", 2.0, 0.1)
            + """
local AXIS_OFFSET_TEST, MECH_BIAS = 0.1, 0.2
local PLANT_TAU = 0.25
local function plant_step(dt)
    local cmd = written[2003]
    if cmd == nil then return end
    local target = (cmd - AXIS_OFFSET_TEST - MECH_BIAS) / 2.0
    pilot_args.pedals = pilot_args.pedals
        + (target - pilot_args.pedals) * (1.0 - math.exp(-dt / PLANT_TAU))
end
local function fly(seconds, hz)
    local dt = 1.0 / hz
    local t = 0.0
    while t < seconds do
        t = t + dt
        flight_control.run_flight_control(t)
        plant_step(dt)
    end
end
flight_profile.ACTIVE.write_bias_seed = { pedals = 0.0 }
pilot_args.pedals = 0.15
ap_parked = false
ap_seat = "pilot"
flight_control.request_take(1, 0.0)
fly(25.0, 60.0)
print(string.format("%.6f", flight_control.debug_get_write_bias_pedals()))
"""
        )
        lines = _run(driver)
        assert abs(float(lines[0]) - 0.2) <= 0.03


class TestSauLossLamp:
    """BL-21 stage 3, point 6: argument 783 (`lamp_AP_pitch_roll_on`,
    ED's `Devices_specs/MainPanel/lamps.lua`), lit exactly when the SAU
    pitch and bank channels are on -- settled from the cockpit, not a
    probe. Optional (`mode1_axes.sau_loss_arg`); the Mi-24P's shipped
    profile never sets it, so every test here configures a synthetic
    profile that does, through the same pattern `TestAffineAxisMapping`
    uses."""

    def _configure_with_sau_loss_arg(self) -> str:
        return (
            f'local base = dofile("{_MI24P_PROFILE_LUA.as_posix()}")\n'
            "base.mode1_axes.sau_loss_arg = 783\n"
            "flight_control.configure(base)\n"
        )

    def _fly_dark_for(self, seconds: float, *, step: float = 0.1) -> str:
        steps = round(seconds / step)
        return (
            f"for i = 1, {steps} do\n"
            f"    flight_control.run_flight_control(0.1 + i * {step})\n"
            "end\n"
        )

    def test_a_lit_lamp_never_hands_back(self) -> None:
        driver = (
            self._configure_with_sau_loss_arg()
            + "sau_lamp_raw = 1.0\n"
            + "pilot_args.pitch = 0.5\n"
            + "ap_parked = false\n"
            + 'ap_seat = "pilot"\n'
            + "flight_control.request_take(1, 0.0)\n"
            + "flight_control.run_flight_control(0.1)\n"
            + self._fly_dark_for(2.0)
            + "flight_control.push_flight_control_state(2.1)\n"
            + "print(sent_lines[#sent_lines])\n"
        )
        line = _run(driver)[0]
        assert _field(line, "fc_mode") == "active"
        assert _field(line, "fc_release_reason") is None

    def test_a_sustained_dark_lamp_hands_back_after_the_debounce(self) -> None:
        """0.5 s continuously dark, not instant -- the debounce."""
        driver = (
            self._configure_with_sau_loss_arg()
            + "sau_lamp_raw = 1.0\n"
            + "pilot_args.pitch = 0.5\n"
            + "ap_parked = false\n"
            + 'ap_seat = "pilot"\n'
            + "flight_control.request_take(1, 0.0)\n"
            + "flight_control.run_flight_control(0.1)\n"
            + "sau_lamp_raw = 0.0\n"
            + self._fly_dark_for(1.0)
            + "flight_control.push_flight_control_state(1.1)\n"
            + "print(sent_lines[#sent_lines])\n"
        )
        line = _run(driver)[0]
        assert _field(line, "fc_mode") == "off"
        assert _field(line, "fc_release_reason") == "sau_lost"

    def test_dark_under_the_debounce_does_not_yet_hand_back(self) -> None:
        driver = (
            self._configure_with_sau_loss_arg()
            + "sau_lamp_raw = 1.0\n"
            + "pilot_args.pitch = 0.5\n"
            + "ap_parked = false\n"
            + 'ap_seat = "pilot"\n'
            + "flight_control.request_take(1, 0.0)\n"
            + "flight_control.run_flight_control(0.1)\n"
            + "sau_lamp_raw = 0.0\n"
            + self._fly_dark_for(0.3)
            + "flight_control.push_flight_control_state(0.4)\n"
            + "print(sent_lines[#sent_lines])\n"
        )
        line = _run(driver)[0]
        assert _field(line, "fc_mode") == "active"
        assert _field(line, "fc_release_reason") is None

    def test_a_brief_flicker_does_not_hand_back(self) -> None:
        """Dark for less than the debounce, then lit again -- the timer
        starts over, it does not carry across the lit frame."""
        driver = (
            self._configure_with_sau_loss_arg()
            + "sau_lamp_raw = 1.0\n"
            + "pilot_args.pitch = 0.5\n"
            + "ap_parked = false\n"
            + 'ap_seat = "pilot"\n'
            + "flight_control.request_take(1, 0.0)\n"
            + "flight_control.run_flight_control(0.1)\n"
            + "sau_lamp_raw = 0.0\n"
            + self._fly_dark_for(0.3)
            + "sau_lamp_raw = 1.0\n"
            + self._fly_dark_for(0.5)
            + "flight_control.push_flight_control_state(0.9)\n"
            + "print(sent_lines[#sent_lines])\n"
        )
        line = _run(driver)[0]
        assert _field(line, "fc_mode") == "active"
        assert _field(line, "fc_release_reason") is None

    def test_a_missing_reading_throughout_is_not_a_loss(self) -> None:
        """`sau_lamp_raw` stays `nil` (never set) -- a missing reading,
        not dark -- the whole flight through, well past the debounce."""
        driver = (
            self._configure_with_sau_loss_arg()
            + "pilot_args.pitch = 0.5\n"
            + "ap_parked = false\n"
            + 'ap_seat = "pilot"\n'
            + "flight_control.request_take(1, 0.0)\n"
            + "flight_control.run_flight_control(0.1)\n"
            + self._fly_dark_for(2.0)
            + "flight_control.push_flight_control_state(2.1)\n"
            + "print(sent_lines[#sent_lines])\n"
        )
        line = _run(driver)[0]
        assert _field(line, "fc_mode") == "active"
        assert _field(line, "fc_release_reason") is None

    def test_a_dimmed_lamp_still_reads_lit(self) -> None:
        """0.02 to 0.1 -- a float brightness scale, dimmed but
        above the floating-point epsilon -- still lit."""
        driver = (
            self._configure_with_sau_loss_arg()
            + "sau_lamp_raw = 0.05\n"
            + "pilot_args.pitch = 0.5\n"
            + "ap_parked = false\n"
            + 'ap_seat = "pilot"\n'
            + "flight_control.request_take(1, 0.0)\n"
            + "flight_control.run_flight_control(0.1)\n"
            + self._fly_dark_for(2.0)
            + "flight_control.push_flight_control_state(2.1)\n"
            + "print(sent_lines[#sent_lines])\n"
        )
        line = _run(driver)[0]
        assert _field(line, "fc_mode") == "active"
        assert _field(line, "fc_release_reason") is None

    def test_floating_point_noise_around_zero_still_reads_dark(self) -> None:
        """0.000001 -- within the epsilon of exactly 0 -- reads dark,
        same as a true 0.0, and hands back once sustained."""
        driver = (
            self._configure_with_sau_loss_arg()
            + "sau_lamp_raw = 1.0\n"
            + "pilot_args.pitch = 0.5\n"
            + "ap_parked = false\n"
            + 'ap_seat = "pilot"\n'
            + "flight_control.request_take(1, 0.0)\n"
            + "flight_control.run_flight_control(0.1)\n"
            + "sau_lamp_raw = 0.000001\n"
            + self._fly_dark_for(1.0)
            + "flight_control.push_flight_control_state(1.1)\n"
            + "print(sent_lines[#sent_lines])\n"
        )
        line = _run(driver)[0]
        assert _field(line, "fc_mode") == "off"
        assert _field(line, "fc_release_reason") == "sau_lost"

    def test_a_take_already_off_is_refused_p6(self) -> None:
        """The SAU already off (lamp dark) at the moment of a take
        attempt: refused through the existing path, stays off -- never
        takes then immediately hands back."""
        driver = (
            self._configure_with_sau_loss_arg()
            + "sau_lamp_raw = 0.0\n"
            + "ap_parked = false\n"
            + 'ap_seat = "pilot"\n'
            + "flight_control.request_take(1, 0.0)\n"
            + "flight_control.push_flight_control_state(0.0)\n"
            + "print(sent_lines[#sent_lines])\n"
        )
        line = _run(driver)[0]
        assert _field(line, "fc_mode") == "off"
        assert _field(line, "fc_refuse_cause") == "sau_off"

    def test_a_take_already_off_returns_the_refusal_the_ack_speaks(self) -> None:
        """BL-21 stage 2f review, item 8: `request_take`'s own return value
        (`{refused = "precondition"}`), not just the status-line fields above --
        `flight_desired.lua`'s `handle_flight_command` turns this straight into
        `push_ack(seq, "r", "precondition")` (no `taking` edge at all, since
        `fc_mode` never leaves "off"), which `body-layer`'s `resolve_pending_take`
        speaks as "Unable, not ready." for any refusal detail
        (`test_flight_authority.TestResolvePendingTake.
        test_refused_speaks_unable_not_ready_non_urgently_and_clears` already
        uses this exact "precondition" detail) -- a voice take or a debug-flight
        one alike, both reaching `request_take` through the same wire `take`
        request."""
        driver = (
            self._configure_with_sau_loss_arg()
            + "sau_lamp_raw = 0.0\n"
            + "ap_parked = false\n"
            + 'ap_seat = "pilot"\n'
            + "local result = flight_control.request_take(1, 0.0)\n"
            + 'print(type(result) == "table" and tostring(result.refused) or tostring(result))\n'
        )
        assert _run(driver)[0] == "precondition"

    def test_a_take_with_a_missing_reading_is_not_refused(self) -> None:
        """A missing reading at the moment of take is never a loss --
        it must not refuse the take either."""
        driver = (
            self._configure_with_sau_loss_arg()
            + "ias_mps = 150.0 / 3.6\n"
            + "ap_parked = false\n"
            + 'ap_seat = "pilot"\n'
            + "flight_control.request_take(1, 0.0)\n"
            + "flight_control.push_flight_control_state(0.0)\n"
            + "print(sent_lines[#sent_lines])\n"
        )
        line = _run(driver)[0]
        assert _field(line, "fc_mode") == "taking"
        assert _field(line, "fc_refuse_cause") is None

    def test_the_mi24p_profile_has_no_lamp_to_monitor(self) -> None:
        """No `sau_loss_arg` at all (the real, shipped Mi-24P profile,
        never reconfigured here): a dark reading changes nothing --
        there is no off switch for its SAU to lose."""
        driver = (
            "sau_lamp_raw = 0.0\n"
            + "pilot_args.pitch = 0.5\n"
            + "ap_parked = false\n"
            + 'ap_seat = "pilot"\n'
            + "flight_control.request_take(1, 0.0)\n"
            + "flight_control.run_flight_control(0.1)\n"
            + self._fly_dark_for(2.0)
            + "flight_control.push_flight_control_state(2.1)\n"
            + "print(sent_lines[#sent_lines])\n"
        )
        line = _run(driver)[0]
        assert _field(line, "fc_mode") == "active"
        assert _field(line, "fc_release_reason") is None


class TestReleaseClearsHeldGoalsAcrossRetake:
    def test_release_then_retake_reports_no_held_goal(self) -> None:
        """review-m1.md Required Fix 1: a held heading/altitude/speed
        goal from a prior session must not survive into the next take --
        `current_crew_state`'s HOLD-until-known gates rely on `held_*`
        reading `None` until a fresh goal is commanded this activation."""
        driver = """
pilot_args.pitch = 0.1
ap_parked = false
ap_seat = "pilot"
flight_control.request_take(1, 0.0)
flight_control.run_flight_control(0.1)
set_desired(2, { heading_deg = 90.0, alt_m = 500.0, alt_ref = "baro", ias_kmh = 150.0 })
flight_control.run_flight_control(0.2)
flight_control.request_release(3)
flight_control.run_flight_control(0.3)
flight_control.request_take(4, 0.4)
flight_control.run_flight_control(0.4)
-- BL-16 Stage 3: the SAME stamp (2) the first session already applied
-- is still sitting in the (shared, test-only) mock `desired` after the
-- retake -- if `request_release` left `fc_applied_stamp_hdg` un-
-- cleared, this frame's `apply_desired_changes_to_law` would treat
-- stamp 2 as already-applied and never seed the fresh session's law
-- from it at all, even though it is seeded fresh from `desired`
-- directly at the take itself (`build_take_seed`) -- so this checks
-- the *next* frame's poll does not clobber that seed by skipping a
-- stamp it has (wrongly) already seen.
flight_control.run_flight_control(0.5)
flight_control.push_flight_control_state(0.5)
print(sent_lines[#sent_lines])
"""
        lines = _run(driver)
        retaken_line = lines[0]
        # The fresh take's own law carries `desired.heading_deg` (90.0,
        # stamped 2, from `build_take_seed`, never a stale previous-
        # session value) all the way through, confirmed via the
        # measured telemetry fallback being bypassed in favour of it --
        # `fc_mode` alone over two more frames is the simplest available
        # signal this mock can observe (the mock exposes no `fc_goal_*`
        # wire mirror any more; that concern moved to `flight_desired.
        # lua`'s own `clear_desired()`, covered by `test_flight_desired_
        # lua.py`'s `TestEdgeSeeding`/`TestResetAndStop`).
        assert _field(retaken_line, "fc_mode") == "active"


# BL-16 Stage 3 (`plans/flight-desired-state/plan.md`): `fc_take_seq`/
# `fc_goal_seq`/`fc_last_cmd_seq` are gone from this module's wire line
# entirely -- the staleness floor (`fd_epoch`/`fd_last_seq`) and the ack
# ring (`fd_acks`) live in `flight_desired.lua` now, which `request_
# take`/`request_release` are called FROM, never duplicating that check
# at this layer. The tests that used to pin that floor here
# (`TestRepeatedTakeWhileAlreadyFlyingStillAcks`, `TestBadBoundRejects
# WholeMessage`'s stale-seq case, `TestLastCmdSeqEchoSurvivesOnStop`) are
# removed -- their own concern is now `test_flight_desired_lua.py`'s
# `TestSetRequest` (epoch/seq/stale/bounds refusal) and `handle_flight_
# command`'s own dedup. `TestBadBoundRejectsWholeMessage`'s `limits`-
# bounds case moved to the lease (`TestStage2SelfArmAndLease` already
# covers `handle_flight_lease_command`'s own `AC-B14` rejection).


class TestBodyLayerStartReset:
    """BL-16 sortie 2026-11-20 (`docs/acceptance/
    2026-11-20-sortie-feedback.md`) -- `flight_control.reset`, the
    body-layer process-start reset."""

    def test_reset_releases_axes_and_echoes_the_epoch(self) -> None:
        driver = """
pilot_args.pitch = 0.5
ap_parked = false
ap_seat = "pilot"
flight_control.request_take(1, 0.0)
flight_control.run_flight_control(0.1)
flight_control.push_flight_control_state(0.1)
flight_control.reset(99)
written = {}
flight_control.run_flight_control(0.2)
flight_control.push_flight_control_state(0.2)
print(sent_lines[#sent_lines - 1])
print(sent_lines[#sent_lines])
print(written[2001] == nil)
"""
        lines = _run(driver)
        before_reset_line, after_reset_line, nothing_written = (
            lines[0],
            lines[1],
            lines[2],
        )
        # Before the reset: mode 1 is genuinely flying, no epoch echoed
        # yet.
        assert _field(before_reset_line, "fc_mode") == "active"
        assert _field(before_reset_line, "fc_reset_epoch") is None
        # After `reset(99)`: mode off (axes released -- confirmed below
        # by `run_flight_control` writing nothing further), and the
        # epoch echoed back.
        assert _field(after_reset_line, "fc_mode") == "off"
        assert _field(after_reset_line, "fc_reset_epoch") == "99"
        # `run_flight_control` after the reset writes nothing -- the
        # same "release stops writing" behaviour `TestReleaseStopsWrites
        # SameFrame` already proves for an ordinary release.
        assert nothing_written == "true"

    def test_reset_is_idempotent_and_freely_resendable(self) -> None:
        """Body-layer resends the reset while unconfirmed -- applying
        the same epoch twice must have no further effect."""
        driver = """
ap_parked = false
ap_seat = "pilot"
flight_control.reset(5)
flight_control.reset(5)
flight_control.push_flight_control_state(0.1)
print(sent_lines[#sent_lines])
"""
        lines = _run(driver)
        assert _field(lines[0], "fc_mode") == "off"
        assert _field(lines[0], "fc_reset_epoch") == "5"


class TestReleaseStopsWritesSameFrame:
    def test_release_stops_writing_in_the_same_frame(self) -> None:
        driver = """
pilot_args.pitch = 0.5
ap_parked = false
ap_seat = "pilot"
flight_control.request_take(1, 0.0)
flight_control.run_flight_control(0.1)
written = {}
flight_control.request_release(2)
flight_control.run_flight_control(0.2)
flight_control.push_flight_control_state(0.2)
print(sent_lines[#sent_lines])
print(written[2001] == nil)
"""
        lines = _run(driver)
        status_line, nothing_written = lines[0], lines[1]
        assert _field(status_line, "fc_mode") == "off"
        assert _field(status_line, "fc_release_reason") == "stop"
        assert nothing_written == "true"


class TestParkMovesActiveToArmedWithNoWrite:
    def test_park_edge_while_active_self_arms_with_no_write(self) -> None:
        driver = """
pilot_args.pitch = 0.5
ap_parked = false
ap_seat = "pilot"
flight_control.request_take(1, 0.0)
flight_control.run_flight_control(0.1)
written = {}
ap_parked = true
flight_control.run_flight_control(0.2)
flight_control.push_flight_control_state(0.2)
print(sent_lines[#sent_lines])
print(written[2001] == nil)
"""
        lines = _run(driver)
        status_line, nothing_written = lines[0], lines[1]
        assert _field(status_line, "fc_mode") == "armed"
        assert nothing_written == "true"


class TestUnparkTakeRefusals:
    def test_accepted_below_80_kmh_no_hand_back(self) -> None:
        """BL-16 lift-vector law, Stage LV-1 (U1/U8): the 80 km/h
        unpark-take refusal is gone entirely -- `check_unpark_
        preconditions` no longer reads IAS at all. An unpark at any
        airspeed is accepted; only on-ground still refuses."""
        driver = """
ap_parked = true
ap_seat = "operator"
flight_control.handle_flight_lease_command(
    '{"op":"flight_lease","epoch":1,'
    .. '"limits":{"on_ground_agl_threshold_m":10.0,"arm_lease_s":3.0}}',
    0.0)
flight_control.run_flight_control(0.05)
ias_mps = 20.0 / 3.6
ap_parked = false
flight_control.run_flight_control(0.1)
flight_control.push_flight_control_state(0.1)
print(sent_lines[#sent_lines])
"""
        lines = _run(driver)
        status_line = lines[0]
        assert _field(status_line, "fc_mode") == "active"
        assert _field(status_line, "fc_refuse_cause") is None

    def test_refused_with_a_stale_lease(self) -> None:
        driver = """
ap_parked = true
ap_seat = "operator"
flight_control.handle_flight_lease_command(
    '{"op":"flight_lease","epoch":1,'
    .. '"limits":{"on_ground_agl_threshold_m":10.0,"arm_lease_s":1.0}}',
    0.0)
flight_control.run_flight_control(0.05)
ap_parked = false
flight_control.run_flight_control(5.0)  -- well past the 1 s lease
flight_control.push_flight_control_state(5.0)
print(sent_lines[#sent_lines])
"""
        lines = _run(driver)
        status_line = lines[0]
        assert _field(status_line, "fc_mode") == "off"
        assert _field(status_line, "fc_refuse_cause") == "lease"

    def test_refusal_still_available_via_the_flag(self) -> None:
        """The `UNPARK_TAKE_ENABLED` kill-switch itself is kept, not
        deleted (coordinator direction, 2026-11-18) -- this pins that the
        "disabled" cause still exists as a value `fc_refuse_cause` can
        take, by reading it straight off the module source rather than
        through a test seam (the constant is a true Lua local, with no
        exported setter, and none should be added for a one-line flag
        this project may want to flip back from live DCS evidence
        without a deploy)."""
        source = _FLIGHT_CONTROL_LUA.read_text(encoding="utf-8")
        assert 'fc_refuse_cause = "disabled"' in source
        assert re.search(r"local UNPARK_TAKE_ENABLED\s*=\s*true", source) is not None


class TestUnparkTakeCaptureTiming:
    """M0-J (flight 9): the `parked_active` falling edge arrives after
    the two arg sets have already begun their ~1.5 s cross-fade, so a
    capture taken at the edge itself (or a sum of both sets at the
    edge) rolls/pitches the aircraft -- flight 9's J1/J2. The fix tracks
    the pilot set every frame while armed and only overwrites the
    tracked snapshot on a frame reading fully stowed (`stick_park_raw()
    >= STOWED_THRESHOLD`); the unpark-take reads that snapshot, never a
    fresh capture at the edge."""

    def test_captures_the_last_fully_stowed_frame_not_the_faded_edge(self) -> None:
        driver = """
pilot_args.roll = 0.133
ap_seat = "pilot"
ap_parked = true
ap_stick_park_raw = 1.0
flight_control.handle_flight_lease_command(
    '{"op":"flight_lease","epoch":1,'
    .. '"limits":{"on_ground_agl_threshold_m":10.0,"arm_lease_s":3.0}}',
    0.0)
-- Self-arms this frame (off -> armed) -- that transition itself
-- consumes the whole frame (BL-16 Stage 2's own self-arm branch
-- `return`s immediately), so the stowed-capture tracking below needs
-- one more frame before it ever runs.
flight_control.run_flight_control(0.1)
-- A frame fully stowed: tracked.
flight_control.run_flight_control(0.15)
-- The fade begins: the arg set and the raw stow value both fall
-- together, exactly as flight 9 measured (roll 0.133 -> 0.086, raw
-- 1.0 -> 0.85) -- and the edge (`is_parked() == false`) lands here.
pilot_args.roll = 0.086
ap_stick_park_raw = 0.85
ap_parked = false
flight_control.run_flight_control(0.2)
flight_control.push_flight_control_state(0.2)
print(sent_lines[#sent_lines])
print(string.format("%.6f", written[2002]))
"""
        lines = _run(driver)
        status_line, roll_written = lines[0], lines[1]
        assert _field(status_line, "fc_mode") == "active"
        assert _field(status_line, "fc_refuse_cause") is None
        # The tracked 0.133, not the faded 0.086 read at the edge frame.
        assert abs(float(roll_written) - 0.133) <= 0.0011

    def test_a_seat_gate_edge_has_no_fade_and_gets_the_same_value(self) -> None:
        """J3: a seat-gate edge (operator -> pilot while parked) has no
        fade -- `stick_park_raw()` stays at 1.0 throughout, so the
        tracked snapshot and an edge-frame read are the same value. No
        special-case code exists for this; this pins that the one
        tracking mechanism already covers it."""
        driver = """
pilot_args.roll = 0.222
ap_seat = "pilot"
ap_parked = true
ap_stick_park_raw = 1.0
flight_control.handle_flight_lease_command(
    '{"op":"flight_lease","epoch":1,'
    .. '"limits":{"on_ground_agl_threshold_m":10.0,"arm_lease_s":3.0}}',
    0.0)
flight_control.run_flight_control(0.1)
-- No fade -- raw852 stays at 1.0 through the edge.
ap_parked = false
flight_control.run_flight_control(0.2)
flight_control.push_flight_control_state(0.2)
print(sent_lines[#sent_lines])
print(string.format("%.6f", written[2002]))
"""
        lines = _run(driver)
        status_line, roll_written = lines[0], lines[1]
        assert _field(status_line, "fc_mode") == "active"
        assert abs(float(roll_written) - 0.222) <= 0.0011

    def test_tracked_capture_does_not_leak_into_the_next_armed_session(self) -> None:
        """The same leak class `fc_goal_*`'s release fix guards against
        (review-m1.md Required Fix 1): a stale stowed-pilot snapshot
        from one armed session must not survive into the next one that
        never itself reached the stowed threshold."""
        driver = """
pilot_args.roll = 0.5
ap_seat = "pilot"
ap_parked = true
ap_stick_park_raw = 1.0
flight_control.handle_flight_lease_command(
    '{"op":"flight_lease","epoch":1,'
    .. '"limits":{"on_ground_agl_threshold_m":10.0,"arm_lease_s":3.0}}',
    0.0)
flight_control.run_flight_control(0.1)
ap_parked = false
flight_control.run_flight_control(0.2)
-- Release, then re-arm without ever reaching the stowed threshold this
-- session -- and the player has since moved the stick.
flight_control.request_release(2)
flight_control.run_flight_control(0.3)
pilot_args.roll = 0.9
ap_parked = true
ap_stick_park_raw = 0.5
flight_control.handle_flight_lease_command(
    '{"op":"flight_lease","epoch":1,'
    .. '"limits":{"on_ground_agl_threshold_m":10.0,"arm_lease_s":3.0}}',
    0.4)
flight_control.run_flight_control(0.4)
ap_parked = false
flight_control.run_flight_control(0.5)
flight_control.push_flight_control_state(0.5)
print(sent_lines[#sent_lines])
print(string.format("%.6f", written[2002]))
"""
        lines = _run(driver)
        status_line, roll_written = lines[0], lines[1]
        assert _field(status_line, "fc_mode") == "active"
        # The fresh read (0.9), never the first session's tracked 0.5.
        assert abs(float(roll_written) - 0.9) <= 0.0011


class TestUnparkTakeSeedsFromMode2SetTargets:
    """BL-16 sortie 2026-11-20 (`plans/flight-control/debug.md`) -- the
    crash this report diagnoses: an unpark mid-break with no seed reads
    the AI-wheel's own held heading as if it were a raw-stick bank the
    pilot had just rolled into on purpose. **BL-16 Stage 3**: the fix
    now reads `flight_desired.get()` (the one `desired` table) for an
    unpark take only, never a voice take -- `build_take_seed`'s own
    verbatim-carry branch (`fc_take_origin == "unpark"`), replacing the
    pre-Stage-3 direct `ai_pilot_wheel.held_targets()` read. This covers
    the wiring end to end through `run_flight_control`, using
    `fc_in_band_heading` as the one wire field that reflects the law's
    internal heading mode/goal."""

    def test_unpark_take_adopts_the_held_heading_not_the_measured_one(self) -> None:
        """`in_band_heading` starts `false` unconditionally at
        `law_init_at_take` (it is `law_update`'s own computation) --
        several frames at a constant measured heading let it settle
        before either assertion, the same way the toy-plant suite runs
        the law forward rather than reading the take frame alone."""
        driver = """
heading_rad = math.rad(123.0)
bank_rad = math.rad(2.0)  -- well under the 5 deg takeover threshold
ap_seat = "operator"
ap_parked = true
ap_held = { heading_deg = 45.0 }
-- BL-16 Stage 3: the unpark-take seed now comes from `flight_desired.
-- get()`, never `ai_pilot_wheel.held_targets()` directly -- in the real
-- module this is populated by `flight_desired.lua`'s own `reseed_from_
-- overlay` at the off->m2 edge; this mock stands in for that same
-- effect directly on the shared `desired` table.
set_desired(1, { heading_deg = 45.0 })
flight_control.handle_flight_lease_command(
    '{"op":"flight_lease","epoch":1,'
    .. '"limits":{"on_ground_agl_threshold_m":10.0,"arm_lease_s":3.0}}',
    0.0)
flight_control.run_flight_control(0.1)
ap_parked = false
flight_control.run_flight_control(0.2)
for i = 1, 50 do
    flight_control.run_flight_control(0.2 + i * 0.05)
end
flight_control.push_flight_control_state(5.0)
print(sent_lines[#sent_lines])
"""
        lines = _run(driver)
        status_line = lines[0]
        assert _field(status_line, "fc_mode") == "active"
        # Heading mode converges to the *held* 45, not the *measured*
        # 123 -- a 78 deg error is nowhere near the 5 deg band, even
        # though bank alone would have picked heading mode either way,
        # and the mock's own `heading_rad` never moves on its own.
        assert _field(status_line, "fc_in_band_heading") == "false"

    def test_voice_take_ignores_the_held_heading(self) -> None:
        """Same held value, same measured heading, but a voice take --
        Decision 24's own bank-at-capture rule still governs, unaffected
        by whatever the AI wheel happens to be set to, so the goal is
        the measured heading and the error settles at zero."""
        driver = """
heading_rad = math.rad(123.0)
bank_rad = math.rad(2.0)
ap_seat = "pilot"
ap_parked = false
ap_held = { heading_deg = 45.0 }
flight_control.request_take(1, 0.0)
flight_control.run_flight_control(0.1)
for i = 1, 50 do
    flight_control.run_flight_control(0.1 + i * 0.05)
end
flight_control.push_flight_control_state(5.0)
print(sent_lines[#sent_lines])
"""
        lines = _run(driver)
        status_line = lines[0]
        assert _field(status_line, "fc_mode") == "active"
        assert _field(status_line, "fc_in_band_heading") == "true"


class TestVoiceTakeSetDuringTakingSurvivesTheSeed:
    """Review-fix round (`plans/flight-desired-state/review-s3.md`
    Required Fix 2): the plan's own Stage 3 test, "a set during `taking`
    survives the seed" (`build_take_seed`'s voice-take branch, `desired.
    stamp_hdg/alt/spd > take_seq`) -- a command given in the same breath
    as "you have controls." Driven by sending `set_desired` with a
    higher `seq` *while* `fc_mode == "taking"`, i.e. after `request_
    take` but before the `run_flight_control` call that resolves it --
    the window no existing driver in this file exercises (every other
    `request_take` driver either resolves in the same call or sends its
    `set_desired` only once the take has already resolved)."""

    def test_a_heading_set_during_taking_survives_the_seed(self) -> None:
        """Measured heading stays at 123 for the whole run (the mock
        never moves it); `law_init_at_take`'s own fallback would adopt
        that measured value with no seed. If the seed set during
        `taking` is adopted instead, the law's goal (45) and the
        unmoving measured value (123) never agree, so `fc_in_band_
        heading` stays `false` even after settling -- the same
        differentiating assertion `TestUnparkTakeSeedsFromMode2
        SetTargets` already uses for its own seed-adoption check."""
        driver = """
heading_rad = math.rad(123.0)
bank_rad = math.rad(2.0)  -- under the 5 deg takeover threshold
ap_seat = "pilot"
ap_parked = false
flight_control.request_take(1, 0.0)
-- Sent while fc_mode == "taking" (not yet resolved) -- "you have
-- controls, heading 045" in one breath. `seq=2 > take_seq=1`.
set_desired(2, { heading_deg = 45.0 })
flight_control.run_flight_control(0.1)
for i = 1, 50 do
    flight_control.run_flight_control(0.1 + i * 0.05)
end
flight_control.push_flight_control_state(5.0)
print(sent_lines[#sent_lines])
"""
        lines = _run(driver)
        status_line = lines[0]
        assert _field(status_line, "fc_mode") == "active"
        assert _field(status_line, "fc_in_band_heading") == "false"

    def test_a_set_stamped_at_or_before_take_seq_does_not_survive(self) -> None:
        """Control: `seq == take_seq` (not strictly after it) is the
        pre-existing desired value at the moment of take, not a
        same-breath command -- `build_take_seed`'s own `>` comparison
        excludes it, so the law falls back to the measured default and
        converges in-band."""
        driver = """
heading_rad = math.rad(123.0)
bank_rad = math.rad(2.0)
ap_seat = "pilot"
ap_parked = false
set_desired(1, { heading_deg = 45.0 })
flight_control.request_take(1, 0.0)
flight_control.run_flight_control(0.1)
for i = 1, 50 do
    flight_control.run_flight_control(0.1 + i * 0.05)
end
flight_control.push_flight_control_state(5.0)
print(sent_lines[#sent_lines])
"""
        lines = _run(driver)
        status_line = lines[0]
        assert _field(status_line, "fc_mode") == "active"
        assert _field(status_line, "fc_in_band_heading") == "true"


class TestVoiceTakeLiveSeatCapture:
    """M0-J (flight 9): the camera seat is not the live-controls seat --
    the operator set can read zero while the player sits there, before
    requesting control, with the pilot set holding the live inputs. The
    fix captures the live (non-zero) set regardless of camera seat, and
    the last steady set if both read live (a cross-fade)."""

    def test_captures_the_live_pilot_set_with_the_camera_in_the_operator_seat(
        self,
    ) -> None:
        driver = """
pilot_args.pitch = 0.229
operator_args.pitch = 0.0
ap_seat = "operator"
ap_parked = false
flight_control.request_take(1, 0.0)
flight_control.run_flight_control(0.1)
flight_control.push_flight_control_state(0.1)
print(sent_lines[#sent_lines])
print(string.format("%.6f", written[2001]))
"""
        lines = _run(driver)
        status_line, pitch_written = lines[0], lines[1]
        assert _field(status_line, "fc_mode") == "active"
        # The live pilot set (0.229), never the all-zero operator set
        # the camera happened to be in.
        assert abs(float(pitch_written) - 0.229) <= 0.0011

    def test_both_seats_live_captures_the_players_own_seat_not_a_snapshot(
        self,
    ) -> None:
        """User rule, 2026-11-24 (`plans/flight-lift-vector/debug-2026-
        11-24b.md`): "controls must be read and written from which ever
        seat player is in". Replaces the M0-J test that preferred the
        last-steady snapshot when both seats read live: with the
        player's seat known and live, its own current values are
        captured, never an older snapshot and never the other seat."""
        driver = """
pilot_args.pitch = 0.3
pilot_args.pedals = 0.0
operator_args.pitch = 0.0
ap_seat = "pilot"
ap_parked = false
-- A steady frame: only the pilot set is live. Snapshot tracked.
flight_control.run_flight_control(0.0)
-- Now both read live and the player's (pilot) pedals have moved since
-- the snapshot; the take lands on this frame.
pilot_args.pitch = 0.15
pilot_args.pedals = 0.3
operator_args.pitch = 0.2
operator_args.pedals = 0.1
flight_control.request_take(1, 0.1)
flight_control.run_flight_control(0.1)
flight_control.push_flight_control_state(0.1)
print(sent_lines[#sent_lines])
print(string.format("%.6f", written[2001]))
print(string.format("%.6f", written[2003]))
"""
        lines = _run(driver)
        status_line, pitch_written, pedal_written = lines[0], lines[1], lines[2]
        assert _field(status_line, "fc_mode") == "active"
        # The pilot set as it reads now (0.15 / 0.3), not the snapshot
        # (0.3 / 0.0) and not the operator set (0.2 / 0.1).
        assert abs(float(pitch_written) - 0.15) <= 0.0011
        # Pedal command = SIGN.pedals (-1) * captured arg, plus the
        # write-bias seed (debug-2026-11-24c).
        assert abs(float(pedal_written) - (-0.3 + _PEDAL_BIAS_SEED)) <= 0.0011

    def test_player_in_operator_seat_with_live_controls_captures_the_operator_set(
        self,
    ) -> None:
        driver = """
pilot_args.pitch = 0.25
pilot_args.pedals = 0.2
operator_args.pitch = 0.1
operator_args.pedals = -0.05
ap_seat = "operator"
ap_parked = false
flight_control.request_take(1, 0.0)
flight_control.run_flight_control(0.1)
print(string.format("%.6f", written[2001]))
print(string.format("%.6f", written[2003]))
"""
        lines = _run(driver)
        assert abs(float(lines[0]) - 0.1) <= 0.0011
        assert abs(float(lines[1]) - (0.05 + _PEDAL_BIAS_SEED)) <= 0.0011

    def test_take_debug_line_names_seat_source_and_both_seats_args(self) -> None:
        """Testing aid (`debug-2026-11-24b.md`, question 4): with the
        flight-trace flag on, a take logs the player's seat, the capture
        branch, the captured values and both seats' raw args."""
        driver = """
lfs = { writedir = function() return "/nonexistent-petrobrain-test/" end }
pilot_args.pitch = 0.2
pilot_args.pedals = 0.3
ap_seat = "pilot"
ap_parked = false
flight_control.request_take(1, 0.0)
flight_control.run_flight_control(0.1)
"""
        lines = _run(
            driver,
            patches={
                "local FLIGHT_TRACE_ENABLED = flight_trace_ok and flight_trace_check == true": (
                    "local FLIGHT_TRACE_ENABLED = true"
                ),
                '            debug_log(string.format(\n                "flight take': (
                    '            print(string.format(\n                "flight take'
                ),
            },
        )
        take_lines = [line for line in lines if line.startswith("flight take")]
        assert len(take_lines) == 1
        line = take_lines[0]
        assert "player_seat=pilot" in line
        assert "source=player_seat_pilot" in line
        assert "a1103=0.3000" in line
        assert "a1113=0.0000" in line


class TestUnparkWhileOffWritesNothing:
    def test_unpark_while_off_writes_nothing(self) -> None:
        driver = """
pilot_args.pitch = 0.9
ap_parked = true
flight_control.run_flight_control(0.0)
ap_parked = false
written = {}
flight_control.run_flight_control(0.1)
flight_control.push_flight_control_state(0.1)
print(sent_lines[#sent_lines])
print(written[2001] == nil)
"""
        lines = _run(driver)
        status_line, nothing_written = lines[0], lines[1]
        assert _field(status_line, "fc_mode") == "off"
        assert nothing_written == "true"


class TestPauseRowHolds:
    def test_a_paused_frame_rewrites_outputs_unchanged(self) -> None:
        """review-m2.md Required Fix 2: a goal applied right before the
        paused frame gives the shaper a real tracking error to move
        against if it were (wrongly) advanced -- a bare `~= nil` check
        cannot tell a frozen rewrite from an un-frozen one, since both
        write *something*. Written values differ frame to frame by
        exactly one wobble step even when correctly frozen (`write_
        outputs`'s alternating parity), so the two samples are compared
        within two wobble steps of each other, not for exact equality."""
        driver = """
pilot_args.pitch = 0.5
pilot_args.roll = 0.2
ap_parked = false
ap_seat = "pilot"
flight_control.request_take(1, 0.0)
flight_control.run_flight_control(10.0)
-- A goal that disagrees with the captured heading: if the pause branch
-- wrongly advanced the law instead of freezing it, this is what the
-- shaper would move against -- deliberately only written into the mock
-- `desired` here, not yet applied (`apply_desired_changes_to_law` only
-- runs on a non-paused active frame, same as the real module).
set_desired(2, { heading_deg = 90.0 })
local before_pitch = written[2001]
local before_roll = written[2002]
written = {}
-- dt <= 0 (a paused frame: model time did not advance).
flight_control.run_flight_control(10.0)
print(string.format("%.6f", before_pitch))
print(string.format("%.6f", written[2001]))
print(string.format("%.6f", before_roll))
print(string.format("%.6f", written[2002]))
"""
        lines = _run(driver)
        before_pitch, after_pitch, before_roll, after_roll = (float(v) for v in lines)
        assert abs(after_pitch - before_pitch) <= 0.0021
        assert abs(after_roll - before_roll) <= 0.0021

    def test_a_huge_frame_jump_also_rewrites_rather_than_shaping(self) -> None:
        driver = """
pilot_args.pitch = 0.5
pilot_args.roll = 0.2
ap_parked = false
ap_seat = "pilot"
flight_control.request_take(1, 0.0)
flight_control.run_flight_control(10.0)
set_desired(2, { heading_deg = 90.0 })
local before_pitch = written[2001]
local before_roll = written[2002]
written = {}
flight_control.run_flight_control(50.0)  -- dt = 40s, above DT_CAP
flight_control.push_flight_control_state(50.0)
print(sent_lines[#sent_lines])
print(string.format("%.6f", before_pitch))
print(string.format("%.6f", written[2001]))
print(string.format("%.6f", before_roll))
print(string.format("%.6f", written[2002]))
"""
        lines = _run(driver)
        status_line = lines[0]
        before_pitch, after_pitch, before_roll, after_roll = (
            float(v) for v in lines[1:]
        )
        assert _field(status_line, "fc_mode") == "active"
        assert abs(after_pitch - before_pitch) <= 0.0021
        assert abs(after_roll - before_roll) <= 0.0021

    def test_the_resume_frame_after_a_huge_jump_takes_no_giant_law_step(self) -> None:
        """BL-16 lift-vector law, Stage LV-1 fix (review-lv1.md, required
        fix 1, plan amendment "Pause... no integrator step on the resume
        frame beyond the existing DT_CAP rule"). `law_update` now runs on
        its own schedule with `dt` = time since it last ran -- without a
        guard, a huge jump that happens AFTER `law_update` has already
        run at least once (so `fc_law_last_update_t` is a real, stale
        timestamp going into the jump -- the jump frame itself is frozen,
        covered by the test above, and never touches it) would feed that
        whole multi-second gap into the very next `law_update` call as
        its own `dt`.

        Confirmed as a real defect by running this exact driver with the
        guard removed before writing this test, instrumented with
        `debug_scheduling_counts()`: `law_update` does not fire on the
        very first resume frame -- the jump also re-primes the
        (unrelated, pre-existing) un-primed-estimator gate, which defers
        `law_update`'s own first post-jump call by several frames while
        the estimator re-primes -- but once it does fire, pitch jumps
        from ~0.499 to ~0.53 in that one step and keeps climbing, where
        the guarded version stays flat at ~0.499-0.501 (wobble only)
        throughout. This driver therefore runs enough resume frames to
        reach past that deferred first call, not just the first one."""
        driver = """
pilot_args.pitch = 0.5
pilot_args.roll = 0.2
ap_parked = false
ap_seat = "pilot"
flight_control.request_take(1, 0.0)
flight_control.run_flight_control(10.0)
set_desired(2, { heading_deg = 90.0 })
-- A few ordinary frames first, so `law_update` actually runs at least
-- once and `fc_law_last_update_t` holds a real (soon-to-be-stale)
-- timestamp -- the take frame itself never calls `law_update` (bit-
-- exact), so without this, the jump below would hit a `nil` schedule
-- and never exercise the guard at all.
local t = 10.0
for _ = 1, 20 do
    t = t + 1.0 / 140.0
    flight_control.run_flight_control(t)
end
local before_pitch = written[2001]
local before_roll = written[2002]
written = {}
-- The jump: dt = 40s, above DT_CAP, frozen (the test above covers this
-- frame itself). `fc_law_last_update_t` is untouched -- now 40s stale.
t = t + 40.0
flight_control.run_flight_control(t)
written = {}
-- Ten ordinary resume frames (~1/140 s each) -- enough to get past the
-- few frames the (unrelated) un-primed-estimator gate defers `law_
-- update`'s own first post-jump call by. Without the DT_CAP guard on
-- `law_dt`, that first call sees `law_dt` ~= 40s instead of ~1/140 s.
for _ = 1, 10 do
    t = t + 1.0 / 140.0
    flight_control.run_flight_control(t)
end
print(string.format("%.6f", before_pitch))
print(string.format("%.6f", written[2001]))
print(string.format("%.6f", before_roll))
print(string.format("%.6f", written[2002]))
"""
        lines = _run(driver)
        before_pitch, after_pitch, before_roll, after_roll = (float(v) for v in lines)
        # Ten ordinary ~1/140 s steps can move the output by at most a
        # few frames' worth of the rate limiter (`OUTPUT_RATE_LIMIT_
        # PER_S * dt`, 4.0 * 1/140 ~= 0.0286 each) plus the wobble step
        # -- a tight bound that still passes with the guard (measured
        # delta ~0.002) and fails without it (measured ~0.03-0.04 and
        # still climbing).
        assert abs(after_pitch - before_pitch) <= 0.01
        assert abs(after_roll - before_roll) <= 0.01


class TestEnvelopeRelease:
    """BL-16 lift-vector law, Stage LV-1 (U1/U8): the low-IAS envelope
    release is gone entirely -- `check_envelope` only ever releases on
    `"dead"`/`"nan"` any more. What used to be `TestEnvelopeRelease`'s
    own positive case (`test_sustained_low_ias_releases_after_the_hold`)
    is now the negative one below."""

    def test_sustained_low_ias_never_releases_no_hand_back(self) -> None:
        # Every frame advances by 0.2 s (well under `DT_CAP`, so no
        # frame is ever treated as a pause), well past what used to be
        # `ENV_HOLD_S` (3.0 s) of sustained low IAS -- LV-1 has no
        # release left to trigger here at all.
        driver = """
pilot_args.pitch = 0.5
ap_parked = false
ap_seat = "pilot"
flight_control.request_take(1, 0.0)
flight_control.run_flight_control(0.1)
ias_mps = 20.0 / 3.6
for i = 1, 20 do
    flight_control.run_flight_control(0.1 + i * 0.2)
end
flight_control.push_flight_control_state(0.1 + 20 * 0.2)
print(sent_lines[#sent_lines])
"""
        lines = _run(driver)
        assert _field(lines[0], "fc_mode") == "active"
        assert _field(lines[0], "fc_release_reason") is None

    def test_sustained_high_bank_never_releases(self) -> None:
        """F-M1 (mode-1 batch): "remove the 30 degree limit. Set no
        limit for now" -- there is no bank-triggered release any more
        at all. A bank well past the old 30 deg ceiling, held for well
        past the old `ENV_HOLD_S`, never releases."""
        driver = """
pilot_args.pitch = 0.5
ap_parked = false
ap_seat = "pilot"
flight_control.request_take(1, 0.0)
flight_control.run_flight_control(0.1)
ias_mps = 150.0 / 3.6
bank_rad = math.rad(50.0)
for i = 1, 20 do
    flight_control.run_flight_control(0.1 + i * 0.2)
end
flight_control.push_flight_control_state(0.1 + 20 * 0.2)
print(sent_lines[#sent_lines])
"""
        lines = _run(driver)
        assert _field(lines[0], "fc_mode") == "active"
        assert _field(lines[0], "fc_release_reason") is None

    def test_momentary_low_ias_does_not_release(self) -> None:
        driver = """
pilot_args.pitch = 0.5
ap_parked = false
ap_seat = "pilot"
flight_control.request_take(1, 0.0)
flight_control.run_flight_control(0.1)
ias_mps = 20.0 / 3.6
flight_control.run_flight_control(0.2)
ias_mps = 150.0 / 3.6
flight_control.run_flight_control(0.3)
flight_control.push_flight_control_state(0.3)
print(sent_lines[#sent_lines])
"""
        lines = _run(driver)
        assert _field(lines[0], "fc_mode") == "active"


class TestReadRotorRpmPct:
    """Mode-1 batch, Decision 28 -- `read_rotor_rpm_pct()`, exported
    directly (`M.read_rotor_rpm_pct`) same as the law's own pure
    functions."""

    def test_dummy_source_returns_the_configured_dummy_value(self) -> None:
        driver = """
local pct, valid = flight_control.read_rotor_rpm_pct()
print(string.format("%.6f", pct))
print(tostring(valid))
"""
        lines = _run(driver, rotor_rpm_source="dummy")
        assert float(lines[0]) == 90.0
        assert lines[1] == "true"

    def test_arg_proxy_scales_a_good_read(self) -> None:
        """Calibrated 2026-11-25 (RPM calibration flight): gauge % =
        arg x 110, not x100 -- the 2026-11-19 guess corrected."""
        driver = """
function GetDevice(id)
    return { get_argument_value = function(self, arg)
        if arg == 42 then return 0.73 end
        return nil
    end }
end
local pct, valid = flight_control.read_rotor_rpm_pct()
print(string.format("%.6f", pct))
print(tostring(valid))
"""
        lines = _run(driver, rotor_rpm_source="arg_proxy")
        assert abs(float(lines[0]) - 80.3) < 1e-6
        assert lines[1] == "true"

    def test_arg_proxy_falls_back_to_the_dummy_on_a_bad_read(self) -> None:
        """A failed/NaN `arg_proxy` read fails soft to the dummy value
        with `valid=false` -- `read_measured()`'s own caller treats
        this the same as every other fail-soft field (does not release
        the envelope on its own)."""
        driver = """
function GetDevice(id)
    return { get_argument_value = function(self, arg) return nil end }
end
local pct, valid = flight_control.read_rotor_rpm_pct()
print(string.format("%.6f", pct))
print(tostring(valid))
"""
        lines = _run(driver, rotor_rpm_source="arg_proxy")
        assert float(lines[0]) == 90.0
        assert lines[1] == "false"


class TestAxesEnabledOnTheWire:
    def test_all_four_axes_enabled(self) -> None:
        """M0-B (flown 2026-11-18) measured the pedal write (`SIGN.
        pedals = -1.0`), so it is enabled; M0-C (collective) had its
        sign/scale measured the same flight but was kept off pending its
        own lag/VS measurement -- enabled from sortie 2026-11-20 by user
        direction instead (`docs/acceptance/2026-11-20-sortie-
        feedback.md`, "absolutely yes. Now.")."""
        driver = """
flight_control.push_flight_control_state(0.0)
print(sent_lines[#sent_lines])
"""
        lines = _run(driver)
        assert _field(lines[0], "fc_axes_pitch") == "true"
        assert _field(lines[0], "fc_axes_roll") == "true"
        assert _field(lines[0], "fc_axes_pedal") == "true"
        assert _field(lines[0], "fc_axes_collective") == "true"


class TestSlipBallStatusReadout:
    """Sortie 2026-11-20 (`aircraft-layer/research/2026-11-20-slip-ball-
    recon.md`): the slip-ball calibration readout is sent in every
    `fc_mode`, including "off" -- no `take` is ever issued in these
    drivers."""

    def test_pilot_and_operator_raw_args_reach_the_status_line(self) -> None:
        driver = """
slip_ball_pilot_raw = 0.125
slip_ball_operator_raw = -0.25
flight_control.push_flight_control_state(0.1)
print(sent_lines[#sent_lines])
"""
        lines = _run(driver)
        assert float(_field(lines[0], "fc_slip_ball_pilot_raw")) == pytest.approx(0.125)
        assert float(_field(lines[0], "fc_slip_ball_operator_raw")) == pytest.approx(
            -0.25
        )

    def test_a_nil_lo_api_cross_check_reports_null(self) -> None:
        """`LoGetSlipBallPosition` has a documented history of returning
        `nil` for at least some aircraft/version combinations (the recon
        note's finding (a)) -- the status line must still carry the two
        draw-arg readings, with the cross-check field reporting `null`,
        not dropping the whole line."""
        driver = """
slip_ball_pilot_raw = 0.4
slip_ball_lo_api = nil
flight_control.push_flight_control_state(0.1)
print(sent_lines[#sent_lines])
"""
        lines = _run(driver)
        assert _field(lines[0], "fc_slip_ball_lo_api") is None
        assert float(_field(lines[0], "fc_slip_ball_pilot_raw")) == pytest.approx(0.4)

    def test_a_present_lo_api_cross_check_reaches_the_status_line(self) -> None:
        driver = """
slip_ball_lo_api = -0.6
flight_control.push_flight_control_state(0.1)
print(sent_lines[#sent_lines])
"""
        lines = _run(driver)
        assert float(_field(lines[0], "fc_slip_ball_lo_api")) == pytest.approx(-0.6)

    def test_the_readout_reaches_the_status_line_while_mode_is_off(self) -> None:
        """No take/handover at all -- `fc_mode` stays "off", and the
        readout is still carried (the recon note's own Reproducible
        Test step 1: "so a pilot-flown calibration flight can read them
        without Petrovich holding the controls")."""
        driver = """
slip_ball_pilot_raw = 0.2
flight_control.push_flight_control_state(0.1)
print(sent_lines[#sent_lines])
"""
        lines = _run(driver)
        assert _field(lines[0], "fc_mode") == "off"
        assert float(_field(lines[0], "fc_slip_ball_pilot_raw")) == pytest.approx(0.2)

    def test_the_real_schema_parses_the_status_line(self) -> None:
        driver = """
slip_ball_pilot_raw = 0.33
slip_ball_operator_raw = -0.44
slip_ball_lo_api = 0.55
flight_control.push_flight_control_state(0.1)
print(sent_lines[#sent_lines])
"""
        line = _run(driver)[0]
        state = FlightControlState.from_dict(
            json.loads(line), received_wall_clock_s=0.0
        )
        assert state.slip_ball_pilot_raw == pytest.approx(0.33)
        assert state.slip_ball_operator_raw == pytest.approx(-0.44)
        assert state.slip_ball_lo_api == pytest.approx(0.55)


# BL-16 Stage 3: `TestSeqFieldsSurviveTheRealSchema` is removed --
# `fc_take_seq`/`fc_goal_seq`/`fc_last_cmd_seq` are gone from this wire
# line entirely (the plan's own deletions list), so the `%.5f`-vs-int
# schema hazard it pinned no longer has a field here to apply to.
# `test_flight_desired_api.py`'s own schema tests cover `fd_stamp_*`/
# `fd_epoch`/`fd_last_seq` (also `fmt_int_or_null`) on the module that
# replaced it.


class TestStage2SelfArmAndLease:
    """BL-16 Stage 2 (`plans/flight-desired-state/plan.md`, refinement
    3): the `"arm"` cmd is gone from `flight_control`; the lease moves
    to its own unnumbered `flight_lease` op, and self-arm reaches both
    `off -> armed` (new) and `active/taking -> armed` (unchanged)."""

    def test_no_lease_means_no_self_arm_from_off(self) -> None:
        """Parking with no lease ever sent leaves him `off` -- the
        player keeps the controls, same as today when no `arm` had ever
        arrived."""
        driver = """
ap_parked = true
flight_control.run_flight_control(0.1)
flight_control.push_flight_control_state(0.1)
print(sent_lines[#sent_lines])
"""
        line = _run(driver)[0]
        assert _field(line, "fc_mode") == "off"

    def test_a_stale_lease_does_not_self_arm_from_off(self) -> None:
        driver = """
flight_control.handle_flight_lease_command(
    '{"op":"flight_lease","epoch":1,'
    .. '"limits":{"on_ground_agl_threshold_m":10.0,"arm_lease_s":1.0}}',
    0.0)
ap_parked = true
flight_control.run_flight_control(5.0)  -- well past the 1 s lease
flight_control.push_flight_control_state(5.0)
print(sent_lines[#sent_lines])
"""
        line = _run(driver)[0]
        assert _field(line, "fc_mode") == "off"

    def test_lease_carries_limits_same_as_flight_control_did(self) -> None:
        """`handle_flight_lease_command` applies `limits` through the
        same `AC-B14` bounds-checked helper -- a value outside `FC_
        LIMIT_BOUNDS` rejects the whole lease message, never a partial
        apply."""
        driver = """
flight_control.handle_flight_lease_command(
    '{"op":"flight_lease","epoch":1,"limits":{"max_ias_kmh":999.0}}', 0.0)
ap_parked = true
ias_mps = 150.0 / 3.6
flight_control.run_flight_control(0.1)
flight_control.push_flight_control_state(0.1)
print(sent_lines[#sent_lines])
"""
        line = _run(driver)[0]
        # The out-of-bounds `max_ias_kmh` (LV-1 removed `min_ias_kmh`
        # from `FC_LIMIT_BOUNDS` entirely, U8) rejected the whole lease
        # message, so `fc_arm_last_t` was never set by it -- off stays
        # off (no self-arm), same as "no lease ever sent".
        assert _field(line, "fc_mode") == "off"

    def test_reset_while_parked_does_not_rearm_until_the_next_park_edge(
        self,
    ) -> None:
        """Required Fix 2, `plans/flight-desired-state/review-s12.md`:
        the off->armed self-arm must be edge-triggered, not level-
        triggered -- Q6 ("after `reset(epoch)` while parked, armed is
        cleared and nothing re-arms it until the next park edge").
        Real reproduction, driven frame by frame: park with a fresh
        lease (self-arms), `reset` while still parked (back to `off`),
        a fresh lease arrives while STILL parked -- no unpark/re-park
        happened -- must stay `off`. Only an actual unpark then re-park
        is allowed to self-arm again."""
        driver = """
flight_control.handle_flight_lease_command(
    '{"op":"flight_lease","epoch":1,'
    .. '"limits":{"on_ground_agl_threshold_m":10.0,"arm_lease_s":3.0}}',
    0.0)
ap_parked = true
flight_control.run_flight_control(0.1)
flight_control.push_flight_control_state(0.1)
print(sent_lines[#sent_lines])  -- [1] self-armed from the first park edge

flight_control.reset(2)
flight_control.push_flight_control_state(1.0)
print(sent_lines[#sent_lines])  -- [2] off again, still parked

flight_control.handle_flight_lease_command(
    '{"op":"flight_lease","epoch":2,'
    .. '"limits":{"on_ground_agl_threshold_m":10.0,"arm_lease_s":3.0}}',
    2.0)
-- still parked, no unpark edge in between
flight_control.run_flight_control(2.1)
flight_control.push_flight_control_state(2.1)
print(sent_lines[#sent_lines])  -- [3] must still be off (Q6)

ap_parked = false
flight_control.run_flight_control(2.2)
ap_parked = true
flight_control.run_flight_control(2.3)
flight_control.push_flight_control_state(2.3)
print(sent_lines[#sent_lines])  -- [4] a real unpark+re-park self-arms again
"""
        lines = _run(driver)
        assert _field(lines[0], "fc_mode") == "armed"
        assert _field(lines[1], "fc_mode") == "off"
        assert _field(lines[2], "fc_mode") == "off"
        assert _field(lines[3], "fc_mode") == "armed"

    # `test_unknown_cmd_arm_is_now_a_no_op` is removed: the `flight_
    # control` op (and its `cmd == "arm"` branch) is gone entirely this
    # stage, not just that one cmd -- there is nothing left at this
    # layer to send "arm" to.


class TestTerrainRelayMagnitudeBound:
    """Fix pass (review-m3.md, optional refinement) -- the plan's own
    section E text ("each height re-checked `h == h` and `|h| < 1e5`")
    was only half built: `parse_terrain_relay` checked for non-finite
    but had no magnitude bound at all. A height outside `|h| < 1e5` is
    now dropped the same way a non-finite one already was -- never
    carried as a plausible-looking value, never substituted with `0`.
    Low risk in practice (the lease `terrain` field's own encoder
    already applies `math.isfinite` before writing a height, and
    `w_floor` is clamped through `alt_accel_cap` the same way an
    ordinary demand is regardless), but a real, undisclosed gap
    against the plan's own text -- closed here with a one-line bound
    and this test."""

    def test_out_of_range_heights_are_dropped_in_range_ones_kept(self) -> None:
        driver = """
heading_rad = math.rad(0.0)
flight_control.handle_flight_lease_command(
    '{"op":"flight_lease","epoch":1,'
    .. '"terrain":"1|100,0,50;200,0,200000;300,0,-200000"}',
    0.0)
flight_control.run_flight_control(0.0)
flight_control.push_flight_control_state(0.0)
print(sent_lines[#sent_lines])
"""
        line = _run(driver)[0]
        # Only the one in-range point (50 m) survives -- the two
        # out-of-bound-but-finite heights (200000, -200000) are
        # dropped, the same as a non-finite one would be.
        assert _field(line, "fc_terrain_n") == "1"

    def test_a_grid_of_entirely_out_of_range_heights_leaves_no_points(
        self,
    ) -> None:
        driver = """
heading_rad = math.rad(0.0)
flight_control.handle_flight_lease_command(
    '{"op":"flight_lease","epoch":1,'
    .. '"terrain":"1|100,0,200000;200,0,-150000"}',
    0.0)
flight_control.run_flight_control(0.0)
flight_control.push_flight_control_state(0.0)
print(sent_lines[#sent_lines])
"""
        line = _run(driver)[0]
        assert _field(line, "fc_terrain_n") == "0"

    def test_out_of_range_xz_are_dropped_in_range_ones_kept(self) -> None:
        """R1-c (`security-m3.md` finding 1) -- `x`/`z` now carry the
        same kind of magnitude bound `h` already had; a point whose `x`
        or `z` is a huge-but-finite decimal literal (the mechanism the
        review traced: a long enough all-digit string overflows IEEE-
        754 double parsing to `+-math.huge`, which the pre-existing
        `x == x` finite check alone does not catch) is dropped, never
        carried as a plausible point."""
        driver = """
heading_rad = math.rad(0.0)
flight_control.handle_flight_lease_command(
    '{"op":"flight_lease","epoch":1,'
    .. '"terrain":"1|100,0,50;3000000,0,60;0,3000000,70"}',
    0.0)
flight_control.run_flight_control(0.0)
flight_control.push_flight_control_state(0.0)
print(sent_lines[#sent_lines])
"""
        line = _run(driver)[0]
        # Only the one in-range point survives -- the out-of-bound `x`
        # and out-of-bound `z` points are both dropped.
        assert _field(line, "fc_terrain_n") == "1"

    def test_more_than_the_cap_points_are_truncated_not_carried_unbounded(
        self,
    ) -> None:
        """R1-c (`security-m3.md` finding 2) -- an over-count `terrain`
        string (more entries than `TERRAIN_RELAY_MAX_POINTS`, 32) is
        truncated at the cap, the same way the Hook's own `_applyTerrain
        Points` already truncates `n` -- not carried into `fc_terrain.
        points` unbounded."""
        driver = """
heading_rad = math.rad(0.0)
local entries = {}
for i = 1, 40 do
    entries[#entries + 1] = string.format("%d,0,10", i * 10)
end
flight_control.handle_flight_lease_command(
    '{"op":"flight_lease","epoch":1,' ..
    '"terrain":"1|' .. table.concat(entries, ";") .. '"}',
    0.0)
flight_control.run_flight_control(0.0)
flight_control.push_flight_control_state(0.0)
print(sent_lines[#sent_lines])
"""
        line = _run(driver)[0]
        assert _field(line, "fc_terrain_n") == "32"


class TestTerrainProjectionLateralOffset:
    """Sortie 14 design pass, item 1: `run_active_frame`'s projection of the relayed grid gives
    each point a third element, its lateral offset from the nose line (right positive), so the
    routine early climb can read only the ground on the track (U49)."""

    def test_points_carry_their_offset_from_the_nose_line(self) -> None:
        # Heading east (090): the nose is +z (east); right of the nose is south (-x).
        driver = """
heading_rad = math.rad(90.0)
bank_rad = math.rad(2.0)
ap_parked = false
ap_seat = "pilot"
flight_control.handle_flight_lease_command(
    '{"op":"flight_lease","epoch":1,"terrain":"1|50,200,10;-70,300,20;0,400,30"}', 0.0)
flight_control.request_take(1, 0.0)
for i = 1, 20 do
    flight_control.run_flight_control(0.1 + i * 0.05)
end
"""
        lines = _run(
            driver,
            patches={
                "        measured.terrain = terrain\n": (
                    "        measured.terrain = terrain\n"
                    "        for _, p in ipairs(terrain) do"
                    ' print(string.format("PT %.6f %.6f %.6f", p[1], p[2], p[3])) end\n'
                ),
            },
        )
        points = [line.split()[1:] for line in lines if line.startswith("PT ")]
        assert points, "the grid was never projected: the scenario tests nothing"
        last = [tuple(float(v) for v in p) for p in points[-3:]]
        heights = [p[1] for p in last]
        laterals = [p[2] for p in last]
        assert heights == [10.0, 20.0, 30.0]
        # North of an east-bound track is left (negative), south is right (positive).
        assert laterals == pytest.approx([-50.0, 70.0, 0.0], abs=1e-6)
        # Along-nose distances: east of the aircraft, 100 m apart.
        assert last[1][0] - last[0][0] == pytest.approx(100.0, abs=1e-6)


class TestStage2VoiceTakePrecondition:
    """BL-16 Stage 2: a voice take re-checks AGL itself (`check_unpark_
    preconditions`), rather than trusting body-layer's own pre-send
    refusal alone. **LV-1 (U1/U8)**: the IAS half of that check is gone
    -- a voice take is accepted at any airspeed now."""

    def test_a_voice_take_below_80_kmh_is_accepted_no_hand_back(self) -> None:
        driver = """
ias_mps = 20.0 / 3.6
ap_parked = false
ap_seat = "pilot"
flight_control.request_take(1, 0.0)
flight_control.push_flight_control_state(0.0)
print(sent_lines[#sent_lines])
"""
        line = _run(driver)[0]
        assert _field(line, "fc_mode") == "taking"
        assert _field(line, "fc_refuse_cause") is None

    def test_a_voice_take_on_the_ground_is_refused_and_stays_off(self) -> None:
        driver = """
agl_m = 5.0
ap_parked = false
ap_seat = "pilot"
flight_control.request_take(1, 0.0)
flight_control.push_flight_control_state(0.0)
print(sent_lines[#sent_lines])
"""
        line = _run(driver)[0]
        assert _field(line, "fc_mode") == "off"
        assert _field(line, "fc_refuse_cause") == "on_ground"

    def test_a_voice_take_clear_to_fly_still_takes(self) -> None:
        driver = """
ias_mps = 150.0 / 3.6
agl_m = 200.0
ap_parked = false
ap_seat = "pilot"
flight_control.request_take(1, 0.0)
flight_control.run_flight_control(0.1)
flight_control.push_flight_control_state(0.1)
print(sent_lines[#sent_lines])
"""
        line = _run(driver)[0]
        assert _field(line, "fc_mode") == "active"
        assert _field(line, "fc_refuse_cause") is None


class TestHeadingReferenceConversion:
    """BL-16 Stage 3 (`plans/flight-desired-state/plan.md`, section 1,
    "Heading reference") -- `HEADING_REF="mag"` makes `desired.heading_
    deg` a magnetic reading; mode 1's law must fly it as true heading
    (`target_true = heading_deg + (measured_true - measured_mag)`)."""

    def test_heading_ref_mag_converts_a_set_to_true_before_flying_it(
        self,
    ) -> None:
        """090 magnetic with a steady +7.3 deg variation flies as 097.3
        true -- confirmed via `fc_in_band_heading` settling `true` only
        once the measured true heading (held fixed by the mock) actually
        reaches the converted target, never the raw 090."""
        driver = """
fd_heading_ref = "mag"
fd_mag_heading_deg = 82.7  -- true (90) - mag (82.7) = 7.3 deg variation
heading_rad = math.rad(90.0)
bank_rad = math.rad(2.0)
ap_parked = false
ap_seat = "pilot"
flight_control.request_take(1, 0.0)
flight_control.run_flight_control(0.1)
set_desired(2, { heading_deg = 90.0 })
for i = 1, 80 do
    flight_control.run_flight_control(0.1 + i * 0.05)
end
flight_control.push_flight_control_state(5.0)
print(sent_lines[#sent_lines])
"""
        lines = _run(driver)
        line = lines[0]
        assert _field(line, "fc_mode") == "active"
        # heading_rad (true) never moves in this mock -- it sits at
        # 90.0 true throughout, which is 7.3 deg short of the converted
        # 97.3 true target, so the band must NOT have closed.
        assert _field(line, "fc_in_band_heading") == "false"

    def test_heading_ref_true_is_a_no_op_conversion(self) -> None:
        """The default (`HEADING_REF="true"`, this module's own
        unmeasured-placeholder default) flies the commanded value
        unconverted -- 90 true measured against a 90 true target closes
        the band."""
        driver = """
fd_heading_ref = "true"
heading_rad = math.rad(90.0)
bank_rad = math.rad(2.0)
ap_parked = false
ap_seat = "pilot"
flight_control.request_take(1, 0.0)
flight_control.run_flight_control(0.1)
set_desired(2, { heading_deg = 90.0 })
for i = 1, 80 do
    flight_control.run_flight_control(0.1 + i * 0.05)
end
flight_control.push_flight_control_state(5.0)
print(sent_lines[#sent_lines])
"""
        lines = _run(driver)
        line = lines[0]
        assert _field(line, "fc_in_band_heading") == "true"


class TestUnparkCarriesAStandingBreak:
    """BL-16 Stage 3, Decision 32/Q4 -- "the law is initialised with
    desired as the seed", including a standing break's own rate
    override and style, not just the plain heading: an unpark mid-break
    must finish the break (continue turning at the break's own rate)
    rather than snapping straight to the target heading."""

    def test_unpark_mid_break_keeps_turning_at_the_break_rate(self) -> None:
        driver = """
heading_rad = math.rad(0.0)
bank_rad = math.rad(2.0)
ap_seat = "operator"
ap_parked = true
-- A standing break: heading target far away, a real rate override, and
-- the "break" style -- exactly what `desired` would hold mid-break
-- (`flight_desired.lua`'s own `apply_set`, section 1).
set_desired(1, { heading_deg = 90.0, turn_rate_deg_s = 20.0, turn_style = "break" })
flight_control.handle_flight_lease_command(
    '{"op":"flight_lease","epoch":1,'
    .. '"limits":{"on_ground_agl_threshold_m":10.0,"arm_lease_s":3.0}}',
    0.0)
flight_control.run_flight_control(0.1)
ap_parked = false
flight_control.run_flight_control(0.2)
flight_control.push_flight_control_state(0.2)
print(sent_lines[#sent_lines])
"""
        lines = _run(driver)
        line = lines[0]
        assert _field(line, "fc_mode") == "active"
        # The law seeded a non-zero turn rate (`r_ref` from the break's
        # own override), not the zero rate a plain heading-only carry
        # would have started from -- heading mode is active but not yet
        # in band, since the break is still turning toward 90.
        assert _field(line, "fc_in_band_heading") == "false"


class TestABreakSetsThreeGoals:
    """BL-B150 simple break (2026-12-03): a break brings a height and a speed goal of its own
    (`law_break_goal`). Through the whole module: the desired state holds the same values on that
    frame, their stamps count as applied, and the goals stand after the break."""

    #: Level at 150 km/h and 200 m, in an active take with the estimator primed; `law()` returns
    #: the law's state and the two applied stamps.
    _SETUP = """
flight_profile.ACTIVE.break_omega_heading = 1.0
flight_profile.ACTIVE.break_max_bank_deg = 40.0
flight_profile.ACTIVE.break_speed_goal_kmh = 200.0
heading_rad = math.rad(0.0)
bank_rad = math.rad(0.0)
ias_mps = 150.0 / 3.6
ap_seat = "pilot"
ap_parked = false
flight_control.run_flight_control(0.0)
flight_control.request_take(1, 0.1)
local t = 0.1
local function frames(n)
    for _ = 1, n do
        flight_control.run_flight_control(t)
        t = t + 0.05
    end
end
frames(20)
local function law()
    return flight_control.test_fc_law()
end
"""

    def _run(self, driver: str) -> list[str]:
        hook = "M.law_break_goal = law_break_goal"
        return _run(
            self._SETUP + driver,
            patches={
                hook: hook
                + "\nM.test_fc_law = function() "
                + "return fc_law, fc_applied_stamp_alt, fc_applied_stamp_spd end"
            },
        )

    def test_on_the_break_frame_the_desired_state_holds_the_law_goals(self) -> None:
        lines = self._run("""
set_desired(2, { alt_m = 500.0, alt_ref = "agl", ias_kmh = 160.0 })
frames(40)
local before = law()
local h_ref = before.h_ref
set_desired(3, { heading_deg = 270.0, turn_rate_deg_s = -40.0, turn_style = "break" })
frames(1)
local s, stamp_alt, stamp_spd = law()
print(h_ref > 200.0, s.rate_override_deg_s, s.alt_goal_m == h_ref, s.alt_goal_ref,
    string.format("%.6f", s.speed_goal_mps * 3.6))
print(desired.alt_m == s.alt_goal_m, desired.alt_ref, desired.ias_kmh)
print(stamp_alt == desired.stamp_alt, stamp_spd == desired.stamp_spd, desired.stamp_alt, desired.stamp_spd)
""")
        assert lines[0].split() == ["true", "-40", "true", "agl", "200.000000"]
        assert lines[1].split() == ["true", "agl", "200"]
        assert lines[2].split() == ["true", "true", "3", "3"]

    def test_the_added_parts_are_not_applied_a_second_time(self) -> None:
        """A second application would set `climb_commanded` afresh and clear `terrain_return`
        (`law_apply_goal`): neither marker changes over the next frames. The markers are checked
        to be the ones a new height command does change."""
        lines = self._run("""
-- The break's height goal is put out of the altitude band (the mock's height drops 100 m), so
-- `update` itself leaves both markers alone (the one law clears `climb_commanded` in band).
set_desired(2, { alt_m = 500.0, alt_ref = "agl" })
frames(200)
set_desired(3, { heading_deg = 270.0, turn_rate_deg_s = -40.0, turn_style = "break" })
frames(1)
agl_m, radar_dist = 100.0, 100.0
assert(law().alt_goal_m > 150.0, law().alt_goal_m)
law().climb_commanded = true
law().terrain_return = true
frames(5)
print(law().climb_commanded, law().terrain_return, law().rate_override_deg_s)
set_desired(4, { alt_m = 100.0, alt_ref = "agl" })
frames(1)
print(law().climb_commanded, law().terrain_return, law().rate_override_deg_s)
""")
        assert lines[0].split() == ["true", "true", "-40"]
        assert lines[1].split() == ["false", "false", "-40"]

    def test_a_goal_of_250_is_left_alone(self) -> None:
        lines = self._run("""
set_desired(2, { ias_kmh = 250.0 })
frames(2)
set_desired(3, { heading_deg = 270.0, turn_rate_deg_s = -40.0, turn_style = "break" })
frames(1)
local s, _, stamp_spd = law()
print(string.format("%.6f", s.speed_goal_mps * 3.6), desired.ias_kmh, desired.stamp_spd, stamp_spd)
""")
        assert lines[0].split() == ["250.000000", "250", "2", "2"]

    def test_a_speed_spoken_during_the_break_is_flown_at_once(self) -> None:
        lines = self._run("""
set_desired(3, { heading_deg = 270.0, turn_rate_deg_s = -40.0, turn_style = "break" })
frames(10)
local alt = law().alt_goal_m
set_desired(4, { ias_kmh = 250.0 })
frames(1)
local s = law()
print(string.format("%.6f", s.speed_goal_mps * 3.6), s.rate_override_deg_s, s.alt_goal_m == alt, desired.ias_kmh)
""")
        assert lines[0].split() == ["250.000000", "-40", "true", "250"]

    def test_an_ordinary_heading_sets_no_height_or_speed(self) -> None:
        lines = self._run("""
local s = law()
local alt, spd = s.alt_goal_m, s.speed_goal_mps
set_desired(3, { heading_deg = 270.0 })
frames(1)
s = law()
print(s.alt_goal_m == alt, s.speed_goal_mps == spd, desired.alt_m, desired.ias_kmh)
""")
        assert lines[0].split() == ["true", "true", "nil", "nil"]

    def test_after_the_break_the_goals_stand_in_law_and_desired(self) -> None:
        """U62: the settle clears the rate and the style, and touches neither height nor speed."""
        lines = self._run("""
set_desired(3, { heading_deg = 270.0, turn_rate_deg_s = -40.0, turn_style = "break" })
frames(1)
local alt = law().alt_goal_m
heading_rad = math.rad(270.0)
frames(40)
local s = law()
print(s.rate_override_deg_s, desired.turn_rate_deg_s, desired.turn_style)
print(s.alt_goal_m == alt, desired.alt_m == alt, string.format("%.6f", s.speed_goal_mps * 3.6), desired.ias_kmh)
""")
        assert lines[0].split() == ["nil", "nil", "normal"]
        assert lines[1].split() == ["true", "true", "200.000000", "200"]

    def test_an_unpark_with_a_standing_break_is_not_re_levelled(self) -> None:
        """The desired state already holds the break's height and speed; the unpark carries them
        and adds the turn rate only."""
        lines = self._run("""
flight_control.request_release(2)
frames(2)
ap_seat = "operator"
ap_parked = true
set_desired(3, { heading_deg = 90.0, turn_rate_deg_s = 20.0, turn_style = "break",
    alt_m = 500.0, alt_ref = "agl", ias_kmh = 180.0 })
flight_control.handle_flight_lease_command(
    '{"op":"flight_lease","epoch":1,'
    .. '"limits":{"on_ground_agl_threshold_m":10.0,"arm_lease_s":3.0}}', t)
frames(1)
ap_parked = false
frames(4)
local s = law()
print(s.rate_override_deg_s, s.alt_goal_m, string.format("%.6f", s.speed_goal_mps * 3.6),
    desired.alt_m, desired.ias_kmh)
""")
        assert lines[0].split() == ["20", "500", "180.000000", "500", "180"]


class TestUnparkTakeSeedClampsToMode1Limits:
    """Review-fix round (`plans/flight-desired-state/review-s3.md`
    Required Fix 1, U2): mode 1 cannot fly every value mode 2 can hold
    -- `build_take_seed`'s unpark branch clamps the speed seed to `fc_
    limits.max_ias_kmh` (the altitude seed keeps its own `floor_agl_m`
    clamp, unaffected by this stage). **LV-1 (U1/U8): the speed seed's
    own lower bound (`min_ias_kmh`) is gone entirely** -- a carried
    speed below 0 is impossible, but any low, carried speed now flies
    exactly as commanded, no floor. `desired` itself is never touched,
    only the seed fed to `law_init_at_take`."""

    def test_speed_0_in_m2_then_unpark_flies_exactly_0_no_floor(self) -> None:
        """The plan's own worked example, U8's final answer: measured
        IAS is set to exactly 0 so the (unclamped) seed and the
        (unmoving, mocked) measured value agree immediately -- `fc_in_
        band_speed` only reads `true` here if the seed was flown
        exactly as commanded, with no floor clamping it up.

        BL-16 lift-vector law, Stage LV-1 fix (review-lv1.md, required
        fix 1): `law_update` (which computes `in_band_speed`) no longer
        runs every frame -- at this driver's own 0.1 s step (coarser
        than `law_hz`'s own ~0.033 s period), the estimator and the law
        are due on the same call every time, so the first post-take
        ordinary frame always defers the law once (never the same frame
        as the estimator step, the fix's own guarantee) and a *second*
        ordinary frame is where it actually runs. One extra `run_flight_
        control` call over the pre-fix version of this test."""
        driver = """
heading_rad = math.rad(0.0)
bank_rad = math.rad(2.0)
ias_mps = 0.0
ap_seat = "operator"
ap_parked = true
set_desired(1, { ias_kmh = 0.0 })
flight_control.handle_flight_lease_command(
    '{"op":"flight_lease","epoch":1,'
    .. '"limits":{"max_ias_kmh":280.0,'
    .. '"on_ground_agl_threshold_m":10.0,"arm_lease_s":3.0}}',
    0.0)
flight_control.run_flight_control(0.1)
ap_parked = false
flight_control.run_flight_control(0.2)
flight_control.run_flight_control(0.3)
flight_control.run_flight_control(0.4)
flight_control.push_flight_control_state(0.4)
print(sent_lines[#sent_lines])
"""
        lines = _run(driver)
        line = lines[0]
        assert _field(line, "fc_mode") == "active"
        assert _field(line, "fc_in_band_speed") == "true"

    def test_speed_above_the_ceiling_in_m2_then_unpark_flies_the_ceiling(
        self,
    ) -> None:
        """BL-16 lift-vector law, Stage LV-1 fix (review-lv1.md, required
        fix 1) -- see the extra `run_flight_control` call's own comment
        on the sibling test above (same reason, same fix)."""
        driver = """
heading_rad = math.rad(0.0)
bank_rad = math.rad(2.0)
ias_mps = 280.0 / 3.6
ap_seat = "operator"
ap_parked = true
set_desired(1, { ias_kmh = 400.0 })
flight_control.handle_flight_lease_command(
    '{"op":"flight_lease","epoch":1,'
    .. '"limits":{"max_ias_kmh":280.0,'
    .. '"on_ground_agl_threshold_m":10.0,"arm_lease_s":3.0}}',
    0.0)
flight_control.run_flight_control(0.1)
ap_parked = false
flight_control.run_flight_control(0.2)
flight_control.run_flight_control(0.3)
flight_control.run_flight_control(0.4)
flight_control.push_flight_control_state(0.4)
print(sent_lines[#sent_lines])
"""
        lines = _run(driver)
        line = lines[0]
        assert _field(line, "fc_mode") == "active"
        assert _field(line, "fc_in_band_speed") == "true"

    def test_an_in_range_speed_is_carried_unclamped(self) -> None:
        """Control: a value already inside `[0, max_ias_kmh]` is seeded
        verbatim, same as before this fix. BL-16 lift-vector law, Stage
        LV-1 fix (review-lv1.md, required fix 1) -- see the extra `run_
        flight_control` call's own comment on the first test in this
        class (same reason, same fix)."""
        driver = """
heading_rad = math.rad(0.0)
bank_rad = math.rad(2.0)
ias_mps = 150.0 / 3.6
ap_seat = "operator"
ap_parked = true
set_desired(1, { ias_kmh = 150.0 })
flight_control.handle_flight_lease_command(
    '{"op":"flight_lease","epoch":1,'
    .. '"limits":{"max_ias_kmh":280.0,'
    .. '"on_ground_agl_threshold_m":10.0,"arm_lease_s":3.0}}',
    0.0)
flight_control.run_flight_control(0.1)
ap_parked = false
flight_control.run_flight_control(0.2)
flight_control.run_flight_control(0.3)
flight_control.run_flight_control(0.4)
flight_control.push_flight_control_state(0.4)
print(sent_lines[#sent_lines])
"""
        lines = _run(driver)
        line = lines[0]
        assert _field(line, "fc_mode") == "active"
        assert _field(line, "fc_in_band_speed") == "true"


class TestEstimatorStatusFields:
    """BL-16 lift-vector law, Stage LV-0 (`plans/flight-lift-vector/
    plan.md`) -- the estimator runs every frame in every mode, so its
    `fc_est_*` status fields must show up on the wire even while
    `fc_mode == "off"` (no take ever requested), the thing
    `test_flight_control_estimator.py` cannot exercise since it never
    drives the whole module end to end."""

    def test_est_fields_are_present_and_finite_while_off(self) -> None:
        driver = """
heading_rad = math.rad(0.0)
flight_control.run_flight_control(0.0)
flight_control.run_flight_control(0.033)
flight_control.run_flight_control(0.066)
flight_control.push_flight_control_state(0.066)
print(sent_lines[#sent_lines])
"""
        lines = _run(driver)
        line = lines[0]
        assert _field(line, "fc_mode") == "off"
        for field in (
            "fc_est_a_f",
            "fc_est_a_r",
            "fc_est_a_u",
            "fc_est_v_g",
            "fc_est_v_g_f",
            "fc_est_phi_dot",
            "fc_est_theta_dot",
            "fc_est_psi_dot",
            "fc_est_ball",
            "fc_est_lambda",
        ):
            value = _field(line, field)
            assert value is not None, f"{field} was null"
            assert math.isfinite(float(value))

    def test_est_v_g_tracks_a_straight_northbound_leg_while_off(self) -> None:
        """The estimator does not need `fc_mode == "active"` to produce
        a real reading -- a pilot-flown calibration leg (no take ever
        requested) must still show ground speed, the same "works in
        every mode, including a pilot flying it" posture the slip-ball
        readout already has."""
        driver = """
heading_rad = math.rad(0.0)
for i = 0, 30 do
    local t = i * (1.0 / 30.0)
    flight_control.run_flight_control(t)
end
flight_control.push_flight_control_state(1.0)
print(sent_lines[#sent_lines])
"""
        lines = _run(driver)
        line = lines[0]
        assert _field(line, "fc_mode") == "off"
        # No real `LoGetSelfData().Position` is ever supplied by this
        # mock (it reads a `Heading` only, same shape as before LV-0 --
        # see `_PREAMBLE`'s own `LoGetSelfData`) -- so this only pins
        # that the field is present, finite, and non-negative (a
        # magnitude), not a specific value the mock cannot produce.
        v_g = float(_field(line, "fc_est_v_g"))
        assert v_g >= 0.0


#: Toy pedal plant for `TestPedalWriteBias` (debug-2026-11-24c, finding
#: 1): what the 2026-11-24 data flight measured -- in flight the pedal
#: arg settles at `PLANT_OFFSET - command`, first order with the pedal's
#: own ~0.25 s lag (M0-B). Holds still while nothing is written. The
#: test reads only the write stage.
_PEDAL_PLANT = """
local PLANT_OFFSET = 0.32
local PLANT_TAU = 0.25
local function plant_step(dt)
    local cmd = written[2003]
    if cmd == nil then return end
    local target = PLANT_OFFSET - cmd
    pilot_args.pedals = pilot_args.pedals
        + (target - pilot_args.pedals) * (1.0 - math.exp(-dt / PLANT_TAU))
end
-- Runs frames from t0 for `seconds` at `hz`; returns the end time and the
-- largest |pedal arg - ref| seen within the first `window_s`.
local function fly(t0, seconds, hz, ref, window_s)
    local dt = 1.0 / hz
    local t = t0
    local worst = 0.0
    while t < t0 + seconds do
        t = t + dt
        flight_control.run_flight_control(t)
        plant_step(dt)
        if t - t0 <= window_s then
            worst = math.max(worst, math.abs(pilot_args.pedals - ref))
        end
    end
    return t, worst
end
ap_parked = false
ap_seat = "pilot"
pilot_args.pitch = 0.1
pilot_args.collective = 0.3
"""


class TestFastWriteBiasTrim:
    """A `write_bias_fast_axes` member (the Mi-8's pitch/roll) has its
    write held at the captured take position while `fast_write_bias`
    estimates the trim directly from how the argument tracks the write
    through a known lag, rather than the ordinary slow learner's
    `write_bias_tau_s`/`write_bias_settle_s` fit -- and is re-estimated
    from the seed (never carried over) at every take, since the player
    may have re-trimmed in between. The Mi-24P's profile has no `write_
    bias_fast_axes` table, so this is a no-op for it; these tests
    configure the fields directly on the harness's own `flight_profile.
    ACTIVE` (same technique `TestPedalWriteBias` already uses for
    `write_bias_seed`), on the `pitch` axis (scale=1, offset=0 on the
    Mi-24P's own axis mapping -- the mechanism under test here is `write_
    bias_fast_axes`, not the affine mapping `TestAffineAxisMapping`
    already covers)."""

    #: A mutable mechanical-offset plant for pitch, matching the sortie's
    #: own evidence: the argument does not track the write continuously --
    #: it jumps toward `written - mech_offset.value` in discrete steps
    #: (`STEP_S` apart, DCS's own update rate for the readback, slower
    #: than the ~140 Hz export frame), each step covering a fixed `K`
    #: share of what is left (`k approx 0.69` per ~0.037 s step, the
    #: flight's own fit). `mech_offset.value` is a table field (not a
    #: plain local) so a driver can change the trim between two takes,
    #: modelling a player who re-trims while parked.
    _PLANT = """
local mech_offset = { value = 0.1 }
local STEP_S = 0.037
local K = 0.69
local plant_t = nil
local function plant_step(t)
    if plant_t == nil then
        plant_t = t
        return
    end
    while t - plant_t >= STEP_S do
        plant_t = plant_t + STEP_S
        local cmd = written[2001]
        if cmd == nil then break end
        local landed = cmd - mech_offset.value
        pilot_args.pitch = landed + K * (pilot_args.pitch - landed)
    end
end
local function fly(t0, seconds, hz)
    local dt = 1.0 / hz
    local t = t0
    while t < t0 + seconds do
        t = t + dt
        flight_control.run_flight_control(t)
        plant_step(t)
    end
    return t
end
flight_profile.ACTIVE.write_bias_fast_axes = { pitch = true }
flight_profile.ACTIVE.write_bias_fast_hold_s = 0.3
ap_parked = false
ap_seat = "pilot"
"""

    def test_converges_within_the_window_far_faster_than_the_slow_learner_could(
        self,
    ) -> None:
        driver = (
            self._PLANT
            + """
pilot_args.pitch = 0.2
flight_control.request_take(1, 0.0)
fly(0.0, 0.5, 140.0)
print(string.format("%.6f", flight_control.debug_get_write_bias("pitch")))
"""
        )
        bias = float(_run(driver)[0])
        # The slow learner alone needs `write_bias_settle_s` (1.0 s) of
        # steadiness before it even starts, so at 0.5 s it would still
        # read exactly the seed (0.0, pitch has no `write_bias_seed`
        # entry) -- this value being near the true 0.1 offset instead
        # proves the fast path, not the slow one, resolved it. The
        # synthetic plant is a pure geometric decay, so the fit is exact
        # up to floating point.
        assert abs(bias - 0.1) <= 0.01

    def test_the_write_stays_pinned_while_the_hold_is_still_running(self) -> None:
        """The handover itself: the write must not chase the drifting
        argument while the take's own hold (`write_bias_fast_hold_s`) is
        still running -- it stays at the take's own capture regardless of
        how far along the estimate is."""
        driver = (
            self._PLANT
            + """
pilot_args.pitch = 0.2
flight_control.request_take(1, 0.0)
local worst = 0.0
local dt = 1.0 / 140.0
local t = 0.0
for i = 1, 12 do
    t = t + dt
    flight_control.run_flight_control(t)
    plant_step(t)
    worst = math.max(worst, math.abs(written[2001] - 0.2))
end
print(string.format("%.6f", worst))
"""
        )
        worst = float(_run(driver)[0])
        # 12 frames (~0.086 s) is well inside the 0.2 s hold -- the write
        # never leaves the captured position by more than the ordinary
        # output wobble.
        assert worst <= 0.002, worst

    def test_the_jolt_once_the_fit_releases_stays_well_under_the_offset(
        self,
    ) -> None:
        """Once the fit resolves, the law starts from the measured stick
        where it then is (still mid-settle) plus the fitted bias -- a
        bounded, smoothly-shrinking tracking error as the argument
        finishes settling, never the full offset sustained indefinitely
        the way an unresolved bias would drive it (`command_for`'s own
        `base.l = inp.l`/`base.s = inp.s` feedback)."""
        driver = (
            self._PLANT
            + """
pilot_args.pitch = 0.2
flight_control.request_take(1, 0.0)
local worst = 0.0
local dt = 1.0 / 140.0
local t = 0.0
for i = 1, 140 do
    t = t + dt
    flight_control.run_flight_control(t)
    plant_step(t)
    worst = math.max(worst, math.abs(written[2001] - 0.2))
end
print(string.format("%.6f", worst))
"""
        )
        worst = float(_run(driver)[0])
        # The true offset is 0.1 -- comfortably below it, not approaching
        # or exceeding it (an unresolved/overshooting bias could do
        # either).
        assert worst <= 0.07, worst

    def test_a_retrim_between_takes_is_not_carried_into_the_next_one(self) -> None:
        driver = (
            self._PLANT
            + """
pilot_args.pitch = 0.2
flight_control.request_take(1, 0.0)
local t = fly(0.0, 1.0, 140.0)
local bias_after_first = flight_control.debug_get_write_bias("pitch")
flight_control.request_release(2)
written = {}
-- The player re-trims the other way while parked, then holds the stick
-- at a fresh position before the next take.
mech_offset.value = -0.15
pilot_args.pitch = 0.3
t = t + 0.1
flight_control.request_take(3, t)
flight_control.run_flight_control(t + 0.1)
print(string.format("%.6f", bias_after_first))
print(string.format("%.6f", written[2001]))
"""
        )
        bias_after_first, second_take_write = (float(x) for x in _run(driver))
        # The first take's own bias really did converge away from 0 --
        # otherwise the second check below would pass trivially.
        assert abs(bias_after_first - 0.1) <= 0.01
        # The second take's very first write is bit-exact to the fresh
        # capture (0.3) -- the stale 0.1 bias from the first take was
        # reset to the seed (0.0), never added on top and jolting the
        # stick away from where the player just re-trimmed it.
        assert abs(second_take_write - 0.3) <= 0.0011

    #: A scheduled replay of the flight's own trace shape: `-0.0159,
    #: -0.1027, -0.1615, -0.2021, -0.2289, ... landed`, but with the
    #: argument's own ~1e-4 flicker superimposed on every reading (at
    #: rest and mid-settle alike) and one update missed (the value at
    #: t=0.148 reflects two real steps' decay at once, not one) -- real
    #: readings, not the clean, evenly spaced ones the other tests here
    #: use. `pilot_args.roll`, CMD 2002.
    _LANDED = -0.287
    _X0 = -0.0159
    _K = 0.69
    #: (elapsed_s, cumulative real steps since the take) -- the jump from
    #: 0.074 to 0.148 (two step periods) skips what would have been step
    #: 3.
    _SCHEDULE = (
        (0.0, 0),
        (0.037, 1),
        (0.074, 2),
        (0.148, 4),
        (0.185, 5),
        (0.222, 6),
        (0.259, 7),
    )

    @classmethod
    def _noisy_replay_driver(cls, offset: float) -> str:
        landed = cls._X0 - offset
        schedule = ", ".join(f"{{{t!r}, {n}}}" for t, n in cls._SCHEDULE)
        return f"""
local LANDED = {landed!r}
local X0 = {cls._X0!r}
local K = {cls._K!r}
local SCHEDULE = {{ {schedule} }}
local function real_value_at(elapsed)
    local n = 0
    for _, pair in ipairs(SCHEDULE) do
        if elapsed >= pair[1] - 1e-9 then n = pair[2] end
    end
    return LANDED + (X0 - LANDED) * (K ^ n)
end
local flicker = 1
local function noisy_value_at(elapsed)
    flicker = -flicker
    return real_value_at(elapsed) + flicker * 1e-4
end
flight_profile.ACTIVE.write_bias_fast_axes = {{ pitch = true }}
flight_profile.ACTIVE.write_bias_fast_hold_s = 0.3
ap_parked = false
ap_seat = "pilot"
pilot_args.pitch = X0
flight_control.request_take(1, 0.0)
local dt = 1.0 / 140.0
local t = 0.0
for i = 1, 60 do
    t = t + dt
    pilot_args.pitch = noisy_value_at(t)
    flight_control.run_flight_control(t)
end
print(string.format("%.6f", flight_control.debug_get_write_bias("pitch")))
"""

    def test_the_flicker_and_a_skipped_update_still_resolve_the_real_offset(
        self,
    ) -> None:
        offset = self._X0 - self._LANDED
        driver = self._noisy_replay_driver(offset)
        bias = float(_run(driver)[0])
        # Neither the flicker (mistaken for real movement) nor the
        # skipped update (an uneven gap) throws off the continuous
        # estimate.
        assert abs(bias - offset) <= 0.01, (offset, bias)

    @pytest.mark.parametrize("offset", [0.05, -0.05, 0.1, -0.1, 0.27, -0.27])
    def test_offsets_with_flicker_and_a_skipped_update(self, offset: float) -> None:
        driver = self._noisy_replay_driver(offset)
        bias = float(_run(driver)[0])
        assert abs(bias - offset) <= 0.01, (offset, bias)

    def test_the_mi24p_profile_has_no_fast_axes_so_the_slow_learner_alone_applies(
        self,
    ) -> None:
        """No `_PLANT`'s profile overrides here -- the Mi-24P's own
        shipped `flight_profile.lua` entry, unmodified. Within the fast
        window's own 0.5 s a pedal offset (its one seeded axis) must
        still read exactly its seed, the same as before this mechanism
        existed -- `write_bias_fast_axes` being absent is a true no-op,
        not merely untested."""
        driver = """
pilot_args.pedals = 0.15
ap_parked = false
ap_seat = "pilot"
flight_control.request_take(1, 0.0)
for i = 1, 70 do
    flight_control.run_flight_control(i * (1.0 / 140.0))
end
print(string.format("%.6f", flight_control.debug_get_write_bias_pedals()))
"""
        lines = _run(driver)
        assert abs(float(lines[0]) - _PEDAL_BIAS_SEED) <= 1e-6

    def _configure_mi8(self) -> str:
        """The shipped Mi-8 profile, unmodified -- `write_bias_fast_axes`
        (pitch/roll) and `write_bias_fast_hold_s` (0.2) come from here;
        no test-only override, so these tests exercise the real profile,
        not a stand-in."""
        return (
            f'flight_profile.ACTIVE = dofile("{_FLIGHT_PROFILE_LUA.as_posix()}")'
            '.PROFILES["Mi-8MT"]\n'
            f'flight_control.configure(dofile("{_MI8MT_PROFILE_LUA.as_posix()}"))\n'
        )

    #: A two-axis extension of `_PLANT`'s own geometric decay, `K`/`STEP_S`
    #: unchanged, for the real Mi-8 profile's own two fast axes (`_PLANT`
    #: itself only ever modelled pitch -- left alone, every other test
    #: here depends on that shape exactly).
    _TWO_AXIS_PLANT = """
local mech_offset = { pitch = __TRIM_PITCH__, roll = __TRIM_ROLL__ }
local STEP_S = 0.037
local K = 0.69
local plant_t = nil
local function plant_step(t)
    if plant_t == nil then
        plant_t = t
        return
    end
    while t - plant_t >= STEP_S do
        plant_t = plant_t + STEP_S
        for _, axis in ipairs({ "pitch", "roll" }) do
            local cmd = written[axis == "pitch" and 2001 or 2002]
            if cmd ~= nil then
                local landed = cmd - mech_offset[axis]
                pilot_args[axis] = landed + K * (pilot_args[axis] - landed)
            end
        end
    end
end
local function fly(t0, seconds, hz)
    local dt = 1.0 / hz
    local t = t0
    while t < t0 + seconds do
        t = t + dt
        flight_control.run_flight_control(t)
        plant_step(t)
    end
    return t
end
ap_parked = false
ap_seat = "pilot"
"""

    @pytest.mark.parametrize("offset", [0.0, 0.1, -0.1, 0.27, -0.27, 0.46, -0.46])
    def test_plausible_real_trims_on_both_axes_never_trip_the_take_guard(
        self, offset: float
    ) -> None:
        """Plausible real trims, both signs, both axes at once (a round
        trim rarely lands on one axis alone), up to 0.46 (a real flight's
        own roll trim) -- none of these may ever exceed `write_bias_
        bound` and trip `command_for`'s hand-back."""
        driver = (
            self._configure_mi8()
            + self._TWO_AXIS_PLANT.replace("__TRIM_PITCH__", repr(offset)).replace(
                "__TRIM_ROLL__", repr(offset)
            )
            + """
pilot_args.pitch = 0.2
pilot_args.roll = 0.2
flight_control.request_take(1, 0.0)
local t = fly(0.0, 2.0, 140.0)
flight_control.push_flight_control_state(t + 0.01)
print(sent_lines[#sent_lines])
print(string.format("%.6f %.6f", flight_control.debug_get_write_bias("pitch"),
    flight_control.debug_get_write_bias("roll")))
"""
        )
        lines = _run(driver)
        assert _field(lines[0], "fc_mode") == "active", (offset, lines[0])
        assert _field(lines[0], "fc_release_reason") is None, (offset, lines[0])
        bias_pitch, bias_roll = (float(x) for x in lines[1].split())
        # A larger magnitude leaves a little more of the estimate's own
        # small model-mismatch residual outstanding at 2 s too.
        tol = 0.02 if abs(offset) < 0.4 else 0.025
        assert abs(bias_pitch - offset) <= tol, (offset, bias_pitch)
        assert abs(bias_roll - offset) <= tol, (offset, bias_roll)

    def test_a_small_retrim_mid_flight_after_the_hold_has_released_is_absorbed(
        self,
    ) -> None:
        """A trim change in flight is absorbed into the continuous
        estimate, not handed back -- design item 4: here, a further
        small re-trim (0.1 to 0.2, still comfortably under `write_bias_
        bound`) well after the take's own hold has released. A re-trim
        large enough to exceed the bound DOES hand back by the same
        single check: see `test_flight_control_mi8_trim_reset_lua.py`."""
        driver = (
            self._configure_mi8()
            + self._TWO_AXIS_PLANT.replace("__TRIM_PITCH__", "0.1").replace(
                "__TRIM_ROLL__", "0.1"
            )
            + """
pilot_args.pitch = 0.2
pilot_args.roll = 0.2
flight_control.request_take(1, 0.0)
local t = fly(0.0, 1.0, 140.0)
-- A further small re-trim while still flying, well past the take's own
-- hold -- the continuous estimate just tracks it, same as any ordinary
-- slow re-trim.
mech_offset.pitch = 0.2
mech_offset.roll = 0.2
t = fly(t, 4.0, 140.0)
flight_control.push_flight_control_state(t + 0.01)
print(sent_lines[#sent_lines])
"""
        )
        line = _run(driver)[0]
        assert _field(line, "fc_mode") == "active", line
        assert _field(line, "fc_release_reason") is None, line

    def test_a_rate_limited_stick_over_a_long_distance_hands_back_within_a_bounded_jolt(
        self,
    ) -> None:
        """A rate-limited stick moving a long, genuinely mechanical
        distance -- never settling near any real trim -- is not the
        lag-plus-constant-trim model `fast_write_bias` assumes. The take's
        own hold (0.2 s) releases before the estimate has grown past
        `write_bias_bound`, so the write briefly follows it; hand-back
        (`handback_trim`) still arrives soon after and the write-side
        jolt in between stays well under the bound itself -- the real
        trade of simplicity for the two-point fit this replaced, which
        never committed at all here."""
        driver = (
            self._configure_mi8()
            + """
local TARGET = -5.0
local RATE = 1.4
local STEP_S = 0.037
local plant_t = nil
local function plant_step(t)
    if plant_t == nil then
        plant_t = t
        return
    end
    while t - plant_t >= STEP_S do
        plant_t = plant_t + STEP_S
        local cmd = written[2001]
        if cmd == nil then break end
        local target_arg = cmd - TARGET
        local diff = target_arg - pilot_args.pitch
        local step = math.min(math.abs(diff), RATE * STEP_S)
        pilot_args.pitch = pilot_args.pitch + step * (diff >= 0.0 and 1.0 or -1.0)
    end
end
ap_parked = false
ap_seat = "pilot"
pilot_args.pitch = 0.0
pilot_args.roll = 0.0
flight_control.request_take(1, 0.0)
local worst_pin_break, pin = 0.0, nil
local handback_t = nil
local dt = 1.0 / 140.0
local t = 0.0
for i = 1, 100 do
    t = t + dt
    flight_control.run_flight_control(t)
    plant_step(t)
    if pin == nil then
        pin = written[2001]
    else
        worst_pin_break = math.max(worst_pin_break, math.abs(written[2001] - pin))
    end
    flight_control.push_flight_control_state(t + 0.001)
    if handback_t == nil and sent_lines[#sent_lines]:find('"fc_mode":"off"') then
        handback_t = t
    end
end
print(string.format("%s %.6f", tostring(handback_t), worst_pin_break))
"""
        )
        handback_t_text, worst_pin_break_text = _run(driver)[0].split()
        assert handback_t_text != "nil", "never handed back"
        # The old design's own ceiling (`write_bias_fast_hold_s`, 0.3 s)
        # plus a little margin for the estimate to cross the bound once
        # the write is briefly following the stick.
        assert float(handback_t_text) <= 0.5, handback_t_text
        assert float(worst_pin_break_text) <= 0.3, worst_pin_break_text

    def test_a_live_committed_bias_does_not_corrupt_its_own_estimate(self) -> None:
        """Design item 2's own bench: `fast_write_bias` reads `fc_last_
        command`, what was actually written -- once the estimate starts
        committing (`write_bias_fast_commit_eps`), that write itself
        changes, several times before this converges (checked here, not
        assumed). The estimate still lands on the true offset: `samples.
        lag` and the real argument answer to the identical written
        history, whatever this function chose to make of it, so their
        difference stays the trim regardless (the module-level comment's
        own derivation)."""
        driver = (
            self._PLANT.replace("value = 0.1", "value = 0.46")
            + """
pilot_args.pitch = 0.2
flight_control.request_take(1, 0.0)
local seen, writes = {}, 0
local dt = 1.0 / 140.0
local t = 0.0
for i = 1, 140 do
    t = t + dt
    flight_control.run_flight_control(t)
    plant_step(t)
    local w = written[2001]
    if w ~= nil and seen[w] == nil then
        seen[w] = true
        writes = writes + 1
    end
end
print(string.format("%d %.6f", writes, flight_control.debug_get_write_bias("pitch")))
"""
        )
        writes_text, bias_text = _run(driver)[0].split()
        # More than one write value proves the estimate really did feed
        # back into what `fast_write_bias` itself reads next frame.
        assert int(writes_text) > 1, writes_text
        assert abs(float(bias_text) - 0.46) <= 0.02, bias_text

    #: A continuous first-order-lag plant, `plant_tau` set independently
    #: of the estimator's own `FAST_BIAS_TAU_S` (0.1 s) -- for the
    #: robustness checks below, not the flight-fitted geometric-decay
    #: `_PLANT` the rest of this class uses.
    @staticmethod
    def _lag_plant(plant_tau: float, offset: float, x0: float) -> str:
        return f"""
local plant_tau = {plant_tau!r}
local plant_arg = {x0!r}
local function plant_step(dt)
    local cmd = written[2001]
    if cmd == nil then return end
    local target = cmd - {offset!r}
    local k = math.min(1.0, dt / plant_tau)
    plant_arg = plant_arg + k * (target - plant_arg)
    pilot_args.pitch = plant_arg
end
flight_profile.ACTIVE.write_bias_fast_axes = {{ pitch = true }}
ap_parked = false
ap_seat = "pilot"
"""

    @pytest.mark.parametrize("plant_tau", [0.07, 0.15])
    def test_a_plant_lag_away_from_the_estimators_own_tau_still_resolves(
        self, plant_tau: float
    ) -> None:
        """Robustness (design's own "consider"): the estimator always
        assumes `FAST_BIAS_TAU_S` (0.1 s); a plant that actually settles
        faster (0.07 s) or slower (0.15 s) is still within the acceptance
        window's own tolerance by 2 s."""
        driver = (
            self._lag_plant(plant_tau, 0.27, 0.2)
            + """
pilot_args.pitch = 0.2
flight_control.request_take(1, 0.0)
local dt = 1.0 / 140.0
local t = 0.0
for i = 1, 280 do
    t = t + dt
    flight_control.run_flight_control(t)
    plant_step(dt)
end
print(string.format("%.6f", flight_control.debug_get_write_bias("pitch")))
"""
        )
        bias = float(_run(driver)[0])
        assert abs(bias - 0.27) <= 0.03, bias

    def test_irregular_frame_spacing_still_resolves(self) -> None:
        """Robustness: real export frames are not evenly spaced (5 to
        50 ms here, cycling), not the fixed 140 Hz every other test in
        this class uses."""
        driver = (
            self._lag_plant(0.1, 0.27, 0.2)
            + """
pilot_args.pitch = 0.2
flight_control.request_take(1, 0.0)
local dts = { 0.005, 0.05, 0.012, 0.03, 0.008, 0.02, 0.05, 0.015 }
local t = 0.0
for i = 1, 200 do
    local dt = dts[((i - 1) % #dts) + 1]
    t = t + dt
    flight_control.run_flight_control(t)
    plant_step(dt)
end
print(string.format("%.6f", flight_control.debug_get_write_bias("pitch")))
"""
        )
        bias = float(_run(driver)[0])
        assert abs(bias - 0.27) <= 0.03, bias

    def test_a_stick_reading_updated_only_every_few_frames_still_resolves(
        self,
    ) -> None:
        """Robustness: the real traces' own argument readback updates
        only every 2 to 8 export frames, not every one -- held stale in
        between (cycling through that range here) rather than read
        fresh."""
        driver = (
            self._lag_plant(0.1, 0.27, 0.2)
            + """
pilot_args.pitch = 0.2
flight_control.request_take(1, 0.0)
local holds = { 2, 3, 4, 5, 6, 7, 8 }
local hi, remaining, stale = 1, 0, 0.2
local dt = 1.0 / 140.0
local t = 0.0
for i = 1, 280 do
    t = t + dt
    flight_control.run_flight_control(t)
    plant_step(dt)
    if remaining <= 0 then
        stale = pilot_args.pitch
        hi = (hi % #holds) + 1
        remaining = holds[hi]
    end
    remaining = remaining - 1
    pilot_args.pitch = stale
end
print(string.format("%.6f", flight_control.debug_get_write_bias("pitch")))
"""
        )
        bias = float(_run(driver)[0])
        assert abs(bias - 0.27) <= 0.03, bias


class TestPedalWriteBias:
    """Debug-2026-11-24c, finding 1: the in-flight pedal write lands 0.32
    left of the command. The output stage writes `intended + bias`,
    seeded from `flight_profile`'s `write_bias_seed` and learnt online,
    so the pedal stays where the player held it at the take."""

    def test_seeded_bias_makes_the_take_bumpless_on_the_actual_pedal(self) -> None:
        driver = (
            _PEDAL_PLANT
            + """
pilot_args.pedals = 0.15
flight_control.request_take(1, 0.0)
local _, worst = fly(0.0, 3.0, 140.0, 0.15, 3.0)
print(string.format("%.6f", worst))
"""
        )
        worst = float(_run(driver)[0])
        # Without the bias the pedal settles 0.32 away (the kick).
        assert worst < 0.01, worst

    def test_a_wrong_seed_kicks_then_the_bias_is_learnt(self) -> None:
        driver = (
            _PEDAL_PLANT
            + """
flight_profile.ACTIVE.write_bias_seed = { pedals = 0.0 }
pilot_args.pedals = 0.15
flight_control.request_take(1, 0.0)
local _, early = fly(0.0, 25.0, 60.0, 0.15, 1.5)
print(string.format("%.6f", early))
print(string.format("%.6f", pilot_args.pedals))
print(string.format("%.6f", written[2003]))
"""
        )
        early, final_arg, final_written = (float(x) for x in _run(driver))
        # The toy plant does kick with a zero seed -- the test bites.
        assert early > 0.25, early
        # ...and the learnt bias brings the pedal back to where it was.
        assert abs(final_arg - 0.15) < 0.02, final_arg
        # written = intended (-0.15) + learnt bias (~0.32).
        assert abs(final_written - (-0.15 + 0.32)) < 0.025, final_written

    def test_the_learnt_bias_carries_into_the_next_take_and_on_stop_clears_it(
        self,
    ) -> None:
        driver = (
            _PEDAL_PLANT
            + """
flight_profile.ACTIVE.write_bias_seed = { pedals = 0.0 }
pilot_args.pedals = 0.15
flight_control.request_take(1, 0.0)
local t = fly(0.0, 25.0, 60.0, 0.15, 0.0)
-- Release: writes stop, the pedal holds (M0-F).
flight_control.request_release(2)
written = {}
t = fly(t, 1.0, 60.0, 0.0, 0.0)
local held = pilot_args.pedals
flight_control.request_take(3, t)
local t2, worst_retake = fly(t, 3.0, 60.0, held, 3.0)
print(string.format("%.6f", worst_retake))
-- Mission stop: the learnt bias goes back to the (zero) seed.
flight_control.on_stop()
written = {}
held = pilot_args.pedals
flight_control.request_take(4, t2 + 1.0)
local _, worst_after_stop = fly(t2 + 1.0, 1.5, 60.0, held, 1.5)
print(string.format("%.6f", worst_after_stop))
"""
        )
        worst_retake, worst_after_stop = (float(x) for x in _run(driver))
        assert worst_retake < 0.03, worst_retake
        assert worst_after_stop > 0.25, worst_after_stop


#: Toy pedal plant WITH a physical stop (low-speed yaw authority
#: amendment, section A) -- same open-loop relation as `_PEDAL_PLANT`
#: (`arg = PLANT_OFFSET - cmd`, first-order lag), but the arg itself
#: cannot move past `PLANT_STOP` in either direction -- the real
#: physical pin `fc_pedal_ceiling` exists to learn. `PLANT_STOP` (0.5)
#: is deliberately tighter than this harness's own `pedal_ceiling_
#: seed_positive`/`_negative` mirror (1.0), so a sustained hold against
#: it is a genuinely WRONG seed the learner must correct -- the same
#: "wrong seed kicks, then is learnt" shape `TestPedalWriteBias` already
#: uses for the write bias itself.
_PEDAL_PLANT_WITH_STOP = """
local PLANT_OFFSET = 0.32
local PLANT_TAU = 0.25
local PLANT_STOP = 0.5
local function plant_step_pinned(dt)
    local cmd = written[2003]
    if cmd == nil then return end
    local target = PLANT_OFFSET - cmd
    local raw = pilot_args.pedals
        + (target - pilot_args.pedals) * (1.0 - math.exp(-dt / PLANT_TAU))
    pilot_args.pedals = math.max(-PLANT_STOP, math.min(PLANT_STOP, raw))
end
local function fly_pinned(t0, seconds, hz)
    local dt = 1.0 / hz
    local t = t0
    while t < t0 + seconds do
        t = t + dt
        flight_control.run_flight_control(t)
        plant_step_pinned(dt)
    end
    return t
end
ap_parked = false
ap_seat = "pilot"
pilot_args.pitch = 0.1
pilot_args.collective = 0.3
-- A sustained ball offset drives the law's own pedal demand steadily
-- (toward whichever ceiling the scenario below is testing), independent
-- of the stop -- the mechanism that winds `t_y` up against the (wrong)
-- believed ceiling and pins the plant.
"""


class TestPedalCeilingLearner:
    """Low-speed yaw authority amendment, section A: a sustained,
    non-saturated hold against a real physical stop (short of the
    write's own +-1 axis end) is learnt as a pedal-ceiling correction.

    Finding 3's own fix (the mutual-exclusion gate in `command_for`
    excluding a ceiling-claimed sample from `learn_write_bias` entirely)
    is a structural, if/else property of `command_for` rather than one
    with an independent wire-observable signature this black-box
    harness can read (`fc_write_bias.pedals` is never sent on the wire,
    only into `trace_write_bias`, gated on a file/env flag this harness
    does not set) -- verified by code reading, not by a second test
    here; flagged in the implementation notes rather than claimed by an
    assertion that cannot actually distinguish the two behaviours."""

    def test_a_sustained_pin_corrects_the_wrong_seed(self) -> None:
        driver = (
            _PEDAL_PLANT_WITH_STOP
            + """
-- Ball offset BELOW centre drives t_y (and so the written command)
-- down, which this plant's own `target = PLANT_OFFSET - cmd` relation
-- turns into a RISING arg (`p_meas = SIGN.pedals * arg = -arg`, so a
-- RISING arg is the NEGATIVE-pedal ceiling, `fc_pedal_ceiling_
-- negative`) -- pins the negative side.
slip_ball_pilot_raw = -1.0
-- The gate's own margin test compares against the BELIEVED ceiling
-- first -- a seed as wrong as this harness's default (1.0, vs the
-- real 0.5 stop) would never register as "near the ceiling" at all
-- (0.5 is nowhere near 1.0's own margin band). A believable first-cut
-- seed, close enough to the real stop that the margin test can fire
-- before the integrator's own clamp ever reaches it, is what section
-- A's design actually assumes (`pedal_ceiling_seed_positive` = 0.678,
-- the real probe reading, not a wild guess).
flight_profile.ACTIVE.pedal_ceiling_seed_negative = -0.52
flight_control.request_take(1, 0.0)
local t = fly_pinned(0.0, 30.0, 60.0)
flight_control.push_flight_control_state(t)
print(sent_lines[#sent_lines])
print(string.format("%.6f", pilot_args.pedals))
"""
        )
        lines = _run(driver)
        status_line, final_arg = lines[0], float(lines[1])
        # The plant is genuinely pinned (within the first-order lag's
        # own settle), confirming the plant-gate precondition.
        assert abs(final_arg - 0.5) < 0.01, final_arg
        # The learner corrects the wrong seed (-0.52) toward the real
        # pin (-0.5) -- six time constants (`pedal_ceiling_tau_s` =
        # 5.0) is ample for a bounded EMA to converge within a few
        # percent.
        ceiling = float(_field(status_line, "fc_pedal_ceiling_negative"))
        assert abs(ceiling - (-0.5)) < 0.05, ceiling

    def test_the_pin_does_not_corrupt_the_write_bias(self) -> None:
        """Finding 3's own regression test, made possible by `flight_
        control.debug_get_write_bias_pedals` (a test-only accessor,
        same posture as the `est_*` exports -- `fc_write_bias.pedals`
        is never sent on the wire, and the flag-gated flight trace that
        also carries it (`trace_write_bias`) cannot be turned on from
        this harness: its own `FLIGHT_TRACE_ENABLED` is computed once
        at module-load time from `lfs.writedir()`, a real-DCS-only
        global no test driver mocks). Holds the SAME sustained pin as
        the test above (claimed by the ceiling learner throughout) and
        asserts `fc_write_bias.pedals` never leaves its seed -- the
        mutual-exclusion gate in `command_for` (`claimed_by_ceiling`)
        is what this proves holds under a real, sustained pin, not just
        by reading the if/else."""
        driver = (
            _PEDAL_PLANT_WITH_STOP
            + """
slip_ball_pilot_raw = -1.0
flight_profile.ACTIVE.pedal_ceiling_seed_negative = -0.52
flight_control.request_take(1, 0.0)
local t = fly_pinned(0.0, 30.0, 60.0)
print(string.format("%.6f", flight_control.debug_get_write_bias_pedals()))
"""
        )
        lines = _run(driver)
        bias_after_pin = float(lines[0])
        # Seeded at 0.32 (`flight_profile.ACTIVE.write_bias_seed`,
        # `_PEDAL_PLANT_WITH_STOP`'s own PLANT_OFFSET) -- a pin claimed
        # by the ceiling learner must never move it.
        assert abs(bias_after_pin - 0.32) < 1e-9, bias_after_pin


#: A take at 150 km/h and 200 m, then `__GOAL__` and 5 s of frames at 60 Hz; prints the written
#: collective (2087) and pitch (2001) at the take and at the end.
_DIRECTION_DRIVER = """
ap_parked = false
ap_seat = "pilot"
pilot_args.pitch = 0.1
pilot_args.collective = 0.3
flight_control.request_take(1, 0.0)
flight_control.run_flight_control(0.0)
local c0, p0 = written[2087], written[2001]
set_desired(2, __GOAL__)
local t = 0.0
for _ = 1, 5 * 60 do
    t = t + 1.0 / 60.0
    flight_control.run_flight_control(t)
end
print(string.format("%.6f %.6f %.6f %.6f", c0, written[2087], p0, written[2001]))
"""


def _direction(goal: str) -> tuple[float, float, float, float]:
    c0, c1, p0, p1 = (
        float(x) for x in _run(_DIRECTION_DRIVER.replace("__GOAL__", goal))[0].split()
    )
    return c0, c1, p0, p1


class TestCollectiveLawDirection:
    """Debug-2026-11-24c, finding 2: the law's collective is positive = up (`LAW_DIR`), command
    2087 positive = down (`SIGN.collective` -1, arg 1102 positive = up). On the one law: a height
    goal above him raises the collective, so the written command falls; one below lowers it, so
    the command rises."""

    def test_a_climb_raises_the_collective(self) -> None:
        c0, c1, _, _ = _direction('{ alt_m = 300.0, alt_ref = "agl" }')
        assert c1 < c0 - 0.05, (c0, c1)

    def test_a_descent_lowers_the_collective(self) -> None:
        c0, c1, _, _ = _direction('{ alt_m = 100.0, alt_ref = "agl" }')
        assert c1 > c0 + 0.05, (c0, c1)


class TestPitchLawDirection:
    """Third re-fly, 2026-11-24 (`plans/flight-lift-vector/debug-2026-11-24c.md`, superseded
    section): command 2001 positive is nose up (`SIGN.pitch = 1.0`, arg 1100 positive = stick aft
    -- the `LAW_DIR.pitch = -1.0` finding was flown, made the loop positive feedback and was
    reverted, `aircraft-layer/research/2026-11-18-bl16-m0-flight-axes-findings.md`). On the one
    law: slowing down raises the nose, so the written command rises; speeding up lowers it."""

    def test_slowing_down_raises_the_written_pitch(self) -> None:
        _, _, p0, p1 = _direction("{ ias_kmh = 100.0 }")
        assert p1 > p0 + 0.05, (p0, p1)

    def test_speeding_up_lowers_the_written_pitch(self) -> None:
        _, _, p0, p1 = _direction("{ ias_kmh = 220.0 }")
        assert p1 < p0 - 0.05, (p0, p1)

    def test_take_stays_bit_exact_on_pitch(self) -> None:
        """The flip (`LAW_DIR.pitch`) and its inverse (`law_domain` on
        the captured command, at `law_init_at_take`) must cancel exactly
        at the take frame, same guarantee `TestCollectiveLawDirection`'s
        sibling bit-exact tests rely on elsewhere in this file."""
        driver = """
ap_parked = false
ap_seat = "pilot"
pilot_args.pitch = 0.23
flight_control.request_take(1, 0.0)
flight_control.run_flight_control(0.0)
print(string.format("%.6f", written[2001]))
"""
        written_pitch = float(_run(driver)[0])
        assert abs(written_pitch - 0.23) <= 0.0011


class TestMi8DirectionChain:
    """BL-21 stage 2f: the whole chain argument -> command (the affine
    map, point 2) -> law -> command -> `LoSetCommand`, for the Mi-8's
    own shipped files (`profiles/mi-8mt.lua`, `flight_profile.lua`'s
    `PROFILES["Mi-8MT"]`) -- "a wrong sign here is the worst failure of
    this feature." The capture/write mapping for all four axes (the
    collective's affine scale/offset is the one place the Mi-8 truly
    differs from a bare sign); the closed loop for collective and pitch
    (same assertions `TestCollectiveLawDirection`/`TestPitchLawDirection`
    make for the Mi-24P -- `LAW_DIR`/`SIGN` are carried unchanged,
    "signs match the Mi-24P's")."""

    _CMD: ClassVar[dict[str, int]] = {
        "pitch": 2001,
        "roll": 2002,
        "pedals": 2003,
        "collective": 2087,
    }

    def _configure_mi8(self) -> str:
        return (
            f'flight_profile.ACTIVE = dofile("{_FLIGHT_PROFILE_LUA.as_posix()}")'
            '.PROFILES["Mi-8MT"]\n'
            f'flight_control.configure(dofile("{_MI8MT_PROFILE_LUA.as_posix()}"))\n'
        )

    def test_capture_is_bit_exact_on_every_axis_with_the_real_profile(self) -> None:
        """The shipped `mode1_axes` numbers themselves (not a synthetic
        affine pair): pitch/roll/pedals a bare sign (argument ==
        +-command), collective the affine `command = 1 - 2*argument`."""
        cases = {
            "pitch": (0.23, 0.23),
            "roll": (-0.31, -0.31),
            "pedals": (0.18, -0.18),
            "collective": (0.4, 1.0 - 2.0 * 0.4),
        }
        for axis, (arg, expected) in cases.items():
            driver = (
                self._configure_mi8()
                + f"pilot_args.{axis} = {arg}\n"
                + "ap_parked = false\n"
                + 'ap_seat = "pilot"\n'
                + "flight_control.request_take(1, 0.0)\n"
                + "flight_control.run_flight_control(0.1)\n"
                + f'print(string.format("%.6f", written[{self._CMD[axis]}]))\n'
            )
            lines = _run(driver)
            assert abs(float(lines[0]) - expected) <= 0.0011, (
                f"axis={axis} arg={arg}: expected {expected}, wrote {lines[0]}"
            )

    def test_a_climb_raises_the_collective(self) -> None:
        """Mirrors `TestCollectiveLawDirection` for the Mi-24P: the
        law's collective is positive = up (`LAW_DIR`), command 2087
        positive = down (the affine map's own sign, `scale.collective
        = -2.0`). A height goal above him raises the collective, so the
        written command falls."""
        driver = (
            self._configure_mi8()
            + """
ap_parked = false
ap_seat = "pilot"
pilot_args.pitch = 0.1
pilot_args.collective = 0.3
flight_control.request_take(1, 0.0)
flight_control.run_flight_control(0.0)
local c0 = written[2087]
set_desired(2, { alt_m = 300.0, alt_ref = "agl" })
local t = 0.0
for _ = 1, 5 * 60 do
    t = t + 1.0 / 60.0
    flight_control.run_flight_control(t)
end
print(string.format("%.6f %.6f", c0, written[2087]))
"""
        )
        c0, c1 = (float(x) for x in _run(driver)[0].split())
        assert c1 < c0 - 0.05, (c0, c1)

    def test_a_descent_lowers_the_collective(self) -> None:
        driver = (
            self._configure_mi8()
            + """
ap_parked = false
ap_seat = "pilot"
pilot_args.pitch = 0.1
pilot_args.collective = 0.3
flight_control.request_take(1, 0.0)
flight_control.run_flight_control(0.0)
local c0 = written[2087]
set_desired(2, { alt_m = 100.0, alt_ref = "agl" })
local t = 0.0
for _ = 1, 5 * 60 do
    t = t + 1.0 / 60.0
    flight_control.run_flight_control(t)
end
print(string.format("%.6f %.6f", c0, written[2087]))
"""
        )
        c0, c1 = (float(x) for x in _run(driver)[0].split())
        assert c1 > c0 + 0.05, (c0, c1)

    def test_slowing_down_raises_the_written_pitch(self) -> None:
        """Mirrors `TestPitchLawDirection` for the Mi-24P: command 2001
        positive is nose up. Slowing down raises the nose, so the
        written command rises."""
        driver = (
            self._configure_mi8()
            + """
ap_parked = false
ap_seat = "pilot"
pilot_args.pitch = 0.1
pilot_args.collective = 0.3
flight_control.request_take(1, 0.0)
flight_control.run_flight_control(0.0)
local p0 = written[2001]
set_desired(2, { ias_kmh = 100.0 })
local t = 0.0
for _ = 1, 5 * 60 do
    t = t + 1.0 / 60.0
    flight_control.run_flight_control(t)
end
print(string.format("%.6f %.6f", p0, written[2001]))
"""
        )
        p0, p1 = (float(x) for x in _run(driver)[0].split())
        assert p1 > p0 + 0.05, (p0, p1)


class TestLawHzScheduling:
    """BL-16 lift-vector law, Stage LV-1 fix (`plans/flight-lift-vector/
    review-lv1.md`, required fix 1) -- `law_update` itself now runs only
    at `profile.law_hz` (not every frame), on a different frame from the
    estimator step every time the two would otherwise land together.
    `flight_control.debug_scheduling_counts()` (diagnostic-only, not on
    any wire) observes the real decision `run_flight_control`/`run_
    active_frame` made each actual frame -- not inferred indirectly from
    a wire-level side effect, which `law_outputs`' own per-frame write
    and the pause/wobble logic would make fragile to read."""

    def test_law_update_runs_near_law_hz_and_never_the_same_frame_as_the_estimator(
        self,
    ) -> None:
        driver = """
ap_parked = false
ap_seat = "pilot"
flight_control.request_take(1, 0.0)
flight_control.run_flight_control(0.0)
local baseline = flight_control.debug_scheduling_counts()
local prev_est, prev_law = baseline.estimator_sample, baseline.law_update
local same_frame_collisions = 0
-- 140 Hz DCS frame rate (the project's own typical measured rate,
-- `aircraft-layer/CLAUDE.md`) for exactly 1 simulated second -- the
-- required fix's own wording ("a 140 Hz frame rate... ~LAW_HZ times
-- per simulated second").
local FRAME_DT = 1.0 / 140.0
local t = 0.0
for _ = 1, 140 do
    t = t + FRAME_DT
    flight_control.run_flight_control(t)
    local counts = flight_control.debug_scheduling_counts()
    local estimator_ran = counts.estimator_sample > prev_est
    local law_ran = counts.law_update > prev_law
    if estimator_ran and law_ran then
        same_frame_collisions = same_frame_collisions + 1
    end
    prev_est, prev_law = counts.estimator_sample, counts.law_update
end
print(same_frame_collisions)
print(prev_law)
print(prev_est)
"""
        lines = _run(driver)
        collisions, law_calls, estimator_calls = (
            int(lines[0]),
            int(lines[1]),
            int(lines[2]),
        )
        # The one property the fix exists for: no single frame ever
        # carries both steps.
        assert collisions == 0
        # ~30 (`law_hz`) over the 1 s window -- loose bounds since the
        # estimator needs two samples (~5 frames) to prime before the
        # law may run at all (the pre-existing un-primed-estimator
        # gate, unchanged by this fix), and the one-frame defer on a
        # would-be collision nudges a tick later by construction.
        assert 20 <= law_calls <= 34, law_calls
        assert 25 <= estimator_calls <= 34, estimator_calls


class TestLv3HeldBankEndWriteBack:
    """LV-3 fix pass (review-lv3.md required fix 2) -- `run_active_
    frame`'s own held-bank-end write-back branch
    (`prev_bank_hold ~= nil and fc_law.bank_hold_deg == nil`), exercised
    through the real `flight_control.lua` orchestration (`request_take`/
    `run_flight_control`), not the law's own internal state alone."""

    def test_held_bank_end_clears_bank_hold_in_flight_desired(self) -> None:
        driver = """
heading_rad = math.rad(0.0)
bank_rad = math.rad(15.0)
ias_mps = 150.0 / 3.6
ap_seat = "pilot"
ap_parked = false
flight_control.run_flight_control(0.0)
flight_control.request_take(1, 0.1)
flight_control.run_flight_control(0.1)
-- Simulate the stale mirror a real session would already carry (`flight_
-- desired.lua`'s own reseed sets `bank_hold_deg` at this same take,
-- `test_flight_desired_lua.py`'s own `TestEdgeSeeding` coverage) -- this
-- harness's mock `desired` is never auto-populated by a take.
desired.bank_hold_deg = 99.0
desired.hdg_mode = "bank"
local before = desired.bank_hold_deg
-- Decelerate to hover (lambda -> 0): the held bank ends, writing the
-- settled heading back -- `write_internal`'s heading branch also clears
-- `bank_hold_deg` (finding 6).
ias_mps = 5.0 / 3.6
for i = 1, 200 do
    local t = 0.1 + i * 0.05
    flight_control.run_flight_control(t)
end
print(tostring(before))
print(tostring(desired.bank_hold_deg))
print(tostring(desired.hdg_mode))
"""
        lines = _run(driver)
        assert lines[0] == "99"
        assert lines[1] == "nil"
        assert lines[2] == "heading"


#: The flight-trace line's own labels, in order, up to the BL-B154 Stage 0 part (`law=`): the
#: estimator, the raw reads, the written command, the learnt pedal stops and the goal fields.
_TRACE_LABELS: tuple[str, ...] = (
    "t",
    "v_n",
    "v_u",
    "v_e",
    "a_f",
    "a_r",
    "a_u",
    "vg",
    "vgf",
    "vgr",
    "phidot",
    "thetadot",
    "psidot",
    "ball",
    "lambda",
    "vec_n",
    "vec_u",
    "vec_e",
    "au_x",
    "au_y",
    "au_z",
    "aoa",
    "aoss",
    "mode",
    "bank",
    "pitch",
    "out_pitch",
    "out_roll",
    "out_pedals",
    "out_collective",
    "phi_bar",
    "bank_hold",
    "eng40",
    "eng41",
    "eng838",
    "eng839",
    "rot42",
    "rot845",
    "h_ref",
    "p_ceil+",
    "p_ceil-",
    "pedal_binding",
    "terrain_return",
    "floor_binding",
    "ias",
    "terrain_binding",
    "alt_goal_m",
    "alt_ref",
    "speed_goal",
    "tf_mode",
    "tf_offset",
)

#: Fields no law fills, which the line must not carry.
_TRACE_GONE_LABELS: tuple[str, ...] = (
    "phi_d",
    "theta_d",
    "t_r",
    "t_p",
    "t_y",
    "turn_coord_pedal",
    "u_c",
    "u_c_rate",
    "r_d",
    "a_f_d",
    "a_r_d",
    "a_u_d",
    "phi_i",
    "theta_i",
    "v_ref",
    "w_ref",
    "pedal_total",
    "a_ref_pedal",
    "terrain_w_floor",
    "terrain_routine",
    "stick_ff_rate",
    "pedal_speed_ff",
    "w_yaw",
    "vff_target",
    "u_c_vff",
    "vff_gate",
    "h_m",
    "n_meas",
    "ball_w",
    "a_u_goal_s",
    "dv_ref",
    "shortfall",
    "shortfall_src",
    "ped_ball_p",
    "ped_ball_i",
    "ped_ff",
    "ped_yaw_damp",
    "routine_v",
    "w_target",
    "power_limited",
    "accel_scale",
    "sink_wall",
    "uc_floor",
    "speed_i_rate",
    "speed_i_frozen",
    "cal_phase",
    "cal_trim",
    "w_tf",
    "stick_lead",
    "stick_trim_pending",
    "u_c_lag",
    "k_stick_stay",
    "k_stick_fade",
    "u_c_lag_s",
    "u_c_rate_want",
)


class TestFlightTraceLineS12Fields:
    """The flight trace line's frame part (sortie 12 design batch, item 7). `string.format` is wrapped in the harness to assert that the
    number of arguments equals the number of `%` specifiers -- Lua silently ignores surplus
    arguments, so a missing label would otherwise shift nothing visible."""

    _DRIVER = """
local real_format = string.format
string.format = function(fmt, ...)
    local specs = 0
    for spec in fmt:gmatch("%%(.)") do
        if spec ~= "%" then specs = specs + 1 end
    end
    local n = select("#", ...)
    if specs ~= n then
        error("format/argument mismatch: " .. specs .. " specs, " .. n .. " args")
    end
    return real_format(fmt, ...)
end
heading_rad = math.rad(0.0)
ias_mps = 200.0 / 3.6
ap_seat = "pilot"
ap_parked = false
flight_control.run_flight_control(0.0)
flight_control.request_take(1, 0.1)
for i = 1, 60 do
    flight_control.run_flight_control(0.1 + i * 0.05)
end
"""

    def _trace_lines(self) -> list[str]:
        lines = _run(
            self._DRIVER,
            patches={
                "local FLIGHT_TRACE_ENABLED = flight_trace_ok and flight_trace_check == true": (
                    "local FLIGHT_TRACE_ENABLED = true"
                ),
                "flight_trace_log(format_trace_line(": "print(format_trace_line(",
            },
        )
        trace = [line for line in lines if line.startswith("t=")]
        assert trace, f"no trace lines printed: {lines[:5]!r}"
        return trace

    @staticmethod
    def _pairs(line: str) -> list[tuple[str, str]]:
        pairs = []
        # `split()`, not `split(" ")`: `trace_write_bias()` is "" while not active, which leaves a
        # trailing space on the line.
        for token in line.split():
            label, sep, value = token.partition("=")
            assert sep == "=", f"token without '=': {token!r}"
            pairs.append((label, value))
        return pairs

    def test_the_frame_fields_lead_the_line_in_order(self) -> None:
        for line in self._trace_lines():
            labels = [label for label, _ in self._pairs(line)]
            assert tuple(labels[: labels.index("law")]) == _TRACE_LABELS

    def test_no_field_of_todays_law_is_left(self) -> None:
        assert len(_TRACE_GONE_LABELS) == 55
        for line in self._trace_lines():
            labels = {label for label, _ in self._pairs(line)}
            assert not labels & set(_TRACE_GONE_LABELS), labels & set(
                _TRACE_GONE_LABELS
            )

    def test_an_active_line_carries_the_goals_and_the_written_command(self) -> None:
        line = [ln for ln in self._trace_lines() if " mode=active " in ln][-1]
        values = dict(self._pairs(line))
        for label in (
            "out_pitch",
            "out_roll",
            "out_pedals",
            "out_collective",
            "h_ref",
            "ias",
            "alt_goal_m",
            "speed_goal",
            "tf_offset",
        ):
            assert math.isfinite(float(values[label])), label
        assert values["alt_ref"] == "agl" and values["tf_mode"] in ("follow", "hold")


class TestSauLampTraceFields:
    """BL-21 stage 2f review, point 7: `sau_lamp`/`sau_bright` are
    appended to the trace line only for an aircraft whose profile names
    `sau_loss_arg` (the Mi-8); the Mi-24P's own line, no such field,
    must stay exactly as it was."""

    _TRACE_PATCHES: ClassVar[dict[str, str]] = {
        "local FLIGHT_TRACE_ENABLED = flight_trace_ok and flight_trace_check == true": (
            "local FLIGHT_TRACE_ENABLED = true"
        ),
        "flight_trace_log(format_trace_line(": "print(format_trace_line(",
    }

    def _configure_mi8(self) -> str:
        return (
            f'flight_profile.ACTIVE = dofile("{_FLIGHT_PROFILE_LUA.as_posix()}")'
            '.PROFILES["Mi-8MT"]\n'
            f'flight_control.configure(dofile("{_MI8MT_PROFILE_LUA.as_posix()}"))\n'
        )

    @staticmethod
    def _trace_lines(lines: list[str]) -> list[str]:
        trace = [line for line in lines if line.startswith("t=")]
        assert trace, f"no trace lines printed: {lines[:5]!r}"
        return trace

    def test_mi8_line_carries_the_lamp_and_its_brightness(self) -> None:
        driver = (
            self._configure_mi8()
            + """
sau_lamp_raw = 1.0
sau_bright_raw = 0.8
ap_parked = false
ap_seat = "pilot"
flight_control.request_take(1, 0.0)
flight_control.run_flight_control(0.1)
"""
        )
        lines = _run(driver, patches=self._TRACE_PATCHES)
        line = self._trace_lines(lines)[-1]
        assert " sau_lamp=1.0000 sau_bright=0.8000" in line, line

    def test_mi24p_line_has_no_lamp_fields_at_all(self) -> None:
        """The default harness preamble already configures the Mi-24P's
        profile (no `sau_loss_arg`); its trace line must not gain
        `sau_lamp`/`sau_bright` tokens from this change."""
        driver = """
ap_parked = false
ap_seat = "pilot"
flight_control.request_take(1, 0.0)
flight_control.run_flight_control(0.1)
"""
        lines = _run(driver, patches=self._TRACE_PATCHES)
        line = self._trace_lines(lines)[-1]
        assert "sau_lamp" not in line and "sau_bright" not in line, line


def test_file_parses_without_a_lua_interpreter_too() -> None:
    """`luac5.1 -p` sanity, independent of whether a runtime interpreter
    is on `PATH` -- mirrors `test_dcs_export_lua_syntax.py`'s own check,
    kept here too since this file's harness needs more than syntax."""
    exe = shutil.which("luac5.1")
    if exe is None:
        pytest.skip("no luac5.1 on PATH")
    result = subprocess.run(
        [exe, "-p", str(_FLIGHT_CONTROL_LUA)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr


#: Turns the flight-trace flag on and prints the measured-control source
#: line instead of logging it (BL-B160).
_MEASURED_SOURCE_PATCHES = {
    "local FLIGHT_TRACE_ENABLED = flight_trace_ok and flight_trace_check == true": (
        "local FLIGHT_TRACE_ENABLED = true"
    ),
    '            debug_log(string.format(\n                "flight measured controls': (
        '            print(string.format(\n                "flight measured controls'
    ),
}


class TestSeatChangeDuringTake:
    """BL-B160 (card 12, 2026-12-14): at a seat change DCS cross-fades the
    controls from one arg set to the other over ~1.5 s. While active the
    measured controls follow the live set; during the fade they are the
    last written command (minus the write bias), and the bias learner
    pauses."""

    def test_measured_controls_follow_the_live_set_through_a_swap(self) -> None:
        driver = """
lfs = { writedir = function() return "/nonexistent-petrobrain-test/" end }
pilot_args.pitch = 0.3
pilot_args.collective = 0.3
ap_seat = "operator"
ap_parked = false
flight_control.request_take(1, 0.0)
flight_control.run_flight_control(0.0)
for i = 1, 30 do flight_control.run_flight_control(i / 60.0) end
-- Fade: both sets live, the pilot set already near zero.
pilot_args.pitch, pilot_args.collective = 0.02, 0.02
operator_args.pitch, operator_args.collective = 0.28, 0.28
print(string.format("written %.6f", written[2001]))
for i = 31, 60 do flight_control.run_flight_control(i / 60.0) end
-- Fade over: only the operator set reads live.
pilot_args.pitch, pilot_args.collective = 0.0, 0.0
operator_args.pitch, operator_args.collective = 0.3, 0.3
for i = 61, 90 do flight_control.run_flight_control(i / 60.0) end
"""
        lines = _run(driver, patches=_MEASURED_SOURCE_PATCHES)
        sources = [
            line for line in lines if line.startswith("flight measured controls")
        ]
        assert [line.split()[4] for line in sources] == ["pilot", "fade", "operator"], (
            sources
        )
        written_before_fade = float(
            next(line for line in lines if line.startswith("written")).split()[1]
        )
        fade_pitch = float(re.search(r"ctl p=(\S+)", sources[1]).group(1))
        # The last written pitch (pre-wobble, no bias on pitch), not either
        # faded set (0.02 / 0.28). One frame of law movement and the
        # +-0.001 wobble apart.
        assert abs(fade_pitch - written_before_fade) < 0.01, (
            fade_pitch,
            written_before_fade,
        )
        operator_pitch = float(re.search(r"ctl p=(\S+)", sources[2]).group(1))
        assert abs(operator_pitch - 0.3) < 1e-9, operator_pitch

    def test_a_cross_fade_does_not_move_the_write_bias(self) -> None:
        driver = (
            _PEDAL_PLANT
            + """
pilot_args.pedals = 0.15
flight_control.request_take(1, 0.0)
local t = fly(0.0, 3.0, 60.0, 0.15, 3.0)
local before = flight_control.debug_get_write_bias_pedals()
-- A 5 s fade with the pilot set stuck near zero: read alone, it would
-- look like a pedal far from the write.
pilot_args.pedals = 0.02
operator_args.pedals = -0.3
for i = 1, 300 do flight_control.run_flight_control(t + i / 60.0) end
print(string.format("%.9f", before))
print(string.format("%.9f", flight_control.debug_get_write_bias_pedals()))
"""
        )
        before, after = (float(x) for x in _run(driver))
        assert abs(after - before) < 1e-9, (before, after)


class TestMi8IdenticalSeatArgsAreAlwaysReadable:
    """BL-21 stage 3 defect 1 (2026-12-29 sortie feedback, "Found before
    the take"/"Defects found"): the Mi-8's two seats read the identical
    cockpit args (`profiles/mi-8mt.lua`'s own "one measured control-
    position set ... reused for both seats"), so `axis_magnitude("pilot")`
    and `axis_magnitude("operator")` are always equal -- "both live" can
    never be a real cross-fade there, only the same read sampled twice.
    Before the fix, `update_live_seat_tracking`/`active_read_seat` read
    this as a permanent cross-fade (`fc_live_state == "both"`): the
    per-frame measured control fell back to the law's own last write
    instead of the real argument, and the write-bias learner (gated on
    `active_read_seat() ~= nil`) never ran at all."""

    def _configure_mi8(self) -> str:
        return (
            f'flight_profile.ACTIVE = dofile("{_FLIGHT_PROFILE_LUA.as_posix()}")'
            '.PROFILES["Mi-8MT"]\n'
            f'flight_control.configure(dofile("{_MI8MT_PROFILE_LUA.as_posix()}"))\n'
        )

    _TRACE_PATCHES: ClassVar[dict[str, str]] = {
        "local FLIGHT_TRACE_ENABLED = flight_trace_ok and flight_trace_check == true": (
            "local FLIGHT_TRACE_ENABLED = true"
        ),
        "flight_trace_log(format_trace_line(": "print(format_trace_line(",
    }

    def test_the_measured_control_tracks_the_real_argument_not_the_last_write(
        self,
    ) -> None:
        driver = (
            self._configure_mi8()
            + """
pilot_args.roll = 0.2
flight_control.request_take(1, 0.0)
flight_control.run_flight_control(0.1)
-- DCS adds the player's own trim to the write (sortie 2026-12-29): the
-- argument settles somewhere else entirely, never touched by this
-- driver again -- a stand-in for the trim, not a movement Petrovich's
-- own law commanded.
pilot_args.roll = -0.07
for i = 1, 20 do
    flight_control.run_flight_control(0.1 + i * (1.0 / 140.0))
end
"""
        )
        lines = _run(driver, patches=self._TRACE_PATCHES)
        trace = [line for line in lines if line.startswith("t=")]
        assert trace, lines[:5]
        match = re.search(r" ck_r=(\S+)", trace[-1])
        assert match is not None, trace[-1]
        ck_r = float(match.group(1))
        # The live argument (-0.07) once the estimator has re-sampled it,
        # never the frozen take-frame write (0.2) the defect reads
        # forever once both "live" states look identical.
        assert abs(ck_r - (-0.07)) <= 1e-3, trace[-1]


class TestMi8TrimHandover:
    """BL-21 stage 3 defect 2 (2026-12-29 sortie feedback), end to end on
    the real Mi-8 profile (both defects together, as flown): a stand-in
    cockpit that adds a constant trim to every write, settling first
    order the way the flight's own data fit it (k approx 0.69 per
    ~0.037 s step -- `TestFastWriteBiasTrim._PLANT`'s own evidence),
    both seats reading the identical argument (defect 1; `profiles/
    mi-8mt.lua`'s own pilot/operator identity needs no special-casing
    here, `_configure_mi8` loads it as shipped). A representative sample
    of real offsets (0, +-0.05, +-0.1, +-0.27 -- the largest real trim
    actually flown was later found to be 0.46 on roll, see
    `TestFastWriteBiasTrim`) and a re-trim between takes."""

    def _configure_mi8(self) -> str:
        return (
            f'flight_profile.ACTIVE = dofile("{_FLIGHT_PROFILE_LUA.as_posix()}")'
            '.PROFILES["Mi-8MT"]\n'
            f'flight_control.configure(dofile("{_MI8MT_PROFILE_LUA.as_posix()}"))\n'
        )

    _TRACE_PATCHES: ClassVar[dict[str, str]] = {
        "local FLIGHT_TRACE_ENABLED = flight_trace_ok and flight_trace_check == true": (
            "local FLIGHT_TRACE_ENABLED = true"
        ),
        "flight_trace_log(format_trace_line(": "print(format_trace_line(",
    }

    #: The roll plant (CMD 2002, SIGN.roll/scale/offset all identity on
    #: the Mi-8), parametrized by `offset` (a mutable table field,
    #: `mech_offset.value`, so a driver can re-trim between takes) and
    #: `start` (the take's own captured stick position).
    @staticmethod
    def _plant(offset: float, start: float) -> str:
        return f"""
local mech_offset = {{ value = {offset!r} }}
local STEP_S = 0.037
local K = 0.69
local plant_t = nil
local function plant_step(t)
    if plant_t == nil then
        plant_t = t
        return
    end
    while t - plant_t >= STEP_S do
        plant_t = plant_t + STEP_S
        local cmd = written[2002]
        if cmd == nil then break end
        local landed = cmd - mech_offset.value
        pilot_args.roll = landed + K * (pilot_args.roll - landed)
    end
end
local function fly(t0, seconds, hz)
    local dt = 1.0 / hz
    local t = t0
    while t < t0 + seconds do
        t = t + dt
        flight_control.run_flight_control(t)
        plant_step(t)
    end
    return t
end
pilot_args.roll = {start!r}
"""

    #: The handover window this class checks against: 0.3 s at 140 Hz,
    #: longer than the Mi-8 profile's `write_bias_fast_hold_s`. Past this, the real one_law's own bank/heading hold
    #: (not this mechanism) is free to move the roll command for reasons
    #: that have nothing to do with the trim jolt -- out of scope here.
    _HANDOVER_FRAMES = 42

    @pytest.mark.parametrize("offset", [0.0, 0.05, -0.05, 0.1, -0.1, 0.27, -0.27])
    def test_offsets(self, offset: float) -> None:
        driver = (
            self._configure_mi8()
            + self._plant(offset, 0.2)
            + f"""
flight_control.request_take(1, 0.0)
local worst = 0.0
local dt = 1.0 / 140.0
local t = 0.0
for i = 1, {self._HANDOVER_FRAMES} do
    t = t + dt
    flight_control.run_flight_control(t)
    plant_step(t)
    worst = math.max(worst, math.abs(written[2002] - 0.2))
end
print(string.format("%.6f", flight_control.debug_get_write_bias("roll")))
print(string.format("%.6f", worst))
"""
        )
        bias, worst = (float(x) for x in _run(driver))
        # The estimate lands close to the real offset within the
        # handover window -- a little further off at the larger
        # magnitudes (measured: 0.0225 at 0.27), the estimator's own
        # take-time safety margin trading a little accuracy this early
        # for never mistaking an early reading for the whole trim (see
        # `fast_write_bias`'s own comment).
        assert abs(bias - offset) <= 0.03, (offset, bias)
        # The largest departure from the captured take position, inside
        # that same window, never reaches the offset itself -- bounded,
        # not sustained or amplified by the handover (an unresolved
        # bias, by contrast, drives the write to chase the argument
        # without limit -- `command_for`'s own `base.l = inp.l`
        # feedback).
        assert worst <= abs(offset) + 0.03, (offset, worst, bias)

    def test_measured_control_matches_the_real_argument_through_the_handover(
        self,
    ) -> None:
        driver = (
            self._configure_mi8()
            + self._plant(0.27, 0.2)
            + f"""
flight_control.request_take(1, 0.0)
local dt = 1.0 / 140.0
local t = 0.0
for i = 1, {self._HANDOVER_FRAMES} do
    t = t + dt
    flight_control.run_flight_control(t)
    plant_step(t)
end
"""
        )
        lines = _run(driver, patches=self._TRACE_PATCHES)
        trace = [line for line in lines if line.startswith("t=")]
        assert trace, lines[:5]
        match = re.search(r" ck_r=(\S+)", trace[-1])
        assert match is not None, trace[-1]
        ck_r = float(match.group(1))
        # Re-derive the argument the trace line itself was generated
        # from, the same way (a180/a181/.../.-named raw-arg fields are
        # trace-only diagnostics, not a stable read for a test, so the
        # bare roll arg is re-read via `debug_get_write_bias`'s sibling
        # accessor instead): `ck_r` is the measured control, `AXIS_SCALE.
        # roll`/`AXIS_OFFSET.roll` are identity on the Mi-8, so `ck_r`
        # must equal the real argument, never a frozen write.
        match_a181 = re.search(r" a181=(\S+)", trace[-1])
        assert match_a181 is not None, trace[-1]
        assert abs(ck_r - float(match_a181.group(1))) <= 1e-3, trace[-1]

    def test_a_retrim_between_takes_is_not_carried_into_the_next_one(self) -> None:
        driver = (
            self._configure_mi8()
            + self._plant(0.1, 0.2)
            + """
flight_control.request_take(1, 0.0)
local t = fly(0.0, 1.0, 140.0)
local bias_after_first = flight_control.debug_get_write_bias("roll")
flight_control.request_release(2)
written = {}
-- The player re-trims the other way while parked, then holds the stick
-- at a fresh position before the next take.
mech_offset.value = -0.15
pilot_args.roll = 0.3
t = t + 0.1
flight_control.request_take(3, t)
flight_control.run_flight_control(t + 0.1)
print(string.format("%.6f", bias_after_first))
print(string.format("%.6f", written[2002]))
"""
        )
        bias_after_first, second_take_write = (float(x) for x in _run(driver))
        assert abs(bias_after_first - 0.1) <= 0.02
        # The second take's very first write is bit-exact to the fresh
        # capture (0.3) -- the stale bias from the first take, and the
        # samples it was fitted from, do not survive the retake.
        assert abs(second_take_write - 0.3) <= 0.0011
