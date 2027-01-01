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

from aircraft_client import AircraftLayerClient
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
    local result = radio.after_readback(function()
        local preset = radio.channel_frequency("R-863", 3)
        radio.set_frequency(preset.frequency_hz)
    end)
    if result.queued then say("Going to backup.") end
end)
""",
    )
    harness = Radio(rules, _manager(FakeFeeds(), "Two", "Three"))
    replies, speech, clock, _ = _session()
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
    assert tuning == ([(2, old_hz, new_hz)] if sent is False else [])
    clock.now = 1
    replies.playback_ended(reply.correlation_id, clock.now)
    replies.poll()
    assert tuning == ([(2, old_hz, new_hz)] if sent is not None else [])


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
    local result = radio.after_readback(function()
        local preset = radio.channel_frequency("R-863", 3)
        radio.set_frequency(preset.frequency_hz)
    end)
    if result.queued then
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
    assert presets == []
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
    say(tostring(radio.after_readback(function() end).queued))
    say(wingman.set_formation("wedge", nil, "immediate").reason or "formation requested")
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


@pytest.mark.parametrize(
    ("radio", "aircraft", "expected_radio", "readback"),
    [
        (None, "Mi-24P", "R-863", "Two, channel 3."),
        ("R-828", "Mi-24P", "R-828", "Two, channel 3 on R 8 2 8."),
        (None, "Mi-8MT", None, "Two, channel 3."),
    ],
)
def test_shipped_lua_looks_up_each_preset_after_its_own_playback(
    radio: str | None,
    aircraft: str,
    expected_radio: str | None,
    readback: str,
) -> None:
    harness = Radio(DEFAULT_RULES_DIR, _manager(FakeFeeds(), "Two", "Three"))
    replies, speech, clock, _ = _session()
    old_hz, new_hz = 125_000_000, 126_000_000
    lookups = []
    tuning = []

    def preset_frequency(name: str, channel: int) -> int:
        lookups.append((name, channel))
        return new_hz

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
        wingman_type=lambda _: aircraft,
    )
    slots = {"channel": 3} if radio is None else {"channel": 3, "radio": radio}
    dispatcher.receive(
        RadioCommand(
            "Flight, set radio channel 3",
            "wingman_radio_channel",
            slots,
            frozenset({2, 3}),
            "flight",
            ("radio", 1),
            old_hz,
        )
    )
    for index, (number, text) in enumerate(((2, readback), (3, "Three."))):
        replies.poll()
        delivery = speech.queued[-1]
        assert (delivery.number, delivery.text) == (number, text)
        assert delivery.claim()
        delivery.done(True)
        replies.poll()
        assert len(tuning) == len(lookups) == (index if expected_radio else 0)
        replies.playback_ended(delivery.correlation_id, clock.now)
        replies.poll()
        if expected_radio is None:
            error = speech.queued[-1]
            assert error.text == "petrobrain error - no radio channel data"
            assert error.claim()
            error.done(True)
            replies.playback_ended(error.correlation_id, clock.now)
        clock.now += 2
    if expected_radio:
        assert lookups == [(expected_radio, 3)] * 2
        assert tuning == [(2, old_hz, new_hz), (3, old_hz, new_hz)]
    else:
        assert lookups == tuning == []


@pytest.mark.parametrize(
    "failure",
    [
        "interrupted",
        "unqueued",
        "failed",
        "superseded",
        "replaced",
        "mission",
        "reload",
        "expired",
    ],
)
def test_shipped_lua_resolves_transmitted_readbacks(failure: str) -> None:
    harness = Radio(DEFAULT_RULES_DIR, _manager(FakeFeeds(), "Two"))
    replies, speech, clock, members = _session()
    lookups = []
    tuning = []
    dispatcher = WingmanRadio(
        lambda: harness.rule_set,
        harness.sandbox,
        harness.ctx.wingman_scope,
        None,
        replies=replies,
        preset_frequency=lambda name, channel: lookups.append((name, channel)),
        retune=lambda number, old, new: tuning.append((number, old, new)),
        wingman_type=harness.manager.aircraft_type,
    )
    dispatcher.receive(
        RadioCommand(
            "Two, set radio channel 3",
            "wingman_radio_channel",
            {"channel": 3},
            frozenset({2}),
            2,
            ("radio", 1),
            125_000_000,
        )
    )
    replies.poll()
    (reply,) = speech.queued
    assert reply.claim()
    reply.done({"unqueued": False, "failed": None}.get(failure, True))
    replies.poll()
    if failure == "superseded":
        dispatcher.receive(
            RadioCommand(
                "Two, status", "wingman_status", None, frozenset({2}), 2, ("radio", 2)
            )
        )
    elif failure == "replaced":
        replies.refresh(1, {**members, 2: object()})
    elif failure == "mission":
        replies.refresh(2, members)
    elif failure == "reload":
        harness.rule_set = Radio(DEFAULT_RULES_DIR, harness.manager).rule_set
    elif failure == "expired":
        clock.now = 6
    replies.playback_ended(
        reply.correlation_id, clock.now, finished=failure != "interrupted"
    )
    replies.poll()
    assert tuning == []
    assert lookups == (
        [("R-863", 3)] if failure in {"interrupted", "unqueued", "expired"} else []
    )


def test_after_readback_error_rolls_back_staged_retune(tmp_path: Path) -> None:
    rules = _rules(
        tmp_path,
        """
when.speech("backup_radio", "switch to backup", "wingman", function()
    if radio.set_frequency(126000000).queued then return end
    if radio.after_readback(function()
        if radio.after_readback(function() end).queued then return end
        local frequency = radio.channel_frequency("R-863", 3).frequency_hz
        if radio.set_frequency(frequency).queued then
            local unavailable
            say(unavailable + 1)
        end
    end).queued then say("Going to backup.") end
end)
""",
    )
    harness = Radio(rules, _manager(FakeFeeds(), "Two"))
    replies, speech, clock, _ = _session()
    tuning = []
    lookups = []

    def preset_frequency(name: str, channel: int) -> int:
        lookups.append((name, channel))
        return 126_000_000

    dispatcher = WingmanRadio(
        lambda: harness.rule_set,
        harness.sandbox,
        harness.ctx.wingman_scope,
        None,
        replies=replies,
        preset_frequency=preset_frequency,
        retune=lambda number, old, new: tuning.append((number, old, new)),
    )
    assert not dispatcher.receive(
        RadioCommand(
            "Two, switch to backup",
            "backup_radio",
            None,
            frozenset({2}),
            2,
            ("radio", 1),
            125_000_000,
        )
    )
    replies.poll()
    (reply,) = speech.queued
    assert reply.claim()
    reply.done(True)
    replies.playback_ended(reply.correlation_id, clock.now)
    replies.poll()
    assert lookups == [("R-863", 3)]
    assert tuning == []
    assert speech.queued == [reply]


def test_preset_ack_precedes_retune_and_check_in_is_explicit(monkeypatch) -> None:
    # Loop back through the independent radio's real HTTP implementation.
    monkeypatch.syspath_prepend(
        str(Path(__file__).resolve().parents[2] / "radio" / "src")
    )
    radio_module = import_module("flight_radio.service")
    make_handler = import_module("flight_radio.__main__").make_handler
    old_hz, new_hz = 125_000_000, 126_000_000
    player_hz = old_hz
    now = 0.0
    heard: list[tuple[str, int, int]] = []
    changing = threading.Event()
    release_registration = threading.Event()
    commands: list[tuple[str, frozenset[int]]] = []

    playback: list[str] = []

    def speak(text: str, frequency_hz: int, correlation_id: str | None) -> bool:
        registered = frequencies()["wingman-2"]
        heard.append((text, frequency_hz, registered))
        if correlation_id is not None:
            playback.append(correlation_id)
        return correlation_id is not None

    radio = radio_module.Radio(
        lambda: radio_module.PlayerRadio(player_hz, player_hz), speak
    )
    register = radio.register

    def delayed_registration(host, members, *, startup=None) -> None:
        if members.get("wingman-2") == new_hz and not release_registration.is_set():
            changing.set()
            release_registration.wait(2)
        register(host, members, startup=startup)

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
            _until(tick, lambda: len(playback) == 1)
            assert heard == [("Two, channel 9 on R 8 6 3.", old_hz, old_hz)]
            assert frequencies()["wingman-2"] == old_hz
            replies.playback_ended(playback[0], now)
            _until(tick, lambda: len(playback) == 2)
            assert heard[-1] == (
                "petrobrain error - no radio channel data",
                old_hz,
                old_hz,
            )
            assert frequencies()["wingman-2"] == old_hz

            worker.transmit(
                "Two, set radio channel 3 R-863",
                "wingman_radio_channel",
                {"channel": 3, "radio": "R-863"},
                2,
            )
            _until(tick, lambda: len(playback) == 3)
            assert heard[-1] == ("Two, channel 3 on R 8 6 3.", old_hz, old_hz)
            assert not changing.is_set()
            replies.playback_ended(playback[-1], now)
            _until(tick, changing.is_set)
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
            assert len(heard) == 3

            player_hz = new_hz
            worker.transmit("Flight", RADIO_CHECK_IN, None, "flight")
            _until(tick, lambda: len(heard) == 4)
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


@pytest.mark.parametrize(
    "route_label", ["Mi-8MT simulated flight", "SA342 simulated flight"]
)
def test_simulated_flight_can_hear_check_in_and_send_a_reply(
    monkeypatch, route_label
) -> None:
    monkeypatch.syspath_prepend(
        str(Path(__file__).resolve().parents[2] / "radio" / "src")
    )
    radio_module = import_module("flight_radio.service")
    http = import_module("flight_radio.__main__")
    channel_hz = 1_000_000
    transmit = {"radio": route_label, "frequency_hz": channel_hz}
    state = {"transmit": transmit, "receive": {**transmit, "gain": 1.0}}
    heard: list[tuple[str, int]] = []

    def speak(text: str, frequency_hz: int, _correlation: str | None) -> bool:
        heard.append((text, frequency_hz))
        return True

    radio = radio_module.Radio(lambda: http._cockpit_radio(state), speak)
    with ThreadingHTTPServer(("127.0.0.1", 0), http.make_handler(radio)) as server:
        serving = threading.Thread(target=server.serve_forever)
        serving.start()
        client = RadioClient(f"http://127.0.0.1:{server.server_port}")
        monkeypatch.setattr(AircraftLayerClient, "_get_json", lambda self, path: state)
        aircraft = AircraftLayerClient("http://127.0.0.1")
        worker = RadioWorker(
            client, read_simulated_frequency=aircraft.get_simulated_flight_frequency_hz
        )
        worker.open()
        received = []

        def tick() -> None:
            received.extend(
                worker.poll(
                    1,
                    (2,),
                    initial_frequency_hz=None,
                    mission_receipt=10.0,
                    simulated_flight=True,
                )
            )

        try:
            _until(
                tick,
                lambda: client.registration_confirmed and worker.tuned(2, channel_hz),
            )
            assert worker.transmit("Flight, check in", RADIO_CHECK_IN, None, "flight")
            _until(tick, lambda: bool(received))
            assert received[0].recipients == frozenset({2})
            assert worker.transmit("Two", RADIO_CHECK_IN, None, actor=2)
            _until(tick, lambda: bool(heard))
            assert heard == [("Two", channel_hz)]
        finally:
            worker.close()
            server.shutdown()
            serving.join()


def test_say_again_repeats_latest_full_status_after_callsign_acknowledgements(
    monkeypatch,
) -> None:
    monkeypatch.syspath_prepend(
        str(Path(__file__).resolve().parents[2] / "radio" / "src")
    )
    radio_module = import_module("flight_radio.service")
    make_handler = import_module("flight_radio.__main__").make_handler
    hz = 125_000_000
    heard = []

    def speak(text, _frequency, correlation):
        heard.append(text)
        if correlation is not None:
            replies.playback_ended(correlation, monotonic())
        return correlation is not None

    radio = radio_module.Radio(lambda: radio_module.PlayerRadio(hz, hz), speak)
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
