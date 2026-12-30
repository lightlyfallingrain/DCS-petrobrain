"""WB-2 flight roster (`plans/wb-2-lifecycle/plan.md`): the census chunk run
in Lua against stubbed DCS objects, the wire schema, the receiver's dispatch
over a real loopback socket, and `GET /flight_roster/latest`."""

from __future__ import annotations

import json
import re
import shutil
import socket
import subprocess
import tempfile
import threading
import time
import urllib.request
from pathlib import Path

import pytest

from api.server import TelemetryAPIServer
from collector.cache import MissionStartCache, TelemetryCache
from collector.mission_start_receiver import MissionStartReceiver
from schema import FlightRosterParseError, FlightRosterState

_HOOK = (
    Path(__file__).resolve().parent.parent
    / "dcs-export"
    / "petrobrain-mission-start-hook.lua"
)
_EXEC_TOOLS = ("luajit", "lua5.1", "lua5.5", "lua")


def _census_code() -> str:
    text = _HOOK.read_text(encoding="utf-8")
    match = re.search(r"local CENSUS_CODE = \[\[\n(.*?)\]\]", text, re.DOTALL)
    assert match is not None, "CENSUS_CODE not found in the hook"
    return match.group(1)


def _run_census(stubs: str) -> str:
    exe = next((found for tool in _EXEC_TOOLS if (found := shutil.which(tool))), None)
    if exe is None:
        pytest.skip(f"no Lua interpreter on PATH (tried: {', '.join(_EXEC_TOOLS)})")
    script = (
        stubs
        + "\nlocal census = function()\n"
        + _census_code()
        + "\nend\nio.write(census())\n"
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
    return result.stdout


_UNIT_STUB = """
local function unit(name, typeName, playerName, exists, id)
    return {
        getName = function() return name end,
        getID = function() return id end,
        getTypeName = function() return typeName end,
        getPlayerName = function() return playerName end,
        isExist = function() return exists ~= false end,
    }
end
"""


def _group_stub(units: str, player: str) -> str:
    return (
        _UNIT_STUB
        + f"local units = {{ {units} }}\n"
        + "local grp = { getUnits = function() return units end, getID = function() return 7 end }\n"
        + f"local player = {player}\n"
        + "if player then player.getGroup = function() return grp end end\n"
        + "world = { getPlayer = function() return player end }\n"
    )


class TestCensusChunk:
    def test_no_player_waits(self) -> None:
        assert _run_census(_group_stub("", "nil")) == "WAIT"

    def test_flight_of_one_is_player_only(self) -> None:
        stubs = _group_stub(
            'unit("Lead", "Mi-24P", "me", true, 9007199254740991)', "units[1]"
        )
        assert _run_census(stubs) == "Lead\t9007199254740991"

    def test_wingmen_listed_with_type_and_human_flag(self) -> None:
        stubs = _group_stub(
            'unit("Lead", "Mi-24P", "me"), unit("Two", "Mi-24P", nil), '
            'unit("Three", "Mi-8MT", "friend"), unit("Dead", "Mi-24P", nil, false)',
            "units[1]",
        )
        assert _run_census(stubs) == "Lead\nTwo\tMi-24P\t0\t2\nThree\tMi-8MT\t1\t3"

    def test_parses_as_roster(self) -> None:
        stubs = _group_stub(
            'unit("Lead", "Mi-24P", "me", true, 101), '
            'unit("Two", "Mi-24P", nil, true, 309)',
            "units[1]",
        )
        state = FlightRosterState.from_dict(
            {"kind": "roster", "sequence": 1, "payload": _run_census(stubs)},
            received_wall_clock_s=0.0,
        )
        assert state.player_unit == "Lead"
        assert state.player_unit_id == 101
        assert [(m.unit_name, m.number, m.unit_id) for m in state.members] == [
            ("Two", 2, 309)
        ]


class TestSchema:
    def test_roster_with_members(self) -> None:
        state = FlightRosterState.from_dict(
            {
                "kind": "roster",
                "sequence": 3,
                "payload": "Lead\nTwo\tMi-24P\t0\t2\nThree\tMi-8MT\t1\t3",
            },
            received_wall_clock_s=5.0,
        )
        assert state.phase == "roster"
        assert state.sequence == 3
        assert state.to_dict()["members"] == [
            {"unit_name": "Two", "unit_type": "Mi-24P", "human": False, "number": 2},
            {"unit_name": "Three", "unit_type": "Mi-8MT", "human": True, "number": 3},
        ]

    def test_flight_of_one(self) -> None:
        state = FlightRosterState.from_dict(
            {"kind": "roster", "sequence": 1, "payload": "Lead"},
            received_wall_clock_s=0.0,
        )
        assert state.player_unit == "Lead"
        assert state.members == ()

    @pytest.mark.parametrize("value", ["", "-1", "3.5", "²", "9007199254740992"])
    def test_invalid_optional_id_preserves_roster(self, value: str) -> None:
        state = FlightRosterState.from_dict(
            {
                "kind": "roster",
                "sequence": 3,
                "payload": f"Lead\t{value}\nTwo\tMi-24P\t0\t2\t{value}",
            },
            received_wall_clock_s=0.0,
        )
        assert state.player_unit_id is None
        assert state.members[0].number == 2
        assert state.members[0].unit_id is None

    def test_stop(self) -> None:
        state = FlightRosterState.from_dict(
            {"kind": "stop", "sequence": 2}, received_wall_clock_s=0.0
        )
        assert state.phase == "stop"
        assert state.player_unit is None
        assert state.members == ()

    @pytest.mark.parametrize(
        "message",
        [
            {"kind": "roster", "sequence": "1", "payload": "Lead"},
            {"kind": "roster", "sequence": True, "payload": "Lead"},
            {"kind": "other", "sequence": 1},
            {"kind": "roster", "sequence": 1},
            {"kind": "roster", "sequence": 1, "payload": ""},
            {"kind": "roster", "sequence": 1, "payload": "Lead\nTwo\tMi-24P"},
            {"kind": "roster", "sequence": 1, "payload": "Lead\nTwo\tMi-24P\t0"},
            {"kind": "roster", "sequence": 1, "payload": "Lead\nTwo\tMi-24P\tyes\t2"},
            {"kind": "roster", "sequence": 1, "payload": "Lead\n\tMi-24P\t0\t2"},
            {"kind": "roster", "sequence": 1, "payload": "Lead\nTwo\tMi-24P\t0\t0"},
            {"kind": "roster", "sequence": 1, "payload": "Lead\nTwo\tMi-24P\t0\t17"},
            {
                "kind": "roster",
                "sequence": 1,
                "payload": "Lead\nTwo\tMi-24P\t0\t\u00b2",
            },
        ],
    )
    def test_malformed_is_rejected(self, message: dict[str, object]) -> None:
        with pytest.raises(FlightRosterParseError):
            FlightRosterState.from_dict(message, received_wall_clock_s=0.0)


def _send_all(port: int, payloads: list[object]) -> None:
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        for payload in payloads:
            sock.sendto(json.dumps(payload).encode("utf-8"), ("127.0.0.1", port))
    finally:
        sock.close()


def _receive(payloads: list[object]) -> MissionStartCache:
    cache = MissionStartCache()
    receiver = MissionStartReceiver(cache, host="127.0.0.1", port=0)
    receiver.open()
    _send_all(receiver.port, payloads)
    thread = threading.Thread(target=receiver.serve_forever, daemon=True)
    thread.start()
    time.sleep(0.2)
    receiver.close()
    thread.join(timeout=5)
    return cache


class TestReceiver:
    def test_start_roster_and_stop_go_to_their_slots(self) -> None:
        cache = _receive(
            [
                {"sequence": 4, "theatre": "Syria"},
                {
                    "kind": "roster",
                    "sequence": 4,
                    "payload": "Lead\t101\nTwo\tMi-24P\t0\t2\t309",
                },
            ]
        )
        event = cache.latest()
        roster = cache.latest_roster()
        assert event is not None and event.sequence == 4
        assert roster is not None and roster.phase == "roster"
        assert roster.player_unit_id == 101
        assert [(m.unit_name, m.number, m.unit_id) for m in roster.members] == [
            ("Two", 2, 309)
        ]

    def test_stop_replaces_roster(self) -> None:
        cache = _receive(
            [
                {"kind": "roster", "sequence": 4, "payload": "Lead\nTwo\tMi-24P\t0\t2"},
                {"kind": "stop", "sequence": 4},
            ]
        )
        roster = cache.latest_roster()
        assert roster is not None and roster.phase == "stop"
        assert cache.latest() is None

    def test_malformed_roster_is_dropped(self) -> None:
        cache = _receive([{"kind": "roster", "sequence": 4, "payload": ""}])
        assert cache.latest_roster() is None


def test_endpoint_serves_latest_roster() -> None:
    mission_start_cache = MissionStartCache()
    server = TelemetryAPIServer(
        TelemetryCache(),
        host="127.0.0.1",
        port=0,
        mission_start_cache=mission_start_cache,
    )
    server.open()
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    url = f"http://127.0.0.1:{server.port}/flight_roster/latest"
    try:
        with urllib.request.urlopen(url) as response:
            assert json.loads(response.read()) is None
        mission_start_cache.push_roster(
            FlightRosterState.from_dict(
                {
                    "kind": "roster",
                    "sequence": 2,
                    "payload": "Lead\t101\nTwo\tMi-24P\t0\t2\t309",
                    "category": "helicopter",
                },
                received_wall_clock_s=7.0,
            )
        )
        with urllib.request.urlopen(url) as response:
            body = json.loads(response.read())
    finally:
        server.close()
    assert body == {
        "sequence": 2,
        "phase": "roster",
        "received_wall_clock_s": 7.0,
        "player_unit": "Lead",
        "player_unit_id": 101,
        "category": "helicopter",
        "members": [
            {
                "unit_name": "Two",
                "unit_type": "Mi-24P",
                "human": False,
                "number": 2,
                "unit_id": 309,
            }
        ],
    }
