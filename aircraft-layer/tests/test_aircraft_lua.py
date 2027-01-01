"""BL-18: `Petrobrain/aircraft.lua` resolves the player aircraft's type and
profile once per mission, and the ownship line carries the raw type.
Run against a real Lua interpreter (the whole module file is `dofile`d
with DCS functions stubbed); skips without one."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import tempfile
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
    raise AssertionError(f"unbalanced function body while extracting {name}")


#: DCS paths are Windows paths under `lfs.writedir()`; the stubs map
#: `...Scripts\\Petrobrain\\<rest>` onto this checkout's `Petrobrain/`.
_PREAMBLE = r"""
PETRO_DIR = %(petro_dir)q
local real_open, real_dofile = io.open, dofile
local function fix(p)
    local rest = string.match(p, "Scripts\\Petrobrain\\(.*)$")
    if rest == nil then return p end
    return PETRO_DIR .. "/" .. string.gsub(rest, "\\", "/")
end
io.open = function(p, m) return real_open(fix(p), m) end
dofile = function(p) return real_dofile(fix(p)) end
lfs = { writedir = function() return "C:\\Users\\x\\Saved Games\\DCS\\" end }
LOG = {}
function debug_log(msg) LOG[#LOG + 1] = msg end
function debug_dump() end
function safe_call(f, ...)
    local ok, a, b, c = pcall(f, ...)
    if ok then return a, b, c end
    return nil
end
SELF = nil
function LoGetSelfData() return SELF end
"""


def _run(driver: str) -> list[str]:
    exe = _lua_executable()
    if exe is None:
        pytest.skip(f"no Lua interpreter on PATH (tried: {', '.join(_EXEC_TOOLS)})")
    preamble = _PREAMBLE.replace("%(petro_dir)q", json.dumps(str(_PETROBRAIN_DIR)))
    script = preamble + "\n" + driver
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
    return [line for line in result.stdout.splitlines() if line != ""]


_LOAD_AIRCRAFT = (
    'local aircraft = dofile("C:\\\\x\\\\Scripts\\\\Petrobrain\\\\aircraft.lua")\n'
)


def _state() -> str:
    return (
        "print(tostring(aircraft.is_resolved()), tostring(aircraft.type_name()),"
        " tostring(aircraft.profile() ~= nil), tostring(aircraft.has('9k113')),"
        " tostring(aircraft.has('ai_pilot_wheel')), tostring(aircraft.has('flight_mode1')))\n"
    )


class TestResolve:
    def test_unresolved_before_any_self_data(self) -> None:
        out = _run(_LOAD_AIRCRAFT + "aircraft.resolve()\n" + _state())
        assert out == ["false\tnil\tfalse\tfalse\tfalse\tfalse"]

    def test_mi_24p_loads_its_profile_and_equipment(self) -> None:
        out = _run(
            _LOAD_AIRCRAFT
            + 'SELF = { Name = "Mi-24P" }\naircraft.resolve()\n'
            + _state()
        )
        assert out == ["true\tMi-24P\ttrue\ttrue\ttrue\ttrue"]

    def test_unknown_type_resolves_without_profile_or_equipment(self) -> None:
        out = _run(
            _LOAD_AIRCRAFT
            + 'SELF = { Name = "UH-1H" }\naircraft.resolve()\n'
            + _state()
        )
        assert out == ["true\tUH-1H\tfalse\tfalse\tfalse\tfalse"]

    def test_type_name_with_path_characters_gets_no_profile(self) -> None:
        out = _run(
            _LOAD_AIRCRAFT
            + 'SELF = { Name = "..\\\\mi-24p" }\naircraft.resolve()\n'
            + _state()
        )
        assert out == ["true\t..\\mi-24p\tfalse\tfalse\tfalse\tfalse"]

    def test_gazelle_variants_share_one_profile_and_keep_their_type(
        self, tmp_path: Path
    ) -> None:
        (tmp_path / "profiles").mkdir()
        (tmp_path / "profiles" / "sa342.lua").write_text(
            'return { type = "SA342", equipment = { "flight_mode1" } }', "utf-8"
        )
        driver = _LOAD_AIRCRAFT + f"PETRO_DIR = {json.dumps(str(tmp_path))}\n"
        names = ("SA342M", "SA342L", "SA342Minigun", "SA342Mistral")
        for name in names:
            driver += (
                f'aircraft.on_start()\nSELF = {{ Name = "{name}" }}\naircraft.resolve()\n'
                "print(aircraft.type_name(), (aircraft.profile() or {}).type,"
                " aircraft.has('flight_mode1'))\n"
            )
        out = _run(driver)
        assert out == [f"{name}\tSA342\ttrue" for name in names[:3]] + [
            "SA342Mistral\tnil\tfalse"
        ]

    def test_type_is_held_for_the_mission(self) -> None:
        out = _run(
            _LOAD_AIRCRAFT
            + 'SELF = { Name = "Mi-24P" }\naircraft.resolve()\n'
            + 'SELF = { Name = "UH-1H" }\naircraft.resolve()\n'
            + _state()
        )
        assert out == ["true\tMi-24P\ttrue\ttrue\ttrue\ttrue"]

    def test_mission_start_resolves_afresh(self) -> None:
        out = _run(
            _LOAD_AIRCRAFT
            + 'SELF = { Name = "Mi-24P" }\naircraft.resolve()\n'
            + "aircraft.on_stop()\n"
            + _state()
            + 'aircraft.on_start()\nSELF = { Name = "UH-1H" }\naircraft.resolve()\n'
            + _state()
        )
        assert out == [
            "false\tnil\tfalse\tfalse\tfalse\tfalse",
            "true\tUH-1H\tfalse\tfalse\tfalse\tfalse",
        ]

    def test_self_data_without_a_name_waits(self) -> None:
        out = _run(
            _LOAD_AIRCRAFT + "SELF = { Heading = 1 }\naircraft.resolve()\n" + _state()
        )
        assert out == ["false\tnil\tfalse\tfalse\tfalse\tfalse"]


class TestOwnshipLineType:
    def _send(self, name_literal: str) -> dict[str, object]:
        core = _PETROBRAIN_DIR / "core.lua"
        functions = "\n".join(
            _extract_lua_function(core, name)
            for name in ("json_escape_string", "encode_json_line")
        )
        driver = (
            functions
            + "\n_G.encode_json_line = encode_json_line\n"
            + "SENT = {}\n"
            + "client = { send = function(self, l) SENT[#SENT + 1] = l; return true end }\n"
            + "function LoGetADIPitchBankYaw() return 0.1, 0.2, 0.3 end\n"
            + "function LoGetAltitudeAboveSeaLevel() return 500 end\n"
            + "function LoGetAltitudeAboveGroundLevel() return 400 end\n"
            + "function LoGetRadarAltimeter() return 399, true end\n"
            + "function LoGetIndicatedAirSpeed() return 50 end\n"
            + "function LoGetTrueAirSpeed() return 52 end\n"
            + "SELF = { Position = { x = 1, y = 2, z = 3 }, Heading = 1.5, Name = "
            + name_literal
            + " }\n"
            + 'local telemetry = dofile("C:\\\\x\\\\Scripts\\\\Petrobrain\\\\telemetry.lua")\n'
            + "telemetry.send_ownship(12.5)\n"
            + "io.write(SENT[1])\n"
        )
        out = _run(driver)
        assert len(out) == 1
        decoded = json.loads(out[0])
        assert isinstance(decoded, dict)
        return decoded

    def test_type_is_sent_as_a_json_string(self) -> None:
        assert self._send('"Mi-24P"')["type"] == "Mi-24P"

    def test_missing_name_is_null(self) -> None:
        assert self._send("nil")["type"] is None


class TestConfigureFanOut:
    """`aircraft.lua` binds every shared module's aircraft values on resolve,
    and unbinds them on reset."""

    _MODULES = (
        "CALLS = {}\n"
        "for _, name in ipairs({'flight_profile', 'flight_control',"
        " 'ai_pilot_wheel', 'ptt_ics'}) do\n"
        "    _G[name] = { configure = function(p)\n"
        "        CALLS[#CALLS + 1] = name .. '=' .. (p and p.type or 'nil')\n"
        "    end }\n"
        "end\n"
    )

    def test_resolve_and_reset_configure_every_module(self) -> None:
        out = _run(
            self._MODULES
            + _LOAD_AIRCRAFT
            + 'SELF = { Name = "Mi-24P" }\naircraft.resolve()\n'
            + "aircraft.on_stop()\n"
            + 'aircraft.on_start()\nSELF = { Name = "UH-1H" }\naircraft.resolve()\n'
            + "print(table.concat(CALLS, ' '))\n"
        )
        mi24 = "flight_profile=Mi-24P flight_control=Mi-24P ai_pilot_wheel=Mi-24P ptt_ics=Mi-24P"
        none = "flight_profile=nil flight_control=nil ai_pilot_wheel=nil ptt_ics=nil"
        assert out == [f"{mi24} {none} {none} {none}"]


class TestUnmappedAircraft:
    def test_take_is_refused_without_a_mode1_mapping(self) -> None:
        import test_flight_control_lua as fc

        out = fc._run(
            "flight_control.configure(nil)\n"
            "local r = flight_control.request_take(1, 0.0)\n"
            "flight_control.run_flight_control(0.04)\n"
            "local info = flight_control.mode_info()\n"
            "print(r.refused, info.mode, info.refuse_cause)\n"
        )
        assert out[-1] == "precondition\toff\tno_aircraft"

    def test_take_is_refused_without_a_flight_profile_for_the_type(self) -> None:
        import test_flight_control_lua as fc

        out = fc._run(
            "flight_profile.ACTIVE = nil\n"
            "local r = flight_control.request_take(1, 0.0)\n"
            "print(r.refused, flight_control.mode_info().refuse_cause)\n"
        )
        assert out[-1] == "precondition\tno_aircraft"

    def test_ptt_and_intercom_send_nothing_without_a_mapping(self) -> None:
        out = _run(
            "SENT = {}\nSELF = { Name = 'Mi-24P' }\n"
            "client = { send = function(self, l) SENT[#SENT + 1] = l; return true end }\n"
            "WRITES = 0\n"
            "function GetDevice(id) return {\n"
            "    get_argument_value = function() return 1.0 end,\n"
            "    performClickableAction = function() WRITES = WRITES + 1 end,\n"
            "} end\n"
            'local ptt = dofile("C:\\\\x\\\\Scripts\\\\Petrobrain\\\\ptt_ics.lua")\n'
            "ptt.configure(nil)\n"
            "ptt.push_ptt_state(1.0)\nptt.push_spu8_state(1.0)\n"
            "ptt.on_mission_start_tick(0.0)\nptt.on_mission_start_tick(10.0)\n"
            "print(#SENT, WRITES)\n"
            'ptt.configure(dofile("C:\\\\x\\\\Scripts\\\\Petrobrain\\\\profiles\\\\mi-24p.lua"))\n'
            "ptt.push_ptt_state(1.0)\nptt.push_spu8_state(1.0)\n"
            "ptt.on_mission_start_tick(20.0)\nptt.on_mission_start_tick(30.0)\n"
            "print(#SENT, WRITES)\n"
        )
        assert out == ["0\t0", "2\t1"]


def test_every_profile_maps_what_its_equipment_needs() -> None:
    """A profile declaring `flight_mode1` has a flight profile and a full
    axis mapping; `ai_pilot_wheel` has seat geometry. Otherwise the gate
    would switch on a component that then refuses or reads nothing."""
    checks = []
    for profile in sorted((_PETROBRAIN_DIR / "profiles").glob("*.lua")):
        checks.append(
            f'local p = dofile("C:\\\\x\\\\Scripts\\\\Petrobrain\\\\profiles\\\\{profile.name}")\n'
            "local has = {}\nfor _, f in ipairs(p.equipment) do has[f] = true end\n"
            "local ok = true\n"
            "if has.flight_mode1 then\n"
            "    local fp = dofile('C:\\\\x\\\\Scripts\\\\Petrobrain\\\\flight_profile.lua')\n"
            "    local ax = p.mode1_axes or {}\n"
            "    ok = ok and fp.PROFILES[p.type] ~= nil\n"
            "        and type(fp.PROFILES[p.type].one_law) == 'table' and ax.seat_args ~= nil\n"
            "        and ax.slip_ball_args ~= nil and ax.cmd ~= nil and ax.sign ~= nil\n"
            "        and ax.law_dir ~= nil and ax.axes_enabled ~= nil\n"
            "        and ax.rotor_rpm_arg ~= nil and ax.engine_rpm_args ~= nil\n"
            "        and (ax.rpm_arg_scale_max_pct ~= nil\n"
            "            or (ax.rotor_rpm_table ~= nil and ax.engine_rpm_table ~= nil))\n"
            "end\n"
            "if has.ai_pilot_wheel then ok = ok and p.seats ~= nil end\n"
            f"print('{profile.name}', tostring(ok))\n"
        )
    out = _run("".join(checks))
    assert out and all(line.endswith("\ttrue") for line in out), out


_EXPORT_LUA = _PETROBRAIN_DIR.parent / "Export.lua"


def _export_calls(equipment: tuple[str, ...]) -> set[str]:
    """Runs the real `Export.lua` loader with every module faked (each call
    recorded as `module.method`) and returns what one frame calls."""
    flags = ", ".join(f'["{flag}"] = true' for flag in equipment)
    driver = (
        "CALLS = {}\n"
        "local function fake(name)\n"
        "    return setmetatable({}, { __index = function(t, k)\n"
        "        local f = function(...)\n"
        "            CALLS[name .. '.' .. k] = true\n"
        "            if k == 'send_ownship' then return true end\n"
        "            if k == 'on_start' or k == 'tick_due' then return true end\n"
        "            if k == 'ensure_connected' then return true, false end\n"
        "        end\n"
        "        rawset(t, k, f)\n"
        "        return f\n"
        "    end })\n"
        "end\n"
        f"local EQUIP = {{ {flags} }}\n"
        "dofile = function(p)\n"
        "    local name = string.match(p, '([%w_]+)%.lua$')\n"
        "    local m = fake(name)\n"
        "    if name == 'core' then m.EXPORT_INTERVAL_S = 0.2 end\n"
        "    if name == 'aircraft' then m.has = function(f) return EQUIP[f] == true end end\n"
        "    return m\n"
        "end\n"
        "function LoGetModelTime() return 1.0 end\n"
        f"real_dofile({json.dumps(str(_EXPORT_LUA))})\n"
        "LuaExportStart()\nLuaExportBeforeNextFrame()\nLuaExportAfterNextFrame()\n"
        "for k in pairs(CALLS) do print(k) end\n"
    )
    return set(_run("local real_dofile = dofile\n" + driver))


_GATED = {
    "9k113": {
        "sight.push_slew_trace",
        "sight.sight_servo_tick",
        "sight.push_sight_servo_state",
        "petrovich.release_pending_search",
        "petrovich.push_wheel_state",
    },
    "ai_pilot_wheel": {
        "ai_pilot_wheel.run_ai_pilot_wheel",
        "ai_pilot_wheel.update_ai_pilot_wheel_overlay",
        "ai_pilot_wheel.push_ai_pilot_wheel_state",
    },
    "flight_mode1": {
        "flight_control.run_flight_control",
        "flight_control.push_flight_control_state",
    },
}
_SHARED = {
    "aircraft.resolve",
    "telemetry.send_ownship",
    "ptt_ics.push_ptt_state",
    "ptt_ics.push_spu8_state",
    "ptt_ics.force_resend",
    "ptt_ics.on_mission_start_tick",
    "effectors.push_watched_args_state",
    "commands.poll_command_socket",
}


class TestExportGating:
    def test_mi_24p_runs_everything(self) -> None:
        calls = _export_calls(("9k113", "ai_pilot_wheel", "flight_mode1"))
        for members in _GATED.values():
            assert members <= calls
        assert _SHARED <= calls
        assert {"flight_desired.tick", "petrovich.push_indication"} <= calls

    def test_unknown_aircraft_runs_only_shared_components(self) -> None:
        calls = _export_calls(())
        assert _SHARED <= calls
        for members in _GATED.values():
            assert not (members & calls)
        assert "flight_desired.tick" not in calls
        assert "petrovich.push_indication" not in calls
        assert "petrovich.get_helperai_indication" not in calls

    @pytest.mark.parametrize("flag", sorted(_GATED))
    def test_each_flag_gates_its_own_components(self, flag: str) -> None:
        calls = _export_calls((flag,))
        assert _GATED[flag] <= calls
        for other, members in _GATED.items():
            if other != flag:
                assert not (members & calls)


def test_mi24_radio_exports_shared_device_frequencies_on_change() -> None:
    out = _run(
        r"""
package.preload["socket.core"] = function() return {} end
local core = real_dofile(PETRO_DIR .. "/core.lua")
local profile = real_dofile(PETRO_DIR .. "/profiles/mi-24p.lua")
local radio = real_dofile(PETRO_DIR .. "/radio.lua")
local hz = 125000000
local operator_ics = 0
function GetDevice(id)
    return {
        get_frequency = function()
            if id == 49 then return hz end
            error("other radio unavailable")
        end,
        get_argument_value = function(self, arg)
            if arg == 455 then return 0 end
            if arg == 659 then return 0.4 end
            if arg == 456 then return 0 end
            if arg == 660 then return operator_ics end
            return 1
        end,
    }
end
client = { send = function(self, line) io.write(line); return #line end }
radio.configure(profile)
radio.push_state("operator")
radio.push_state("operator")
hz = 126000000
radio.push_state("operator")
operator_ics = 1
radio.push_state("operator")
radio.force_resend()
radio.push_state("pilot")
"""
    )
    first, retuned, ics, switched = map(json.loads, out)
    assert first["radio_aircraft"] == "Mi-24P"
    assert first["seat"] == "operator"
    assert first["pilot_source"] == 0
    assert first["operator_source"] == 0.4
    assert first["pilot_ics"] == first["operator_ics"] == 0
    assert ics["operator_ics"] == 1
    assert first["r863_hz"] == 125_000_000
    assert first["r828_hz"] is None
    assert retuned["r863_hz"] == switched["r863_hz"] == 126_000_000
    assert switched["seat"] == "pilot"
