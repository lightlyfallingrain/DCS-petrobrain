from __future__ import annotations

import threading
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from http.server import ThreadingHTTPServer
from importlib import import_module
from pathlib import Path
from time import monotonic, sleep

import pytest
from test_radio_replies import _session
from test_wingbrain_lifecycle import FakeFeeds
from test_wingbrain_radio import Radio, _manager, _rules

from belief.briefing import BriefingState
from rules.engine import run_rule
from rules.loader import DEFAULT_RULES_DIR
from wingbrain.radio import WingmanRadio, WingmanSpeech
from wingbrain.radio_client import (
    RADIO_CHECK_IN,
    RADIO_SAY_AGAIN,
    RadioClient,
    RadioCommand,
)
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


@pytest.mark.parametrize("sent", [True, False, None])
def test_custom_lua_readback_controls_retune(tmp_path: Path, sent: bool | None) -> None:
    rules = _rules(
        tmp_path,
        """
when.speech("wingman_radio_channel",
    "set radio channel <channel:quantity> <radio:radio_name>",
    "wingman", function() end)
when.speech("backup_radio", "switch to backup", "wingman", function()
    if wingman.set_radio_channel("R-863", 3).queued then say("Going to backup.") end
end)
""",
    )
    harness = Radio(rules, _manager(FakeFeeds(), "Two", "Three"))
    replies, speech, _, _ = _session()
    old_hz, new_hz = 125_000_000, 126_000_000
    briefing = BriefingState(radio_presets_hz=(("R-863", 3, new_hz),))
    tuning = []
    dispatcher = WingmanRadio(
        lambda: harness.rule_set,
        harness.sandbox,
        harness.ctx.wingman_scope,
        None,
        replies=replies,
        preset_frequency=briefing.radio_preset_hz,
        retune=lambda number, origin, destination: tuning.append(
            (number, origin, destination)
        ),
    )
    recipients = frozenset({2})
    assert not dispatcher.receive(
        RadioCommand(
            "Two, set radio channel 3 R-863",
            "wingman_radio_channel",
            {"channel": 3, "radio": "R-863"},
            recipients,
            2,
            ("radio", 1),
            old_hz,
        )
    )
    replies.poll()
    assert speech.queued == []
    assert tuning == []
    assert not dispatcher.command("switch to backup", "backup_radio", False, None)
    assert not dispatcher.receive(
        RadioCommand(
            "Two, switch to backup",
            "backup_radio",
            None,
            recipients,
            2,
            ("radio", 2),
            old_hz,
        )
    )
    replies.poll()
    (reply,) = speech.queued
    assert (reply.number, reply.text) == (2, "Two, Going to backup.")
    assert tuning == []
    assert reply.claim()
    reply.done(sent)
    replies.poll()
    assert tuning == ([] if sent is None else [(2, old_hz, new_hz)])


@pytest.mark.parametrize("delay", [0, 2])
def test_custom_trigger_cannot_leave_unacknowledged_retune(
    tmp_path: Path, delay: int
) -> None:
    rules = _rules(
        tmp_path,
        f"""
trigger.register("switch-radio")
when.speech("backup_radio", "switch to backup", "wingman", function()
    trigger.fire("switch-radio", {delay})
end)
when.trigger("switch-radio", "wingman", function()
    if wingman.set_radio_channel("R-863", 3).queued then
        local missing
        say(missing + 1)
    end
end)
""",
    )
    harness = Radio(rules, _manager(FakeFeeds(), "Two", "Three"))
    replies, speech, _, _ = _session()
    tuning = []
    presets = []

    def preset_frequency(radio: str, channel: int) -> int:
        presets.append((radio, channel))
        return 126_000_000

    dispatcher = WingmanRadio(
        lambda: harness.rule_set,
        harness.sandbox,
        harness.ctx.wingman_scope,
        None,
        replies=replies,
        preset_frequency=preset_frequency,
        retune=lambda number, origin, destination: tuning.append(
            (number, origin, destination)
        ),
    )
    assert dispatcher.receive(
        RadioCommand(
            "Two, switch to backup",
            "backup_radio",
            None,
            frozenset({2}),
            2,
            ("radio", 1),
            125_000_000,
        )
    ) is (delay == 0)
    if delay:
        harness.rule_set.advance_delayed_triggers(100.0, harness.sandbox, None)
        harness.rule_set.advance_delayed_triggers(102.0, harness.sandbox, None)
    assert presets == ([] if delay else [("R-863", 3)])
    replies.poll()
    assert speech.queued == []
    assert tuning == []


def test_radio_actions_are_local_to_the_running_dispatch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    rules = _rules(
        tmp_path,
        """
when.speech("flight_call", "flight call", "wingman", function() end)
when.speech("cockpit_call", "cockpit call", "always", function()
    say(tostring(wingman.set_radio_channel("R-863", 3).queued))
    say(wingman.request_formation("wedge").reason or "formation requested")
end)
""",
    )
    feeds = FakeFeeds()
    harness = Radio(rules, _manager(feeds, "Two", "Three"))
    replies, speech, _, _ = _session()
    presets: list[tuple[str, int]] = []
    formations: list[str] = []
    tune = []

    def preset_frequency(radio: str, channel: int) -> int:
        presets.append((radio, channel))
        return 126_000_000

    def request_formation(preset: str) -> bool:
        formations.append(preset)
        return True

    dispatcher = WingmanRadio(
        lambda: harness.rule_set,
        harness.sandbox,
        harness.ctx.wingman_scope,
        None,
        flight_numbers=lambda: (2, 3),
        request_formation=request_formation,
        replies=replies,
        preset_frequency=preset_frequency,
        retune=lambda number, origin, destination: tune.append(
            (number, origin, destination)
        ),
    )
    radio_active, allow_handler = threading.Event(), threading.Event()
    cockpit_thread = threading.current_thread()
    run_with_budget = harness.sandbox.run_with_budget

    @contextmanager
    def pause_radio_handler(budget: int) -> Iterator[None]:
        if threading.current_thread() is not cockpit_thread:
            radio_active.set()
            assert allow_handler.wait(2)
        with run_with_budget(budget):
            yield

    monkeypatch.setattr(harness.sandbox, "run_with_budget", pause_radio_handler)
    call = RadioCommand(
        "Flight, flight call",
        "flight_call",
        None,
        frozenset({2, 3}),
        "flight",
        ("radio", 1),
        125_000_000,
    )
    with ThreadPoolExecutor(max_workers=1) as pool:
        radio_result = pool.submit(dispatcher.receive, call)
        try:
            assert radio_active.wait(2)
            outcome = run_rule(harness.rule_set, "cockpit_call", None, harness.sandbox)
            assert not outcome.error
            assert outcome.lines == ["false", "NO_RADIO_CALL"]
        finally:
            allow_handler.set()
        assert not radio_result.result(timeout=2)

    replies.poll()
    assert speech.queued == []
    assert presets == formations == tune == []


@pytest.mark.parametrize("channel", [10**24, -(10**24)])
def test_oversized_radio_channel_is_silent(channel: int) -> None:
    harness = Radio(DEFAULT_RULES_DIR, _manager(FakeFeeds(), "Two"))
    replies, speech, _, _ = _session()
    presets = []
    tuning = []
    dispatcher = WingmanRadio(
        lambda: harness.rule_set,
        harness.sandbox,
        harness.ctx.wingman_scope,
        None,
        replies=replies,
        preset_frequency=lambda radio, channel: presets.append((radio, channel)),
        retune=lambda number, origin, destination: tuning.append(
            (number, origin, destination)
        ),
    )
    assert not dispatcher.receive(
        RadioCommand(
            "Two, set radio channel R-863",
            "wingman_radio_channel",
            {"channel": channel, "radio": "R-863"},
            frozenset({2}),
            2,
            ("radio", 1),
            125_000_000,
        )
    )
    replies.poll()
    assert speech.queued == []
    assert presets == tuning == []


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


def test_say_again_repeats_latest_full_status_after_callsign_acknowledgements(
    monkeypatch,
) -> None:
    monkeypatch.syspath_prepend(
        str(Path(__file__).resolve().parents[2] / "radio" / "src")
    )
    radio_type = import_module("flight_radio.service").Radio
    make_handler = import_module("flight_radio.__main__").make_handler
    hz = 125_000_000
    heard = []

    def speak(text, _frequency, correlation):
        heard.append(text)
        if correlation is not None:
            replies.playback_ended(correlation, monotonic())
        return correlation is not None

    radio = radio_type(lambda: hz, speak)
    with ThreadingHTTPServer(("127.0.0.1", 0), make_handler(radio)) as server:
        serving = threading.Thread(target=server.serve_forever)
        serving.start()
        client = RadioClient(f"http://127.0.0.1:{server.server_port}")
        worker = RadioWorker(client)
        speech = WingmanSpeech(client)
        replies = WingmanReplies(
            speech,
            scheduler=ReplyScheduler(
                gap_s=0, reply_timeout_s=1, playback_timeout_s=2, exchange_timeout_s=6
            ),
        )
        harness = Radio(DEFAULT_RULES_DIR, _manager(FakeFeeds(), "Two", "Three"))
        wingmen = {wingman.number: wingman for wingman in harness.manager.wingbrains}
        dispatcher = WingmanRadio(
            lambda: harness.rule_set,
            harness.sandbox,
            harness.ctx.wingman_scope,
            speech.say,
            replies=replies,
            status=lambda number: f"Status {number}.",
        )
        mission = 1

        def tick() -> None:
            replies.refresh(mission, wingmen)
            for call in worker.poll(
                mission, tuple(wingmen), initial_frequency_hz=hz, identities=wingmen
            ):
                assert call.token != RADIO_SAY_AGAIN
                assert dispatcher.receive(call) is False
            replies.poll()

        worker.open()
        speech.open()
        try:
            _until(tick, lambda: worker.epoch is not None)
            worker.transmit("Flight, status", "wingman_status", None, "flight")
            _until(tick, lambda: len(heard) == 2)
            assert heard == ["Two, Status 2.", "Three, Status 3."]
            worker.transmit("Flight", RADIO_CHECK_IN, None, "flight")
            _until(tick, lambda: len(heard) == 4)
            assert heard[-2:] == ["Two.", "Three."]
            worker.transmit("Say again", RADIO_SAY_AGAIN, None)
            _until(tick, lambda: len(heard) == 5)
            assert heard[-1] == "Three, Status 3."

            speech.say(2, "Two, later report.", "status")
            _until(tick, lambda: len(heard) == 6)
            worker.transmit("Three, say again", RADIO_SAY_AGAIN, None, 3)
            _until(tick, lambda: len(heard) == 7)
            assert heard[-1] == "Three, Status 3."
            worker.transmit("Say again", RADIO_SAY_AGAIN, None)
            _until(tick, lambda: len(heard) == 8)
            assert heard[-1] == "Two, later report."

            mission += 1
            _until(tick, lambda: client._recall_floor == radio.state()["seq"])
            assert (
                client.transmit("player", "Say again", {"command": RADIO_SAY_AGAIN})
                is None
            )
            assert len(heard) == 8
        finally:
            speech.close()
            worker.close()
            server.shutdown()
            serving.join()
