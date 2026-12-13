"""`service.waypoint_sender` (`plans/waypoints/plan.md` Stage 2) -- DCS World
video game add-on. `rows_to_wire` mapping, and `send_waypoints` against a
recording loopback server on port 0 standing in for body-layer."""

from __future__ import annotations

import json
import socket
import threading
from collections.abc import Iterator
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from service.nav_edit import NavEditRow
from service.waypoint_sender import WaypointSendError, rows_to_wire, send_waypoints


def _row(
    index: int, x: float | None, y: float | None, error: str | None = None
) -> NavEditRow:
    return NavEditRow(
        index=index,
        place_name=f"P{index}",
        true_bearing_deg=None,
        distance_m=None,
        mgrs=None,
        error=error,
        x=x,
        y=y,
    )


@dataclass
class _FakeBodyLayer:
    url: str
    requests: list[tuple[str, str, object]] = field(default_factory=list)
    post_status: int = 200
    post_reply: object = None


@pytest.fixture
def fake_body_layer() -> Iterator[_FakeBodyLayer]:
    fake = _FakeBodyLayer(url="")

    class Handler(BaseHTTPRequestHandler):
        def _reply(self, status: int, body: object) -> None:
            payload = json.dumps(body).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def do_DELETE(self) -> None:
            fake.requests.append(("DELETE", self.path, None))
            self._reply(200, {"ok": True, "count": 0})

        def do_POST(self) -> None:
            length = int(self.headers.get("Content-Length", "0"))
            body = json.loads(self.rfile.read(length))
            fake.requests.append(("POST", self.path, body))
            reply = fake.post_reply
            if reply is None:
                reply = {"ok": True, "count": len(body)}
            self._reply(fake.post_status, reply)

        def log_message(self, format: str, *args: object) -> None:
            return

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    fake.url = f"http://127.0.0.1:{server.server_address[1]}/"
    try:
        yield fake
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


def _closed_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def test_rows_to_wire_maps_y_to_z_and_nulls() -> None:
    wire = rows_to_wire([_row(0, 10.0, 20.0), _row(1, 30.0, 40.0)])
    assert wire == [
        {
            "x": 10.0,
            "z": 20.0,
            "label": "P0",
            "altitude_m": None,
            "altitude_ref": None,
            "speed_mps": None,
            "tot": None,
            "notes": None,
            "action": None,
        },
        {
            "x": 30.0,
            "z": 40.0,
            "label": "P1",
            "altitude_m": None,
            "altitude_ref": None,
            "speed_mps": None,
            "tot": None,
            "notes": None,
            "action": None,
        },
    ]


def test_rows_to_wire_refuses_error_row() -> None:
    with pytest.raises(ValueError, match="waypoint 1 is not resolved: bad mgrs"):
        rows_to_wire([_row(0, 1.0, 2.0), _row(1, None, None, error="bad mgrs")])


def test_rows_to_wire_refuses_missing_position() -> None:
    with pytest.raises(ValueError, match="waypoint 0 is not resolved"):
        rows_to_wire([_row(0, None, None)])


def test_send_deletes_then_posts(fake_body_layer: _FakeBodyLayer) -> None:
    wire = rows_to_wire([_row(0, 10.0, 20.0), _row(1, 30.0, 40.0)])
    count = send_waypoints(fake_body_layer.url, wire)
    assert count == 2
    assert [(m, p) for m, p, _ in fake_body_layer.requests] == [
        ("DELETE", "/waypoints"),
        ("POST", "/waypoints"),
    ]
    assert fake_body_layer.requests[1][2] == wire


def test_send_non_200_raises(fake_body_layer: _FakeBodyLayer) -> None:
    fake_body_layer.post_status = 400
    fake_body_layer.post_reply = {"error": "bad batch"}
    with pytest.raises(WaypointSendError, match="answered 400"):
        send_waypoints(fake_body_layer.url, [])


def test_send_unconfirmed_reply_raises(fake_body_layer: _FakeBodyLayer) -> None:
    fake_body_layer.post_reply = {"ok": False}
    with pytest.raises(WaypointSendError, match="did not confirm"):
        send_waypoints(fake_body_layer.url, [])


def test_send_unreachable_raises() -> None:
    with pytest.raises(WaypointSendError):
        send_waypoints(f"http://127.0.0.1:{_closed_port()}", [], timeout_s=1.0)
