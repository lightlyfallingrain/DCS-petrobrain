"""Tests for `api.server`'s `GET /unit_velocity/latest` endpoint. Mirrors
`test_world_objects_api.py`'s pattern."""

from __future__ import annotations

import json
import threading
import urllib.request
from collections.abc import Iterator
from types import SimpleNamespace

import pytest

from api.server import TelemetryAPIServer
from collector.cache import TelemetryCache, UnitVelocityCache
from collector.unit_velocity_receiver import UnitVelocityReceiver
from schema.unit_velocity import UnitVelocitySnapshot


def _snapshot() -> UnitVelocitySnapshot:
    return UnitVelocitySnapshot.from_wire(
        "1|1234.5|Truck-1:1.0:0.0:2.0",
        bridge_call_ms=4.2,
        received_wall_clock_s=1000.0,
    )


@pytest.fixture
def running_server() -> Iterator[tuple[TelemetryAPIServer, UnitVelocityCache]]:
    cache = TelemetryCache()
    unit_velocity_cache = UnitVelocityCache()
    server = TelemetryAPIServer(
        cache, host="127.0.0.1", port=0, unit_velocity_cache=unit_velocity_cache
    )
    server.open()
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield server, unit_velocity_cache
    finally:
        server.close()


def test_empty_cache_returns_null(
    running_server: tuple[TelemetryAPIServer, UnitVelocityCache],
) -> None:
    server, _cache = running_server
    with urllib.request.urlopen(
        f"http://127.0.0.1:{server.port}/unit_velocity/latest"
    ) as response:
        body = json.loads(response.read())
    assert body is None


def test_pushed_snapshot_is_returned(
    running_server: tuple[TelemetryAPIServer, UnitVelocityCache],
) -> None:
    server, cache = running_server
    cache.push(_snapshot())
    with urllib.request.urlopen(
        f"http://127.0.0.1:{server.port}/unit_velocity/latest"
    ) as response:
        body = json.loads(response.read())
    assert body["unit_count"] == 1
    assert body["samples"]["Truck-1"]["vx"] == 1.0


def test_wingman_status_companion_is_returned(
    running_server: tuple[TelemetryAPIServer, UnitVelocityCache],
) -> None:
    server, cache = running_server
    cache.push(
        UnitVelocitySnapshot.from_wire(
            "1|1234.5|Two:1:0:2:75:100",
            bridge_call_ms=4.2,
            received_wall_clock_s=1000.0,
            wingman_status="7\n54776f|1250|",
        )
    )
    with urllib.request.urlopen(
        f"http://127.0.0.1:{server.port}/unit_velocity/latest"
    ) as response:
        body = json.loads(response.read())
    assert body["wingman_status"] == {
        "sequence": 7,
        "wingmen": {"Two": {"fuel_kg": 1250, "ammo": {}}},
    }
    assert body["samples"]["Two"]["life"] == 75


def test_observation_age_advances_until_the_next_valid_datagram(
    running_server: tuple[TelemetryAPIServer, UnitVelocityCache],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    server, cache = running_server
    receiver = UnitVelocityReceiver(cache)
    clock = SimpleNamespace(monotonic=lambda: 10.0, time=lambda: 1000.0)
    monkeypatch.setattr("collector.unit_velocity_receiver.time", clock)
    monkeypatch.setattr("api.server.time", clock)

    def packet(model_time: float) -> bytes:
        return json.dumps(
            {"payload": f"1|{model_time}|Two:1:0:2", "bridge_call_ms": 4.2}
        ).encode()

    def latest() -> dict[str, float]:
        with urllib.request.urlopen(
            f"http://127.0.0.1:{server.port}/unit_velocity/latest"
        ) as response:
            payload = json.loads(response.read())
        assert isinstance(payload, dict)
        return payload

    receiver._handle_datagram(packet(200.0))
    clock.monotonic = lambda: 10.25
    assert latest()["observation_age_s"] == 0.25
    clock.monotonic = lambda: 20.0
    clock.time = lambda: 100.0
    receiver._handle_datagram(b"malformed")
    old = latest()
    assert old["observation_age_s"] == 10.0
    assert old["dcs_model_time_s"] == 200.0
    assert old["received_wall_clock_s"] == 1000.0

    receiver._handle_datagram(packet(201.0))
    clock.monotonic = lambda: 20.5
    current = latest()
    assert current["observation_age_s"] == 0.5
    assert current["dcs_model_time_s"] == 201.0
    assert current["received_wall_clock_s"] == 100.0
