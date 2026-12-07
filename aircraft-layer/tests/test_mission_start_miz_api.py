"""Tests for `api.server`'s `GET /mission_start/miz` endpoint -- BL-15
Stage 2 (`plans/bl15-mission-start/plan-stage2.md`, Stage 4). Mirrors
`test_mission_start_api.py`'s pattern, against a real `TelemetryAPIServer`
and a `MissionFileCache` pushed to directly (the receiver's own read/
validate/key path is `test_mission_file.py`'s and
`test_mission_start_receiver.py`'s job -- this file is only the HTTP
surface: `400`/`404`/`409`/`200`)."""

from __future__ import annotations

import json
import threading
import urllib.error
import urllib.request
from collections.abc import Iterator

import pytest

from api.server import TelemetryAPIServer
from collector.cache import TelemetryCache
from collector.mission_file import MissionFileCache, MissionFileResult


@pytest.fixture
def running_server() -> Iterator[tuple[TelemetryAPIServer, MissionFileCache]]:
    cache = TelemetryCache()
    mission_file_cache = MissionFileCache()
    server = TelemetryAPIServer(
        cache, host="127.0.0.1", port=0, mission_file_cache=mission_file_cache
    )
    server.open()
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield server, mission_file_cache
    finally:
        server.close()


def _get(url: str) -> tuple[int, bytes, str | None]:
    """Returns `(status, body, content_type)`, treating an HTTP error
    response the same as a success response (both carry a status and a
    body worth asserting on)."""
    try:
        with urllib.request.urlopen(url) as response:
            return (
                response.status,
                response.read(),
                response.headers.get("Content-Type"),
            )
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read(), exc.headers.get("Content-Type")


def test_missing_key_param_is_400(
    running_server: tuple[TelemetryAPIServer, MissionFileCache],
) -> None:
    server, _cache = running_server
    status, body, _content_type = _get(
        f"http://127.0.0.1:{server.port}/mission_start/miz"
    )
    assert status == 400
    assert "key" in json.loads(body)["error"]


def test_empty_key_param_is_400(
    running_server: tuple[TelemetryAPIServer, MissionFileCache],
) -> None:
    server, _cache = running_server
    status, _body, _content_type = _get(
        f"http://127.0.0.1:{server.port}/mission_start/miz?key="
    )
    assert status == 400


def test_nothing_cached_yet_is_404(
    running_server: tuple[TelemetryAPIServer, MissionFileCache],
) -> None:
    server, _cache = running_server
    status, _body, _content_type = _get(
        f"http://127.0.0.1:{server.port}/mission_start/miz?key=" + "a" * 64
    )
    assert status == 404


def test_cached_error_result_is_404(
    running_server: tuple[TelemetryAPIServer, MissionFileCache],
) -> None:
    """The current event's own file failed to read/validate -- same 404
    as nothing having arrived at all (no key to match against either
    way)."""
    server, cache = running_server
    cache.push(
        MissionFileResult(key=None, size_bytes=None, data=None, error="bad file")
    )
    status, _body, _content_type = _get(
        f"http://127.0.0.1:{server.port}/mission_start/miz?key=" + "a" * 64
    )
    assert status == 404


def test_mismatched_key_is_409(
    running_server: tuple[TelemetryAPIServer, MissionFileCache],
) -> None:
    server, cache = running_server
    cache.push(MissionFileResult(key="b" * 64, size_bytes=3, data=b"zip", error=None))
    status, _body, _content_type = _get(
        f"http://127.0.0.1:{server.port}/mission_start/miz?key=" + "a" * 64
    )
    assert status == 409


def test_matching_key_serves_the_cached_bytes(
    running_server: tuple[TelemetryAPIServer, MissionFileCache],
) -> None:
    server, cache = running_server
    key = "c" * 64
    cache.push(
        MissionFileResult(key=key, size_bytes=7, data=b"PK\x03\x04zip", error=None)
    )

    status, body, content_type = _get(
        f"http://127.0.0.1:{server.port}/mission_start/miz?key={key}"
    )

    assert status == 200
    assert body == b"PK\x03\x04zip"
    assert content_type == "application/zip"


def test_without_configured_cache_is_404() -> None:
    """`mission_file_cache` defaults to a fresh, never-populated cache
    -- same "unconfigured answers the empty/default state, never
    crashes" posture as every other optional cache in this module."""
    cache = TelemetryCache()
    server = TelemetryAPIServer(cache, host="127.0.0.1", port=0)
    server.open()
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        status, _body, _content_type = _get(
            f"http://127.0.0.1:{server.port}/mission_start/miz?key=" + "a" * 64
        )
        assert status == 404
    finally:
        server.close()
