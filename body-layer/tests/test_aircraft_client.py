"""Tests for `aircraft_client.AircraftLayerClient`.

Exercised against a real loopback `http.server` instance rather than a
mocked `urllib`, mirroring `aircraft-layer/tests/test_api.py`'s own pattern
-- cheap to spin up and catches real wire-format mismatches a mock would
paper over.
"""

from __future__ import annotations

import contextlib
import json
import threading
import time
import urllib.request
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

import aircraft_client
from aircraft_client import (
    AircraftLayerClient,
    AircraftLayerError,
    MissionFileNotFound,
    MissionFileStale,
)

_TELEMETRY_BODY = {"dcs_model_time_s": 123.5, "position_x_m": 1.0}
_WORLD_OBJECTS_BODY = {"dcs_model_time_s": 123.5, "objects": []}
_PETROVICH_INDICATION_BODY = {
    "dcs_model_time_s": 123.5,
    "received_wall_clock_s": 1000.0,
    "fields": {"middle_list_text": "Ural truck"},
}
_PETROVICH_WHEEL_BODY = {
    "dcs_model_time_s": 123.5,
    "received_wall_clock_s": 1000.0,
    "fields": {"state": "SEARCHING"},
}
_SPU8_STATE_BODY = {
    "t": 123.5,
    "received_wall_clock_s": 1000.0,
    "net1": 1.0,
    "ics_power": 1.0,
    "vol": 0.8,
    "net1_on": True,
    "ics_power_on": True,
    "gate_open": True,
}


_WATCHED_ARGS_BODY = {
    "t": 123.5,
    "received_wall_clock_s": 1000.0,
    "watch_id": "abc123",
    "args": {"886": 1.0},
}

_PAYLOAD_BODY = {
    "t": 123.5,
    "received_wall_clock_s": 1000.0,
    "current_station": 1,
    "stations": [
        {"index": 1, "name": "9M114", "count": 4, "container": False},
    ],
}

_PTT_STATE_BODY = {
    "t": 123.5,
    "received_wall_clock_s": 1000.0,
    "raw": 0.5,
    "intercom": True,
    "radio": False,
    "last_seat": "pilot",
}

_AI_PILOT_WHEEL_BODY = {
    "t": 123.5,
    "received_wall_clock_s": 1000.0,
    "apw_parked_active": True,
    "apw_mode_text": "FLT",
    "apw_course_text": "71",
    "apw_alt_text": "196",
    "apw_alt_add_text": "R",
    "apw_speed_text": "60",
    "apw_last_press": "altitude_nudge_up",
}


def _make_handler(
    triggered_searches: list[str] | None = None,
    watch_args_calls: list[tuple[str, list[int]]] | None = None,
    read_args_response: object | None = None,
    read_args_status: int = 200,
    probe_points_calls: list[tuple[int, list[list[int]]]] | None = None,
    ai_pilot_goal_calls: list[dict[str, object]] | None = None,
    reset_calls: list[int] | None = None,
) -> type[BaseHTTPRequestHandler]:
    if triggered_searches is None:
        triggered_searches = []
    if watch_args_calls is None:
        watch_args_calls = []
    if probe_points_calls is None:
        probe_points_calls = []
    if ai_pilot_goal_calls is None:
        ai_pilot_goal_calls = []
    if reset_calls is None:
        reset_calls = []

    class _Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            if self.path == "/telemetry/latest":
                self._respond(200, _TELEMETRY_BODY)
            elif self.path == "/world_objects/latest":
                self._respond(200, _WORLD_OBJECTS_BODY)
            elif self.path == "/petrovich_indication/latest":
                self._respond(200, _PETROVICH_INDICATION_BODY)
            elif self.path == "/petrovich_wheel/latest":
                self._respond(200, _PETROVICH_WHEEL_BODY)
            elif self.path == "/spu8/state":
                self._respond(200, _SPU8_STATE_BODY)
            elif self.path == "/watched_args/latest":
                self._respond(200, _WATCHED_ARGS_BODY)
            elif self.path == "/payload/latest":
                self._respond(200, _PAYLOAD_BODY)
            elif self.path == "/ai_pilot_wheel/latest":
                self._respond(200, _AI_PILOT_WHEEL_BODY)
            elif self.path == "/ptt/state":
                self._respond(200, _PTT_STATE_BODY)
            elif self.path == "/telemetry/empty":
                self._respond(200, None)
            elif self.path == "/not-json":
                payload = b"not json"
                self.send_response(200)
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)
            else:
                self._respond(404, {"error": "not found"})

        def do_POST(self) -> None:
            if self.path == "/command/petrovich_search":
                length = int(self.headers.get("Content-Length", "0") or "0")
                body = json.loads(self.rfile.read(length))
                triggered_searches.append(body["mode"])
                self._respond(200, {"ok": True})
            elif self.path == "/command/watch_args":
                length = int(self.headers.get("Content-Length", "0") or "0")
                body = json.loads(self.rfile.read(length))
                watch_args_calls.append((body["watch_id"], body["args"]))
                self._respond(200, {"ok": True})
            elif self.path == "/query/read_args":
                self._respond(
                    read_args_status,
                    read_args_response
                    if read_args_response is not None
                    else {"t": 5.0, "values": {}},
                )
            elif self.path == "/command/probe_points":
                length = int(self.headers.get("Content-Length", "0") or "0")
                body = json.loads(self.rfile.read(length))
                probe_points_calls.append((body["seq"], body["points"]))
                self._respond(200, {"ok": True})
            elif self.path == "/command/ai_pilot_goal":
                length = int(self.headers.get("Content-Length", "0") or "0")
                body = json.loads(self.rfile.read(length))
                ai_pilot_goal_calls.append(body)
                self._respond(200, {"ok": True})
            elif self.path == "/command/reset":
                length = int(self.headers.get("Content-Length", "0") or "0")
                body = json.loads(self.rfile.read(length))
                reset_calls.append(body["epoch"])
                self._respond(200, {"ok": True})
            else:
                self._respond(404, {"error": "not found"})

        def _respond(self, status: int, body: object) -> None:
            payload = json.dumps(body).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def log_message(self, format: str, *args: object) -> None:
            pass

    return _Handler


@pytest.fixture
def server_url() -> Iterator[str]:
    httpd = HTTPServer(("127.0.0.1", 0), _make_handler())
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{httpd.server_port}"
    finally:
        httpd.shutdown()
        httpd.server_close()
        thread.join(timeout=5)


@pytest.fixture
def server_url_with_triggered_searches() -> Iterator[tuple[str, list[str]]]:
    triggered_searches: list[str] = []
    httpd = HTTPServer(("127.0.0.1", 0), _make_handler(triggered_searches))
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{httpd.server_port}", triggered_searches
    finally:
        httpd.shutdown()
        httpd.server_close()
        thread.join(timeout=5)


@pytest.fixture
def server_url_with_reset_calls() -> Iterator[tuple[str, list[int]]]:
    reset_calls: list[int] = []
    httpd = HTTPServer(("127.0.0.1", 0), _make_handler(reset_calls=reset_calls))
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{httpd.server_port}", reset_calls
    finally:
        httpd.shutdown()
        httpd.server_close()
        thread.join(timeout=5)


def test_write_reset_posts_to_command_endpoint(
    server_url_with_reset_calls: tuple[str, list[int]],
) -> None:
    """`write_reset`'s own pure-pass-through posture, mirroring
    `write_ai_pilot_goal`'s own test."""
    url, reset_calls = server_url_with_reset_calls
    client = AircraftLayerClient(base_url=url)
    client.write_reset(1234)
    assert reset_calls == [1234]


def test_write_reset_raises_on_unreachable_host() -> None:
    client = AircraftLayerClient(base_url="http://127.0.0.1:1")
    with pytest.raises(AircraftLayerError):
        client.write_reset(1)


def test_get_telemetry_latest_returns_parsed_dict(server_url: str) -> None:
    client = AircraftLayerClient(base_url=server_url)

    result = client.get_telemetry_latest()

    assert result == _TELEMETRY_BODY


def test_get_world_objects_latest_returns_parsed_dict(server_url: str) -> None:
    client = AircraftLayerClient(base_url=server_url)

    result = client.get_world_objects_latest()

    assert result == _WORLD_OBJECTS_BODY


def test_get_petrovich_indication_latest_returns_parsed_dict(server_url: str) -> None:
    client = AircraftLayerClient(base_url=server_url)

    result = client.get_petrovich_indication_latest()

    assert result == _PETROVICH_INDICATION_BODY


def test_get_telemetry_latest_returns_none_when_empty(server_url: str) -> None:
    client = AircraftLayerClient(base_url=f"{server_url}")

    # Point the client at a URL whose path always answers null, by hitting
    # the dedicated empty-cache path this fake server exposes.
    result = client._get_json("/telemetry/empty")

    assert result is None


def test_get_telemetry_latest_raises_on_unreachable_host() -> None:
    client = AircraftLayerClient(base_url="http://127.0.0.1:1", timeout_s=0.5)

    with pytest.raises(AircraftLayerError):
        client.get_telemetry_latest()


def test_get_json_raises_on_invalid_json_body(server_url: str) -> None:
    client = AircraftLayerClient(base_url=server_url)

    with pytest.raises(AircraftLayerError):
        client._get_json("/not-json")


def test_get_petrovich_wheel_latest_returns_parsed_dict(server_url: str) -> None:
    client = AircraftLayerClient(base_url=server_url)

    result = client.get_petrovich_wheel_latest()

    assert result == _PETROVICH_WHEEL_BODY


def test_trigger_petrovich_search_posts_to_command_endpoint(
    server_url_with_triggered_searches: tuple[str, list[str]],
) -> None:
    server_url, triggered_searches = server_url_with_triggered_searches
    client = AircraftLayerClient(base_url=server_url)

    client.trigger_petrovich_search("forward")

    assert triggered_searches == ["forward"]


def test_trigger_petrovich_search_raises_on_unreachable_host() -> None:
    client = AircraftLayerClient(base_url="http://127.0.0.1:1", timeout_s=0.5)

    with pytest.raises(AircraftLayerError):
        client.trigger_petrovich_search("boresight")


def test_get_spu8_state_latest_returns_parsed_dict(server_url: str) -> None:
    client = AircraftLayerClient(base_url=server_url)

    result = client.get_spu8_state_latest()

    assert result == _SPU8_STATE_BODY


def test_get_spu8_state_latest_raises_on_unreachable_host() -> None:
    client = AircraftLayerClient(base_url="http://127.0.0.1:1", timeout_s=0.5)

    with pytest.raises(AircraftLayerError):
        client.get_spu8_state_latest()


def test_get_ptt_state_latest_returns_parsed_dict(server_url: str) -> None:
    client = AircraftLayerClient(base_url=server_url)

    result = client.get_ptt_state_latest()

    assert result == _PTT_STATE_BODY


def test_get_ptt_state_latest_raises_on_unreachable_host() -> None:
    client = AircraftLayerClient(base_url="http://127.0.0.1:1", timeout_s=0.5)

    with pytest.raises(AircraftLayerError):
        client.get_ptt_state_latest()


def test_get_watched_args_latest_returns_parsed_dict(server_url: str) -> None:
    client = AircraftLayerClient(base_url=server_url)

    result = client.get_watched_args_latest()

    assert result == _WATCHED_ARGS_BODY


def test_get_payload_latest_returns_parsed_dict(server_url: str) -> None:
    client = AircraftLayerClient(base_url=server_url)

    result = client.get_payload_latest()

    assert result == _PAYLOAD_BODY


def test_get_payload_latest_raises_on_unreachable_host() -> None:
    client = AircraftLayerClient(base_url="http://127.0.0.1:1", timeout_s=0.5)

    with pytest.raises(AircraftLayerError):
        client.get_payload_latest()


def test_get_ai_pilot_wheel_latest_returns_parsed_dict(server_url: str) -> None:
    client = AircraftLayerClient(base_url=server_url)

    result = client.get_ai_pilot_wheel_latest()

    assert result == _AI_PILOT_WHEEL_BODY


def test_get_ai_pilot_wheel_latest_raises_on_unreachable_host() -> None:
    client = AircraftLayerClient(base_url="http://127.0.0.1:1", timeout_s=0.5)

    with pytest.raises(AircraftLayerError):
        client.get_ai_pilot_wheel_latest()


@pytest.fixture
def server_url_with_watch_args_calls() -> Iterator[
    tuple[str, list[tuple[str, list[int]]]]
]:
    calls: list[tuple[str, list[int]]] = []
    httpd = HTTPServer(("127.0.0.1", 0), _make_handler(watch_args_calls=calls))
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{httpd.server_port}", calls
    finally:
        httpd.shutdown()
        httpd.server_close()
        thread.join(timeout=5)


def test_set_watch_args_posts_to_command_endpoint(
    server_url_with_watch_args_calls: tuple[str, list[tuple[str, list[int]]]],
) -> None:
    url, calls = server_url_with_watch_args_calls
    client = AircraftLayerClient(base_url=url)

    client.set_watch_args("abc123", [886, 898, 960])

    assert calls == [("abc123", [886, 898, 960])]


def test_set_watch_args_raises_on_unreachable_host() -> None:
    client = AircraftLayerClient(base_url="http://127.0.0.1:1", timeout_s=0.5)

    with pytest.raises(AircraftLayerError):
        client.set_watch_args("abc", [886])


@pytest.fixture
def server_url_with_ai_pilot_goal_calls() -> Iterator[
    tuple[str, list[dict[str, object]]]
]:
    calls: list[dict[str, object]] = []
    httpd = HTTPServer(("127.0.0.1", 0), _make_handler(ai_pilot_goal_calls=calls))
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{httpd.server_port}", calls
    finally:
        httpd.shutdown()
        httpd.server_close()
        thread.join(timeout=5)


def test_write_ai_pilot_goal_posts_to_command_endpoint(
    server_url_with_ai_pilot_goal_calls: tuple[str, list[dict[str, object]]],
) -> None:
    url, calls = server_url_with_ai_pilot_goal_calls
    client = AircraftLayerClient(base_url=url)

    client.write_ai_pilot_goal(1, "heading", 90.0, None, None, None, None)

    assert calls == [
        {
            "goal_seq": 1,
            "param": "heading",
            "heading_target_deg": 90.0,
            "altitude_target_m": None,
            "altitude_target_ref": None,
            "speed_target_kmh": None,
            "hvrt_direction": None,
            "hvrt_step": None,
            "cbtm_action": None,
            "cbtm_seq": None,
            "wake": False,
        }
    ]


def test_write_ai_pilot_goal_with_hvrt_step_posts_it(
    server_url_with_ai_pilot_goal_calls: tuple[str, list[dict[str, object]]],
) -> None:
    url, calls = server_url_with_ai_pilot_goal_calls
    client = AircraftLayerClient(base_url=url)

    client.write_ai_pilot_goal(2, None, None, None, None, None, None, "up")

    assert calls[0]["hvrt_step"] == "up"


def test_write_ai_pilot_goal_wake_true_posts_it(
    server_url_with_ai_pilot_goal_calls: tuple[str, list[dict[str, object]]],
) -> None:
    """The recovery-only wake flag rides the same message, defaulting to
    `False` (asserted above) and posting `True` only when the caller
    passes it."""
    url, calls = server_url_with_ai_pilot_goal_calls
    client = AircraftLayerClient(base_url=url)

    client.write_ai_pilot_goal(
        3, "altitude", None, 300.0, "barometric", None, None, wake=True
    )

    assert calls[0]["wake"] is True


def test_write_ai_pilot_goal_raises_on_unreachable_host() -> None:
    client = AircraftLayerClient(base_url="http://127.0.0.1:1", timeout_s=0.5)

    with pytest.raises(AircraftLayerError):
        client.write_ai_pilot_goal(1, "heading", 90.0, None, None, None, None)


@contextlib.contextmanager
def _read_args_server(response: object, status: int = 200) -> Iterator[str]:
    httpd = HTTPServer(
        ("127.0.0.1", 0),
        _make_handler(read_args_response=response, read_args_status=status),
    )
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{httpd.server_port}"
    finally:
        httpd.shutdown()
        httpd.server_close()
        thread.join(timeout=5)


def test_read_args_returns_validated_values() -> None:
    with _read_args_server({"t": 12.5, "values": {"773": 1.0, "761": 0.0}}) as url:
        client = AircraftLayerClient(base_url=url)
        result = client.read_args([773, 761])
        assert result == {"773": 1.0, "761": 0.0}


def test_read_args_raises_on_unreachable_host() -> None:
    client = AircraftLayerClient(base_url="http://127.0.0.1:1", timeout_s=0.5)

    with pytest.raises(AircraftLayerError):
        client.read_args([886])


@pytest.mark.parametrize(
    "bad_values",
    [
        {"886": float("nan")},
        {"886": float("inf")},
        {"886": True},
        {"abc": 1.0},
        {"-1": 1.0},
        {"4096": 1.0},
        {"898": 1.0},  # not one of the args requested ([886])
    ],
)
def test_read_args_rejects_a_malformed_response(bad_values: dict[str, object]) -> None:
    """*Mutation*: drop `math.isfinite` and a NaN value would reach the
    caller rather than raising -- `belief.effector_engine`'s own `_matches`
    would then read a NaN as "differs" and write on it."""
    with _read_args_server({"t": 1.0, "values": bad_values}) as url:
        client = AircraftLayerClient(base_url=url)
        with pytest.raises(AircraftLayerError):
            client.read_args([886])


def test_read_args_65_keys_is_rejected() -> None:
    values = {str(n): 0.0 for n in range(65)}
    with _read_args_server({"t": 1.0, "values": values}) as url:
        client = AircraftLayerClient(base_url=url)
        with pytest.raises(AircraftLayerError):
            client.read_args(list(range(65)))


def test_read_args_values_not_an_object_is_rejected() -> None:
    with _read_args_server({"t": 1.0, "values": [1, 2]}) as url:
        client = AircraftLayerClient(base_url=url)
        with pytest.raises(AircraftLayerError):
            client.read_args([886])


def test_read_args_504_raises() -> None:
    with _read_args_server({"error": "timeout"}, status=504) as url:
        client = AircraftLayerClient(base_url=url)
        with pytest.raises(AircraftLayerError):
            client.read_args([886])


# --- post_probe_points ------------------------------------------------


def test_post_probe_points_posts_to_command_endpoint() -> None:
    probe_points_calls: list[tuple[int, list[list[int]]]] = []
    httpd = HTTPServer(
        ("127.0.0.1", 0), _make_handler(probe_points_calls=probe_points_calls)
    )
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    try:
        client = AircraftLayerClient(base_url=f"http://127.0.0.1:{httpd.server_port}")
        client.post_probe_points(3, [(100, -200), (300, 400)])
        assert probe_points_calls == [(3, [[100, -200], [300, 400]])]
    finally:
        httpd.shutdown()
        httpd.server_close()
        thread.join(timeout=5)


def test_post_probe_points_with_empty_list_clears() -> None:
    probe_points_calls: list[tuple[int, list[list[int]]]] = []
    httpd = HTTPServer(
        ("127.0.0.1", 0), _make_handler(probe_points_calls=probe_points_calls)
    )
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    try:
        client = AircraftLayerClient(base_url=f"http://127.0.0.1:{httpd.server_port}")
        client.post_probe_points(0, [])
        assert probe_points_calls == [(0, [])]
    finally:
        httpd.shutdown()
        httpd.server_close()
        thread.join(timeout=5)


def test_post_probe_points_raises_on_unreachable_host() -> None:
    client = AircraftLayerClient(base_url="http://127.0.0.1:1")
    with pytest.raises(AircraftLayerError):
        client.post_probe_points(1, [(0, 0)])


# --- get_mission_file -------------------------------------------------

_MIZ_BYTES = b"PK\x03\x04-fake-zip-bytes-for-testing"


def _make_mission_file_handler(
    good_key: str = "a" * 64,
) -> type[BaseHTTPRequestHandler]:
    class _MissionFileHandler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            from urllib.parse import parse_qs, urlparse

            parsed = urlparse(self.path)
            if parsed.path != "/mission_start/miz":
                self.send_response(404)
                self.end_headers()
                return
            key = parse_qs(parsed.query).get("key", [None])[0]
            if key == good_key:
                self.send_response(200)
                self.send_header("Content-Type", "application/zip")
                self.send_header("Content-Length", str(len(_MIZ_BYTES)))
                self.end_headers()
                self.wfile.write(_MIZ_BYTES)
            elif key == "stale-key":
                self.send_response(409)
                self.end_headers()
            else:
                self.send_response(404)
                self.end_headers()

        def log_message(self, format: str, *args: object) -> None:
            pass

    return _MissionFileHandler


@pytest.fixture
def mission_file_server_url() -> Iterator[str]:
    httpd = HTTPServer(("127.0.0.1", 0), _make_mission_file_handler())
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{httpd.server_port}"
    finally:
        httpd.shutdown()
        httpd.server_close()
        thread.join(timeout=5)


def test_get_mission_file_returns_bytes_on_match(mission_file_server_url: str) -> None:
    client = AircraftLayerClient(base_url=mission_file_server_url)
    result = client.get_mission_file("a" * 64)
    assert result == _MIZ_BYTES


def test_get_mission_file_raises_not_found_on_unknown_key(
    mission_file_server_url: str,
) -> None:
    client = AircraftLayerClient(base_url=mission_file_server_url)
    with pytest.raises(MissionFileNotFound):
        client.get_mission_file("b" * 64)


def test_get_mission_file_raises_stale_on_409(mission_file_server_url: str) -> None:
    client = AircraftLayerClient(base_url=mission_file_server_url)
    with pytest.raises(MissionFileStale):
        client.get_mission_file("stale-key")


def test_get_mission_file_raises_on_unreachable_host() -> None:
    client = AircraftLayerClient(base_url="http://127.0.0.1:1")
    with pytest.raises(AircraftLayerError):
        client.get_mission_file("a" * 64)


def test_mission_file_not_found_and_stale_are_aircraft_layer_errors() -> None:
    """Both narrower exceptions are still catchable as the generic
    `AircraftLayerError` -- `belief.mission_reading_client`'s own worker
    threads catch the generic type."""
    assert issubclass(MissionFileNotFound, AircraftLayerError)
    assert issubclass(MissionFileStale, AircraftLayerError)


def test_wingman_sightline_requests_use_a_short_combined_timeout(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    requests: list[tuple[str, str, float]] = []

    def stalled_open(target: str | urllib.request.Request, *, timeout: float) -> None:
        if isinstance(target, str):
            requests.append(("GET", target, timeout))
        else:
            requests.append((target.get_method(), target.full_url, timeout))
        raise TimeoutError("simulated unresponsive collector")

    monkeypatch.setattr(urllib.request, "urlopen", stalled_open)
    base = "http://127.0.0.1:7766"
    client = AircraftLayerClient(base, timeout_s=3.0)
    with pytest.raises(AircraftLayerError):
        client.get_wingman_sightlines_latest()
    with pytest.raises(AircraftLayerError):
        client.post_wingman_sightlines(42, [(0, 0, 0, 10, 10, 10)])
    with pytest.raises(AircraftLayerError):
        client.get_line_of_sight_latest()
    with pytest.raises(AircraftLayerError):
        client.post_terrain_points(42, [(0, 0)])

    assert requests == [
        ("GET", f"{base}/line_of_sight/latest", 0.2),
        ("POST", f"{base}/command/wingman_sightlines", 0.2),
        ("GET", f"{base}/line_of_sight/latest", 3.0),
        ("POST", f"{base}/command/terrain_points", 3.0),
    ]


def test_read_firing_records_acknowledges_only_final_records(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client = AircraftLayerClient("http://127.0.0.1:1")
    record = {
        "initiator": 9,
        "initiator_position": {"x": 1.0, "y": 2.0},
        "initiator_class": "AAA",
        "target": None,
        "target_position": None,
        "target_class": None,
        "start_time": 11.0,
        "end_time": None,
        "weapon": "DCS Cannon",
        "hit": False,
        "ack": None,
    }
    final = {**record, "end_time": 18, "ack": "a" * 32}
    payload = {"9": [record, final]}
    acknowledged: list[dict[str, object]] = []

    now = 0.0

    def get(_client: AircraftLayerClient, path: str, *, timeout_s: float) -> object:
        nonlocal now
        assert path == "/firing/records"
        assert timeout_s == pytest.approx(0.1)
        now += 0.06
        return payload

    def post(
        _client: AircraftLayerClient,
        path: str,
        data: dict[str, object],
        *,
        timeout_s: float,
    ) -> None:
        assert path == "/firing/records"
        assert timeout_s == pytest.approx(0.04)
        acknowledged.append(data)

    monkeypatch.setattr(aircraft_client, "monotonic", lambda: now)
    monkeypatch.setattr(AircraftLayerClient, "_get_json", get)
    monkeypatch.setattr(AircraftLayerClient, "_post_json", post)
    assert client.read_firing_records() == payload
    assert acknowledged == [{"ack": ["a" * 32]}]

    payload["9"].append({**record, "initiator": 10})
    with pytest.raises(AircraftLayerError):
        client.read_firing_records()
    assert len(acknowledged) == 1


@pytest.mark.parametrize("slow_method", ["GET", "POST"])
def test_slow_firing_records_request_does_not_stall_the_crew_tick(
    slow_method: str,
) -> None:
    release = threading.Event()
    entered = threading.Event()
    final = {
        "initiator": 9,
        "initiator_position": None,
        "initiator_class": None,
        "target": None,
        "target_position": None,
        "target_class": None,
        "start_time": 11.0,
        "end_time": 18.0,
        "weapon": None,
        "hit": False,
        "ack": "a" * 32,
    }

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            self.reply({"9": [final]})

        def do_POST(self) -> None:
            self.rfile.read(int(self.headers["Content-Length"]))
            self.reply({"ok": True})

        def reply(self, body: dict[str, object]) -> None:
            if self.command == slow_method:
                entered.set()
                if not release.wait(1.0):
                    return
            data = json.dumps(body).encode()
            with contextlib.suppress(BrokenPipeError, ConnectionResetError):
                self.send_response(200)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

    with HTTPServer(("127.0.0.1", 0), Handler) as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            client = AircraftLayerClient(f"http://127.0.0.1:{server.server_port}")
            started = time.monotonic()
            if slow_method == "POST":
                assert client.read_firing_records() == {"9": [final]}
            else:
                with pytest.raises(AircraftLayerError, match="timed out"):
                    client.read_firing_records()
            assert entered.is_set()
            assert time.monotonic() - started < 0.5
        finally:
            release.set()
            server.shutdown()
            thread.join(timeout=5)
