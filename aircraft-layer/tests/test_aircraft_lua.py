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
