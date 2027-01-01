"""Tests for `collector.line_of_sight_receiver.LineOfSightReceiver` --
`plans/dcs-driven-los/plan.md` (X-B29). Mirrors
`test_unit_velocity_receiver.py`'s pattern of exercising a real loopback
UDP socket."""

from __future__ import annotations

import json
import socket
import threading
import time

from collector.cache import LineOfSightCache
from collector.line_of_sight_receiver import LineOfSightReceiver


def _send(port: int, payload: object) -> None:
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.sendto(json.dumps(payload).encode("utf-8"), ("127.0.0.1", port))
    finally:
        sock.close()


def _run_receiver_briefly(receiver: LineOfSightReceiver) -> None:
    thread = threading.Thread(target=receiver.serve_forever, daemon=True)
    thread.start()
    time.sleep(0.2)
    receiver.close()
    thread.join(timeout=5)


def test_well_formed_envelope_is_pushed_to_cache() -> None:
    cache = LineOfSightCache()
    receiver = LineOfSightReceiver(cache, host="127.0.0.1", port=0)
    receiver.open()
    port = receiver.port

    _send(
        port,
        {
            "payload": "172|12|12|3|45|1234.5|Truck-1:1:0",
            "bridge_call_ms": 1.6,
        },
    )
    _run_receiver_briefly(receiver)

    snapshot = cache.latest()
    assert snapshot is not None
    assert snapshot.dcs_model_time_s == 1234.5
    assert snapshot.units_in_bubble == 172
    assert snapshot.units_in_wedge == 12
    assert snapshot.hour_used == 3
    assert snapshot.fov_half_deg_used == 45
    assert snapshot.bridge_call_ms == 1.6
    assert snapshot.verdicts["Truck-1"].building_clear is True
    assert snapshot.verdicts["Truck-1"].terrain_clear is False


def test_malformed_json_is_dropped() -> None:
    cache = LineOfSightCache()
    receiver = LineOfSightReceiver(cache, host="127.0.0.1", port=0)
    receiver.open()
    port = receiver.port

    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.sendto(b"not json", ("127.0.0.1", port))
    finally:
        sock.close()
    _run_receiver_briefly(receiver)

    assert cache.latest() is None


def test_non_object_json_is_dropped() -> None:
    cache = LineOfSightCache()
    receiver = LineOfSightReceiver(cache, host="127.0.0.1", port=0)
    receiver.open()
    port = receiver.port

    _send(port, ["not", "an", "object"])
    _run_receiver_briefly(receiver)

    assert cache.latest() is None


def test_missing_payload_field_is_dropped() -> None:
    cache = LineOfSightCache()
    receiver = LineOfSightReceiver(cache, host="127.0.0.1", port=0)
    receiver.open()
    port = receiver.port

    _send(port, {"bridge_call_ms": 1.0})
    _run_receiver_briefly(receiver)

    assert cache.latest() is None


def test_malformed_payload_string_is_dropped() -> None:
    cache = LineOfSightCache()
    receiver = LineOfSightReceiver(cache, host="127.0.0.1", port=0)
    receiver.open()
    port = receiver.port

    _send(port, {"payload": "garbage", "bridge_call_ms": 1.0})
    _run_receiver_briefly(receiver)

    assert cache.latest() is None


def test_non_numeric_bridge_call_ms_is_dropped() -> None:
    cache = LineOfSightCache()
    receiver = LineOfSightReceiver(cache, host="127.0.0.1", port=0)
    receiver.open()
    port = receiver.port

    _send(port, {"payload": "0|0|0|0|45|1.0|", "bridge_call_ms": "fast"})
    _run_receiver_briefly(receiver)

    assert cache.latest() is None


# --- Point probes (`plans/expected-area-look/plan.md`, BL-B111, Stage 1) ---


def test_probes_key_is_parsed_and_pushed() -> None:
    cache = LineOfSightCache()
    receiver = LineOfSightReceiver(cache, host="127.0.0.1", port=0)
    receiver.open()
    port = receiver.port

    _send(
        port,
        {
            "payload": "1|1|1|0|45|1234.5|Truck-1:1:0",
            "bridge_call_ms": 1.0,
            "probes": "5|0:1;1:0",
        },
    )
    _run_receiver_briefly(receiver)

    snapshot = cache.latest()
    assert snapshot is not None
    assert snapshot.probes is not None
    assert snapshot.probes.seq == 5
    assert snapshot.probes.clear[0] is True
    assert snapshot.probes.clear[1] is False


def test_absent_probes_key_is_an_old_hook_and_leaves_probes_none() -> None:
    cache = LineOfSightCache()
    receiver = LineOfSightReceiver(cache, host="127.0.0.1", port=0)
    receiver.open()
    port = receiver.port

    _send(
        port,
        {"payload": "1|1|1|0|45|1234.5|Truck-1:1:0", "bridge_call_ms": 1.0},
    )
    _run_receiver_briefly(receiver)

    snapshot = cache.latest()
    assert snapshot is not None
    assert snapshot.probes is None


def test_non_string_probes_key_is_treated_as_absent_not_dropped() -> None:
    """A malformed `probes` value (wrong type) must not drop the whole
    envelope -- only the LOS payload's own well-formedness decides that."""
    cache = LineOfSightCache()
    receiver = LineOfSightReceiver(cache, host="127.0.0.1", port=0)
    receiver.open()
    port = receiver.port

    _send(
        port,
        {
            "payload": "1|1|1|0|45|1234.5|Truck-1:1:0",
            "bridge_call_ms": 1.0,
            "probes": 12345,
        },
    )
    _run_receiver_briefly(receiver)

    snapshot = cache.latest()
    assert snapshot is not None
    assert snapshot.probes is None


# --- Terrain points (BL-16 M3, `plans/flight-lift-vector/plan.md`) ---------


def test_terrain_key_is_parsed_and_pushed() -> None:
    cache = LineOfSightCache()
    receiver = LineOfSightReceiver(cache, host="127.0.0.1", port=0)
    receiver.open()
    port = receiver.port

    _send(
        port,
        {
            "payload": "1|1|1|0|45|1234.5|Truck-1:1:0",
            "bridge_call_ms": 1.0,
            "terrain": "5|0:123.5;1:0",
        },
    )
    _run_receiver_briefly(receiver)

    snapshot = cache.latest()
    assert snapshot is not None
    assert snapshot.terrain is not None
    assert snapshot.terrain.seq == 5
    assert snapshot.terrain.heights[0] == 123.5
    assert snapshot.terrain.heights[1] == 0.0


def test_absent_terrain_key_is_a_pre_m3_hook_and_leaves_terrain_none() -> None:
    cache = LineOfSightCache()
    receiver = LineOfSightReceiver(cache, host="127.0.0.1", port=0)
    receiver.open()
    port = receiver.port

    _send(
        port,
        {"payload": "1|1|1|0|45|1234.5|Truck-1:1:0", "bridge_call_ms": 1.0},
    )
    _run_receiver_briefly(receiver)

    snapshot = cache.latest()
    assert snapshot is not None
    assert snapshot.terrain is None


def test_non_string_terrain_key_is_treated_as_absent_not_dropped() -> None:
    cache = LineOfSightCache()
    receiver = LineOfSightReceiver(cache, host="127.0.0.1", port=0)
    receiver.open()
    port = receiver.port

    _send(
        port,
        {
            "payload": "1|1|1|0|45|1234.5|Truck-1:1:0",
            "bridge_call_ms": 1.0,
            "terrain": 12345,
        },
    )
    _run_receiver_briefly(receiver)

    snapshot = cache.latest()
    assert snapshot is not None
    assert snapshot.terrain is None


def test_wingman_sightlines_parse_independently_of_player_verdicts() -> None:
    envelope = {
        "payload": "172|12|12|3|45|1234.5|Truck-1:1:0",
        "bridge_call_ms": 1.6,
    }
    for raw, expected in (
        (
            "281474976710655|10?",
            {"request_id": 281474976710655, "clear": [True, False, None]},
        ),
        (
            "42|10|930.5",
            {"request_id": 42, "clear": [True, False], "fog_visibility_m": 930.5},
        ),
        ("43|1|nan", {"request_id": 43, "clear": [True]}),
        ("1|2", None),
        ("1|" + "1" * 13, None),
        ("281474976710656|1", None),
        ("0|1", None),
    ):
        cache = LineOfSightCache()
        receiver = LineOfSightReceiver(cache, host="127.0.0.1", port=0)
        wire = json.dumps({**envelope, "wingman_sightlines": raw}).encode()
        receiver._handle_datagram(wire)
        snapshot = cache.latest()
        assert snapshot is not None
        result = snapshot.to_dict()
        assert result["verdicts"]["Truck-1"]["terrain_clear"] is False
        assert result.get("wingman_sightlines") == (
            {
                **expected,
                "dcs_model_time_s": snapshot.dcs_model_time_s,
                "received_wall_clock_s": snapshot.received_wall_clock_s,
            }
            if expected is not None
            else None
        )
