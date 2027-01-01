"""`Petrobrain/debug_api.lua` (debug API, testing aid, 2026-12-04; DCS
World video game add-on) run whole against a real Lua interpreter, with
`core.lua`'s own JSON helpers sliced out of the real file and the DCS
globals stubbed. Skips cleanly without a Lua interpreter on `PATH`.

Covers: off without the flag file; a pulse refused before mission time
1 s, taken after, ended by its clock and early by its floor; a law setting
changed only when it exists as a number, restored by reset and by
`on_stop`."""

from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

import pytest

_PETROBRAIN_DIR = Path(__file__).resolve().parent.parent / "dcs-export" / "Petrobrain"
_EXEC_TOOLS: tuple[str, ...] = ("luajit", "lua5.5", "lua5.1", "lua")


def _lua_executable() -> str | None:
    for tool in _EXEC_TOOLS:
        found = shutil.which(tool)
        if found is not None:
            return found
    return None


def _extract_lua_function(path: Path, name: str) -> str:
    """Same technique as `test_core_lua.py`'s own copy (duplicated across
    test files, this project's convention)."""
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
    raise AssertionError(f"no matching end for {name}")


def _run(tmp_path: Path, body: str, *, flag: bool) -> list[str]:
    lua = _lua_executable()
    if lua is None:
        pytest.skip("no Lua interpreter on PATH")
    if flag:
        (tmp_path / "Scripts\\aircraft_layer_debug_api.flag").write_text("")
    core = _PETROBRAIN_DIR / "core.lua"
    helpers = "\n".join(
        _extract_lua_function(core, n)
        for n in (
            "json_escape_string",
            "extract_json_string_field",
            "extract_json_number_field",
        )
    )
    module_path = str(_PETROBRAIN_DIR / "debug_api.lua")
    script = f"""
lfs = {{ writedir = function() return {str(tmp_path) + "/"!r} end }}
{helpers}
_G.json_escape_string = json_escape_string
_G.extract_json_string_field = extract_json_string_field
_G.extract_json_number_field = extract_json_number_field
debug_log = function(_) end
sent = {{}}
client = {{ send = function(_, line) sent[#sent + 1] = line; return true end,
           close = function() end }}
flight_profile = {{ ACTIVE = {{ omega_heading = 0.3, name = "Mi-24P" }} }}
local M = dofile({module_path!r})
local function out(s) io.write(tostring(s), "\\n") end
local function acks() for _, l in ipairs(sent) do out("ACK " .. (l:gsub("\\n$", ""))) end; sent = {{}} end
{body}
"""
    script_file = tmp_path / "run.lua"
    script_file.write_text(script)
    result = subprocess.run(
        [lua, str(script_file)], capture_output=True, text=True, check=False
    )
    assert result.returncode == 0, result.stderr
    return result.stdout.splitlines()


def test_off_without_flag_file(tmp_path: Path) -> None:
    lines = _run(
        tmp_path,
        """
out(M.ENABLED)
M.handle_pulse_command('{"op":"debug_pulse","axis":"pitch","offset":0.1,"hold_s":2}', 5.0)
out(M.pulse_offset(5.5, 500))
M.forward_trace("t=1.0 x=2")
out(#sent)
""",
        flag=False,
    )
    assert lines == ["false", "nil", "0"]


def test_pulse_lifecycle(tmp_path: Path) -> None:
    lines = _run(
        tmp_path,
        """
out(M.ENABLED)
M.handle_pulse_command('{"op":"debug_pulse","axis":"pitch","offset":0.1,"hold_s":2}', 0.5)
acks()
out(M.pulse_offset(0.6, 500))
M.handle_pulse_command('{"op":"debug_pulse","axis":"yaw","offset":0.1,"hold_s":2}', 5.0)
acks()
M.handle_pulse_command('{"op":"debug_pulse","axis":"pitch","offset":-0.05,"hold_s":2}', 5.0)
acks()
local a, o = M.pulse_offset(5.5, 500)
out(a .. " " .. o)
out(M.pulse_offset(7.1, 500))
acks()
M.handle_pulse_command('{"op":"debug_pulse","axis":"roll","offset":0.2,"hold_s":10,"min_agl_m":300}', 8.0)
acks()
out(M.pulse_offset(8.5, 250))
acks()
M.forward_trace('t=8.5 mode=active')
acks()
""",
        flag=True,
    )
    assert lines[0] == "true"
    assert "mission time under 1 s" in lines[1]
    assert lines[2] == "nil"
    assert "axis must be" in lines[3]
    assert "pulse taken: pitch -0.050 for 2.00 s" in lines[4]
    assert lines[5] == "pitch -0.05"
    assert lines[6] == "nil"
    assert "pulse ended: pitch" in lines[7]
    assert "ends below 300 m AGL" in lines[8]
    assert lines[9] == "nil"
    assert "pulse ended early: 250 m AGL" in lines[10]
    assert lines[11] == 'ACK {"ft":"t=8.5 mode=active"}'


def test_profile_set_refuse_reset_and_stop(tmp_path: Path) -> None:
    lines = _run(
        tmp_path,
        """
M.handle_profile_command('{"op":"debug_profile","key":"omega_heading","value":0.5}', 3.0)
acks()
out(flight_profile.ACTIVE.omega_heading)
M.handle_profile_command('{"op":"debug_profile","key":"name","value":1}', 3.0)
acks()
M.handle_profile_command('{"op":"debug_profile","key":"no_such_key","value":1}', 3.0)
acks()
M.handle_profile_command('{"op":"debug_profile","reset":true}', 3.0)
acks()
out(flight_profile.ACTIVE.omega_heading)
M.handle_profile_command('{"op":"debug_profile","key":"omega_heading","value":0.9}', 3.0)
acks()
M.on_stop()
out(flight_profile.ACTIVE.omega_heading)
""",
        flag=True,
    )
    assert "profile set: omega_heading 0.3 -> 0.5" in lines[0]
    assert lines[1] == "0.5"
    assert "name is not a number setting" in lines[2]
    assert "no_such_key is not a number setting" in lines[3]
    assert "1 keys restored" in lines[4]
    assert lines[5] == "0.3"
    assert "-> 0.9" in lines[6]
    assert lines[7] == "0.3"


def test_hold_ramps_carries_ends_and_floor_ends_all(tmp_path: Path) -> None:
    lines = _run(
        tmp_path,
        """
local function cmd() return { pitch = 0.1, roll = 0.0, pedals = 0.0, collective = 0.2 } end
M.handle_hold_command('{"op":"debug_hold","axis":"collective","value":0.6,"ramp_s":4,"hold_s":10}', 5.0)
acks()
local c = cmd(); M.apply(5.0, 500, c); out(string.format("%.3f", c.collective))
c = cmd(); M.apply(7.0, 500, c); out(string.format("%.3f", c.collective))
out(M.hold_state())
M.handle_hold_command('{"op":"debug_hold","axis":"collective","value":0.0,"ramp_s":1,"hold_s":2,"release_s":0}', 7.0)
acks()
c = cmd(); M.apply(7.0, 500, c); out(string.format("%.3f", c.collective))
c = cmd(); M.apply(7.5, 500, c); out(string.format("%.3f %.3f", c.collective, c.pitch))
c = cmd(); M.apply(9.1, 500, c); out(string.format("%.3f", c.collective))
acks()
M.handle_hold_command('{"op":"debug_hold","axis":"pitch","value":0.15,"hold_s":10,"min_agl_m":300,"release_s":0}', 10.0)
M.handle_pulse_command('{"op":"debug_pulse","axis":"roll","offset":0.05,"hold_s":5}', 10.0)
acks()
c = cmd(); M.apply(10.1, 500, c); out(string.format("%.3f %.3f", c.pitch, c.roll))
c = cmd(); M.apply(10.2, 250, c); out(string.format("%.3f %.3f", c.pitch, c.roll))
acks()
out(M.hold_state())
M.handle_hold_command('{"op":"debug_hold","axis":"pitch","value":2,"hold_s":1}', 11.0)
acks()
M.handle_release_command('{"op":"debug_release"}', 12.0)
acks()
""",
        flag=True,
    )
    assert "hold taken: collective to +0.600 over 4.00 s" in lines[0]
    assert lines[1] == "0.200"
    assert lines[2] == "0.400"  # halfway up the ramp
    assert lines[3] == "collective:0.400"
    assert "hold taken: collective to +0.000" in lines[4]
    assert lines[5] == "0.400"  # carries on from where the old hold stood
    assert lines[6] == "0.200 0.100"  # law's pitch untouched
    assert lines[7] == "0.200"  # law has the collective again
    assert "hold ended: collective" in lines[8]
    assert "hold taken: pitch" in lines[9] and "pulse taken: roll" in lines[10]
    assert lines[11] == "0.150 0.050"
    assert lines[12] == "0.100 0.000"
    assert "all ended early: 250 m AGL is under 300 m" in lines[13]
    assert "hold ended: pitch" in lines[14]
    assert lines[15] == "nil"
    assert "value must be a number from -1 to 1" in lines[16]
    assert "released: 0 holds" in lines[17]


def test_hold_hands_back_over_release_s(tmp_path: Path) -> None:
    lines = _run(
        tmp_path,
        """
local law = { pitch = 0.0, roll = 0.0, pedals = 0.0, collective = 0.5 }
local function cmd() return { pitch = law.pitch, roll = 0.0, pedals = 0.0, collective = law.collective } end
M.handle_hold_command('{"op":"debug_hold","axis":"collective","value":-0.5,"hold_s":2,"release_s":1}', 5.0)
local c = cmd(); M.apply(5.0, 500, c); out(string.format("%.3f", c.collective))
c = cmd(); M.apply(7.0, 500, c); out(string.format("%.3f", c.collective))
c = cmd(); M.apply(7.5, 500, c); out(string.format("%.3f", c.collective))
c = cmd(); M.apply(8.0, 500, c); out(string.format("%.3f", c.collective))
out(M.hold_state())
M.handle_hold_command('{"op":"debug_hold","axis":"pitch","value":0.2,"hold_s":30}', 9.0)
c = cmd(); M.apply(9.0, 500, c)
M.handle_release_command('{"op":"debug_release"}', 9.5)
c = cmd(); M.apply(9.5, 500, c); out(string.format("%.3f", c.pitch))
c = cmd(); M.apply(10.0, 500, c); out(string.format("%.3f", c.pitch))
c = cmd(); M.apply(10.6, 500, c); out(string.format("%.3f", c.pitch))
acks()
""",
        flag=True,
    )
    assert lines[:4] == ["-0.500", "-0.500", "0.000", "0.500"]  # halfway back at 7.5 s
    assert lines[4] == "nil"
    assert lines[5:8] == ["0.200", "0.100", "0.000"]
    assert any("released: 1 holds handing back" in line for line in lines)


def test_profile_one_law_keys_bounded_reset_and_stop(tmp_path: Path) -> None:
    """BL-B154 in-flight values (testing aid): `one_law__NAME` sets `profile.one_law.NAME`, only
    for a listed name and inside its bounds; `reset` and the mission's stop restore it."""
    lines = _run(
        tmp_path,
        """
flight_profile.ACTIVE.one_law = { k_rate_pitch = 1.5, stick_rate_max = 1.5, lift_cell = 6.5 }
M.handle_profile_command('{"op":"debug_profile","key":"one_law__k_rate_pitch","value":2.0}', 3.0)
acks()
out(flight_profile.ACTIVE.one_law.k_rate_pitch)
M.handle_profile_command('{"op":"debug_profile","key":"one_law__stick_rate_max","value":9.0}', 3.0)
acks()
M.handle_profile_command('{"op":"debug_profile","key":"one_law__k_rate_pitch","value":0.5}', 3.0)
acks()
M.handle_profile_command('{"op":"debug_profile","key":"one_law__lift_cell","value":6.0}', 3.0)
acks()
M.handle_profile_command('{"op":"debug_profile","key":"one_law__beta_rest_tau_s","value":4.0}', 3.0)
acks()
M.handle_profile_command('{"op":"debug_profile","reset":true}', 3.0)
acks()
out(flight_profile.ACTIVE.one_law.k_rate_pitch)
M.handle_profile_command('{"op":"debug_profile","key":"one_law__k_rate_pitch","value":2.5}', 3.0)
acks()
M.on_stop()
out(flight_profile.ACTIVE.one_law.k_rate_pitch)
out(flight_profile.ACTIVE.one_law.lift_cell)
""",
        flag=True,
    )
    assert "profile set: one_law__k_rate_pitch 1.5 -> 2" in lines[0]
    assert lines[1] in ("2", "2.0")
    assert "one_law__stick_rate_max must be from 1 to 2" in lines[2]
    assert "one_law__k_rate_pitch must be from 1 to 2.5" in lines[3]
    assert "lift_cell is not a settable one-law setting" in lines[4]
    # A listed name the profile does not carry is refused, not created.
    assert "is not a number setting" in lines[5]
    assert "1 keys restored" in lines[6]
    assert lines[7] == "1.5"
    assert "-> 2.5" in lines[8]
    assert lines[9] == "1.5"
    assert lines[10] == "6.5"


def test_the_routine_descent_is_settable_inside_its_bounds(tmp_path: Path) -> None:
    lines = _run(
        tmp_path,
        """
flight_profile.ACTIVE.one_law = {}
flight_profile.ACTIVE.routine_descent_rate_mps = 7.5
for _, value in ipairs({ "10", "10.1", "2.9" }) do
    M.handle_profile_command('{"op":"debug_profile","key":"one_law__routine_descent_rate_mps",'
        .. '"value":' .. value .. '}', 3.0)
    acks()
end
out(flight_profile.ACTIVE.routine_descent_rate_mps)
""",
        flag=True,
    )
    assert "profile set: one_law__routine_descent_rate_mps 7.5 -> 10" in lines[0]
    for line in lines[1:3]:
        assert "one_law__routine_descent_rate_mps must be from 3 to 10" in line
    assert float(lines[3]) == 10.0


def test_card_9s_climb_is_settable_as_a_one_law_key_inside_its_bounds(
    tmp_path: Path,
) -> None:
    """Card 9 row 3 (2026-12-07, testing aid): `one_law__routine_climb_rate_mps` sets the
    profile's own top-level `routine_climb_rate_mps` (it is not in the `one_law` block, which is
    why the card's key was refused), from 4 to 15 m/s; outside that, or not finite, it is
    refused; `reset` restores it; nothing is created in the `one_law` block."""
    lines = _run(
        tmp_path,
        """
flight_profile.ACTIVE.one_law = { k_rate_pitch = 1.5 }
flight_profile.ACTIVE.routine_climb_rate_mps = 8.0
local function set(value)
    M.handle_profile_command('{"op":"debug_profile","key":"one_law__routine_climb_rate_mps","value":'
        .. value .. '}', 3.0)
    acks()
end
set("12")
out(flight_profile.ACTIVE.routine_climb_rate_mps)
set("15.5")
set("3.9")
set("1e999")
out(flight_profile.ACTIVE.routine_climb_rate_mps)
out(tostring(flight_profile.ACTIVE.one_law.routine_climb_rate_mps))
M.handle_profile_command('{"op":"debug_profile","reset":true}', 3.0)
acks()
out(flight_profile.ACTIVE.routine_climb_rate_mps)
""",
        flag=True,
    )
    assert "profile set: one_law__routine_climb_rate_mps 8 -> 12" in lines[0].replace(
        ".0", ""
    )
    assert lines[1] in ("12", "12.0")
    for line in lines[2:5]:
        assert "one_law__routine_climb_rate_mps must be from 4 to 15" in line
    assert lines[5] in ("12", "12.0")
    assert lines[6] == "nil"
    assert "1 keys restored" in lines[7]
    assert lines[8] in ("8", "8.0")


def test_card_3s_lift_term_can_be_switched_off_and_nothing_past_its_range(
    tmp_path: Path,
) -> None:
    """BL-B154 amendment 6 (plan 1.16 (8), card 3 row 2): `one_law__lift_per_vs_scale` 0 is
    accepted (the lift row's look-ahead off) and 1 puts it back; each of the three new keys is
    refused outside its range (1.16 (4), D6-5) and when not finite."""
    lines = _run(
        tmp_path,
        """
flight_profile.ACTIVE.one_law = { lift_per_vs_scale = 1.0, lift_ahead_s = 0.4, lead_height_m = 5.0 }
local function set(key, value)
    M.handle_profile_command('{"op":"debug_profile","key":"one_law__' .. key .. '","value":'
        .. value .. '}', 3.0)
    acks()
end
set("lift_per_vs_scale", "0")
out(flight_profile.ACTIVE.one_law.lift_per_vs_scale)
set("lift_per_vs_scale", "1")
out(flight_profile.ACTIVE.one_law.lift_per_vs_scale)
set("lift_per_vs_scale", "2.1")
set("lift_per_vs_scale", "-0.1")
set("lift_ahead_s", "0.9")
set("lead_height_m", "1.5")
set("lead_height_m", "10.5")
set("lead_height_m", "1e999")
out(flight_profile.ACTIVE.one_law.lift_ahead_s)
out(flight_profile.ACTIVE.one_law.lead_height_m)
""",
        flag=True,
    )
    assert "profile set: one_law__lift_per_vs_scale 1 -> 0" in lines[0].replace(
        ".0", ""
    )
    assert lines[1] in ("0", "0.0")
    assert lines[3] in ("1", "1.0")
    assert "one_law__lift_per_vs_scale must be from 0 to 2" in lines[4]
    assert "one_law__lift_per_vs_scale must be from 0 to 2" in lines[5]
    assert "one_law__lift_ahead_s must be from 0 to 0.8" in lines[6]
    assert "one_law__lead_height_m must be from 2 to 10" in lines[7]
    assert "one_law__lead_height_m must be from 2 to 10" in lines[8]
    assert "one_law__lead_height_m must be from 2 to 10" in lines[9]
    assert lines[10] == "0.4"
    assert lines[11] in ("5", "5.0")


def test_card_5s_row_4_values_go_to_0_and_back_and_nothing_past_their_range(
    tmp_path: Path,
) -> None:
    """BL-B154 amendment 7 (plan 1.17 (5), card 5 row 4): `one_law__accel_age_s` and
    `one_law__speed_trail_s` 0 are accepted (the law of 1.16) and the shipped values put them
    back; each is refused outside its range (0 to 0.4 s, 0 to 2 s; D7-4) and when not
    finite."""
    lines = _run(
        tmp_path,
        """
flight_profile.ACTIVE.one_law = { accel_age_s = 0.15, speed_trail_s = 1.0 }
local function set(key, value)
    M.handle_profile_command('{"op":"debug_profile","key":"one_law__' .. key .. '","value":'
        .. value .. '}', 3.0)
    acks()
end
set("accel_age_s", "0")
set("speed_trail_s", "0")
out(flight_profile.ACTIVE.one_law.accel_age_s)
out(flight_profile.ACTIVE.one_law.speed_trail_s)
set("accel_age_s", "0.15")
set("speed_trail_s", "1")
set("accel_age_s", "0.41")
set("accel_age_s", "-0.01")
set("speed_trail_s", "2.1")
set("speed_trail_s", "1e999")
out(flight_profile.ACTIVE.one_law.accel_age_s)
out(flight_profile.ACTIVE.one_law.speed_trail_s)
""",
        flag=True,
    )
    assert "profile set: one_law__accel_age_s" in lines[0]
    assert "profile set: one_law__speed_trail_s" in lines[1]
    assert lines[2] in ("0", "0.0") and lines[3] in ("0", "0.0")
    assert "profile set: one_law__accel_age_s" in lines[4]
    assert "profile set: one_law__speed_trail_s" in lines[5]
    assert "one_law__accel_age_s must be from 0 to 0.4" in lines[6]
    assert "one_law__accel_age_s must be from 0 to 0.4" in lines[7]
    assert "one_law__speed_trail_s must be from 0 to 2" in lines[8]
    assert "one_law__speed_trail_s must be from 0 to 2" in lines[9]
    assert lines[10] == "0.15"
    assert lines[11] in ("1", "1.0")


def test_the_ground_values_go_off_and_back_and_nothing_past_their_range(
    tmp_path: Path,
) -> None:
    """BL-B154 amendment 9 (plan 1.19 (3)): `ground_need_lag_s` 0 (each point at its own time) is
    accepted; each value is refused outside its range (share 0.25 to 1, rate ahead 0.5 to 4 s,
    lag 0 to 2 s) and when not finite. The stage's switch `ground_ahead` is gone (BL-B162):
    refused as an unknown key."""
    lines = _run(
        tmp_path,
        """
flight_profile.ACTIVE.one_law = { ground_rise_share = 0.5, ground_rate_ahead_s = 1.0,
    ground_need_lag_s = 0.6 }
local function set(key, value)
    M.handle_profile_command('{"op":"debug_profile","key":"one_law__' .. key .. '","value":'
        .. value .. '}', 3.0)
    acks()
end
set("ground_need_lag_s", "0")
out(flight_profile.ACTIVE.one_law.ground_need_lag_s)
set("ground_ahead", "0")
set("ground_rise_share", "0.2")
set("ground_rate_ahead_s", "4.5")
set("ground_need_lag_s", "1e999")
out(flight_profile.ACTIVE.one_law.ground_rise_share)
out(flight_profile.ACTIVE.one_law.ground_rate_ahead_s)
out(tostring(flight_profile.ACTIVE.one_law.ground_ahead))
""",
        flag=True,
    )
    assert "profile set: one_law__ground_need_lag_s" in lines[0]
    assert lines[1] in ("0", "0.0")
    assert "one_law__ground_ahead is not a settable one-law setting" in lines[2]
    assert "one_law__ground_rise_share must be from 0.25 to 1" in lines[3]
    assert "one_law__ground_rate_ahead_s must be from 0.5 to 4" in lines[4]
    assert "one_law__ground_need_lag_s must be from 0 to 2" in lines[5]
    assert lines[6] == "0.5"
    assert lines[7] in ("1", "1.0")
    assert lines[8] == "nil"


def test_amendment_10s_values_go_off_and_back_and_nothing_past_their_range(
    tmp_path: Path,
) -> None:
    """BL-B154 amendment 10 (plan 1.20 (3), card 9 rows 1 and 2): the two sideslip gains 0 (the
    ball loop) are accepted; each value is refused outside its range (pace 0.8 to 3.5 m/s^2,
    widened by BL-21 stage 3 for the Mi-8MT's own shipped 3.0; time 5 to 20 s, gains 0 to 0.03)
    and when not finite; the sane-values ceiling
    `climb_sane_max_mps` is not settable (U95), nor the removed switches `ground_perf` and
    `slip_pedals` (BL-B162)."""
    lines = _run(
        tmp_path,
        """
flight_profile.ACTIVE.one_law = { perf_slow_accel_mps2 = 1.5, ground_slow_time_s = 10.0,
    k_slip_pedal = 0.012, k_slip_pedal_p = 0.015, climb_sane_max_mps = 25.0 }
local function set(key, value)
    M.handle_profile_command('{"op":"debug_profile","key":"one_law__' .. key .. '","value":'
        .. value .. '}', 3.0)
    acks()
end
set("k_slip_pedal", "0")
set("k_slip_pedal_p", "0")
out(flight_profile.ACTIVE.one_law.k_slip_pedal_p)
set("slip_pedals", "0")
set("ground_perf", "0")
set("perf_slow_accel_mps2", "0.7")
set("ground_slow_time_s", "21")
set("k_slip_pedal", "0.031")
set("k_slip_pedal_p", "1e999")
set("climb_sane_max_mps", "12")
out(flight_profile.ACTIVE.one_law.perf_slow_accel_mps2)
out(flight_profile.ACTIVE.one_law.climb_sane_max_mps)
""",
        flag=True,
    )
    assert "profile set: one_law__k_slip_pedal" in lines[0]
    assert "profile set: one_law__k_slip_pedal_p" in lines[1]
    assert lines[2] in ("0", "0.0")
    assert "one_law__slip_pedals is not a settable one-law setting" in lines[3]
    assert "one_law__ground_perf is not a settable one-law setting" in lines[4]
    assert "one_law__perf_slow_accel_mps2 must be from 0.8 to 3.5" in lines[5]
    assert "one_law__ground_slow_time_s must be from 5 to 20" in lines[6]
    assert "one_law__k_slip_pedal must be from 0 to 0.03" in lines[7]
    assert "one_law__k_slip_pedal_p must be from 0 to 0.03" in lines[8]
    assert "one_law__climb_sane_max_mps is not a settable one-law setting" in lines[9]
    assert lines[10] == "1.5"
    assert lines[11] in ("25", "25.0")


def test_amendment_12as_values_go_off_and_back_and_nothing_past_their_range(
    tmp_path: Path,
) -> None:
    """BL-B154 amendment 12a (plan 1.22 D12-12, card 10): `best_climb_kmh` and `lift_span_mps`
    inside their in-flight ranges (60 to 150 km/h, 0.5 to 4 m/s) are accepted; each is refused
    outside its range and when not finite; `speed_give_floor_kmh`, which left the one law's block,
    is not settable there, nor the removed switches `speed_lift` and `climb_by_speed`
    (BL-B162)."""
    lines = _run(
        tmp_path,
        """
flight_profile.ACTIVE.one_law = { best_climb_kmh = 135.0, lift_span_mps = 2.0 }
local function set(key, value)
    M.handle_profile_command('{"op":"debug_profile","key":"one_law__' .. key .. '","value":'
        .. value .. '}', 3.0)
    acks()
end
set("best_climb_kmh", "140")
set("lift_span_mps", "1")
out(flight_profile.ACTIVE.one_law.best_climb_kmh)
set("speed_lift", "0")
set("climb_by_speed", "0")
set("best_climb_kmh", "50")
set("best_climb_kmh", "1e999")
set("lift_span_mps", "4.5")
set("speed_give_floor_kmh", "120")
out(flight_profile.ACTIVE.one_law.best_climb_kmh)
out(flight_profile.ACTIVE.one_law.lift_span_mps)
""",
        flag=True,
    )
    assert "profile set: one_law__best_climb_kmh" in lines[0]
    assert "profile set: one_law__lift_span_mps" in lines[1]
    assert lines[2] in ("140", "140.0")
    assert "one_law__speed_lift is not a settable one-law setting" in lines[3]
    assert "one_law__climb_by_speed is not a settable one-law setting" in lines[4]
    assert "one_law__best_climb_kmh must be from 60 to 150" in lines[5]
    assert "one_law__best_climb_kmh must be from 60 to 150" in lines[6]
    assert "one_law__lift_span_mps must be from 0.5 to 4" in lines[7]
    assert "one_law__speed_give_floor_kmh is not a settable one-law setting" in lines[8]
    assert lines[9] in ("140", "140.0")
    assert lines[10] in ("1", "1.0")


def test_every_one_law_key_names_a_profile_number_inside_its_bounds() -> None:
    """Each in-flight one-law key exists in the shipped profile as a number, and the shipped
    value sits inside the key's bounds (so `reset` returns to a value the aid would accept).

    Checked against the Mi-8MT's own profile, not the Mi-24P's -- it carries every pre-existing
    key too, so this still covers both aircraft -- and the keys it lacks against the Gazelle's,
    the only aircraft with them."""
    lua = _lua_executable()
    if lua is None:
        pytest.skip("no Lua interpreter on PATH")
    text = (_PETROBRAIN_DIR / "debug_api.lua").read_text(encoding="utf-8")
    block = re.search(r"local ONE_LAW_KEYS = \{(.*?)\n\}", text, re.DOTALL)
    assert block is not None
    keys = re.findall(r"(\w+) = \{ ([\d.]+), ([\d.]+) \}", block.group(1))
    # 10 of amendment 4, 5 of amendment 5 (plan 1.15 (4) D5-7 less `lift_wait_span_g`,
    # D5-6 not built; and 1.15 (7)'s `speed_accel_cap_mps2`), and 3 of amendment 6 (1.16 (4),
    # D6-5: `lead_height_m`, `lift_per_vs_scale`, `lift_ahead_s`), and 2 of amendment 7 (1.17
    # (3), D7-4: `accel_age_s`, `speed_trail_s`), and 3 of amendment 9 (1.19 (3):
    # `ground_rise_share`, `ground_rate_ahead_s`, `ground_need_lag_s`), and 4 of amendment 10 (1.20
    # (3): `perf_slow_accel_mps2`, `ground_slow_time_s`, `k_slip_pedal`, `k_slip_pedal_p`; the
    # plan's `perf_climb_rate_mps` became the sane-values ceiling `climb_sane_max_mps` by U95 and
    # is not settable, D10-6's two are parked by U94), and 2 of amendment 12a (1.22 D12-12:
    # `best_climb_kmh`, `lift_span_mps`), and 7 of amendment 14 (1.25 D14-11: `k_ped`,
    # `ped_fade_to_kmh`, `yaw_out_s`, `yaw_out_heading_deg`, `yaw_up_accel_mps2`,
    # `hover_yaw_accel_deg_s2`, `ped_stop_test`; its `k_yaw_rate_i` and `k_drift_hold` are
    # top-level values, `ONE_LAW_SHARED_KEYS`), and 2 of amendment 15 (1.26 D15-7:
    # `yaw_out_fast_s`, `ped_margin_floor`), and 5 of amendment 16 (1.27 D16-6/D16-7:
    # `break_clear_agl_m`, `break_loss_max_m`, `break_arrest_mps2`, `break_spare`,
    # `lift_short_test`). BL-B162 took out the six stage switches. BL-21 stage 3 added 15
    # move-and-hold cyclic keys (Mi-8-only) and later removed them again, the owner having
    # chosen the continuous law for the Mi-8, and added `hover_out_accel_mps2` (Mi-8-only). BL-22
    # added the torque line's two and the start's and the slowing's own, which neither Mi has (the
    # debug API refuses an absent key).
    gazelle_keys = {
        "tq_zero_pct",
        "k_tq",
        "run_out_accel_mps2",
        "slow_run_accel_mps2",
        "slow_end_accel_mps2",
        "speed_turn_jerk_mps3",
        "speed_first_climb_mps",
        "ground_speed_ahead_s",
        "sink_speed_tol_mps",
    }
    assert gazelle_keys <= {name for name, _, _ in keys}
    assert len(keys) == 44 + len(gazelle_keys)
    script = f"""
local PROFILES = dofile({str(_PETROBRAIN_DIR / "flight_profile.lua")!r}).PROFILES
local P, GAZELLE = PROFILES["Mi-8MT"].one_law, PROFILES["SA342"].one_law
for _, name in ipairs({{ {", ".join(repr(k[0]) for k in keys)} }}) do
    local of = P[name] == nil and GAZELLE or P
    io.write(name, " ", tostring(of[name]), "\\n")
end
"""
    result = subprocess.run(
        [lua, "-e", script], capture_output=True, text=True, check=False
    )
    assert result.returncode == 0, result.stderr
    shipped = dict(line.split() for line in result.stdout.splitlines())
    for name, lo, hi in keys:
        assert float(lo) <= float(shipped[name]) <= float(hi), (name, shipped[name])


def test_card_12s_keys_are_settable_inside_their_bounds(tmp_path: Path) -> None:
    """BL-B154 amendment 14 (plan 1.25 D14-11, card 12, testing aid): `ped_stop_test` to 0.12 and
    no past 0.15; the top-level `k_yaw_rate_i` and `k_drift_hold` are set where they live
    (nothing is created in the `one_law` block) and refused outside their bounds. Since Stage 8
    (plan 1.28 (2)) `min_take_ias_kmh` is no setting at all: refused as an unknown key, even
    with a stale value of that name left in the profile."""
    lines = _run(
        tmp_path,
        """
flight_profile.ACTIVE.one_law = { min_take_ias_kmh = 100.0, ped_stop_test = 0.0 }
flight_profile.ACTIVE.k_yaw_rate_i = 0.03
flight_profile.ACTIVE.k_drift_hold = 0.3
local function set(key, value)
    M.handle_profile_command('{"op":"debug_profile","key":"one_law__' .. key .. '","value":'
        .. value .. '}', 3.0)
    acks()
end
set("min_take_ias_kmh", "0")
set("ped_stop_test", "0.12")
set("ped_stop_test", "0.2")
set("k_yaw_rate_i", "0.05")
set("k_drift_hold", "1.0")
out(flight_profile.ACTIVE.one_law.min_take_ias_kmh)
out(flight_profile.ACTIVE.one_law.ped_stop_test)
out(flight_profile.ACTIVE.k_yaw_rate_i)
out(tostring(flight_profile.ACTIVE.one_law.k_yaw_rate_i))
""",
        flag=True,
    )
    assert (
        "profile refused: one_law__min_take_ias_kmh is not a settable one-law setting"
        in lines[0]
    )
    assert "profile set: one_law__ped_stop_test" in lines[1]
    assert "one_law__ped_stop_test must be from 0 to 0.15" in lines[2].replace(
        ".0 ", " "
    )
    assert "profile set: one_law__k_yaw_rate_i" in lines[3]
    assert "one_law__k_drift_hold must be from 0.1 to 0.9" in lines[4]
    assert lines[5] == "100" and lines[6] == "0.12" and lines[7] == "0.05"
    assert lines[8] == "nil"


def test_amendment_15s_keys_are_settable_inside_their_bounds(tmp_path: Path) -> None:
    """BL-B154 amendment 15 (plan 1.26 D15-7, card 12, testing aid): `ped_margin_floor` (U107)
    to 0.05 and not past it, `yaw_out_fast_s` to 0.5 and not past 1.0; the removed switch
    `slip_rest_blend` (U108, BL-B162) is not settable."""
    lines = _run(
        tmp_path,
        """
flight_profile.ACTIVE.one_law = { ped_margin_floor = 0.0, yaw_out_fast_s = 0.2 }
local function set(key, value)
    M.handle_profile_command('{"op":"debug_profile","key":"one_law__' .. key .. '","value":'
        .. value .. '}', 3.0)
    acks()
end
set("ped_margin_floor", "0.05")
set("ped_margin_floor", "0.06")
set("slip_rest_blend", "0")
set("yaw_out_fast_s", "0.5")
set("yaw_out_fast_s", "1.5")
out(flight_profile.ACTIVE.one_law.ped_margin_floor)
out(flight_profile.ACTIVE.one_law.yaw_out_fast_s)
""",
        flag=True,
    )
    assert "profile set: one_law__ped_margin_floor" in lines[0]
    assert "one_law__ped_margin_floor must be from 0 to 0.05" in lines[1].replace(
        ".0 ", " "
    )
    assert "one_law__slip_rest_blend is not a settable one-law setting" in lines[2]
    assert "profile set: one_law__yaw_out_fast_s" in lines[3]
    assert "one_law__yaw_out_fast_s must be from 0 to 1" in lines[4].replace(".0 ", " ")
    assert lines[5] == "0.05" and lines[6] == "0.5"
