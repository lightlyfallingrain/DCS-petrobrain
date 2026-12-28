"""World data gathering relay (WM-M12, `plans/wm-m12/plan.md`): request
validation, answer parsing, receiver dispatch, the two API routes, and the
LOS Hook's `gather` op (template text, plus a stubbed Lua run)."""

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
from collector.line_of_sight_receiver import LineOfSightReceiver
from schema.gather import (
    GATHER_INDEX_ABS_MAX,
    MAX_GATHER_POINTS,
    MAX_GATHER_RUNS,
    GatherAnswer,
    GatherParseError,
    GatherRequestError,
    validate_gather_request,
)

_HOOK = (
    Path(__file__).resolve().parent.parent
    / "dcs-export"
    / ("petrobrain-line-of-sight-hook.lua")
)


# --- request validation -------------------------------------------------


def test_valid_request_returns_runs() -> None:
    seq, runs = validate_gather_request(
        {"seq": 7, "runs": [[-30, 12, 5], [-29, 11, 7]]}
    )
    assert seq == 7
    assert runs == [(-30, 12, 5), (-29, 11, 7)]


@pytest.mark.parametrize(
    "body",
    [
        [],
        {"seq": True, "runs": [[0, 0, 1]]},
        {"seq": -1, "runs": [[0, 0, 1]]},
        {"seq": 1, "runs": []},
        {"seq": 1, "runs": [[0, 0, 1]] * (MAX_GATHER_RUNS + 1)},
        {"seq": 1, "runs": [[0, 0]]},
        {"seq": 1, "runs": [[0, 0, 0]]},
        {"seq": 1, "runs": [[0, 0, 1.5]]},
        {"seq": 1, "runs": [[0, True, 1]]},
        {"seq": 1, "runs": [[GATHER_INDEX_ABS_MAX + 1, 0, 1]]},
        {"seq": 1, "runs": [[0, 0, 200], [1, 0, MAX_GATHER_POINTS - 199]]},
    ],
)
def test_bad_request_refused(body: object) -> None:
    with pytest.raises(GatherRequestError):
        validate_gather_request(body)


# --- answer parsing -------------------------------------------------------


def test_answer_keeps_missing_values_missing() -> None:
    answer = GatherAnswer.from_wire(
        "9|Syria|12.5,1;,3;7.0,;nan,1", bridge_call_ms=1.2, received_wall_clock_s=5.0
    )
    assert answer.seq == 9
    assert answer.theatre == "Syria"
    assert answer.heights_m == (12.5, None, 7.0, None)
    assert answer.surface_types == (1, 3, None, 1)


def test_answer_without_a_readable_theatre_names_none() -> None:
    answer = GatherAnswer.from_wire(
        "9||1.0,1", bridge_call_ms=0.0, received_wall_clock_s=0.0
    )
    assert answer.theatre is None and answer.heights_m == (1.0,)


@pytest.mark.parametrize(
    "raw",
    [
        "9",
        "9|1,1",
        "x|Syria|1,1",
        "9|Syria|1",
        "9|Syria|a,1",
        "9|Syria|1,b",
        "9|Sy ria|1,1",
        "9|" + "S" * 65 + "|1,1",
    ],
)
def test_malformed_answer_refused(raw: str) -> None:
    with pytest.raises(GatherParseError):
        GatherAnswer.from_wire(raw, bridge_call_ms=0.0, received_wall_clock_s=0.0)


# --- receiver ---------------------------------------------------------------


def _send_udp(port: int, payload: object) -> None:
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.sendto(json.dumps(payload).encode("utf-8"), ("127.0.0.1", port))
    finally:
        sock.close()


def test_receiver_routes_gather_answers_apart_from_los() -> None:
    cache = LineOfSightCache()
    receiver = LineOfSightReceiver(cache, host="127.0.0.1", port=0)
    receiver.open()
    thread = threading.Thread(target=receiver.serve_forever, daemon=True)
    thread.start()
    _send_udp(receiver.port, {"gather": "3|Syria|10.0,1;11.0,3", "bridge_call_ms": 1.5})
    _send_udp(receiver.port, {"gather": "bad", "bridge_call_ms": 1.5})
    time.sleep(0.2)
    receiver.close()
    thread.join(timeout=5)
    answer = cache.latest_gather()
    assert answer is not None
    assert answer.seq == 3 and answer.surface_types == (1, 3)
    assert answer.theatre == "Syria"
    assert cache.latest() is None


# --- API ----------------------------------------------------------------------


class _RecordingSender(LookDirectionSender):
    def __init__(self) -> None:
        super().__init__()
        self.gathers: list[tuple[int, list[tuple[int, int, int]]]] = []

    def send_gather(self, seq: int, runs: list[tuple[int, int, int]]) -> None:
        self.gathers.append((seq, runs))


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
) -> tuple[int, object]:
    request = urllib.request.Request(
        f"http://127.0.0.1:{api.port}{path}",
        data=body,
        method="GET" if body is None else "POST",
    )
    try:
        with urllib.request.urlopen(request) as resp:
            return resp.status, json.loads(resp.read())
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read())


def test_command_gather_relays_a_valid_request(
    server: tuple[TelemetryAPIServer, LineOfSightCache, _RecordingSender],
) -> None:
    api, _cache, sender = server
    status, _ = _request(
        api, "/command/gather", json.dumps({"seq": 4, "runs": [[1, 2, 3]]}).encode()
    )
    assert status == 200
    assert sender.gathers == [(4, [(1, 2, 3)])]


def test_command_gather_refuses_a_bad_request(
    server: tuple[TelemetryAPIServer, LineOfSightCache, _RecordingSender],
) -> None:
    api, _cache, sender = server
    status, body = _request(
        api, "/command/gather", json.dumps({"seq": 4, "runs": [[1, 2, 0]]}).encode()
    )
    assert status == 400 and "error" in body  # type: ignore[operator]
    status, _ = _request(api, "/command/gather", b"x" * 5000)
    assert status == 400
    assert sender.gathers == []


def test_gather_latest_serves_the_cached_answer(
    server: tuple[TelemetryAPIServer, LineOfSightCache, _RecordingSender],
) -> None:
    api, cache, _sender = server
    assert _request(api, "/gather/latest", None) == (200, None)
    cache.push_gather(
        GatherAnswer.from_wire(
            "5|Syria|1.5,1", bridge_call_ms=0.9, received_wall_clock_s=2.0
        )
    )
    status, body = _request(api, "/gather/latest", None)
    assert status == 200
    assert body == {
        "seq": 5,
        "theatre": "Syria",
        "heights_m": [1.5],
        "surface_types": [1],
        "bridge_call_ms": 0.9,
        "received_wall_clock_s": 2.0,
    }


# --- Hook ---------------------------------------------------------------------


def _hook_text() -> str:
    return _HOOK.read_text(encoding="utf-8")


def test_hook_bounds_match_the_schema() -> None:
    text = _hook_text()
    for name, value in (
        ("MAX_GATHER_RUNS", MAX_GATHER_RUNS),
        ("MAX_GATHER_POINTS", MAX_GATHER_POINTS),
        ("GATHER_INDEX_ABS_MAX", GATHER_INDEX_ABS_MAX),
    ):
        assert re.search(rf"^local {name} = {value}\b", text, re.MULTILINE), name


def test_gather_prefix_template_splices_only_integers() -> None:
    text = _hook_text()
    match = re.search(
        r'local GATHER_PREFIX_TEMPLATE = "([^"]*)"\n'
        r'\s*\.\. string\.rep\("([^"]*)", MAX_GATHER_RUNS\)\n'
        r'\s*\.\. "([^"]*)"\n',
        text,
    )
    assert match is not None
    head, repeated, tail = match.groups()
    directives = re.findall(r"%.", head + repeated + tail)
    assert directives == ["%d"] * (len(directives))
    assert head.count("%d") == 2 and repeated.count("%d") == 3 and tail.count("%") == 0


def _lua() -> str | None:
    return shutil.which("lua5.1") or shutil.which("luajit")


@pytest.mark.skipif(_lua() is None, reason="no Lua 5.1 or LuaJIT")
def test_hook_serves_one_gather_request_between_los_polls(tmp_path: Path) -> None:
    harness = r"""
local callbacks, currentRequest
local sent = {}
local time = 0
local heightCalls = 0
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
world = { getPlayer = function() return nil end }
land = {
    getHeight = function(p)
        heightCalls = heightCalls + 1
        if p.x == 200 and p.y == 600 then error("engine failure") end
        return p.x / 100 + p.y / 1000
    end,
    getSurfaceType = function(p) return 1 end
}
timer = { getTime = function() return time end }
env = { mission = { theatre = "Syria" } }
assert(load(arg[1]))()
callbacks.onSimulationStart()

-- First frame runs the LOS poll; a gather request arriving then waits.
currentRequest = { op = "gather", seq = 7, runs = { { 2, 5, 2 }, { 3, -1, 1 } } }
callbacks.onSimulationFrame()
for _, v in ipairs(sent) do assert(v.gather == nil) end
assert(heightCalls == 0)

time = 0.1
callbacks.onSimulationFrame()
local answer = sent[#sent]
assert(answer.gather == "7|Syria|2.5,1;,1;2.9,1", answer.gather)
assert(type(answer.bridge_call_ms) == "number")
assert(heightCalls == 3)

-- Served once only.
time = 0.5
local before = #sent
callbacks.onSimulationFrame()
assert(#sent == before)

-- Over the point cap: refused whole, nothing runs.
local runs = {}
for i = 1, 2 do runs[i] = { i, 0, 200 } end
currentRequest = { op = "gather", seq = 8, runs = runs }
time = 0.6
callbacks.onSimulationFrame()
time = 0.7
callbacks.onSimulationFrame()
assert(#sent == before and heightCalls == 3)

-- A fractional index is refused whole.
currentRequest = { op = "gather", seq = 9, runs = { { 1.5, 0, 1 } } }
time = 0.8
callbacks.onSimulationFrame()
time = 0.9
callbacks.onSimulationFrame()
assert(#sent == before and heightCalls == 3)

-- The rate floor: two valid requests 0.1 s apart, only the first runs.
currentRequest = { op = "gather", seq = 10, runs = { { 1, 0, 1 } } }
time = 0.95
callbacks.onSimulationFrame()
assert(#sent == before + 1)
currentRequest = { op = "gather", seq = 11, runs = { { 1, 0, 1 } } }
time = 0.96
callbacks.onSimulationFrame()
assert(#sent == before + 1)

-- The theatre is read in the same call: a switched mission names its own,
-- stripped to letters, digits and _; an unreadable one is empty.
env.mission.theatre = "Cau|ca;sus"
currentRequest = { op = "gather", seq = 12, runs = { { 1, 0, 1 } } }
time = 1.5
callbacks.onSimulationFrame() -- an LOS poll frame or the gather one
time = 1.6
callbacks.onSimulationFrame()
assert(sent[#sent].gather == "12|Caucasus|1.0,1", sent[#sent].gather)
env.mission = nil
currentRequest = { op = "gather", seq = 13, runs = { { 1, 0, 1 } } }
time = 2.5
callbacks.onSimulationFrame()
time = 2.6
callbacks.onSimulationFrame()
assert(sent[#sent].gather == "13||1.0,1", sent[#sent].gather)
"""
    script = tmp_path / "gather_harness.lua"
    script.write_text(harness, encoding="utf-8")
    lua = _lua()
    assert lua is not None
    result = subprocess.run(
        [lua, str(script), str(_HOOK)], check=False, capture_output=True, text=True
    )
    assert result.returncode == 0, result.stderr
