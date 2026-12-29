"""Tests for `collector.mission_start_receiver.MissionStartReceiver` --
`plans/bl15-mission-start/plan.md` (BL-15 Stage 1). Mirrors
`test_unit_velocity_receiver.py`'s pattern of exercising a real loopback
UDP socket.

BL-15 Stage 2 (`plans/bl15-mission-start/plan-stage2.md`, Stage 4) adds
the mission-file read/key flow: real `.miz` files on disk, exercised
end-to-end through the receiver rather than re-testing
`collector.mission_file`'s own logic (that is `test_mission_file.py`'s
job -- these tests only confirm the receiver wires it in correctly: the
event gains `mission_key`/`mission_size_bytes`/`mission_file_error`, and
`file_cache` gets pushed)."""

from __future__ import annotations

import json
import socket
import threading
import time
import zipfile
from pathlib import Path

import pytest

from collector.cache import MissionStartCache
from collector.mission_file import mission_key_from_bytes
from collector.mission_start_receiver import MissionStartReceiver

#: Small, self-contained -- this file only needs *a* valid `.miz`-shaped
#: zip with a `mission` entry, not the full synthetic fixture
#: `test_mission_file.py` copies verbatim for hash parity.
_MISSION_LUA = 'mission = { ["theatre"] = "TestTheatre" }'


def _write_miz(path: Path, mission_lua: str = _MISSION_LUA) -> Path:
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("mission", mission_lua)
    return path


def _send(port: int, payload: object) -> None:
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.sendto(json.dumps(payload).encode("utf-8"), ("127.0.0.1", port))
    finally:
        sock.close()


def _run_receiver_briefly(receiver: MissionStartReceiver) -> None:
    thread = threading.Thread(target=receiver.serve_forever, daemon=True)
    thread.start()
    time.sleep(0.2)
    receiver.close()
    thread.join(timeout=5)


def test_well_formed_event_is_pushed_to_cache() -> None:
    cache = MissionStartCache()
    receiver = MissionStartReceiver(cache, host="127.0.0.1", port=0)
    receiver.open()
    port = receiver.port

    _send(port, {"sequence": 1, "theatre": "Syria"})
    _run_receiver_briefly(receiver)

    event = cache.latest()
    assert event is not None
    assert event.sequence == 1
    assert event.theatre == "Syria"
    assert "recovered" not in event.to_dict()


def test_null_theatre_is_accepted() -> None:
    cache = MissionStartCache()
    receiver = MissionStartReceiver(cache, host="127.0.0.1", port=0)
    receiver.open()
    port = receiver.port

    _send(port, {"sequence": 1, "theatre": None})
    _run_receiver_briefly(receiver)

    event = cache.latest()
    assert event is not None
    assert event.theatre is None


def test_malformed_json_is_dropped() -> None:
    cache = MissionStartCache()
    receiver = MissionStartReceiver(cache, host="127.0.0.1", port=0)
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
    cache = MissionStartCache()
    receiver = MissionStartReceiver(cache, host="127.0.0.1", port=0)
    receiver.open()
    port = receiver.port

    _send(port, ["not", "an", "object"])
    _run_receiver_briefly(receiver)

    assert cache.latest() is None


def test_missing_sequence_field_is_dropped() -> None:
    cache = MissionStartCache()
    receiver = MissionStartReceiver(cache, host="127.0.0.1", port=0)
    receiver.open()
    port = receiver.port

    _send(port, {"theatre": "Syria"})
    _run_receiver_briefly(receiver)

    assert cache.latest() is None


def test_non_int_sequence_is_dropped() -> None:
    cache = MissionStartCache()
    receiver = MissionStartReceiver(cache, host="127.0.0.1", port=0)
    receiver.open()
    port = receiver.port

    _send(port, {"sequence": "one", "theatre": None})
    _run_receiver_briefly(receiver)

    assert cache.latest() is None


def test_non_string_theatre_is_dropped() -> None:
    cache = MissionStartCache()
    receiver = MissionStartReceiver(cache, host="127.0.0.1", port=0)
    receiver.open()
    port = receiver.port

    _send(port, {"sequence": 1, "theatre": 42})
    _run_receiver_briefly(receiver)

    assert cache.latest() is None


def test_old_hook_with_no_path_fields_still_parses() -> None:
    """An old deployed Hook (pre-Stage-2) sends no `mission_path`/
    `temp_mission_path` at all -- the event must still parse, with no
    mission file (no `temp_mission_path` to read)."""
    cache = MissionStartCache()
    receiver = MissionStartReceiver(cache, host="127.0.0.1", port=0)
    receiver.open()
    port = receiver.port

    _send(port, {"sequence": 1, "theatre": "Syria"})
    _run_receiver_briefly(receiver)

    event = cache.latest()
    assert event is not None
    assert event.sequence == 1
    assert event.mission_path is None
    assert event.temp_mission_path is None
    assert event.mission_key is None
    assert event.mission_file_error is not None
    assert receiver.file_cache.latest() is not None
    assert receiver.file_cache.latest().error is not None  # type: ignore[union-attr]


def test_event_gains_mission_key_from_original_file(tmp_path: Path) -> None:
    """End-to-end: a well-formed datagram naming real files on disk ->
    the pushed `MissionStartEvent` carries `mission_key`/
    `mission_size_bytes`, and `file_cache` holds the same key + the temp
    copy's bytes, ready for `GET /mission_start/miz`."""
    original = _write_miz(tmp_path / "original.miz")
    temp = _write_miz(tmp_path / "tempMission.miz")
    cache = MissionStartCache()
    receiver = MissionStartReceiver(cache, host="127.0.0.1", port=0)
    receiver.open()
    port = receiver.port

    _send(
        port,
        {
            "sequence": 1,
            "theatre": "Syria",
            "mission_path": str(original),
            "temp_mission_path": str(temp),
        },
    )
    _run_receiver_briefly(receiver)

    event = cache.latest()
    assert event is not None
    assert event.mission_file_error is None
    assert event.mission_key == mission_key_from_bytes(original.read_bytes())
    assert event.mission_size_bytes == len(temp.read_bytes())

    file_result = receiver.file_cache.latest()
    assert file_result is not None
    assert file_result.key == event.mission_key
    assert file_result.data == temp.read_bytes()


def test_bad_temp_mission_path_yields_mission_file_error_not_a_crash(
    tmp_path: Path,
) -> None:
    original = _write_miz(tmp_path / "original.miz")
    cache = MissionStartCache()
    receiver = MissionStartReceiver(cache, host="127.0.0.1", port=0)
    receiver.open()
    port = receiver.port

    _send(
        port,
        {
            "sequence": 1,
            "theatre": "Syria",
            "mission_path": str(original),
            "temp_mission_path": str(tmp_path / "does_not_exist.miz"),
        },
    )
    _run_receiver_briefly(receiver)

    event = cache.latest()
    assert event is not None
    assert event.mission_key is None
    assert event.mission_file_error is not None


def test_handle_datagram_exception_does_not_kill_receive_loop(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Belt-and-braces guard (Stage 4 review fix, required-fix item 2): an
    unexpected exception raised anywhere in `_handle_datagram` must not
    end this (daemon) receive thread for the rest of the process's life.
    Simulates a failure mode independent of `collector.mission_file`'s
    own fix (already covered by `test_mission_file.py` and the two
    `*_not_a_crash` tests above) -- this one proves the loop itself
    survives *any* unexpected exception, not just the ones
    `compute_mission_file_result` is now known to guard against."""
    cache = MissionStartCache()
    receiver = MissionStartReceiver(cache, host="127.0.0.1", port=0)
    receiver.open()
    port = receiver.port

    original_handle = receiver._handle_datagram
    calls = {"count": 0}

    def _flaky_handle(data: bytes) -> None:
        calls["count"] += 1
        if calls["count"] == 1:
            raise RuntimeError("simulated unexpected failure")
        original_handle(data)

    monkeypatch.setattr(receiver, "_handle_datagram", _flaky_handle)

    _send(port, {"sequence": 1, "theatre": "Syria"})
    _send(port, {"sequence": 2, "theatre": "Caucasus"})
    _run_receiver_briefly(receiver)

    assert calls["count"] == 2
    event = cache.latest()
    assert event is not None
    assert event.sequence == 2


def test_a_shared_file_cache_can_be_passed_in(tmp_path: Path) -> None:
    """`file_cache` is an injectable constructor argument, same optional-
    cache posture as every other collector cache -- this is what lets
    `api.server.TelemetryAPIServer` be handed the same instance in
    `collector/__main__.py`'s real wiring."""
    from collector.mission_file import MissionFileCache

    temp = _write_miz(tmp_path / "tempMission.miz")
    shared_cache = MissionFileCache()
    cache = MissionStartCache()
    receiver = MissionStartReceiver(
        cache, host="127.0.0.1", port=0, file_cache=shared_cache
    )
    assert receiver.file_cache is shared_cache
    receiver.open()
    port = receiver.port

    _send(port, {"sequence": 1, "theatre": None, "temp_mission_path": str(temp)})
    _run_receiver_briefly(receiver)

    assert shared_cache.latest() is not None
    assert shared_cache.latest().error is None  # type: ignore[union-attr]


def test_recovery_requests_restore_same_active_mission_on_each_start(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("collector.mission_start_receiver._RECOVERY_INTERVAL_S", 0.05)
    mission = _write_miz(tmp_path / "active.miz")
    start = {
        "sequence": 2,
        "theatre": "Syria",
        "mission_path": str(mission),
        "temp_mission_path": str(mission),
        "replay": True,
    }
    roster = {
        "kind": "roster",
        "sequence": 2,
        "payload": "One\nTwo\tMi-24P\t0\t2",
        "replay": True,
    }
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as hook:
        hook.bind(("127.0.0.1", 0))
        hook.settimeout(1.0)
        _, hook_port = hook.getsockname()
        for _ in range(2):
            cache = MissionStartCache()
            receiver = MissionStartReceiver(
                cache, port=0, recovery_address=("127.0.0.1", hook_port)
            )
            with receiver:
                thread = threading.Thread(target=receiver.serve_forever)
                thread.start()
                try:
                    first_request, address = hook.recvfrom(1024)
                    assert json.loads(first_request) == {"op": "mission_state"}
                    hook.sendto(json.dumps(start).encode(), address)
                    second_request, address = hook.recvfrom(1024)
                    assert second_request == first_request
                    assert cache.latest_roster() is None
                    event = cache.latest()
                    assert event is not None
                    assert event.to_dict()["recovered"] is True
                    assert "replay" not in event.to_dict()
                    assert event.mission_key == mission_key_from_bytes(
                        mission.read_bytes()
                    )
                    hook.sendto(json.dumps(start).encode(), address)
                    hook.sendto(json.dumps(roster).encode(), address)
                    hook.settimeout(0.25)
                    with pytest.raises(TimeoutError):
                        hook.recvfrom(1024)
                    hook.settimeout(1.0)
                    assert cache.latest() is event
                    recovered = cache.latest_roster()
                    assert recovered is not None
                    assert recovered.sequence == event.sequence
                    assert [member.unit_name for member in recovered.members] == ["Two"]
                finally:
                    receiver.close()
                    thread.join(timeout=1)
                    assert not thread.is_alive()


def test_replay_preserves_known_receipt_times_and_stop() -> None:
    cache = MissionStartCache()
    receiver = MissionStartReceiver(cache)
    start = {"sequence": 2, "theatre": "Syria"}
    roster = {"kind": "roster", "sequence": 2, "payload": "One"}
    receiver._handle_datagram(json.dumps(start).encode())
    receiver._handle_datagram(json.dumps(roster).encode())
    event, state = cache.latest(), cache.latest_roster()
    assert event is not None
    assert state is not None
    receiver._handle_datagram(json.dumps({**start, "replay": True}).encode())
    receiver._handle_datagram(json.dumps({**roster, "replay": True}).encode())
    assert cache.latest() is event
    assert cache.latest_roster() is state

    receiver._handle_datagram(b'{"kind":"stop","sequence":2}')
    receiver._handle_datagram(json.dumps({**roster, "replay": True}).encode())
    stopped = cache.latest_roster()
    assert stopped is not None
    assert stopped.phase == "stop"

    receiver._handle_datagram(b'{"sequence":3}')
    receiver._handle_datagram(json.dumps({**roster, "replay": True}).encode())
    receiver._handle_datagram(json.dumps({**start, "replay": True}).encode())
    assert cache.latest_roster() is stopped
    newest = cache.latest()
    assert newest is not None
    assert newest.sequence == 3
