"""`service.chart_route_sender` (`plans/mi-b10-draw-route/plan.md`) -- DCS
World video game add-on. `rows_to_marks` mapping, and `draw_route` against a
recording loopback server on port 0 standing in for the raster chart viewer's
HQ-sheet API."""

from __future__ import annotations

import json
import socket
import threading
from collections.abc import Iterator
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from service.chart_route_sender import (
    COLOR,
    LINE_WIDTH_M,
    SHEET_NAME,
    WAYPOINT_RADIUS_M,
    ChartRouteError,
    chart_mission_key,
    draw_route,
    rows_to_marks,
)
from service.nav_edit import NavEditRow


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


# -- rows_to_marks -------------------------------------------------------


def test_marks_are_one_circle_per_row_then_one_line_in_row_order() -> None:
    marks = rows_to_marks([_row(0, 10.0, 20.0), _row(1, 30.0, 40.0), _row(2, 5.0, 6.0)])
    circles = [m for m in marks if m["kind"] == "circle"]
    lines = [m for m in marks if m["kind"] == "polyline"]
    assert [c["at"] for c in circles] == [[10.0, 20.0], [30.0, 40.0], [5.0, 6.0]]
    assert len(lines) == 1
    assert lines[0]["points"] == [[10.0, 20.0], [30.0, 40.0], [5.0, 6.0]]
    for mark in marks:
        assert mark["color"] == COLOR == "black"
        assert mark["width_m"] == LINE_WIDTH_M
    assert all(c["radius_m"] == WAYPOINT_RADIUS_M == 600.0 for c in circles)


def test_single_waypoint_is_a_circle_and_no_line() -> None:
    marks = rows_to_marks([_row(0, 1.0, 2.0)])
    assert [m["kind"] for m in marks] == ["circle"]


def test_unresolved_row_refuses_the_whole_route() -> None:
    with pytest.raises(ValueError, match="waypoint 1 is not resolved: bad MGRS"):
        rows_to_marks([_row(0, 1.0, 2.0), _row(1, None, None, error="bad MGRS")])


@pytest.mark.parametrize("bad", [float("nan"), float("inf"), float("-inf")])
def test_non_finite_position_refuses_the_whole_route(bad: float) -> None:
    with pytest.raises(ValueError, match="waypoint 1 has a non-finite position"):
        rows_to_marks([_row(0, 1.0, 2.0), _row(1, bad, 2.0)])


def test_chart_mission_key_is_first_twelve_hex() -> None:
    assert chart_mission_key("0123456789ab" + "f" * 52) == "0123456789ab"


# -- draw_route against a fake viewer -------------------------------------


@dataclass
class _FakeViewer:
    url: str = ""
    requests: list[tuple[str, str, object]] = field(default_factory=list)
    marks_status: int = 200
    marks_reply: object = field(default_factory=lambda: {"marks_total": 1})


@pytest.fixture
def fake_viewer() -> Iterator[_FakeViewer]:
    fake = _FakeViewer()

    class Handler(BaseHTTPRequestHandler):
        def _reply(self, status: int, body: object) -> None:
            payload = json.dumps(body).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def _body(self) -> object:
            length = int(self.headers.get("Content-Length", "0"))
            return json.loads(self.rfile.read(length)) if length else None

        def do_POST(self) -> None:
            body = self._body()
            fake.requests.append(("POST", self.path, body))
            if self.path.endswith("/sheets"):
                self._reply(201, {"sheet_id": "s1", "state": "draft", "fit": {}})
            elif self.path.endswith("/marks"):
                self._reply(fake.marks_status, fake.marks_reply)
            else:
                self._reply(200, {"state": "published"})

        def do_DELETE(self) -> None:
            fake.requests.append(("DELETE", self.path, None))
            self._reply(200, {"deleted": True})

        def log_message(self, format: str, *args: object) -> None:
            return

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    fake.url = f"http://127.0.0.1:{server.server_address[1]}/"
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield fake
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


def test_draw_route_creates_adds_marks_and_publishes(fake_viewer: _FakeViewer) -> None:
    marks = rows_to_marks([_row(0, 10.0, 20.0), _row(1, 30.0, 40.0)])
    sheet_id = draw_route(fake_viewer.url, "0123456789ab", "Syria", marks)
    assert sheet_id == "s1"
    assert [(m, p) for m, p, _ in fake_viewer.requests] == [
        ("POST", "/api/v1/missions/0123456789ab/sheets"),
        ("POST", "/api/v1/sheets/s1/marks"),
        ("POST", "/api/v1/sheets/s1/publish"),
    ]
    assert fake_viewer.requests[0][2] == {"name": SHEET_NAME, "terrain": "Syria"}
    assert fake_viewer.requests[1][2] == {"marks": marks}


def test_refused_marks_delete_the_draft_and_relay_the_reason(
    fake_viewer: _FakeViewer,
) -> None:
    fake_viewer.marks_status = 422
    fake_viewer.marks_reply = {"error": "invalid_mark", "reason": "off_chart"}
    with pytest.raises(ChartRouteError, match="422 invalid_mark: off_chart"):
        draw_route(fake_viewer.url, "0123456789ab", "Syria", [])
    assert ("DELETE", "/api/v1/sheets/s1", None) in fake_viewer.requests
    assert not any(p.endswith("/publish") for _, p, _ in fake_viewer.requests)


def test_unreachable_viewer_is_a_chart_route_error() -> None:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        url = f"http://127.0.0.1:{sock.getsockname()[1]}"
    with pytest.raises(ChartRouteError, match="failed"):
        draw_route(url, "0123456789ab", "Syria", [], timeout_s=1.0)
