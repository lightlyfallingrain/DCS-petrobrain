"""The collector half of the debug API (testing aid, 2026-12-04; DCS World
video game add-on): `collector.debug_buffer`, the collector's "ft"/
"dbg_ack" lines, and `api.debug_routes` behind a real `TelemetryAPIServer`.
"""

from __future__ import annotations

import json
import threading
import urllib.error
import urllib.request
from collections.abc import Iterator

import pytest

from api.server import TelemetryAPIServer
from collector.cache import (
    PetrovichIndicationCache,
    PetrovichWheelCache,
    TelemetryCache,
    WorldObjectsCache,
)
from collector.command_sender import CommandSender, CommandSendError
from collector.debug_buffer import DebugBuffer, parse_trace_line
from collector.server import CollectorServer


class _RecordingSender(CommandSender):
    def __init__(self) -> None:
        super().__init__()
        self.sent: list[dict[str, object]] = []
        self.fail = False

    def send_debug(self, payload: dict[str, object]) -> None:
        if self.fail:
            raise CommandSendError("simulated failure")
        self.sent.append(payload)


def test_parse_trace_line_types() -> None:
    row = parse_trace_line(
        "t=12.5 mode=active phi_d=nil ok=true out_pitch=-0.12 x=nan junk"
    )
    assert row == {
        "t": 12.5,
        "mode": "active",
        "phi_d": None,
        "ok": True,
        "out_pitch": -0.12,
        "x": "nan",
    }


def test_buffer_since_fields_limit_every_and_restart() -> None:
    buf = DebugBuffer(trace_max_rows=100)
    for i in range(10):
        buf.push_trace_line(f"t={10 + i * 0.1:.1f} a={i} b={i * 2}")
    out = buf.trace_since(10.45, ["a"], limit=100)
    assert [r["a"] for r in out["rows"]] == [5.0, 6.0, 7.0, 8.0, 9.0]
    assert set(out["rows"][0]) == {"t", "a"}
    assert out["newest_t"] == pytest.approx(10.9)
    assert len(buf.trace_since(None, None, limit=3)["rows"]) == 3
    assert [r["a"] for r in buf.trace_since(None, None, 100, every=5)["rows"]] == [
        0.0,
        5.0,
    ]
    buf.push_trace_line("t=0.2 a=99")  # mission restart: model time back to 0
    out = buf.trace_since(None, None, limit=100)
    assert [r["a"] for r in out["rows"]] == [99.0]
    assert out["mission_restarts_seen"] == 1
    buf.push_trace_line("no time here")
    assert buf.trace_since(None, None, 100)["held"] == 1


def test_collector_routes_debug_lines() -> None:
    buf = DebugBuffer()
    cache = TelemetryCache()
    server = CollectorServer(
        cache,
        WorldObjectsCache(),
        PetrovichIndicationCache(),
        PetrovichWheelCache(),
        debug_buffer=buf,
    )
    server._handle_line(json.dumps({"ft": "t=3.0 mode=active"}) + "\n")
    server._handle_line(json.dumps({"dbg_ack": "pulse taken"}) + "\n")
    assert buf.trace_since(None, None, 10)["rows"] == [{"t": 3.0, "mode": "active"}]
    assert buf.acks_since(0)[0]["text"] == "pulse taken"
    assert cache.latest() is None  # never a telemetry fallthrough


def test_collector_without_buffer_drops_debug_lines_quietly() -> None:
    cache = TelemetryCache()
    server = CollectorServer(
        cache, WorldObjectsCache(), PetrovichIndicationCache(), PetrovichWheelCache()
    )
    server._handle_line(json.dumps({"ft": "t=3.0"}) + "\n")
    assert cache.latest() is None


@pytest.fixture
def api() -> Iterator[tuple[TelemetryAPIServer, _RecordingSender, DebugBuffer]]:
    sender = _RecordingSender()
    buf = DebugBuffer()
    server = TelemetryAPIServer(
        TelemetryCache(),
        host="127.0.0.1",
        port=0,
        command_sender=sender,
        debug_buffer=buf,
    )
    server.open()
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield server, sender, buf
    finally:
        server.close()
        thread.join(timeout=5)


def _call(
    server: TelemetryAPIServer, path: str, body: object = None
) -> tuple[int, object]:
    url = f"http://127.0.0.1:{server.port}{path}"
    data = None if body is None else json.dumps(body).encode("utf-8")
    request = urllib.request.Request(
        url, data=data, method="GET" if body is None else "POST"
    )
    try:
        with urllib.request.urlopen(request) as resp:
            return resp.status, json.loads(resp.read())
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read())


def test_trace_and_acks_endpoints(
    api: tuple[TelemetryAPIServer, _RecordingSender, DebugBuffer],
) -> None:
    server, _, buf = api
    buf.push_trace_line("t=1.0 a=1 b=2")
    buf.push_trace_line("t=1.1 a=3 b=4")
    buf.push_ack("hello")
    status, body = _call(server, "/debug/trace?since=1.05&fields=b")
    assert status == 200
    assert body["rows"] == [{"t": 1.1, "b": 4.0}]  # type: ignore[index]
    assert _call(server, "/debug/trace?since=abc")[0] == 400
    assert _call(server, "/debug/trace?limit=0")[0] == 400
    status, body = _call(server, "/debug/acks?since=0")
    assert status == 200 and body["acks"][0]["text"] == "hello"  # type: ignore[index]
    assert _call(server, "/debug/nope")[0] == 404


def test_pulse_and_profile_endpoints(
    api: tuple[TelemetryAPIServer, _RecordingSender, DebugBuffer],
) -> None:
    server, sender, _ = api
    ok = {"axis": "collective", "offset": 0.1, "hold_s": 2, "min_agl_m": 150}
    assert _call(server, "/debug/pulse", ok)[0] == 200
    assert sender.sent[-1] == {
        "op": "debug_pulse",
        "axis": "collective",
        "offset": 0.1,
        "hold_s": 2.0,
        "min_agl_m": 150.0,
    }
    for bad in (
        {"axis": "yaw", "offset": 0.1, "hold_s": 2},
        {"axis": "pitch", "offset": 3, "hold_s": 2},
        {"axis": "pitch", "offset": True, "hold_s": 2},
        {"axis": "pitch", "offset": 0.1, "hold_s": 0},
        {"axis": "pitch", "offset": 0.1, "hold_s": 2, "min_agl_m": -1},
    ):
        assert _call(server, "/debug/pulse", bad)[0] == 400, bad
    assert (
        _call(server, "/debug/profile", {"key": "omega_heading", "value": 0.4})[0]
        == 200
    )
    assert sender.sent[-1] == {
        "op": "debug_profile",
        "key": "omega_heading",
        "value": 0.4,
    }
    assert _call(server, "/debug/profile", {"reset": True})[0] == 200
    assert sender.sent[-1] == {"op": "debug_profile", "reset": True}
    assert _call(server, "/debug/profile", {"key": "a b", "value": 1})[0] == 400
    assert _call(server, "/debug/profile", {"key": "x", "value": "1"})[0] == 400
    hold = {"axis": "collective", "value": -0.65, "hold_s": 12, "ramp_s": 1}
    assert _call(server, "/debug/hold", hold)[0] == 200
    assert sender.sent[-1] == {
        "op": "debug_hold",
        "axis": "collective",
        "value": -0.65,
        "hold_s": 12.0,
        "ramp_s": 1.0,
    }
    assert _call(server, "/debug/hold", {**hold, "value": 1.5})[0] == 400
    assert _call(server, "/debug/hold", {**hold, "ramp_s": 31})[0] == 400
    assert _call(server, "/debug/hold", {**hold, "release_s": 11})[0] == 400
    assert _call(server, "/debug/hold", {**hold, "release_s": 1.5})[0] == 200
    assert sender.sent[-1]["release_s"] == 1.5
    assert _call(server, "/debug/release", {})[0] == 200
    assert sender.sent[-1] == {"op": "debug_release"}
    sender.fail = True
    assert _call(server, "/debug/pulse", ok)[0] == 502


def test_debug_paths_absent_without_flag() -> None:
    server = TelemetryAPIServer(TelemetryCache(), host="127.0.0.1", port=0)
    server.open()
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        assert _call(server, "/debug/trace")[0] == 404
        assert _call(server, "/debug/pulse", {"axis": "pitch"})[0] == 404
    finally:
        server.close()
        thread.join(timeout=5)
