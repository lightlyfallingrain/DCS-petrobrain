"""Scenery gathering relay (WM-M14, `plans/wm-m14/plan.md`): request
validation, answer parsing, receiver dispatch, the API routes, the
read-only `towns.lua` route, and the LOS Hook's `scenery` op (template
text, plus a stubbed Lua run)."""

from __future__ import annotations

import json
import os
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
from collector.dcs_files import DcsFileUnavailable, list_terrains, read_terrain_file
from collector.line_of_sight_receiver import LineOfSightReceiver
from schema.scenery import (
    MAX_SCENERY_OBJECTS,
    SCENERY_COORD_ABS_MAX,
    SCENERY_SIZE_MAX,
    SCENERY_Y_MAX,
    SCENERY_Y_MIN,
    SceneryAnswer,
    SceneryParseError,
    SceneryRequest,
    SceneryRequestError,
    SceneryStatus,
    validate_scenery_request,
)

_HOOK = (
    Path(__file__).resolve().parent.parent
    / "dcs-export"
    / "petrobrain-line-of-sight-hook.lua"
)

_VALID = {
    "seq": 3,
    "x0": -327_200,
    "y0": 620,
    "z0": -113_300,
    "x1": -326_000,
    "y1": 780,
    "z1": -112_100,
}


# --- request validation -------------------------------------------------


def test_valid_request() -> None:
    assert validate_scenery_request(_VALID) == SceneryRequest(
        3, -327_200, 620, -113_300, -326_000, 780, -112_100
    )


@pytest.mark.parametrize(
    "change",
    [
        {"seq": -1},
        {"seq": True},
        {"x0": -SCENERY_COORD_ABS_MAX - 1},
        {"z1": 1.5},
        {"y0": SCENERY_Y_MIN - 1},
        {"y1": SCENERY_Y_MAX + 1},
        {"x1": None},
        {"x1": -327_200},  # no width
        {"z1": -113_300 - 1},  # high below low
        {"y1": 620},  # no height
        {"x1": -327_200 + SCENERY_SIZE_MAX + 1},
        {"z1": -113_300 + SCENERY_SIZE_MAX + 1},
    ],
)
def test_bad_request_refused(change: dict[str, object]) -> None:
    with pytest.raises(SceneryRequestError):
        validate_scenery_request({**_VALID, **change})


def test_non_object_refused() -> None:
    with pytest.raises(SceneryRequestError):
        validate_scenery_request([1, 2])


# --- answer parsing -------------------------------------------------------


def test_answer_names_each_object() -> None:
    answer = SceneryAnswer.from_wire(
        "9|Syria|0|HOUSE_1,TRASH_CAN|10,20,1;11,21,2;12,22,1",
        bridge_call_ms=1.0,
        received_wall_clock_s=2.0,
    )
    assert answer.seq == 9 and answer.theatre == "Syria"
    assert answer.status is SceneryStatus.COMPLETE
    assert answer.objects == (
        (10, 20, "HOUSE_1"),
        (11, 21, "TRASH_CAN"),
        (12, 22, "HOUSE_1"),
    )


def test_truncated_failed_and_empty_answers() -> None:
    def parse(raw: str) -> SceneryAnswer:
        return SceneryAnswer.from_wire(
            raw, bridge_call_ms=0.0, received_wall_clock_s=0.0
        )

    assert parse("1|Syria|1|A|1,1,1").status is SceneryStatus.TRUNCATED
    failed = parse("1||E||")
    assert failed.status is SceneryStatus.FAILED and failed.theatre is None
    assert parse("1|Syria|0||").objects == ()


@pytest.mark.parametrize(
    "raw",
    [
        "1|Syria|0|A",
        "x|Syria|0|A|1,1,1",
        "1|Sy ria|0|A|1,1,1",
        "1|Syria|2|A|1,1,1",
        "1|Syria|0|A|1,1,2",
        "1|Syria|0|A|1,1,0",
        "1|Syria|0|A|1,1",
        "1|Syria|0|A|1.5,1,1",
        "1|Syria|0|A B|1,1,1",
        "1|Syria|E|A|1,1,1",
        f"1|Syria|0|A|{SCENERY_COORD_ABS_MAX + 1},1,1",
        "1|Syria|0|A|" + ";".join(["1,1,1"] * (MAX_SCENERY_OBJECTS + 1)),
    ],
)
def test_malformed_answer_refused(raw: str) -> None:
    with pytest.raises(SceneryParseError):
        SceneryAnswer.from_wire(raw, bridge_call_ms=0.0, received_wall_clock_s=0.0)


# --- receiver ---------------------------------------------------------------


def _send_udp(port: int, payload: object) -> None:
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.sendto(json.dumps(payload).encode("utf-8"), ("127.0.0.1", port))
    finally:
        sock.close()


def test_receiver_routes_scenery_answers_apart() -> None:
    cache = LineOfSightCache()
    receiver = LineOfSightReceiver(cache, host="127.0.0.1", port=0)
    receiver.open()
    thread = threading.Thread(target=receiver.serve_forever, daemon=True)
    thread.start()
    _send_udp(
        receiver.port, {"scenery": "4|Syria|0|HOUSE|5,6,1", "bridge_call_ms": 2.0}
    )
    _send_udp(receiver.port, {"scenery": "bad", "bridge_call_ms": 2.0})
    time.sleep(0.2)
    receiver.close()
    thread.join(timeout=5)
    answer = cache.latest_scenery()
    assert answer is not None and answer.objects == ((5, 6, "HOUSE"),)
    assert cache.latest_gather() is None and cache.latest() is None


# --- DCS files ----------------------------------------------------------------


def _install(tmp_path: Path) -> Path:
    town_dir = tmp_path / "Mods" / "terrains" / "Syria" / "map"
    town_dir.mkdir(parents=True)
    (town_dir / "towns.lua").write_text("towns = {\n}\n", encoding="utf-8")
    (tmp_path / "secret.lua").write_text("x", encoding="utf-8")
    return tmp_path


def test_towns_lua_is_read(tmp_path: Path) -> None:
    assert read_terrain_file(_install(tmp_path), "Syria", "towns.lua") == (
        b"towns = {\n}\n"
    )


@pytest.mark.parametrize(
    ("theatre", "name"),
    [
        ("Syria", "beacons.lua"),
        ("..", "towns.lua"),
        ("Syria/../..", "towns.lua"),
        ("", "towns.lua"),
        ("Caucasus", "towns.lua"),
    ],
)
def test_other_files_are_not_served(tmp_path: Path, theatre: str, name: str) -> None:
    with pytest.raises(DcsFileUnavailable):
        read_terrain_file(_install(tmp_path), theatre, name)


def test_a_link_out_of_the_terrains_folder_is_refused(tmp_path: Path) -> None:
    install = _install(tmp_path)
    outside = tmp_path / "elsewhere" / "map"
    outside.mkdir(parents=True)
    (outside / "towns.lua").write_text("x", encoding="utf-8")
    link = install / "Mods" / "terrains" / "Evil"
    try:
        link.symlink_to(tmp_path / "elsewhere", target_is_directory=True)
    except OSError:
        pytest.skip("no symlinks here")
    with pytest.raises(DcsFileUnavailable):
        read_terrain_file(install, "Evil", "towns.lua")


# --- API ----------------------------------------------------------------------


class _RecordingSender(LookDirectionSender):
    def __init__(self) -> None:
        super().__init__()
        self.requests: list[SceneryRequest] = []

    def send_scenery(self, request: SceneryRequest) -> None:
        self.requests.append(request)


@pytest.fixture
def server(
    tmp_path: Path,
) -> Iterator[tuple[TelemetryAPIServer, LineOfSightCache, _RecordingSender]]:
    cache = LineOfSightCache()
    sender = _RecordingSender()
    api = TelemetryAPIServer(
        TelemetryCache(),
        host="127.0.0.1",
        port=0,
        line_of_sight_cache=cache,
        look_direction_sender=sender,
        dcs_install=_install(tmp_path),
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


def test_command_scenery_relays_a_valid_request(
    server: tuple[TelemetryAPIServer, LineOfSightCache, _RecordingSender],
) -> None:
    api, _cache, sender = server
    status, _ = _request(api, "/command/scenery", json.dumps(_VALID).encode())
    assert status == 200
    assert sender.requests == [validate_scenery_request(_VALID)]
    status, _ = _request(
        api, "/command/scenery", json.dumps({**_VALID, "x1": 0}).encode()
    )
    assert status == 400
    status, _ = _request(api, "/command/scenery", b"x" * 5000)
    assert status == 400
    assert len(sender.requests) == 1


def test_scenery_latest_serves_the_cached_answer(
    server: tuple[TelemetryAPIServer, LineOfSightCache, _RecordingSender],
) -> None:
    api, cache, _sender = server
    assert _request(api, "/scenery/latest", None) == (200, b"null")
    cache.push_scenery(
        SceneryAnswer.from_wire(
            "5|Syria|1|HOUSE|1,2,1", bridge_call_ms=0.5, received_wall_clock_s=3.0
        )
    )
    status, body = _request(api, "/scenery/latest", None)
    assert status == 200
    assert json.loads(body) == {
        "seq": 5,
        "theatre": "Syria",
        "status": "truncated",
        "objects": [[1, 2, "HOUSE"]],
        "bridge_call_ms": 0.5,
        "received_wall_clock_s": 3.0,
    }


def test_dcs_files_route(
    server: tuple[TelemetryAPIServer, LineOfSightCache, _RecordingSender],
) -> None:
    api, _cache, _sender = server
    assert _request(api, "/dcs_files/Syria/towns.lua", None) == (
        200,
        b"towns = {\n}\n",
    )
    assert _request(api, "/dcs_files/Syria/../secret.lua", None)[0] == 404
    assert _request(api, "/dcs_files/Syria", None)[0] == 404
    assert _request(api, "/dcs_files/Kola/towns.lua", None)[0] == 404


def test_installed_terrains_are_listed(tmp_path: Path) -> None:
    install = _install(tmp_path)
    terrains = install / "Mods" / "terrains"
    (terrains / "MarianaIslands").mkdir()
    (terrains / "MarianaIslands" / "beacons.lua").write_text("beacons = {\n}\n")
    (terrains / "Empty").mkdir()  # holds no served file
    (terrains / "bad name").mkdir()
    (terrains / "bad name" / "beacons.lua").write_text("x")
    assert list_terrains(install) == ["MarianaIslands", "Syria"]
    assert list_terrains(tmp_path / "nowhere") == []


def test_dcs_files_route_lists_terrains_and_answers_unchanged_files(
    server: tuple[TelemetryAPIServer, LineOfSightCache, _RecordingSender],
    tmp_path: Path,
) -> None:
    """WM-M17: an `ETag` on a file, `304` when asked with it, the file again
    once it changed -- also within the same second, and through the
    folder matched ignoring case."""
    api, _cache, _sender = server
    status, body = _request(api, "/dcs_files/", None)
    assert (status, json.loads(body)) == (200, {"terrains": ["Syria"]})

    url = f"http://127.0.0.1:{api.port}/dcs_files/syria/towns.lua"
    with urllib.request.urlopen(url) as resp:
        etag = resp.headers["ETag"]
    assert etag
    request = urllib.request.Request(url, headers={"If-None-Match": etag})
    with pytest.raises(urllib.error.HTTPError) as unchanged:
        urllib.request.urlopen(request)
    assert unchanged.value.code == 304

    # Rewritten 0.8 s later within the same whole second.
    path = tmp_path / "Mods" / "terrains" / "Syria" / "map" / "towns.lua"
    stat = path.stat()
    second = stat.st_mtime_ns // 1_000_000_000 * 1_000_000_000
    os.utime(path, ns=(stat.st_atime_ns, second + 100_000_000))
    with urllib.request.urlopen(request) as resp:
        first = resp.headers["ETag"]
    os.utime(path, ns=(stat.st_atime_ns, second + 900_000_000))
    request = urllib.request.Request(url, headers={"If-None-Match": first})
    with urllib.request.urlopen(request) as resp:
        assert resp.status == 200
        assert resp.headers["ETag"] != first


def test_dcs_files_route_without_an_install() -> None:
    api = TelemetryAPIServer(TelemetryCache(), host="127.0.0.1", port=0)
    api.open()
    thread = threading.Thread(target=api.serve_forever, daemon=True)
    thread.start()
    try:
        assert _request(api, "/dcs_files/Syria/towns.lua", None)[0] == 503
    finally:
        api.close()
        thread.join(timeout=5)


# --- Hook ---------------------------------------------------------------------


def _hook_text() -> str:
    return _HOOK.read_text(encoding="utf-8")


def test_hook_bounds_match_the_schema() -> None:
    text = _hook_text()
    for name, value in (
        ("MAX_SCENERY_OBJECTS", MAX_SCENERY_OBJECTS),
        ("SCENERY_COORD_ABS_MAX", SCENERY_COORD_ABS_MAX),
        ("SCENERY_Y_MIN", SCENERY_Y_MIN),
        ("SCENERY_Y_MAX", SCENERY_Y_MAX),
        ("SCENERY_SIZE_MAX", SCENERY_SIZE_MAX),
    ):
        assert re.search(rf"^local {name} = {value}\b", text, re.MULTILINE), name


def test_scenery_prefix_template_splices_only_integers() -> None:
    match = re.search(r'local SCENERY_PREFIX_TEMPLATE =\s*"([^"]*)"\n', _hook_text())
    assert match is not None
    assert re.findall(r"%.", match.group(1)) == ["%d"] * 7


def _lua() -> str | None:
    return shutil.which("lua5.1") or shutil.which("luajit")


@pytest.mark.skipif(_lua() is None, reason="no Lua 5.1 or LuaJIT")
def test_hook_serves_scenery_in_the_gather_slot(tmp_path: Path) -> None:
    harness = r"""
local callbacks, currentRequest
local sent = {}
local time = 0
local searches = {}
local objects = {}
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
world = {
    getPlayer = function() return nil end,
    VolumeType = { SPHERE = 2, BOX = 3 },
    searchObjects = function(category, vol, handler)
        searches[#searches + 1] = vol
        if vol.params.max.x == 13 then error("engine failure") end
        for _, o in ipairs(objects) do
            if handler(o) == false then return end
        end
    end
}
Object = { Category = { SCENERY = 5 } }
land = { getHeight = function() return 0 end, getSurfaceType = function() return 1 end }
timer = { getTime = function() return time end }
env = { mission = { theatre = "Syria" } }
local function obj(x, z, t)
    return {
        getPoint = function() return { x = x, y = 0, z = z } end,
        getTypeName = function() return t end
    }
end
assert(load(arg[1]))()
callbacks.onSimulationStart()

objects = { obj(10.4, 20, "HOUSE_1"), obj(11, 21, "TRASH|CAN"), obj(12, 22, "HOUSE_1") }
objects[4] = { getPoint = function() error("no point") end, getTypeName = function() return "X" end }
currentRequest = { op = "scenery", seq = 7, x0 = 100, y0 = 30, z0 = -1200, x1 = 1300, y1 = 70, z1 = -200 }
callbacks.onSimulationFrame() -- LOS poll frame
time = 0.1
callbacks.onSimulationFrame()
local answer = sent[#sent]
assert(answer.scenery == "7|Syria|0|HOUSE_1,TRASHCAN|10,20,1;11,21,2;12,22,1", answer.scenery)
assert(type(answer.bridge_call_ms) == "number")
local vol = searches[1]
assert(vol.id == 3, "a BOX volume")
assert(vol.params.min.x == 100 and vol.params.min.y == 30 and vol.params.min.z == -1200)
assert(vol.params.max.x == 1300 and vol.params.max.y == 70 and vol.params.max.z == -200)

-- Over the cap: truncated, the handler stops the search.
objects = {}
for i = 1, 501 do objects[i] = obj(i, i, "HOUSE") end
currentRequest = { op = "scenery", seq = 8, x0 = 0, y0 = 0, z0 = 0, x1 = 900, y1 = 10, z1 = 900 }
time = 0.5
callbacks.onSimulationFrame()
local truncated = sent[#sent].scenery
assert(string.sub(truncated, 1, 16) == "8|Syria|1|HOUSE|", truncated)
local _, n = string.gsub(truncated, ";", ";")
assert(n == 499, n)

-- A failed search answers E with no objects.
currentRequest = { op = "scenery", seq = 9, x0 = 0, y0 = 0, z0 = 0, x1 = 13, y1 = 10, z1 = 13 }
time = 1.0
callbacks.onSimulationFrame()
time = 1.1
callbacks.onSimulationFrame()
assert(sent[#sent].scenery == "9|Syria|E||", sent[#sent].scenery)

-- Bad fields refuse the whole request.
local before = #sent
local n_searches = #searches
for _, bad in ipairs({
    { op = "scenery", seq = 10, x0 = 0.5, y0 = 0, z0 = 0, x1 = 10, y1 = 10, z1 = 10 },
    { op = "scenery", seq = 10, x0 = 0, y0 = 0, z0 = 0, x1 = 0, y1 = 10, z1 = 10 },
    { op = "scenery", seq = 10, x0 = 0, y0 = 0, z0 = 0, x1 = 10, y1 = 0, z1 = 10 },
    { op = "scenery", seq = 10, x0 = 0, y0 = 0, z0 = 0, x1 = 6001, y1 = 10, z1 = 10 },
    { op = "scenery", seq = 10, x0 = 0, y0 = 0, z0 = 0, x1 = 10, y1 = 20000, z1 = 10 },
    { op = "scenery", seq = 10, x0 = 0, y0 = 0, z0 = 0, x1 = 10, y1 = 10 },
}) do
    currentRequest = bad
    time = time + 0.5
    callbacks.onSimulationFrame()
    time = time + 0.1
    callbacks.onSimulationFrame()
end
assert(#sent == before and #searches == n_searches)

-- One slot: while it is busy both wait; a pending gather goes first.
time = 10.0
callbacks.onSimulationFrame() -- LOS poll frame
currentRequest = { op = "gather", seq = 12, runs = { { 1, 0, 1 } } }
time = 10.1
callbacks.onSimulationFrame()
assert(string.sub(sent[#sent].gather, 1, 3) == "12|")
before = #sent
currentRequest = { op = "scenery", seq = 11, x0 = 0, y0 = 0, z0 = 0, x1 = 10, y1 = 10, z1 = 10 }
time = 10.2
callbacks.onSimulationFrame()
currentRequest = { op = "gather", seq = 13, runs = { { 1, 0, 1 } } }
time = 10.3
callbacks.onSimulationFrame()
assert(#sent == before, "slot busy")
time = 10.36
callbacks.onSimulationFrame()
assert(string.sub(sent[#sent].gather, 1, 3) == "13|", "gather first")
time = 10.5
callbacks.onSimulationFrame()
assert(#sent == before + 1, "still one per slot")
time = 10.62
callbacks.onSimulationFrame()
assert(string.sub(sent[#sent].scenery, 1, 3) == "11|")
"""
    script = tmp_path / "scenery_harness.lua"
    script.write_text(harness, encoding="utf-8")
    lua = _lua()
    assert lua is not None
    result = subprocess.run(
        [lua, str(script), str(_HOOK)], check=False, capture_output=True, text=True
    )
    assert result.returncode == 0, result.stderr
