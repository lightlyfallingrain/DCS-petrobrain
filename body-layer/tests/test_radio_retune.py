from __future__ import annotations

import threading
from collections.abc import Callable
from http.server import ThreadingHTTPServer
from importlib import import_module
from pathlib import Path
from time import monotonic, sleep

from test_wingbrain_lifecycle import FakeFeeds
from test_wingbrain_radio import Radio, _manager

from belief.briefing import BriefingState
from rules.loader import DEFAULT_RULES_DIR
from wingbrain.radio import WingmanRadio, WingmanSpeech
from wingbrain.radio_client import RADIO_CHECK_IN, RadioClient
from wingbrain.radio_exchange import ReplyScheduler
from wingbrain.radio_replies import WingmanReplies
from wingbrain.radio_worker import RadioWorker


def _until(tick: Callable[[], None], condition: Callable[[], bool]) -> None:
    deadline = monotonic() + 2
    while monotonic() < deadline:
        tick()
        if condition():
            return
        sleep(0.01)
    raise AssertionError("radio exchange did not reach expected state")


def test_preset_ack_precedes_retune_and_check_in_is_explicit(monkeypatch) -> None:
    # Loop back through the independent radio's real HTTP implementation.
    monkeypatch.syspath_prepend(
        str(Path(__file__).resolve().parents[2] / "radio" / "src")
    )
    radio_type = import_module("flight_radio.service").Radio
    make_handler = import_module("flight_radio.__main__").make_handler
    old_hz, new_hz = 125_000_000, 126_000_000
    player_hz = old_hz
    now = 0.0
    heard: list[tuple[str, int, int]] = []
    changing = threading.Event()
    release_registration = threading.Event()
    commands: list[tuple[str, frozenset[int]]] = []

    def speak(text: str, frequency_hz: int, correlation_id: str | None) -> bool:
        registered = frequencies()["wingman-2"]
        heard.append((text, frequency_hz, registered))
        if correlation_id is not None:
            replies.playback_ended(correlation_id, now)
        return correlation_id is not None

    radio = radio_type(lambda: player_hz, speak)
    register = radio.register

    def delayed_registration(host, members) -> None:
        if members.get("wingman-2") == new_hz and not release_registration.is_set():
            changing.set()
            release_registration.wait(2)
        register(host, members)

    radio.register = delayed_registration

    def frequencies() -> dict[str, int]:
        registered = radio.state()["members"]
        return next(iter(registered.values()), {})

    with ThreadingHTTPServer(("127.0.0.1", 0), make_handler(radio)) as server:
        serving = threading.Thread(target=server.serve_forever)
        serving.start()
        client = RadioClient(f"http://127.0.0.1:{server.server_port}")
        worker = RadioWorker(client)
        speech = WingmanSpeech(client)
        replies = WingmanReplies(
            speech,
            clock=lambda: now,
            scheduler=ReplyScheduler(
                gap_s=2, reply_timeout_s=3, playback_timeout_s=5, exchange_timeout_s=30
            ),
            tuned=worker.tuned,
        )
        harness = Radio(DEFAULT_RULES_DIR, _manager(FakeFeeds(), "Two", "Three"))
        wingmen = {wingman.number: wingman for wingman in harness.manager.wingbrains}
        briefing = BriefingState(radio_presets_hz=(("R-863", 3, new_hz),))
        dispatcher = WingmanRadio(
            lambda: harness.rule_set,
            harness.sandbox,
            harness.ctx.wingman_scope,
            speech.say,
            replies=replies,
            preset_frequency=briefing.radio_preset_hz,
            retune=worker.retune,
        )
        worker.open()
        speech.open()

        def tick() -> None:
            replies.refresh(1, wingmen)
            for call in worker.poll(
                1,
                tuple(sorted(wingmen)),
                initial_frequency_hz=old_hz,
                identities=wingmen,
            ):
                commands.append((call.token, call.recipients))
                assert dispatcher.receive(call) is False
            replies.poll()

        try:
            _until(
                tick,
                lambda: frequencies() == {"wingman-2": old_hz, "wingman-3": old_hz},
            )
            worker.transmit(
                "Two, set radio channel 9 R-863",
                "wingman_radio_channel",
                {"channel": 9, "radio": "R-863"},
                2,
            )
            _until(tick, lambda: len(commands) == 1)
            assert heard == []
            assert frequencies()["wingman-2"] == old_hz

            worker.transmit(
                "Two, set radio channel 3 R-863",
                "wingman_radio_channel",
                {"channel": 3, "radio": "R-863"},
                2,
            )
            _until(tick, changing.is_set)
            assert heard == [("Two, Channel 3, R 8 6 3.", old_hz, old_hz)]
            assert frequencies()["wingman-2"] == old_hz

            stale = radio.transmit(
                "player",
                "Two, speed 120",
                {
                    "command": "wingman_speed",
                    "slots": {"speed_kmh": 120},
                    "addressee": 2,
                },
                None,
            )
            assert "wingman-2" in stale["recipients"]
            release_registration.set()
            _until(
                tick,
                lambda: (
                    frequencies() == {"wingman-2": new_hz, "wingman-3": old_hz}
                    and client._after >= stale["seq"]
                ),
            )
            now = 3
            tick()
            assert harness.queued() == []
            assert len(heard) == 1

            player_hz = new_hz
            worker.transmit("Flight", RADIO_CHECK_IN, None, "flight")
            _until(tick, lambda: len(heard) == 2)
            assert commands[-1] == (RADIO_CHECK_IN, frozenset({2}))
            assert heard[-1] == ("Two.", new_hz, new_hz)
            assert harness.queued() == []
            assert all(token != "wingman_speed" for token, _ in commands)

            with radio._lock:
                radio._epoch = "new-service"
                radio._members.clear()
            _until(
                tick,
                lambda: frequencies() == {"wingman-2": new_hz, "wingman-3": old_hz},
            )
            # A reused flight number belongs to a fresh radio member.
            wingmen[2] = _manager(FakeFeeds(), "Replacement").wingbrains[0]
            _until(
                tick,
                lambda: frequencies() == {"wingman-2": old_hz, "wingman-3": old_hz},
            )
        finally:
            release_registration.set()
            speech.close()
            worker.close()
            server.shutdown()
            serving.join()
