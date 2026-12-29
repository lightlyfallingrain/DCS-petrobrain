"""Tests for `mission_reading_client.MissionInterpreterClient`.

Two small fake HTTP servers, built directly on `http.server` (module
independence -- no import of `mission-interpreter/`'s or
`aircraft-layer/`'s own server code), mirroring `tests/test_aircraft_
client.py`/`tests/test_brain_client.py`'s existing pattern: a fake MI
service (`GET /readings/{key}`, `PUT /missions/{key}`, `POST /missions/
{key}/start` and the other `POST` actions) and a fake collector (`GET /mission_start/miz?key=`), queried
through the real `AircraftLayerClient.get_mission_file`.

Every background-worker assertion polls `drain_results()` in a bounded
loop (`_wait_for`) rather than sleeping a fixed guess -- the client's own
`status_poll_interval_s` is set very short in these tests so that loop
resolves in well under a second."""

from __future__ import annotations

import json
import math
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Self
from urllib.parse import parse_qs, urlparse

from aircraft_client import AircraftLayerClient
from belief.briefing import RouteResultInput, StatusResultInput
from mission_reading_client import BingoResult, ClientResults, MissionInterpreterClient

_KEY = "a" * 64
_MIZ_BYTES = b"PK\x03\x04-fake-miz-bytes-"


class _FakeCollectorServer:
    """Stands in for aircraft-layer's `GET /mission_start/miz?key=` --
    serves `_MIZ_BYTES` for `_KEY`, `404` for anything else."""

    def __enter__(self) -> Self:
        class Handler(BaseHTTPRequestHandler):
            def do_GET(self) -> None:
                parsed = urlparse(self.path)
                key = parse_qs(parsed.query).get("key", [None])[0]
                if parsed.path == "/mission_start/miz" and key == _KEY:
                    self.send_response(200)
                    self.send_header("Content-Type", "application/zip")
                    self.send_header("Content-Length", str(len(_MIZ_BYTES)))
                    self.end_headers()
                    self.wfile.write(_MIZ_BYTES)
                else:
                    self.send_response(404)
                    self.end_headers()

            def log_message(self, format: str, *args: object) -> None:
                return

        self._httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self._thread = threading.Thread(target=self._httpd.serve_forever, daemon=True)
        self._thread.start()
        return self

    def __exit__(self, *exc: object) -> None:
        self._httpd.shutdown()
        self._httpd.server_close()
        self._thread.join(timeout=5)

    @property
    def base_url(self) -> str:
        return f"http://127.0.0.1:{self._httpd.server_address[1]}"


class _FakeMiServer:
    """Stands in for `mission-interpreter/src/service/server.py`.

    `readings_queue[key]` is a list of `{state, start_kind, route,
    reading, reason}` dicts, each `GET /readings/{key}` call popping the
    next one (sticking on the last once exhausted) -- deterministic
    scripting of a run's progress with no sleep-based racing. `put_bodies`
    records every `PUT /missions/{key}` request body received; `put_
    response` is what every `PUT` returns. `full_calls`/
    `cancel_calls` record every `POST` by key."""

    def __init__(self) -> None:
        self.readings_queue: dict[str, list[dict[str, Any]]] = {}
        self.put_bodies: list[bytes] = []
        self.put_response: dict[str, Any] = {
            "route": [{"index": 0, "x": 0.0, "y": 0.0, "place_name": None}],
            "start_kind": "cold",
        }
        self.full_calls: list[str] = []
        self.cancel_calls: list[str] = []
        # What `POST /missions/{key}/start` returns; `None` = 404 (no route
        # stored -- also what an MI without the route answers).
        self.start_response: dict[str, Any] | None = None
        self.start_calls: list[str] = []
        self.bingo: dict[str, int | None] = {}
        self.start_gate: threading.Event | None = None
        self.start_seen = threading.Event()
        # The areas document and the airborne POSTs, in order.
        self.areas_doc: dict[str, Any] = {"revision": 0, "edits": None}
        self.events: list[str] = []

    def _next_reading(self, key: str) -> dict[str, Any] | None:
        queue = self.readings_queue.get(key)
        if not queue:
            return None
        if len(queue) > 1:
            return queue.pop(0)
        return queue[0]

    def __enter__(self) -> Self:
        server = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self) -> None:
                parsed = urlparse(self.path)
                if parsed.path.endswith("/edits/areas"):
                    since = parse_qs(parsed.query).get("since", [None])[0]
                    server.events.append(f"get-areas since={since}")
                    doc = server.areas_doc
                    if since is not None and int(since) == doc["revision"]:
                        self._respond(200, {"revision": doc["revision"]})
                    else:
                        self._respond(200, doc)
                    return
                if "/bingo/" in parsed.path:
                    token = parsed.path.rsplit("/", 1)[-1]
                    if token in server.bingo:
                        self._respond(200, {"bingo_fuel_kg": server.bingo[token]})
                        return
                if not parsed.path.startswith("/readings/"):
                    self.send_response(404)
                    self.end_headers()
                    return
                key = parsed.path[len("/readings/") :]
                reading = server._next_reading(key)
                if reading is None:
                    self.send_response(404)
                    self.end_headers()
                    return
                self._respond(200, reading)

            def do_PUT(self) -> None:
                length = int(self.headers.get("Content-Length", "0") or "0")
                body = self.rfile.read(length) if length > 0 else b""
                server.put_bodies.append(body)
                self._respond(200, server.put_response)

            def do_POST(self) -> None:
                parsed = urlparse(self.path)
                if parsed.path.endswith("/start"):
                    key = parsed.path[len("/missions/") : -len("/start")]
                    server.start_calls.append(key)
                    start_response = server.start_response
                    server.start_seen.set()
                    if server.start_gate is not None:
                        server.start_gate.wait(2)
                    if start_response is None:
                        self.send_response(404)
                        self.end_headers()
                    else:
                        self._respond(200, start_response)
                elif parsed.path.endswith("/full"):
                    key = parsed.path[len("/readings/") : -len("/full")]
                    server.full_calls.append(key)
                    self._respond(200, {"state": "queued"})
                elif parsed.path.endswith("/airborne"):
                    server.events.append("airborne")
                    self._respond(200, {"ok": True})
                elif parsed.path.endswith("/cancel"):
                    key = parsed.path[len("/readings/") : -len("/cancel")]
                    server.cancel_calls.append(key)
                    self._respond(200, {"ok": True})
                else:
                    self.send_response(404)
                    self.end_headers()

            def _respond(self, status: int, body: object) -> None:
                payload = json.dumps(body).encode("utf-8")
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

            def log_message(self, format: str, *args: object) -> None:
                return

        self._httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self._thread = threading.Thread(target=self._httpd.serve_forever, daemon=True)
        self._thread.start()
        return self

    def __exit__(self, *exc: object) -> None:
        self._httpd.shutdown()
        self._httpd.server_close()
        self._thread.join(timeout=5)

    @property
    def base_url(self) -> str:
        return f"http://127.0.0.1:{self._httpd.server_address[1]}"


def _wait_for(predicate, timeout_s: float = 2.0, interval_s: float = 0.01):
    deadline = time.monotonic() + timeout_s
    last: Any = None
    while time.monotonic() < deadline:
        last = predicate()
        if last:
            return last
        time.sleep(interval_s)
    raise AssertionError(f"condition never became true within {timeout_s}s")


def _drain_route(client: MissionInterpreterClient) -> RouteResultInput | None:
    results: ClientResults = client.drain_results()
    return results.route


def _drain_status(client: MissionInterpreterClient) -> StatusResultInput | None:
    results: ClientResults = client.drain_results()
    return results.status


# --- ensure_route --------------------------------------------------------


def test_ensure_route_uses_stored_route_when_mi_already_has_one() -> None:
    """A mission MI already stores is started by key alone -- `POST
    .../start` answers the route, no `.miz` fetch, no `PUT`."""
    with _FakeMiServer() as mi, _FakeCollectorServer() as collector:
        mi.start_response = {
            "start_kind": "hot",
            "route": [{"index": 0, "x": 1.0, "y": 2.0, "place_name": None}],
            "radio_presets_hz": {
                "R-863": {
                    "0": 119_700_000,
                    "9": 119_700_000,
                    "01": 121_500_000,
                    "+2": 121_500_000,
                    "-2": 121_500_000,
                    "3": True,
                    "4": 0,
                    "5": -42,
                    "6": 121_500_000.0,
                    "7": "121500000",
                    "8": 2**53,
                },
                "R-828": "invalid table",
                "unknown": {"0": 125_000_000},
            },
        }
        client = MissionInterpreterClient(
            base_url=mi.base_url,
            aircraft_client=AircraftLayerClient(base_url=collector.base_url),
        )
        client.ensure_route(_KEY)
        result = _wait_for(lambda: _drain_route(client))
        assert result.key == _KEY
        assert result.start_kind == "hot"
        assert result.route == ((0, 1.0, 2.0),)
        assert result.error is None
        assert result.radio_presets_hz == (
            ("R-863", 0, 119_700_000),
            ("R-863", 9, 119_700_000),
        )
        # No .miz fetch/PUT was needed -- the stored route already existed.
        assert mi.put_bodies == []
        assert mi.start_calls == [_KEY]


def test_ensure_route_sends_the_start_even_when_a_reading_is_stored() -> None:
    """A stored reading (`GET /readings/{key}` 200) must not skip the
    mission-start call, or a restarted MI never learns the current
    mission. The start call goes out whatever the reading says."""
    with _FakeMiServer() as mi, _FakeCollectorServer() as collector:
        mi.readings_queue[_KEY] = [
            {
                "state": "done",
                "start_kind": "hot",
                "route": [{"index": 0, "x": 1.0, "y": 2.0, "place_name": None}],
                "reading": {},
                "reason": None,
            }
        ]
        mi.start_response = {
            "start_kind": "hot",
            "route": [{"index": 0, "x": 1.0, "y": 2.0, "place_name": None}],
        }
        client = MissionInterpreterClient(
            base_url=mi.base_url,
            aircraft_client=AircraftLayerClient(base_url=collector.base_url),
        )
        client.ensure_route(_KEY)
        result = _wait_for(lambda: _drain_route(client))
        assert result.error is None
        assert result.radio_presets_hz == ()
        assert mi.start_calls == [_KEY]
        assert mi.put_bodies == []


def test_ensure_route_fetches_miz_and_puts_when_no_route_stored() -> None:
    with _FakeMiServer() as mi, _FakeCollectorServer() as collector:
        mi.put_response["radio_presets_hz"] = {"R-828": {"0": 31_500_000}}
        client = MissionInterpreterClient(
            base_url=mi.base_url,
            aircraft_client=AircraftLayerClient(base_url=collector.base_url),
        )
        client.ensure_route(_KEY)
        result = _wait_for(lambda: _drain_route(client))
        assert result.key == _KEY
        assert result.start_kind == "cold"
        assert result.route == ((0, 0.0, 0.0),)
        assert result.radio_presets_hz == (("R-828", 0, 31_500_000),)
        # The start call came first, answered 404, then the PUT.
        assert mi.start_calls == [_KEY]
        assert mi.put_bodies == [_MIZ_BYTES]


def test_ensure_route_deposits_error_on_malformed_start_kind() -> None:
    with _FakeMiServer() as mi, _FakeCollectorServer() as collector:
        mi.put_response = {"route": [], "start_kind": "not-a-real-kind"}
        client = MissionInterpreterClient(
            base_url=mi.base_url,
            aircraft_client=AircraftLayerClient(base_url=collector.base_url),
        )
        client.ensure_route(_KEY)
        result = _wait_for(lambda: _drain_route(client))
        assert result.error is not None
        assert result.route is None


def test_ensure_route_deposits_error_on_non_finite_coordinate() -> None:
    """Root `CLAUDE.md` "Sane values, always" -- `json.loads` accepts the
    non-standard tokens, so a `NaN`/`Infinity` route point from the wire
    must still be rejected here, independent of MI's own server-side
    check."""
    with _FakeMiServer() as mi, _FakeCollectorServer() as collector:
        mi.put_response = {
            "route": [{"index": 0, "x": math.inf, "y": 0.0, "place_name": None}],
            "start_kind": "cold",
        }
        client = MissionInterpreterClient(
            base_url=mi.base_url,
            aircraft_client=AircraftLayerClient(base_url=collector.base_url),
        )
        client.ensure_route(_KEY)
        result = _wait_for(lambda: _drain_route(client))
        assert result.error is not None
        assert "non-finite" in result.error
        assert result.route is None


def test_ensure_route_deposits_error_when_miz_fetch_fails() -> None:
    with _FakeMiServer() as mi, _FakeCollectorServer() as collector:
        client = MissionInterpreterClient(
            base_url=mi.base_url,
            # A collector that has nothing cached for this key -- 404.
            aircraft_client=AircraftLayerClient(base_url=collector.base_url),
        )
        client.ensure_route("b" * 64)  # not _KEY -- the fake collector 404s
        result = _wait_for(lambda: _drain_route(client))
        assert result.error is not None
        assert result.route is None


def test_same_key_restart_waits_for_inflight_start_and_discards_old_result() -> None:
    with _FakeMiServer() as mi, _FakeCollectorServer() as collector:
        old_token, new_token = "a" * 32, "b" * 32
        mi.start_response = {
            "route": [],
            "start_kind": "air",
            "briefing_run_token": old_token,
        }
        mi.start_gate = threading.Event()
        client = MissionInterpreterClient(
            base_url=mi.base_url,
            aircraft_client=AircraftLayerClient(base_url=collector.base_url),
        )
        client.ensure_route(_KEY)
        assert mi.start_seen.wait(2)
        mi.start_response = {
            "route": [],
            "start_kind": "air",
            "briefing_run_token": new_token,
        }
        client.ensure_route(_KEY)
        mi.start_gate.set()
        result = _wait_for(lambda: _drain_route(client))
        assert result.run_token == new_token
        assert mi.start_calls == [_KEY, _KEY]
        mi.bingo[new_token] = 0
        client.fetch_bingo(_KEY, new_token, 0)
        assert _wait_for(lambda: client.drain_results().bingo) == BingoResult(
            _KEY, new_token, 0
        )


# --- request_full / drain_results status polling -------------------------


def test_request_full_polls_until_done_and_deposits_each_state() -> None:
    with _FakeMiServer() as mi, _FakeCollectorServer() as collector:
        # `drain_results` keeps only the latest status, so "done" is queued
        # only after "running" was drained; otherwise both can land between
        # two drains and "running" is never seen.
        mi.readings_queue[_KEY] = [
            {
                "state": "running",
                "start_kind": "cold",
                "route": [],
                "reading": None,
                "reason": None,
            },
        ]
        client = MissionInterpreterClient(
            base_url=mi.base_url,
            aircraft_client=AircraftLayerClient(base_url=collector.base_url),
            status_poll_interval_s=0.01,
        )
        client.request_full(_KEY)
        _wait_for(lambda: mi.full_calls)
        assert mi.full_calls == [_KEY]

        seen_states: list[str] = []

        def _collect_until(state: str) -> bool:
            status = _drain_status(client)
            if status is not None:
                seen_states.append(status.state)
            return seen_states[-1:] == [state]

        _wait_for(lambda: _collect_until("running"))
        mi.readings_queue[_KEY].append(
            {
                "state": "done",
                "start_kind": "cold",
                "route": [],
                "reading": {"theatre": {"value": "Syria"}},
                "reason": None,
            }
        )
        _wait_for(lambda: _collect_until("done"))
        assert seen_states[0] == "running"
        assert seen_states[-1] == "done"


def test_request_full_is_a_noop_while_already_in_flight_for_the_same_key() -> None:
    with _FakeMiServer() as mi, _FakeCollectorServer() as collector:
        mi.readings_queue[_KEY] = [
            {
                "state": "running",
                "start_kind": "cold",
                "route": [],
                "reading": None,
                "reason": None,
            }
        ]
        client = MissionInterpreterClient(
            base_url=mi.base_url,
            aircraft_client=AircraftLayerClient(base_url=collector.base_url),
            status_poll_interval_s=0.01,
        )
        client.request_full(_KEY)
        _wait_for(lambda: mi.full_calls)
        client.request_full(_KEY)
        time.sleep(0.05)
        assert mi.full_calls == [_KEY]
        client.cancel(_KEY)


_PICTURE = {
    "frontlines": [
        {"points": [[0, 0], [10_000, 0]], "friendly_side": "left", "text": "f"}
    ],
    "areas": [],
}


def test_fetch_areas_deposits_the_parsed_picture_only_when_newer() -> None:
    with _FakeMiServer() as mi, _FakeCollectorServer() as collector:
        client = MissionInterpreterClient(
            base_url=mi.base_url,
            aircraft_client=AircraftLayerClient(base_url=collector.base_url),
        )
        mi.areas_doc = {"revision": 2, "edits": {"picture": _PICTURE}}
        client.fetch_areas(_KEY, 0)
        _wait_for(
            lambda: (
                client._areas_worker is not None and not client._areas_worker.is_alive()
            )
        )
        areas = client.drain_results().areas
        assert areas is not None and areas.revision == 2
        assert len(areas.picture.frontlines) == 1

        client.fetch_areas(_KEY, 2)  # unchanged: nothing deposited
        _wait_for(lambda: not client._areas_worker.is_alive())
        assert client.drain_results().areas is None


def test_a_non_finite_picture_is_refused_not_deposited() -> None:
    with _FakeMiServer() as mi, _FakeCollectorServer() as collector:
        client = MissionInterpreterClient(
            base_url=mi.base_url,
            aircraft_client=AircraftLayerClient(base_url=collector.base_url),
        )
        bad = {
            "frontlines": [],
            "areas": [{"kind": "enemy", "outline": [[0, 0], [1, 1e400], [2, 2]]}],
        }
        mi.areas_doc = {"revision": 1, "edits": {"picture": bad}}
        client.fetch_areas(_KEY, 0)
        _wait_for(
            lambda: (
                client._areas_worker is not None and not client._areas_worker.is_alive()
            )
        )
        assert client.drain_results().areas is None


def test_mark_airborne_posts_first_then_fetches_the_last_areas() -> None:
    with _FakeMiServer() as mi, _FakeCollectorServer() as collector:
        client = MissionInterpreterClient(
            base_url=mi.base_url,
            aircraft_client=AircraftLayerClient(base_url=collector.base_url),
        )
        mi.areas_doc = {"revision": 5, "edits": {"picture": _PICTURE}}
        client.mark_airborne(_KEY, 3)
        _wait_for(
            lambda: (
                client._areas_worker is not None and not client._areas_worker.is_alive()
            )
        )
        assert mi.events == ["airborne", "get-areas since=3"]
        areas = client.drain_results().areas
        assert areas is not None and areas.revision == 5


def test_cancel_stops_polling_and_posts_cancel_even_with_no_local_worker() -> None:
    with _FakeMiServer() as mi, _FakeCollectorServer() as collector:
        client = MissionInterpreterClient(
            base_url=mi.base_url,
            aircraft_client=AircraftLayerClient(base_url=collector.base_url),
        )
        # No `request_full` ever called for this key -- `cancel` must
        # still fire the POST (MI's own no-op-on-unknown-key posture).
        client.cancel(_KEY)
        _wait_for(lambda: mi.cancel_calls)
        assert mi.cancel_calls == [_KEY]


def test_request_full_with_a_different_key_abandons_the_old_generation() -> None:
    other_key = "b" * 64
    with _FakeMiServer() as mi, _FakeCollectorServer() as collector:
        mi.readings_queue[_KEY] = [
            {
                "state": "running",
                "start_kind": "cold",
                "route": [],
                "reading": None,
                "reason": None,
            }
        ]
        mi.readings_queue[other_key] = [
            {
                "state": "done",
                "start_kind": "cold",
                "route": [],
                "reading": {"theatre": {"value": "Syria"}},
                "reason": None,
            }
        ]
        client = MissionInterpreterClient(
            base_url=mi.base_url,
            aircraft_client=AircraftLayerClient(base_url=collector.base_url),
            status_poll_interval_s=0.01,
        )
        client.request_full(_KEY)
        _wait_for(lambda: mi.full_calls)
        client.request_full(other_key)

        def _other_done() -> bool:
            status = _drain_status(client)
            return (
                status is not None
                and status.key == other_key
                and status.state == "done"
            )

        _wait_for(_other_done)
        assert other_key in mi.full_calls
