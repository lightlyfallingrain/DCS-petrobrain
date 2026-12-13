"""`waypoint_api` -- mission-interpreter's write route into
`belief.waypoints.WaypointList` (`plans/waypoints/plan.md`, Stage 1). The
listener runs on `port=0` against `urllib.request`, the same loopback style
`test_debug_api.py` uses, so no live DCS session or fixed port is needed."""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from collections.abc import Callable, Iterator
from contextlib import contextmanager

from belief.waypoints import WaypointList
from waypoint_api import WaypointApiServer


def _request(
    port: int,
    method: str,
    path: str,
    body: bytes | None = None,
    headers: dict[str, str] | None = None,
) -> tuple[int, object]:
    request = urllib.request.Request(
        f"http://127.0.0.1:{port}{path}",
        data=body,
        headers=headers or {},
        method=method,
    )
    try:
        with urllib.request.urlopen(request) as resp:
            return resp.status, json.loads(resp.read())
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read())


def _post(port: int, payload: object) -> tuple[int, object]:
    return _request(
        port,
        "POST",
        "/waypoints",
        body=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )


@contextmanager
def _running_server(
    waypoints: WaypointList,
    on_change: Callable[[str, int, int], None] | None = None,
) -> Iterator[WaypointApiServer]:
    server = WaypointApiServer(waypoints, host="127.0.0.1", port=0, on_change=on_change)
    server.open()
    try:
        yield server
    finally:
        server.close()


_TWO_POINTS: list[dict[str, object]] = [
    {"x": 10.0, "z": 20.0, "label": "start"},
    {"x": 40.0, "z": 50.0, "label": "target"},
]


def test_post_replaces_list() -> None:
    waypoints = WaypointList()
    with _running_server(waypoints) as server:
        status, body = _post(server.port, _TWO_POINTS)
    assert status == 200
    assert body == {"ok": True, "count": 2}
    assert waypoints.count() == 2
    point = waypoints.get(1)
    assert point is not None
    assert point.x == 40.0
    assert point.label == "target"


def test_delete_empties_list() -> None:
    waypoints = WaypointList()
    with _running_server(waypoints) as server:
        assert _post(server.port, _TWO_POINTS)[0] == 200
        status, body = _request(server.port, "DELETE", "/waypoints")
    assert status == 200
    assert body == {"ok": True, "count": 0}
    assert waypoints.count() == 0


def test_bad_json_is_400_and_list_unchanged() -> None:
    waypoints = WaypointList()
    with _running_server(waypoints) as server:
        assert _post(server.port, _TWO_POINTS)[0] == 200
        status, _ = _request(
            server.port,
            "POST",
            "/waypoints",
            body=b"{not json",
            headers={"Content-Type": "application/json"},
        )
    assert status == 400
    assert waypoints.count() == 2


def test_invalid_batch_is_400_and_list_unchanged() -> None:
    waypoints = WaypointList()
    with _running_server(waypoints) as server:
        assert _post(server.port, _TWO_POINTS)[0] == 200
        status, _ = _post(server.port, [{"x": "a", "z": 1}])
    assert status == 400
    assert waypoints.count() == 2


def test_oversize_body_is_413() -> None:
    waypoints = WaypointList()
    with _running_server(waypoints) as server:
        status, _ = _request(
            server.port,
            "POST",
            "/waypoints",
            body=b"[]",
            headers={
                "Content-Type": "application/json",
                "Content-Length": "1000001",
            },
        )
    assert status == 413
    assert waypoints.count() == 0


def test_unknown_path_is_404() -> None:
    waypoints = WaypointList()
    with _running_server(waypoints) as server:
        status, _ = _request(
            server.port,
            "POST",
            "/other",
            body=json.dumps(_TWO_POINTS).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
    assert status == 404
    assert waypoints.count() == 0


def test_on_change_called_with_op_generation_count() -> None:
    calls: list[tuple[str, int, int]] = []
    waypoints = WaypointList()
    with _running_server(
        waypoints, lambda op, gen, count: calls.append((op, gen, count))
    ) as server:
        assert _post(server.port, _TWO_POINTS)[0] == 200
        assert _request(server.port, "DELETE", "/waypoints")[0] == 200
    assert calls == [("set", 1, 2), ("delete", 2, 0)]


def test_on_change_exception_still_200() -> None:
    def boom(op: str, generation: int, count: int) -> None:
        raise RuntimeError(f"boom: {op}")

    waypoints = WaypointList()
    with _running_server(waypoints, boom) as server:
        status, body = _post(server.port, _TWO_POINTS)
    assert status == 200
    assert body == {"ok": True, "count": 2}
    assert waypoints.count() == 2
