"""Nearby firing lifecycle from the Lua hook through the collector API."""

import json
import shutil
import socket
import subprocess
import threading
import time
import urllib.request
from pathlib import Path
from typing import Any

import pytest

from api.server import TelemetryAPIServer
from collector.cache import TelemetryCache
from collector.firing_receiver import EmitterTracker, FiringEventsReceiver
from collector.firing_records import PAGE_SIZE, FiringRecords


def test_hook_records_both_bubble_endpoints_and_correlates_weapons() -> None:
    lua = shutil.which("lua5.1")
    if lua is None:
        pytest.skip("Lua 5.1 is unavailable")
    hook = (
        Path(__file__).resolve().parents[1]
        / "dcs-export/petrobrain-firing-events-hook.lua"
    )
    fixture = r"""
local time = 0
local handler, callbacks
local function unit(id, x, attrs)
    return {
        getID = function() return id end,
        getName = function() return tostring(id) end,
        getPoint = function() return {x = x, y = 400, z = 0} end,
        getPosition = function() return {p = {x = x, z = 0}} end,
        getDesc = function() return {attributes = attrs} end,
    }
end
local player = unit(1, 0, {Air = true})
local armor = unit(2, 10000, {["Armored vehicles"] = true})
local sam = unit(3, 11000, {SAM = true})
local aaa = unit(4, 12000, {AAA = true})
local function weapon(id)
    return {
        live = true,
        id_ = id,
        getTypeName = function() return "DCS: missile" end,
        getTarget = function() return player end,
        isExist = function(self) return self.live end,
    }
end
local enum = {
    S_EVENT_SHOOTING_START = 1, S_EVENT_SHOOTING_END = 2,
    S_EVENT_SHOT = 3, S_EVENT_HIT = 4,
}
world = {
    event = enum, getPlayer = function() return player end,
    addEventHandler = function(value) handler = value end,
}
timer = {getTime = function() return time end}
env = {mission = {}}
log = {write = function() end}
net = {dostring_in = function(_, code) return assert(loadstring(code))(), true end}
package.loaded.DCS = {
    setUserCallbacks = function(value) callbacks = value end,
    getRealTime = timer.getTime,
}
package.loaded.socket = {
    udp = function() return {
        sendto = function(_, envelope)
            if envelope.firing_records then
                print(envelope.firing_records)
            end
            return true
        end
    } end,
}
loadfile = function() return function()
    return {encode = function(_, value) return value end}
end end
assert(loadstring(io.read("*a")))()
callbacks.onSimulationStart()
callbacks.onSimulationFrame()
local function fire(kind, initiator, target, shot, weapon_name)
    handler:onEvent({
        id = enum[kind], time = time, initiator = initiator,
        target = target, weapon = shot, weapon_name = weapon_name,
    })
end
time = 1
fire("S_EVENT_SHOOTING_START", aaa, sam) -- outside pair
fire("S_EVENT_SHOOTING_START", armor, nil, nil, "Cannon")
local first, second = weapon(21), weapon(22)
fire("S_EVENT_SHOT", sam, nil, first)
fire("S_EVENT_SHOT", sam, player, second)
fire("S_EVENT_SHOOTING_START", aaa, armor)
callbacks.onSimulationFrame()
time = 2
fire("S_EVENT_SHOOTING_END", armor)
fire("S_EVENT_SHOOTING_END", aaa)
first.live = false
callbacks.onSimulationFrame()
time = 3
fire("S_EVENT_HIT", sam, player, {id_ = first.id_})
fire("S_EVENT_HIT", armor, sam)
fire("S_EVENT_SHOT", armor)
player.getPoint = function() return {x = -1, z = 0} end
fire("S_EVENT_SHOOTING_START", aaa, armor) -- same endpoints now outside
fire("S_EVENT_HIT", aaa, armor)
callbacks.onSimulationFrame()
"""
    output = subprocess.run(
        [lua, "-e", fixture],
        input=hook.read_text(),
        text=True,
        check=True,
        capture_output=True,
    ).stdout.splitlines()
    tracker = EmitterTracker().firing_records
    for now, payload in enumerate(output):
        tracker.ingest(payload, now, "mission")
    armor, sam, aaa = (tracker.snapshot()[i] for i in (2, 3, 4))
    assert armor[0]["initiator_position"] == {"x": 10000.0, "y": 0.0}
    assert armor[0]["initiator_class"] == "armor"
    assert armor[0]["target"] is None
    assert armor[0]["end_time"] == 2
    assert armor[0]["hit"] is True
    assert armor[1]["weapon"] is None
    assert armor[1]["end_time"] is None
    assert sam[0]["initiator_class"] == "SAM"
    assert sam[0]["target_class"] == "aircraft"
    assert sam[0]["weapon"] == "DCS: missile"
    assert sam[0]["end_time"] == 2
    assert sam[0]["hit"] is True
    assert sam[1]["end_time"] is None
    assert sam[1]["hit"] is False
    assert len(aaa) == 1
    assert aaa[0]["initiator_class"] == "AAA"
    assert aaa[0]["end_time"] == 2
    assert aaa[0]["hit"] is False


def test_udp_http_acknowledgement_keeps_unread_records_and_is_mission_scoped() -> None:
    tracker = EmitterTracker()
    server = TelemetryAPIServer(
        TelemetryCache(), host="127.0.0.1", port=0, emitter_tracker=tracker
    )
    server.open()
    server_thread = threading.Thread(target=server.serve_forever, daemon=True)
    server_thread.start()
    base_url = f"http://127.0.0.1:{server.port}"

    def request(path: str, data: dict[str, object] | None = None) -> Any:
        with urllib.request.urlopen(
            base_url + path,
            data=json.dumps(data).encode() if data is not None else None,
            timeout=2,
        ) as response:
            return json.load(response)

    try:
        with FiringEventsReceiver(tracker, port=0) as receiver:
            thread = threading.Thread(target=receiver.serve_forever, daemon=True)
            thread.start()
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sender:
                sender.sendto(
                    json.dumps(
                        {
                            "firing_records": "S:1:0:10:AAA:1:2:20:SAM:3:4:67756e;E:1:1",
                            "model_time_s": 12,
                            "mission": "one",
                            "poll_complete": True,
                        }
                    ).encode(),
                    ("127.0.0.1", receiver.port),
                )
            deadline = time.monotonic() + 2
            while not tracker.firing_records.available():
                assert time.monotonic() < deadline
                time.sleep(0.005)

            latest = request("/firing/latest")
            assert latest["firing_records_available"] is True
            records = request("/firing/records")
            assert request("/firing/records") == records
            token = records["10"][0]["ack"]
            assert token is not None

            tracker.firing_records.ingest("S:1:0:10::::::::;E:1:1", 12, "two")
            tracker.firing_records.ingest("H:1:13", 13, "one")
            second = request("/firing/records")
            assert second["10"][0]["ack"] != token
            assert request("/firing/records", {"ack": [token]}) == {"ok": True}
            assert request("/firing/records") == second
            new_token = second["10"][0]["ack"]
            for _ in range(2):
                assert request("/firing/records", {"ack": [new_token]}) == {"ok": True}
            assert request("/firing/records") == {}
    finally:
        server.close()
        server_thread.join(timeout=5)


def test_bounded_pages_rotate_pending_records_and_prioritize_finals() -> None:
    tracker = FiringRecords()
    for seq in range(1, PAGE_SIZE + 3):
        tracker.ingest(f"S:{seq}:1:{seq}::::::::", 1, "mission")
    tracker.ingest("E:1:2", 13, "mission")
    first = tracker.snapshot()
    second = tracker.snapshot()

    assert len(first) == len(second) == PAGE_SIZE
    assert first[1] == second[1]
    assert set(first) | set(second) == set(range(1, PAGE_SIZE + 3))
    assert all(
        record["ack"] is None for key in second if key != 1 for record in second[key]
    )

    token = first[1][0]["ack"]
    assert isinstance(token, str)
    tracker.acknowledge([token])
    assert 1 not in tracker.snapshot()
