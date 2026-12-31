from __future__ import annotations

import json
import threading
import urllib.error
import urllib.request
from collections.abc import Iterator

import pytest

from api.server import TelemetryAPIServer
from collector.cache import (
    MissionStartCache,
    PetrovichIndicationCache,
    PetrovichWheelCache,
    TelemetryCache,
    WorldObjectsCache,
)
from collector.radio_cache import RadioCache
from collector.server import EXPECTED_EXPORT_VERSION, CollectorServer
from schema import TelemetrySample
from schema.mission_start import MissionStartEvent


def _sample(t: float, wall: float) -> TelemetrySample:
    return TelemetrySample(
        dcs_model_time_s=t,
        received_wall_clock_s=wall,
        position_x_m=1.0,
        position_y_m=2.0,
        position_z_m=3.0,
        pitch_rad=0.1,
        bank_rad=0.2,
        yaw_rad=0.3,
        heading_true_rad=0.4,
        ias_mps=50.0,
        tas_mps=55.0,
        altitude_msl_m=100.0,
        altitude_agl_m=90.0,
        altitude_radar_m=None,
    )


@pytest.fixture
def running_server() -> Iterator[tuple[TelemetryAPIServer, TelemetryCache]]:
    cache = TelemetryCache()
    server = TelemetryAPIServer(cache, host="127.0.0.1", port=0)
    server.open()
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield server, cache
    finally:
        server.close()
        thread.join(timeout=5)


def _get(server: TelemetryAPIServer, path: str) -> tuple[int, object]:
    url = f"http://127.0.0.1:{server.port}{path}"
    try:
        with urllib.request.urlopen(url) as resp:
            return resp.status, json.loads(resp.read())
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read())


def test_latest_empty_cache_returns_null(
    running_server: tuple[TelemetryAPIServer, TelemetryCache],
) -> None:
    server, _cache = running_server
    status, body = _get(server, "/telemetry/latest")
    assert status == 200
    assert body is None


def test_latest_returns_most_recent_sample(
    running_server: tuple[TelemetryAPIServer, TelemetryCache],
) -> None:
    server, cache = running_server
    cache.push(_sample(t=1.0, wall=100.0))
    cache.push(_sample(t=2.0, wall=101.0))
    status, body = _get(server, "/telemetry/latest")
    assert status == 200
    assert isinstance(body, dict)
    assert body["dcs_model_time_s"] == 2.0
    assert body["received_wall_clock_s"] == 101.0
    assert body["altitude_radar_m"] is None


def test_unknown_path_returns_404(
    running_server: tuple[TelemetryAPIServer, TelemetryCache],
) -> None:
    server, _cache = running_server
    status, _body = _get(server, "/nope")
    assert status == 404


def test_radio_state_bootstraps_only_a_current_mission_before_cockpit_data(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("collector.radio_cache.time", lambda: 10.0)
    telemetry = TelemetryCache()
    missions, radio = MissionStartCache(), RadioCache()
    collector = CollectorServer(
        telemetry,
        WorldObjectsCache(),
        PetrovichIndicationCache(),
        PetrovichWheelCache(),
        radio_cache=radio,
    )
    server = TelemetryAPIServer(
        telemetry,
        host="127.0.0.1",
        port=0,
        mission_start_cache=missions,
        radio_cache=radio,
    )
    server.open()
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        version = json.dumps({"export_version": EXPECTED_EXPORT_VERSION})

        def expect_awaiting(sequence: list[int | float] | None) -> None:
            code, state = _get(server, "/radio/state")
            assert code == 200
            assert state == {
                "transmit": None,
                "receive": None,
                "awaiting_mission": sequence,
            }

        missions.push(MissionStartEvent(1, "Caucasus", 1.0))
        expect_awaiting(None)
        collector._handle_line(version)
        expect_awaiting([1, 1.0])
        no_seat = json.dumps({"radio_aircraft": "Mi-24P", "seat": None})
        collector._handle_line(no_seat)
        expect_awaiting([1, 1.0])

        collector._handle_line(
            json.dumps(
                {
                    "radio_aircraft": "Mi-24P",
                    "seat": "pilot",
                    "pilot_source": 0.0,
                    "pilot_ics": 1.0,
                    "r863_hz": 125_000_000,
                    "r863_power": 1.0,
                }
            )
        )
        expect_awaiting(None)
        collector._handle_line(no_seat)
        expect_awaiting(None)

        radio.clear()
        expect_awaiting(None)
        collector._handle_line(version)
        expect_awaiting(None)
        missions.push(MissionStartEvent(2, "Caucasus", 11.0))
        expect_awaiting([2, 11.0])
    finally:
        server.close()
        thread.join(timeout=5)
