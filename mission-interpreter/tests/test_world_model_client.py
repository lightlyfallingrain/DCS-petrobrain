"""Tests for `world_enrich.world_model_client.WorldModelClient`.

Exercised against a real loopback `http.server` instance rather than a
mocked `urllib`, mirroring `body-layer/tests/test_aircraft_client.py`'s
own pattern -- cheap to spin up and catches real wire-format mismatches a
mock would paper over. Per module independence
(root `CLAUDE.md`), this test double is hand-rolled here rather than
importing world-model's real `api.server.WorldModelAPIServer` -- see
`world-model/tests/test_api.py` for that server's own tests.
"""

from __future__ import annotations

import dataclasses
import json
import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlparse

import pytest

import coords
import dcs_coords
from dcs_coords.projections import THEATRE_PROJECTIONS, params_to_mapping
from world_enrich.world_model_client import WorldModelClient, WorldModelClientError

_THEATRE = "TestTheatre"

_DESCRIBE_POSITION_BODY = {
    "theatre": _THEATRE,
    "x": 10.0,
    "z": 20.0,
    "lat": 1.0,
    "lon": 2.0,
    "nearest_settlement": None,
}
#: Every `/describe_position` query the fake server answered.
_DESCRIBE_POSITION_HITS: list[str] = []

_FIND_PLACE_BY_NAME_BODY = [
    {"name": "Jablah", "kind": "settlement", "feature_id": 1, "x": 10.0, "z": 20.0}
]


_PROJECTION = params_to_mapping(
    dataclasses.replace(THEATRE_PROJECTIONS["Syria"], confidence="fitted")
)


def _make_handler() -> type[BaseHTTPRequestHandler]:
    class _Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            parsed = urlparse(self.path)
            params = {k: v[0] for k, v in parse_qs(parsed.query).items()}
            if parsed.path == "/describe_position":
                _DESCRIBE_POSITION_HITS.append(parsed.query)
                if params.get("theatre") != _THEATRE:
                    self._respond(400, {"error": "theatre mismatch"})
                    return
                self._respond(200, _DESCRIBE_POSITION_BODY)
            elif parsed.path == "/find_place_by_name":
                if params.get("text") == "badshape":
                    self._respond(200, ["not-a-dict"])
                else:
                    self._respond(200, _FIND_PLACE_BY_NAME_BODY)
            elif parsed.path == "/line_of_sight":
                if params.get("theatre") != _THEATRE:
                    self._respond(400, {"error": "theatre mismatch"})
                    return
                self._respond(200, {"clear": True})
            elif parsed.path == "/mgrs_to_position":
                if params.get("mgrs") == "bad shape":
                    self._respond(200, {"x": float("nan"), "z": 20.0})
                elif params.get("mgrs") == "unparseable":
                    self._respond(400, {"error": "could not parse MGRS"})
                else:
                    self._respond(200, {"x": 123.5, "z": 456.75})
            elif parsed.path == "/projection":
                if params.get("theatre") == "Broken":
                    self._respond(200, {"central_meridian": "x"})
                elif params.get("theatre") == "Elsewhere":
                    self._respond(200, {"theatre": "Elsewhere", **_PROJECTION})
                else:
                    self._respond(400, {"error": "no projection"})
            elif parsed.path == "/not-json":
                payload = b"not json"
                self.send_response(200)
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)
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


def test_get_describe_position_returns_parsed_dict(server_url: str) -> None:
    client = WorldModelClient(base_url=server_url, theatre=_THEATRE)

    result = client.get_describe_position(10.0, 20.0)

    assert result == _DESCRIBE_POSITION_BODY


def test_get_find_place_by_name_returns_parsed_list(server_url: str) -> None:
    client = WorldModelClient(base_url=server_url, theatre=_THEATRE)

    result = client.get_find_place_by_name("Jablah")

    assert result == _FIND_PLACE_BY_NAME_BODY


def test_get_line_of_sight_clear_returns_bool(server_url: str) -> None:
    client = WorldModelClient(base_url=server_url, theatre=_THEATRE)

    result = client.get_line_of_sight_clear((0.0, 0.0, 100.0), (10.0, 10.0, 100.0))

    assert result is True


def test_get_describe_position_raises_on_theatre_mismatch(server_url: str) -> None:
    client = WorldModelClient(base_url=server_url, theatre="WrongTheatre")

    with pytest.raises(WorldModelClientError):
        client.get_describe_position(10.0, 20.0)


def test_get_json_raises_on_unreachable_host() -> None:
    client = WorldModelClient(
        base_url="http://127.0.0.1:1", theatre=_THEATRE, timeout_s=0.5
    )

    with pytest.raises(WorldModelClientError):
        client.get_describe_position(0.0, 0.0)


def test_get_json_raises_on_invalid_json_body(server_url: str) -> None:
    client = WorldModelClient(base_url=server_url, theatre=_THEATRE)

    with pytest.raises(WorldModelClientError):
        client._get_json("/not-json")


def test_get_json_raises_on_404(server_url: str) -> None:
    client = WorldModelClient(base_url=server_url, theatre=_THEATRE)

    with pytest.raises(WorldModelClientError):
        client._get_json("/no-such-path")


def test_get_find_place_by_name_raises_on_wrong_element_shape(server_url: str) -> None:
    client = WorldModelClient(base_url=server_url, theatre=_THEATRE)

    with pytest.raises(WorldModelClientError):
        client.get_find_place_by_name("badshape")


def test_describe_position_repeat_is_answered_from_the_run_cache(
    server_url: str,
) -> None:
    """An exact repeat of a position is not sent again (half of
    one real mission's 1369 lookups were repeats). Each answer is a copy,
    so a caller changing its dict cannot change the next caller's."""
    client = WorldModelClient(base_url=server_url, theatre=_THEATRE)
    _DESCRIBE_POSITION_HITS.clear()

    first = client.get_describe_position(10.0, 20.0)
    first["nearest_settlement"] = "changed by a caller"
    second = client.get_describe_position(10.0, 20.0)
    client.get_describe_position(11.0, 20.0)

    assert len(_DESCRIBE_POSITION_HITS) == 2
    assert second == _DESCRIBE_POSITION_BODY


@pytest.fixture
def empty_projections(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.setattr(dcs_coords, "_REGISTERED", {})
    yield
    coords.set_projection_source(None)
    dcs_coords._dcs_to_wgs84_transformer.cache_clear()
    dcs_coords._wgs84_to_dcs_transformer.cache_clear()


def test_get_projection_parses_and_validates(server_url: str) -> None:
    params = WorldModelClient(server_url, "Elsewhere").get_projection()
    assert params.central_meridian == 39 and params.confidence == "fitted"
    with pytest.raises(WorldModelClientError):
        WorldModelClient(server_url, "Broken").get_projection()
    with pytest.raises(WorldModelClientError):
        WorldModelClient(server_url, "Nowhere").get_projection()


@pytest.mark.usefixtures("empty_projections")
def test_coords_convert_an_unregistered_terrain_from_world_model(
    server_url: str,
) -> None:
    """WM-M17: the projection is fetched once, then converted in-process;
    a theatre world-model has none for stays unconvertible."""
    assert coords.position_to_mgrs("Elsewhere", 0.0, 0.0) is None
    coords.set_projection_source(
        lambda theatre: WorldModelClient(server_url, theatre).get_projection()
    )
    x, z = dcs_coords.wgs84_to_dcs("Syria", 34.6, 36.9)
    assert coords.position_to_mgrs("Elsewhere", x, z) == coords.position_to_mgrs(
        "Syria", x, z
    )
    assert coords.position_to_mgrs("Nowhere", x, z) is None


@pytest.mark.usefixtures("empty_projections")
def test_a_failed_projection_fetch_is_not_repeated_at_once() -> None:
    calls: list[str] = []

    def _failing(theatre: str) -> dcs_coords.projections.TmercParams:
        calls.append(theatre)
        raise WorldModelClientError("unreachable")

    coords.set_projection_source(_failing)
    assert coords.position_to_snail("Elsewhere", 0.0, 0.0) is None
    assert coords.position_to_snail("Elsewhere", 0.0, 0.0) is None
    assert calls == ["Elsewhere"]
