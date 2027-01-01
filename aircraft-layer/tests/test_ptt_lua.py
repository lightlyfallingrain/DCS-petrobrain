"""Run the deployed trigger reader and aircraft profiles in a Lua harness."""

from __future__ import annotations

import json
import shutil
import subprocess
import tempfile
from pathlib import Path

import pytest

_PETROBRAIN_DIR = Path(__file__).resolve().parent.parent / "dcs-export" / "Petrobrain"
_CORE_LUA = _PETROBRAIN_DIR / "core.lua"
_PTT_ICS_LUA = _PETROBRAIN_DIR / "ptt_ics.lua"

_EXEC_TOOLS: tuple[str, ...] = ("luajit", "lua5.5", "lua5.1", "lua")

_FRAME_SEP = "\x02"
_NONE_SENTINEL = "\x01NONE\x01"


def _lua_executable() -> str | None:
    for tool in _EXEC_TOOLS:
        found = shutil.which(tool)
        if found is not None:
            return found
    return None


def _run_ptt_frames(frames: list[str], aircraft: str = "Mi-24P") -> list[str | None]:
    exe = _lua_executable()
    if exe is None:
        pytest.skip(f"no Lua interpreter on PATH (tried: {', '.join(_EXEC_TOOLS)})")

    profile = _PETROBRAIN_DIR / "profiles" / f"{aircraft.lower()}.lua"
    pilot_arg, operator_arg = (182, 225) if aircraft == "Mi-8MT" else (738, 856)
    gazelle = aircraft.startswith("SA342")
    config = "nil" if gazelle else f"dofile({json.dumps(str(profile))})"
    preamble = f"""lfs = {{ writedir = function() return "C:/example/Saved Games/DCS.openbeta/" end }}
package.preload["socket.core"] = function() return {{}} end
dofile({json.dumps(str(_CORE_LUA))})
local ptt = dofile({json.dumps(str(_PTT_ICS_LUA))})
ptt.configure({config})
local self_data = {{ Name = {json.dumps(aircraft)} }}
function LoGetSelfData() return self_data end
local seat = 0
local wall = 0
function LoGetPlayerSeat() return seat end
local function wall_time() return wall end

local sent_lines = {{}}
local function connect()
    client = {{
        send = function(self, line)
            table.insert(sent_lines, line)
            return true
        end,
    }}
end
connect()

PTT_VALUE = 0.0
PTT_OP_VALUE = 0.0

local DEVICE = {{
    get_argument_value = function(self, arg)
        if arg == {pilot_arg} then
            return PTT_VALUE
        elseif arg == {operator_arg} then
            return PTT_OP_VALUE
        end
        error("unexpected arg " .. tostring(arg))
    end,
}}

function GetDevice(id)
    return DEVICE
end
"""
    lines = [preamble]
    lines.append("local out = {}")
    for frame in frames:
        lines.append(
            f"local before = #sent_lines\n{frame}\n"
            f"ptt.push_ptt_state(1.5, {json.dumps(aircraft)}, wall_time)"
        )
        lines.append(
            "if #sent_lines > before then\n"
            "    table.insert(out, (sent_lines[#sent_lines]:gsub('\\n$', '')))\n"
            "else\n"
            f"    table.insert(out, '{_NONE_SENTINEL}')\n"
            "end"
        )
    lines.append(f"print(table.concat(out, '{_FRAME_SEP}'))")
    script = "\n".join(lines)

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
    output = result.stdout.rstrip("\n")
    return [
        None if part == _NONE_SENTINEL else part for part in output.split(_FRAME_SEP)
    ]


class TestPushPttStateDebounce:
    def test_first_frame_always_sends(self) -> None:
        (line,) = _run_ptt_frames(["PTT_VALUE = 0.0\nPTT_OP_VALUE = 0.0"])
        assert line == '{"t":1.500,"ptt":0.000,"ptt_op":0.000}'

    def test_neither_moved_sends_nothing(self) -> None:
        frame = "PTT_VALUE = 0.0\nPTT_OP_VALUE = 0.0"
        first, second = _run_ptt_frames([frame, frame])
        assert first is not None
        assert second is None

    def test_pilot_only_moved_still_sends(self) -> None:
        first = "PTT_VALUE = 0.0\nPTT_OP_VALUE = 0.0"
        second = "PTT_VALUE = 0.5\nPTT_OP_VALUE = 0.0"
        _, line = _run_ptt_frames([first, second])
        assert line == '{"t":1.500,"ptt":0.500,"ptt_op":0.000}'

    def test_operator_only_moved_still_sends(self) -> None:
        """The pilot's trigger never moved this frame; the operator's
        alone must still trigger a send -- Stage P-ICS's "treat them
        equally"."""
        first = "PTT_VALUE = 0.0\nPTT_OP_VALUE = 0.0"
        second = "PTT_VALUE = 0.0\nPTT_OP_VALUE = 0.5"
        _, line = _run_ptt_frames([first, second])
        assert line == '{"t":1.500,"ptt":0.000,"ptt_op":0.500}'

    def test_both_moving_on_the_same_frame_sends_once(self) -> None:
        first = "PTT_VALUE = 0.0\nPTT_OP_VALUE = 0.0"
        second = "PTT_VALUE = 1.0\nPTT_OP_VALUE = 0.5"
        _, line = _run_ptt_frames([first, second])
        assert line == '{"t":1.500,"ptt":1.000,"ptt_op":0.500}'

    def test_a_wobble_within_epsilon_does_not_resend(self) -> None:
        first = "PTT_VALUE = 0.500\nPTT_OP_VALUE = 0.000"
        second = "PTT_VALUE = 0.505\nPTT_OP_VALUE = 0.000"
        _, line = _run_ptt_frames([first, second])
        assert line is None


@pytest.mark.parametrize("seat", ["PTT_VALUE", "PTT_OP_VALUE"])
def test_mi8_triggers_publish_both_channels_and_release(seat: str) -> None:
    frames = ["", *(f"{seat} = {value}" for value in (0.5, 1, 0))]
    lines = _run_ptt_frames(frames, aircraft="Mi-8MT")
    for line, value in zip(lines, (0, 0.5, 1, 0), strict=True):
        assert line is not None
        assert json.loads(line) == {
            "t": 1.5,
            "ptt": value if seat == "PTT_VALUE" else 0,
            "ptt_op": value if seat == "PTT_OP_VALUE" else 0,
            "ptt_aircraft": "Mi-8MT",
        }


def test_mi8_revokes_unavailable_cockpit_and_resends_on_reconnect() -> None:
    held, repeat, revoke, absent, restored, wrong, reconnect = _run_ptt_frames(
        [
            "PTT_VALUE = 0.5",
            "",
            "PTT_OP_VALUE = nil",
            "",
            "PTT_OP_VALUE = 0",
            'self_data.Name = "UH-1H"',
            'self_data.Name = "Mi-8MT"; connect(); ptt.force_resend()',
        ],
        aircraft="Mi-8MT",
    )
    assert held == restored == reconnect
    assert held is not None
    assert repeat is None and absent is None
    assert revoke == wrong == '{"ptt":null,"ptt_aircraft":"Mi-8MT"}'


def test_mi8_resends_stationary_snapshot_on_reconnect() -> None:
    first, duplicate, fresh = _run_ptt_frames(
        ["", "", "connect(); ptt.force_resend()"], aircraft="Mi-8MT"
    )
    assert first == fresh
    assert first is not None and duplicate is None


@pytest.mark.parametrize("aircraft", ["SA342M", "SA342L", "SA342Minigun"])
def test_gazelle_uses_native_seat_and_wall_heartbeat(aircraft: str) -> None:
    raw = _run_ptt_frames(
        [
            "",
            "wall = 0.1",
            "wall = 0.3",
            "seat = 1",
            "seat = 2",
            "",
            "seat = 0",
            "client = nil",
            "connect(); ptt.force_resend()",
            "self_data = nil",
        ],
        aircraft=aircraft,
    )
    observations = [json.loads(line) if line is not None else None for line in raw]
    expected = {
        "gazelle_seat": 0,
        "gazelle_aircraft": aircraft,
        "saved_profile": "DCS.openbeta",
        "t": 1.5,
    }
    assert observations == [
        expected,
        None,
        expected,
        {**expected, "gazelle_seat": 1},
        {"gazelle_seat": None},
        None,
        expected,
        None,
        expected,
        {"gazelle_seat": None},
    ]
