"""Radio network stalls stay outside the crew loop."""

from __future__ import annotations

import json
from collections.abc import Iterator
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Event, Thread
from time import monotonic, sleep
from urllib.parse import parse_qs, urlsplit

import pytest

from aircraft_client import AircraftLayerClient
from perception.radio_report import TargetReport
from wingbrain.radio_client import (
    RADIO_CHECK_IN,
    RadioClient,
    RadioCommand,
    RadioContactCall,
)
from wingbrain.radio_worker import RadioWorker


@dataclass
class _Service:
    register_started: Event = field(default_factory=Event)
    release_register: Event = field(default_factory=Event)
    send_started: Event = field(default_factory=Event)
    release_send: Event = field(default_factory=Event)
    stall_receive: Event = field(default_factory=Event)
    receive_started: Event = field(default_factory=Event)
    release_receive: Event = field(default_factory=Event)
    removed: Event = field(default_factory=Event)
    channel_started: Event = field(default_factory=Event)
    release_channel: Event = field(default_factory=Event)
    channel_reads: int = 0
    channel_hz: int | None = None
    registered: int = 0
    frequencies: dict[str, int] = field(default_factory=dict)
    audience: tuple[str, ...] = ("wingman-2", "wingman-3")
    epoch: str = "test-run"
    rows: list[dict[str, object]] = field(default_factory=list)


@pytest.fixture
def service() -> Iterator[tuple[RadioWorker, _Service]]:
    state = _Service()

    class Handler(BaseHTTPRequestHandler):
        def _body(self) -> dict[str, object]:
            return json.loads(self.rfile.read(int(self.headers["Content-Length"])))

        def _reply(self, data: dict[str, object]) -> None:
            payload = json.dumps(data).encode()
            self.send_response(200)
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def do_PUT(self) -> None:
            body = self._body()
            members = body["members"]
            assert isinstance(members, list)
            state.frequencies = {
                member["id"]: member["frequency_hz"] for member in members
            }
            if members:
                state.registered += 1
                state.register_started.set()
                state.release_register.wait(2)
            else:
                state.removed.set()
            self._reply({"ok": True})

        def do_POST(self) -> None:
            body = self._body()
            state.send_started.set()
            state.release_send.wait(2)
            state.rows.append(
                {
                    "seq": len(state.rows) + 1,
                    "from": body["from"],
                    "speech": body["speech"],
                    "data": body["data"],
                    "recipients": state.audience,
                    "frequency_hz": 125_000_000,
                }
            )
            self._reply({"ok": True})

        def do_GET(self) -> None:
            if self.path == "/radio/state":
                hz = state.channel_hz
                state.channel_reads += 1
                state.channel_started.set()
                state.release_channel.wait(2)
                self._reply(
                    {
                        "transmit": {
                            "radio": "Mi-8MT simulated flight",
                            "frequency_hz": hz,
                        }
                        if hz is not None
                        else None
                    }
                )
                return
            if state.stall_receive.is_set():
                state.receive_started.set()
                state.release_receive.wait(2)
            query = parse_qs(urlsplit(self.path).query)
            after = int(query["after"][0])
            self._reply(
                {
                    "epoch": state.epoch,
                    "seq": len(state.rows),
                    "transmissions": state.rows[after:],
                }
            )

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        server_thread = Thread(target=server.serve_forever, daemon=True)
        server_thread.start()
        base_url = f"http://127.0.0.1:{server.server_port}"
        aircraft = AircraftLayerClient(base_url)
        worker = RadioWorker(
            RadioClient(base_url),
            read_simulated_frequency=aircraft.get_simulated_flight_frequency_hz,
        )
        worker.open()
        try:
            yield worker, state
        finally:
            state.release_register.set()
            state.release_send.set()
            state.release_receive.set()
            state.release_channel.set()
            worker.close()
            server.shutdown()
            server_thread.join(2)
            assert state.removed.is_set()


def _receive(
    worker: RadioWorker, mission: int, count: int, numbers: tuple[int, ...] = (2,)
) -> list[RadioCommand]:
    received: list[RadioCommand] = []
    deadline = monotonic() + 2
    while len(received) < count and monotonic() < deadline:
        received.extend(worker.poll(mission, numbers, initial_frequency_hz=125_000_000))
        sleep(0.01)
    return received


def test_mi8_discovers_channel_asynchronously_and_rejects_old_mission_response(
    service: tuple[RadioWorker, _Service],
) -> None:
    worker, state = service
    state.release_register.set()
    state.channel_hz = 1_000_000

    def tick(receipt: float) -> None:
        worker.poll(
            1,
            (2,),
            initial_frequency_hz=None,
            mission_receipt=receipt,
            simulated_flight=True,
        )

    tick(10)
    assert state.channel_started.wait(1)
    state.channel_hz = None
    tick(20)
    state.release_channel.set()
    deadline = monotonic() + 2
    while state.channel_reads < 2:
        assert monotonic() < deadline
        tick(20)
        sleep(0.01)
    assert not worker.tuned(2, 1_000_000)

    state.channel_hz = 1_000_000
    deadline = monotonic() + 2
    while state.frequencies != {"wingman-2": 1_000_000}:
        assert monotonic() < deadline
        tick(20)
        sleep(0.01)
    reads = state.channel_reads
    tick(20)
    assert worker.tuned(2, 1_000_000)
    assert state.channel_reads == reads


def test_delayed_preset_joins_flight_without_replaying_earlier_calls(
    service: tuple[RadioWorker, _Service], caplog: pytest.LogCaptureFixture
) -> None:
    worker, state = service
    state.release_register.set()
    state.release_send.set()

    with caplog.at_level("WARNING", logger="wingbrain.radio_worker"):
        worker.poll(1, (2,), initial_frequency_hz=None)
        worker.poll(1, (2,), initial_frequency_hz=None)
    assert (
        caplog.messages.count(
            "wingman radio waiting for mission R-863 channel 0 frequency"
        )
        == 1
    )
    assert state.removed.wait(1)
    assert not worker.tuned(2, 125_000_000)
    worker.transmit("Earlier flight call", RADIO_CHECK_IN, None, "flight")

    worker.poll(1, (2,), initial_frequency_hz=125_000_000)
    worker.transmit("Flight", RADIO_CHECK_IN, None, "flight")
    assert [call.speech for call in _receive(worker, 1, 1)] == ["Flight"]
    assert [row["speech"] for row in state.rows] == ["Flight"]
    assert state.frequencies == {"wingman-2": 125_000_000}


def test_mission_start_replaces_prior_tuning_with_new_mission_preset(
    service: tuple[RadioWorker, _Service],
) -> None:
    worker, state = service
    state.release_register.set()
    worker.poll(1, (2,), initial_frequency_hz=125_000_000)
    assert state.register_started.wait(1)
    assert state.frequencies == {"wingman-2": 125_000_000}

    worker.retune(2, 125_000_000, 126_000_000)
    worker.poll(1, (2,), initial_frequency_hz=125_000_000)
    assert worker.tuned(2, 126_000_000)

    worker.poll(2, (2,), initial_frequency_hz=None)
    assert state.removed.wait(1)
    assert state.frequencies == {}
    assert not worker.tuned(2, 126_000_000)

    state.register_started.clear()
    worker.poll(2, (2,), initial_frequency_hz=127_000_000)
    assert state.register_started.wait(1)
    assert state.frequencies == {"wingman-2": 127_000_000}
    assert worker.tuned(2, 127_000_000)


def test_slow_registration_and_player_send_do_not_block_crew(
    service: tuple[RadioWorker, _Service],
) -> None:
    worker, state = service
    assert worker.poll(1, (2,), initial_frequency_hz=125_000_000) == []
    assert state.register_started.wait(1)

    start = monotonic()
    worker.transmit("Speed 200", "speed", {"speed_kmh": 200})
    assert worker.poll(1, (2,), initial_frequency_hz=125_000_000) == []
    assert monotonic() - start < 0.5
    state.release_register.set()

    assert state.send_started.wait(1)
    start = monotonic()
    worker.transmit("Speed 210", "speed", {"speed_kmh": 210})
    assert worker.poll(1, (2,), initial_frequency_hz=125_000_000) == []
    assert monotonic() - start < 0.5
    state.release_send.set()

    assert [cmd.slots for cmd in _receive(worker, 1, 2)] == [
        {"speed_kmh": 200},
        {"speed_kmh": 210},
    ]


def test_radio_addresses_intersect_frequency_audience_and_current_roster(
    service: tuple[RadioWorker, _Service],
) -> None:
    worker, state = service
    active = (2, 4)
    state.release_register.set()
    state.release_send.set()
    worker.poll(1, active, initial_frequency_hz=125_000_000)
    worker.transmit("Three, speed 100", "speed", {"speed_kmh": 100}, 3)
    worker.transmit("Four, speed 100", "speed", {"speed_kmh": 100}, 4)
    worker.transmit("Two, speed 100", "speed", {"speed_kmh": 100}, 2)
    worker.transmit("Flight", RADIO_CHECK_IN, None, "flight")
    assert _receive(worker, 1, 2, active) == [
        RadioCommand(
            "Two, speed 100",
            "speed",
            {"speed_kmh": 100},
            frozenset({2}),
            2,
            ("test-run", 3),
            125_000_000,
        ),
        RadioCommand(
            "Flight",
            RADIO_CHECK_IN,
            None,
            frozenset({2}),
            "flight",
            ("test-run", 4),
            125_000_000,
        ),
    ]


def test_invalid_wire_origins_never_reach_crew_dispatch(
    service: tuple[RadioWorker, _Service],
) -> None:
    worker, state = service
    state.release_register.set()
    state.release_send.set()
    worker.poll(1, (2,), initial_frequency_hz=125_000_000)
    worker.transmit("Speed 200", "speed", None)
    assert _receive(worker, 1, 1)[0].speech == "Speed 200"

    bad_row = {
        "from": "player",
        "speech": "Speed 999",
        "data": {"command": "speed", "slots": None},
        "recipients": ["wingman-2"],
    }
    origins = [
        {},
        *(
            {"frequency_hz": hz}
            for hz in (None, False, 0, -1, "125000000", 125000000.0)
        ),
    ]
    for fields in origins:
        state.rows.append({**bad_row, **fields, "seq": len(state.rows) + 1})
    worker.transmit("Speed 210", "speed", None)
    received = _receive(worker, 1, 1)
    assert [(call.speech, call.frequency_hz) for call in received] == [
        ("Speed 210", 125_000_000),
    ]


def test_mission_change_drops_pending_player_calls(
    service: tuple[RadioWorker, _Service],
) -> None:
    worker, state = service
    worker.poll(1, (2,), initial_frequency_hz=125_000_000)
    assert state.register_started.wait(1)

    worker.transmit("Old", "speed", None)
    worker.poll(2, (2,), initial_frequency_hz=125_000_000)
    worker.transmit("New", "speed", None)
    state.release_register.set()
    state.release_send.set()

    assert [cmd.speech for cmd in _receive(worker, 2, 1)] == ["New"]
    assert [row["speech"] for row in state.rows] == ["New"]


def test_slow_receive_does_not_block_crew(
    service: tuple[RadioWorker, _Service],
) -> None:
    worker, state = service
    state.release_register.set()
    state.stall_receive.set()
    worker.poll(1, (2,), initial_frequency_hz=125_000_000)
    assert state.receive_started.wait(1)

    start = monotonic()
    assert worker.poll(1, (2,), initial_frequency_hz=125_000_000) == []
    assert monotonic() - start < 0.5


def test_mission_change_discards_in_flight_player_result(
    service: tuple[RadioWorker, _Service],
) -> None:
    worker, state = service
    state.release_register.set()
    worker.poll(1, (2,), initial_frequency_hz=125_000_000)
    worker.transmit("Old", "speed", None)
    assert state.send_started.wait(1)

    worker.poll(2, (2,), initial_frequency_hz=125_000_000)
    worker.transmit("New", "speed", None)
    state.release_send.set()

    assert [cmd.speech for cmd in _receive(worker, 2, 1)] == ["New"]


def test_service_restart_refreshes_membership_and_resets_receive_cursor(
    service: tuple[RadioWorker, _Service],
) -> None:
    worker, state = service
    state.release_register.set()
    state.release_send.set()
    worker.poll(1, (2,), initial_frequency_hz=125_000_000)
    worker.transmit("Before restart", "speed", None)
    assert [cmd.speech for cmd in _receive(worker, 1, 1)] == ["Before restart"]
    prior_registrations = state.registered

    state.epoch = "after-restart"
    state.rows.clear()
    deadline = monotonic() + 2
    while state.registered == prior_registrations and monotonic() < deadline:
        worker.poll(1, (2,), initial_frequency_hz=125_000_000)
        sleep(0.01)
    assert state.registered > prior_registrations

    worker.transmit("After restart", "speed", None)
    assert [cmd.speech for cmd in _receive(worker, 1, 1)] == ["After restart"]


@pytest.mark.parametrize(
    ("heard", "retuned", "eligible"),
    [
        (True, False, True),
        (False, False, False),
        (True, True, False),
    ],
)
def test_three_retains_fours_delivery_and_current_radio_eligibility(
    service: tuple[RadioWorker, _Service], heard: bool, retuned: bool, eligible: bool
) -> None:
    worker, state = service
    state.release_register.set()
    state.release_send.set()
    if heard:
        state.audience = (*state.audience, "wingman-4")
    active = (2, 3, 4)
    worker.poll(1, active, initial_frequency_hz=125_000_000)
    if retuned:
        worker.retune(4, 125_000_000, 126_000_000)
    worker.transmit("Three, heading 320", "wingman_heading", {"heading_deg": 320}, 3)
    calls = _receive(worker, 1, 1, active)
    assert len(calls) == 1
    assert calls[0].recipients == frozenset({3})
    assert calls[0].four_heard is eligible


@pytest.mark.parametrize("sender", ["player", "petrovich", "wingman-2"])
def test_new_command_paths_require_matching_one_use_receipt(
    monkeypatch: pytest.MonkeyPatch, sender: str
) -> None:
    client = RadioClient("http://radio.invalid")
    frequency = 125_000_000
    members = ((2, frequency), (3, frequency))
    mission_receipt = 10.0
    epoch = "current"
    seq = 0
    rows: list[dict[str, object]] = []
    data: dict[str, object] = (
        {"kind": "wingman_command", "order": {"kind": "fly", "heading_deg": 110}}
        if sender == "player"
        else {"command": "wingman_heading", "slots": {"heading_deg": 110}}
    )

    def request(method: str, _path: str, _payload=None, **_kwargs):
        if method == "PUT":
            return {"ok": True}
        if method == "GET":
            return {"epoch": epoch, "seq": seq, "transmissions": rows}
        assert method == "POST"
        return {
            "epoch": epoch,
            "seq": seq,
            "frequency_hz": frequency,
            "playback_queued": False,
        }

    def poll():
        return client.poll(1, members, mission_receipt=mission_receipt)

    def returned(**changes: object) -> dict[str, object]:
        return {
            "seq": seq,
            "from": sender,
            "sender_host": client._host,
            "speech": "Fly course",
            "data": data,
            "frequency_hz": frequency,
            "recipients": ["wingman-3"],
            **changes,
        }

    monkeypatch.setattr(client, "_request", request)
    assert poll() == []
    seq = 1
    rows = [returned()]
    assert poll() == []

    seq = 2
    assert client.send(sender, "Fly course", data, record_command=True) is not None
    wrong_payload = (
        {"kind": "wingman_command", "order": {"kind": "fly", "heading_deg": 111}}
        if sender == "player"
        else {"command": "wingman_heading", "slots": {"heading_deg": 111}}
    )
    correct = returned()
    rows = [
        returned(data=wrong_payload),
        returned(frequency_hz=frequency + 1),
        correct,
        correct,
    ]
    [call] = poll()
    assert isinstance(call, RadioCommand)
    assert call.sender == sender
    assert call.recipients == {3}
    assert poll() == []

    seq = 3
    assert client.send(sender, "Fly course", data, record_command=True) is not None
    rows = [returned()]
    mission_receipt = 11.0
    assert poll() == []
    assert poll() == []

    seq = 4
    assert client.send(sender, "Fly course", data, record_command=True) is not None
    rows = [returned()]
    epoch = "next"
    assert poll() == []


def test_only_petrovich_may_send_existing_structured_contact_reports(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client = RadioClient("http://radio.invalid")
    frequency = 125_000_000
    members = ((2, frequency), (3, frequency))
    rows: list[dict[str, object]] = []

    def request(method: str, _path: str, _payload=None, **_kwargs):
        if method == "PUT":
            return {"ok": True}
        return {"epoch": "current", "seq": len(rows), "transmissions": rows}

    monkeypatch.setattr(client, "_request", request)
    assert client.poll(1, members) == []
    report = TargetReport("01" * 16, 50.0, 60.0, 0.0, 50.0, 2.0, "OP_ARMORED", 2, True)
    row = {
        "sender_host": client._host,
        "speech": "Target report",
        "data": report.wire(),
        "frequency_hz": frequency,
        "recipients": ["wingman-3"],
    }
    rows.append({**row, "from": "wingman-2", "seq": 1})
    assert client.poll(1, members) == []
    rows.append({**row, "from": "petrovich", "seq": 2})
    [call] = client.poll(1, members)
    assert isinstance(call, RadioContactCall)
    assert call.report == report
