from __future__ import annotations

from dataclasses import dataclass, field

import pytest

from wingbrain.radio_client import RadioClient, RadioRecoveryCall
from wingbrain.radio_worker import RadioWorker
from wingbrain.recovery_message import FLARE_COLORS, RecoveryMessage
from wingbrain.recovery_radio import (
    FLARE_DELAY_S,
    REQUEST_WAIT_S,
    SEARCH_S,
    AircraftPosition,
    RecoveryRadio,
)

FREQUENCY = 125_000_000


class Worker(RadioWorker):
    def __init__(self) -> None:
        super().__init__(RadioClient("http://unused"))
        self.sent: list[tuple[str, RecoveryMessage, int | None]] = []

    @property
    def epoch(self) -> str:
        return "epoch"

    def recovery_frequency(self, number: int) -> int:
        return FREQUENCY

    def transmit_recovery(
        self,
        speech: str,
        message: RecoveryMessage,
        *,
        actor: int | None = None,
        petrovich: bool = False,
        expected_hz: int | None = None,
    ) -> bool:
        assert expected_hz in (FREQUENCY, FREQUENCY + 500)
        self.sent.append((speech, message, actor))
        return True


@dataclass
class Fixture:
    now: float = 100.0
    worker: Worker = field(default_factory=Worker)
    members: dict[int, object] = field(
        default_factory=lambda: {3: object(), 4: object()}
    )
    presentation: list[dict[str, object]] = field(default_factory=list)
    moves: list[tuple[int, str, int | None, int | None]] = field(default_factory=list)
    visible_cue: tuple[float, float] | None = None
    state: dict[int, dict[str, object]] = field(
        default_factory=lambda: {4: {"episode": 10, "lead": 3, "visual": False}}
    )
    reject_dcs: bool = False

    def __post_init__(self) -> None:
        self.radio = RecoveryRadio(
            self.worker,
            now=lambda: self.now,
            player=lambda: 1,
            source=lambda number: AircraftPosition(
                number, "Mi-24P" if number == 1 else "Mi-8MT", 1500, 1000, 200, self.now
            ),
            status=lambda number, _now: self.state.get(number, {}),
            move=self._move,
            sighting=lambda *_: self.visible_cue,
            present=self._present,
            dispatch=self._dispatch,
        )
        self.radio.refresh(5, 0.0, self.members)

    def _move(
        self,
        actor: int,
        operation: str,
        _now: float,
        *,
        episode: int | None = None,
        x: int | None = None,
        z: int | None = None,
    ) -> bool:
        self.moves.append((actor, operation, x, z))
        return True

    def _present(self, message: dict[str, object]) -> None:
        self.presentation.append(message)
        if self.reject_dcs:
            raise OSError("presentation offline")

    def _dispatch(self, actor: int | None) -> None:
        self.radio.action(actor, "respond", None)
        self.radio.action(actor, "receive", None)
        self.radio.action(actor, "flare_cue", 10)

    def receive(
        self,
        sender: str,
        message: RecoveryMessage,
        *recipients: int,
        cockpit_heard: bool = False,
    ) -> None:
        self.radio.receive(
            RadioRecoveryCall(
                message,
                sender,
                frozenset(recipients),
                ("epoch", 100),
                FREQUENCY + 500,
                cockpit_heard,
            )
        )


def test_stores_and_spends_separate_flare_stocks_by_color() -> None:
    f = Fixture()
    for number in range(1, 10):
        request = RecoveryMessage("request_flare", 3, number)
        f.receive("wingman-4", request, 3)
    assert [row["color"] for row in f.presentation] == [
        color for color in FLARE_COLORS for _ in range(2)
    ]
    assert [sent.color for _, sent, _ in f.worker.sent] == [
        row["color"] for row in f.presentation
    ]
    f.receive("wingman-4", RecoveryMessage("request_flare", 3, 5), 3)
    assert len(f.presentation) == 8
    assert f.worker.sent[-1][1].color == f.presentation[4]["color"]
    f.receive("wingman-4", RecoveryMessage("request_flare", 1, 1, cockpit=True))
    assert len(f.presentation) == 8
    f.receive(
        "wingman-4",
        RecoveryMessage("request_flare", 1, 1, cockpit=True),
        cockpit_heard=True,
    )
    assert f.presentation[-1]["number"] == 1 and f.presentation[-1]["color"] == "red"
    assert len(f.radio.effects()) == 9
    f.radio.refresh(5, 100.0, f.members)
    assert not f.radio.effects()
    f.receive("wingman-4", RecoveryMessage("request_flare", 3, 1), 3)
    assert len(f.presentation) == 10 and f.presentation[-1]["color"] == "red"


def test_partial_presentation_reuses_single_modeled_cue_and_release() -> None:
    f = Fixture(reject_dcs=True)
    request = RecoveryMessage("request_flare", 3, 5)
    f.receive("wingman-4", request, 3)
    f.receive("wingman-4", request, 3)
    assert len(f.presentation) == len(f.radio.effects()) == 1
    assert [message.color for _, message, _ in f.worker.sent] == ["red", "red"]


def test_radio_report_acknowledgement_and_flare_require_active_request() -> None:
    f = Fixture()
    assert f.radio.action(4, "search", 10)["ok"]
    assert not f.radio.action(4, "request", 10)["ok"]
    f.now += SEARCH_S
    assert f.radio.action(4, "request", 10)["ok"]
    request = f.worker.sent[-1][1].request
    f.receive("wingman-3", RecoveryMessage("position", 4, request + 1, 101, 202), 4)
    assert len(f.moves) == 1
    f.receive("wingman-3", RecoveryMessage("position", 4, request, 101, 202), 4)
    assert f.moves[-1] == (4, "search", 101, 202)
    assert f.worker.sent[-1][1].code == "copy"
    f.now += FLARE_DELAY_S
    assert f.radio.action(4, "flare", 10)["ok"]
    f.receive("wingman-3", RecoveryMessage("flare", 4, request, color="green"), 4)
    assert len(f.moves) == 2  # A heard color supplies no sighting.
    f.visible_cue = (137.6, 248.1)
    f.radio.poll()
    assert f.moves[-1] == (4, "search", 138, 248)
    f.now += REQUEST_WAIT_S
    assert not f.radio.action(4, "fallback", 10)["ok"]


def test_fallback_requires_the_same_unanswered_episode() -> None:
    f = Fixture()
    f.radio.action(4, "search", 10)
    f.now += SEARCH_S
    f.radio.action(4, "request", 10)
    f.now += REQUEST_WAIT_S
    assert not f.radio.action(4, "fallback", 9)["ok"]
    assert f.radio.action(4, "fallback", 10)["ok"]
    assert f.moves[-1] == (4, "fallback", None, None)


@pytest.mark.parametrize("operation", ["rendezvous", "recall"])
def test_rendezvous_requires_received_player_order(operation: str) -> None:
    f = Fixture()
    order = RecoveryMessage(operation, "flight", 0, 600, 700)
    f.receive("player", order)
    assert not f.moves
    f.receive("player", order, 3, 4)
    assert f.moves == [(3, operation, 600, 700)]
    assert RecoveryMessage.from_wire(order.wire(), "wingman-3") is None


def test_real_radio_only_delivers_heard_and_locally_submitted_recovery(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from http.server import ThreadingHTTPServer
    from importlib import import_module
    from pathlib import Path
    from threading import Thread

    monkeypatch.syspath_prepend(
        str(Path(__file__).resolve().parents[2] / "radio" / "src")
    )
    service = import_module("flight_radio.service")
    make_handler = import_module("flight_radio.__main__").make_handler
    cockpit_hz = FREQUENCY
    radio = service.Radio(
        lambda: service.PlayerRadio(cockpit_hz, cockpit_hz), lambda *_: False
    )
    with ThreadingHTTPServer(("127.0.0.1", 0), make_handler(radio)) as server:
        server_thread = Thread(target=server.serve_forever)
        server_thread.start()
        client = RadioClient(f"http://127.0.0.1:{server.server_port}")
        members = ((3, FREQUENCY + 2_000_000), (4, FREQUENCY))
        try:
            assert not client.poll(5, members)
            one = RecoveryMessage("request_flare", 1, 1, cockpit=True)
            untrusted = client.send("wingman-4", "One, signal flare.", one.wire())
            assert untrusted is not None
            assert not client.poll(5, members)
            sent = client.send(
                "wingman-4", "One, signal flare.", one.wire(), record_command=True
            )
            assert sent is not None and not sent.playback_queued
            heard = client.poll(5, members)
            assert len(heard) == 1
            assert isinstance(heard[0], RadioRecoveryCall) and heard[0].cockpit_heard
            assert not heard[0].recipients
            assert not client.poll(5, members)
            three = RecoveryMessage("request_flare", 3, 2)
            assert client.send(
                "wingman-4", "Three, signal flare.", three.wire(), record_command=True
            )
            assert not client.poll(5, members)
            cockpit_hz += 2_000_000
            assert client.send(
                "wingman-4", "One, signal flare.", one.wire(), record_command=True
            )
            assert not client.poll(5, members)
        finally:
            client.close()
            server.shutdown()
            server_thread.join()
