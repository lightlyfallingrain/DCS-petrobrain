"""Road snapping and airbases relay (WM-M15, `plans/wm-m15/plan.md`):
answer parsing, receiver dispatch, the API routes, `beacons.lua` served
read-only, and the LOS Hook's `roads` and `airbases` ops (template text,
plus a stubbed Lua run)."""

from __future__ import annotations

import json
import re
import shutil
import socket
import subprocess
import threading
import time
import urllib.error
import urllib.request
from collections.abc import Iterator
from pathlib import Path

import pytest

from api.server import TelemetryAPIServer
from collector.cache import LineOfSightCache, TelemetryCache
from collector.command_sender import LookDirectionSender
from collector.dcs_files import read_terrain_file
from collector.line_of_sight_receiver import LineOfSightReceiver
from schema.roads_airbases import (
    AIRBASE_NAME_MAX,
    AIRBASES_COORD_ABS_MAX,
    AIRBASES_SEQ_MAX,
    MAX_AIRBASES,
    MAX_RUNWAYS,
    ROADS_COORD_ABS_MAX,
    RUNWAY_NAME_MAX,
    AirbasesAnswer,
    AirbasesParseError,
    AirbasesRequestError,
    AirbasesStatus,
    RoadsAnswer,
    RoadsParseError,
    validate_airbases_request,
)

_HOOK = (
    Path(__file__).resolve().parent.parent
    / "dcs-export"
    / "petrobrain-line-of-sight-hook.lua"
)


def _roads(raw: str) -> RoadsAnswer:
    return RoadsAnswer.from_wire(raw, bridge_call_ms=1.0, received_wall_clock_s=2.0)


def _airbases(raw: str) -> AirbasesAnswer:
    return AirbasesAnswer.from_wire(raw, bridge_call_ms=1.0, received_wall_clock_s=2.0)


# --- roads answer ---------------------------------------------------------------


def test_roads_answer_keeps_point_order_and_failures() -> None:
    answer = _roads("4|Syria|49619,2315;-;-170000,-5")
    assert answer.seq == 4 and answer.theatre == "Syria"
    assert answer.points == ((49619, 2315), None, (-170000, -5))
    assert _roads("4||").points == () and _roads("4||").theatre is None


@pytest.mark.parametrize(
    "raw",
    [
        "4|Syria",
        "x|Syria|1,2",
        "4|Sy ria|1,2",
        "4|Syria|1,2,3",
        "4|Syria|1.5,2",
        "4|Syria|",
        "4|Syria|1,2;",
        f"4|Syria|{ROADS_COORD_ABS_MAX + 1},0",
        "4|Syria|" + ";".join(["-"] * 257),
    ],
)
def test_malformed_roads_answer_refused(raw: str) -> None:
    if raw == "4|Syria|":
        assert _roads(raw).points == ()
        return
    with pytest.raises(RoadsParseError):
        _roads(raw)


# --- airbases ---------------------------------------------------------------------

_P1_LIKE = (
    "7|Syria|0|Bassel Al-Assad,0,40000,5000;HS12,0,-100,200;Tha'lah,0,-9,9"
    "|1,17R,1.5037,2661,60,40100,5100;1,35L,-1.6379,2661,60,39900,4900"
)


def test_airbases_answer_lists_bases_and_runways() -> None:
    answer = _airbases(_P1_LIKE)
    assert answer.status is AirbasesStatus.COMPLETE
    assert [a.name for a in answer.airbases] == ["Bassel Al-Assad", "HS12", "Tha'lah"]
    assert answer.airbases[0].x == 40000 and answer.airbases[0].category == 0
    assert len(answer.runways) == 2
    runway = answer.runways[0]
    assert runway.airbase == 0 and runway.name == "17R"
    assert runway.course_rad == pytest.approx(1.5037)
    assert (runway.length_m, runway.width_m, runway.x, runway.z) == (
        2661,
        60,
        40100,
        5100,
    )
    capped = _airbases("7|Syria|1|A,-1,0,0|")
    assert capped.status is AirbasesStatus.CAPPED and capped.airbases[0].category == -1
    failed = _airbases("7|Syria|E||")
    assert failed.status is AirbasesStatus.FAILED and failed.airbases == ()


@pytest.mark.parametrize(
    "raw",
    [
        "7|Syria|0|A,0,0,0",
        "7|Syria|2|A,0,0,0|",
        "7|Syria|E|A,0,0,0|",
        "7|Syria|0|A,0,0|",
        "7|Syria|0|A,10,0,0|",
        '7|Syria|0|A"B,0,0,0|',
        "7|Syria|0|" + "A" * (AIRBASE_NAME_MAX + 1) + ",0,0,0|",
        f"7|Syria|0|A,0,{AIRBASES_COORD_ABS_MAX + 1},0|",
        "7|Syria|0|A,0,0,0|2,R,0,1,1,0,0",
        "7|Syria|0|A,0,0,0|0,R,0,1,1,0,0",
        "7|Syria|0|A,0,0,0|1,R,8,1,1,0,0",
        "7|Syria|0|A,0,0,0|1,R,nan,1,1,0,0",
        "7|Syria|0|A,0,0,0|1,R,0,10001,1,0,0",
        "7|Syria|0|A,0,0,0|1," + "R" * (RUNWAY_NAME_MAX + 1) + ",0,1,1,0,0",
        "7|Syria|0|" + ";".join(["A,0,0,0"] * (MAX_AIRBASES + 1)) + "|",
    ],
)
def test_malformed_airbases_answer_refused(raw: str) -> None:
    with pytest.raises(AirbasesParseError):
        _airbases(raw)


def test_airbases_request_validation() -> None:
    assert validate_airbases_request({"seq": 3}) == 3
    for bad in (
        {},
        {"seq": -1},
        {"seq": True},
        {"seq": 1.5},
        [],
        {"seq": AIRBASES_SEQ_MAX + 1},
    ):
        with pytest.raises(AirbasesRequestError):
            validate_airbases_request(bad)


# --- receiver -----------------------------------------------------------------------


def _send_udp(port: int, payload: object) -> None:
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.sendto(json.dumps(payload).encode("utf-8"), ("127.0.0.1", port))
    finally:
        sock.close()


def test_receiver_routes_roads_and_airbases_apart() -> None:
    cache = LineOfSightCache()
    receiver = LineOfSightReceiver(cache, host="127.0.0.1", port=0)
    receiver.open()
    thread = threading.Thread(target=receiver.serve_forever, daemon=True)
    thread.start()
    _send_udp(receiver.port, {"roads": "4|Syria|5,6;-", "bridge_call_ms": 1.0})
    _send_udp(receiver.port, {"airbases": _P1_LIKE, "bridge_call_ms": 9.0})
    _send_udp(receiver.port, {"roads": "bad", "bridge_call_ms": 1.0})
    _send_udp(receiver.port, {"airbases": "7|Syria|0|x", "bridge_call_ms": True})
    time.sleep(0.2)
    receiver.close()
    thread.join(timeout=5)
    roads = cache.latest_roads()
    assert roads is not None and roads.points == ((5, 6), None)
    airbases = cache.latest_airbases()
    assert airbases is not None and len(airbases.airbases) == 3
    assert cache.latest_gather() is None and cache.latest_scenery() is None


# --- beacons.lua ------------------------------------------------------------------------


def test_beacons_lua_is_read_from_the_terrain_root(tmp_path: Path) -> None:
    terrain = tmp_path / "Mods" / "terrains" / "Syria"
    terrain.mkdir(parents=True)
    (terrain / "beacons.lua").write_text("beacons = {\n}\n", encoding="utf-8")
    assert read_terrain_file(tmp_path, "Syria", "beacons.lua") == b"beacons = {\n}\n"


# --- API ----------------------------------------------------------------------------------


class _RecordingSender(LookDirectionSender):
    def __init__(self) -> None:
        super().__init__()
        self.roads: list[tuple[int, list[tuple[int, int, int]]]] = []
        self.airbases: list[int] = []
        self.gathers: list[int] = []

    def send_roads(self, seq: int, runs: list[tuple[int, int, int]]) -> None:
        self.roads.append((seq, runs))

    def send_airbases(self, seq: int) -> None:
        self.airbases.append(seq)

    def send_gather(self, seq: int, runs: list[tuple[int, int, int]]) -> None:
        self.gathers.append(seq)


@pytest.fixture
def server() -> Iterator[tuple[TelemetryAPIServer, LineOfSightCache, _RecordingSender]]:
    cache = LineOfSightCache()
    sender = _RecordingSender()
    api = TelemetryAPIServer(
        TelemetryCache(),
        host="127.0.0.1",
        port=0,
        line_of_sight_cache=cache,
        look_direction_sender=sender,
    )
    api.open()
    thread = threading.Thread(target=api.serve_forever, daemon=True)
    thread.start()
    try:
        yield api, cache, sender
    finally:
        api.close()
        thread.join(timeout=5)


def _request(
    api: TelemetryAPIServer, path: str, body: bytes | None
) -> tuple[int, bytes]:
    request = urllib.request.Request(
        f"http://127.0.0.1:{api.port}{path}",
        data=body,
        method="GET" if body is None else "POST",
    )
    try:
        with urllib.request.urlopen(request) as resp:
            return resp.status, resp.read()
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read()


def test_command_roads_and_airbases_relay_valid_requests(
    server: tuple[TelemetryAPIServer, LineOfSightCache, _RecordingSender],
) -> None:
    api, _cache, sender = server
    body = json.dumps({"seq": 5, "runs": [[1, 2, 3]]}).encode()
    assert _request(api, "/command/roads", body)[0] == 200
    assert sender.roads == [(5, [(1, 2, 3)])] and sender.gathers == []
    bad = json.dumps({"seq": 5, "runs": [[1, 2, 0]]}).encode()
    assert _request(api, "/command/roads", bad)[0] == 400
    assert _request(api, "/command/airbases", json.dumps({"seq": 6}).encode())[0] == 200
    assert _request(api, "/command/airbases", b'{"seq": -1}')[0] == 400
    assert _request(api, "/command/airbases", b"x" * 300)[0] == 400
    assert sender.airbases == [6] and len(sender.roads) == 1


def test_roads_and_airbases_latest_serve_the_cached_answers(
    server: tuple[TelemetryAPIServer, LineOfSightCache, _RecordingSender],
) -> None:
    api, cache, _sender = server
    assert _request(api, "/roads/latest", None) == (200, b"null")
    assert _request(api, "/airbases/latest", None) == (200, b"null")
    cache.push_roads(_roads("4|Syria|5,6;-"))
    cache.push_airbases(_airbases("7|Syria|0|A,0,1,2|1,09,1.5,100,20,3,4"))
    assert json.loads(_request(api, "/roads/latest", None)[1]) == {
        "seq": 4,
        "theatre": "Syria",
        "points": [[5, 6], None],
        "bridge_call_ms": 1.0,
        "received_wall_clock_s": 2.0,
    }
    assert json.loads(_request(api, "/airbases/latest", None)[1]) == {
        "seq": 7,
        "theatre": "Syria",
        "status": "complete",
        "airbases": [["A", 0, 1, 2]],
        "runways": [[0, "09", 1.5, 100.0, 20.0, 3, 4]],
        "bridge_call_ms": 1.0,
        "received_wall_clock_s": 2.0,
    }


# --- Hook -------------------------------------------------------------------------------------


def _hook_text() -> str:
    return _HOOK.read_text(encoding="utf-8")


def test_hook_bounds_match_the_schema() -> None:
    text = _hook_text()
    for name, value in (
        ("ROADS_COORD_ABS_MAX", ROADS_COORD_ABS_MAX),
        ("MAX_AIRBASES", MAX_AIRBASES),
        ("MAX_RUNWAYS", MAX_RUNWAYS),
        ("AIRBASE_NAME_MAX", AIRBASE_NAME_MAX),
        ("RUNWAY_NAME_MAX", RUNWAY_NAME_MAX),
        ("AIRBASES_COORD_ABS_MAX", AIRBASES_COORD_ABS_MAX),
        ("AIRBASES_SEQ_MAX", AIRBASES_SEQ_MAX),
    ):
        assert re.search(rf"^local {name} = {value}\b", text, re.MULTILINE), name


def test_airbases_prefix_template_splices_only_one_integer() -> None:
    match = re.search(r'local AIRBASES_PREFIX_TEMPLATE = "([^"]*)"\n', _hook_text())
    assert match is not None
    assert re.findall(r"%.", match.group(1)) == ["%d"]


def _lua() -> str | None:
    return shutil.which("lua5.1") or shutil.which("luajit")


@pytest.mark.skipif(_lua() is None, reason="no Lua 5.1 or LuaJIT")
def test_hook_serves_roads_and_airbases_in_the_gather_slot(tmp_path: Path) -> None:
    harness = r"""
local callbacks, currentRequest
local sent = {}
local time = 0
local snaps = {}
package.preload.DCS = function() return {
    setUserCallbacks = function(value) callbacks = value end,
    getRealTime = function() return time end
} end
package.preload.socket = function()
    return { udp = function() return {
        setsockname = function() return true end,
        settimeout = function() end,
        receivefrom = function()
            if currentRequest == nil then return nil end
            return "request"
        end,
        sendto = function(_, value) sent[#sent + 1] = value; return true end
    } end }
end
local load = loadfile
loadfile = function()
    return function() return {
        decode = function()
            local value = currentRequest
            currentRequest = nil
            return value
        end,
        encode = function(_, value) return value end
    } end
end
log = { write = function() end }
net = { dostring_in = function(_, code) return assert(loadstring(code))(), true end }
world = { getPlayer = function() return nil end, VolumeType = { BOX = 3 } }
Object = { Category = { SCENERY = 5 } }
land = {
    getHeight = function() return 0 end,
    getSurfaceType = function() return 1 end,
    getClosestPointOnRoads = function(kind, x, z)
        snaps[#snaps + 1] = { kind, x, z }
        if z == 300 then error("no road") end
        if z == 400 then return 0 / 0, 1 end
        if z == 500 then return { x = x + 0.4, y = z + 7.6 } end
        return x + 12.4, z - 3.6
    end
}
timer = { getTime = function() return time end }
env = { mission = { theatre = "Syria" } }
local function base(name, cat, x, z, runways)
    return {
        getName = function() return name end,
        getPoint = function() return { x = x, y = 0, z = z } end,
        getDesc = function() return { category = cat } end,
        getRunways = function() return runways end
    }
end
assert(load(arg[1]))()
callbacks.onSimulationStart()

-- Roads: one token per point in order; failures are "-".
currentRequest = { op = "roads", seq = 7, runs = { { 10, 1, 5 } } }
callbacks.onSimulationFrame() -- LOS poll frame
time = 0.1
callbacks.onSimulationFrame()
local answer = sent[#sent]
assert(answer.roads == "7|Syria|1012,96;1012,196;-;-;1000,508", answer.roads)
assert(type(answer.bridge_call_ms) == "number")
assert(snaps[1][1] == "roads" and snaps[1][2] == 1000 and snaps[1][3] == 100)

-- A bad run refuses the whole request.
local before, nSnaps = #sent, #snaps
currentRequest = { op = "roads", seq = 8, runs = { { 10, 1, 0 } } }
time = 0.5
callbacks.onSimulationFrame()
time = 0.6
callbacks.onSimulationFrame()
assert(#sent == before and #snaps == nSnaps)

-- Airbases: raw list, cleaned names, runways by base index.
world.getAirbases = function()
    return {
        base("Bassel Al-Assad", 0, 40000.4, 5000, {
            { Name = 17, course = 1.5036579, length = 2660.8, width = 60,
              position = { x = 40100, y = 0, z = 5100 } },
            { Name = "35L", course = 0 / 0, length = 10, width = 1, position = { x = 0, y = 0, z = 0 } }
        }),
        base("Bad|na;me,\"x\\", 1, -100, 200, {}),
        { getPoint = function() error("gone") end },
        base("Ship", 2, 1, 2, nil)
    }
end
currentRequest = { op = "airbases", seq = 9 }
time = 1.0
callbacks.onSimulationFrame()
time = 1.1
callbacks.onSimulationFrame()
local listed = sent[#sent].airbases
assert(listed == "9|Syria|0|Bassel Al-Assad,0,40000,5000;Badnamex,1,-100,200;Ship,2,1,2"
    .. "|1,17,1.5037,2661,60,40100,5100", listed)

-- A raising getAirbases answers E.
world.getAirbases = function() error("engine") end
currentRequest = { op = "airbases", seq = 10 }
time = 1.5
callbacks.onSimulationFrame()
time = 1.6
callbacks.onSimulationFrame()
assert(sent[#sent].airbases == "10|Syria|E||", sent[#sent].airbases)

-- Over the cap: capped.
local many = {}
for i = 1, 401 do many[i] = base("B" .. i, 0, i, i, {}) end
world.getAirbases = function() return many end
currentRequest = { op = "airbases", seq = 11 }
time = 2.0
callbacks.onSimulationFrame()
time = 2.1
callbacks.onSimulationFrame()
local capped = sent[#sent].airbases
assert(string.sub(capped, 1, 11) == "11|Syria|1|", capped)
local _, n = string.gsub(capped, ";", ";")
assert(n == 399, n)

-- One slot: airbases first, then gather, scenery, roads; queued while busy.
world.getAirbases = function() return {} end
time = 10.0
callbacks.onSimulationFrame() -- LOS poll frame
currentRequest = { op = "roads", seq = 20, runs = { { 1, 0, 1 } } }
time = 10.1
callbacks.onSimulationFrame() -- serves roads 20
assert(string.sub(sent[#sent].roads, 1, 3) == "20|")
local before = #sent
currentRequest = { op = "roads", seq = 21, runs = { { 1, 0, 1 } } }
time = 10.15
callbacks.onSimulationFrame()
currentRequest = { op = "gather", seq = 22, runs = { { 1, 0, 1 } } }
time = 10.2
callbacks.onSimulationFrame()
currentRequest = { op = "airbases", seq = 23 }
time = 10.25
callbacks.onSimulationFrame()
assert(#sent == before, "slot busy")
time = 10.36
callbacks.onSimulationFrame()
assert(sent[#sent].airbases == "23|Syria|0||", "airbases first")
time = 10.62
callbacks.onSimulationFrame()
assert(string.sub(sent[#sent].gather, 1, 3) == "22|", "then gather")
time = 10.88
callbacks.onSimulationFrame()
assert(string.sub(sent[#sent].roads, 1, 3) == "21|", "then roads")
"""
    script = tmp_path / "roads_harness.lua"
    script.write_text(harness, encoding="utf-8")
    lua = _lua()
    assert lua is not None
    result = subprocess.run(
        [lua, str(script), str(_HOOK)], check=False, capture_output=True, text=True
    )
    assert result.returncode == 0, result.stderr
