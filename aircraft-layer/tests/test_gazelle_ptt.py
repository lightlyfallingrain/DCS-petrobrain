"""Saved-button input, seat lifetime and production collector/API routing."""

from __future__ import annotations

import json
import socket
import threading
import time
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace
from urllib.request import urlopen

import pytest

from api.server import TelemetryAPIServer
from collector import gazelle_bindings
from collector.audio_sender import AudioPlaybackSender
from collector.cache import (
    PetrovichIndicationCache,
    PetrovichWheelCache,
    PttCache,
    Spu8Cache,
    TelemetryCache,
    WorldObjectsCache,
    intercom_gate_state,
)
from collector.gazelle_bindings import Seat, load_buttons, parse_buttons
from collector.gazelle_ptt import SEAT_TIMEOUT_S, GazellePoller, GazelleState
from collector.gazelle_windows import Device
from collector.radio_cache import RadioCache
from collector.server import EXPECTED_EXPORT_VERSION, CollectorServer

_GUID = "00000000-0000-0000-0000-000000000001"
_GUID_2 = "00000000-0000-0000-0000-000000000002"


def _diff(ics: int, radio: int) -> str:
    return f"""local diff = {{
        ["axisDiffs"] = {{["a1"] = {{["added"] = {{[1] = {{
            ["key"] = "JOY_X", ["filter"] = {{["deadzone"] = 0.05, ["slider"] = false}},
        }},}},}},}},
        ["keyDiffs"] = {{
            ["d1757pnilu1757cdnilvd1vpnilvu0"] = {{
                ["added"] = {{[1] = {{["key"] = "JOY_BTN{ics}"}},}},
            }},
            ["d1731pnilu1731cdnilvd1vpnilvu0"] = {{
                ["added"] = {{[1] = {{["key"] = "JOY_BTN{radio}"}},}},
            }},
        }},
    }}
    return diff"""


def _write_profile(
    root: Path, seat: Seat, data: str, *, name: str = "Test Stick", guid: str = _GUID
) -> Path:
    station = ("SA342 Pilot", "SA342 Copilot")[seat]
    directory = root / "Config" / "Input" / station / "joystick"
    directory.mkdir(parents=True, exist_ok=True)
    file = directory / f"{name} {{{guid}}}.diff.lua"
    file.write_text(data, encoding="utf-8")
    return file


def test_binding_parser_ignores_chords_removed_mismatch_and_conflicting_buttons() -> (
    None
):
    assert parse_buttons(_diff(1, 2)) == {1: "ics", 2: "radio"}
    assert parse_buttons(_diff(1, 32)) == {1: "ics", 32: "radio"}
    assert parse_buttons(_diff(1, 1)) == {}
    assert parse_buttons(_diff(0, 33)) == {}
    assert parse_buttons(_diff(1, 32).replace("d1757p", "d17570p")) == {32: "radio"}
    named = _diff(1, 32).replace(
        '["d1757pnilu1757cdnilvd1vpnilvu0"] = {',
        '["new-signature"] = {["name"] = "SA342 Intercom1 PTT (VOIP Intercom)",',
    )
    assert parse_buttons(named) == {1: "ics", 32: "radio"}
    assert parse_buttons(named.replace("new-signature", "d1234p")) == {32: "radio"}
    assert parse_buttons(named.replace("new-signature", "d1731p")) == {32: "radio"}
    assert parse_buttons(
        _diff(1, 32).replace(
            '["key"] = "JOY_BTN1"',
            '["key"] = "JOY_BTN1", ["reformers"] = {[1] = "SHIFT"}',
        )
    ) == {32: "radio"}
    assert parse_buttons(
        _diff(1, 32).replace(
            '["d1757pnilu1757cdnilvd1vpnilvu0"] = {',
            '["d1757pnilu1757cdnilvd1vpnilvu0"] = {'
            '["removed"] = {[1] = {["key"] = "JOY_BTN1"}},',
        )
    ) == {32: "radio"}


def test_file_reader_rejects_non_data_escape_and_ambiguous_instances(
    tmp_path: Path,
) -> None:
    root = tmp_path / "DCS"
    outside = tmp_path / "other.diff.lua"
    outside.write_text(_diff(1, 32), encoding="utf-8")
    malformed = _write_profile(root, 0, "os.execute('ignored')\\n" + _diff(1, 32))
    assert load_buttons(root, 0) == ()
    malformed.unlink()
    malformed.symlink_to(outside)
    assert load_buttons(root, 0) == ()
    malformed.unlink()
    _write_profile(root, 0, _diff(1, 32))
    _write_profile(root, 0, _diff(1, 32), guid=_GUID_2)
    _write_profile(root, 0, _diff(4, 5), name="Other Stick")
    assert [(button.label, button.button) for button in load_buttons(root, 0)] == [
        ("other stick", 4),
        ("other stick", 5),
    ]


def test_profile_scan_stops_at_the_first_excess_entry(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    seat_dir = _write_profile(tmp_path, 0, _diff(1, 32)).parent
    scanned = 0

    @contextmanager
    def scandir(path: Path):
        assert path == seat_dir

        def entries():
            nonlocal scanned
            for index in range(400):
                scanned += 1
                yield SimpleNamespace(name=f"unused-{index}")

        yield entries()

    monkeypatch.setattr(gazelle_bindings, "scandir", scandir)
    assert load_buttons(tmp_path, 0) == ()
    assert scanned == 257


class _Hardware:
    def __init__(self) -> None:
        self.active = False
        self.mask: int | None = 0
        self.connected = (Device(0, "test stick", 32),)
        self.reads = 0
        self.during_read = lambda: None

    def focused(self) -> bool:
        return self.active

    def devices(self, _known_live: frozenset[int] = frozenset()) -> tuple[Device, ...]:
        return self.connected

    def buttons(self, _device: Device) -> int | None:
        self.reads += 1
        self.during_read()
        return self.mask


def test_loses_focus_device_and_freshness_without_latching_or_reusing_press(
    tmp_path: Path,
) -> None:
    now = [100.0]
    state = GazelleState(monotonic=lambda: now[0])
    _write_profile(tmp_path / "DCS.openbeta", 0, _diff(1, 32))
    hardware = _Hardware()
    poller = GazellePoller(state, hardware, lambda: tmp_path, monotonic=lambda: now[0])
    state.observe("SA342M", 0, "DCS.openbeta", 1.0)
    sample = state.latest()
    assert sample is not None
    assert not sample.intercom and not sample.radio
    assert hardware.reads == 0

    hardware.active = True
    poller.poll()
    hardware.mask = 1
    poller.poll()
    pressed = state.latest()
    assert pressed is not None and pressed.intercom
    assert hardware.reads == 2

    hardware.active = False
    poller.poll()
    lost = state.latest()
    assert lost is not None and not lost.intercom
    assert lost.capture_id != pressed.capture_id

    hardware.active = True
    poller.poll()
    assert state.latest() == lost
    hardware.mask = 0
    poller.poll()
    hardware.mask = 1 << 31
    poller.poll()
    radio = state.latest()
    assert radio is not None and radio.radio
    hardware.mask = None
    poller.poll()
    unplugged = state.latest()
    assert unplugged is not None and not unplugged.radio
    assert unplugged.capture_id != radio.capture_id

    now[0] += SEAT_TIMEOUT_S
    assert state.latest() is None
    state.observe("SA342M", 0, "DCS.openbeta", 1.0)  # paused model clock
    assert state.latest() is not None


def test_ambiguous_devices_and_inflight_read_from_old_seat_cannot_press(
    tmp_path: Path,
) -> None:
    state = GazelleState()
    _write_profile(tmp_path / "DCS", 0, _diff(1, 32))
    _write_profile(tmp_path / "DCS", 1, _diff(32, 1))
    hardware = _Hardware()
    hardware.active = True
    hardware.connected = (Device(0, "test stick", 32), Device(1, "test stick", 32))
    poller = GazellePoller(state, hardware, lambda: tmp_path)
    state.observe("SA342L", 0, "DCS", 1.0)
    poller.poll()
    assert hardware.reads == 0

    hardware.connected = (Device(0, "test stick", 32),)
    state.clear()
    state.observe("SA342L", 0, "DCS", 1.0)
    poller.poll()
    hardware.mask = 1
    hardware.during_read = lambda: state.observe("SA342L", 1, "DCS", 1.0)
    poller.poll()
    sample = state.latest()
    assert sample is not None and sample.seat == 1
    assert not sample.intercom and not sample.radio


def test_gazelle_collector_routes_both_seats_and_shuts_off_on_disconnect(
    tmp_path: Path,
) -> None:
    cache = TelemetryCache()
    objects = WorldObjectsCache()
    ptt = PttCache()
    spu8 = Spu8Cache()
    radio = RadioCache()
    _write_profile(tmp_path / "DCS", 0, _diff(1, 32))
    _write_profile(tmp_path / "DCS", 1, _diff(32, 1))
    hardware = _Hardware()
    hardware.active = True
    poller = GazellePoller(ptt.gazelle, hardware, lambda: tmp_path)
    collector = CollectorServer(
        cache,
        objects,
        PetrovichIndicationCache(),
        PetrovichWheelCache(),
        host="127.0.0.1",
        port=0,
        ptt_cache=ptt,
        radio_cache=radio,
        spu8_cache=spu8,
    )
    api = TelemetryAPIServer(
        cache,
        world_objects_cache=objects,
        host="127.0.0.1",
        port=0,
        ptt_cache=ptt,
        radio_cache=radio,
        spu8_cache=spu8,
    )
    collector.open()
    api.open()
    assert collector._socket is not None
    collector_port = collector._socket.getsockname()[1]
    played: list[bytes] = []

    class Player:
        def play(self, path: str) -> None:
            played.append(Path(path).read_bytes())

        def stop(self) -> None:
            pass

    playback = AudioPlaybackSender(
        player=Player(),
        gate_state=lambda: intercom_gate_state(ptt.latest(), spu8),
        radio_gate_state=lambda hz: radio.gate_state(hz, ptt.latest()),
    )
    collector_thread = threading.Thread(target=collector.serve_forever, daemon=True)
    api_thread = threading.Thread(target=api.serve_forever, daemon=True)
    collector_thread.start()
    api_thread.start()

    def get(path: str) -> dict | None:
        with urlopen(f"http://127.0.0.1:{api.port}/{path}", timeout=2) as response:
            return json.load(response)

    def send(conn: socket.socket, payload: dict) -> None:
        conn.sendall(json.dumps(payload).encode() + b"\n")

    def get_seat(expected: str | None) -> dict | None:
        deadline = time.monotonic() + 2.0
        while True:
            sample = get("ptt/state")
            if (sample and sample["seat"]) == expected:
                return sample
            assert time.monotonic() < deadline

    try:
        with socket.create_connection(("127.0.0.1", collector_port), timeout=2) as conn:
            send(conn, {"export_version": EXPECTED_EXPORT_VERSION})
            capture_id = None
            for index, station in enumerate(("pilot", "operator")):
                send(
                    conn,
                    {
                        "gazelle_seat": index,
                        "gazelle_aircraft": "SA342Minigun",
                        "saved_profile": "DCS",
                        "t": 1.25,
                    },
                )
                observed = get_seat(station)
                assert observed is not None and observed["capture_id"] != capture_id
                capture_id = observed["capture_id"]
                assert all(not observed[key] for key in ("intercom", "radio"))
                assert intercom_gate_state(ptt.latest(), spu8).gate_open
                active_radio = get("radio/state")
                assert active_radio is not None
                tx = active_radio["transmit"]
                assert tx == {
                    "radio": "SA342 simulated flight",
                    "frequency_hz": 1_000_000,
                }
                assert radio.gate_state(tx["frequency_hz"], ptt.latest()).gate_open
                assert not radio.gate_state(2_000_000, ptt.latest()).gate_open
                if index == 0:
                    playback.open()
                    try:
                        playback.play_audio(b"crew reply", False)
                        playback.play_audio(
                            b"flight reply", False, frequency_hz=1_000_000
                        )
                        playback.play_audio(
                            b"other flight", False, frequency_hz=2_000_000
                        )
                    finally:
                        playback.close()
                    assert played == [b"crew reply", b"flight reply"]
                for button, channel in (
                    (1, ("intercom", "radio")[index]),
                    (32, ("radio", "intercom")[index]),
                ):
                    hardware.mask = 0
                    poller.poll()
                    hardware.mask = 1 << (button - 1)
                    poller.poll()
                    result = get("ptt/state")
                    assert result is not None and result[channel] is True
                    assert not result["radio" if channel == "intercom" else "intercom"]
        assert get_seat(None) is None
        assert not intercom_gate_state(ptt.latest(), spu8).gate_open
        assert not radio.gate_state(1_000_000, ptt.latest()).gate_open
    finally:
        api.close()
        collector.close()
        collector_thread.join(timeout=2)
        api_thread.join(timeout=2)


def test_stale_poll_releases_and_duplicate_added_before_press_stays_inactive(
    tmp_path: Path,
) -> None:
    now = [100.0]
    state = GazelleState(monotonic=lambda: now[0])
    _write_profile(tmp_path / "DCS", 0, _diff(1, 32))
    hardware = _Hardware()
    hardware.active = True
    poller = GazellePoller(state, hardware, lambda: tmp_path, monotonic=lambda: now[0])
    state.observe("SA342M", 0, "DCS", 1.0)
    poller.poll()
    hardware.mask = 1
    poller.poll()
    held = state.latest()
    assert held is not None and held.intercom
    now[0] += 0.3
    expired = state.latest()
    assert expired is not None and not expired.intercom
    assert expired.capture_id != held.capture_id
    poller.poll()
    assert state.latest() == expired

    hardware.mask = 0
    poller.poll()
    hardware.connected += (Device(1, "test stick", 32),)
    hardware.mask = 1
    poller.poll()
    ambiguous = state.latest()
    assert ambiguous is not None and not ambiguous.intercom and not ambiguous.radio
    assert ambiguous.capture_id != expired.capture_id


def test_overlapping_buttons_disarm_both_until_neutral(tmp_path: Path) -> None:
    state = GazelleState()
    _write_profile(tmp_path / "DCS", 0, _diff(1, 32))
    hardware = _Hardware()
    hardware.active = True
    poller = GazellePoller(state, hardware, lambda: tmp_path)
    state.observe("SA342M", 0, "DCS", 1.0)
    poller.poll()
    hardware.mask = 1
    poller.poll()
    held = state.latest()
    assert held is not None and held.intercom
    hardware.mask = 1 | (1 << 31)
    poller.poll()
    both = state.latest()
    assert both is not None and not both.intercom and not both.radio
    assert both.capture_id != held.capture_id
    hardware.mask = 1 << 31
    poller.poll()
    assert state.latest() == both
    hardware.mask = 0
    poller.poll()
    hardware.mask = 1 << 31
    poller.poll()
    released = state.latest()
    assert released is not None and released.radio


@pytest.mark.parametrize("change", ["focus", "seat", "device", "next-press"])
def test_worker_invalidates_continuity_after_release(
    tmp_path: Path, change: str
) -> None:
    state = GazelleState()
    _write_profile(tmp_path / "DCS", 0, _diff(1, 32))
    hardware = _Hardware()
    hardware.active = True
    poller = GazellePoller(state, hardware, lambda: tmp_path)
    state.observe("SA342M", 0, "DCS", 1.0)
    poller.poll()
    hardware.mask = 1
    poller.poll()
    held = state.latest()
    assert held is not None and held.intercom
    hardware.mask = 0
    poller.poll()
    released = state.latest()
    assert released is not None and not released.intercom and not released.radio
    assert released.capture_id == held.capture_id

    if change == "focus":
        hardware.active = False
    elif change == "seat":
        state.clear()
    elif change == "device":
        hardware.mask = None
    else:
        # Even a complete second press between audio polls changes the ID.
        hardware.mask = 1 << 31
        poller.poll()
        hardware.mask = 0
    poller.poll()
    interrupted = state.latest()
    if change == "seat":
        assert interrupted is None
    else:
        assert (
            interrupted is not None
            and not interrupted.intercom
            and not interrupted.radio
        )
        assert interrupted.capture_id != released.capture_id
